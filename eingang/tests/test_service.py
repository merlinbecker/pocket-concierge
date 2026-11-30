"""Dienst: Rechte am Rollen-Socket, UI-API mit Zone und CSRF, Takt mit Attrappen (Spec 024)."""
import json

import pytest
from conftest import CONCIERGE, SERVER, Runner, make_cfg
from fastapi.testclient import TestClient

from pocket_eingang.app import CSRF_COOKIE, create_role_app, create_web_app
from pocket_eingang.worker import Service

GOOD = {"thema": "Haushalt", "art": "aufgabe", "dringlichkeit": "normal", "ziel_rolle": "concierge",
        "kurz": "Milch kaufen"}


def fake_run(mode="normal", triage_out=None, rc=0):
    def answer(cmd, kw):
        if cmd[0] == "pocket-quota" and cmd[1] == "mode":
            return mode + "\n"
        if cmd[0] == "pocket-quota":
            return json.dumps({"usage": {"seven_day": {"pct": 42}}, "pause": None})
        if cmd[0] == "claude":
            return json.dumps({"structured_output": triage_out or GOOD,
                               "usage": {"input_tokens": 10, "output_tokens": 2}})
        return ""
    return Runner(answer, rc)


@pytest.fixture
def svc(tmp_path, clock):
    s = Service(make_cfg(tmp_path), run=fake_run(), clock=clock)
    return s


def role_client(svc, who):
    holder = {"who": who}
    c = TestClient(create_role_app(svc, identify=lambda r: holder["who"]))
    c.holder = holder
    return c


def test_rechte_am_rollen_socket(svc):
    srv = role_client(svc, SERVER)
    assert srv.post("/v1/eingaben", json={"art": "text", "text": "Milch", "id": "m1"}).json()["zustand"] == "received"
    assert srv.get("/v1/eingaben").status_code == 403
    assert srv.post("/v1/claim", json={}).status_code == 403
    other = role_client(svc, "rolle:bauen")
    assert other.post("/v1/eingaben", json={"art": "text", "text": "x"}).status_code == 403
    assert other.get("/v1/eingaben").status_code == 403
    out = other.post("/v1/ausgang", json={"art": "meldung", "text": "fertig", "rolle": "wissen"}).json()
    assert svc.ausgang.get(out["id"])["rolle"] == "bauen"          # Rolle aus der Identität
    assert other.get("/v1/ausgang/kurz").json()["zeile"].startswith("Ausgang: 1 Meldung (bauen)")
    assert other.post(f"/v1/ausgang/{out['id']}", json={"status": "besprochen"}).status_code == 403
    con = role_client(svc, CONCIERGE)
    assert con.get("/v1/eingaben").json()["eintraege"][0]["id"] == "m1"
    r = con.post("/v1/ausgang", json={"art": "frage", "text": "Weiter?", "rolle": "wissen"}).json()
    assert svc.ausgang.get(r["id"])["rolle"] == "wissen"
    chat = con.post("/v1/eingaben", json={"text": "aus dem Chat", "art": "text"})
    assert chat.status_code == 403
    assert con.post("/v1/eingaben", json={"text": "aus dem Chat"}).json()["zustand"] == "received"
    assert role_client(svc, "nutzer:1000").get("/v1/status").json()["steuern"] is True
    assert role_client(svc, "rolle:bauen").get("/v1/status").json()["steuern"] is False


def test_takt_triage_karte_benachrichtigung(svc, clock):
    svc.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Milch kaufen", "geraet": "web"})
    assert svc.step() is True
    e = svc.queue.show("m1")
    assert e["zustand"] == "queued" and e["thema"] == "haushalt" and e["einordnung"] == "triage"
    cards = [c for c in svc.run.calls if c[0][0] == "pocket-card"]
    assert cards and cards[0][0][:3] == ["pocket-card", "--job", "m1"]
    card = json.loads(cards[0][1])
    assert card["key"] == "eingang-m1" and "Platz 1" in card["elements"][0]["s"]
    assert not [c for c in svc.run.calls if c[0][0] == "pocket-inbox"]
    clock.tick(61)
    svc.step()
    inbox = [c for c in svc.run.calls if c[0][0] == "pocket-inbox"]
    assert len(inbox) == 1 and "--to" in inbox[0][0] and "1 Eintrag wartet" in inbox[0][1]
    svc.step()
    assert len([c for c in svc.run.calls if c[0][0] == "pocket-inbox"]) == 1


def test_pause_keine_triage_keine_meldung(tmp_path, clock):
    s = Service(make_cfg(tmp_path), run=fake_run("paused"), clock=clock)
    s.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Milch"})
    clock.tick(600)
    assert s.step() is False
    assert not [c for c in s.run.calls if c[0][0] in ("claude", "pocket-inbox")]
    assert s.queue.show("m1")["zustand"] == "received"
    con = role_client(s, CONCIERGE)
    assert con.post("/v1/claim", json={}).status_code == 423


def test_triage_aus_regel(tmp_path, clock):
    s = Service(make_cfg(tmp_path, triage=False), run=fake_run(), clock=clock)
    s.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Wann kommt der Bus?"})
    s.step()
    e = s.queue.show("m1")
    assert e["einordnung"] == "regel" and e["typ"] == "frage"
    assert not [c for c in s.run.calls if c[0][0] == "claude"]


def test_interaktion_ohne_karte(svc):
    svc.queue.submit(SERVER, {"art": "interaktion", "id": "i1", "text": "abgehakt"})
    svc.step()
    assert not [c for c in svc.run.calls if c[0][0] in ("pocket-card", "claude")]


def web(svc, zone="tailnet", login="nutzer@example.org"):
    c = TestClient(create_web_app(svc), base_url="https://pc.example")
    c.headers.update({"X-PDC-Zone": zone, "Tailscale-User-Login": login} if zone == "tailnet"
                     else {"X-PDC-Zone": zone} if zone else {})
    return c


def test_ui_zone_und_csrf(svc):
    svc.queue.submit(SERVER, {"art": "text", "id": "a", "text": "A"})
    svc.queue.submit(SERVER, {"art": "text", "id": "b", "text": "B"})
    svc.step()
    svc.step()
    assert web(svc, zone="").get("/eingang/api/uebersicht").status_code == 404
    c = web(svc)
    page = c.get("/eingang/")
    assert page.status_code == 200 and CSRF_COOKIE in page.headers.get("set-cookie", "")
    token = c.cookies.get(CSRF_COOKIE)
    o = c.get("/eingang/api/uebersicht").json()
    assert o["zone"] == "tailnet" and o["akteur"] == "tailnet:nutzer@example.org" and o["schreiben"]
    assert o["quota"]["woche"] == 42
    assert c.post("/eingang/api/reorder", json={"id": "b", "vor": "a"}).status_code == 403
    r = c.post("/eingang/api/reorder", json={"id": "b", "vor": "a"}, headers={"X-PQE-CSRF": token})
    assert r.status_code == 200
    assert [e["id"] for e in svc.queue.listing()][:2] == ["b", "a"]
    bad = c.post("/eingang/api/aktion", json={"id": "a", "aktion": "park", "grund": "spaeter"},
                 headers={"X-PQE-CSRF": token, "Sec-Fetch-Site": "cross-site"})
    assert bad.status_code == 403
    ok = c.post("/eingang/api/aktion", json={"id": "a", "aktion": "park", "grund": "spaeter"},
                headers={"X-PQE-CSRF": token, "Origin": "https://pc.example"})
    assert ok.status_code == 200
    assert svc.queue.show("a")["verlauf"][-1]["akteur"] == "tailnet:nutzer@example.org"


def test_ui_oeffentlich_nur_lesen_wenn_abgeschaltet(tmp_path, clock):
    s = Service(make_cfg(tmp_path, ui_public_write=False), run=fake_run(), clock=clock)
    c = web(s, zone="public")
    c.get("/eingang/")
    assert c.get("/eingang/api/uebersicht").json()["schreiben"] is False
    r = c.post("/eingang/api/thema", json={"name": "allgemein", "platz": 2},
               headers={"X-PQE-CSRF": c.cookies.get(CSRF_COOKIE)})
    assert r.status_code == 403 and r.json()["error"] == "tailnet"
