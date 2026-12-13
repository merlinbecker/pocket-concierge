"""MCP-Gateway (Spec 059): verbinden (Discovery, DCR, PKCE, state, Code-Tausch), Tokens nur im Tresor,
Erneuerung bei 401 und vor Ablauf mit Rotation, invalid_grant → neu verbinden, Werkzeug-Filter, Sperren,
Größenlimit, SSE, Rückfall über localhost, Trennen, Protokoll ohne Inhalte und Tokens.

Der Dienst ist eine Attrappe im Prozess (``mcp_fakes.FakeService`` als httpx.MockTransport), kein Netz.
"""
import json
import urllib.parse

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_broker import mcp, web

from conftest import HOST, LOGIN, files_text
from mcp_fakes import SERVER_URL, TRANSCRIPT, FakeService

H = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST}
READ = ["get_current_user", "get_file", "get_note", "get_transcript", "list_files"]
ROLE = "rolle:wissen"


@pytest.fixture
def fake(monkeypatch):
    f = FakeService()
    monkeypatch.setattr(mcp, "TRANSPORT", httpx.MockTransport(f.handler))
    return f


@pytest.fixture
def ui(broker, clock, fake):
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    c.token = c.get("/broker/api/state").json()["csrf"]
    return c


def post(c, path, body=None):
    return c.post("/broker/api/" + path, json=body or {}, headers={"X-PKB-CSRF": c.token})


def connect(ui, fake, name="plaud", template="plaud", server_url=SERVER_URL):
    r = post(ui, "mcp", {"template": template, "name": name, "server_url": server_url})
    assert r.status_code == 200, r.text
    r = post(ui, f"mcp/{name}/connect")
    assert r.status_code == 200, r.text
    url = r.json()["authorize_url"]
    back = fake.authorize(url)
    parts = urllib.parse.urlsplit(back)
    r = ui.get(parts.path + "?" + parts.query, follow_redirects=False)
    return url, r


def vault_values(vault, name="plaud"):
    return [v for k, v in vault.data.get(name, {}).items() if k in ("access_token", "refresh_token", "client_id")]


def rpc(broker, method, params=None, msg_id=1, sid="", identity=ROLE, name="plaud"):
    msg = {"jsonrpc": "2.0", "method": method}
    if msg_id is not None:
        msg["id"] = msg_id
    if params is not None:
        msg["params"] = params
    status, body, sid = broker.mcp.handle(identity, name, json.dumps(msg).encode(), sid)
    return status, (json.loads(body) if body else None), sid


def session(broker, identity=ROLE):
    st, res, sid = rpc(broker, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                              "clientInfo": {"name": "test", "version": "1"}}, identity=identity)
    assert st == 200 and "result" in res, res
    rpc(broker, "notifications/initialized", msg_id=None, sid=sid, identity=identity)
    return sid, res


@pytest.fixture
def connected(ui, broker, fake):
    _url, r = connect(ui, fake)
    assert r.status_code == 303 and r.headers["location"].startswith("/broker/?mcp=verbunden"), r.headers
    broker.grant("nutzer", ROLE, "plaud", "7d", mode="mcp", tools=["list_files", "get_transcript", "get_current_user"])
    return broker


# ---------- Verbinden ----------

def test_connect_discovery_dcr_pkce_state(ui, broker, fake, vault, cfg):
    url, r = connect(ui, fake)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    assert url.startswith("https://mcp.dienst.example/authorize?")
    assert q["redirect_uri"] == f"https://{HOST}/broker/oauth/rueckruf"
    assert q["code_challenge_method"] == "S256" and len(q["code_challenge"]) == 43
    assert len(q["state"]) >= 32 and q["resource"] == SERVER_URL
    assert fake.clients[q["client_id"]]["auth"] == "none"
    assert r.status_code == 303 and "mcp=verbunden" in r.headers["location"]
    svc = broker.mcp.services()[0]
    assert svc["state"] == "verbunden" and svc["account"] == "konto@example.org"
    assert "logout" not in svc["tools"] and "list_files" in svc["tools"]
    assert svc["read_tools"] == ["list_files", "get_file", "get_note", "get_transcript", "get_current_user"]
    # Tokens und Client-ID nur im Tresor
    stored = vault.data["plaud"]
    assert stored["access_token"].startswith("pat_") and stored["refresh_token"].startswith("prt_")
    assert stored["client_id"] == q["client_id"]
    state = ui.get("/broker/api/state").text
    audit = json.dumps(broker.store.audit_entries(1000))
    disk = files_text(cfg.data_dir)
    for v in (stored["access_token"], stored["refresh_token"]):
        assert v not in state and v not in audit and v.encode() not in disk
    assert stored["client_id"] not in state
    # Registrierung bleibt beim Neuverbinden (gleiche Rückruf-Adresse)
    post(ui, "mcp/plaud/connect")
    assert fake.registrations == 1


def test_state_checked_once(ui, broker, fake):
    post(ui, "mcp", {"template": "plaud", "server_url": SERVER_URL})
    url = post(ui, "mcp/plaud/connect").json()["authorize_url"]
    back = fake.authorize(url)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(back).query))
    bad = ui.get("/broker/oauth/rueckruf?" + urllib.parse.urlencode({"code": q["code"], "state": "falsch"}),
                 follow_redirects=False)
    assert bad.status_code == 303 and "mcp_fehler" in bad.headers["location"]
    ok = ui.get("/broker/oauth/rueckruf?" + urllib.parse.urlencode(q), follow_redirects=False)
    assert "mcp=verbunden" in ok.headers["location"]
    again = ui.get("/broker/oauth/rueckruf?" + urllib.parse.urlencode(q), follow_redirects=False)
    assert "mcp_fehler" in again.headers["location"]
    # fremder Login kommt gar nicht bis zum Rückruf
    assert ui.get("/broker/oauth/rueckruf?" + urllib.parse.urlencode(q),
                  headers={"Tailscale-User-Login": "fremd@example.org"}).status_code == 403


def test_callback_needs_login_and_csrf_for_api(ui, broker, fake):
    r = ui.post("/broker/api/mcp", json={"template": "plaud"})
    assert r.status_code == 403 and r.json()["error"] == "csrf"
    assert broker.mcp.services() == []


def test_manual_fallback_when_redirect_rejected(ui, broker, fake, cfg):
    fake.reject_redirect = "https://"
    post(ui, "mcp", {"template": "plaud", "server_url": SERVER_URL})
    r = post(ui, "mcp/plaud/connect")
    assert r.status_code == 502 and "localhost" in r.json()["message"]
    r = post(ui, "mcp/plaud/connect", {"manual": True})
    assert r.status_code == 200, r.text
    url = r.json()["authorize_url"]
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A8199%2Fcallback" in url
    back = fake.authorize(url)
    r = post(ui, "mcp/plaud/code", {"url": back})
    assert r.status_code == 200 and r.json()["service"]["state"] == "verbunden"


def test_disconnect_revokes_and_deletes_tokens(connected, ui, fake, vault):
    rt = vault.data["plaud"]["refresh_token"]
    r = post(ui, "mcp/plaud/disconnect", {"revoke": True})
    assert r.status_code == 200 and r.json()["revoked"] is True
    assert rt in fake.revoked
    assert "access_token" not in vault.data["plaud"] and "refresh_token" not in vault.data["plaud"]
    assert connected.mcp.services()[0]["state"] == "getrennt"
    _st, res, _sid = rpc(connected, "initialize", {})
    assert res["error"]["code"] == mcp.ERR_RECONNECT


def test_delete_secret_removes_service(connected, ui, vault):
    assert post(ui, "secrets/plaud/delete").status_code == 200
    assert connected.mcp.services() == [] and "plaud" not in vault.data
    assert connected.grants(ROLE) == []


# ---------- Weiterreichen ----------

def test_tools_filter_and_blocked_calls(connected, fake):
    sid, init = session(connected)
    caps = init["result"]["capabilities"]
    assert "tools" in caps and "resources" not in caps and "prompts" not in caps
    _st, res, _ = rpc(connected, "tools/list", {}, msg_id=2, sid=sid)
    assert [t["name"] for t in res["result"]["tools"]] == ["list_files", "get_transcript", "get_current_user"]
    _st, res, _ = rpc(connected, "tools/call", {"name": "list_files", "arguments": {}}, msg_id=3, sid=sid)
    assert "Aufnahme 1" in res["result"]["content"][0]["text"]
    for tool in ("logout", "login", "delete_file", "get_note", "ganz_neu"):
        _st, res, _ = rpc(connected, "tools/call", {"name": tool, "arguments": {}}, msg_id=4, sid=sid)
        assert res["error"]["code"] == mcp.ERR_DENIED and res["id"] == 4, tool
    assert not any(c["params"] and c["params"].get("name") == "logout" for c in fake.calls)
    _st, res, _ = rpc(connected, "resources/list", {}, msg_id=5, sid=sid)
    assert res["error"]["code"] == mcp.ERR_METHOD
    _st, res, _ = rpc(connected, "ping", {}, msg_id=6, sid=sid)
    assert res["result"] == {}
    # Kopfzeilen beim Dienst: Sitzung, Protokollversion, Accept für JSON und SSE
    last = fake.calls[-1]
    assert last["session"] and last["version"] == "2025-06-18" and "text/event-stream" in last["accept"]


def test_grant_never_allows_login_logout(connected):
    from pocket_broker.core import BrokerError
    for tools in (["logout"], ["list_files", "login"], [], ["bad name"]):
        with pytest.raises(BrokerError):
            connected.grant("nutzer", ROLE, "plaud", "1d", mode="mcp", tools=tools)
    with pytest.raises(BrokerError):
        connected.grant("nutzer", ROLE, "plaud", "1d")        # ohne Modus mcp


def test_role_without_grant_and_lock(connected):
    _st, res, _ = rpc(connected, "tools/call", {"name": "list_files"}, identity="rolle:bauen")
    assert res["error"]["code"] == mcp.ERR_DENIED and "Freigabe" in res["error"]["message"]
    connected.set_lock("nutzer", True)
    _st, res, _ = rpc(connected, "tools/list", {})
    assert res["error"]["code"] == mcp.ERR_DENIED
    connected.set_lock("nutzer", False)
    assert any(e["result"] == "abgelehnt: no_grant" for e in connected.store.audit_entries(100))


def test_refresh_on_401_with_rotation(connected, fake, vault):
    sid, _ = session(connected)
    old_rt = vault.data["plaud"]["refresh_token"]
    fake.expire_access()
    _st, res, _ = rpc(connected, "tools/call", {"name": "list_files", "arguments": {}}, msg_id=7, sid=sid)
    assert "result" in res, res
    new_rt = vault.data["plaud"]["refresh_token"]
    assert new_rt != old_rt and new_rt in fake.refresh and old_rt not in fake.refresh
    assert any(e["event"] == "mcp-erneuert" and e["result"] == "ok" for e in connected.store.audit_entries(100))
    assert all(t.get("resource") == SERVER_URL for t in fake.token_requests)


def test_refresh_before_expiry(connected, fake, vault, clock):
    sid, _ = session(connected)
    old_at = vault.data["plaud"]["access_token"]
    clock.advance(3600 - 60)
    _st, res, _ = rpc(connected, "tools/call", {"name": "list_files", "arguments": {}}, msg_id=8, sid=sid)
    assert "result" in res
    assert vault.data["plaud"]["access_token"] != old_at
    assert fake.seen_auth[-1] == vault.data["plaud"]["access_token"]


def test_invalid_grant_needs_reconnect_and_notifies(connected, fake, vault, cfg):
    sid, _ = session(connected)
    fake.expire_access()
    fake.refresh_invalid = True
    _st, res, _ = rpc(connected, "tools/call", {"name": "list_files", "arguments": {}}, msg_id=9, sid=sid)
    assert res["error"]["code"] == mcp.ERR_RECONNECT
    assert connected.mcp.services()[0]["state"] == "neu-verbinden"
    assert "refresh_token" not in vault.data["plaud"] and vault.data["plaud"]["client_id"]
    notes = files_text(cfg.notify_dir).decode()
    assert "neu verbunden" in notes and "plaud" in notes
    assert connected.status()["mcp"] == {"total": 1, "connected": 0, "reconnect": 1, "proposals": 0}
    # zweiter Fehler: kein zweiter Hinweis
    rpc(connected, "tools/list", {}, msg_id=10, sid=sid)
    notes = [p.read_text() for p in cfg.notify_dir.iterdir()]
    assert sum("muss neu verbunden" in n for n in notes) == 1


def test_size_limit(connected, fake, cfg):
    sid, _ = session(connected)
    cfg.mcp_max_response = 64 * 1024
    fake.big = 200 * 1024
    _st, res, _ = rpc(connected, "tools/call", {"name": "get_transcript", "arguments": {"file_id": "f1"}}, msg_id=11,
                      sid=sid)
    assert res["error"]["code"] == mcp.ERR_TOO_LARGE
    fake.sse = True
    _st, res, _ = rpc(connected, "tools/call", {"name": "get_transcript", "arguments": {"file_id": "f1"}}, msg_id=12,
                      sid=sid)
    assert res["error"]["code"] == mcp.ERR_TOO_LARGE


def test_sse_response(connected, fake):
    sid, _ = session(connected)
    fake.sse = True
    _st, res, _ = rpc(connected, "tools/call", {"name": "get_transcript", "arguments": {"file_id": "f1"}}, msg_id=13,
                      sid=sid)
    assert res["id"] == 13 and TRANSCRIPT in res["result"]["content"][0]["text"]
    _st, res, _ = rpc(connected, "tools/list", {}, msg_id=14, sid=sid)
    assert len(res["result"]["tools"]) == 3


def test_upstream_session_lost_reinitializes(connected, fake):
    sid, _ = session(connected)
    fake.sessions.clear()
    _st, res, _ = rpc(connected, "tools/call", {"name": "list_files", "arguments": {}}, msg_id=15, sid=sid)
    assert "result" in res
    inits = [c for c in fake.calls if c["method"] == "initialize"]
    assert inits[-1]["params"]["clientInfo"]["name"] == "test"    # mit den Angaben des Clients wiederholt


def test_without_session_broker_initializes(connected, fake):
    st, res, sid = rpc(connected, "tools/list", {}, msg_id=16)
    assert st == 200 and len(res["result"]["tools"]) == 3 and sid


def test_invalid_messages(connected):
    st, body, _ = connected.mcp.handle(ROLE, "plaud", b"{kaputt", "")
    assert json.loads(body)["error"]["code"] == -32700
    st, body, _ = connected.mcp.handle(ROLE, "plaud", b'[{"jsonrpc":"2.0","id":1,"method":"ping"}]', "")
    assert json.loads(body)["error"]["code"] == -32600
    st, body, _ = connected.mcp.handle(ROLE, "plaud", b'{"jsonrpc":"2.0","id":1,"result":{}}', "")
    assert st == 202 and body == b""


def test_audit_without_contents_or_tokens(connected, fake, vault):
    sid, _ = session(connected)
    rpc(connected, "tools/call", {"name": "get_transcript", "arguments": {"file_id": "f1" * 200}}, msg_id=17, sid=sid)
    rpc(connected, "tools/call", {"name": "logout", "arguments": {}}, msg_id=18, sid=sid)
    entries = [e for e in connected.store.audit_entries(200) if e["event"] == "mcp-aufruf"]
    ok = [e for e in entries if e["result"] == "ok"][0]
    assert ok["actor"] == ROLE and ok["secret"] == "plaud" and ok["target"] == "tools/call get_transcript"
    assert ok["size"] > len(TRANSCRIPT) and " ms" in ok["detail"] and "f1f1" in ok["detail"]
    assert len(ok["detail"]) <= 200
    assert any(e["target"] == "tools/call logout" and e["result"] == "abgelehnt: tool" for e in entries)
    text = json.dumps(connected.store.audit_entries(1000))
    assert TRANSCRIPT not in text and "konto@example.org" not in text
    for v in vault_values(vault):
        assert v not in text


def test_allowed_list_and_web_grant(ui, connected):
    assert connected.mcp.allowed(ROLE)[0]["tools"] == ["get_current_user", "get_transcript", "list_files"]
    assert connected.mcp.allowed("rolle:bauen") == []
    r = post(ui, "grants", {"identity": "rolle:bauen", "secret": "plaud", "duration": "1d",
                            "tools": ["list_files", "get_note"]})
    assert r.status_code == 200, r.text
    assert connected.mcp.allowed("rolle:bauen")[0]["tools"] == ["get_note", "list_files"]
    assert post(ui, "grants", {"identity": "rolle:bauen", "secret": "plaud", "tools": ["logout"]}).status_code == 400
    state = ui.get("/broker/api/state").json()
    assert state["mcp"]["templates"]["plaud"]["server_url"] == "https://mcp.plaud.ai/mcp"
    g = [g for g in state["grants"] if g["identity"] == "rolle:bauen"][0]
    assert json.loads(g["tools"]) == ["get_note", "list_files"]


def test_request_from_role_gets_read_preset(connected):
    req = connected.create_request("rolle:bauen", "plaud", "Aufnahmen lesen", "7d")
    res = connected.decide("nutzer", req["id"], True)
    assert res["grant"]["tools"] == sorted(READ)


def test_name_checks(ui):
    assert post(ui, "mcp", {"name": "einrichten", "server_url": SERVER_URL}).status_code == 400
    assert post(ui, "mcp", {"name": "x", "server_url": "http://mcp.dienst.example/mcp"}).status_code == 400
    assert post(ui, "mcp", {"template": "plaud", "server_url": SERVER_URL}).status_code == 200
    assert post(ui, "mcp", {"template": "plaud", "server_url": SERVER_URL}).status_code == 409
    assert post(ui, "secrets", {"kind": "mcp", "name": "y"}).status_code == 400


def test_audit_retention_configurable():
    from pocket_broker.config import Config
    assert Config.from_env({}).audit_days == 90
    assert Config.from_env({"PKB_AUDIT_DAYS": "30"}).audit_days == 30
    assert Config.from_env({"PKB_AUDIT_DAYS": "kaputt"}).audit_days == 90
    assert Config.from_env({"PKB_MCP_MAX_MB": "50"}).mcp_max_response == 50 * 1024 * 1024
    assert Config.from_env({}).mcp_max_response == 20 * 1024 * 1024


def test_page_has_mcp_section(ui):
    assert 'id="mcp"' in ui.get("/broker/").text
    r = ui.get("/broker/static/mcp.js")
    assert r.status_code == 200 and "renderMcp" in r.text


# ---------- Offene Anfrage aus der Konfiguration (Ergänzung 13.12.) ----------

VORSCHLAG = "plaud:wissen,bauen:lesen"


def test_proposal_from_config_idempotent(broker, cfg, fake):
    res = broker.mcp.apply_proposals(VORSCHLAG)
    assert res == {"created": ["plaud"], "changed": ["plaud"], "errors": []}
    svc = broker.mcp.services()[0]
    assert svc["server_url"] == "https://mcp.plaud.ai/mcp" and svc["state"] == "neu"
    assert [g["identity"] for g in svc["proposal"]["grants"]] == ["rolle:wissen", "rolle:bauen"]
    assert svc["proposal"]["grants"][0]["tools"] == sorted(READ)
    assert broker.status()["mcp"]["proposals"] == 1
    notes = [p.read_text() for p in cfg.notify_dir.iterdir()]
    assert len(notes) == 1 and "Plaud verbinden" in notes[0]
    # zweiter Lauf (pocket-update, Neustart des Brokers): nichts doppelt, kein zweiter Hinweis
    assert broker.mcp.apply_proposals(VORSCHLAG) == {"created": [], "changed": [], "errors": []}
    assert len(broker.mcp.services()) == 1 and len(list(cfg.notify_dir.iterdir())) == 1
    # geänderte Konfiguration: neuer Vorschlag; entfernte Konfiguration: Vorschlag weg
    assert broker.mcp.apply_proposals("plaud:wissen")["changed"] == ["plaud"]
    broker.mcp.apply_proposals("")
    assert broker.mcp.services()[0]["proposal"] is None
    # ungültige Einträge: Fehler, nichts angelegt
    res = broker.mcp.apply_proposals("unbekannt:wissen plaud:wissen:logout kaputt")
    assert len(res["errors"]) == 3 and res["changed"] == []


def test_no_proposal_when_connected(ui, broker, fake, cfg):
    post(ui, "mcp", {"template": "plaud", "server_url": SERVER_URL})
    url = post(ui, "mcp/plaud/connect").json()["authorize_url"]
    back = urllib.parse.urlsplit(fake.authorize(url))
    ui.get(back.path + "?" + back.query, follow_redirects=False)
    assert broker.mcp.apply_proposals(VORSCHLAG)["changed"] == []
    assert broker.mcp.services()[0]["proposal"] is None and broker.status()["mcp"]["proposals"] == 0


def test_confirm_proposal_with_grants_in_one_step(ui, broker, fake, cfg, vault):
    broker.mcp.apply_proposals(VORSCHLAG)
    broker.store.x("UPDATE mcp_services SET server_url=? WHERE name='plaud'", (SERVER_URL,))   # Attrappe statt Dienst
    broker.store.x("UPDATE secrets SET base_url=? WHERE name='plaud'", (SERVER_URL,))
    state = ui.get("/broker/api/state").json()
    prop = state["mcp"]["services"][0]["proposal"]
    chosen = [g for g in prop["grants"] if g["identity"] == "rolle:wissen"]       # eine Freigabe abgewählt
    r = post(ui, "mcp/plaud/connect", {"grants": chosen, "duration": "unbefristet"})
    assert r.status_code == 200, r.text
    assert broker.grants("rolle:wissen") == []            # erst nach der Anmeldung
    back = urllib.parse.urlsplit(fake.authorize(r.json()["authorize_url"]))
    res = ui.get(back.path + "?" + back.query, follow_redirects=False)
    assert "mcp=verbunden" in res.headers["location"]
    svc = broker.mcp.services()[0]
    assert svc["state"] == "verbunden" and svc["proposal"] is None
    g = broker.mcp.allowed("rolle:wissen")
    assert g[0]["tools"] == sorted(READ) and g[0]["expires"] is None
    assert broker.mcp.allowed("rolle:bauen") == []
    assert (cfg.outbox / "rolle-neustart--wissen").exists() and not (cfg.outbox / "rolle-neustart--bauen").exists()
    assert any(e["event"] == "mcp-vorschlag" and e["result"] == "bestätigt" for e in broker.store.audit_entries(100))
    # Vorschlag kommt nach dem Verbinden nicht wieder
    assert broker.mcp.apply_proposals(VORSCHLAG)["changed"] == []


def test_confirm_checks_grants_before_login(ui, broker, fake):
    broker.mcp.apply_proposals(VORSCHLAG)
    r = post(ui, "mcp/plaud/connect", {"grants": [{"identity": "rolle:wissen", "tools": ["logout"]}]})
    assert r.status_code == 400
    r = post(ui, "mcp/plaud/connect", {"grants": [{"identity": "irgendwer", "tools": ["list_files"]}]})
    assert r.status_code == 400


def test_dismiss_proposal(ui, broker, fake):
    broker.mcp.apply_proposals(VORSCHLAG)
    assert post(ui, "mcp/plaud/dismiss").status_code == 200
    assert broker.mcp.services()[0]["proposal"] is None
    assert broker.mcp.apply_proposals(VORSCHLAG)["changed"] == []     # gleiche Konfiguration: bleibt weg
    assert broker.mcp.apply_proposals("plaud:wissen")["changed"] == ["plaud"]
    assert post(ui, "mcp/nix/dismiss").status_code == 404
