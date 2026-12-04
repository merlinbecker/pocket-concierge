"""Spec 051: Web zeigt beim Öffnen nur die Tageskarte. Server-Teil: Im Bestandsweg gehen Karten eines Auftrags nur
an dieselbe Herkunft (Playdate-Quittungen nie an den Browser); close aus der Web-UI erreicht den Kartenverteiler."""
import json
import time

from conftest import csrf, tailnet_client
from test_karten_weiche import karten  # noqa: F401  Fixture


def wait_for(fn, n=200):
    for _ in range(n):
        out = fn()
        if out:
            return out
        time.sleep(0.02)
    return fn()


def jobs_of(resp) -> list:
    return [c.get("job") for c in resp.json()["cards"]]


def test_bestandsweg_aufnahme_des_geraets_nicht_im_browser(server):
    main, c = server()
    assert c.put("/rec/pdrec1/chunk/0", content=b"\x80" * 200).status_code == 200
    assert c.post("/rec/pdrec1/done", json={"rate": 8000, "chunks": 1}).status_code == 200
    # ohne Spracherkennung entsteht eine Fehlerkarte zum Auftrag der Aufnahme
    assert wait_for(lambda: main.q("SELECT 1 FROM cards WHERE job='pdrec1'"))
    main.emit("concierge", {"v": 1, "title": "Für alle", "elements": [{"t": "text", "s": "x"}]}, mirror=False)
    assert main.q("SELECT herkunft FROM jobs WHERE id='pdrec1'")[0]["herkunft"] == "geraet"
    assert "pdrec1" in jobs_of(c.get("/inbox?since=0&limit=20"))
    w = tailnet_client(main)
    got = jobs_of(w.get("/concierge/api/inbox?since=0&limit=20"))
    assert "pdrec1" not in got and "concierge" in got
    sse = w.get("/concierge/api/events?since=0&once=1").text
    assert "pdrec1" not in sse and "Für alle" in sse


def test_bestandsweg_texteingabe_des_browsers_nur_im_browser(server):
    main, c = server()
    w = tailnet_client(main)
    job = w.post("/concierge/api/task-text", content="Brot", headers=csrf(w)).json()["job"]
    main.emit(job, main.status_card("Abgelegt", "Brot"), mirror=False)
    assert job in jobs_of(w.get("/concierge/api/inbox?since=0"))
    assert job not in jobs_of(c.get("/inbox?since=0"))
    # enqueue behält die Herkunft (Aufnahme: Zeile entsteht beim Upload, Auftrag erst nach der Transkription)
    main.enqueue(job, "text", "Brot")
    assert main.q("SELECT herkunft FROM jobs WHERE id=?", (job,))[0]["herkunft"] == "web"


def test_close_aus_dem_browser_schliesst_am_kartenverteiler(server, karten):  # noqa: F811
    v, ksock = karten
    main, _c = server(PDC_KARTEN_SOCKET=ksock)
    dev, key = v.create_device("admin", "Laptop", "web")
    card = {"key": "eingang-w1", "title": "Eingang", "elements": [{"t": "text", "s": "x"}]}
    seq = v.ingest("dienst:pocket-eingang", json.dumps(card).encode(), ziel=dev)["karten"][0]["seq"]
    assert v.bestand(dev) == [seq]
    w = tailnet_client(main)
    w.cookies.set("__Host-pdc-geraet", key)
    r = w.post("/concierge/api/interaction", content=json.dumps({"id": "cw1", "card": seq, "action": "close"}),
               headers={**csrf(w), "Content-Type": "application/json"})
    assert r.status_code == 200 and r.json()["geschlossen"] is True
    assert v.bestand(dev) == []
    assert seq not in [c["id"] for c in w.get("/concierge/api/inbox?since=0").json()["cards"]]
