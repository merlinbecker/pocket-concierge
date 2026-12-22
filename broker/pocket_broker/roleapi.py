"""Rollen-Schnittstelle: kleines HTTP über den Unix-Socket ``/run/pocket-broker/role.sock``.

Standardbibliothek statt uvicorn, weil die Identität am Socket hängt (SO_PEERCRED je Verbindung).
Jede Verbindung beantwortet genau eine Anfrage. Endpunkte (contracts/role-api.md):

    GET  /v1/status                 Tresor und Sperre
    GET  /v1/list                   eigene Freigaben und Anfragen, Namen der Geheimnisse
    POST /v1/request                {"secret", "purpose", "duration"}
    POST /v1/http                   Kopfzeilen X-PKB-Secret, X-PKB-Method, X-PKB-Target, X-PKB-Headers (JSON);
                                    Body = Request-Body; Antwort: X-PKB-Status, X-PKB-Upstream-Headers, Body
    POST /v1/priv/request           {"action", "params", "purpose"} privilegierte Aktion (nur mit Härtung H1)
    GET  /v1/priv                   eigene privilegierte Anfragen und Freigaben
    GET  /v1/priv/<id>              eine eigene Anfrage mit Ergebnis
    POST /v1/admin/lock             nur root (pocket-broker lock)
    GET  /v1/github/status          Spec 022: Identität, Token vorhanden, eigene Repos, Arbeitskontext
    POST /v1/github/repo-request    {"repo", "purpose", "profile"}
    POST /v1/github/context         {"purpose", "repo"?} Arbeitskontext (4 Stunden)
    GET  /v1/github/requests        eigene Freigabe-Anfragen
    GET  /v1/github/requests/<id>   Zustand, ``?wait=<s>`` wartet höchstens 60 s
    POST /v1/github/requests/<id>/purpose   {"purpose"} Zweck nachreichen
    POST /v1/github/probe           {"ok", "detail"} Ergebnis von pocket-github probe
    GET  /v1/mcp                    Spec 059: eigene MCP-Dienste mit Werkzeugen (root: ``?rolle=<name>``)
    POST /v1/inbox/attest           Spec 069: {"to", "id", "sha256"} → {"sender", "at", "attest"}; den Absender
                                    bestimmt der Broker am Socket, Angaben des Aufrufers zählen nicht
    POST /v1/mcp/<dienst>           Spec 059: eine JSON-RPC-Nachricht; Kopfzeile X-PKB-MCP-Session hin und zurück;
                                    200 mit JSON-RPC-Antwort (auch Fehler) oder 202 ohne Body

Fehler: JSON ``{"error": code, "message": text}`` mit Kopfzeile ``X-PKB-Error``.
"""
import json
import logging
import os
import socketserver
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler

from . import peer as peerlib
from .core import Broker, BrokerError

log = logging.getLogger("pkb.role")

MAX_JSON = 64 * 1024


class RoleHandler(BaseHTTPRequestHandler):
    server_version = "pocket-broker"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    broker: Broker = None            # gesetzt von make_server
    identify = staticmethod(peerlib.from_socket)

    def log_message(self, fmt, *args):   # kein Zugriffsprotokoll mit Pfaden oder Kopfzeilen
        return

    # ---------- Antworten ----------

    def _send(self, status: int, body: bytes, headers: dict[str, str] | None = None,
              ctype: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self.close_connection = True

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode())

    def _error(self, err: BrokerError) -> None:
        self._send(err.status, json.dumps({"error": err.code, "message": err.message}, ensure_ascii=False).encode(),
                   {"X-PKB-Error": err.code})

    def _body(self, limit: int) -> bytes:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BrokerError("bad_request", "Content-Length ungültig") from None
        if n < 0:
            raise BrokerError("bad_request", "Content-Length ungültig")
        if n > limit:
            raise BrokerError("too_large", f"Body größer als {limit} Bytes")
        data = b""
        while len(data) < n:
            chunk = self.rfile.read(min(65536, n - len(data)))
            if not chunk:
                break
            data += chunk
        return data

    def _json_body(self) -> dict:
        try:
            data = json.loads(self._body(MAX_JSON) or b"{}")
        except ValueError:
            raise BrokerError("bad_request", "JSON erwartet") from None
        if not isinstance(data, dict):
            raise BrokerError("bad_request", "JSON-Objekt erwartet")
        return data

    # ---------- Ablauf ----------

    def _handle(self) -> None:
        try:
            who = self.identify(self.connection)
        except OSError:
            return self._error(BrokerError("forbidden", "Aufrufer nicht erkennbar"))
        try:
            self._route(who)
        except BrokerError as e:
            self._error(e)
        except Exception:   # nie Details (könnten Werte enthalten) nach außen
            log.exception("Fehler in der Rollen-Schnittstelle")
            self._error(BrokerError("unavailable", "interner Fehler im Broker"))

    def do_GET(self):
        self._handle()

    def do_POST(self):
        self._handle()

    def _route(self, who: peerlib.Peer) -> None:
        b = self.broker
        path = self.path.split("?", 1)[0]
        if self.command == "GET" and path == "/v1/status":
            st = b.status()
            return self._json(200, {"identity": who.identity, "vault": st["vault"], "locked": st["locked"],
                                    "sealed_since": st["sealed_since"]})
        if self.command == "GET" and path == "/v1/list":
            return self._json(200, {
                "identity": who.identity,
                "secrets": [{"name": s["name"], "kind": s["kind"], "methods": s["methods"], "paths": s["paths"],
                             "attributes": sorted(s["attributes"])} for s in b.secrets() if s["kind"] == "http"],
                "grants": [{k: g[k] for k in ("id", "secret", "mode", "expires", "state")}
                           for g in b.grants(who.identity)],
                "requests": [{k: r[k] for k in ("id", "secret", "duration", "state", "reason", "created")}
                             for r in b.requests(who.identity)[:20]],
            })
        if self.command == "POST" and path == "/v1/request":
            data = self._json_body()
            return self._json(200, b.create_request(who.identity, str(data.get("secret") or ""),
                                                    str(data.get("purpose") or ""), data.get("duration")))
        if self.command == "POST" and path == "/v1/http":
            return self._http(who)
        if self.command == "POST" and path == "/v1/priv/request":
            data = self._json_body()
            return self._json(200, b.priv.request(who.identity, data.get("action"), data.get("params", []),
                                                  data.get("purpose")))
        if self.command == "GET" and path == "/v1/priv":
            b.priv._need()
            return self._json(200, {
                "identity": who.identity,
                "requests": [{k: r[k] for k in ("id", "action", "params", "state", "hash", "created", "exit_code")}
                             for r in b.priv.requests(who.identity, 20)],
                "grants": [{k: g[k] for k in ("id", "action", "hash", "expires")} for g in b.priv.grants(who.identity)],
            })
        if self.command == "GET" and path.startswith("/v1/priv/"):
            rid = path.rsplit("/", 1)[1]
            if not rid.isdigit() or len(rid) > 12:
                raise BrokerError("bad_request", "Nummer der Anfrage erwartet")
            return self._json(200, b.priv.get(who.identity, int(rid)))
        if self.command == "POST" and path == "/v1/inbox/attest":
            return self._attest(who)
        if path.startswith("/v1/github/"):
            return self._github(who, path)
        if path == "/v1/mcp" or path.startswith("/v1/mcp/"):
            return self._mcp(who, path)
        if self.command == "POST" and path == "/v1/admin/lock":
            self._body(MAX_JSON)     # Body erst lesen: sonst bricht der Client beim Senden ab (Broken pipe)
            if who.uid != 0:
                raise BrokerError("forbidden", "nur root (sudo pocket-broker …)")
            b.set_lock("admin", True)
            return self._json(200, {"ok": True})
        raise BrokerError("not_found", "unbekannter Endpunkt")

    def _github(self, who: peerlib.Peer, path: str) -> None:
        gh = self.broker.github
        if self.command == "GET" and path == "/v1/github/status":
            st = gh.status(who.identity)
            st["vault"] = self.broker.vault_state(login=False).state
            st["locked"] = self.broker.locked()
            return self._json(200, st)
        if self.command == "POST" and path == "/v1/github/repo-request":
            data = self._json_body()
            return self._json(200, gh.request_repo(who.identity, str(data.get("repo") or ""),
                                                   str(data.get("purpose") or ""), str(data.get("profile") or "arbeiten")))
        if self.command == "POST" and path == "/v1/github/context":
            data = self._json_body()
            return self._json(200, gh.set_context(who.identity, str(data.get("purpose") or ""),
                                                  str(data.get("repo") or "") or None))
        if self.command == "GET" and path == "/v1/github/requests":
            return self._json(200, {"identity": who.identity, "requests": gh.requests(who.identity, limit=30)})
        if self.command == "POST" and path == "/v1/github/probe":
            data = self._json_body()
            return self._json(200, gh.record_probe(who.identity, data.get("ok") is True, str(data.get("detail") or "")))
        parts = path.split("/")
        if len(parts) >= 5 and parts[3] == "requests" and parts[4].isdigit() and len(parts[4]) <= 12:
            rid = int(parts[4])
            if self.command == "GET" and len(parts) == 5:
                query = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                try:
                    wait = float((query.get("wait") or ["0"])[0])
                except ValueError:
                    raise BrokerError("bad_request", "wait: Sekunden") from None
                return self._json(200, gh.wait(who.identity, rid, wait) if wait > 0 else gh.request(who.identity, rid))
            if self.command == "POST" and len(parts) == 6 and parts[5] == "purpose":
                data = self._json_body()
                return self._json(200, gh.set_purpose(who.identity, rid, str(data.get("purpose") or "")))
        raise BrokerError("not_found", "unbekannter Endpunkt")

    def _attest(self, who: peerlib.Peer) -> None:
        """Spec 069: Absender eines Inbox-Auftrags bezeugen (Ed25519). Geht auch bei versiegeltem Tresor."""
        from .attest import AttestError
        data = self._json_body()
        try:
            res = self.broker.attest.sign(who.identity, str(data.get("to") or ""), str(data.get("id") or ""),
                                          str(data.get("sha256") or ""))
        except AttestError as e:
            raise BrokerError(e.code, e.message) from None
        return self._json(200, res)

    def _mcp(self, who: peerlib.Peer, path: str) -> None:
        """Spec 059: MCP-Gateway. Die Rolle erkennt der Broker am Socket; Angaben des Aufrufers zählen nicht."""
        from .mcp import MAX_REQUEST
        from .config import ROLE_NAME
        mcp = self.broker.mcp
        if self.command == "GET" and path == "/v1/mcp":
            query = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            identity = who.identity
            role = (query.get("rolle") or [""])[0]
            if role:
                # pocket-update (root) richtet .mcp.json für jede Rolle ein; nur root darf fremde Rollen abfragen
                if who.uid != 0 or not ROLE_NAME.fullmatch(role):
                    raise BrokerError("forbidden", "?rolle= nur für root")
                identity = f"rolle:{role}"
            return self._json(200, {"identity": identity, "services": mcp.allowed(identity)})
        name = path[len("/v1/mcp/"):]
        if self.command != "POST" or not name or "/" in name or len(name) > 63:
            raise BrokerError("not_found", "unbekannter Endpunkt")
        raw = self._body(MAX_REQUEST)
        sid = self.headers.get("X-PKB-MCP-Session", "")[:64]
        status, body, sid = mcp.handle(who.identity, name, raw, sid)
        headers = {"X-PKB-MCP-Session": sid} if sid else {}
        self._send(status, body, headers)

    def _http(self, who: peerlib.Peer) -> None:
        name = self.headers.get("X-PKB-Secret", "")
        method = self.headers.get("X-PKB-Method", "")
        target = self.headers.get("X-PKB-Target", "")
        try:
            role_headers = json.loads(self.headers.get("X-PKB-Headers") or "{}")
        except ValueError:
            raise BrokerError("bad_request", "X-PKB-Headers: JSON-Objekt erwartet") from None
        if not isinstance(role_headers, dict):
            raise BrokerError("bad_request", "X-PKB-Headers: JSON-Objekt erwartet")
        body = self._body(self.broker.cfg.max_upload)
        res = self.broker.use_http(who.identity, name, method, target, {str(k): str(v) for k, v in role_headers.items()},
                                   body)
        headers = {"X-PKB-Status": str(res.status),
                   "X-PKB-Upstream-Headers": json.dumps(res.headers, ensure_ascii=True)[:8000],
                   "X-PKB-Truncated": "1" if res.truncated else "0"}
        self._send(200, res.body, headers, ctype=res.headers.get("content-type", "application/octet-stream"))


class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(broker: Broker, path: str, mode: int = 0o666, handler=RoleHandler) -> UnixServer:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    cls = type("BoundRoleHandler", (handler,), {"broker": broker})
    srv = UnixServer(path, cls)
    os.chmod(path, mode)
    return srv


def serve_in_thread(srv: UnixServer) -> threading.Thread:
    t = threading.Thread(target=srv.serve_forever, name="role-api", daemon=True)
    t.start()
    return t

