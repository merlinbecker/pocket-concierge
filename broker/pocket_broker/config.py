"""Einstellungen aus der Umgebung (``/etc/pocket-concierge/broker.env``, von setup-host.sh erzeugt).

Keine Geheimnisse in der Umgebung: Die Zugangsdaten zu OpenBao (AppRole) kommen als systemd-Credential
(``$CREDENTIALS_DIRECTORY/pocket-broker.openbao-approle``), Geheimniswerte nur aus OpenBao.
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROLE_NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
SERVICE_NAME = re.compile(r"[a-z][a-z0-9-]{0,40}")
APPROLE_CREDENTIAL = "pocket-broker.openbao-approle"


def _list(value: str) -> list[str]:
    return [v.strip() for v in re.split(r"[,\s]+", value or "") if v.strip()]


REPO_ENTRY = re.compile(r"[a-z0-9_.-]{1,100}/[a-z0-9_.-]{1,100}")   # wie github.rules.REPO_NAME, klein


def _repo_list(value: str) -> list[str]:
    """Spec 070: Komma-Liste ``owner/repo`` (klein geschrieben, ohne Dubletten); Ungültiges fällt weg."""
    out: list[str] = []
    for v in _list(value):
        v = v.lower().removesuffix(".git").strip("/")
        if REPO_ENTRY.fullmatch(v) and ".." not in v and v not in out:
            out.append(v)
    return out


@dataclass
class Config:
    data_dir: Path
    run_dir: Path
    vault_socket: str = "/run/openbao/openbao.sock"
    audit_file: str = "/var/log/openbao/audit.log"
    allowed_logins: set[str] = field(default_factory=set)
    roles: list[str] = field(default_factory=list)
    deliver_targets: list[str] = field(default_factory=lambda: ["pocket-server"])
    concierge: str = "concierge"
    allow_http_local: bool = False     # nur Tests: http://127.0.0.1 als Ziel
    credentials_dir: str = ""
    request_timeout: float = 60.0
    max_upload: int = 20 * 1024 * 1024
    max_response: int = 5 * 1024 * 1024
    rate_per_minute: int = 60
    max_open_requests: int = 10
    request_ttl_days: int = 7
    audit_days: int = 90               # Aufbewahrung des Protokolls (PKB_AUDIT_DAYS, Vorgabe 90; gilt auch für MCP)
    mcp_max_response: int = 20 * 1024 * 1024   # Spec 059: Grenze je MCP-Antwort (PKB_MCP_MAX_MB)
    mcp_timeout: float = 120.0         # Spec 059: Zeitgrenze je MCP-Aufruf beim Dienst (PKB_MCP_TIMEOUT)
    mcp_rate_per_minute: int = 120     # Spec 059: Aufrufe je Rolle und Dienst und Minute
    public_url: str = ""               # Spec 059: Adresse der Broker-Seite für den OAuth-Rückruf (sonst aus Host)
    mcp_manual_redirect: str = "http://localhost:8199/callback"   # Spec 059: Rückfall „Anmeldung über localhost“
    mcp_proposals: str = ""            # Spec 059: offene Anfragen „MCP-Dienst verbinden“ (PKB_MCP_VORSCHLAG)
    hardening: bool = False            # Härtung H1 (Spec 016): privilegierte Aktionen, Einrichtung nur mit Code
    priv_socket: str = "/run/pocket-privd/privd.sock"
    web_peer: str = ""                 # mit H1 oder Spec 065: nur Verbindungen aus dieser Identität am Web-Socket
    sites_file: str = "/etc/pocket-concierge/frontdoor/sites.json"   # Seiten der Frontdoor (Spec 017, Auswahl)
    github: bool = True                # Spec 022: GitHub über den Broker (gh.sock, Git-Gateway)
    git_port: int = 7380               # Spec 022: Git-Gateway auf 127.0.0.1
    git_timeout: float = 30 * 60       # Spec 022: Zeitgrenze je Git-Verbindung
    quarantine_max: int = 2 * 1024 ** 3   # Spec 022: Platz der Quarantäne je Push
    claude_bin: str = ""               # Spec 061: claude für „Claude neu anmelden“ (Datei oder Ordner versions/)
    github_bulk_exclude: list[str] = field(default_factory=list)   # Spec 070: im Sammel-Eintrag nicht vorausgewählt
    github_upstream: dict = field(default_factory=dict)   # nur Tests (mit allow_http_local): Host → http://127.0.0.1:…

    @property
    def db_path(self) -> Path:
        return self.data_dir / "broker.db"

    @property
    def outbox(self) -> Path:
        return self.data_dir / "outbox"

    @property
    def notify_dir(self) -> Path:
        return self.data_dir / "notify"

    @property
    def role_socket(self) -> Path:
        return self.run_dir / "role.sock"

    @property
    def web_socket(self) -> Path:
        return self.run_dir / "web.sock"

    @property
    def gh_socket(self) -> Path:
        return self.run_dir / "gh.sock"

    @property
    def git_dir(self) -> Path:
        return self.data_dir / "git"

    @property
    def attest_key(self) -> Path:
        """Spec 069: privater Ed25519-Schlüssel zum Bezeugen von Inbox-Absendern (legt setup-host.sh an)."""
        return self.data_dir / "inbox-attest.key"

    @property
    def status_file(self) -> Path:
        return self.run_dir / "status.json"

    @classmethod
    def from_env(cls, env=os.environ) -> "Config":
        def flag(name, default):
            return (env.get(name, default) or default).strip() == "1"

        hardening = flag("PKB_HARDENING", "0")
        try:
            git_port = int(env.get("PKB_GIT_PORT", "7380") or 7380)
        except ValueError:
            git_port = 7380
        upstream = {}
        if flag("PKB_ALLOW_HTTP_LOCAL", "0") and env.get("PKB_GITHUB_UPSTREAM"):
            import json
            try:
                upstream = {str(k): str(v) for k, v in json.loads(env["PKB_GITHUB_UPSTREAM"]).items()}
            except (ValueError, AttributeError):
                upstream = {}
        def number(name, default, low, high):
            try:
                v = int(env.get(name, "") or default)
            except ValueError:
                return default
            return v if low <= v <= high else default

        return cls(
            audit_days=number("PKB_AUDIT_DAYS", 90, 7, 3650),
            mcp_max_response=number("PKB_MCP_MAX_MB", 20, 1, 200) * 1024 * 1024,
            mcp_timeout=float(number("PKB_MCP_TIMEOUT", 120, 5, 900)),
            public_url=(env.get("PKB_PUBLIC_URL", "") or "").strip().rstrip("/"),
            mcp_proposals=(env.get("PKB_MCP_VORSCHLAG", "") or "").strip(),
            mcp_manual_redirect=(env.get("PKB_MCP_MANUAL_REDIRECT", "") or "http://localhost:8199/callback").strip(),
            github=flag("PKB_GITHUB", "1"),
            git_port=git_port if 1024 <= git_port <= 65535 else 7380,
            github_upstream=upstream,
            github_bulk_exclude=_repo_list(env.get("PKB_GITHUB_BULK_EXCLUDE", "")),
            hardening=hardening,
            priv_socket=env.get("PKB_PRIV_SOCKET", "/run/pocket-privd/privd.sock"),
            # H1: immer nur die Frontdoor; ohne H1 nur, wenn gesetzt (Spec 065, tailnet-tuer.env)
            web_peer=((env.get("PKB_WEB_PEER", "") or "dienst:pocket-frontdoor") if hardening
                      else env.get("PKB_WEB_PEER", "").strip()),
            data_dir=Path(env.get("PKB_DATA", "/var/lib/pocket-broker")),
            run_dir=Path(env.get("PKB_RUN", "/run/pocket-broker")),
            vault_socket=env.get("PKB_VAULT_SOCKET", "/run/openbao/openbao.sock"),
            audit_file=env.get("PKB_VAULT_AUDIT_FILE", "/var/log/openbao/audit.log"),
            allowed_logins={x.lower() for x in _list(env.get("PKB_ALLOWED_LOGINS", ""))},
            roles=[r for r in _list(env.get("PKB_ROLES", "")) if ROLE_NAME.fullmatch(r)],
            deliver_targets=[s for s in _list(env.get("PKB_DELIVER_TARGETS", "pocket-server"))
                             if SERVICE_NAME.fullmatch(s)],
            concierge=env.get("PKB_CONCIERGE_ROLE", "concierge") or "concierge",
            allow_http_local=flag("PKB_ALLOW_HTTP_LOCAL", "0"),
            credentials_dir=env.get("CREDENTIALS_DIRECTORY", ""),
            claude_bin=(env.get("PKB_CLAUDE_BIN", "") or "").strip(),
            sites_file=env.get("PKB_SITES_FILE", "/etc/pocket-concierge/frontdoor/sites.json"),
        )
