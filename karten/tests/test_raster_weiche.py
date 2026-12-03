"""Spec 042, Paket C: Formatweiche im Kartenverteiler (contracts/tile-raster.md § 3).

Ohne Kopf alles wie bisher, mit ``X-PDC-Format: tiles-1`` (bzw. ``?format=tiles-1``) Hüllen mit Raster, Cache je
(seq, profil), Format je Gerät, Interaktion über die Fokusziele ``a`` und die Vorschau als PNG aus dem Raster.
"""
import asyncio
import json
import sqlite3

import tileraster
from conftest import SERVER, day_card
from fastapi.testclient import TestClient

from pocket_karten import core
from pocket_karten.app import create_role_app, create_web_app, stream
from pocket_karten.store import Store

TAILNET = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": "nutzer@example.org"}
TILES = {"X-PDC-Format": "tiles-1"}
QUESTION = {"v": 1, "title": "Rückfrage", "kind": "question",
            "elements": [{"t": "text", "s": "Soll ich dich erinnern?"}],
            "choices": [{"label": "Ja", "value": "ja"}, {"label": "Nein", "value": "nein"}]}


def setup(make, art="playdate"):
    v = make(token="")
    dev, key = v.create_device("admin", art, art)
    v.set_matrix("admin", "heute", dev, True)
    v.ingest("rolle:concierge", json.dumps(day_card()).encode())
    v.check(dev)   # Auffrischung (Spec 039) vorab, damit die Abrufe danach keine neue Fassung mehr ableiten
    seq = v.store.one("SELECT MAX(seq) m FROM fassungen")["m"]
    c = TestClient(create_role_app(v, identify=lambda _r: SERVER))
    return v, dev, {"X-PKK-Schluessel": key}, c, seq


def body_of(v, seq):
    return json.loads(v.store.one("SELECT body FROM fassungen WHERE seq=?", (seq,))["body"])


def test_ohne_kopf_wie_bisher(make):
    v, dev, key, c, seq = setup(make)
    r = c.get("/v1/geraet/inbox?since=0", headers=key)
    assert r.status_code == 200 and "x-pdc-format" not in r.headers
    card = r.json()["cards"][-1]
    assert card["id"] == seq and card["layout"] == "day" and "elements" in card and "r" not in card
    assert r.json() == v.inbox(v.device(dev), 0)            # dieselbe Antwort wie der Bestandsweg
    assert v.device(dev)["format"] == "alt"
    # unbekanntes Format = alt
    r = c.get("/v1/geraet/inbox?since=0", headers={**key, "X-PDC-Format": "tiles-9"})
    assert "x-pdc-format" not in r.headers and "layout" in r.json()["cards"][0]


def test_mit_kopf_huelle_nach_vertrag(make):
    v, dev, key, c, seq = setup(make)
    assert v.device(dev)["format"] == ""                    # noch nie abgerufen
    r = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES})
    assert r.status_code == 200 and r.headers["x-pdc-format"] == "tiles-1"
    out = r.json()
    env = out["cards"][-1]
    assert set(env) == {"id", "key", "ansicht", "r"} and out["next"] == seq
    assert env["id"] == seq and env["key"] == "heute-2025-12-01" and env["ansicht"] == "basis"
    assert env["r"] == tileraster.to_wire(tileraster.render(body_of(v, seq), "playdate-400x240"))
    assert env["r"]["w"] == 50 and env["r"]["h"] == 15 and len(env["r"]["t"]) == 50 * 15
    assert v.device(dev)["format"] == "tiles-1"
    assert v.device_view(v.device(dev))["format"] == "tiles-1"
    # auch als Query; danach wieder ohne Kopf: Format „alt“
    assert c.get("/v1/geraet/inbox?since=0&format=tiles-1", headers=key).json() == out
    c.get("/v1/geraet/inbox?since=0", headers=key)
    assert v.device(dev)["format"] == "alt"


def test_profil_r1_und_vorschau_nur_web(make):
    v, dev, key, c, seq = setup(make, "r1")
    r = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES, "X-PDC-Profil": "playdate-400x240"})
    rr = r.json()["cards"][0]["r"]
    assert (rr["w"], rr["h"]) == (30, 17)                    # R1 bleibt beim eigenen Profil
    v2, dev2, key2, c2, _ = setup(make, "web")
    rr = c2.get("/v1/geraet/inbox?since=0", headers={**key2, **TILES, "X-PDC-Profil": "r1-240x282"}).json()
    assert (rr["cards"][0]["r"]["w"], rr["cards"][0]["r"]["h"]) == (30, 17)   # Web-Vorschau anderer Profile
    rr = c2.get("/v1/geraet/inbox?since=0", headers={**key2, **TILES, "X-PDC-Profil": "unsinn"}).json()
    assert rr["cards"][0]["r"]["w"] == 50


def test_profil_g1(make):
    """Spec 050: Art g1 bekommt das Profil g1-576x136; Tageskarte 72 breit und zwei Seiten hoch, Fenster 72 breit."""
    v, dev, key, c, seq = setup(make, "g1")
    d = v.device(dev)
    assert (d["profil"], d["interaktiv"], d["weg"]) == ("g1-576x136", 1, "push-sse")
    env = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES}).json()["cards"][-1]
    assert env["ansicht"] == "basis" and (env["r"]["w"], env["r"]["h"]) == (72, 16)
    assert env["r"] == tileraster.to_wire(tileraster.render(body_of(v, seq), "g1-576x136"))
    r = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES, "X-PDC-Profil": "playdate-400x240"})
    assert r.json()["cards"][-1]["r"]["w"] == 72              # G1 bleibt beim eigenen Profil
    w = TestClient(create_web_app(v), base_url="https://testserver")
    img = w.get(f"/karten/api/vorschau/{seq}?profil=g1-576x136&ganz=1", headers=TAILNET)
    assert img.status_code == 200 and img.content == tileraster.to_png(
        tileraster.render(body_of(v, seq), "g1-576x136"), "mono", full=True)


def test_fenster_mit_job_und_ohne_choices_am_nicht_interaktiven(make):
    v, dev, key, c, _ = setup(make)
    seq = v.ingest("rolle:concierge", json.dumps(QUESTION).encode(), job="j7", typ="frage")["karten"][0]["seq"]
    env = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES}).json()["cards"][-1]
    assert env["id"] == seq and env["job"] == "j7" and env["ansicht"] == "fenster"
    assert set(env) == {"id", "key", "job", "ansicht", "r"}
    assert [f["a"] for f in env["r"]["f"] if "a" in f] == [{"action": "choose", "value": "ja"},
                                                           {"action": "choose", "value": "nein"}]


def test_cache_je_seq_und_profil(make, monkeypatch):
    v, dev, key, c, seq = setup(make)
    calls = []
    orig = tileraster.render
    monkeypatch.setattr(tileraster, "render", lambda card, prof, **kw: calls.append(prof) or orig(card, prof, **kw))
    a = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES}).json()
    b = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES}).json()
    n = len(a["cards"])
    assert a == b and calls == ["playdate-400x240"] * n     # zweiter Abruf ganz aus dem Cache
    v.envelope(v.store.one("SELECT f.seq, f.body, k.job, k.schluessel FROM fassungen f JOIN karten k "
                           "ON k.id=f.karte WHERE f.seq=?", (seq,)), v.device(dev), "r1-240x282")
    assert calls == ["playdate-400x240"] * n + ["r1-240x282"]
    # LRU: ältester Eintrag fällt heraus
    monkeypatch.setattr(core, "RASTER_CACHE", 1)
    v.raster_cache.clear()
    c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES})
    assert list(v.raster_cache) == [(seq, "playdate-400x240")]
    # die Hülle aus dem Cache ist eine Kopie: Änderungen am Ergebnis wirken nicht zurück
    v.inbox(v.device(dev), 0, fmt="tiles-1")["cards"][-1]["id"] = -1
    assert v.inbox(v.device(dev), 0, fmt="tiles-1")["cards"][-1]["id"] == seq


def test_sse_mit_huellen_entfernt_unveraendert(make):
    v, dev, key, c, seq = setup(make, "web")
    v.set_matrix("admin", "heute", dev, False)

    async def collect():
        return [x async for x in stream(v, dev, 0, True, None, tick=0.01, fmt="tiles-1",
                                        profil="playdate-400x240")]

    out = "".join(asyncio.run(collect()))
    assert "event: entfernt" in out and str(seq) in out
    v.set_matrix("admin", "heute", dev, True)
    seq2 = v.ingest("rolle:concierge", json.dumps(day_card(todos=("t9",))).encode())["karten"][0]["seq"]
    chunks = asyncio.run(collect())
    # Nachtrag Spec 040: die Prüfung beim Verbinden frischt auf, die ältere Fassung ist dann schon weg
    card = [x for x in chunks if "\nevent: card" in x][-1]
    env = json.loads(card.split("data: ", 1)[1])
    assert set(env) == {"id", "key", "ansicht", "r"} and env["id"] >= seq2
    # über HTTP: Antwortkopf auch beim Strom
    with c.stream("GET", "/v1/geraet/events?once=1&format=tiles-1", headers=key) as r:
        assert r.headers["x-pdc-format"] == "tiles-1"
        assert '"ansicht"' in "".join(r.iter_text())
    with c.stream("GET", "/v1/geraet/events?once=1", headers=key) as r:
        assert "x-pdc-format" not in r.headers


def test_interaktion_aus_fokuszielen(make):
    """Client-Regel 3: ``{"id", "card", **a}`` unverändert an die Interaktion; check, uncheck, choose."""
    v, dev, key, c, seq = setup(make)
    env = c.get("/v1/geraet/inbox?since=0", headers={**key, **TILES}).json()["cards"][0]
    targets = [f for f in env["r"].get("f", []) if "a" in f]
    assert targets and targets[0]["a"] == {"action": "check", "item": "t1"} and targets[0].get("p")
    r = c.post("/v1/geraet/interaktion", headers=key,
               content=json.dumps({"id": "i1", "card": env["id"], **targets[0]["a"]}))
    new = r.json()["vorgemerkt"]
    assert r.status_code == 200 and new > seq
    env2 = c.get(f"/v1/geraet/inbox?since={seq}", headers={**key, **TILES}).json()["cards"][0]
    a2 = next(f["a"] for f in env2["r"]["f"] if f.get("a", {}).get("item") == "t1")
    assert env2["id"] == new and a2 == {"action": "uncheck", "item": "t1"}   # zweiter Druck macht wieder offen
    r = c.post("/v1/geraet/interaktion", headers=key, content=json.dumps({"id": "i2", "card": new, **a2}))
    assert r.status_code == 200 and r.json()["vorgemerkt"] > new
    qseq = v.ingest("rolle:concierge", json.dumps(QUESTION).encode(), typ="frage")["karten"][0]["seq"]
    env3 = c.get(f"/v1/geraet/inbox?since={qseq - 1}", headers={**key, **TILES}).json()["cards"][-1]
    a3 = next(f["a"] for f in env3["r"]["f"] if "a" in f)
    r = c.post("/v1/geraet/interaktion", headers=key, content=json.dumps({"id": "i3", "card": qseq, **a3}))
    row = v.store.one("SELECT aktion, wert FROM interaktionen WHERE id='i3'")
    assert r.status_code == 200 and (row["aktion"], row["wert"]) == ("choose", "ja")


def test_migration_format_additiv(tmp_path):
    path = tmp_path / "karten.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE geraete (id TEXT PRIMARY KEY, name TEXT, art TEXT, profil TEXT, interaktiv INTEGER, "
                "weg TEXT, freigabe TEXT, zustand TEXT, schluessel_hash TEXT, zugang TEXT, bestand INTEGER DEFAULT 0, "
                "gaeste INTEGER DEFAULT 0, aktualisierung TEXT, angelegt REAL, zuletzt REAL, naechstes_wecken REAL, "
                "letzte_zustellung REAL)")
    con.execute("INSERT INTO geraete (id, name, art, profil) VALUES ('g1', 'alt', 'playdate', 'playdate-400x240')")
    con.commit()
    con.close()
    for _ in range(2):   # idempotent
        s = Store(path)
        row = s.one("SELECT * FROM geraete WHERE id='g1'")
        assert row["name"] == "alt" and row["format"] == ""
        s.db.close()


def test_vorschau_png_aus_raster_je_profil(make):
    v, dev, key, c, seq = setup(make)
    w = TestClient(create_web_app(v), base_url="https://testserver")
    body = v.version(seq)
    r = w.get(f"/karten/api/vorschau/{seq}", headers=TAILNET)
    assert r.status_code == 200 and r.content == tileraster.to_png(tileraster.render(body, "picpak-400x300"),
                                                                     tileraster.variant_for("picpak-400x300"))
    r = w.get(f"/karten/api/vorschau/{seq}?profil=r1-240x282", headers=TAILNET)
    assert r.content == tileraster.to_png(tileraster.render(body, "r1-240x282"), "r1")
    r = w.get(f"/karten/api/vorschau/{seq}?theme=gelb", headers=TAILNET)
    assert r.content == tileraster.to_png(tileraster.render(body, "picpak-400x300"), "picpak-gelb")
    assert w.get(f"/karten/api/vorschau/{seq}?profil=unsinn", headers=TAILNET).status_code == 400


def test_picpak_bild_nur_aus_raster(make):
    """FR-008: Adapter (Schatten, Upload, Abruf) rendert über to_png(render(…)) mit Variante aus PDC_PICPAK_THEME."""
    from pocket_karten.picpak_adapter import FrameAdapter, frame_png
    v = make(token="")
    dev, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    v.set_matrix("admin", "heute", dev, True)
    v.ingest("rolle:concierge", json.dumps(day_card(date=v.frame_day().isoformat())).encode())
    fa = FrameAdapter(v)
    row = fa.candidates(dev, v.clock())[0]
    body = json.loads(row["body"])
    digest, png = fa.image(row)
    assert png == tileraster.to_png(tileraster.render(body, "picpak-400x300"), "picpak-rot") == frame_png(body)
    stamped = fa.stamped(row, 0, None, v.clock())
    stamp = fa.fp.stamp_text(v.clock(), v.tz)
    assert stamped == tileraster.to_png(tileraster.render(body, "picpak-400x300", stamp=stamp), "picpak-rot")
    assert stamped != png
