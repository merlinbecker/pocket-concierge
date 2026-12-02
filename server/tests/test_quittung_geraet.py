"""Spec 025: Herkunftsgerät im Request-Scope (W3), Quittung nur an dieses Gerät (W1), Knöpfe der Quittung an die
Queue (W4). Echter Kartenverteiler und echte Eingangs-Queue auf Unix-Sockets (Identität fest dienst:pocket-server)."""
import json
import time

from conftest import CARD_TOKEN, csrf, local_client, tailnet_client
from test_eingang_weiche import eingang  # noqa: F401  Fixture
from test_karten_weiche import karten  # noqa: F401  Fixture


def wait_for(fn, n=100):
    for _ in range(n):
        out = fn()
        if out:
            return out
        time.sleep(0.02)
    return fn()


def test_text_mit_geraeteschluessel_name_und_quittung_nur_dort(server, karten, eingang):  # noqa: F811
    v, ksock = karten
    svc, esock = eingang
    main, c = server(PDC_KARTEN_SOCKET=ksock, PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=esock)
    pd, key = v.create_device("admin", "Playdate Küche", "playdate")
    other, _ = v.create_device("admin", "Laptop", "web")
    r = c.post("/task-text", content="Milch kaufen", headers={"X-Token": key}).json()
    e = svc.queue.show(r["job"])
    assert e["geraet"] == "Playdate Küche" and e["meta"]["geraet_id"] == pd           # W3
    row = wait_for(lambda: v.store.one("SELECT id, typ, ziel FROM karten WHERE schluessel=?",
                                       (f"eingang-{r['job']}",)))
    assert row["typ"] == "eingang" and row["ziel"] == pd                                # W1
    got = {z["geraet"]: z["ergebnis"] for z in v.store.q(
        "SELECT z.geraet, z.ergebnis FROM zustellungen z JOIN fassungen f ON f.seq=z.seq WHERE f.karte=?",
        (row["id"],))}
    assert got[pd] == "zugestellt" and got[other] == "zurueckgehalten"


def test_gemeinsames_token_ohne_geraet_wie_bisher(server, karten, eingang):  # noqa: F811
    v, ksock = karten
    svc, esock = eingang
    main, c = server(PDC_KARTEN_SOCKET=ksock, PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=esock)
    r = c.post("/task-text", content="Brot").json()
    e = svc.queue.show(r["job"])
    assert e["geraet"] == "geraet" and "geraet_id" not in e["meta"]
    row = wait_for(lambda: v.store.one("SELECT ziel FROM karten WHERE schluessel=?", (f"eingang-{r['job']}",)))
    assert not row["ziel"]


def test_browser_mit_geraetecookie(server, karten, eingang):  # noqa: F811
    v, ksock = karten
    svc, esock = eingang
    main, _c = server(PDC_KARTEN_SOCKET=ksock, PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=esock)
    dev, key = v.create_device("admin", "Laptop", "web")
    w = tailnet_client(main)
    w.cookies.set("__Host-pdc-geraet", key)
    r = w.post("/concierge/api/task-text", content="Brot", headers=csrf(w)).json()
    e = svc.queue.show(r["job"])
    assert e["geraet"] == "Laptop" and e["meta"]["geraet_id"] == dev


def test_knopf_auf_quittung_geht_an_die_queue(server, eingang):  # noqa: F811
    svc, esock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=esock)
    job = c.post("/task-text", content="Milch kaufen").json()["job"]
    svc.step()                                   # Triage aus: Regel, eingereiht
    card = svc.card(svc.queue.as_dict(svc.queue.row(job)))
    lc = local_client(main)
    assert lc.post(f"/internal/cards?job={job}", content=json.dumps(card).encode(),
                   headers={"X-Card-Token": CARD_TOKEN}).status_code == 200
    seq = c.get("/inbox?since=0").json()["cards"][-1]["id"]
    r = c.post("/interaction", json={"id": "k1", "card": seq, "action": "choose", "value": "eingang:dringend"}).json()
    assert r == {"job": "k1", "eingang": {"ok": True, "zustand": "queued"}}
    assert svc.queue.show(job)["dringend"] is True
    assert main.q("SELECT status FROM jobs WHERE id='k1'")[0]["status"] == "eingang"
    assert [x["id"] for x in svc.queue.listing()] == [job]                 # kein Auftrag an den Concierge
    assert c.post("/interaction", json={"id": "k1", "card": seq, "value": "eingang:dringend"}).json()["already"]


def test_knopf_ohne_queue_heutiger_weg(server, fake_inbox, tmp_path):
    main, c = server(PDC_EINGANG_SOCKET=str(tmp_path / "fehlt.sock"), PDC_INBOX_CMD=str(fake_inbox[0]))
    main.emit("j1", {"v": 1, "title": "Abgelegt", "kind": "status", "key": "eingang-j1",
                     "elements": [], "choices": [{"label": "Parken", "value": "eingang:parken"}]}, mirror=False)
    seq = c.get("/inbox?since=0").json()["cards"][-1]["id"]
    r = c.post("/interaction", json={"id": "k2", "card": seq, "value": "eingang:parken"}).json()
    assert r == {"job": "k2"}
    assert main.q("SELECT status FROM jobs WHERE id='k2'")[0]["status"] != "eingang"


def test_spiegel_mit_ziel(server, karten, monkeypatch):  # noqa: F811
    v, ksock = karten
    main, _c = server(PDC_KARTEN_SOCKET=ksock)
    calls = []
    monkeypatch.setattr(main, "karten_request", lambda m, p, *a, **k: calls.append(p))
    main.karten_mirror("j1", {"title": "x"}, "gabc")
    main.karten_mirror("j2", {"title": "x"}, "../x")
    assert calls == ["/v1/karten?job=j1&an_geraet=gabc", "/v1/karten?job=j2"]


def test_knopf_auf_unbekannter_quittung_ist_410_nicht_in_der_queue(server, eingang):  # noqa: F811
    """Spec 044: Quittung zu einem Eintrag, den die Queue nicht kennt, bzw. auf eine Karte, die es nicht gibt:
    410, kein neuer Eintrag in der Queue, kein Auftrag an den Concierge."""
    svc, esock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=esock)
    main.emit("j9", {"v": 1, "title": "Abgelegt", "kind": "status", "key": "eingang-gibtesnicht",
                     "elements": [], "choices": [{"label": "Parken", "value": "eingang:parken"}]}, mirror=False)
    seq = c.get("/inbox?since=0").json()["cards"][-1]["id"]
    before = svc.queue.listing("", "", True)
    assert c.post("/interaction", json={"id": "k9", "card": seq, "value": "eingang:parken"}).status_code == 410
    assert c.post("/interaction", json={"id": "k8", "card": seq + 1000, "value": "eingang:parken"}).status_code == 410
    assert svc.queue.listing("", "", True) == before
    assert not main.q("SELECT 1 FROM jobs WHERE id IN ('k8', 'k9')")
