"""API-Eingang für ``gh``: Klartext-HTTP über ``/run/pocket-broker/gh.sock`` (``http_unix_socket``, FR-030 bis FR-034).

``gh`` schickt jeden Request im Klartext an diesen Socket; das Ziel steht in ``Host``. Der Broker erkennt die Rolle
(``SO_PEERCRED`` und cgroup), verwirft ``Authorization`` und ``Cookie`` der Rolle, ordnet den Aufruf einer Aktion
zu, prüft die Regeln und ruft GitHub per HTTPS auf:

- ``api.github.com``, ``uploads.github.com``: mit Token; Antwort gepuffert und bereinigt (Token, Kodierungen,
  Präfixe), Rechteangaben des Tokens entfernt (die Rolle kennt den Rechteumfang nicht).
- Inhalts-Hosts (Ziele von Weiterleitungen für Logs, Artefakte, Archive): nur GET/HEAD, **ohne** Token, gestreamt.
- alle anderen Hosts: 403.

Weiterleitungen folgt der Broker nie; ``gh`` folgt ihnen selbst, wieder über diesen Socket. Angehaltene und
abgelehnte Aufrufe antworten im Format von GitHub, damit ``gh`` die Meldung zeigt.
"""
import json
import logging
import os
import socketserver
import threading
from http.server import BaseHTTPRequestHandler

from .. import peer as peerlib
from . import graphql, httpio, rules, upstream
from .rules import Action

log = logging.getLogger("pkb.github.api")

MAX_BODY = 100 * 1024 * 1024        # Uploads (Release-Dateien) gehen ohnehin zur Freigabe
MAX_RESPONSE = 64 * 1024 * 1024     # API-Antworten werden zur Bereinigung gepuffert
DOC = "pocket-github status"


class GhHandler(BaseHTTPRequestHandler):
    server_version = "pocket-broker"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    broker = None
    identify = staticmethod(peerlib.from_socket)

    def log_message(self, fmt, *args):   # kein Zugriffsprotokoll mit Pfaden oder Kopfzeilen
        return

    def address_string(self):
        return "gh.sock"

    # ---------- Antworten ----------

    def _send(self, status: int, body: bytes, headers=(), ctype: str = "application/json; charset=utf-8"):
        self.send_response(status)
        sent = {k.lower() for k, _ in headers}
        for k, v in headers:
            self.send_header(k, v)
        if "content-type" not in sent:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self.close_connection = True

    def _gh_error(self, status: int, message: str, graphql_req: bool = False):
        text = f"Pocket-Broker: {message}"
        if graphql_req:
            body = {"data": None, "errors": [{"type": "FORBIDDEN", "message": text}]}
            return self._send(200 if status == 403 else status, json.dumps(body, ensure_ascii=False).encode())
        body = {"message": text, "documentation_url": DOC}
        self._send(status, json.dumps(body, ensure_ascii=False).encode())

    # ---------- Ablauf ----------

    def do_GET(self):
        self._handle()

    do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_GET

    def _handle(self):
        from ..core import BrokerError
        try:
            who = self.identify(self.connection)
        except OSError:
            return self._gh_error(403, "Aufrufer nicht erkennbar")
        host = (self.headers.get("Host") or "").split(":", 1)[0].strip().lower().rstrip(".")
        try:
            body = httpio.read_body(self.rfile, self.headers, MAX_BODY)
        except httpio.BodyError as e:
            return self._gh_error(e.status, str(e))
        try:
            if not self.path.startswith("/"):
                return self._gh_error(400, "nur Pfade (origin-form)")
            if host in upstream.TOKEN_HOSTS:
                return self._token_host(who.identity, host, body)
            if upstream.is_content_host(host):
                return self._content_host(who.identity, host)
            gh = self.broker.github
            act = Action("unknown.write", target=f"{self.command} {host[:60]}")
            from .service import Decision
            gh.record(who.identity, act, Decision("abgelehnt", "Ziel nicht erlaubt", code="forbidden"))
            return self._gh_error(403, f"Ziel {host[:60] or '(leer)'} ist kein GitHub-Host")
        except BrokerError as e:
            return self._gh_error(e.status, e.message)
        except Exception:   # nie Details nach außen (könnten Werte enthalten)
            log.exception("Fehler im API-Eingang")
            return self._gh_error(502, "interner Fehler im Broker")

    def _action(self, host: str, body: bytes) -> tuple[Action, bool]:
        gh = self.broker.github
        path = self.path
        is_graphql = host == upstream.API_HOST and path.split("?", 1)[0] == "/graphql" and self.command == "POST"
        if is_graphql:
            act = graphql.action(body, gh.resolve_nodes, lambda node: gh.pr_head(None, node=node))
        else:
            act = rules.rest_action(self.command, path, body)
            if act.op == "pr.merge" and act.repo:
                head = gh.pr_head(act.repo, act.display.get("pr")) or "unbekannt"
                act.binding["head"] = head
                act.display["head"] = head
        return act, is_graphql

    def _token_host(self, identity: str, host: str, body: bytes):
        from ..core import BrokerError
        gh = self.broker.github
        if gh.b.locked():
            return self._gh_error(423, "„Alles sperren“ ist aktiv")
        if not gh.token.available():
            return self._gh_error(503, "Kein GitHub-Zugang im Broker (Nutzer trägt ihn auf /broker/ ein)")
        try:
            act, is_graphql = self._action(host, body)
        except BrokerError as e:   # Tresor versiegelt beim Auflösen der Knoten usw.
            return self._gh_error(e.status, e.message)
        d = gh.check(identity, act)
        if d.kind != "frei":
            gh.record(identity, act, d)
            status = 403 if d.kind == "freigabe" else d.http_status
            return self._gh_error(status, d.message, is_graphql)
        token = gh.token.get()
        pats = httpio.patterns(token)
        headers = httpio.role_headers(self.headers)
        headers["Authorization"] = upstream.api_auth(token)
        headers["Accept-Encoding"] = "identity"
        url = upstream.base(gh.cfg, host) + self.path
        try:
            with upstream.client(120.0) as c:
                with c.stream(self.command, url, headers=headers, content=body or None) as r:
                    chunks, size = [], 0
                    for chunk in r.iter_bytes():
                        size += len(chunk)
                        if size > MAX_RESPONSE:
                            raise BrokerError("too_large", "Antwort von GitHub zu groß")
                        chunks.append(chunk)
                    status, items = r.status_code, list(r.headers.items())
        except BrokerError:
            raise
        except Exception as e:
            log.warning("GitHub-Aufruf gescheitert: %s", type(e).__name__)
            gh.record(identity, act, d, f"Fehler {type(e).__name__}")
            return self._gh_error(502, f"GitHub nicht erreichbar ({type(e).__name__})", is_graphql)
        finally:
            headers.clear()
            token = ""
        gh.unauthorized(status)
        data = httpio.redact(b"".join(chunks), pats)
        gh.record(identity, act, d, f"HTTP {status}", size=len(body))
        self._send(status, data, httpio.response_headers(items, pats))

    def _content_host(self, identity: str, host: str):
        gh = self.broker.github
        act = Action("content.read", target=f"{self.command} {host}")
        if self.command not in ("GET", "HEAD"):
            from .service import Decision
            d = Decision("abgelehnt", "Inhalts-Hosts nur lesend", code="forbidden")
        else:
            d = gh.check(identity, act)
        if d.kind != "frei":
            gh.record(identity, act, d)
            return self._gh_error(d.http_status, d.message)
        headers = httpio.role_headers(self.headers)    # ohne Authorization: nie ein Token an diese Hosts
        url = upstream.base(gh.cfg, host) + self.path
        try:
            with upstream.client(300.0) as c:
                with c.stream(self.command, url, headers=headers) as r:
                    self.send_response(r.status_code)
                    for k, v in r.headers.items():
                        if k.lower() in httpio.HOP or k.lower() == "set-cookie":
                            continue
                        self.send_header(k, v)
                    if "content-length" in r.headers:
                        self.send_header("Content-Length", r.headers["content-length"])
                    self.send_header("Connection", "close")
                    self.end_headers()
                    size = 0
                    if self.command != "HEAD":
                        # Attrappen (MockTransport) liefern den Body schon gelesen
                        for chunk in ([r.content] if r.is_stream_consumed else r.iter_raw()):
                            size += len(chunk)
                            self.wfile.write(chunk)
                    status = r.status_code
        except Exception as e:
            gh.record(identity, act, d, f"Fehler {type(e).__name__}")
            self.close_connection = True
            return None
        self.close_connection = True
        gh.record(identity, act, d, f"HTTP {status}", size=size)


class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(broker, path: str, mode: int = 0o666, handler=GhHandler) -> UnixServer:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    cls = type("BoundGhHandler", (handler,), {"broker": broker})
    srv = UnixServer(path, cls)
    os.chmod(path, mode)
    return srv


def serve_in_thread(srv) -> threading.Thread:
    t = threading.Thread(target=srv.serve_forever, name="gh-sock", daemon=True)
    t.start()
    return t
