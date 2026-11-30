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
    POST /v1/admin/passkey-reset    nur root (pocket-broker passkey-reset); mit H1 nur root außerhalb einer Rolle
    POST /v1/admin/setup-code       nur root außerhalb einer Rolle (pocket-broker setup-code, Härtung H1)

Fehler: JSON ``{"error": code, "message": text}`` mit Kopfzeile ``X-PKB-Error``.
"""
import json
import logging
import os
import socketserver
import threading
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
        if self.command == "POST" and path in ("/v1/admin/lock", "/v1/admin/passkey-reset", "/v1/admin/setup-code"):
            self._body(MAX_JSON)     # Body erst lesen: sonst bricht der Client beim Senden ab (Broken pipe)
            if who.uid != 0:
                raise BrokerError("forbidden", "nur root (sudo pocket-broker …)")
            if path.endswith("lock"):
                b.set_lock("admin", True)
                return self._json(200, {"ok": True})
            # Mit H1 kann eine Rolle per sudo-Allowlist uid 0 haben, bleibt aber in ihrer cgroup.
            if (b.cfg.hardening or path.endswith("setup-code")) and who.identity != "admin":
                raise BrokerError("forbidden", "nur root am Terminal (Admin-Kennung), nicht aus einer Rolle")
            if path.endswith("setup-code"):
                return self._json(200, {"ok": True, **b.new_setup_code("admin")})
            return self._json(200, {"ok": True, "removed": b.reset_passkeys("admin")})
        raise BrokerError("not_found", "unbekannter Endpunkt")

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

