"""Ende zu Ende: Rolle lädt mit pocket-secret ein Bild zur Attrappe des Bilderrahmen-Dienstes hoch.

Rollen-Socket echt (Unix-Socket, Standardbibliothek), Erkennung der Rolle gemockt (der Test läuft nicht in
pocket-role@…), Tresor als Attrappe, Bilderrahmen-Dienst als echter HTTP-Server auf 127.0.0.1.
Danach: Das Token taucht in nichts auf, was die Rolle sieht.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from pocket_broker import peer, roleapi

from conftest import TOKEN, files_text, http_secret

REPO = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-I", str(REPO / "host" / "lib" / "pocket_secret.py")]
FRAME = "rahmen-42"


class FrameService(BaseHTTPRequestHandler):
    """Attrappe: PUT /api/push/v1/frames/{id}/image mit Bearer-Token; spiegelt das Token (Worst Case)."""
    images: dict = {}

    def log_message(self, *a):
        return

    def do_PUT(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        ok_path = self.path == f"/api/push/v1/frames/{FRAME}/image"
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self._send(401, {"error": "unauthorized"})
        if not ok_path:
            return self._send(404, {"error": "unknown frame"})
        FrameService.images[FRAME] = (body, self.headers.get("Content-Type"))
        self._send(200, {"ok": True, "bytes": len(body), "debug_token": self.headers["Authorization"]},
                   extra={"X-Debug-Auth": self.headers["Authorization"]})

    def _send(self, status, data, extra=None):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture
def frame_service():
    FrameService.images = {}
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FrameService)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture
def sock_dir():
    d = tempfile.mkdtemp(prefix="pkb-", dir="/tmp")     # kurzer Pfad (Unix-Sockets: max. 107 Zeichen)
    yield Path(d)
    for p in Path(d).iterdir():
        p.unlink()
    os.rmdir(d)


@pytest.fixture
def role_socket(broker, sock_dir):
    who = {"identity": "rolle:bauen"}

    class Handler(roleapi.RoleHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(who["identity"], uid, pid)

    path = sock_dir / "role.sock"
    srv = roleapi.make_server(broker, str(path), handler=Handler)
    roleapi.serve_in_thread(srv)
    yield path, who
    srv.shutdown()
    srv.server_close()


def cli(path, *args, cwd=None):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PKB_ROLE_SOCKET": str(path), "LANG": "C.UTF-8"}
    return subprocess.run(CLI + list(args), capture_output=True, env=env, cwd=cwd, timeout=30)


def test_upload_without_seeing_token(broker, cfg, role_socket, frame_service, tmp_path):
    path, _who = role_socket
    http_secret(broker, base=frame_service, attributes={"frame_id": FRAME})
    work = tmp_path / "rolle"
    work.mkdir()
    (work / "bild.png").write_bytes(b"\x89PNG-testbild")

    r = cli(path, "http", "bilderrahmen", "PUT", "/api/push/v1/frames/{frame_id}/image",
            "--data-file", "bild.png", "--header", "Content-Type: image/png", cwd=work)
    assert r.returncode == 77 and b"no_grant" in r.stderr

    r = cli(path, "request", "bilderrahmen", "--zweck", "Tagesbild hochladen", "--dauer", "30d")
    assert r.returncode == 0 and "Anfrage #1" in r.stdout.decode()
    broker.decide("nutzer", 1, True, "7d")

    r = cli(path, "http", "bilderrahmen", "PUT", "/api/push/v1/frames/{frame_id}/image", "--data-file", "bild.png",
            "--header", "Content-Type: image/png", "-o", "antwort.json", "-v", cwd=work)
    assert r.returncode == 0, r.stderr
    assert b"HTTP 200" in r.stderr
    assert FrameService.images[FRAME] == (b"\x89PNG-testbild", "image/png")
    answer = (work / "antwort.json").read_bytes()
    assert json.loads(answer)["ok"] is True

    lst = cli(path, "list")
    assert lst.returncode == 0 and b"bilderrahmen" in lst.stdout

    # Was die Rolle sieht: Ausgaben, Dateien im Arbeitsordner, Umgebung, Hinweise an den Concierge
    seen = r.stdout + r.stderr + lst.stdout + lst.stderr + files_text(work) + files_text(cfg.notify_dir)
    seen += json.dumps(dict(os.environ)).encode()
    assert TOKEN.encode() not in seen
    assert TOKEN.encode() not in files_text(cfg.data_dir, path.parent)
    assert any(e["event"] == "nutzung" and e["result"] == "HTTP 200" for e in broker.store.audit_entries())


def test_binding_and_exit_codes(broker, role_socket, frame_service, tmp_path, vault):
    path, who = role_socket
    http_secret(broker, base=frame_service, attributes={"frame_id": FRAME})
    broker.grant("nutzer", "rolle:bauen", "bilderrahmen", "1d")
    r = cli(path, "http", "bilderrahmen", "PUT", "https://evil.example/api/info")
    assert r.returncode == 77 and b"binding" in r.stderr
    r = cli(path, "http", "bilderrahmen", "PUT", "/api/info", "--header", "Authorization: Bearer x")
    assert r.returncode == 77
    r = cli(path, "http", "bilderrahmen", "PUT", "/api/info")     # erlaubt, Dienst kennt den Pfad nicht
    assert r.returncode == 1 and b"HTTP 404" in r.stderr
    who["identity"] = "rolle:wissen"
    r = cli(path, "http", "bilderrahmen", "PUT", "/api/push/v1/frames/{frame_id}/image")
    assert r.returncode == 77
    who["identity"] = "rolle:bauen"
    vault.seal()
    r = cli(path, "http", "bilderrahmen", "PUT", "/api/push/v1/frames/{frame_id}/image")
    assert r.returncode == 75 and b"sealed" in r.stderr
    r = cli(path, "status")
    assert r.returncode == 75 and b"sealed" in r.stdout
    broker.set_lock("nutzer", True)
    vault.sealed = False
    r = cli(path, "http", "bilderrahmen", "PUT", "/api/push/v1/frames/{frame_id}/image")
    assert r.returncode == 77 and b"locked" in r.stderr


def test_wait_until_unsealed(broker, role_socket, frame_service, vault, tmp_path):
    path, _ = role_socket
    http_secret(broker, base=frame_service, attributes={"frame_id": FRAME})
    broker.grant("nutzer", "rolle:bauen", "bilderrahmen", "1d")
    vault.seal()
    threading.Timer(1.0, lambda: setattr(vault, "sealed", False)).start()
    r = cli(path, "http", "bilderrahmen", "PUT", "/api/push/v1/frames/{frame_id}/image", "--wait", "20s")
    assert r.returncode == 0, r.stderr


def test_broker_down_is_69(sock_dir):
    r = cli(sock_dir / "fehlt.sock", "status")
    assert r.returncode == 69 and b"nicht erreichbar" in r.stderr


def test_admin_endpoints_need_root(broker, role_socket):
    path, _ = role_socket
    import http.client
    import socket as s

    class C(http.client.HTTPConnection):
        def connect(self):
            self.sock = s.socket(s.AF_UNIX, s.SOCK_STREAM)
            self.sock.connect(str(path))

    c = C("localhost")
    c.request("POST", "/v1/admin/lock", body=b"{}")
    r = c.getresponse()
    assert (r.status == 403) == (os.getuid() != 0)


# ---------- Spec 029: Voxtral-Transkription über den Broker (Multipart) ----------

MISTRAL_KEY = "MISTRALtestkey0123456789abcdefXYZ"    # Platzhalter, kein echter Key


class MistralService(BaseHTTPRequestHandler):
    """Attrappe: POST /v1/audio/transcriptions, multipart/form-data mit model, language, file; spiegelt den Key."""
    seen: dict = {}

    def log_message(self, *a):
        return

    def do_POST(self):
        from email.parser import BytesParser
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        ctype = self.headers.get("Content-Type", "")
        if self.headers.get("Authorization") != f"Bearer {MISTRAL_KEY}":
            return FrameService._send(self, 401, {"detail": "invalid key"})
        if self.path != "/v1/audio/transcriptions" or not ctype.startswith("multipart/form-data; boundary="):
            return FrameService._send(self, 400, {"detail": "bad request"})
        msg = BytesParser().parsebytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body)
        parts = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
                 for p in msg.get_payload()}
        MistralService.seen = {"parts": parts, "ctype": ctype}
        FrameService._send(self, 200, {"model": parts["model"].decode(), "text": " Hallo über den Broker ",
                                       "echo": self.headers["Authorization"]})


@pytest.fixture
def mistral_service():
    MistralService.seen = {}
    srv = ThreadingHTTPServer(("127.0.0.1", 0), MistralService)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def load_stt():
    import importlib.util
    spec = importlib.util.spec_from_file_location("stt_spec029", REPO / "server" / "stt.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_voxtral_multipart_through_broker(broker, cfg, role_socket, mistral_service, tmp_path, monkeypatch):
    """server/stt.py → pocket-secret → Rollen-Socket → Broker → Attrappe: Multipart heil, Key nie beim Dienst."""
    import wave
    path, who = role_socket
    who["identity"] = "dienst:pocket-server"
    broker.put_secret("nutzer", {"kind": "http", "name": "mistral", "value": MISTRAL_KEY, "base_url": mistral_service,
                                 "methods": ["POST"], "paths": ["/v1/audio/transcriptions"],
                                 "header": "Authorization: Bearer {secret}"})
    wav = tmp_path / "a.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(range(256)) * 200)
    secret_cmd = tmp_path / "pocket-secret"
    secret_cmd.write_text(f"#!/bin/sh\nPKB_ROLE_SOCKET={path} exec {sys.executable} -I "
                          f"{REPO / 'host' / 'lib' / 'pocket_secret.py'} \"$@\"\n")
    secret_cmd.chmod(0o755)
    inbox = tmp_path / "pocket-inbox"
    inbox.write_text("#!/bin/sh\nexit 0\n")
    inbox.chmod(0o755)
    monkeypatch.setenv("PDC_STT", "voxtral")
    monkeypatch.setenv("PDC_LANG", "de")
    monkeypatch.setenv("PDC_VOXTRAL_ZUGANG", "mistral")
    monkeypatch.setenv("PDC_SECRET_CMD", str(secret_cmd))
    monkeypatch.setenv("PDC_INBOX_CMD", str(inbox))
    monkeypatch.setenv("PDC_DATA", str(tmp_path / "data"))
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    stt = load_stt()

    with pytest.raises(stt.SttError, match="Freigabe"):          # ohne Freigabe: Anfrage des Dienstes
        stt.transcribe(wav)
    req = broker.requests(open_only=True)
    assert len(req) == 1 and req[0]["identity"] == "dienst:pocket-server" and req[0]["secret"] == "mistral"
    broker.decide("nutzer", req[0]["id"], True, "unbefristet")

    assert stt.transcribe(wav) == "Hallo über den Broker"
    parts = MistralService.seen["parts"]
    assert parts["model"] == stt.VOXTRAL_MODEL.encode() and parts["language"] == b"de"
    assert parts["file"] == wav.read_bytes()
    seen = files_text(tmp_path) + json.dumps(dict(os.environ)).encode()
    assert MISTRAL_KEY.encode() not in seen
    assert any(e["event"] == "nutzung" and e["result"] == "HTTP 200" and e["actor"] == "dienst:pocket-server"
               for e in broker.store.audit_entries())
