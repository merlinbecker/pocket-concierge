"""Anmeldung über GitHub (Spec 015): Zugangsdaten, PKCE und der Web-Flow einer OAuth App.

Die Zugangsdaten (Client-ID, Client-Secret, erlaubte Konto-ID) kommen aus einer **Credential-Datei**,
nie aus der Umgebung des Prozesses. Die Quelle ist austauschbar (`CredentialSource`): heute eine Datei im
Format `SCHLÜSSEL=wert`, die systemd per `LoadCredential=` bereitstellt (`$CREDENTIALS_DIRECTORY/github-oauth`)
oder deren Pfad `PDC_GITHUB_CREDENTIAL_FILE` nennt; später liefert sie der Rechte-Broker (Spec 005).

Schlüssel der Datei:
    PDC_GITHUB_CLIENT_ID, PDC_GITHUB_CLIENT_SECRET, PDC_GITHUB_ALLOWED_ID (numerisch, ohne Kontenliste),
    optional PDC_GITHUB_REQUIRE_2FA (Standard 1), PDC_WEB_ORIGIN (sonst aus der Umgebung).

Weitere Konten (Spec 017): Der Broker liefert daneben die Kontenliste ``github-accounts`` (JSON, keine
Geheimnisse; Pfad ``PDC_GITHUB_ACCOUNTS_FILE``, sonst neben der Credential-Datei). Liegt sie vor, gilt nur sie;
sonst ist ``PDC_GITHUB_ALLOWED_ID`` das einzige Konto (Eigentümer, alle Seiten). Eine kaputte Liste schaltet
die GitHub-Anmeldung ab (fail closed).

Werte dieser Datei erscheinen nie in Protokollen, Fehlermeldungen oder Antworten.
"""
import base64
import dataclasses
import hashlib
import json
import logging
import os
import re
import secrets
import stat
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx

log = logging.getLogger("pdc.github")

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
API = "https://api.github.com"
SCOPE = "read:user"
CALLBACK_PATH = "/auth/github/callback"
TIMEOUT = 10.0
KEYS = {"PDC_GITHUB_CLIENT_ID", "PDC_GITHUB_CLIENT_SECRET", "PDC_GITHUB_ALLOWED_ID", "PDC_GITHUB_REQUIRE_2FA",
        "PDC_WEB_ORIGIN"}

ACCOUNTS_NAME = "github-accounts"
MAX_ACCOUNTS = 50
SITE_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?")
OWNER_ONLY = "broker"     # Seite nur für den Eigentümer (Spec 017, FR-009)

# In Tests durch httpx.MockTransport ersetzt; None = echtes Netz.
TRANSPORT: httpx.BaseTransport | None = None


class GitHubError(Exception):
    """Fehler beim Gespräch mit GitHub. Die Meldung enthält nie Code, Token oder Secret."""


def account_tag(account_id: int) -> str:
    """Bindung einer Sitzung an ihr Konto (wie Spec 015): fehlt das Konto in der Liste, endet die Sitzung."""
    return hashlib.sha256(f"github:{account_id}".encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Account:
    """Ein GitHub-Konto mit Zugang zur Webseite. sites=None heißt alle Seiten."""
    id: int
    login: str = ""
    owner: bool = False
    sites: tuple[str, ...] | None = None

    @property
    def tag(self) -> str:
        return account_tag(self.id)

    def may(self, site: str) -> bool:
        """Darf dieses Konto die Seite öffnen? /broker/ nur der Eigentümer, sonst „alle“ oder Auswahl."""
        if not site:
            return True
        if site == OWNER_ONLY:
            return self.owner
        return self.owner or self.sites is None or site in self.sites


@dataclass(frozen=True)
class GitHubConfig:
    client_id: str
    client_secret: str = field(repr=False)
    allowed_id: int            # PDC_GITHUB_ALLOWED_ID aus github-oauth, 0 = keine (dann gilt die Kontenliste)
    origin: str
    require_2fa: bool = True
    accounts: tuple[Account, ...] = ()

    @property
    def redirect_uri(self) -> str:
        return self.origin + CALLBACK_PATH

    @property
    def tags(self) -> dict[str, Account]:
        """Tag → Konto für alle erlaubten Konten."""
        return {a.tag: a for a in self.accounts}

    def account(self, account_id) -> Account | None:
        if not isinstance(account_id, int) or isinstance(account_id, bool):
            return None
        for a in self.accounts:
            if a.id == account_id:
                return a
        return None


def clean_origin(value: str) -> str:
    """https://<host>[:port] ohne Pfad, sonst ''. Der Host kommt nie aus der Anfrage (FR-006)."""
    v = (value or "").strip().rstrip("/")
    parts = urlsplit(v)
    if parts.scheme != "https" or not parts.hostname or parts.path or parts.query or parts.fragment \
            or parts.username or parts.password:
        return ""
    try:
        parts.port
    except ValueError:
        return ""
    return v.lower()


def parse_credentials(text: str) -> dict[str, str]:
    """SCHLÜSSEL=wert je Zeile; Kommentare, Leerzeilen und ein Paar Anführungszeichen erlaubt."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        if not sep or key not in KEYS:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        out[key] = value
    return out


def make_config(values: dict[str, str], default_origin: str = "") -> tuple[GitHubConfig | None, str]:
    """(Konfiguration, '') oder (None, Grund ohne Werte)."""
    client_id = values.get("PDC_GITHUB_CLIENT_ID", "")
    secret = values.get("PDC_GITHUB_CLIENT_SECRET", "")
    allowed = values.get("PDC_GITHUB_ALLOWED_ID", "")
    if not client_id or not secret:
        return None, "Client-ID oder Client-Secret fehlt"
    if allowed and (not allowed.isdigit() or int(allowed) <= 0):
        return None, "PDC_GITHUB_ALLOWED_ID ist keine Zahl"
    if not all(ch.isprintable() and not ch.isspace() for ch in client_id + secret):
        return None, "Client-ID oder Client-Secret enthält Leer- oder Steuerzeichen"
    origin = clean_origin(values.get("PDC_WEB_ORIGIN") or default_origin)
    if not origin:
        return None, "PDC_WEB_ORIGIN fehlt oder ist keine https-Adresse ohne Pfad"
    require = values.get("PDC_GITHUB_REQUIRE_2FA", "1").strip() != "0"
    allowed_id = int(allowed) if allowed else 0
    accounts = (Account(allowed_id, owner=True),) if allowed_id else ()
    return GitHubConfig(client_id, secret, allowed_id, origin, require, accounts), ""


def parse_accounts(text: str) -> tuple[tuple[Account, ...] | None, str]:
    """Kontenliste des Brokers (contracts/github-accounts.md): (Konten, '') oder (None, Grund)."""
    try:
        data = json.loads(text)
    except ValueError:
        return None, "Kontenliste ist kein JSON"
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("accounts"), list):
        return None, "Kontenliste: Format unbekannt"
    raw = data["accounts"]
    if not raw:
        return None, "Kontenliste ist leer"
    if len(raw) > MAX_ACCOUNTS:
        return None, "Kontenliste: zu viele Konten"
    out, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            return None, "Kontenliste: Eintrag ungültig"
        aid = item.get("id")
        if not isinstance(aid, int) or isinstance(aid, bool) or aid <= 0 or aid in seen:
            return None, "Kontenliste: Konto-ID ungültig oder doppelt"
        seen.add(aid)
        login = item.get("login") or ""
        login = "".join(ch for ch in str(login) if ch.isprintable())[:40]
        sites = item.get("sites", "*")
        if sites == "*":
            names = None
        elif isinstance(sites, list) and all(isinstance(x, str) and SITE_NAME.fullmatch(x) for x in sites):
            names = tuple(x for x in sites if x != OWNER_ONLY)
        else:
            return None, "Kontenliste: Seiten ungültig"
        out.append(Account(aid, login, item.get("owner") is True, names))
    owners = [i for i, a in enumerate(out) if a.owner]
    first = owners[0] if owners else 0
    # Genau ein Eigentümer (der erste markierte, sonst der erste Eintrag), immer mit allen Seiten.
    out = [dataclasses.replace(a, owner=(i == first), sites=None if i == first else a.sites)
           for i, a in enumerate(out)]
    return tuple(out), ""


class AccountsFile:
    """Kontenliste als Datei; Neu-Einlesen bei Änderung. load() → ('missing'|'ok'|'error', Konten, Grund)."""

    def __init__(self, path: Path | None, strict: bool = True):
        self.path = Path(path) if path else None
        self.strict = strict
        self._key = None
        self._result = ("missing", None, "")

    def load(self):
        if not self.path:
            return "missing", None, ""
        try:
            st = self.path.stat()
        except OSError:
            self._key, self._result = None, ("missing", None, "")
            return self._result
        key = (st.st_mtime_ns, st.st_size, st.st_mode, st.st_uid)
        if key == self._key:
            return self._result
        self._key = key
        if self.strict and (st.st_mode & (stat.S_IRWXG | stat.S_IRWXO) or st.st_uid not in (0, os.getuid())):
            self._result = ("error", None, "Kontenliste ist für andere lesbar oder gehört nicht root bzw. dem Dienst")
        else:
            try:
                accounts, problem = parse_accounts(self.path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                accounts, problem = None, "Kontenliste nicht lesbar"
            self._result = ("ok", accounts, "") if accounts else ("error", None, problem)
        if self._result[0] == "error":
            log.warning("GitHub-Anmeldung aus: %s", self._result[2])
        return self._result


class CredentialSource:
    """Schnittstelle: liefert die aktuelle Konfiguration oder None (mit Grund in .problem)."""

    problem = "keine Quelle"

    def load(self) -> GitHubConfig | None:   # pragma: no cover - Schnittstelle
        raise NotImplementedError


class NoCredentials(CredentialSource):
    problem = "keine Zugangsdaten (Credential github-oauth fehlt)"

    def load(self):
        return None


class FileCredentialSource(CredentialSource):
    """Credential-Datei; wird bei Änderung (mtime, Größe) neu gelesen, damit ein Austausch ohne Neustart gilt.

    strict=True (eigene Datei statt systemd-Credential): Die Datei darf für Gruppe und Andere nicht lesbar
    sein (FR-015). Credentials von systemd liegen ohnehin in einem nur für den Dienst lesbaren Ordner.
    """

    def __init__(self, path: Path, default_origin: str = "", strict: bool = True,
                 accounts_path: Path | None = None):
        self.path = Path(path)
        self.default_origin = default_origin
        self.strict = strict
        self.accounts = AccountsFile(accounts_path, strict=strict)
        self.problem = ""
        self._key = None
        self._cfg = None
        self._cfg_problem = ""
        self._combined = None   # (Schlüssel, Ergebnis): gleiche Eingaben → gleiches Objekt

    def _load_credentials(self):
        try:
            st = self.path.stat()
        except OSError:
            self._key, self._cfg, self._cfg_problem = None, None, "Credential-Datei fehlt"
            return None
        key = (st.st_mtime_ns, st.st_size, st.st_mode, st.st_uid)
        if key == self._key:
            return self._cfg
        self._key, self._cfg = key, None
        if self.strict and (st.st_mode & (stat.S_IRWXG | stat.S_IRWXO) or st.st_uid not in (0, os.getuid())):
            self._cfg_problem = "Credential-Datei ist für andere lesbar oder gehört nicht root bzw. dem Dienst"
            log.warning("GitHub-Anmeldung aus: %s", self._cfg_problem)
            return None
        try:
            text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            self._cfg_problem = "Credential-Datei nicht lesbar"
            return None
        self._cfg, self._cfg_problem = make_config(parse_credentials(text), self.default_origin)
        if not self._cfg:
            log.warning("GitHub-Anmeldung aus: %s", self._cfg_problem)
        return self._cfg

    def load(self):
        cfg = self._load_credentials()
        state, accounts, why = self.accounts.load()
        key = (cfg, state, accounts)
        if self._combined and self._combined[0] == key:
            self.problem = self._combined[2]
            return self._combined[1]
        if not cfg:
            result, problem = None, self._cfg_problem
        elif state == "error":
            result, problem = None, why
        elif state == "ok":
            result, problem = dataclasses.replace(cfg, accounts=accounts), ""
        elif cfg.accounts:
            result, problem = cfg, ""
        else:
            result, problem = None, "keine erlaubte Konto-ID (PDC_GITHUB_ALLOWED_ID oder Kontenliste des Brokers)"
        self._combined = (key, result, problem)
        self.problem = problem
        return result


def source_from_env(env=os.environ) -> CredentialSource:
    """PDC_GITHUB_CREDENTIAL_FILE, sonst $CREDENTIALS_DIRECTORY/github-oauth (systemd), sonst keine.

    Kontenliste (Spec 017): PDC_GITHUB_ACCOUNTS_FILE, sonst github-accounts im selben Ordner."""
    origin = env.get("PDC_WEB_ORIGIN", "")
    accounts = env.get("PDC_GITHUB_ACCOUNTS_FILE", "").strip()
    path = env.get("PDC_GITHUB_CREDENTIAL_FILE", "").strip()
    if path:
        return FileCredentialSource(Path(path), origin, strict=True,
                                    accounts_path=Path(accounts) if accounts else Path(path).parent / ACCOUNTS_NAME)
    creds = env.get("CREDENTIALS_DIRECTORY", "").strip()
    if creds:
        return FileCredentialSource(Path(creds) / "github-oauth", origin, strict=False,
                                    accounts_path=Path(accounts) if accounts else Path(creds) / ACCOUNTS_NAME)
    return NoCredentials()


# ---------- PKCE und Web-Flow ----------

def pkce_pair() -> tuple[str, str]:
    """(Verifier, Challenge S256): 64 Zeichen Zufall, Challenge = Base64url(SHA-256) ohne '='."""
    verifier = secrets.token_urlsafe(48)
    return verifier, challenge_for(verifier)


def challenge_for(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def authorize_url(cfg: GitHubConfig, state: str, challenge: str) -> str:
    return AUTHORIZE_URL + "?" + urlencode({
        "client_id": cfg.client_id, "redirect_uri": cfg.redirect_uri, "scope": SCOPE, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256", "allow_signup": "false"})


class GitHubClient:
    """Drei Aufrufe: Code gegen Token tauschen, Profil lesen, Token widerrufen."""

    def __init__(self, cfg: GitHubConfig):
        self.cfg = cfg

    def _client(self) -> httpx.Client:
        return httpx.Client(transport=TRANSPORT, timeout=TIMEOUT, follow_redirects=False,
                            headers={"User-Agent": "pocket-concierge"})

    def exchange(self, code: str, verifier: str) -> str:
        try:
            with self._client() as c:
                r = c.post(TOKEN_URL, headers={"Accept": "application/json"}, data={
                    "client_id": self.cfg.client_id, "client_secret": self.cfg.client_secret, "code": code,
                    "redirect_uri": self.cfg.redirect_uri, "code_verifier": verifier})
            data = r.json() if r.status_code == 200 else {}
        except (httpx.HTTPError, ValueError):
            raise GitHubError("Token-Tausch: keine gültige Antwort") from None
        token = data.get("access_token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            err = data.get("error") if isinstance(data, dict) else None
            raise GitHubError(f"Token-Tausch abgelehnt (HTTP {r.status_code}, {str(err or '-')[:40]})")
        return token

    def user(self, token: str) -> dict:
        try:
            with self._client() as c:
                r = c.get(API + "/user", headers={"Authorization": f"Bearer {token}",
                                                  "Accept": "application/vnd.github+json",
                                                  "X-GitHub-Api-Version": "2022-11-28"})
            data = r.json() if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            raise GitHubError("GET /user: keine gültige Antwort") from None
        if not isinstance(data, dict):
            raise GitHubError(f"GET /user: HTTP {r.status_code}")
        return data

    def revoke(self, token: str) -> bool:
        """DELETE /applications/{client_id}/token (nicht …/grant, das löscht die Autorisierung)."""
        try:
            with self._client() as c:
                r = c.request("DELETE", f"{API}/applications/{self.cfg.client_id}/token",
                              auth=(self.cfg.client_id, self.cfg.client_secret),
                              headers={"Accept": "application/vnd.github+json",
                                       "X-GitHub-Api-Version": "2022-11-28"},
                              json={"access_token": token})
            return r.status_code == 204
        except httpx.HTTPError:
            return False
