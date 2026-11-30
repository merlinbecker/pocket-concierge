"""Step-up über GitHub für den öffentlichen Zugang zu ``/broker/`` (Spec 018).

Öffentlich (hinter der Frontdoor, GitHub-Sitzung des Eigentümers bei pocket-server) darf die Broker-Seite nur
ansehen. Ändern braucht eine frische Bestätigung über GitHub, die der Broker **selbst** prüft und nicht
pocket-server glaubt:

1. ``start``: ``state`` und PKCE-Verifier (S256) entstehen hier, gebunden an die Broker-Sitzung und an ein eigenes
   Ablauf-Cookie (SameSite=Lax, weil die Strict-Cookies beim Rücksprung von GitHub nicht mitkommen).
2. GitHub ruft ``<origin>/auth/github/callback?code=…&state=brk.…`` auf, dieselbe und einzige Callback-URL der
   OAuth-App wie beim Login von pocket-server (Nachtrag 2026-11-30: kein Unterpfad, keine Wildcard-Abhängigkeit).
   Die Frontdoor erkennt den Broker am Präfix ``brk.`` im ``state`` (pocket-server erzeugt nie einen Punkt) und
   reicht nur diese Rückrufe ohne ``auth_request`` an ``/broker/api/stepup/callback`` weiter. Den Code tauscht
   weiter der Broker selbst (PKCE-Verifier nur im Broker); pocket-server sieht den Rückruf gar nicht.
3. ``finish``: Ablauf-Cookie und ``state`` passen (einmalig, 10 Minuten), der Broker tauscht den Code mit Client-
   Secret und Verifier gegen ein Token, liest ``GET /user``, widerruft das Token und akzeptiert nur die Konto-ID
   des Eigentümers aus der eigenen Kontenliste (Spec 017) mit ``two_factor_authentication: true``.
   Danach gilt der Step-up 5 Minuten für diese Broker-Sitzung, Akteur ``github:<login>``.

Zugangsdaten der OAuth-App: beim Ausliefern des Dienst-Zugangs ``pocket-server/github-oauth`` merkt sich der
Broker die Werte im Speicher und legt eine Kopie als eigenes systemd-Credential ``pocket-broker.github-oauth``
über den Spool ab; nach einem Neustart liest er sie dort, sonst bei entsperrtem Tresor direkt aus OpenBao.
Werte erscheinen nie in Protokollen, Fehlermeldungen oder Antworten.
"""
import base64
import hashlib
import logging
import re
import secrets
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx

log = logging.getLogger("pkb.stepup")

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
API = "https://api.github.com"
SCOPE = "read:user"
CALLBACK_PATH = "/auth/github/callback"       # dieselbe Callback-URL wie der Login von pocket-server
STATE_PREFIX = "brk."                         # Weiche in der Frontdoor; token_urlsafe enthält keinen Punkt
CREDENTIAL = "pocket-broker.github-oauth"     # systemd-Credential des Brokers (Spool: pocket-broker--github-oauth)
SERVER_SERVICE, SERVER_CREDENTIAL = "pocket-server", "github-oauth"
KEYS = ("PDC_GITHUB_CLIENT_ID", "PDC_GITHUB_CLIENT_SECRET", "PDC_GITHUB_ALLOWED_ID", "PDC_WEB_ORIGIN")
FLOW_TTL = 600
MAX_FLOWS = 50
TIMEOUT = 10.0
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")

# In Tests durch httpx.MockTransport ersetzt; None = echtes Netz.
TRANSPORT: httpx.BaseTransport | None = None


class StepUpError(Exception):
    """Abgelehnt oder fehlgeschlagen; die Meldung enthält nie Code, Token oder Secret."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.actor = "github:?"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def challenge_for(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def clean_origin(value: str) -> str:
    """https://<host>[:port] ohne Pfad, sonst ''."""
    v = (value or "").strip().rstrip("/")
    parts = urlsplit(v)
    if parts.scheme != "https" or not parts.hostname or parts.path or parts.query or parts.fragment \
            or parts.username or parts.password:
        return ""
    return v.lower()


def parse_values(text: str) -> dict[str, str]:
    out = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if sep and key in KEYS:
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            out[key] = value
    return out


class StepUp:
    def __init__(self, broker):
        self.b = broker
        self.cfg = broker.cfg
        self.values: dict[str, str] | None = None     # nur im Speicher
        self.flows: dict[str, dict] = {}               # Hash des Ablauf-Cookies → Ablauf

    # ---------- Zugangsdaten ----------

    def on_delivered(self, service: str, credential: str, content: bytes | None) -> None:
        """Vom Broker beim Ausliefern an pocket-server aufgerufen: eigene Kopie merken bzw. entfernen."""
        if (service, credential) != (SERVER_SERVICE, SERVER_CREDENTIAL):
            return
        if content is None:
            self.values = None
            self.b._deliver("pocket-broker", "github-oauth", None)
            return
        values = parse_values(content.decode("utf-8", "replace"))
        self._remember(values)

    def _remember(self, values: dict[str, str]) -> None:
        if not values.get("PDC_GITHUB_CLIENT_ID") or not values.get("PDC_GITHUB_CLIENT_SECRET"):
            return
        self.values = dict(values)
        lines = ["# Kopie für den Step-up des Rechte-Brokers (Spec 018). Nicht von Hand ändern."]
        lines += [f"{k}={values[k]}" for k in KEYS if values.get(k)]
        self.b._deliver("pocket-broker", "github-oauth", ("\n".join(lines) + "\n").encode())

    def _from_credential(self) -> dict[str, str] | None:
        if not self.cfg.credentials_dir:
            return None
        try:
            values = parse_values((Path(self.cfg.credentials_dir) / CREDENTIAL).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            return None
        return values if values.get("PDC_GITHUB_CLIENT_ID") and values.get("PDC_GITHUB_CLIENT_SECRET") else None

    def _from_vault(self) -> dict[str, str] | None:
        row = self.b.store.one("SELECT name FROM secrets WHERE kind='service' AND service=? AND credential=?",
                               (SERVER_SERVICE, SERVER_CREDENTIAL))
        if not row or self.b.vault_state().state != "ready":
            return None
        try:
            fields = self.b.vault.read(row["name"])
        except Exception:   # noqa: BLE001 - Tresor nicht lesbar: kein Step-up, kein Absturz
            return None
        values = {k: str(fields.get(k, "")) for k in KEYS if fields.get(k)}
        fields.clear()
        if values.get("PDC_GITHUB_CLIENT_ID") and values.get("PDC_GITHUB_CLIENT_SECRET"):
            self._remember(values)   # Kopie für die Zeit nach einem Neustart
            return values
        return None

    def credentials(self) -> dict[str, str] | None:
        if self.values:
            return self.values
        values = self._from_credential() or self._from_vault()
        if values:
            self.values = values
        return values

    def origin(self, values: dict[str, str] | None = None) -> str:
        values = values or self.credentials() or {}
        return clean_origin(values.get("PDC_WEB_ORIGIN") or self.cfg.web_origin)

    def owner_id(self, values: dict[str, str] | None = None) -> int | None:
        """Eigentümer laut eigener Kontenliste (Spec 017), sonst PDC_GITHUB_ALLOWED_ID der Kopie."""
        for a in self.b.web_accounts.accounts():
            if a["owner"]:
                return int(a["id"])
        allowed = (values or self.credentials() or {}).get("PDC_GITHUB_ALLOWED_ID", "")
        return int(allowed) if allowed.isdigit() and int(allowed) > 0 else None

    def ready(self) -> tuple[bool, str]:
        values = self.credentials()
        if not values:
            return False, "GitHub-Zugangsdaten fehlen dem Broker (Dienst-Zugang github-oauth speichern oder Tresor entsperren)"
        if not self.origin(values):
            return False, "PDC_WEB_ORIGIN fehlt"
        if not self.owner_id(values):
            return False, "Kein Eigentümerkonto in der Kontenliste"
        return True, ""

    # ---------- Ablauf ----------

    def start(self, session_key: str) -> tuple[str, str]:
        """Neuer Ablauf: (Wert für das Ablauf-Cookie, Adresse bei GitHub)."""
        ok, why = self.ready()
        if not ok:
            raise StepUpError("not_ready", why)
        values = self.credentials()
        now = self.b.now()
        for k in [k for k, f in self.flows.items() if f["expires"] <= now]:
            del self.flows[k]
        if len(self.flows) >= MAX_FLOWS:
            oldest = min(self.flows, key=lambda k: self.flows[k]["expires"])
            del self.flows[oldest]
        flow, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        state = STATE_PREFIX + secrets.token_urlsafe(32)
        self.flows[_hash(flow)] = {"session": session_key, "state": state, "verifier": verifier,
                                   "expires": now + FLOW_TTL}
        url = AUTHORIZE_URL + "?" + urlencode({
            "client_id": values["PDC_GITHUB_CLIENT_ID"], "redirect_uri": self.origin(values) + CALLBACK_PATH,
            "scope": SCOPE, "state": state, "code_challenge": challenge_for(verifier),
            "code_challenge_method": "S256", "allow_signup": "false", "prompt": "select_account"})
        return flow, url

    def take_flow(self, flow_cookie: str | None, state: str) -> dict:
        """Ablauf einlösen (einmal). Fehlt das Cookie, passt der state nicht oder ist er abgelaufen: Fehler."""
        if not flow_cookie or not state:
            raise StepUpError("flow", "Bestätigung nicht gestartet oder Cookie fehlt")
        key = _hash(flow_cookie)
        f = self.flows.pop(key, None)
        if not f:
            raise StepUpError("flow", "Bestätigung unbekannt, schon benutzt oder abgelaufen")
        if f["expires"] <= self.b.now():
            raise StepUpError("flow", "Bestätigung abgelaufen")
        if not secrets.compare_digest(f["state"], state):
            raise StepUpError("flow", "state passt nicht")
        return f

    def _client(self) -> httpx.Client:
        return httpx.Client(transport=TRANSPORT, timeout=TIMEOUT, follow_redirects=False,
                            headers={"User-Agent": "pocket-concierge-broker"})

    def verify(self, code: str, verifier: str) -> dict:
        """Code selbst tauschen und das Konto prüfen. {"id", "login"} oder StepUpError."""
        values = self.credentials()
        if not values:
            raise StepUpError("not_ready", "GitHub-Zugangsdaten fehlen dem Broker")
        if not code or len(code) > 200:
            raise StepUpError("code", "Code fehlt")
        cid, csecret = values["PDC_GITHUB_CLIENT_ID"], values["PDC_GITHUB_CLIENT_SECRET"]
        try:
            with self._client() as c:
                r = c.post(TOKEN_URL, headers={"Accept": "application/json"}, data={
                    "client_id": cid, "client_secret": csecret, "code": code,
                    "redirect_uri": self.origin(values) + CALLBACK_PATH, "code_verifier": verifier})
                data = r.json() if r.status_code == 200 else {}
                token = data.get("access_token") if isinstance(data, dict) else None
                if not isinstance(token, str) or not token:
                    raise StepUpError("exchange", f"Token-Tausch abgelehnt (HTTP {r.status_code})")
                try:
                    r = c.get(API + "/user", headers={"Authorization": f"Bearer {token}",
                                                      "Accept": "application/vnd.github+json",
                                                      "X-GitHub-Api-Version": "2022-11-28"})
                    user = r.json() if r.status_code == 200 else None
                finally:
                    try:   # Token nicht aufheben (wie Spec 015)
                        c.request("DELETE", f"{API}/applications/{cid}/token", auth=(cid, csecret),
                                  headers={"Accept": "application/vnd.github+json"}, json={"access_token": token})
                    except httpx.HTTPError:
                        pass
                    token = ""
        except (httpx.HTTPError, ValueError):
            raise StepUpError("exchange", "GitHub nicht erreichbar oder Antwort ungültig") from None
        if not isinstance(user, dict) or not isinstance(user.get("id"), int) or isinstance(user.get("id"), bool):
            raise StepUpError("exchange", "GET /user: keine gültige Antwort")
        login = str(user.get("login") or "")
        login = login if LOGIN.fullmatch(login) else "?"
        owner = self.owner_id(values)
        problem = None
        if not owner or user["id"] != owner:
            problem = StepUpError("account", f"Konto {user['id']} ist nicht der Eigentümer")
        elif user.get("two_factor_authentication") is not True:
            problem = StepUpError("2fa", "Eigentümerkonto ohne Zwei-Faktor-Anmeldung bei GitHub")
        if problem:
            problem.actor = f"github:{login}"
            raise problem
        return {"id": user["id"], "login": login}
