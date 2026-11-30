"""Privilegierte Aktionen (Spec 016): Anfrage, Freigabe mit Passkey je Anfrage, Zeitspanne nur für denselben
Hash, Hash-Bindung bis in den Helfer (echter Katalog, Attrappe als Runner), Rollen-API mit pocket-priv,
Einrichtungscode, Wächter am Web-Socket."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pocket_broker import peer, roleapi, serve, web
from pocket_broker.config import Config
from pocket_broker.core import Broker, BrokerError

from conftest import HOST, LOGIN

HOSTLIB = Path(__file__).resolve().parents[2] / "host" / "lib"
sys.path.insert(0, str(HOSTLIB))
import pocket_privd as pd  # noqa: E402

ROLE = "rolle:bauen"
H = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST}
CLI = [sys.executable, "-I", str(HOSTLIB / "pocket_priv.py")]


class Runner:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, env, timeout, async_, sandbox, unit):
        self.calls.append(argv)
        return pd.RunResult(0, b"\x1b[1mfertig\x1b[0m token=ghp_ABCDEFGHIJKLMNOPQRSTUVWX\n", 0.01)


class InProcessClient:
    """Statt Socket: echter Helfer mit Katalog, Runner als Attrappe."""

    def __init__(self, helper):
        self.helper = helper
        self.requests = []

    def call(self, req, timeout):
        self.requests.append(req)
        return json.loads(json.dumps(self.helper.handle(req)))


@pytest.fixture
def runner():
    return Runner()


@pytest.fixture
def hcfg(tmp_path):
    return Config(data_dir=tmp_path / "data", run_dir=tmp_path / "run", allowed_logins={LOGIN},
                  roles=["bauen", "wissen"], hardening=True, setup_mode=False, web_peer="dienst:pocket-frontdoor")


@pytest.fixture
def hb(hcfg, vault, clock, runner):
    hcfg.run_dir.mkdir(parents=True, exist_ok=True)
    b = Broker(hcfg, vault=vault, now=clock)
    b.priv.client = InProcessClient(pd.Helper(runner=runner, path_problem=lambda p: "", log=lambda t: None))
    b.priv.spawn = lambda fn, *a: fn(*a)          # synchron für Tests
    b.store.x("INSERT INTO passkeys(cred_id, public_key, sign_count, name, created) VALUES('cred-1', x'00', 0, "
              "'Test', 0)")
    b.store.set_state("rp_id", HOST)
    b.store.set_state("origin", f"https://{HOST}")
    return b


def notices(cfg):
    return [p.read_text() for p in sorted(cfg.notify_dir.glob("*.txt"))]


# ---------- Kern ----------

def test_off_without_hardening(broker):
    with pytest.raises(BrokerError) as e:
        broker.priv.request(ROLE, "ufw-status", [], "Firewall prüfen")
    assert e.value.code == "priv_off" and e.value.status == 403


def test_request_once_and_execute(hb, hcfg, runner):
    r = hb.priv.request(ROLE, "apt-install", ["ripgrep"], "Suche im Repo")
    assert r["state"] == "offen" and r["argv"][-1] == "ripgrep" and r["once_only"]
    assert any("apt-get install -y --no-install-recommends ripgrep" in n and "#1" in n for n in notices(hcfg))
    with pytest.raises(BrokerError):
        hb.priv.binding(r["id"], "window", "1d")          # Paket: nur einmalig
    key = hb.priv.binding(r["id"], "once", None)
    with pytest.raises(BrokerError):
        hb.priv.approve("nutzer", r["id"], "once", None, key.replace("once", "window"))
    hb.priv.approve("nutzer", r["id"], "once", None, key)
    got = hb.priv.get(ROLE, r["id"])
    assert got["state"] == "ausgeführt" and got["exit_code"] == 0
    assert "fertig" in got["output"] and "\x1b" not in got["output"] and "ghp_" not in got["output"]
    assert runner.calls == [["/usr/bin/apt-get", "install", "-y", "--no-install-recommends", "ripgrep"]]
    ev = [e["event"] for e in hb.store.audit_entries()]
    assert {"priv-anfrage", "priv-freigabe", "priv-ausführung"} <= set(ev)
    # einmalig: dieselbe Anfrage braucht erneut eine Freigabe
    r2 = hb.priv.request(ROLE, "apt-install", ["ripgrep"], "noch einmal")
    assert r2["state"] == "offen" and len(runner.calls) == 1
    with pytest.raises(BrokerError):
        hb.priv.get("rolle:wissen", r["id"])             # nur die eigene


def test_window_grant_only_same_hash_and_identity(hb, clock, runner):
    r = hb.priv.request(ROLE, "journal", ["pocket-server.service", "100"], "Fehler suchen")
    key = hb.priv.binding(r["id"], "window", "1d")
    hb.priv.approve("nutzer", r["id"], "window", "1d", key)
    assert len(runner.calls) == 1
    again = hb.priv.request(ROLE, "journal", ["pocket-server.service", "100"], "noch einmal")
    assert again["state"] == "ausgeführt" and len(runner.calls) == 2
    other = hb.priv.request(ROLE, "journal", ["pocket-server.service", "101"], "andere Zeilen")
    assert other["state"] == "offen" and len(runner.calls) == 2
    foreign = hb.priv.request("rolle:wissen", "journal", ["pocket-server.service", "100"], "andere Rolle")
    assert foreign["state"] == "offen"
    clock.advance(86401)
    late = hb.priv.request(ROLE, "journal", ["pocket-server.service", "100"], "später")
    assert late["state"] == "offen" and len(runner.calls) == 2
    with pytest.raises(BrokerError):
        hb.priv.binding(late["id"], "window", "30d")      # höchstens 7d


def test_hash_mismatch_is_not_executed(hb, monkeypatch, runner):
    r = hb.priv.request(ROLE, "ufw-status", [], "Regeln ansehen")
    key = hb.priv.binding(r["id"], "once", None)
    # Zwischen Anzeige und Ausführung ändert sich, was der Katalog baut → anderer Hash → nichts läuft
    monkeypatch.setattr(pd.CATALOG["ufw-status"], "build", lambda v: ["/usr/sbin/ufw", "disable"])
    hb.priv.approve("nutzer", r["id"], "once", None, key)
    got = hb.priv.get(ROLE, r["id"])
    assert got["state"] == "fehlgeschlagen" and "Hash" in got["reason"] and runner.calls == []


def test_validation_errors_create_nothing(hb):
    for params in (["a b"], ["x;id"], ["$(id)"], ["-y"]):
        with pytest.raises(BrokerError) as e:
            hb.priv.request(ROLE, "apt-install", params, "Paket")
        assert e.value.code == "bad_request"
    with pytest.raises(BrokerError):
        hb.priv.request(ROLE, "apt-install", ["ok-pkg"], "")
    with pytest.raises(BrokerError):
        hb.priv.request("nutzer:1000", "apt-install", ["ok-pkg"], "Paket")
    assert hb.store.q("SELECT * FROM priv_requests") == []


def test_lock_deny_expire_recover(hb, clock):
    r = hb.priv.request(ROLE, "reboot", [], "Kernel-Update")
    hb.set_lock("nutzer", True)
    with pytest.raises(BrokerError):
        hb.priv.request(ROLE, "reboot", [], "Kernel-Update")
    key = hb.priv.binding(r["id"], "once", None)
    with pytest.raises(BrokerError):
        hb.priv.approve("nutzer", r["id"], "once", None, key)
    hb.set_lock("nutzer", False)
    hb.priv.deny("nutzer", r["id"], "nicht jetzt")
    assert hb.priv.get(ROLE, r["id"])["state"] == "abgelehnt"
    r2 = hb.priv.request(ROLE, "reboot", [], "Kernel-Update")
    clock.advance(86401)
    hb.priv.expire()
    assert hb.priv.get(ROLE, r2["id"])["state"] == "verfallen"
    r3 = hb.priv.request(ROLE, "ufw-status", [], "x" * 5)
    hb.store.x("UPDATE priv_requests SET state='läuft' WHERE id=?", (r3["id"],))
    hb.priv.recover()
    assert hb.priv.get(ROLE, r3["id"])["state"] == "abgebrochen"


def test_helper_unreachable(hcfg, vault, clock):
    hcfg.run_dir.mkdir(parents=True, exist_ok=True)
    hcfg.priv_socket = str(hcfg.run_dir / "fehlt.sock")
    b = Broker(hcfg, vault=vault, now=clock)
    with pytest.raises(BrokerError) as e:
        b.priv.request(ROLE, "ufw-status", [], "Regeln")
    assert e.value.code == "unavailable"


def test_setup_code(hb, clock):
    hb.store.x("DELETE FROM passkeys")
    assert not hb.setup_open()
    code = hb.new_setup_code("admin")["code"]
    assert hb.setup_open() and not hb.take_setup_code("FALSCH")
    assert hb.take_setup_code(code.lower()) and not hb.take_setup_code(code)
    hb.new_setup_code("admin")
    clock.advance(15 * 60 + 1)
    assert not hb.setup_open()


# ---------- Webseite ----------

@pytest.fixture
def ui(hb, clock, monkeypatch):
    from pocket_broker import passkey
    monkeypatch.setattr(passkey, "authentication_options", lambda rp_id, c: ({"rpId": rp_id}, os.urandom(32)))
    monkeypatch.setattr(passkey, "registration_options", lambda rp_id, ex: ({"rp": {"id": rp_id}}, b"c" * 32))
    monkeypatch.setattr(passkey, "verify_registration",
                        lambda cred, ch, rp_id, origin: {"cred_id": cred["id"], "public_key": b"pk", "sign_count": 0})

    def auth(cred, challenge, rp_id, origin, public_key, sign_count):
        if cred.get("ok") != 1:
            raise passkey.PasskeyError("Bestätigung abgelehnt: Test")
        return sign_count + 1
    monkeypatch.setattr(passkey, "verify_authentication", auth)
    c = TestClient(web.create_app(hb, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    c.token = c.get("/broker/api/state").json()["csrf"]
    return c


def post(c, path, body=None):
    return c.post("/broker/api/" + path, json=body or {}, headers={"X-PKB-CSRF": c.token})


def test_web_approve_needs_fresh_bound_passkey(ui, hb, runner):
    r = hb.priv.request(ROLE, "systemctl", ["restart", "nginx.service"], "Konfiguration neu laden")
    hb.priv.client.helper.run_quiet = lambda argv, timeout=30: "LoadState=loaded\nFragmentPath=/lib/x\n"
    st = ui.get("/broker/api/state").json()
    assert st["priv"]["enabled"] and st["priv"]["requests"][0]["display"]["command"] == \
        "/usr/bin/systemctl restart -- nginx.service"
    # Step-up allein reicht nicht
    assert post(ui, "passkey/options", {"purpose": "stepup"}).status_code == 200
    assert post(ui, "passkey/stepup", {"credential": {"id": "cred-1", "ok": 1}}).status_code == 200
    a = post(ui, f"priv/{r['id']}/approve", {"mode": "once", "credential": {"id": "cred-1", "ok": 1}})
    assert a.status_code == 400 and runner.calls == []
    # Challenge für „einmalig“ gilt nicht für „Zeitspanne“
    assert post(ui, f"priv/{r['id']}/options", {"mode": "once"}).status_code == 200
    a = post(ui, f"priv/{r['id']}/approve", {"mode": "window", "duration": "1d",
                                             "credential": {"id": "cred-1", "ok": 1}})
    assert a.status_code == 400 and runner.calls == []
    # falscher Passkey
    assert post(ui, f"priv/{r['id']}/options", {"mode": "once"}).status_code == 200
    assert post(ui, f"priv/{r['id']}/approve", {"mode": "once", "credential": {"id": "cred-1", "ok": 0}}).status_code == 403
    # richtig
    assert post(ui, f"priv/{r['id']}/options", {"mode": "window", "duration": "1h"}).status_code == 200
    a = post(ui, f"priv/{r['id']}/approve", {"mode": "window", "duration": "1h",
                                             "credential": {"id": "cred-1", "ok": 1}})
    assert a.status_code == 200, a.text
    assert runner.calls == [["/usr/bin/systemctl", "restart", "--", "nginx.service"]]
    gid = ui.get("/broker/api/state").json()["priv"]["grants"][0]["id"]
    assert post(ui, f"priv/grants/{gid}/revoke").status_code == 200
    assert hb.priv.grants() == []


def test_web_deny_without_passkey(ui, hb):
    r = hb.priv.request(ROLE, "raw", ["/usr/bin/id"], "Test")
    assert ui.get("/broker/api/state").json()["priv"]["requests"][0]["display"]["raw"] is True
    assert post(ui, f"priv/{r['id']}/deny", {"reason": "nein"}).status_code == 200
    assert hb.priv.get(ROLE, r["id"])["state"] == "abgelehnt"


def test_web_first_passkey_needs_setup_code(ui, hb):
    hb.store.x("DELETE FROM passkeys")
    assert post(ui, "passkey/options", {"purpose": "register"}).status_code == 403     # Einrichtungsmodus zu
    code = hb.new_setup_code("admin")["code"]
    assert post(ui, "passkey/options", {"purpose": "register"}).status_code == 200
    r = post(ui, "passkey/register", {"credential": {"id": "neu"}, "setup_code": "FALSCHFALS"})
    assert r.status_code == 403 and r.json()["error"] == "setup_code"
    assert post(ui, "passkey/options", {"purpose": "register"}).status_code == 200
    r = post(ui, "passkey/register", {"credential": {"id": "neu"}, "setup_code": code})
    assert r.status_code == 200 and r.json()["first"]


# ---------- Rollen-API mit pocket-priv ----------

@pytest.fixture
def role_socket(hb):
    d = tempfile.mkdtemp(prefix="pkp-", dir="/tmp")
    who = {"identity": ROLE, "uid": None}

    class Handler(roleapi.RoleHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(who["identity"], who["uid"] if who["uid"] is not None else uid, pid)

    path = Path(d) / "role.sock"
    srv = roleapi.make_server(hb, str(path), handler=Handler)
    roleapi.serve_in_thread(srv)
    yield path, who
    srv.shutdown()
    srv.server_close()
    path.unlink()
    os.rmdir(d)


def cli(path, *args):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PKB_ROLE_SOCKET": str(path), "LANG": "C.UTF-8"}
    return subprocess.run(CLI + list(args), capture_output=True, env=env, timeout=60)


def test_cli_request_wait_and_status(hb, role_socket, runner):
    path, _who = role_socket
    r = cli(path, "request", "ufw-status", "--zweck", "Regeln prüfen")
    assert r.returncode == 75 and b"Anfrage #1" in r.stderr and b"wartet" in r.stderr
    r = cli(path, "request", "apt-install", "a b", "--zweck", "x y z")
    assert r.returncode == 2 and b"keine Leerzeichen" in r.stderr
    r = cli(path, "request", "apt-install", "x;id", "--zweck", "x y z")
    assert r.returncode == 2
    key = hb.priv.binding(1, "once", None)
    hb.priv.approve("nutzer", 1, "once", None, key)
    r = cli(path, "status", "1", "--wait", "5s")
    assert r.returncode == 0 and b"fertig" in r.stdout and b"ausgef" in r.stderr
    r = cli(path, "list")
    assert r.returncode == 0 and b"#1" in r.stdout
    r = cli(path, "request", "raw", "--zweck", "Rechte", "--", "/usr/bin/ls", "-la", "/root")
    assert r.returncode == 75 and b"/usr/bin/ls -la /root" in r.stderr
    r = cli(path, "katalog")
    assert r.returncode == 0 and b"apt-install" in r.stdout and b"pocket-update" in r.stdout


def test_cli_without_hardening(broker, tmp_path):
    d = tempfile.mkdtemp(prefix="pkp-", dir="/tmp")
    path = Path(d) / "role.sock"

    class Handler(roleapi.RoleHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(ROLE, uid, pid)
    srv = roleapi.make_server(broker, str(path), handler=Handler)
    roleapi.serve_in_thread(srv)
    try:
        r = cli(path, "request", "ufw-status", "--zweck", "Regeln prüfen")
        assert r.returncode == 77 and b"priv_off" in r.stderr
    finally:
        srv.shutdown()
        srv.server_close()
        path.unlink()
        os.rmdir(d)


def test_admin_endpoints_with_hardening(hb, role_socket):
    path, who = role_socket
    import http.client
    import socket

    def post_admin(p):
        class C(http.client.HTTPConnection):
            def connect(self):
                self.sock = socket.socket(socket.AF_UNIX)
                self.sock.connect(str(path))
        c = C("x")
        c.request("POST", p, body=b"{}")
        r = c.getresponse()
        return r.status, json.loads(r.read())
    who["uid"] = 0                                  # Rolle mit sudo-Allowlist: uid 0, aber Rollen-cgroup
    assert post_admin("/v1/admin/passkey-reset")[0] == 403
    assert post_admin("/v1/admin/setup-code")[0] == 403
    assert post_admin("/v1/admin/lock")[0] == 200
    who["identity"] = "admin"
    status, data = post_admin("/v1/admin/setup-code")
    assert status == 409                            # es gibt schon einen Passkey
    assert post_admin("/v1/admin/passkey-reset")[0] == 200
    status, data = post_admin("/v1/admin/setup-code")
    assert status == 200 and len(data["code"]) == 10


# ---------- Wächter am Web-Socket ----------

def test_guarded_http_closes_foreign_connections():
    closed = []

    import socket as socketlib
    pair = socketlib.socketpair(socketlib.AF_UNIX, socketlib.SOCK_STREAM)

    class Transport:
        def get_extra_info(self, name, default=None):
            return {"socket": pair[0], "sockname": "", "peername": ""}.get(name, default)

        def close(self):
            closed.append(True)

        def is_closing(self):
            return bool(closed)

        def set_protocol(self, p):
            pass

        def pause_reading(self):
            pass

        def resume_reading(self):
            pass

    for identity, expect_closed in (("rolle:bauen", True), ("dienst:pocket-frontdoor", False),
                                    ("nutzer:1000", True)):
        closed.clear()
        cls = serve.guarded_http("dienst:pocket-frontdoor",
                                 identify=lambda s, i=identity: peer.Peer(i, 1000, 1))
        loop = asyncio.new_event_loop()
        try:
            try:
                proto = cls(config=_uvicorn_config(), server_state=_server_state(), app_state={}, _loop=loop)
            except TypeError:
                proto = cls(config=_uvicorn_config(), server_state=_server_state(), _loop=loop)
            proto.connection_made(Transport())
        finally:
            loop.close()
        assert bool(closed) == expect_closed, identity


def _uvicorn_config():
    import uvicorn
    async def app(scope, receive, send):
        return None
    cfg = uvicorn.Config(app=app)
    cfg.load()
    return cfg


def _server_state():
    from uvicorn.server import ServerState
    return ServerState()


def test_config_from_env():
    c = Config.from_env({"PKB_HARDENING": "1", "PKB_SETUP_MODE": "1"})
    assert c.hardening and not c.setup_mode and c.web_peer == "dienst:pocket-frontdoor"
    c = Config.from_env({})
    assert not c.hardening and c.setup_mode and c.web_peer == ""
