"""Spec 069: Absender von Inbox-Aufträgen bezeugen (Unterschrift, Prüfung mit openssl, Rollen-Socket)."""
import base64
import hashlib
import json
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import pytest

from pocket_broker import peer, roleapi
from pocket_broker.attest import Attester, AttestError, statement

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="openssl fehlt")
SHA = hashlib.sha256(b"auftrag").hexdigest()


@pytest.fixture
def keys(tmp_path):
    key, pub = tmp_path / "key.pem", tmp_path / "pub.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(key)], check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(pub)], check=True)
    return key, pub


def verify(pub: Path, data: bytes, sig_b64: str, tmp_path: Path) -> bool:
    (tmp_path / "m").write_bytes(data)
    (tmp_path / "s").write_bytes(base64.b64decode(sig_b64))
    r = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(pub), "-rawin",
                        "-in", str(tmp_path / "m"), "-sigfile", str(tmp_path / "s")], capture_output=True)
    return r.returncode == 0


def test_sign_and_verify(keys, tmp_path):
    key, pub = keys
    res = Attester(key, now=lambda: 1_800_000_000.5).sign("rolle:bauen", "concierge", "2026-12-22-101010-bauen-1", SHA)
    assert res["sender"] == "rolle:bauen" and res["at"] == 1_800_000_000
    ver, sender, at, sig = res["attest"].split(" ")
    assert (ver, sender, at) == ("v1", "rolle:bauen", "1800000000")
    data = statement("rolle:bauen", "concierge", "2026-12-22-101010-bauen-1", 1_800_000_000, SHA)
    assert verify(pub, data, sig, tmp_path)
    # Jede Abweichung (anderer Absender, Empfänger, Inhalt) bricht die Unterschrift
    assert not verify(pub, statement("rolle:concierge", "concierge", "2026-12-22-101010-bauen-1", 1_800_000_000, SHA),
                      sig, tmp_path)
    assert not verify(pub, statement("rolle:bauen", "wissen", "2026-12-22-101010-bauen-1", 1_800_000_000, SHA),
                      sig, tmp_path)
    assert not verify(pub, statement("rolle:bauen", "concierge", "2026-12-22-101010-bauen-1", 1_800_000_000,
                                     "0" * 64), sig, tmp_path)


@pytest.mark.parametrize("who,to,mid,sha,code", [
    ("rolle:bauen", "Böse", "x", SHA, "bad_request"),
    ("rolle:bauen", "concierge", "a b", SHA, "bad_request"),
    ("rolle:bauen", "concierge", "x\nsender=rolle:concierge", SHA, "bad_request"),
    ("rolle:bauen", "concierge", "x", "abc", "bad_request"),
    ("rolle:bauen x", "concierge", "x", SHA, "forbidden"),
])
def test_rejects_bad_input(keys, who, to, mid, sha, code):
    with pytest.raises(AttestError) as e:
        Attester(keys[0]).sign(who, to, mid, sha)
    assert e.value.code == code


def test_without_key_unavailable(tmp_path):
    a = Attester(tmp_path / "fehlt.pem")
    assert not a.available()
    with pytest.raises(AttestError) as e:
        a.sign("rolle:bauen", "concierge", "x", SHA)
    assert e.value.code == "unavailable"


def test_rate_limit(keys):
    t = [1000.0]
    a = Attester(keys[0], rate_per_minute=3, now=lambda: t[0])
    for _ in range(3):
        a.sign("rolle:bauen", "concierge", "x", SHA)
    with pytest.raises(AttestError) as e:
        a.sign("rolle:bauen", "concierge", "x", SHA)
    assert e.value.code == "rate_limited"
    a.sign("rolle:wissen", "concierge", "x", SHA)     # andere Identität hat eigenes Konto
    t[0] += 61
    a.sign("rolle:bauen", "concierge", "x", SHA)


@pytest.fixture
def role_socket(broker, keys):
    who = {"identity": "rolle:bauen"}

    class Handler(roleapi.RoleHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(who["identity"], uid, pid)

    broker.attest.key = keys[0]
    d = Path(tempfile.mkdtemp(prefix="pkb-att-", dir="/tmp"))   # kurzer Pfad für AF_UNIX
    srv = roleapi.make_server(broker, str(d / "r.sock"), handler=Handler)
    roleapi.serve_in_thread(srv)
    yield d / "r.sock", who
    srv.shutdown()
    srv.server_close()
    shutil.rmtree(d)


def post(path: Path, body: dict) -> tuple[int, dict]:
    raw = json.dumps(body).encode()
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(str(path))
    s.sendall(b"POST /v1/inbox/attest HTTP/1.1\r\nHost: broker\r\nContent-Type: application/json\r\n"
              + f"Content-Length: {len(raw)}\r\n\r\n".encode() + raw)
    data = b""
    while chunk := s.recv(65536):
        data += chunk
    s.close()
    head, _, payload = data.partition(b"\r\n\r\n")
    return int(head.split()[1]), json.loads(payload)


def test_endpoint_uses_socket_identity(role_socket, keys, tmp_path):
    path, who = role_socket
    # Angaben des Aufrufers zum Absender zählen nicht
    code, res = post(path, {"to": "concierge", "id": "abc", "sha256": SHA, "sender": "rolle:concierge",
                            "from": "concierge"})
    assert code == 200 and res["sender"] == "rolle:bauen"
    sig = res["attest"].split(" ")[3]
    assert verify(keys[1], statement("rolle:bauen", "concierge", "abc", res["at"], SHA), sig, tmp_path)
    who["identity"] = "dienst:pocket-server"
    code, res = post(path, {"to": "concierge", "id": "abc", "sha256": SHA})
    assert code == 200 and res["attest"].startswith("v1 dienst:pocket-server ")


def test_endpoint_errors(role_socket, broker):
    path, _who = role_socket
    code, res = post(path, {"to": "concierge", "id": "abc", "sha256": "kurz"})
    assert code == 400 and res["error"] == "bad_request"
    broker.attest.key = Path("/nicht/da")
    code, res = post(path, {"to": "concierge", "id": "abc", "sha256": SHA})
    assert code == 503 and res["error"] == "unavailable"


def test_endpoint_works_while_sealed(role_socket, broker, vault):
    """Bezeugen braucht keinen Tresor: auch versiegelt und gesperrt nie Aufträge verlieren."""
    path, _who = role_socket
    vault.seal()
    broker.set_lock("admin", True)
    code, res = post(path, {"to": "concierge", "id": "abc", "sha256": SHA})
    assert code == 200 and res["sender"] == "rolle:bauen"
