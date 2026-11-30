"""Git-Gateway: Smart HTTP auf ``127.0.0.1:<PKB_GIT_PORT>`` (FR-040 bis FR-044).

``git`` der Rollen erreicht es über ``url."http://127.0.0.1:<port>/".insteadOf https://github.com/``. Je Verbindung
bestimmt das Gateway die Identität aus der cgroup des Client-Sockets (``peer_tcp``); unbekannt → 403. Es kennt
nur ``info/refs``, ``git-upload-pack`` und ``git-receive-pack`` unter ``/<owner>/<repo>(.git)`` und leitet nur an
``https://github.com/<owner>/<repo>.git`` weiter, mit ``Authorization: Basic`` aus dem Token (FR-003).

Lesen (``upload-pack``) wird in beide Richtungen gestreamt. Bei ``receive-pack`` liest das Gateway zuerst die
Ref-Befehle, legt das Pack in die Quarantäne neben dem Spiegel, prüft jeden Ref-Befehl und entscheidet für den
ganzen Push (atomar). Angehalten oder abgelehnt → eigener ``report-status`` mit ``ng <ref> <grund>``, damit ``git``
``[remote rejected]`` zeigt; nichts erreicht GitHub. Die Antwort von GitHub wird mit gleicher Länge bereinigt.
"""
import logging
import re
import socketserver
import tempfile
import threading
import zlib
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from . import httpio, peer_tcp, rules, upstream
from .mirror import Mirror
from .rules import ARBEITEN, FREIGABE, LESEN, ZERO, Action, RefCommand

log = logging.getLogger("pkb.github.git")

PATH = re.compile(r"/([A-Za-z0-9_.-]{1,100})/([A-Za-z0-9_.-]{1,100}?)(?:\.git)?/(info/refs|git-upload-pack|git-receive-pack)")
SERVICES = ("git-upload-pack", "git-receive-pack")
FORWARD = ("content-type", "accept", "git-protocol", "user-agent", "content-encoding")
MAX_UPLOAD_REQUEST = 256 * 1024 * 1024
MAX_RECEIVE_RESPONSE = 16 * 1024 * 1024
SIDEBAND_MAX = 65515


def pkt(data: bytes) -> bytes:
    return b"%04x" % (len(data) + 4) + data


FLUSH = b"0000"


class Reader:
    """Liest aus einem Iterator von Bytes-Stücken genau n Bytes (für pkt-lines)."""

    def __init__(self, chunks):
        self.it = iter(chunks)
        self.buf = b""
        self.raw = bytearray()     # alles Gelesene (Kopf des Requests)

    def read(self, n: int) -> bytes:
        while len(self.buf) < n:
            try:
                self.buf += next(self.it)
            except StopIteration:
                break
        out, self.buf = self.buf[:n], self.buf[n:]
        self.raw += out
        return out

    def rest(self):
        if self.buf:
            yield self.buf
            self.buf = b""
        yield from self.it

    def pkt_line(self) -> bytes | None:
        """Payload oder None bei flush-pkt; ValueError bei Unsinn."""
        head = self.read(4)
        if len(head) != 4:
            raise ValueError("pkt-line abgebrochen")
        n = int(head, 16)
        if n == 0:
            return None
        if n < 4 or n > 65520:
            raise ValueError("pkt-line ungültig")
        data = self.read(n - 4)
        if len(data) != n - 4:
            raise ValueError("pkt-line abgebrochen")
        return data


def gunzip(chunks):
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    for c in chunks:
        out = d.decompress(c)
        if out:
            yield out
    tail = d.flush()
    if tail:
        yield tail


def report(commands: list[RefCommand], caps: set[str], reason: dict[str, str], message: str) -> bytes:
    """report-status (bzw. -v2) mit ``ng`` je Ref, bei side-band-64k in Band 1, Hinweis in Band 2."""
    inner = pkt(b"unpack ok\n")
    for c in commands:
        text = reason.get(c.ref, "abgelehnt").replace("\n", " ")[:200]
        inner += pkt(f"ng {c.ref} {text}\n".encode())
    inner += FLUSH
    if "side-band-64k" not in caps and "side-band" not in caps:
        return inner
    limit = SIDEBAND_MAX if "side-band-64k" in caps else 995
    out = b""
    for line in message.splitlines():
        out += pkt(b"\x02" + f"Pocket-Broker: {line}\n".encode()[:limit])
    for i in range(0, len(inner), limit):
        out += pkt(b"\x01" + inner[i:i + limit])
    return out + FLUSH


class GitHandler(BaseHTTPRequestHandler):
    server_version = "pocket-broker"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    broker = None
    mirror: Mirror = None
    identify = staticmethod(peer_tcp.from_tcp)
    timeout = 600

    def log_message(self, fmt, *args):
        return

    def address_string(self):
        return "git-gateway"

    def _text(self, status: int, message: str):
        body = f"Pocket-Broker: {message}\n".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def do_GET(self):
        self._handle()

    do_POST = do_GET

    def _handle(self):
        from ..core import BrokerError
        path, _, query = self.path.partition("?")
        m = PATH.fullmatch(path)
        if not m or m.group(2).endswith(".") or ".." in path:
            return self._text(404, "unbekannt (nur info/refs, git-upload-pack, git-receive-pack)")
        repo = f"{m.group(1)}/{m.group(2)}".lower()
        what = m.group(3)
        if what == "info/refs":
            svc = dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("service", "")
            if self.command != "GET" or svc not in SERVICES:
                return self._text(403, "nur Smart HTTP (service=git-upload-pack|git-receive-pack)")
        elif self.command != "POST":
            return self._text(405, "nur POST")
        else:
            svc = what
        who = self.identify(self.connection)
        gh = self.broker.github
        try:
            if gh.b.locked():
                return self._text(423, "„Alles sperren“ ist aktiv")
            if not gh.token.available():
                return self._text(503, "Kein GitHub-Zugang im Broker (Nutzer trägt ihn auf /broker/ ein)")
            if svc == "git-receive-pack":
                # Für den Push selbst zählt jeder Ref-Befehl; hier nur: Liste und Profil „arbeiten“
                gate = Action("git.push", repo=repo, klass=ARBEITEN, preset=True, target="git push")
            else:
                gate = Action("git.read", repo=repo, klass=LESEN, preset=True, target="git fetch")
            d = gh.check(who.identity, gate)
            if d.kind != "frei":
                gh.record(who.identity, gate, d)
                return self._text(d.http_status, d.message)
            if what == "git-receive-pack":
                return self._receive(who.identity, repo)
            if what == "git-upload-pack":
                gh.record(who.identity, gate, d)
            return self._forward(repo, what, query)
        except BrokerError as e:
            return self._text(e.status, e.message)
        except httpio.BodyError as e:
            return self._text(e.status, str(e))
        except Exception:
            log.exception("Fehler im Git-Gateway")
            return self._text(502, "interner Fehler im Broker")

    # ---------- Weiterleiten (lesen) ----------

    def _upstream_headers(self, token: str) -> dict:
        h = {k: v for k, v in self.headers.items() if k.lower() in FORWARD and not any(c in v for c in "\r\n")}
        h["Authorization"] = upstream.git_auth(token)
        return h

    def _url(self, repo: str, what: str, query: str = "") -> str:
        return (upstream.base(self.broker.cfg, upstream.GIT_HOST) + f"/{repo}.git/{what}"
                + (f"?{query}" if query else ""))

    def _forward(self, repo: str, what: str, query: str):
        gh = self.broker.github
        token = gh.token.get()
        headers = self._upstream_headers(token)
        body = None
        if self.command == "POST":
            body = httpio.iter_body(self.rfile, self.headers, MAX_UPLOAD_REQUEST)
        try:
            with upstream.client(self.broker.cfg.git_timeout, git=True) as c:
                with c.stream(self.command, self._url(repo, what, query), headers=headers, content=body) as r:
                    gh.unauthorized(r.status_code)
                    self.send_response(r.status_code)
                    for k, v in r.headers.items():
                        if k.lower() in ("content-type", "content-encoding", "cache-control", "expires", "pragma"):
                            self.send_header(k, v)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    for chunk in r.iter_raw():
                        self.wfile.write(chunk)
        finally:
            headers.clear()
            token = ""
        self.close_connection = True

    # ---------- Push ----------

    def _receive(self, identity: str, repo: str):
        from ..core import BrokerError
        gh = self.broker.github
        cfg = self.broker.cfg
        chunks = httpio.iter_body(self.rfile, self.headers, cfg.quarantine_max + 1024 * 1024)
        if (self.headers.get("Content-Encoding") or "").lower() == "gzip":
            chunks = gunzip(chunks)
        elif self.headers.get("Content-Encoding"):
            return self._text(415, "Kodierung nicht unterstützt")
        rd = Reader(chunks)
        commands: list[RefCommand] = []
        caps: set[str] = set()
        try:
            while True:
                line = rd.pkt_line()
                if line is None:
                    break
                if line.startswith(b"shallow "):
                    continue
                if line.startswith(b"push-cert"):
                    return self._text(403, "signierte Pushes werden nicht unterstützt")
                text, _, capstr = line.rstrip(b"\n").partition(b"\0")
                if not commands and capstr:
                    caps = set(capstr.decode("ascii", "replace").split())
                parts = text.decode("utf-8", "replace").split(" ")
                if len(parts) != 3 or not all(re.fullmatch(r"[0-9a-f]{40}", x) for x in parts[:2]):
                    return self._text(400, "Ref-Befehl ungültig")
                commands.append(RefCommand(parts[0], parts[1], parts[2]))
            if "push-options" in caps:
                while rd.pkt_line() is not None:
                    pass
        except ValueError as e:
            return self._text(400, str(e))
        if not commands:
            return self._text(400, "keine Ref-Befehle")
        head = bytes(rd.raw)
        qroot = self.mirror.root / ".spool"
        qroot.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=qroot, prefix="pack-") as spool:
            size = 0
            for chunk in rd.rest():
                size += len(chunk)
                if size > cfg.quarantine_max:
                    return self._text(413, f"Push größer als {cfg.quarantine_max // 1024 ** 2} MB (Quarantäne)")
                spool.write(chunk)
            spool.flush()
            act, per_ref = self._judge(identity, repo, commands, Path(spool.name))
            d = gh.check(identity, act)
            if d.kind != "frei":
                for c in commands:
                    gh.record(identity, Action(c.op or "ref.other", repo=repo, klass=c.klass or FREIGABE, preset=True),
                              d, target=f"{c.ref} {c.old[:12]}→{c.new[:12]}")
                reason = {c.ref: (f"Freigabe nötig: #{d.request_id}" if d.kind == "freigabe"
                                  else f"abgelehnt: {d.message[:120]}") for c in commands}
                if "report-status" not in caps and "report-status-v2" not in caps:
                    return self._text(403, d.message)
                body = report(commands, caps, reason, d.message + "\n" + per_ref)
                self.send_response(200)
                self.send_header("Content-Type", "application/x-git-receive-pack-result")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)
                self.close_connection = True
                return None
            token = gh.token.get()
            pats = httpio.patterns(token)
            headers = self._upstream_headers(token)
            headers["Content-Type"] = "application/x-git-receive-pack-request"
            headers.pop("Content-Encoding", None)
            headers.pop("content-encoding", None)

            def body():
                yield head
                with open(spool.name, "rb") as f:
                    while True:
                        b = f.read(65536)
                        if not b:
                            break
                        yield b
            try:
                with upstream.client(cfg.git_timeout, git=True) as c:
                    with c.stream("POST", self._url(repo, "git-receive-pack"), headers=headers, content=body()) as r:
                        out, n = [], 0
                        for chunk in r.iter_bytes():
                            n += len(chunk)
                            if n > MAX_RECEIVE_RESPONSE:
                                raise BrokerError("too_large", "Antwort von GitHub zu groß")
                            out.append(chunk)
                        status, ctype = r.status_code, r.headers.get("content-type", "text/plain")
            finally:
                headers.clear()
                token = ""
        gh.unauthorized(status)
        for c in commands:
            gh.record(identity, Action(c.op, repo=repo, klass=c.klass, preset=True), d,
                      f"HTTP {status}", size=size, target=f"{c.ref} {c.old[:12]}→{c.new[:12]}")
        data = httpio.redact_same_length(b"".join(out), pats)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True
        return None

    def _judge(self, identity: str, repo: str, commands: list[RefCommand], pack: Path) -> tuple[Action, str]:
        """Operation und Klasse je Ref-Befehl; Aktion für den ganzen Push (Bindung: alle Ref-Befehle)."""
        gh = self.broker.github
        entry = gh.entry(identity, repo) or {"default_rule": "freigabe", "workflow_rule": "freigabe"}
        default = gh.default_branch(repo)
        token = gh.token.get()
        try:
            fresh = self.mirror.update(repo, self._url(repo, "").removesuffix("/"), upstream.git_auth(token))
        finally:
            token = ""
        overrides = gh.overrides()
        with self.mirror.quarantine(repo, pack) as q:
            q.ok = q.ok and fresh
            tip = q.ref(default) if default and q.ok else None
            for c in commands:
                if default is None and c.ref.startswith("refs/heads/") and c.new != ZERO:
                    c.op = "ref.check_failed"
                else:
                    c.op = rules.classify_ref(c, default, q.is_ancestor)
                ci = None
                if c.op == "ref.push.default" and entry["default_rule"] == "frei-nach-ci":
                    ci = gh.ci_green(repo, c.new)
                c.klass = rules.push_klass(c.op, overrides, entry["default_rule"], ci)
                if c.op in ("ref.create", "ref.push", "ref.push.default") and c.ref.startswith("refs/heads/"):
                    wf = q.workflow_changed(c.new, [c.old, tip or ""])
                    if wf is None:
                        c.op, c.klass = "ref.check_failed", FREIGABE
                    elif wf:
                        c.op = "workflow.paths"
                        c.klass = rules.max_klass(c.klass, FREIGABE if entry["workflow_rule"] == "freigabe"
                                                  else ARBEITEN)
        klass = rules.max_klass(*[c.klass for c in commands])
        worst = max(commands, key=lambda c: rules.ORDER[c.klass])
        refs = [{"ref": c.ref, "old": c.old, "new": c.new, "op": c.op} for c in commands]
        act = Action(worst.op, repo=repo, klass=klass, preset=True,
                     target="git push " + ", ".join(c.ref.removeprefix("refs/heads/") for c in commands)[:180],
                     binding={"refs": sorted([c.ref, c.old, c.new] for c in commands)}, display={"refs": refs})
        lines = "\n".join(f"{c.ref}: {c.op} ({'Freigabe' if c.klass == FREIGABE else 'frei'})" for c in commands)
        return act, lines


class TCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(broker, host: str, port: int, handler=GitHandler, mirror: Mirror | None = None) -> TCPServer:
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("Git-Gateway nur auf 127.0.0.1")
    m = mirror or Mirror(broker.cfg.git_dir)
    cls = type("BoundGitHandler", (handler,), {"broker": broker, "mirror": m})
    return TCPServer(("127.0.0.1", port), cls)


def serve_in_thread(srv) -> threading.Thread:
    t = threading.Thread(target=srv.serve_forever, name="git-gateway", daemon=True)
    t.start()
    return t
