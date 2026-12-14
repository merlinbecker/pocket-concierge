"""MCP-Gateway (Spec 059): MCP-Dienste Dritter mit OAuth verbinden und für Rollen weiterreichen.

Zwei Teile:

1. **Verbinden** (nur Eigentümer auf ``/broker/``): OAuth-Metadaten entdecken (RFC 9728, RFC 8414), dynamisch
   registrieren (RFC 7591, öffentlicher Client), Anmeldung mit PKCE S256 und ``state``, Code tauschen. Client-ID,
   Access- und Refresh-Token liegen nur im Tresor (OpenBao, Name des Dienstes). In SQLite stehen nur Metadaten:
   Endpunkte, Zustand, Konto, Ablauf, letzter Fehler, bekannte Werkzeuge.
2. **Weiterreichen** (Rollen über ``role.sock``, ``POST /v1/mcp/<dienst>``): je JSON-RPC-Nachricht eine Anfrage an
   den Dienst per Streamable HTTP (Antwort JSON oder SSE), Bearer eingesetzt, ``Mcp-Session-Id`` verwaltet der
   Broker. Werkzeuge nur nach Freigabe (Liste je Freigabe); ``login``/``logout`` nie; Ressourcen und Prompts
   gesperrt. Erneuern vor Ablauf und bei 401, rotierter Refresh-Token sofort in den Tresor; ``invalid_grant`` →
   Zustand „neu verbinden“ und Hinweis an den Concierge.

Tokens erscheinen nie in Antworten, Protokoll, Hinweisen oder Fehlermeldungen.
"""
import base64
import hashlib
import json
import logging
import re
import secrets
import threading
import time
import urllib.parse
from collections import deque

import httpx

from . import proxy
from .store import clip

log = logging.getLogger("pkb.mcp")

# In Tests durch httpx.MockTransport ersetzbar; None = echtes Netz.
TRANSPORT: httpx.BaseTransport | None = None

PROTOCOL_VERSION = "2025-06-18"
CLIENT_NAME = "Pocket Concierge Broker"
TOOL_NAME = re.compile(r"[A-Za-z0-9_.-]{1,64}")
FORBIDDEN_TOOLS = frozenset({"login", "logout"})      # nie über Rollen (logout widerruft die Freigabe beim Dienst)
RESERVED_NAMES = frozenset({"einrichten", "liste", "status", "hilfe", "help",
                            "claude-anmeldung"})   # Unterbefehle von pocket-mcp; Spec 061: Tresor-Name der Claude-Anmeldung
PASS_METHODS = frozenset({"initialize", "ping", "tools/list", "tools/call"})
STRIP_CAPABILITIES = ("resources", "prompts", "completions")
PENDING_TTL = 15 * 60
MAX_PENDING = 20
SESSION_IDLE = 24 * 3600
MAX_SESSIONS = 200
REFRESH_EARLY = 120          # Sekunden vor Ablauf erneuern
MAX_REQUEST = 1024 * 1024    # eine JSON-RPC-Nachricht der Rolle
META_MAX = 256 * 1024        # Metadaten, Registrierung, Token-Antwort

# JSON-RPC-Fehlercodes des Gateways (Bereich -32000 bis -32099 ist für Server frei)
ERR_GATEWAY = -32000         # Broker/Dienst nicht verfügbar
ERR_DENIED = -32001          # keine Freigabe, gesperrt, Werkzeug nicht erlaubt
ERR_RECONNECT = -32002       # Dienst muss auf /broker/ neu verbunden werden
ERR_TOO_LARGE = -32003       # Antwort größer als die Grenze
ERR_METHOD = -32601          # Methode gesperrt
ERR_PARSE = -32700
ERR_INVALID = -32600

# Vorlagen: füllen nur Name, Server-URL und Vorbelegung der Werkzeuge
TEMPLATES = {
    "plaud": {"label": "Plaud", "name": "plaud", "server_url": "https://mcp.plaud.ai/mcp",
              "read_tools": ["list_files", "get_file", "get_note", "get_transcript", "get_current_user"],
              "whoami": "get_current_user"},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS mcp_services (
  name TEXT PRIMARY KEY, server_url TEXT NOT NULL, template TEXT, meta TEXT, state TEXT NOT NULL,
  account TEXT, expires REAL, last_error TEXT, tools TEXT, connected REAL, updated REAL, notified REAL,
  proposal TEXT, dismissed TEXT);
"""

PROPOSAL_ENTRY = re.compile(r"([a-z0-9][a-z0-9-]{0,62}):([a-z][a-z0-9-]{0,30}(?:,[a-z][a-z0-9-]{0,30})*)"
                            r"(?::(lesen|[A-Za-z0-9_.-]{1,64}(?:\+[A-Za-z0-9_.-]{1,64})*))?")

STATE_LABEL = {"neu": "nicht verbunden", "ausstehend": "Anmeldung läuft", "verbunden": "verbunden",
               "neu-verbinden": "neu verbinden nötig", "getrennt": "getrennt"}


class McpError(Exception):
    """Fehler beim Verbinden oder Weiterreichen. ``code`` wie BrokerError; ``rpc`` für die Rolle."""

    def __init__(self, code: str, message: str, rpc: int = ERR_GATEWAY):
        super().__init__(message)
        self.code = code
        self.message = message
        self.rpc = rpc


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def rpc_error(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def dumps(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def check_url(url: str, allow_http_local: bool, what: str) -> str:
    """https (in Tests auch http://127.0.0.1); ohne Zugangsdaten und Fragment."""
    u = urllib.parse.urlsplit((url or "").strip())
    if not u.hostname or u.username or u.password or u.fragment:
        raise McpError("bad_request", f"{what}: URL ungültig")
    if u.scheme == "http" and allow_http_local and u.hostname in ("127.0.0.1", "localhost"):
        pass
    elif u.scheme != "https":
        raise McpError("bad_request", f"{what}: nur https://")
    return urllib.parse.urlunsplit((u.scheme, u.netloc.lower(), u.path or "", u.query, ""))


def parse_sse(lines):
    """Ereignisse aus einem SSE-Strom: liefert den Text von ``data:`` je Ereignis."""
    data: list[str] = []
    for raw in lines:
        line = raw.rstrip("\r")
        if line == "":
            if data:
                yield "\n".join(data)
                data = []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "data":
            data.append(value)
    if data:
        yield "\n".join(data)


class Gateway:
    def __init__(self, broker):
        self.b = broker
        self.cfg = broker.cfg
        self.store = broker.store
        self.store.db.executescript(SCHEMA)
        self.pending: dict[str, dict] = {}
        self.sessions: dict[str, dict] = {}
        self.locks: dict[str, threading.Lock] = {}
        self.rate: dict[str, deque] = {}
        self.lock = threading.RLock()

    # ================= Hilfen =================

    def _client(self, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(transport=TRANSPORT, timeout=timeout or 30.0, follow_redirects=False, trust_env=False,
                            headers={"User-Agent": "pocket-broker"})

    def _row(self, name: str) -> dict | None:
        return self.store.one("SELECT * FROM mcp_services WHERE name=?", (name,))

    def _set(self, name: str, **cols) -> None:
        cols["updated"] = self.b.now()
        sets = ", ".join(f"{k}=?" for k in cols)
        self.store.x(f"UPDATE mcp_services SET {sets} WHERE name=?", (*cols.values(), name))

    def _lock_for(self, name: str) -> threading.Lock:
        with self.lock:
            return self.locks.setdefault(name, threading.Lock())

    def _vault_read(self, name: str) -> dict:
        """Eintrag im Tresor; fehlt er, ein leeres dict."""
        from .core import BrokerError
        from .vault import VaultError

        def read(n):
            try:
                return self.b.vault.read(n)
            except VaultError as e:
                if e.kind == "missing":
                    return {}
                raise
        try:
            return self.b._vault_call(read, name)
        except BrokerError as e:
            raise McpError(e.code, e.message) from None

    def _vault_write(self, name: str, data: dict) -> None:
        from .core import BrokerError
        try:
            self.b._vault_call(self.b.vault.write, name, {k: str(v) for k, v in data.items() if v not in (None, "")})
        except BrokerError as e:
            raise McpError(e.code, e.message) from None

    def _redact(self, text: str, values) -> str:
        return proxy.redact_text(text, proxy.redaction_patterns([v for v in values if v]))

    def _get_json(self, c: httpx.Client, url: str) -> dict | None:
        try:
            r = c.get(url, headers={"Accept": "application/json"})
        except httpx.HTTPError:
            return None
        if r.status_code != 200 or len(r.content) > META_MAX:
            return None
        try:
            data = r.json()
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    # ================= Anzeige =================

    @staticmethod
    def templates() -> dict:
        return {k: {kk: vv for kk, vv in v.items()} for k, v in TEMPLATES.items()}

    def public(self, row: dict) -> dict:
        tmpl = TEMPLATES.get(row.get("template") or "") or {}
        tools = json.loads(row.get("tools") or "[]")
        return {"name": row["name"], "server_url": row["server_url"], "template": row.get("template") or "",
                "state": row["state"], "state_label": STATE_LABEL.get(row["state"], row["state"]),
                "account": row.get("account") or "", "expires": row.get("expires"),
                "last_error": row.get("last_error") or "", "connected": row.get("connected"),
                "tools": [t for t in tools if t not in FORBIDDEN_TOOLS],
                "read_tools": list(tmpl.get("read_tools") or []), "updated": row.get("updated"),
                "label": tmpl.get("label") or row["name"],
                "proposal": json.loads(row["proposal"]) if row.get("proposal") and row["state"] != "verbunden"
                else None}

    def services(self) -> list[dict]:
        return [self.public(r) for r in self.store.q("SELECT * FROM mcp_services ORDER BY name")]

    def summary(self) -> dict:
        rows = self.store.q("SELECT state, proposal FROM mcp_services")
        return {"total": len(rows), "connected": sum(r["state"] == "verbunden" for r in rows),
                "reconnect": sum(r["state"] == "neu-verbinden" for r in rows),
                "proposals": sum(bool(r["proposal"]) and r["state"] != "verbunden" for r in rows)}

    # ================= Anlegen und Löschen =================

    def create(self, actor: str, data: dict) -> dict:
        from .core import BrokerError, SECRET_NAME
        template = str(data.get("template") or "").strip()
        tmpl = TEMPLATES.get(template)
        if template and not tmpl:
            raise BrokerError("bad_request", "Vorlage unbekannt")
        name = str(data.get("name") or (tmpl or {}).get("name") or "").strip()
        if not SECRET_NAME.fullmatch(name) or name in RESERVED_NAMES:
            raise BrokerError("bad_request", "Name: a–z, 0–9 und '-' (nicht einrichten, liste, status, hilfe)")
        if self.b.secret(name):
            raise BrokerError("conflict", f"Name {name} ist schon vergeben")
        try:
            url = check_url(str(data.get("server_url") or (tmpl or {}).get("server_url") or ""),
                            self.cfg.allow_http_local, "Server-URL")
        except McpError as e:
            raise BrokerError(e.code, e.message) from None
        now = self.b.now()
        self.store.x("INSERT INTO secrets(name, kind, base_url, methods, paths, header, attributes, redact_prefix, "
                     "service, credential, fields, hint, created, updated, delivered) "
                     "VALUES(?, 'mcp', ?, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, '', ?, ?, NULL)",
                     (name, url, now, now))
        self.store.x("INSERT OR REPLACE INTO mcp_services(name, server_url, template, meta, state, tools, updated) "
                     "VALUES(?, ?, ?, '{}', 'neu', '[]', ?)", (name, url, template or None, now))
        self.store.audit(actor, "mcp-dienst-angelegt", secret=name, target=url,
                         detail=f"Vorlage {template}" if template else "")
        return self.public(self._row(name))

    def forget(self, actor: str, name: str) -> None:
        """Beim Löschen des Geheimnisses: Token widerrufen (best effort), Sitzungen und Zeile entfernen."""
        if self._row(name):
            try:
                self._revoke(name)
            except Exception:   # noqa: BLE001 – Löschen geht vor
                pass
        with self.lock:
            for sid in [s for s, v in self.sessions.items() if v["name"] == name]:
                del self.sessions[sid]
            for st in [s for s, v in self.pending.items() if v["name"] == name]:
                del self.pending[st]
        self.store.x("DELETE FROM mcp_services WHERE name=?", (name,))

    # ================= Verbinden =================

    def discover(self, server_url: str) -> dict:
        """Endpunkte aus den Metadaten: erst geschützte Ressource (RFC 9728), dann Autorisierungsserver (RFC 8414)."""
        allow = self.cfg.allow_http_local
        u = urllib.parse.urlsplit(server_url)
        origin = f"{u.scheme}://{u.netloc}"
        path = u.path.rstrip("/")
        issuer = ""
        with self._client() as c:
            for url in ([origin + "/.well-known/oauth-protected-resource" + path] if path else []) + \
                       [origin + "/.well-known/oauth-protected-resource"]:
                prm = self._get_json(c, url)
                if prm and isinstance(prm.get("authorization_servers"), list) and prm["authorization_servers"]:
                    issuer = str(prm["authorization_servers"][0])
                    break
            issuer = issuer or origin
            check_url(issuer, allow, "Autorisierungsserver")
            a = urllib.parse.urlsplit(issuer)
            aorigin, apath = f"{a.scheme}://{a.netloc}", a.path.rstrip("/")
            candidates = [aorigin + "/.well-known/oauth-authorization-server" + apath]
            if apath:
                candidates += [aorigin + "/.well-known/oauth-authorization-server",
                               aorigin + "/.well-known/openid-configuration" + apath]
            candidates.append(aorigin + "/.well-known/openid-configuration")
            meta = None
            for url in candidates:
                meta = self._get_json(c, url)
                if meta and meta.get("authorization_endpoint") and meta.get("token_endpoint"):
                    break
                meta = None
        if not meta:
            raise McpError("upstream", "Keine OAuth-Metadaten beim Dienst gefunden")
        methods = meta.get("code_challenge_methods_supported")
        if not isinstance(methods, list) or "S256" not in methods:
            raise McpError("upstream", "Dienst unterstützt PKCE S256 nicht")
        out = {"issuer": str(meta.get("issuer") or issuer)}
        for key in ("authorization_endpoint", "token_endpoint", "registration_endpoint", "revocation_endpoint"):
            if meta.get(key):
                out[key] = check_url(str(meta[key]), allow, key)
        if not out.get("registration_endpoint"):
            raise McpError("upstream", "Dienst bietet keine dynamische Registrierung an")
        auth_methods = meta.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
        out["auth_methods"] = [str(m) for m in auth_methods][:10]
        return out

    def _register(self, name: str, meta: dict, redirect_uri: str) -> dict:
        method = "none" if "none" in meta["auth_methods"] else (
            "client_secret_post" if "client_secret_post" in meta["auth_methods"] else "client_secret_basic")
        body = {"client_name": CLIENT_NAME, "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                "token_endpoint_auth_method": method}
        try:
            with self._client() as c:
                r = c.post(meta["registration_endpoint"], json=body, headers={"Accept": "application/json"})
        except httpx.HTTPError as e:
            raise McpError("upstream", f"Registrierung: Dienst nicht erreichbar ({type(e).__name__})") from None
        if r.status_code not in (200, 201) or len(r.content) > META_MAX:
            raise McpError("upstream", f"Registrierung abgelehnt (HTTP {r.status_code}); "
                                       "Rückfall: Anmeldung über localhost")
        try:
            data = r.json()
        except ValueError:
            raise McpError("upstream", "Registrierung: Antwort kein JSON") from None
        client_id = str(data.get("client_id") or "")
        if not client_id or len(client_id) > 4096:
            raise McpError("upstream", "Registrierung ohne client_id")
        return {"client_id": client_id, "client_secret": str(data.get("client_secret") or ""),
                "client_auth": str(data.get("token_endpoint_auth_method") or method), "redirect_uri": redirect_uri}

    def start(self, actor: str, name: str, redirect_uri: str, grants: list | None = None,
              duration: str | None = None) -> dict:
        """Anmeldung beginnen: entdecken, ggf. registrieren, PKCE und state. Liefert die Anmelde-URL.

        ``grants`` (``[{"identity", "tools"}]``): Freigaben, die mit dem Verbinden in einem Schritt entstehen
        (offene Anfrage aus der Konfiguration, abwählbar). Sie werden hier geprüft und erst nach dem Rückruf angelegt."""
        from .core import IDENTITY, BrokerError, parse_duration
        row = self._row(name)
        if not row:
            raise BrokerError("not_found", "MCP-Dienst unbekannt")
        planned = []
        for g in grants or []:
            ident = str((g or {}).get("identity") or "")
            if not IDENTITY.fullmatch(ident):
                raise BrokerError("bad_request", "Identität: rolle:<name> oder dienst:<unit>")
            planned.append({"identity": ident, "tools": self.b._check_tools((g or {}).get("tools"))})
        if len(planned) > 20:
            raise BrokerError("bad_request", "höchstens 20 Freigaben auf einmal")
        dur = parse_duration(duration)[0] if planned else None
        if self.b.locked():
            raise BrokerError("locked", "„Alles sperren“ ist aktiv")
        try:
            meta = self.discover(row["server_url"])
            vault = self._vault_read(name)
            if vault.get("client_id") and vault.get("redirect_uri") == redirect_uri \
                    and json.loads(row["meta"] or "{}").get("issuer") == meta["issuer"]:
                reg = {k: vault.get(k, "") for k in ("client_id", "client_secret", "client_auth", "redirect_uri")}
            else:
                reg = self._register(name, meta, redirect_uri)
                keep = {k: v for k, v in vault.items() if k in ("access_token", "refresh_token", "expires_at")}
                self._vault_write(name, {**keep, **reg})
                self.store.audit(actor, "mcp-registriert", secret=name, target=meta["registration_endpoint"],
                                 detail="Rückruf " + clip(redirect_uri, 120))
        except McpError as e:
            self._set(name, last_error=clip(e.message, 200))
            self.store.audit(actor, "mcp-verbinden", secret=name, result=f"fehler: {e.code}", detail=e.message)
            raise BrokerError(e.code if e.code in ("bad_request", "upstream", "sealed", "unavailable")
                              else "upstream", e.message) from None
        verifier, challenge = pkce_pair()
        state = secrets.token_urlsafe(32)
        now = self.b.now()
        with self.lock:
            for k in [k for k, v in self.pending.items() if v["created"] + PENDING_TTL < now]:
                del self.pending[k]
            if len(self.pending) >= MAX_PENDING:
                del self.pending[min(self.pending, key=lambda k: self.pending[k]["created"])]
            self.pending[state] = {"name": name, "verifier": verifier, "redirect_uri": redirect_uri,
                                   "created": now, "actor": actor, "grants": planned, "duration": dur}
        params = {"response_type": "code", "client_id": reg["client_id"], "redirect_uri": redirect_uri,
                  "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
                  "resource": row["server_url"]}
        sep = "&" if "?" in meta["authorization_endpoint"] else "?"
        url = meta["authorization_endpoint"] + sep + urllib.parse.urlencode(params)
        self._set(name, meta=json.dumps(meta), state="ausstehend" if row["state"] != "verbunden" else row["state"],
                  last_error="")
        self.store.audit(actor, "mcp-verbinden", secret=name, result="anmeldung", target=meta["authorization_endpoint"])
        return {"authorize_url": url, "redirect_uri": redirect_uri}

    def finish(self, actor: str, state: str, code: str, error: str = "") -> str:
        """Rückruf: state prüfen (einmalig, 15 min), Code tauschen, Tokens in den Tresor. Liefert den Namen."""
        from .core import BrokerError
        with self.lock:
            p = self.pending.pop(str(state or ""), None)
        if not p or p["created"] + PENDING_TTL < self.b.now():
            self.store.audit(actor, "mcp-rückruf", result="abgelehnt: state")
            raise BrokerError("bad_request", "Anmeldung unbekannt oder abgelaufen (state); bitte neu verbinden")
        name = p["name"]
        row = self._row(name)
        if not row:
            raise BrokerError("not_found", "MCP-Dienst unbekannt")
        if error:
            msg = "Anmeldung beim Dienst abgebrochen: " + clip(error, 60)
            self._set(name, last_error=msg, state="neu" if row["state"] == "ausstehend" else row["state"])
            self.store.audit(actor, "mcp-rückruf", secret=name, result="fehler", detail=msg)
            raise BrokerError("bad_request", msg)
        code = str(code or "")
        if not code or len(code) > 4096:
            raise BrokerError("bad_request", "Code fehlt")
        meta = json.loads(row["meta"] or "{}")
        vault = self._vault_read(name)
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": p["redirect_uri"],
                "code_verifier": p["verifier"], "resource": row["server_url"]}
        try:
            tok = self._token_request(meta, vault, form)
        except McpError as e:
            self._set(name, last_error=clip(e.message, 200))
            self.store.audit(actor, "mcp-rückruf", secret=name, result=f"fehler: {e.code}", detail=e.message)
            raise BrokerError("upstream", e.message) from None
        finally:
            code = ""
        self._save_tokens(name, vault, tok)
        self._set(name, state="verbunden", connected=self.b.now(), last_error="", notified=None)
        self.store.audit(actor, "mcp-verbunden", secret=name, target=meta.get("issuer", ""))
        try:
            self.check(actor, name)
        except Exception as e:   # noqa: BLE001 – Verbindung steht, nur die Prüfung scheiterte
            self._set(name, last_error=clip(f"Prüfung: {getattr(e, 'message', type(e).__name__)}", 200))
        for g in p.get("grants") or []:     # bestätigte Freigaben der offenen Anfrage, in einem Schritt
            self.b.grant(actor, g["identity"], name, p.get("duration") or "unbefristet", mode="mcp", tools=g["tools"])
        if row.get("proposal"):
            self._set(name, proposal=None)
            self.store.audit(actor, "mcp-vorschlag", secret=name, result="bestätigt",
                             detail=f"{len(p.get('grants') or [])} Freigabe(n)")
        return name

    # ================= Offene Anfrage aus der Konfiguration =================

    def parse_proposals(self, text: str) -> tuple[dict, list[str]]:
        """``PKB_MCP_VORSCHLAG``: ``<dienst>:<rolle>[,<rolle>…][:lesen|<werkzeug>+<werkzeug>…]``, mehrere durch
        Leerzeichen oder ``;``. Ergebnis: ({dienst: [{"identity", "tools"}]}, Fehler)."""
        from .core import BrokerError
        out: dict[str, list] = {}
        errors = []
        for entry in [e for e in re.split(r"[;\s]+", text or "") if e]:
            m = PROPOSAL_ENTRY.fullmatch(entry)
            if not m:
                errors.append(f"Eintrag ungültig: {clip(entry, 60)}")
                continue
            name, roles, profile = m.group(1), m.group(2).split(","), m.group(3) or "lesen"
            row = self._row(name)
            tmpl = TEMPLATES.get(name) or TEMPLATES.get((row or {}).get("template") or "") or {}
            tools = list(tmpl.get("read_tools") or []) if profile == "lesen" else profile.split("+")
            try:
                tools = self.b._check_tools(tools)
            except BrokerError as e:
                errors.append(f"{name}: {e.message}")
                continue
            if not row and name not in TEMPLATES:
                errors.append(f"{name}: weder angelegt noch Vorlage")
                continue
            grants = out.setdefault(name, [])
            for r in roles:
                if f"rolle:{r}" not in [g["identity"] for g in grants]:
                    grants.append({"identity": f"rolle:{r}", "tools": tools})
        return out, errors

    def apply_proposals(self, text: str) -> dict:
        """Offene Anfragen „MCP-Dienst verbinden“ aus der Konfiguration anlegen, idempotent.

        Kein Eintrag, wenn der Dienst schon verbunden ist oder der Nutzer genau diesen Vorschlag abgelehnt hat;
        Vorschläge, die nicht mehr in der Konfiguration stehen, verschwinden. Ein Hinweis an den Concierge nur,
        wenn ein Vorschlag neu ist oder sich ändert."""
        wanted, errors = self.parse_proposals(text)
        for e in errors:
            log.warning("PKB_MCP_VORSCHLAG: %s", e)
            self.store.audit("broker", "mcp-vorschlag", result="ungültig", detail=e)
        created, changed = [], []
        for name, grants in wanted.items():
            row = self._row(name)
            if not row:
                self.create("broker", {"template": name})
                row = self._row(name)
                created.append(name)
            if row["state"] == "verbunden":
                if row.get("proposal"):
                    self._set(name, proposal=None)
                continue
            text_ = json.dumps({"grants": grants}, sort_keys=True)
            if row.get("proposal") == text_ or row.get("dismissed") == text_:
                continue
            self._set(name, proposal=text_)
            changed.append(name)
            who = ", ".join(f"{g['identity']} ({', '.join(g['tools'])})" for g in grants)
            self.store.audit("broker", "mcp-vorschlag", secret=name, result="offen", detail=who)
            label = (TEMPLATES.get(row.get("template") or "") or {}).get("label") or name
            self.b.notify(f"Rechte-Broker: Auf /broker/ liegt eine offene Anfrage „{label} verbinden“ mit "
                          f"vorbereiteten Freigaben für {who}. Bitte dem Nutzer eine Karte schicken: /broker/ öffnen, "
                          f"bei der Anfrage auf „Verbinden“ klicken und sich bei {label} anmelden. Die Rollen werden "
                          "danach von selbst neu gestartet, sobald sie frei sind.")
        for row in self.store.q("SELECT name FROM mcp_services WHERE proposal IS NOT NULL"):
            if row["name"] not in wanted:
                self._set(row["name"], proposal=None)
        return {"created": created, "changed": changed, "errors": errors}

    def dismiss(self, actor: str, name: str) -> None:
        """Offene Anfrage ablehnen: verschwindet und kommt mit derselben Konfiguration nicht wieder."""
        from .core import BrokerError
        row = self._row(name)
        if not row or not row.get("proposal"):
            raise BrokerError("not_found", "Keine offene Anfrage für diesen Dienst")
        self._set(name, dismissed=row["proposal"], proposal=None)
        self.store.audit(actor, "mcp-vorschlag", secret=name, result="abgelehnt")

    def finish_manual(self, actor: str, name: str, text: str) -> str:
        """Rückfall: Rückruf-URL (oder ?code=…&state=…) aus dem Browser des Nutzers einfügen."""
        from .core import BrokerError
        text = str(text or "").strip()
        if not text or len(text) > 8192:
            raise BrokerError("bad_request", "Rückruf-URL fehlt")
        query = urllib.parse.urlsplit(text).query if "://" in text else text.lstrip("?")
        q = urllib.parse.parse_qs(query)
        state = (q.get("state") or [""])[0]
        with self.lock:
            p = self.pending.get(state)
        if p and p["name"] != name:
            raise BrokerError("bad_request", "Rückruf gehört zu einem anderen Dienst")
        return self.finish(actor, state, (q.get("code") or [""])[0], (q.get("error") or [""])[0])

    def _token_request(self, meta: dict, vault: dict, form: dict) -> dict:
        form = dict(form)
        auth = None
        method = vault.get("client_auth") or "none"
        if method == "client_secret_basic" and vault.get("client_secret"):
            auth = (vault["client_id"], vault["client_secret"])
        else:
            form["client_id"] = vault.get("client_id", "")
            if method == "client_secret_post" and vault.get("client_secret"):
                form["client_secret"] = vault["client_secret"]
        try:
            with self._client() as c:
                r = c.post(meta["token_endpoint"], data=form, auth=auth, headers={"Accept": "application/json"})
        except httpx.HTTPError as e:
            raise McpError("upstream", f"Token-Endpunkt nicht erreichbar ({type(e).__name__})") from None
        finally:
            form.clear()
        try:
            data = r.json() if len(r.content) <= META_MAX else {}
        except ValueError:
            data = {}
        if r.status_code != 200 or not isinstance(data, dict) or not data.get("access_token"):
            err = str((data or {}).get("error") or f"HTTP {r.status_code}") if isinstance(data, dict) else ""
            raise McpError("invalid_grant" if err == "invalid_grant" else "upstream",
                           f"Token abgelehnt: {clip(err, 40) or r.status_code}")
        return data

    def _save_tokens(self, name: str, vault: dict, tok: dict) -> None:
        try:
            expires = self.b.now() + max(30, min(int(tok.get("expires_in") or 3600), 365 * 86400))
        except (TypeError, ValueError):
            expires = self.b.now() + 3600
        new = dict(vault)
        new["access_token"] = str(tok["access_token"])
        if tok.get("refresh_token"):
            new["refresh_token"] = str(tok["refresh_token"])   # Rotation: sofort sichern
        new["expires_at"] = str(int(expires))
        self._vault_write(name, new)
        self._set(name, expires=expires)
        new.clear()

    def refresh(self, name: str, actor: str = "broker", stale: str = "") -> dict:
        """Access-Token erneuern: vor Ablauf oder nach 401 (``stale`` = abgewiesenes Token).
        ``invalid_grant`` → neu verbinden."""
        with self._lock_for(name):
            vault = self._vault_read(name)
            current = vault.get("access_token", "")
            if current and (current != stale if stale else
                            float(vault.get("expires_at") or 0) - REFRESH_EARLY > self.b.now()):
                return vault        # inzwischen von einem anderen Aufruf erneuert
            row = self._row(name)
            if not vault.get("refresh_token"):
                self._need_reconnect(name, "kein Refresh-Token")
                raise McpError("reconnect", "Dienst neu verbinden (auf /broker/)", ERR_RECONNECT)
            meta = json.loads(row["meta"] or "{}")
            form = {"grant_type": "refresh_token", "refresh_token": vault["refresh_token"],
                    "resource": row["server_url"]}
            try:
                tok = self._token_request(meta, vault, form)
            except McpError as e:
                if e.code == "invalid_grant":
                    self._need_reconnect(name, "Erneuerung abgelehnt (invalid_grant)")
                    raise McpError("reconnect", "Dienst neu verbinden (auf /broker/)", ERR_RECONNECT) from None
                self._set(name, last_error=clip(e.message, 200))
                self.store.audit(actor, "mcp-erneuert", secret=name, result=f"fehler: {e.code}")
                raise
            self._save_tokens(name, vault, tok)
            self.store.audit(actor, "mcp-erneuert", secret=name, result="ok",
                             detail="Refresh-Token rotiert" if tok.get("refresh_token") else "")
            return self._vault_read(name)

    def _need_reconnect(self, name: str, why: str) -> None:
        vault = self._vault_read(name)
        keep = {k: v for k, v in vault.items() if k in ("client_id", "client_secret", "client_auth", "redirect_uri")}
        try:
            if keep:
                self._vault_write(name, keep)
        except McpError:
            pass
        row = self._row(name)
        self._set(name, state="neu-verbinden", last_error=why, expires=None)
        self.store.audit("broker", "mcp-neu-verbinden", secret=name, detail=why)
        if row and not row.get("notified"):
            self._set(name, notified=self.b.now())
            self.b.notify(f"Rechte-Broker: Der MCP-Dienst „{name}“ muss neu verbunden werden ({why}). "
                          "Rollen bekommen bis dahin einen Fehler. Bitte dem Nutzer eine Karte schicken: "
                          "auf /broker/ im Bereich „MCP-Dienste“ auf „Neu verbinden“ klicken und beim Dienst anmelden.")

    def _revoke(self, name: str) -> bool:
        row = self._row(name)
        meta = json.loads((row or {}).get("meta") or "{}")
        vault = self._vault_read(name)
        token = vault.get("refresh_token") or vault.get("access_token")
        if not meta.get("revocation_endpoint") or not token:
            return False
        form = {"token": token, "token_type_hint": "refresh_token" if vault.get("refresh_token") else "access_token",
                "client_id": vault.get("client_id", "")}
        try:
            with self._client(10) as c:
                r = c.post(meta["revocation_endpoint"], data=form)
            return r.status_code in (200, 204)
        except httpx.HTTPError:
            return False
        finally:
            form.clear()

    def disconnect(self, actor: str, name: str, revoke: bool = True) -> dict:
        """Trennen: optional beim Dienst widerrufen, Tokens im Tresor löschen (Registrierung bleibt)."""
        from .core import BrokerError
        if not self._row(name):
            raise BrokerError("not_found", "MCP-Dienst unbekannt")
        revoked = False
        if revoke:
            try:
                revoked = self._revoke(name)
            except McpError:
                revoked = False
        vault = self._vault_read(name)
        keep = {k: v for k, v in vault.items() if k in ("client_id", "client_secret", "client_auth", "redirect_uri")}
        try:
            if keep:
                self._vault_write(name, keep)
            else:
                self.b._vault_call(self.b.vault.delete, name)
        except McpError as e:
            raise BrokerError(e.code, e.message) from None
        with self.lock:
            for sid in [s for s, v in self.sessions.items() if v["name"] == name]:
                del self.sessions[sid]
        self._set(name, state="getrennt", expires=None, account="", last_error="")
        self.store.audit(actor, "mcp-getrennt", secret=name, result="widerrufen" if revoked else "lokal")
        return {"revoked": revoked}

    def check(self, actor: str, name: str) -> dict:
        """Verbindung prüfen: Werkzeuge lesen und (falls die Vorlage eines nennt) das Konto anzeigen."""
        from .core import BrokerError
        row = self._row(name)
        if not row:
            raise BrokerError("not_found", "MCP-Dienst unbekannt")
        try:
            sess = self._new_session(name, None)
            res = self._rpc(name, sess, {"jsonrpc": "2.0", "id": "pkb-tools", "method": "tools/list", "params": {}})
            tools = [str(t.get("name")) for t in ((res.get("result") or {}).get("tools") or [])
                     if isinstance(t, dict) and TOOL_NAME.fullmatch(str(t.get("name") or ""))][:200]
            account = ""
            who = (TEMPLATES.get(row.get("template") or "") or {}).get("whoami")
            if who and who in tools:
                r2 = self._rpc(name, sess, {"jsonrpc": "2.0", "id": "pkb-who", "method": "tools/call",
                                            "params": {"name": who, "arguments": {}}})
                account = self._account_text(r2.get("result") or {})
        except McpError as e:
            self._set(name, last_error=clip(e.message, 200))
            raise BrokerError("upstream" if e.code not in ("reconnect", "sealed") else e.code, e.message) from None
        self._set(name, tools=json.dumps(tools), account=account, last_error="")
        self.store.audit(actor, "mcp-geprüft", secret=name, result="ok", detail=f"{len(tools)} Werkzeuge")
        return self.public(self._row(name))

    @staticmethod
    def _account_text(result: dict) -> str:
        texts = [c.get("text", "") for c in (result.get("content") or []) if isinstance(c, dict)]
        text = " ".join(t for t in texts if isinstance(t, str)).strip()
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                inner = data.get("data") if isinstance(data.get("data"), dict) else data
                for key in ("email", "name", "nickname", "username", "id"):
                    if inner.get(key):
                        return clip(inner[key], 80)
        except ValueError:
            pass
        return clip(text, 80)

    # ================= Weiterreichen =================

    def allowed(self, identity: str) -> list[dict]:
        """MCP-Dienste mit aktiver Freigabe für diese Identität (für pocket-mcp einrichten)."""
        self.b.expire()
        out = []
        for g in self.store.q("SELECT * FROM grants WHERE identity=? AND mode='mcp' AND state='active' "
                              "ORDER BY secret", (identity,)):
            row = self._row(g["secret"])
            if row:
                out.append({"name": g["secret"], "tools": json.loads(g.get("tools") or "[]"),
                            "state": row["state"], "expires": g["expires"]})
        return out

    def _new_session(self, name: str, init: dict | None) -> dict:
        """Upstream-Sitzung: initialize + notifications/initialized. Ergebnis ohne Rollenbezug."""
        params = (init or {}).get("params") or {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                                "clientInfo": {"name": "pocket-broker", "version": "1"}}
        sess = {"name": name, "upstream": "", "version": params.get("protocolVersion") or PROTOCOL_VERSION,
                "init": {"params": params}, "last": self.b.now()}
        msg = {"jsonrpc": "2.0", "id": (init or {}).get("id", "pkb-init"), "method": "initialize", "params": params}
        res = self._rpc(name, sess, msg, initializing=True)
        version = ((res.get("result") or {}).get("protocolVersion")) or sess["version"]
        sess["version"] = str(version)[:20]
        sess["init_result"] = res
        self._rpc(name, sess, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        return sess

    def _token(self, name: str) -> str:
        vault = self._vault_read(name)
        if not vault.get("access_token"):
            row = self._row(name)
            if row and row["state"] == "verbunden":
                self._need_reconnect(name, "Token fehlt im Tresor")
            raise McpError("reconnect", "Dienst nicht verbunden (auf /broker/ verbinden)", ERR_RECONNECT)
        if float(vault.get("expires_at") or 0) - REFRESH_EARLY <= self.b.now():
            vault = self.refresh(name)
        return vault.get("access_token", "")

    def _rpc(self, name: str, sess: dict, msg: dict, initializing: bool = False, retried: bool = False) -> dict:
        """Eine Nachricht an den Dienst. Antwort als dict (bei Notifications ``{}``)."""
        row = self._row(name)
        token = self._token(name)
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream",
                   "Content-Type": "application/json"}
        if sess.get("upstream"):
            headers["Mcp-Session-Id"] = sess["upstream"]
        if not initializing:
            headers["MCP-Protocol-Version"] = sess.get("version") or PROTOCOL_VERSION
        body = dumps(msg)
        msg_id = msg.get("id")
        limit = self.cfg.mcp_max_response
        deadline = time.monotonic() + self.cfg.mcp_timeout
        patterns = proxy.redaction_patterns([token])
        try:
            with self._client(self.cfg.mcp_timeout) as c:
                with c.stream("POST", row["server_url"], headers=headers, content=body) as r:
                    status = r.status_code
                    ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
                    if initializing and r.headers.get("mcp-session-id"):
                        sid = r.headers["mcp-session-id"]
                        if len(sid) <= 512 and sid.isprintable():
                            sess["upstream"] = sid
                    unauthorized = status == 401 and not retried
                    lost = status == 404 and bool(sess.get("upstream")) and not initializing and not retried
                    if not unauthorized and not lost:
                        result = self._read_response(r, status, ctype, msg_id, limit, deadline)
        except httpx.TimeoutException:
            raise McpError("timeout", "Zeitlimit beim Dienst überschritten") from None
        except httpx.HTTPError as e:
            raise McpError("upstream", proxy.redact_text(f"Dienst nicht erreichbar ({type(e).__name__})",
                                                         patterns)) from None
        finally:
            headers.clear()
        used, token = token, ""
        if unauthorized:
            self.refresh(name, stale=used)
            used = ""
            return self._rpc(name, sess, msg, initializing, retried=True)
        used = ""
        if lost:
            # Sitzung beim Dienst abgelaufen: neu aufbauen und einmal wiederholen
            fresh = self._new_session(name, sess.get("init"))
            sess.update(upstream=fresh["upstream"], version=fresh["version"])
            return self._rpc(name, sess, msg, retried=True)
        return result

    def _read_response(self, r: httpx.Response, status: int, ctype: str, msg_id, limit: int, deadline: float) -> dict:
        if msg_id is None:                       # Notification oder Antwort der Rolle
            if status in (200, 202, 204):
                return {}
            raise McpError("upstream", f"Dienst antwortet mit HTTP {status}")
        size = 0
        if ctype == "text/event-stream" and status == 200:
            def lines():
                nonlocal size
                for line in r.iter_lines():
                    size += len(line) + 1
                    if size > limit:
                        raise McpError("too_large", f"Antwort größer als {limit // (1024 * 1024)} MB", ERR_TOO_LARGE)
                    if time.monotonic() > deadline:
                        raise McpError("timeout", "Zeitlimit beim Dienst überschritten")
                    yield line
            for data in parse_sse(lines()):
                try:
                    obj = json.loads(data)
                except ValueError:
                    continue
                if isinstance(obj, dict) and obj.get("id") == msg_id and ("result" in obj or "error" in obj):
                    obj["_size"] = size
                    return obj
                # Fortschritt, Log-Meldungen und Anfragen des Dienstes reicht das Gateway nicht weiter (Annahme)
            raise McpError("upstream", "Dienst hat die Antwort nicht geliefert")
        chunks = []
        for chunk in r.iter_bytes():
            size += len(chunk)
            if size > limit:
                raise McpError("too_large", f"Antwort größer als {limit // (1024 * 1024)} MB", ERR_TOO_LARGE)
            if time.monotonic() > deadline:
                raise McpError("timeout", "Zeitlimit beim Dienst überschritten")
            chunks.append(chunk)
        raw = b"".join(chunks)
        try:
            obj = json.loads(raw) if raw else None
        except ValueError:
            obj = None
        if isinstance(obj, dict) and ("result" in obj or "error" in obj):
            obj["id"] = msg_id
            obj["_size"] = size
            return obj
        if status >= 400:
            raise McpError("upstream", f"Dienst antwortet mit HTTP {status}")
        raise McpError("upstream", "Antwort des Dienstes ist kein JSON-RPC")

    def handle(self, identity: str, name: str, raw: bytes, sid: str) -> tuple[int, bytes, str]:
        """Eine JSON-RPC-Nachricht der Rolle. Ergebnis: (HTTP-Status, Body, Sitzungs-ID des Brokers).

        Fehler gehen als JSON-RPC-Fehler mit der ID der Anfrage zurück (HTTP 200); Notifications ohne Antwort (202).
        """
        started = time.monotonic()
        try:
            msg = json.loads(raw)
        except ValueError:
            return 200, dumps(rpc_error(None, ERR_PARSE, "JSON ungültig")), sid
        if isinstance(msg, list):
            return 200, dumps(rpc_error(None, ERR_INVALID, "Batches werden nicht unterstützt")), sid
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return 200, dumps(rpc_error(None, ERR_INVALID, "JSON-RPC 2.0 erwartet")), sid
        method = msg.get("method")
        msg_id = msg.get("id")
        is_request = isinstance(method, str) and "id" in msg
        if not isinstance(method, str):
            return 202, b"", sid            # Antwort der Rolle auf eine Anfrage des Dienstes: nicht unterstützt
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        tool = str(params.get("name") or "") if method == "tools/call" else ""
        target = f"{clip(method, 40)} {clip(tool, 64)}".strip()

        def deny(code: str, rpc: int, message: str, audit: bool = True):
            if audit:
                self.store.audit(identity, "mcp-aufruf", secret=name, target=target, result=f"abgelehnt: {code}")
            if not is_request:
                return 202, b"", sid
            return 200, dumps(rpc_error(msg_id, rpc, message)), sid

        if self.b.locked():
            return deny("locked", ERR_DENIED, "„Alles sperren“ ist aktiv")
        row = self._row(name)
        s = self.b.secret(name)
        if not row or not s or s["kind"] != "mcp":
            return deny("not_found", ERR_DENIED, "MCP-Dienst unbekannt")
        grant = self.b._active(identity, name, "mcp")
        if not grant:
            return deny("no_grant", ERR_DENIED, "Keine Freigabe für diesen MCP-Dienst (Freigabe auf /broker/)")
        allowed = set(json.loads(grant.get("tools") or "[]")) - FORBIDDEN_TOOLS
        if method.startswith("notifications/"):
            pass
        elif method not in PASS_METHODS:
            return deny("method", ERR_METHOD, f"Methode {clip(method, 40)} ist über das Gateway gesperrt")
        if method == "tools/call" and (tool not in allowed or tool in FORBIDDEN_TOOLS):
            return deny("tool", ERR_DENIED, f"Werkzeug {clip(tool, 64)} ist nicht freigegeben")
        if row["state"] != "verbunden":
            return deny("reconnect", ERR_RECONNECT, "MCP-Dienst ist nicht verbunden (auf /broker/ verbinden)")
        q = self.rate.setdefault(f"{identity}|{name}", deque())
        now = self.b.now()
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= self.cfg.mcp_rate_per_minute:
            return deny("rate_limited", ERR_DENIED, "Zu viele Aufrufe je Minute")
        q.append(now)

        sess = None
        with self.lock:
            for k in [k for k, v in self.sessions.items() if v["last"] + SESSION_IDLE < now]:
                del self.sessions[k]
            cur = self.sessions.get(sid or "")
            if cur and cur["identity"] == identity and cur["name"] == name:
                sess = cur
        try:
            if method == "initialize":
                fresh = self._new_session(name, {"id": msg_id, "params": params})
                sid = secrets.token_urlsafe(24)
                fresh.update(identity=identity, last=now)
                self._keep(sid, fresh)
                res = dict(fresh.pop("init_result"))
                caps = (res.get("result") or {}).get("capabilities")
                if isinstance(caps, dict):
                    for k in STRIP_CAPABILITIES:     # Ressourcen und Prompts sind gesperrt (Annahme der Spec)
                        caps.pop(k, None)
                self.store.audit(identity, "mcp-sitzung", secret=name, target="initialize",
                                 result="ok", detail=f"Protokoll {fresh['version']}")
                return 200, self._out(name, res, msg_id), sid
            if sess is None:
                if method == "notifications/initialized":
                    return 202, b"", sid
                sess = self._new_session(name, None)
                sid = secrets.token_urlsafe(24)
                sess.update(identity=identity, last=now)
                sess.pop("init_result", None)
                self._keep(sid, sess)
            if method == "notifications/initialized":
                return 202, b"", sid     # schon beim initialize an den Dienst geschickt
            sess["last"] = now
            res = self._rpc(name, sess, msg)
            if not is_request:
                return 202, b"", sid
            if method == "tools/list" and isinstance(res.get("result"), dict):
                tools = res["result"].get("tools")
                if isinstance(tools, list):
                    res["result"]["tools"] = [t for t in tools if isinstance(t, dict)
                                              and t.get("name") in allowed and t.get("name") not in FORBIDDEN_TOOLS]
            body = self._out(name, res, msg_id)
            if method == "tools/call":
                is_error = isinstance(res.get("result"), dict) and res["result"].get("isError") is True
                result = "fehler: dienst" if "error" in res else ("werkzeug-fehler" if is_error else "ok")
                self._audit_call(identity, name, target, result, len(body), started, params)
            return 200, body, sid
        except McpError as e:
            if method == "tools/call":
                self._audit_call(identity, name, target, f"fehler: {e.code}", 0, started, params)
            if not is_request:
                return 202, b"", sid
            return 200, dumps(rpc_error(msg_id, e.rpc, e.message)), sid

    def _keep(self, sid: str, sess: dict) -> None:
        with self.lock:
            if len(self.sessions) >= MAX_SESSIONS:
                del self.sessions[min(self.sessions, key=lambda k: self.sessions[k]["last"])]
            self.sessions[sid] = sess

    def _out(self, name: str, res: dict, msg_id) -> bytes:
        res.pop("_size", None)
        res["jsonrpc"] = "2.0"
        res["id"] = msg_id
        body = dumps({k: res[k] for k in ("jsonrpc", "id", "result", "error") if k in res})
        vault = self._vault_read(name)
        secrets_ = [vault.get("access_token", ""), vault.get("refresh_token", ""), vault.get("client_secret", "")]
        vault.clear()
        values = [v for v in secrets_ if v and len(v) >= 8]
        if values and any(v.encode() in body for v in values):
            body = proxy.redact_bytes(body, proxy.redaction_patterns(values))
        return body

    def _audit_call(self, identity, name, target, result, size, started, params) -> None:
        ms = int((time.monotonic() - started) * 1000)
        args = params.get("arguments")
        text = json.dumps(args, ensure_ascii=False, separators=(",", ":")) if args else ""
        self.store.audit(identity, "mcp-aufruf", secret=name, target=target, result=result, size=size,
                         detail=f"{ms} ms" + (f"; {clip(text, 120)}" if text else ""))
