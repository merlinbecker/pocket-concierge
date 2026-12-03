"""Spec 043: Tageskarte als Vorschau auf /karten/ (Raster je Profil als JSON, Bilder aus vorschau/<seq>)."""
import io
import json

import tileraster
from conftest import Clock, day_card
from test_app import PUBLIC, TAILNET, web_client

from pocket_karten.app import create_web_app

SIZES = {"playdate-400x240": (50, 15), "r1-240x282": (30, 17), "picpak-400x300": (46, 17),
         "g1-576x136": (72, 16)}       # G1: zwei Seiten zu 8 Zeilen (Spec 050)
VARIANTS = {"playdate-400x240": "mono", "r1-240x282": "r1", "picpak-400x300": "picpak-rot", "g1-576x136": "mono"}
FULL = {"g1-576x136": (576, 4 + 16 * 16 + 4)}   # Bild mit beiden Seiten (``ganz=1``)


def concierge(v, date="2025-12-01", todos=("t1", "t2"), title=""):
    card = day_card(date, todos)
    if title:
        card["title"] = title
    return v.ingest("rolle:concierge", json.dumps(card).encode(), typ="heute")["karten"][0]


def get(v, headers=TAILNET):
    w, _ = web_client(v, headers)
    return w, w.get("/karten/api/tageskarte", headers=headers)


def counts(v):
    return {t: v.store.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in ("karten", "fassungen", "zustellungen")}


def test_zugang_nur_ueber_frontdoor(make):
    v = make(token="")
    concierge(v)
    from fastapi.testclient import TestClient
    raw = TestClient(create_web_app(v), base_url="https://testserver")
    assert raw.get("/karten/api/tageskarte").status_code == 404
    assert raw.get("/karten/api/tageskarte", headers={"X-PDC-Zone": "tailnet"}).status_code == 404
    for headers in (TAILNET, PUBLIC):
        _, r = get(v, headers)
        assert r.status_code == 200 and r.json()["karte"] is not None
        assert r.headers["cache-control"] == "no-store" and r.headers["x-frame-options"] == "DENY"


def test_mit_haertung_von_aussen_lesbar(make):
    v = make(token="", hardening=True)
    concierge(v)
    _, r = get(v, PUBLIC)
    assert r.status_code == 200 and len(r.json()["profile"]) == len(SIZES)


def test_ohne_karte_freundlicher_hinweis(make):
    v = make(token="")
    _, r = get(v)
    d = r.json()
    assert r.status_code == 200 and d["karte"] is None and d["profile"] == []
    assert "Noch keine Tageskarte" in d["hinweis"] and d["tag"] == "2025-12-01" and d["zelle"] == [8, 16]


def test_je_profil_raster_und_bild(make):
    from PIL import Image
    v = make(token="")
    a = concierge(v)
    w, r = get(v)
    d = r.json()
    assert d["karte"]["seq"] == a["seq"] and d["karte"]["schluessel"] == "heute-2025-12-01"
    assert d["karte"]["von_heute"] is True and "hinweis" not in d
    assert [p["profil"] for p in d["profile"]] == list(SIZES)
    card = v.version(a["seq"])
    for p in d["profile"]:
        name = p["profil"]
        prof = tileraster.PROFILES[name]
        ras = p["raster"]
        assert (ras["w"], ras["h"]) == SIZES[name] and len(ras["t"]) == ras["w"] * ras["h"]
        assert ras == tileraster.to_wire(tileraster.render(card, name))     # gleiche Grundlage wie das Bild
        screen = FULL.get(name, prof.screen)
        assert p["variante"] == VARIANTS[name] and p["bildschirm"] == list(screen)
        assert p["bild"].endswith("&ganz=1") == (name in FULL)
        assert p["versatz"] == list(prof.offset)
        # Zeichen bzw. Glyph-Namen für jede vorkommende Zelle, die die Tilemap benennt
        assert any(z.get("zeichen") for z in p["zeichen"].values())
        assert all(int(n) & 0x0FFF == int(n) for n in p["zeichen"])
        img = w.get("/karten/api/" + p["bild"], headers=TAILNET)
        assert img.status_code == 200 and img.content[:4] == b"\x89PNG"
        im = Image.open(io.BytesIO(img.content)).convert("RGB")
        assert im.size == screen
        if name == "r1-240x282":
            assert (0xFF, 0x4F, 0x00) in {c for _, c in im.getcolors(16)}    # Leuchtorange wie am Gerät
        if name == "picpak-400x300":
            assert (0xFF, 0x00, 0x00) in {c for _, c in im.getcolors(16)}    # Standard rot


def test_picpak_farbe_aus_einstellung(make, monkeypatch):
    monkeypatch.setenv("PDC_PICPAK_THEME", "gelb")
    v = make(token="")
    concierge(v)
    _, r = get(v)
    assert {p["profil"]: p["variante"] for p in r.json()["profile"]}["picpak-400x300"] == "picpak-gelb"


def test_neueste_fassung_und_heute_vor_aelterer(make):
    clock = Clock()
    v = make(token="", clock=clock)
    concierge(v, "2025-11-30", title="Gestern")
    a = concierge(v, todos=("t1",))
    b = concierge(v, todos=("t1", "t2", "t3"))        # neue Fassung derselben Karte
    concierge(v, "2025-11-29", title="Älter, aber zuletzt geliefert")
    _, r = get(v)
    k = r.json()["karte"]
    assert k["schluessel"] == "heute-2025-12-01" and k["seq"] == b["seq"] > a["seq"]


def test_rueckfall_auf_letzte_karte_mit_hinweis(make):
    v = make(token="")
    old = concierge(v, "2025-11-30")
    before = counts(v)
    _, r = get(v)
    d = r.json()
    assert d["karte"]["seq"] == old["seq"] and d["karte"]["von_heute"] is False
    assert "keine Tageskarte" in d["hinweis"] and len(d["profile"]) == len(SIZES)
    # nur lesen: nichts vorgerollt, kein Auftrag an den Concierge
    assert counts(v) == before and v.runner.inbox() == []


def test_nichts_gespeichert(make):
    v = make(token="")
    concierge(v)
    tables = {r["name"] for r in v.store.q("SELECT name FROM sqlite_master WHERE type='table'")}
    before = counts(v)
    w, r = get(v)
    for p in r.json()["profile"]:
        assert w.get("/karten/api/" + p["bild"], headers=TAILNET).status_code == 200
    assert counts(v) == before and "bilder" not in tables
    assert not v.last_image          # Spec 040: Vorschau füllt nicht den Speicher der gelieferten Bilder


def test_seite_bindet_skript_ein(make):
    v = make(token="")
    w, _ = web_client(v, TAILNET)
    page = w.get("/karten/", headers=TAILNET).text
    assert 'id="tageskarte"' in page and '<script src="tageskarte.js">' in page
    js = w.get("/karten/tageskarte.js", headers=TAILNET)
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
