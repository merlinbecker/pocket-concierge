"""Anmeldung über GitHub (Spec 015): Zugangsdaten, PKCE und der Web-Flow einer OAuth App.

Die Zugangsdaten (Client-ID, Client-Secret, erlaubte Konto-ID) kommen aus einer **Credential-Datei**,
nie aus der Umgebung des Prozesses. Die Quelle ist austauschbar (`CredentialSource`): heute eine Datei im
Format `SCHLÜSSEL=wert`, die systemd per `LoadCredential=` bereitstellt (`$CREDENTIALS_DIRECTORY/github-oauth`)
oder deren Pfad `PDC_GITHUB_CREDENTIAL_FILE` nennt; später liefert sie der Rechte-Broker (Spec 005).

Schlüssel der Datei:
    PDC_GITHUB_CLIENT_ID, PDC_GITHUB_CLIENT_SECRET, PDC_GITHUB_ALLOWED_ID (numerisch),
    optional PDC_GITHUB_REQUIRE_2FA (Standard 1), PDC_WEB_ORIGIN (sonst aus der Umgebung).

Werte dieser Datei erscheinen nie in Protokollen, Fehlermeldungen oder Antworten.
"""
import base64
import hashlib
import logging
import os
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

# In Tests durch httpx.MockTransport ersetzt; None = echtes Netz.
TRANSPORT: httpx.BaseTransport | None = None


class GitHubError(Exception):
    """Fehler beim Gespräch mit GitHub. Die Meldung enthält nie Code, Token oder Secret."""


@dataclass(frozen=True)
class GitHubConfig:
    client_id: str
    client_secret: str = field(repr=False)
    allowed_id: int
    origin: str
    require_2fa: bool = True

    @property
    def redirect_uri(self) -> str:
        return self.origin + CALLBACK_PATH

    @property
    def tag(self) -> str:
        """Bindung der Sitzungen an die erlaubte Konto-ID: ändert sie sich, enden die Sitzungen."""
        return hashlib.sha256(f"github:{self.allowed_id}".encode()).hexdigest()[:16]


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
    if not client_id or not secret or not allowed:
        return None, "Client-ID, Client-Secret oder erlaubte Konto-ID fehlt"
    if not allowed.isdigit() or int(allowed) <= 0:
        return None, "PDC_GITHUB_ALLOWED_ID ist keine Zahl"
    if not all(ch.isprintable() and not ch.isspace() for ch in client_id + secret):
        return None, "Client-ID oder Client-Secret enthält Leer- oder Steuerzeichen"
    origin = clean_origin(values.get("PDC_WEB_ORIGIN") or default_origin)
    if not origin:
        return None, "PDC_WEB_ORIGIN fehlt oder ist keine https-Adresse ohne Pfad"
    require = values.get("PDC_GITHUB_REQUIRE_2FA", "1").strip() != "0"
    return GitHubConfig(client_id, secret, int(allowed), origin, require), ""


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

    def __init__(self, path: Path, default_origin: str = "", strict: bool = True):
        self.path = Path(path)
        self.default_origin = default_origin
        self.strict = strict
        self.problem = ""
        self._key = None
        self._cfg = None

    def load(self):
        try:
            st = self.path.stat()
        except OSError:
            self._key, self._cfg, self.problem = None, None, "Credential-Datei fehlt"
            return None
        key = (st.st_mtime_ns, st.st_size, st.st_mode, st.st_uid)
        if key == self._key:
            return self._cfg
        self._key, self._cfg = key, None
        if self.strict and (st.st_mode & (stat.S_IRWXG | stat.S_IRWXO) or st.st_uid not in (0, os.getuid())):
            self.problem = "Credential-Datei ist für andere lesbar oder gehört nicht root bzw. dem Dienst"
            log.warning("GitHub-Anmeldung aus: %s", self.problem)
            return None
        try:
            text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            self.problem = "Credential-Datei nicht lesbar"
            return None
        self._cfg, self.problem = make_config(parse_credentials(text), self.default_origin)
        if not self._cfg:
            log.warning("GitHub-Anmeldung aus: %s", self.problem)
        return self._cfg


def source_from_env(env=os.environ) -> CredentialSource:
    """PDC_GITHUB_CREDENTIAL_FILE, sonst $CREDENTIALS_DIRECTORY/github-oauth (systemd), sonst keine."""
    origin = env.get("PDC_WEB_ORIGIN", "")
    path = env.get("PDC_GITHUB_CREDENTIAL_FILE", "").strip()
    if path:
        return FileCredentialSource(Path(path), origin, strict=True)
    creds = env.get("CREDENTIALS_DIRECTORY", "").strip()
    if creds:
        return FileCredentialSource(Path(creds) / "github-oauth", origin, strict=False)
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
