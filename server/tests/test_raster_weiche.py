"""Spec 042, Paket C: Formatweiche in pocket-server (contracts/tile-raster.md § 3).

Ohne Kopf bleibt alles wie vor 042 (SC-004), mit ``X-PDC-Format: tiles-1`` kommen Hüllen; ohne Kartenverteiler
mit Profil ``playdate-400x240`` bzw. ``X-PDC-Profil``, mit Kartenverteiler werden Kopf und Query durchgereicht.
"""
import json

import tileraster
from conftest import TOKEN
from test_karten_weiche import card, karten  # noqa: F401  (Fixture)

TILES = {"X-PDC-Format": "tiles-1"}
DAY = {"v": 1, "layout": "day", "title": "Heute",
       "day": {"date": "2026-12-02", "phase": "morgen", "todos": [{"id": "t1", "s": "Kartons"}]}}


def test_ohne_kopf_unveraendert(server):
    main, c = server()
    main.emit("j1", {"v": 1, "title": "Alt", "elements": []}, mirror=False)
    r = c.get("/inbox?since=0")
    assert "x-pdc-format" not in r.headers
    cards = r.json()["cards"]
    assert cards[0]["title"] == "Alt" and "r" not in cards[0] and cards[0]["job"] == "j1"
    r = c.get("/events?since=0&once=1")
    assert "x-pdc-format" not in r.headers and '"title": "Alt"' in r.text


def test_ohne_verteiler_huellen(server):
    main, c = server()
    main.emit("j1", dict(DAY, key="heute-2026-12-02"), mirror=False)
    main.emit("j2", {"v": 1, "title": "Rückfrage", "elements": [{"t": "text", "s": "Ja?"}],
                     "choices": [{"label": "Ja", "value": "ja"}]}, mirror=False)
    r = c.get("/inbox?since=0", headers=TILES)
    assert r.status_code == 200 and r.headers["x-pdc-format"] == "tiles-1"
    base, win = r.json()["cards"]
    assert set(base) == {"id", "key", "job", "ansicht", "r"} and base["ansicht"] == "basis"
    assert base["key"] == "heute-2026-12-02" and base["job"] == "j1"
    assert (base["r"]["w"], base["r"]["h"]) == (50, 15)
    body = json.loads(main.q("SELECT body FROM cards WHERE seq=?", (base["id"],))[0]["body"])
    assert base["r"] == tileraster.to_wire(tileraster.render(body, "playdate-400x240"))
    assert win["ansicht"] == "fenster" and any(f.get("a", {}).get("action") == "choose" for f in win["r"]["f"])
    assert r.json()["next"] == win["id"]
    # Profil über X-PDC-Profil (Web-Vorschau), Unbekanntes → Standard; Format auch als Query
    rr = c.get("/inbox?since=0&format=tiles-1", headers={"X-PDC-Profil": "r1-240x282"}).json()["cards"][0]["r"]
    assert (rr["w"], rr["h"]) == (30, 17)
    rr = c.get("/inbox?since=0", headers={**TILES, "X-PDC-Profil": "unsinn"}).json()["cards"][0]["r"]
    assert rr["w"] == 50
    # SSE
    r = c.get("/events?since=0&once=1&format=tiles-1")
    assert r.headers["x-pdc-format"] == "tiles-1"
    first = json.loads(r.text.split("event: card\ndata: ", 1)[1].split("\n", 1)[0])
    assert first == base


def test_ohne_verteiler_cache(server, monkeypatch):
    main, c = server()
    main.emit("j1", dict(DAY, key="heute-2026-12-02"), mirror=False)
    main._RASTER_CACHE.clear()
    calls = []
    orig = tileraster.render
    monkeypatch.setattr(tileraster, "render", lambda cd, prof, **kw: calls.append(prof) or orig(cd, prof, **kw))
    a = c.get("/inbox?since=0", headers=TILES).json()
    assert c.get("/inbox?since=0", headers=TILES).json() == a and calls == ["playdate-400x240"]
    c.get("/inbox?since=0", headers={**TILES, "X-PDC-Profil": "r1-240x282"})
    assert calls == ["playdate-400x240", "r1-240x282"]
    monkeypatch.setattr(main, "RASTER_CACHE", 1)   # LRU: der älteste Eintrag fällt heraus
    c.get("/inbox?since=0", headers={**TILES, "X-PDC-Profil": "picpak-400x300"})
    assert list(main._RASTER_CACHE) == [(1, "picpak-400x300")]


def test_ohne_verteiler_interaktion_aus_fokusziel(server):
    main, c = server()
    main.emit("j1", dict(DAY, key="heute-2026-12-02"), mirror=False)
    env = c.get("/inbox?since=0", headers=TILES).json()["cards"][0]
    a = next(f["a"] for f in env["r"]["f"] if "a" in f)
    assert a == {"action": "check", "item": "t1"}
    r = c.post("/interaction", json={"id": "i1", "card": env["id"], **a})
    assert r.status_code == 200 and r.json()["job"] == "i1"


def test_mit_verteiler_durchgereicht(server, karten):  # noqa: F811
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    dev, key = v.create_device("admin", "r1", "r1")
    a = card(v)
    r = c.get("/inbox?since=0", headers={"X-Token": key})
    assert "x-pdc-format" not in r.headers and r.json()["cards"][0]["title"] == "K"
    assert v.device(dev)["format"] == "alt"
    r = c.get("/inbox?since=0", headers={"X-Token": key, **TILES})
    assert r.status_code == 200 and r.headers["x-pdc-format"] == "tiles-1"
    env = r.json()["cards"][0]
    assert env["id"] == a["seq"] and env["ansicht"] == "fenster" and env["r"]["w"] == 28   # Fenster im Profil r1
    assert v.device(dev)["format"] == "tiles-1"
    r = c.get("/events?since=0&once=1&format=tiles-1", headers={"X-Token": key})
    assert r.headers["x-pdc-format"] == "tiles-1" and '"ansicht": "fenster"' in r.text
    r = c.get("/events?since=0&once=1", headers={"X-Token": key})
    assert "x-pdc-format" not in r.headers and '"title": "K"' in r.text
    # Interaktion aus dem Fokusziel unverändert über /interaction
    f = next(x["a"] for x in env["r"]["f"] if "a" in x)
    r = c.post("/interaction", headers={"X-Token": key}, json={"id": "i9", "card": env["id"], **f})
    assert r.status_code == 200 and r.json() == {"job": "i9"}


def test_bestandstoken_bleibt_ohne_kopf(server, karten):  # noqa: F811
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    main.emit("j", {"v": 1, "title": "Alt", "elements": []}, mirror=False)
    r = c.get("/inbox?since=0", headers={"X-Token": TOKEN})
    assert r.json()["cards"][0]["title"] == "Alt" and "x-pdc-format" not in r.headers
