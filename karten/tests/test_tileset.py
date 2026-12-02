"""Nachtrag 02.12. zu Spec 043: das ganze Tileset der Tilemap auf /karten/ (JSON und PNG je Variante und Stil)."""
import io

from test_app import PUBLIC, TAILNET, web_client
from tileraster.tilemap import tilemap

from pocket_karten import vorschau
from pocket_karten.app import create_web_app


def get(v, path="/karten/api/tileset", headers=TAILNET):
    w, _ = web_client(v, headers)
    return w, w.get(path, headers=headers)


def counts(v):
    return {t: v.store.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in ("karten", "fassungen", "zustellungen")}


def test_zugang_nur_ueber_frontdoor(make):
    v = make(token="")
    from fastapi.testclient import TestClient
    raw = TestClient(create_web_app(v), base_url="https://testserver")
    for path in ("/karten/api/tileset", "/karten/api/tileset/bild"):
        assert raw.get(path).status_code == 404
        assert raw.get(path, headers={"X-PDC-Zone": "tailnet"}).status_code == 404
        for headers in (TAILNET, PUBLIC):
            _, r = get(v, path, headers)
            assert r.status_code == 200
            assert r.headers["cache-control"] == "no-store" and r.headers["x-frame-options"] == "DENY"


def test_mit_haertung_von_aussen_lesbar(make):
    v = make(token="", hardening=True)
    _, r = get(v, headers=PUBLIC)
    assert r.status_code == 200 and r.json()["spalten"] == 50


def test_metadaten_varianten_und_stile(make):
    v = make(token="")
    _, r = get(v)
    d = r.json()
    tm = tilemap()
    assert d["zelle"] == [8, 16] and (d["spalten"], d["zeilen"]) == (50, 15) and d["name"] == "pocket"
    assert d["stile"] == {"0": "normal", "1": "invertiert", "2": "Akzent", "3": "Akzentfläche", "5": "markiert",
                          "7": "heute"}
    assert [x["name"] for x in d["varianten"]] == ["mono", "r1", "picpak-rot", "picpak-gelb"]
    assert d["standard"] == "mono" and d["bild"] == "tileset/bild"
    for x in d["varianten"]:
        assert x["farben"] == tm.variants[x["name"]]       # Farben je Stil wie in pocket.json
    # Namen: Glyphs, Zeichen in allen Schriften (auch fett invertiert, nur zum Ansehen)
    z = d["zeichen"]
    assert z[str(tm.glyphs["info"][0][0])] == {"glyph": "info"}
    assert z[str(tm.glyphs["rule-mid"][0][0])] == {"glyph": "rule-mid"}
    a = tm.chars.index("A")
    assert z[str(tm.fonts["regular"] + a)] == {"zeichen": "A", "fett": False, "schrift": "regular"}
    assert z[str(tm.fonts["bold"] + a)] == {"zeichen": "A", "fett": True, "schrift": "bold"}
    assert z[str(tm.fonts["bold-inverted"] + a)]["schrift"] == "bold-inverted"
    assert all(1 <= int(n) <= 750 for n in z)


def test_bild_je_variante_und_stil(make):
    from PIL import Image
    v = make(token="")
    w, _ = web_client(v, TAILNET)
    tm = tilemap()
    seen = set()
    for variant in ("mono", "r1", "picpak-rot", "picpak-gelb"):
        for style in ("0", "1", "2", "3", "5", "7"):
            r = w.get(f"/karten/api/tileset/bild?variante={variant}&stil={style}", headers=TAILNET)
            assert r.status_code == 200 and r.headers["content-type"] == "image/png"
            im = Image.open(io.BytesIO(r.content)).convert("RGB")
            assert im.size == (400, 240)
            ink, paper = tm.variants[variant][style]
            colors = {"#%02X%02X%02X" % c for _, c in im.getcolors(16)}
            assert {ink.upper(), paper.upper()} <= colors
            seen.add(r.content)
    # Stil wirkt: invertiert ist ein anderes Bild als normal; in r1 Leuchtorange
    assert len(seen) > 4
    r1 = Image.open(io.BytesIO(w.get("/karten/api/tileset/bild?variante=r1&stil=0", headers=TAILNET).content))
    assert (0xFF, 0x4F, 0x00) in {c for _, c in r1.convert("RGB").getcolors(16)}


def test_bild_zeigt_zellen_an_ihrer_stelle(make):
    """Zelle n liegt bei ((n − 1) mod 50, (n − 1) div 50): Pixel gleich der Tabelle der Tilemap."""
    from PIL import Image
    v = make(token="")
    _, r = get(v, "/karten/api/tileset/bild?variante=mono&stil=0")
    got = Image.open(io.BytesIO(r.content)).convert("RGB")
    src = Image.open(tilemap().image).convert("RGBA")
    for x, y in ((3, 3), (100, 40), (250, 120), (399, 239)):
        rr, g, b, a = src.getpixel((x, y))
        ink = a >= 128 and (rr * 299 + g * 587 + b * 114) / 1000 < 128
        assert got.getpixel((x, y)) == ((0, 0, 0) if ink else (255, 255, 255))
    # invertiert: genau umgekehrt
    _, r = get(v, "/karten/api/tileset/bild?variante=mono&stil=1")
    inv = Image.open(io.BytesIO(r.content)).convert("RGB")
    assert all(tuple(255 - c for c in got.getpixel((x, y))) == inv.getpixel((x, y))
               for x, y in ((3, 3), (100, 40), (250, 120)))


def test_unbekannte_variante_oder_stil(make):
    v = make(token="")
    w, _ = web_client(v, TAILNET)
    for q in ("variante=bunt&stil=0", "variante=mono&stil=4", "variante=mono&stil=x", "variante=../x&stil=0"):
        r = w.get(f"/karten/api/tileset/bild?{q}", headers=TAILNET)
        assert r.status_code == 400 and r.json()["error"] == "variante"


def test_cache_nur_im_speicher_nichts_gespeichert(make, tmp_path):
    v = make(token="")
    before = counts(v)
    files = {p for p in tmp_path.rglob("*")}
    vorschau._tileset_png.cache_clear()
    w, _ = web_client(v, TAILNET)
    a = w.get("/karten/api/tileset/bild?variante=picpak-rot&stil=7", headers=TAILNET).content
    b = w.get("/karten/api/tileset/bild?variante=picpak-rot&stil=7", headers=TAILNET).content
    info = vorschau._tileset_png.cache_info()
    assert a == b and info.hits == 1 and info.misses == 1
    w.get("/karten/api/tileset", headers=TAILNET)
    assert counts(v) == before and v.runner.inbox() == [] and not v.last_image
    new = {p for p in tmp_path.rglob("*")} - files
    assert not any(p.suffix == ".png" for p in new | files)


def test_seite_hat_abschnitt(make):
    v = make(token="")
    w, _ = web_client(v, TAILNET)
    page = w.get("/karten/", headers=TAILNET).text
    assert page.index('id="tageskarte"') < page.index('id="tileset"')
    for el in ('id="ts-variante"', 'id="ts-stil"', 'id="ts-gitter"', 'id="ts-kasten"', 'id="ts-angabe"'):
        assert el in page
    css = w.get("/karten/style.css", headers=TAILNET).text
    assert ".ts-kasten" in css and "overflow: auto" in css
