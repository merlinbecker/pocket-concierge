"""Seite /broker/: Zugang (Zone, Login, CSRF), Einrichtungsmodus, Passkey-Step-up (gemockt), Init, Entsperren."""
import pytest
from fastapi.testclient import TestClient

from pocket_broker import passkey, web

from conftest import HOST, LOGIN, TOKEN, UNSEAL_KEY, files_text

H = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST}


@pytest.fixture
def fake_passkeys(monkeypatch):
    """WebAuthn gemockt: Zeremonien liefern feste Daten, Prüfung nach Kennzeichen im Credential."""
    monkeypatch.setattr(passkey, "registration_options", lambda rp_id, ex: ({"rp": {"id": rp_id}}, b"c" * 32))
    monkeypatch.setattr(passkey, "authentication_options", lambda rp_id, c: ({"rpId": rp_id}, b"a" * 32))

    def reg(cred, challenge, rp_id, origin):
        if cred.get("ok") != 1 or origin != f"https://{HOST}":
            raise passkey.PasskeyError("Registrierung abgelehnt: Test")
        return {"cred_id": cred["id"], "public_key": b"pk", "sign_count": 0}

    def auth(cred, challenge, rp_id, origin, public_key, sign_count):
        if cred.get("ok") != 1:
            raise passkey.PasskeyError("Bestätigung abgelehnt: Test")
        return sign_count + 1

    monkeypatch.setattr(passkey, "verify_registration", reg)
    monkeypatch.setattr(passkey, "verify_authentication", auth)


@pytest.fixture
def client(broker, clock, fake_passkeys):
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    return c


def csrf(c):
    return c.get("/broker/api/state").json()["csrf"]


def post(c, path, body=None, **kw):
    return c.post("/broker/api/" + path, json=body or {}, headers={"X-PKB-CSRF": c.token}, **kw)


@pytest.fixture
def ui(client):
    client.token = csrf(client)
    return client


def register(ui, cid="cred-1", ok=1):
    assert post(ui, "passkey/options", {"purpose": "register"}).status_code == 200
    return post(ui, "passkey/register", {"credential": {"id": cid, "ok": ok}, "name": "Test"})


def stepup(ui, ok=1):
    assert post(ui, "passkey/options", {"purpose": "stepup"}).status_code == 200
    return post(ui, "passkey/stepup", {"credential": {"id": "cred-1", "ok": ok}})


SECRET = {"kind": "http", "name": "bilderrahmen", "value": TOKEN, "base_url": "https://frame.example",
          "methods": ["PUT"], "paths": ["/api/push/v1/frames/{frame_id}/image"], "attributes": {"frame_id": "r1"}}


def test_gate_zone_login(client):
    assert client.get("/broker/api/state", headers={"X-PDC-Zone": "public"}).status_code == 404
    assert client.get("/broker/api/state", headers={"X-PDC-Zone": ""}).status_code == 404
    assert client.get("/broker/api/state", headers={"Tailscale-User-Login": "fremd@example.org"}).status_code == 403
    r = client.get("/broker/")
    assert r.status_code == 200 and "Rechte-Broker" in r.text and r.headers["cache-control"] == "no-store"
    assert "__Host-pkb" in r.headers.get("set-cookie", "")
    assert client.get("/concierge/").status_code == 404


def test_csrf_required(ui):
    r = ui.post("/broker/api/lock", json={})
    assert r.status_code == 403 and r.json()["error"] == "csrf"
    assert post(ui, "lock").status_code == 200


def test_setup_mode_first_passkey_then_stepup_required(ui, broker, cfg):
    st = ui.get("/broker/api/state").json()
    assert st["status"]["setup_open"] and st["passkeys"] == []
    assert register(ui, ok=0).status_code == 403
    r = register(ui)
    assert r.status_code == 200 and r.json()["first"]
    assert broker.store.get_state("rp_id") == HOST
    assert any("erste Passkey" in p.read_text() for p in cfg.notify_dir.glob("*.txt"))
    # Nach der Registrierung gilt der Step-up 15 Minuten; in einer neuen Sitzung nicht.
    other = TestClient(ui.app, base_url=f"https://{HOST}")
    other.headers.update(H)
    other.token = csrf(other)
    r = post(other, "passkey/options", {"purpose": "register"})
    assert r.status_code == 401 and r.json()["error"] == "stepup"
    assert post(other, "passkey/register", {"credential": {"id": "cred-2", "ok": 1}}).status_code == 400


def test_setup_mode_off(ui, cfg):
    cfg.setup_mode = False
    assert post(ui, "passkey/options", {"purpose": "register"}).status_code == 403


def test_stepup_needed_for_widening_actions(ui, broker, clock):
    register(ui)
    clock.advance(16 * 60)                      # Step-up abgelaufen
    for path, body in (("secrets", SECRET), ("grants", {"identity": "rolle:bauen", "secret": "x"}),
                       ("unlock", {}), ("unseal", {"key": UNSEAL_KEY})):
        r = post(ui, path, body)
        assert r.status_code == 401 and r.json()["error"] == "stepup", path
    assert broker.secrets() == []
    assert stepup(ui, ok=0).status_code == 403
    assert stepup(ui).status_code == 200
    assert post(ui, "secrets", SECRET).status_code == 200
    g = post(ui, "grants", {"identity": "rolle:bauen", "secret": "bilderrahmen", "duration": "1d"}).json()
    clock.advance(16 * 60)
    # Entziehen, Sperren, Ablehnen ohne Step-up
    assert post(ui, f"grants/{g['grant']['id']}/revoke").status_code == 200
    assert post(ui, "lock").status_code == 200
    rid = broker.create_request("rolle:bauen", "bilderrahmen", "zweck", "1d")["id"]
    assert post(ui, f"requests/{rid}/deny", {"reason": "nein"}).status_code == 200
    rid = broker.create_request("rolle:bauen", "bilderrahmen", "zweck", "1d")["id"]
    assert post(ui, f"requests/{rid}/approve", {"duration": "1h"}).status_code == 401
    assert post(ui, "unlock").status_code == 401


def test_secret_value_never_in_answers_or_db(ui, broker, cfg):
    register(ui)
    r = post(ui, "secrets", SECRET)
    assert r.status_code == 200 and TOKEN not in r.text
    st = ui.get("/broker/api/state")
    audit = ui.get("/broker/api/audit")
    assert TOKEN not in st.text and TOKEN not in audit.text and audit.json()["chain_ok"]
    assert TOKEN.encode() not in files_text(cfg.data_dir)


def test_init_flow_shows_key_once(cfg, vault, clock, fake_passkeys):
    from pocket_broker.core import Broker
    vault.initialized, vault.sealed = False, True
    b = Broker(cfg, vault=vault, now=clock)
    c = TestClient(web.create_app(b, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    c.token = csrf(c)
    assert c.get("/broker/api/state").json()["status"]["vault"] == "uninitialized"
    r = post(c, "init")
    assert r.status_code == 200 and r.json()["unseal_key"] == UNSEAL_KEY
    assert r.headers["cache-control"] == "no-store"
    assert post(c, "init").status_code == 409
    assert UNSEAL_KEY.encode() not in files_text(cfg.data_dir, cfg.run_dir)
    assert UNSEAL_KEY not in c.get("/broker/api/audit").text


def test_init_needs_stepup_once_passkey_exists(cfg, vault, clock, fake_passkeys):
    from pocket_broker.core import Broker
    vault.initialized, vault.sealed = False, True
    b = Broker(cfg, vault=vault, now=clock)
    c = TestClient(web.create_app(b, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    c.token = csrf(c)
    register(c)
    clock.advance(16 * 60)
    assert post(c, "init").json()["error"] == "stepup"


def test_unseal_via_page(ui, broker, vault, cfg, caplog):
    register(ui)
    vault.seal()
    assert ui.get("/broker/api/state").json()["status"]["vault"] == "sealed"
    r = post(ui, "unseal", {"key": "falsch-falsch"})
    assert r.status_code == 400 and r.json()["error"] == "bad_key" and "falsch-falsch" not in r.text
    r = post(ui, "unseal", {"key": UNSEAL_KEY})
    assert r.status_code == 200 and r.json()["sealed"] is False
    assert vault.unseal_calls[-1] == UNSEAL_KEY          # unverändert durchgereicht
    blob = files_text(cfg.data_dir, cfg.run_dir) + caplog.text.encode() + ui.get("/broker/api/audit").content
    assert UNSEAL_KEY.encode() not in blob


def test_rp_id_pinned(ui):
    register(ui)
    r = ui.post("/broker/api/passkey/options", json={"purpose": "stepup"},
                headers={"X-PKB-CSRF": ui.token, "Host": "anders.example.invalid"})
    assert r.status_code == 403


def test_last_passkey_cannot_be_removed(ui, broker):
    register(ui)
    pid = broker.passkeys()[0]["id"]
    assert post(ui, f"passkey/{pid}/delete").status_code == 400
