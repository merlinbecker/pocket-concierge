"""Seite /broker/: Zugang (Zone, Login, CSRF), Step-up über eine frische GitHub-Anmeldung (pocket-server als
Attrappe), Ersteinrichtung mit einfacher Bestätigung, Init, Entsperren auch bei versiegeltem Tresor."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from pocket_broker import web
from pocket_broker.config import Config
from pocket_broker.core import Broker

from conftest import HOST, LOGIN, TOKEN, UNSEAL_KEY, FakeServer, files_text

H = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST}


@pytest.fixture
def client(broker, clock):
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


def github_stepup(ui, pserver, clock, age=0, account=FakeServer.OWNER):
    """Wie im Browser: Kennung holen, „bei GitHub anmelden“ (Attrappe bestätigt), zurück, prüfen."""
    r = post(ui, "stepup/github")
    assert r.status_code == 200
    url = r.json()["url"]
    assert url.startswith("/auth/github/start?") and "next=%2Fbroker%2F" in url
    nonce = url.split("stepup=", 1)[1].split("&", 1)[0]
    pserver.confirm(nonce, clock() - age, account)
    return post(ui, "stepup/github/check")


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


def test_reading_without_stepup(ui, broker):
    """Im Tailnet ist Ansehen ohne Anmeldung erlaubt."""
    st = ui.get("/broker/api/state").json()
    assert st["stepup"] == 0 and st["status"]["github_ready"] is True and not st["status"]["setup_open"]
    assert "passkeys" not in st and ui.get("/broker/api/audit").status_code == 200


def test_stepup_needed_for_widening_actions(ui, broker, clock, pserver):
    for path, body in (("secrets", SECRET), ("grants", {"identity": "rolle:bauen", "secret": "x"}),
                       ("unlock", {}), ("unseal", {"key": UNSEAL_KEY}), ("init", {})):
        r = post(ui, path, body)
        assert r.status_code == 401 and r.json()["error"] == "stepup", path
    assert broker.secrets() == []
    assert github_stepup(ui, pserver, clock).status_code == 200
    assert ui.get("/broker/api/state").json()["stepup_kind"] == "github"
    # mehrere Aktionen innerhalb der 5 Minuten
    assert post(ui, "secrets", SECRET).status_code == 200
    g = post(ui, "grants", {"identity": "rolle:bauen", "secret": "bilderrahmen", "duration": "1d"}).json()
    clock.advance(5 * 60 + 1)
    # Entziehen, Sperren, Ablehnen ohne Step-up (schränken nur ein)
    assert post(ui, f"grants/{g['grant']['id']}/revoke").status_code == 200
    assert post(ui, "lock").status_code == 200
    rid = broker.create_request("rolle:bauen", "bilderrahmen", "zweck", "1d")["id"]
    assert post(ui, f"requests/{rid}/deny", {"reason": "nein"}).status_code == 200
    rid = broker.create_request("rolle:bauen", "bilderrahmen", "zweck", "1d")["id"]
    assert post(ui, f"requests/{rid}/approve", {"duration": "1h"}).status_code == 401
    assert post(ui, "unlock").status_code == 401
    events = [e["event"] for e in ui.get("/broker/api/audit").json()["entries"]]
    assert "step-up" in events


def test_github_stepup_must_be_fresh(ui, broker, clock, pserver):
    assert github_stepup(ui, pserver, clock, age=5 * 60 + 5).status_code == 403
    assert post(ui, "secrets", SECRET).status_code == 401
    # Rest der 5 Minuten zählt ab der Anmeldung bei GitHub
    assert github_stepup(ui, pserver, clock, age=4 * 60).status_code == 200
    assert 50 <= ui.get("/broker/api/state").json()["stepup"] <= 60


def test_github_stepup_without_confirmation(ui, pserver):
    assert post(ui, "stepup/github/check").status_code == 400          # nichts angefordert
    assert post(ui, "stepup/github").status_code == 200
    r = post(ui, "stepup/github/check")
    assert r.status_code == 403 and r.json()["error"] == "forbidden"
    pserver.up = False
    assert post(ui, "stepup/github/check").status_code == 503


def test_github_nonce_bound_to_session(ui, client, broker, clock, pserver):
    r = post(ui, "stepup/github")
    nonce = r.json()["url"].split("stepup=", 1)[1].split("&", 1)[0]
    pserver.confirm(nonce, clock())
    other = TestClient(ui.app, base_url=f"https://{HOST}")
    other.headers.update(H)
    other.token = csrf(other)
    assert post(other, "stepup/github/check").status_code == 400    # andere Sitzung kennt die Kennung nicht
    assert post(ui, "stepup/github/check").status_code == 200


def test_simple_confirmation_only_without_github(ui, broker, pserver):
    assert post(ui, "stepup/simple").status_code == 403                # GitHub eingerichtet: zu
    pserver.ready = False
    st = ui.get("/broker/api/state").json()["status"]
    assert st["setup_open"] and st["github_ready"] is False
    r = post(ui, "stepup/simple")
    assert r.status_code == 200
    assert ui.get("/broker/api/state").json()["stepup_kind"] == "einfach"
    entry = ui.get("/broker/api/audit", params={"event": "step-up"}).json()["entries"][0]
    assert "ohne zweiten Faktor" in entry["detail"]
    assert post(ui, "secrets", SECRET).status_code == 200


def test_simple_confirmation_closed_if_server_silent(ui, pserver):
    pserver.up = False
    assert post(ui, "stepup/simple").status_code == 403                # im Zweifel zu


def test_simple_confirmation_with_hardening_needs_code(cfg, vault, clock, pserver):
    cfg.hardening = True
    b = Broker(cfg, vault=vault, now=clock)
    c = TestClient(web.create_app(b, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    c.token = csrf(c)
    pserver.ready = False
    r = post(c, "stepup/simple")
    assert r.status_code == 403 and r.json()["error"] == "setup_code"
    code = b.new_setup_code("admin")["code"]
    assert post(c, "stepup/simple", {"setup_code": code}).status_code == 200
    assert post(c, "stepup/simple", {"setup_code": code}).status_code == 403   # nur einmal


def test_secret_value_never_in_answers_or_db(ui, broker, cfg, clock, pserver):
    github_stepup(ui, pserver, clock)
    r = post(ui, "secrets", SECRET)
    assert r.status_code == 200 and TOKEN not in r.text
    st = ui.get("/broker/api/state")
    audit = ui.get("/broker/api/audit")
    assert TOKEN not in st.text and TOKEN not in audit.text and audit.json()["chain_ok"]
    assert TOKEN.encode() not in files_text(cfg.data_dir)


def test_first_setup_flow(cfg, vault, clock, pserver):
    """Henne-Ei: ohne GitHub einfach bestätigen, OpenBao einrichten, GitHub-Werte eintragen; danach zu."""
    vault.initialized, vault.sealed = False, True
    pserver.ready = False
    b = Broker(cfg, vault=vault, now=clock)
    c = TestClient(web.create_app(b, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    c.token = csrf(c)
    assert c.get("/broker/api/state").json()["status"]["vault"] == "uninitialized"
    assert post(c, "init").status_code == 401
    assert post(c, "stepup/simple").status_code == 200
    r = post(c, "init")
    assert r.status_code == 200 and r.json()["unseal_key"] == UNSEAL_KEY
    assert r.headers["cache-control"] == "no-store"
    assert post(c, "init").status_code == 409
    assert UNSEAL_KEY.encode() not in files_text(cfg.data_dir, cfg.run_dir)
    assert UNSEAL_KEY not in c.get("/broker/api/audit").text
    r = post(c, "secrets", {"kind": "service", "name": "github-oauth", "service": "pocket-server",
                            "credential": "github-oauth", "fields": {"PDC_GITHUB_CLIENT_ID": "Ov23liTEST",
                                                                     "PDC_GITHUB_CLIENT_SECRET": "geheim-test-1",
                                                                     "PDC_GITHUB_ALLOWED_ID": "4242"}})
    assert r.status_code == 200
    pserver.ready = True                                                # pocket-server hat die Datei gelesen
    other = TestClient(c.app, base_url=f"https://{HOST}")
    other.headers.update(H)
    other.token = csrf(other)
    assert post(other, "stepup/simple").status_code == 403


def test_unseal_while_sealed_via_github(ui, broker, vault, cfg, clock, pserver, caplog):
    """Nach einem Neustart: Tresor versiegelt, die GitHub-Werte liegen bei pocket-server; Step-up geht trotzdem."""
    vault.seal()
    assert ui.get("/broker/api/state").json()["status"]["vault"] == "sealed"
    assert github_stepup(ui, pserver, clock).status_code == 200
    r = post(ui, "unseal", {"key": "falsch-falsch"})
    assert r.status_code == 400 and r.json()["error"] == "bad_key" and "falsch-falsch" not in r.text
    r = post(ui, "unseal", {"key": UNSEAL_KEY})
    assert r.status_code == 200 and r.json()["sealed"] is False
    assert vault.unseal_calls[-1] == UNSEAL_KEY
    blob = files_text(cfg.data_dir, cfg.run_dir) + caplog.text.encode() + ui.get("/broker/api/audit").content
    assert UNSEAL_KEY.encode() not in blob


def test_passkey_endpoints_gone(ui):
    for path in ("passkey/options", "passkey/register", "passkey/stepup", "passkey/1/delete"):
        assert post(ui, path).status_code in (404, 405)


def test_old_passkey_table_migrated(tmp_path, vault, clock):
    cfg = Config(data_dir=tmp_path / "d", run_dir=tmp_path / "r", allowed_logins={LOGIN})
    cfg.data_dir.mkdir(parents=True)
    db = sqlite3.connect(cfg.db_path)
    db.execute("CREATE TABLE passkeys (id INTEGER PRIMARY KEY, cred_id TEXT, public_key BLOB, sign_count INT, "
               "name TEXT, created REAL, last_used REAL)")
    db.execute("INSERT INTO passkeys VALUES (1, 'c', x'00', 0, 'alt', 1, 1)")
    db.execute("CREATE TABLE state (key TEXT PRIMARY KEY, value TEXT)")
    db.execute("INSERT INTO state VALUES ('rp_id', 'alt.example.invalid')")
    db.commit()
    db.close()
    b = Broker(cfg, vault=vault, now=clock)
    assert not b.store.one("SELECT name FROM sqlite_master WHERE name='passkeys'")
    assert b.store.get_state("rp_id") == ""
    assert b.store.audit_entries(event="passkeys-entfallen")
    Broker(cfg, vault=vault, now=clock)                                 # zweiter Start: nichts mehr zu tun
    assert len(b.store.audit_entries(event="passkeys-entfallen")) == 1
