"""MCP-Gateway Ende zu Ende (Spec 059): stdio-Brücke pocket-mcp über den echten Rollen-Socket und
``pocket-mcp einrichten`` (.mcp.json: fremde Einträge bleiben, idempotent, Broker weg → nichts ändert sich).

Rollen-Socket echt, Erkennung der Rolle gemockt, Tresor und Dienst als Attrappen (kein Netz).
"""
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import pytest

from pocket_broker import mcp, peer, roleapi

from conftest import files_text
from mcp_fakes import SERVER_URL, FakeService

REPO = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-I", str(REPO / "host" / "lib" / "pocket_mcp.py")]
ROLE = "rolle:wissen"


@pytest.fixture
def fake(monkeypatch):
    f = FakeService()
    monkeypatch.setattr(mcp, "TRANSPORT", httpx.MockTransport(f.handler))
    return f


@pytest.fixture
def service(broker, fake):
    """Verbundener Dienst „plaud“ (Vorlage) mit Freigabe für die Wissens-Rolle."""
    broker.mcp.create("nutzer", {"template": "plaud", "server_url": SERVER_URL})
    url = broker.mcp.start("nutzer", "plaud", "https://broker.example.invalid/broker/oauth/rueckruf")["authorize_url"]
    broker.mcp.finish_manual("nutzer", "plaud", fake.authorize(url))
    broker.grant("nutzer", ROLE, "plaud", "7d", mode="mcp", tools=["list_files", "get_transcript"])
    return broker


@pytest.fixture
def sock(broker):
    d = Path(tempfile.mkdtemp(prefix="pkm-", dir="/tmp"))
    who = {"identity": ROLE}

    class Handler(roleapi.RoleHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(who["identity"], uid, pid)

    path = d / "role.sock"
    srv = roleapi.make_server(broker, str(path), handler=Handler)
    roleapi.serve_in_thread(srv)
    yield path, who
    srv.shutdown()
    srv.server_close()
    for p in d.iterdir():
        p.unlink()
    os.rmdir(d)


def run(path, *args, stdin="", home=None, cwd=None):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PKB_ROLE_SOCKET": str(path), "LANG": "C.UTF-8",
           "HOME": str(home or os.environ.get("HOME", "/tmp"))}
    return subprocess.run(CLI + list(args), input=stdin.encode(), capture_output=True, env=env, cwd=cwd, timeout=60)


def lines(*msgs):
    return "".join(json.dumps(m) + "\n" for m in msgs)


def test_bridge_end_to_end(service, sock, fake, vault, cfg, tmp_path):
    path, _who = sock
    stdin = lines(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "claude", "version": "x"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_files", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "logout", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "prompts/list", "params": {}},
    ) + "kein json\n"
    n_before = len(fake.calls)
    r = run(path, "plaud", stdin=stdin)
    assert r.returncode == 0, r.stderr
    out = [json.loads(x) for x in r.stdout.decode().splitlines()]
    by_id = {m.get("id"): m for m in out}
    assert by_id[1]["result"]["serverInfo"]["name"] == "fake"
    assert [t["name"] for t in by_id[2]["result"]["tools"]] == ["list_files", "get_transcript"]
    assert "Aufnahme 1" in by_id[3]["result"]["content"][0]["text"]
    assert by_id[4]["error"]["code"] == mcp.ERR_DENIED
    assert by_id[5]["error"]["code"] == mcp.ERR_METHOD
    assert by_id[None]["error"]["code"] == -32700
    assert len(out) == 6                     # Notification ohne Antwort
    # Was die Rolle sieht: kein Token, keine Client-ID
    seen = r.stdout + r.stderr
    for k in ("access_token", "refresh_token", "client_id"):
        assert vault.data["plaud"][k].encode() not in seen
    assert vault.data["plaud"]["access_token"].encode() not in files_text(cfg.data_dir)
    # Eine Sitzung beim Dienst für alle Aufrufe der Brücke
    assert len({c["session"] for c in fake.calls[n_before:] if c["method"] != "initialize"}) == 1


def test_bridge_broker_unreachable(tmp_path):
    r = run(tmp_path / "fehlt.sock", "plaud", stdin=lines({"jsonrpc": "2.0", "id": 9, "method": "tools/list"}))
    assert r.returncode == 0
    msg = json.loads(r.stdout)
    assert msg["id"] == 9 and msg["error"]["code"] == -32000 and "Broker nicht erreichbar" in msg["error"]["message"]


def test_bridge_no_grant(service, sock):
    path, who = sock
    who["identity"] = "rolle:bauen"
    r = run(path, "plaud", stdin=lines({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}))
    assert json.loads(r.stdout)["error"]["code"] == mcp.ERR_DENIED


def setup_dir(tmp_path):
    d = tmp_path / "roles" / "wissen"
    (d / ".claude").mkdir(parents=True)
    (d / ".mcp.json").write_text(json.dumps({"mcpServers": {
        "andere": {"command": "npx", "args": ["-y", "irgendwas"]},
        "alt": {"command": "pocket-mcp", "args": ["alt"]}}, "sonst": 1}))
    (d / ".claude" / "settings.local.json").write_text(json.dumps(
        {"permissions": {"allow": ["Bash(ls:*)"]}, "enabledMcpjsonServers": ["andere", "alt"]}))
    return d


def test_setup_mcp_json(service, sock, tmp_path):
    path, _who = sock
    d = setup_dir(tmp_path)
    r = run(path, "einrichten", "--dir", str(d))
    assert r.returncode == 0, r.stderr
    assert b"neu: plaud" in r.stdout and b"entfernt: alt" in r.stdout
    data = json.loads((d / ".mcp.json").read_text())
    assert data["sonst"] == 1
    assert data["mcpServers"] == {"andere": {"command": "npx", "args": ["-y", "irgendwas"]},
                                  "plaud": {"command": "pocket-mcp", "args": ["plaud"]}}
    settings = json.loads((d / ".claude" / "settings.local.json").read_text())
    assert settings["enabledMcpjsonServers"] == ["andere", "plaud"]
    assert settings["permissions"] == {"allow": ["Bash(ls:*)"]}
    before = ((d / ".mcp.json").stat().st_mtime_ns, (d / ".claude" / "settings.local.json").stat().st_mtime_ns)
    r = run(path, "einrichten", "--dir", str(d))
    assert r.returncode == 0 and b"unver\xc3\xa4ndert" in r.stdout
    after = ((d / ".mcp.json").stat().st_mtime_ns, (d / ".claude" / "settings.local.json").stat().st_mtime_ns)
    assert before == after
    # Standardverzeichnis ~/roles/<rolle> aus der Identität
    r = run(path, "einrichten", home=tmp_path)
    assert r.returncode == 0 and b"unver\xc3\xa4ndert" in r.stdout


def test_setup_foreign_same_name_and_revoked(service, sock, tmp_path):
    path, _who = sock
    d = tmp_path / "w"
    d.mkdir()
    (d / ".mcp.json").write_text(json.dumps({"mcpServers": {"plaud": {"type": "http", "url": "https://x.example"}}}))
    r = run(path, "einrichten", "--dir", str(d))
    assert r.returncode == 0 and b"fremder Eintrag" in r.stdout
    assert json.loads((d / ".mcp.json").read_text())["mcpServers"]["plaud"]["type"] == "http"
    assert not (d / ".claude" / "settings.local.json").exists() or \
        "plaud" not in json.loads((d / ".claude" / "settings.local.json").read_text()).get("enabledMcpjsonServers", [])
    # Freigabe entzogen: eigener Eintrag verschwindet
    e = tmp_path / "e"
    e.mkdir()
    run(path, "einrichten", "--dir", str(e))
    assert "plaud" in json.loads((e / ".mcp.json").read_text())["mcpServers"]
    gid = service.grants(ROLE)[0]["id"]
    service.revoke("nutzer", gid)
    r = run(path, "einrichten", "--dir", str(e))
    assert r.returncode == 0 and b"entfernt: plaud" in r.stdout
    assert json.loads((e / ".mcp.json").read_text())["mcpServers"] == {}
    assert json.loads((e / ".claude" / "settings.local.json").read_text())["enabledMcpjsonServers"] == []


def test_setup_broker_unreachable_changes_nothing(tmp_path):
    d = setup_dir(tmp_path)
    before = (d / ".mcp.json").read_text()
    r = run(tmp_path / "fehlt.sock", "einrichten", "--dir", str(d))
    assert r.returncode == 69 and (d / ".mcp.json").read_text() == before


def test_setup_broken_json_untouched(service, sock, tmp_path):
    path, _who = sock
    d = tmp_path / "k"
    d.mkdir()
    (d / ".mcp.json").write_text("{kaputt")
    r = run(path, "einrichten", "--dir", str(d))
    assert r.returncode == 1 and (d / ".mcp.json").read_text() == "{kaputt"


def test_setup_without_services_creates_nothing(broker, sock, tmp_path):
    path, _who = sock
    d = tmp_path / "leer"
    d.mkdir()
    r = run(path, "einrichten", "--dir", str(d))
    assert r.returncode == 0 and not (d / ".mcp.json").exists()


def test_list_and_role_query_only_for_root(service, sock):
    path, _who = sock
    r = run(path, "liste")
    assert r.returncode == 0 and b"plaud" in r.stdout and b"get_transcript, list_files" in r.stdout
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(str(path))
    conn = http.client.HTTPConnection("localhost")
    conn.sock = s
    conn.request("GET", "/v1/mcp?rolle=bauen")
    res = conn.getresponse()
    assert (res.status == 403) == (os.geteuid() != 0)
    conn.close()
    if os.geteuid() != 0:
        assert run(path, "einrichten", "--rolle", "bauen", "--dir", "/tmp").returncode == 2
