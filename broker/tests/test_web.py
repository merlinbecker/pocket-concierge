"""Seite /broker/: Zugang (Zone, Tailscale-Login, CSRF), Ändern im Tailnet und von außen ohne Step-up (Korrektur
2026-11-30, Spec 034), Akteur tailnet:<login> bzw. github:<login> des Eigentümers im Protokoll, Init, Entsperren, Migration der alten Passkey-Tabelle."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from pocket_broker import web
from pocket_broker.config import Config
from pocket_broker.core import Broker

from conftest import HOST, LOGIN, TOKEN, UNSEAL_KEY, files_text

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


SECRET = {"kind": "http", "name": "bilderrahmen", "value": TOKEN, "base_url": "https://frame.example",
          "methods": ["PUT"], "paths": ["/api/push/v1/frames/{frame_id}/image"], "attributes": {"frame_id": "r1"}}


def test_gate_zone_login(client):
    assert client.get("/broker/api/state", headers={"X-PDC-Zone": "irgendwas"}).status_code == 404
    assert client.get("/broker/api/state", headers={"X-PDC-Zone": ""}).status_code == 404
    assert client.get("/broker/api/state", headers={"Tailscale-User-Login": "fremd@example.org"}).status_code == 403
    r = client.get("/broker/")
    assert r.status_code == 200 and "Rechte-Broker" in r.text and r.headers["cache-control"] == "no-store"
    assert "__Host-pkb" in r.headers.get("set-cookie", "")
    assert client.get("/concierge/").status_code == 404
    assert client.get("/broker/api/state", headers={"X-PDC-Zone": "public"}).status_code == 200   # Spec 018


def test_csrf_required(ui):
    r = ui.post("/broker/api/lock", json={})
    assert r.status_code == 403 and r.json()["error"] == "csrf"
    assert post(ui, "lock").status_code == 200


def test_tailnet_may_change_without_stepup(ui, broker, clock):
    """Korrektur des Nutzers: im Tailnet volle Rechte allein über die Tailscale-Identität, Akteur tailnet:<login>."""
    st = ui.get("/broker/api/state").json()
    assert st["actor"] == f"tailnet:{LOGIN}" and st["status"]["access"] == "tailnet"
    assert st["zone"] == "tailnet" and "stepup" not in st and "passkeys" not in st
    assert post(ui, "secrets", SECRET).status_code == 200
    g = post(ui, "grants", {"identity": "rolle:bauen", "secret": "bilderrahmen", "duration": "1d"})
    assert g.status_code == 200
    gid = g.json()["grant"]["id"]
    assert post(ui, f"grants/{gid}/extend", {"duration": "7d"}).status_code == 200
    rid = broker.create_request("rolle:bauen", "bilderrahmen", "zweck", "1d")["id"]
    assert post(ui, f"requests/{rid}/approve", {"duration": "1h"}).status_code == 200
    assert post(ui, "lock").status_code == 200
    assert post(ui, "unlock").status_code == 200
    gid = ui.get("/broker/api/state").json()["grants"][0]["id"]   # Freigabe aus der Anfrage ersetzt die alte
    assert post(ui, f"grants/{gid}/revoke").status_code == 200
    actors = {e["actor"] for e in ui.get("/broker/api/audit").json()["entries"]}
    assert f"tailnet:{LOGIN}" in actors and "nutzer" not in actors


def test_stepup_endpoints_gone(ui):
    for path in ("stepup/github", "stepup/github/check", "stepup/simple", "passkey/options", "passkey/stepup"):
        assert post(ui, path).status_code in (404, 405), path
    assert ui.get("/broker/api/stepup/callback?code=x&state=brk.y").status_code in (404, 405)
    assert ui.get("/broker/static/draft.js").status_code == 404


@pytest.fixture
def public(broker, clock):
    """Von außen: die Frontdoor hat die GitHub-Sitzung des Eigentümers schon geprüft (owner-only)."""
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update({"X-PDC-Zone": "public", "Host": HOST})
    c.token = csrf(c)
    return c


def audit_actors(c):
    return {e["actor"] for e in c.get("/broker/api/audit").json()["entries"]}


def test_public_may_change_without_stepup(public, broker):
    """Spec 034: von außen ändern ohne Step-up; Akteur github:<login> des Eigentümers aus der eigenen Kontenliste."""
    broker.web_accounts.add("tailnet:x", 4242, "Eigen-Tuemer")
    st = public.get("/broker/api/state").json()
    assert st["zone"] == "public" and st["actor"] == "github:eigen-tuemer" and "stepup" not in st
    assert st["read_only"] is False
    assert post(public, "secrets", SECRET).status_code == 200
    g = post(public, "grants", {"identity": "rolle:bauen", "secret": "bilderrahmen", "duration": "1d"})
    assert g.status_code == 200
    assert post(public, f"grants/{g.json()['grant']['id']}/revoke").status_code == 200
    assert "github:eigen-tuemer" in audit_actors(public)


def test_public_actor_not_from_headers(public, broker):
    """Kein Akteur aus Kopfzeilen: weder ein gefälschtes X-PDC-Actor noch ein Tailscale-Login zählt von außen."""
    forged = {"X-PDC-Actor": "github:angreifer", "Tailscale-User-Login": LOGIN}
    st = public.get("/broker/api/state", headers=forged).json()
    assert st["actor"] == "github:eigentuemer"   # Liste leer: Platzhalter
    assert public.post("/broker/api/lock", json={}, headers={**forged, "X-PKB-CSRF": public.token}).status_code == 200
    actors = audit_actors(public)
    assert "github:eigentuemer" in actors and "github:angreifer" not in actors and f"tailnet:{LOGIN}" not in actors


def test_public_read_only_with_h1(cfg, vault, clock):
    """Mit H1 bleibt es von außen beim Ansehen (die GitHub-Sitzung stellt pocket-server aus, ADR 48, 70)."""
    cfg.hardening = True
    b = Broker(cfg, vault=vault, now=clock)
    c = TestClient(web.create_app(b, now=clock), base_url=f"https://{HOST}")
    c.headers.update({"X-PDC-Zone": "public", "Host": HOST})
    c.token = csrf(c)
    assert c.get("/broker/api/state").json()["read_only"] is True
    r = post(c, "lock")
    assert r.status_code == 403 and r.json()["error"] == "tailnet_only"
    assert post(c, "web-accounts/resolve", {"query": "123"}).status_code != 403


def test_public_csrf_still_required(public):
    r = public.post("/broker/api/lock", json={})
    assert r.status_code == 403 and r.json()["error"] == "csrf"
    fresh = TestClient(public.app, base_url=f"https://{HOST}")
    fresh.headers.update({"X-PDC-Zone": "public", "Host": HOST})
    r = fresh.post("/broker/api/lock", json={}, headers={"X-PKB-CSRF": public.token})
    assert r.status_code == 401 and r.json()["error"] == "session"   # ohne Broker-Sitzung kein Ändern


def test_secret_value_never_in_answers_or_db(ui, broker, cfg):
    r = post(ui, "secrets", SECRET)
    assert r.status_code == 200 and TOKEN not in r.text
    st = ui.get("/broker/api/state")
    audit = ui.get("/broker/api/audit")
    assert TOKEN not in st.text and TOKEN not in audit.text and audit.json()["chain_ok"]
    assert TOKEN.encode() not in files_text(cfg.data_dir)


def test_mistral_preset(ui, broker):
    """Spec 029: Vorlage „Mistral (Voxtral)“ – Bindung aus app.js wird angenommen, Freigabe für pocket-server."""
    import re
    from pathlib import Path
    static = Path(web.__file__).resolve().parent / "static"
    js = (static / "app.js").read_text()
    m = re.search(r"mistral: \{ name: \"(.+?)\", base: \"(.+?)\", methods: \"(.+?)\", paths: \"(.+?)\",\s*"
                  r"header: \"(.+?)\", attrs: \"\", prefix: \"\", grant: \"(.+?)\" \}", js)
    assert m, "Vorlage mistral fehlt in app.js"
    name, base, methods, paths, header, grant = m.groups()
    assert (base, methods, paths, grant) == ("https://api.mistral.ai", "POST", "/v1/audio/transcriptions",
                                             "dienst:pocket-server")
    assert "value" not in m.group(0)                      # die Vorlage enthält nie einen Wert
    assert 'id="http-preset"' in (static / "index.html").read_text()
    body = {"kind": "http", "name": name, "base_url": base, "methods": [methods], "paths": [paths],
            "header": header, "attributes": {}, "redact_prefix": "", "value": TOKEN, "replace": False}
    assert post(ui, "secrets", body).status_code == 200
    assert post(ui, "grants", {"identity": grant, "secret": name, "duration": "unbefristet"}).status_code == 200
    g = broker.grants("dienst:pocket-server")
    assert len(g) == 1 and g[0]["secret"] == "mistral" and g[0]["expires"] is None


def test_first_setup_flow(cfg, vault, clock):
    """Ersteinrichtung im Tailnet: OpenBao einrichten, Schlüssel einmal zeigen, GitHub-Werte eintragen."""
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
    r = post(c, "secrets", {"kind": "service", "name": "github-oauth", "service": "pocket-server",
                            "credential": "github-oauth", "fields": {"PDC_GITHUB_CLIENT_ID": "Ov23liTEST",
                                                                     "PDC_GITHUB_CLIENT_SECRET": "geheim-test-1",
                                                                     "PDC_GITHUB_ALLOWED_ID": "4242"}})
    assert r.status_code == 200
    assert (cfg.outbox / "pocket-server--github-oauth").exists()


def test_unseal_via_page(ui, broker, vault, cfg, caplog):
    vault.seal()
    assert ui.get("/broker/api/state").json()["status"]["vault"] == "sealed"
    r = post(ui, "unseal", {"key": "falsch-falsch"})
    assert r.status_code == 400 and r.json()["error"] == "bad_key" and "falsch-falsch" not in r.text
    r = post(ui, "unseal", {"key": UNSEAL_KEY})
    assert r.status_code == 200 and r.json()["sealed"] is False
    assert vault.unseal_calls[-1] == UNSEAL_KEY
    blob = files_text(cfg.data_dir, cfg.run_dir) + caplog.text.encode() + ui.get("/broker/api/audit").content
    assert UNSEAL_KEY.encode() not in blob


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
    Broker(cfg, vault=vault, now=clock)
    assert len(b.store.audit_entries(event="passkeys-entfallen")) == 1
