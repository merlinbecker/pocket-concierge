"""Spec 017: GitHub-Konten der Webseite im Broker (Platzhalter-IDs 4242, 5151, 6161; keine echten Logins)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_broker import web, webaccounts
from pocket_broker.core import BrokerError

from conftest import HOST, LOGIN

H = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST}
OUT = "pocket-server--github-accounts"


def delivered(cfg):
    return json.loads((cfg.outbox / OUT).read_text())


@pytest.fixture
def ui(broker, clock):
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    c.token = c.get("/broker/api/state").json()["csrf"]
    return c


def post(c, path, body=None):
    return c.post("/broker/api/" + path, json=body or {}, headers={"X-PKB-CSRF": c.token})


def test_first_account_is_owner_and_delivered(ui, broker, cfg):
    r = post(ui, "web-accounts", {"id": 4242, "login": "beispiel-eigentuemer", "sites": ["palast"]})
    assert r.status_code == 200, r.text
    acc = r.json()["account"]
    assert acc["owner"] and acc["sites"] == "*"                       # Eigentümer immer alle Seiten
    doc = delivered(cfg)
    assert doc["version"] == 1 and doc["accounts"] == [
        {"id": 4242, "login": "beispiel-eigentuemer", "owner": True, "sites": "*"}]
    e = ui.get("/broker/api/audit", params={"event": "webkonto-hinzugefügt"}).json()["entries"][0]
    assert e["actor"] == f"tailnet:{LOGIN}" and e["target"] == "github:4242"
    assert any("4242" in p.read_text() for p in cfg.notify_dir.glob("*.txt"))


def test_add_guest_with_sites_remove_and_session_list(ui, broker, cfg):
    post(ui, "web-accounts", {"id": 4242})
    r = post(ui, "web-accounts", {"id": 5151, "login": "beispiel-gast", "sites": ["palast", "Palast", "/concierge/"]})
    assert r.json()["account"]["sites"] == ["palast", "concierge"] and not r.json()["account"]["owner"]
    assert post(ui, "web-accounts", {"id": 5151}).status_code == 409
    st = ui.get("/broker/api/state").json()["web_accounts"]
    assert [a["id"] for a in st["accounts"]] == [4242, 5151] and "concierge" in st["sites"]
    assert post(ui, "web-accounts/5151/sites", {"sites": "*"}).json()["account"]["sites"] == "*"
    assert post(ui, "web-accounts/5151/delete").status_code == 200
    assert [a["id"] for a in delivered(cfg)["accounts"]] == [4242]
    events = [e["event"] for e in ui.get("/broker/api/audit").json()["entries"]]
    assert "webkonto-entfernt" in events and "webkonto-seiten" in events


def test_last_and_owner_protected(ui, broker):
    post(ui, "web-accounts", {"id": 4242})
    r = post(ui, "web-accounts/4242/delete")
    assert r.status_code == 400 and "Mindestens ein Konto" in r.json()["message"]
    post(ui, "web-accounts", {"id": 5151})
    r = post(ui, "web-accounts/4242/delete")
    assert r.status_code == 400 and "Eigentümer" in r.json()["message"]
    assert post(ui, "web-accounts/4242/sites", {"sites": ["palast"]}).status_code == 400


def test_owner_transfer(ui, broker, cfg):
    post(ui, "web-accounts", {"id": 4242})
    post(ui, "web-accounts", {"id": 5151, "sites": ["palast"]})
    assert post(ui, "web-accounts/5151/owner").json()["account"] == {**broker.web_accounts.get(5151)}
    doc = {a["id"]: a for a in delivered(cfg)["accounts"]}
    assert doc[5151]["owner"] and doc[5151]["sites"] == "*" and not doc[4242]["owner"]
    assert post(ui, "web-accounts/4242/delete").status_code == 200    # alter Eigentümer jetzt entfernbar


@pytest.mark.parametrize("sites", [["broker"], ["../x"], [], "palast broker", [1] * 60])
def test_bad_sites(ui, sites):
    post(ui, "web-accounts", {"id": 4242})
    assert post(ui, "web-accounts", {"id": 5151, "sites": sites}).status_code == 400


@pytest.mark.parametrize("aid", [0, -1, "abc", True, "1e3"])
def test_bad_ids(ui, aid):
    assert post(ui, "web-accounts", {"id": aid}).status_code == 400


def test_not_deliverable(ui, broker, cfg):
    cfg.deliver_targets = []
    r = post(ui, "web-accounts", {"id": 4242})
    assert r.status_code == 403 and not broker.web_accounts.accounts()


def test_resolve(ui, monkeypatch):
    def handler(req):
        if req.url.path == "/users/beispiel-gast":
            return httpx.Response(200, json={"id": 5151, "login": "beispiel-gast", "name": "x"})
        if req.url.path == "/user/6161":
            return httpx.Response(200, json={"id": 6161, "login": "andere"})
        if req.url.path == "/users/grenze":
            return httpx.Response(403, json={"message": "rate limit"})
        return httpx.Response(404, json={})
    monkeypatch.setattr(webaccounts, "TRANSPORT", httpx.MockTransport(handler))
    assert post(ui, "web-accounts/resolve", {"query": "@beispiel-gast"}).json() == {"ok": True, "id": 5151,
                                                                                    "login": "beispiel-gast"}
    assert post(ui, "web-accounts/resolve", {"query": "6161"}).json()["login"] == "andere"
    assert post(ui, "web-accounts/resolve", {"query": "gibts-nicht"}).status_code == 404
    assert post(ui, "web-accounts/resolve", {"query": "grenze"}).status_code == 429
    assert post(ui, "web-accounts/resolve", {"query": "a/b"}).status_code == 400


def test_migrate_from_allowed_id(ui, broker, cfg):
    broker.put_secret("nutzer", {"kind": "service", "name": "github-oauth", "service": "pocket-server",
                                 "credential": "github-oauth",
                                 "fields": {"PDC_GITHUB_CLIENT_ID": "Ov23liTEST", "PDC_GITHUB_CLIENT_SECRET": "s-1234",
                                            "PDC_GITHUB_ALLOWED_ID": "4242"}})
    st = ui.get("/broker/api/state").json()["web_accounts"]
    assert st["accounts"][0]["id"] == 4242 and st["accounts"][0]["owner"] and st["legacy"]
    assert delivered(cfg)["accounts"][0]["owner"]
    assert ui.get("/broker/api/audit", params={"event": "webkonto-übernommen"}).json()["entries"]
    ui.get("/broker/api/state")
    assert len(broker.web_accounts.accounts()) == 1


def test_migrate_waits_for_sealed_vault(broker, vault):
    broker.put_secret("nutzer", {"kind": "service", "name": "github-oauth", "service": "pocket-server",
                                 "credential": "github-oauth",
                                 "fields": {"PDC_GITHUB_CLIENT_ID": "x", "PDC_GITHUB_CLIENT_SECRET": "s-1234",
                                            "PDC_GITHUB_ALLOWED_ID": "4242"}})
    vault.seal()
    assert broker.web_accounts.accounts() == []
    vault.sealed = False
    assert [a["id"] for a in broker.web_accounts.accounts()] == [4242]


def test_known_sites(broker, cfg, tmp_path):
    f = tmp_path / "sites.json"
    f.write_text(json.dumps({"sites": [{"name": "broker"}, {"name": "palast"}, {"name": "../x"}]}))
    cfg.sites_file = str(f)
    assert broker.web_accounts.known_sites() == ["concierge", "palast"]


def test_clean_sites():
    assert webaccounts.clean_sites("alle") == "*"
    assert webaccounts.clean_sites("palast, concierge") == ["palast", "concierge"]
    with pytest.raises(BrokerError):
        webaccounts.clean_sites(["broker"])
