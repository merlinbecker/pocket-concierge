"""Kartenprofil picpak-400x300 (Spec 014, eigenes Layout und vier Farben Spec 021): Renderer, Referenzbilder, CLI, Endpunkt."""
import io
import json
from pathlib import Path

import pytest
from PIL import Image

import cards
import picpak
import tileraster
from conftest import CARD_TOKEN, local_client, public_client
from test_concierge import send_cards

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "picpak"
NAMES = sorted(p.stem for p in FIXTURES.glob("*.json"))
THEMES = list(picpak.THEMES)
CASES = [(n, t) for n in NAMES for t in THEMES]
ANCHORS = {(0, 0, 0), (255, 255, 255), (255, 0, 0), (255, 255, 0)}
RGB = {picpak.BLACK: (0, 0, 0), picpak.WHITE: (255, 255, 255), picpak.RED: (255, 0, 0), picpak.YELLOW: (255, 255, 0)}


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def day_card(n_events: int, n_todos: int, more: int = 0) -> dict:
    raw = {"v": 1, "layout": "day",
           "day": {"date": "2026-12-02", "phase": "mittag",
                   "events": [{"time": f"{9 + i}:00", "s": f"Termin {i + 1}"} for i in range(n_events)],
                   "todos": [{"id": f"t{i + 1}", "s": f"Aufgabe {i + 1}"} for i in range(n_todos)],
                   "more": more}}
    return cards.validate_card(raw)


def colors(img: Image.Image) -> set:
    return set(img.convert("RGB").get_flattened_data()) if hasattr(img, "get_flattened_data") \
        else set(img.convert("RGB").getdata())


def rgb(img: Image.Image) -> Image.Image:
    return img.convert("RGB")


def dark_rows(img: Image.Image, x0: int, x1: int) -> list[int]:
    """Zeilen, in denen zwischen x0 und x1 mindestens ein schwarzes Pixel liegt."""
    px = rgb(img).load()
    return [y for y in range(img.height) if any(px[x, y] == (0, 0, 0) for x in range(x0, x1))]


def white(img: Image.Image, box) -> bool:
    return colors(img.crop(box)) == {(255, 255, 255)}


def cards_under_test() -> list[tuple[str, dict]]:
    """Fixtures plus Grenzfälle: viele Einträge, lange Texte, leere Karte."""
    long = "Sehr langer Eintrag " * 6
    many = day_card(6, 6, more=3)
    many["day"]["events"][0]["s"] = long
    many["day"]["todos"][1]["done"] = True
    many["day"]["now"] = [{"s": long[:40]}, {"s": "Zweites Thema"}]
    summary = cards.validate_card({"v": 1, "layout": "day-summary",
                                   "day": {"date": "2026-12-02", "phase": "abend", "theme": long,
                                           "done": [f"Erledigt {i}" for i in range(6)],
                                           "postponed": [{"s": long, "to": "übermorgen"} for _ in range(6)]}})
    closing = cards.validate_card({"v": 1, "layout": "day",
                                   "day": {"date": "2026-12-02", "phase": "abend", "theme": long,
                                           "events": [{"time": "23:59", "s": long}] * 4,
                                           "done": [long] * 6, "postponed": [{"s": long, "to": "Mo"}] * 6,
                                           "now": [long[:40], "Zweites Thema"]}})
    legacy = {"v": 1, "layout": "day-summary", "day": {"date": "2026-12-02", "done": [{"s": "a"}]}}
    return [(n, load(n)) for n in NAMES] + [("viele", many), ("abend-viele", summary), ("abend-voll", closing),
                                            ("abend-alt", legacy), ("leer", None)]


def test_fixtures_exist():
    assert {"heute", "abend", "elemente", "heute-gerade"} <= set(NAMES)
    assert THEMES == ["rot", "gelb"]
    for n, t in CASES:
        assert (FIXTURES / f"{n}-{t}.png").is_file(), (n, t)
    assert all(p.stem.rsplit("-", 1)[-1] in THEMES for p in FIXTURES.glob("*.png")), "alte Referenzbilder"


@pytest.mark.parametrize("name,theme", CASES)
def test_png_format_size_and_palette(name, theme):
    """PNG mit Palette aus genau den vier Ankerfarben, 2 Bit je Pixel."""
    data = picpak.render_png(load(name), theme)
    img = Image.open(io.BytesIO(data))
    assert img.format == "PNG" and img.size == (400, 300) and img.mode == "P"
    pal = img.getpalette()
    assert [tuple(pal[i:i + 3]) for i in range(0, len(pal), 3)] == [(0, 0, 0), (255, 255, 255), (255, 0, 0),
                                                                     (255, 255, 0)]
    assert colors(img) <= ANCHORS
    assert data[24] == 2 and data[25] == 3, "PNG-Kopf: Bittiefe 2, Palette"


@pytest.mark.parametrize("name,theme", CASES)
def test_matches_reference_image(name, theme):
    """Parität: der node-Test vergleicht render.js mit denselben Referenzbildern."""
    got = rgb(picpak.render(load(name), theme))
    want = rgb(Image.open(FIXTURES / f"{name}-{theme}.png"))
    assert got.tobytes() == want.tobytes(), f"{name}-{theme}: Referenzbild neu? python3 server/picpak.py --update-fixtures"


@pytest.mark.parametrize("theme", THEMES)
def test_margin_is_white_and_layout_fits(theme):
    """Rand 16 px rundum weiß, alles Gezeichnete in 368×268; jede Textstelle liegt in der Nutzfläche."""
    for name, card in cards_under_test():
        c = picpak.render_canvas(card, theme)
        img = c.img
        for box in [(0, 0, 400, 16), (0, 284, 400, 300), (0, 0, 16, 300), (384, 0, 400, 300)]:
            assert white(img, box), (name, theme, box)
        for _, (x0, y0, x1, y1) in c.texts:
            if card is not None:
                assert 16 <= x0 and x1 <= 384 and 16 <= y0 and y1 <= 284, (name, theme, (x0, y0, x1, y1))


@pytest.mark.parametrize("theme", THEMES)
def test_text_color_combinations(theme):
    """Nur schwarz auf weiß/gelb und weiß auf rot/schwarz; nie gelber oder roter Text."""
    allowed = {RGB[fg]: {RGB[bg] for bg in bgs} for fg, bgs in picpak.TEXT_ON.items()}
    for name, card in cards_under_test():
        c = picpak.render_canvas(card, theme)
        assert c.texts, name
        img = rgb(c.img)
        for fg, box in c.texts:
            assert fg in picpak.TEXT_ON, (name, fg)
            seen = colors(img.crop(box)) - {RGB[fg]}
            assert seen <= allowed[RGB[fg]], (name, theme, fg, box, seen)


def test_theme_table_text_pairs():
    for name, th in picpak.THEMES.items():
        assert set(th.values()) <= set(picpak.PALETTE), name
        assert th["today"] in picpak.TEXT_ON[th["today_fg"]], name
        assert th["next"] in picpak.TEXT_ON[th["next_fg"]], name
        for role in ("block", "stamp", "head"):     # weiße Schrift auf diesen Flächen
            assert th[role] in picpak.TEXT_ON[picpak.WHITE], (name, role)
    assert picpak.YELLOW not in picpak.TEXT_ON and picpak.RED not in picpak.TEXT_ON
    assert picpak.RED not in picpak.TEXT_ON[picpak.BLACK]
    assert picpak.YELLOW not in picpak.TEXT_ON[picpak.WHITE]


def test_themes_differ_and_default(monkeypatch):
    card = load("heute")
    assert picpak.render_png(card, "rot") != picpak.render_png(card, "gelb")
    monkeypatch.delenv("PDC_PICPAK_THEME", raising=False)
    assert picpak.theme_name() == "rot" and picpak.theme_name("lila") == "rot"
    assert picpak.render_png(card) == picpak.render_png(card, "rot")
    monkeypatch.setenv("PDC_PICPAK_THEME", "gelb")
    assert picpak.theme_name() == "gelb" and picpak.theme_name("rot") == "rot"
    assert picpak.render_png(card) == picpak.render_png(card, "gelb")
    monkeypatch.setenv("PDC_PICPAK_THEME", "lila")
    assert picpak.theme_name() == "rot"


def test_day_card_has_no_action_hint_and_shows_more():
    """Fußzeile in der Nutzfläche nur „+n weitere“, kein „A Aktionen“: rechts bleibt alles weiß."""
    img = rgb(picpak.render(day_card(5, 6), "gelb"))
    assert white(img, (200, 265, 384, 284)), "rechts in der Fußzeile steht nichts"
    assert colors(img.crop((16, 264, 384, 265))) == {(0, 0, 0)}, "Trennlinie der Fußzeile"
    assert (0, 0, 0) in colors(img.crop((24, 266, 120, 283))), "links „+n weitere“"


def test_day_rows_fixed():
    """Spec 032: fest je bis zu 3 Einträge, ohne Schwerpunkt."""
    assert picpak.day_rows(5, 6) == (3, 3)
    assert picpak.day_rows(1, 8) == (1, 3)
    assert picpak.day_rows(0, 6) == (0, 3)
    assert picpak.day_rows(2, 2) == (2, 2)
    assert picpak.day_rows(0, 0) == (0, 0)


def test_focus_has_no_effect():
    """day.focus (Spec 026) wird angenommen, ändert aber nichts mehr am Bild."""
    c = day_card(6, 6)
    with_focus = dict(c, day={**c["day"], "focus": "todos"})
    assert picpak.render_png(with_focus) == picpak.render_png(c)


def test_rows_fit_above_footer():
    """Größter Fall: 3 + 3 + 2 Zeilen mit drei Köpfen in gedrängten Zeilen (16 px); die letzte Zeile (Glyph 16 px)
    endet über der Linie der Fußzeile bei y 264. Ohne Gerade dran bleibt es bei 18 px."""
    d = picpak.DAY
    tight = d["ROW_TIGHT"]
    last = d["SEC1"] + 2 * (tight + 3 * tight + d["GAP"]) + 2 * tight   # Oberkante der 2. Zeile Gerade dran
    assert last == 245 and last + 16 <= d["FOOT_Y"] - 2
    assert d["SEC1"] + 2 * (d["ROW"] + 3 * d["ROW"]) + d["GAP"] <= d["FOOT_Y"]
    assert 3 * (d["ROW"] + 3 * d["ROW"]) + 2 * d["GAP"] > d["FOOT_Y"] - d["SEC1"], "18 px passen nicht"
    assert d["SEC1"] >= d["BAND_Y"] + 4, "Schraffur (obere 4 Zeilen der Tiles) frei"
    assert d["FOOT_Y"] + d["FOOT_H"] == 284


def test_day_card_shows_three_and_three():
    """6 Termine und 6 To-dos: 3 + 3 Zeilen, darunter bleibt alles frei; „+6 weitere“."""
    d = picpak.DAY
    img = picpak.render(day_card(6, 6), "gelb")
    sec2 = d["SEC1"] + d["ROW"] + 3 * d["ROW"] + d["GAP"]
    rows = dark_rows(img.crop((22, sec2 + 18, 38, 264)), 0, 16)
    starts = [y for i, y in enumerate(rows) if i == 0 or rows[i - 1] != y - 1]
    assert len(starts) == 3
    assert white(img, (16, sec2 + 18 + 3 * 18, 384, 264))


def test_now_section_below_todos():
    """Mit day.now: dritter Abschnitt GERADE DRAN mit Icon (Zelle 23) unter TO-DO, Zeilen 16 px, über der Fußzeile."""
    d = picpak.DAY
    c = day_card(6, 6)
    c["day"]["now"] = [{"s": "Erstes Thema mit einem längeren Text"}, {"s": "Zweites Thema ebenfalls etwas länger"}]
    canvas = picpak.render_canvas(c, "gelb")
    tight = d["ROW_TIGHT"]
    sec3 = d["SEC1"] + 2 * (tight + 3 * tight + d["GAP"])
    texts = [box for _fg, box in canvas.texts]
    assert any(box[1] == sec3 for box in texts), "Kopf GERADE DRAN"
    assert max(box[3] for box in texts if box[1] < d["FOOT_Y"]) <= d["FOOT_Y"], "über der Fußzeile"
    assert any(box[1] == sec3 + 2 * tight for box in texts), "zweite Zeile des Satzes (Nachtrag 02.12.)"
    probe = picpak.Canvas()
    picpak.tile(probe, picpak.NOW, 20, sec3, picpak.BLACK)
    icon = probe.img.crop((20, sec3, 36, sec3 + 16))
    assert rgb(canvas.img).crop((20, sec3, 36, sec3 + 16)).tobytes() == rgb(icon).tobytes()
    assert colors(icon) != {(255, 255, 255)}, "Zelle 23 bemalt"
    # Abschluss (Spec 041): now bleibt
    s = cards.validate_card({"v": 1, "layout": "day-summary", "day": {"date": "2026-12-02", "now": ["x"],
                                                                       "done": ["a"], "postponed": ["b"]}})
    assert s["day"]["now"] == [{"s": "x"}]
    # leere Liste: keine Zeilen, Bild wie ohne Feld
    c2 = day_card(2, 2)
    assert picpak.render_png(dict(c2, day={**c2["day"], "now": []})) == picpak.render_png(c2)


def test_more_counts_hidden_entries():
    c = day_card(6, 6, more=2)
    assert len(c["day"]["events"]) == 6 and len(c["day"]["todos"]) == 6 and c["day"]["more"] == 2
    # 3 + 3 gezeigt, 6 versteckt, plus 2 → „+8 weitere“; Text gegen eine Karte mit genau diesem Text prüfen
    a = picpak.render(c).crop((0, 265, 400, 300))
    probe = picpak.Canvas()
    picpak.footer(probe, "+8 weitere")
    assert a.tobytes() == probe.img.crop((0, 265, 400, 300)).tobytes()


def test_without_card_and_broken_cards():
    assert picpak.render(None).size == (400, 300)
    for card in [{"v": 1, "layout": "day"}, {"v": 1, "layout": "day-summary", "day": "x"},
                 {"v": 1, "layout": "day", "day": {"events": [None, 3, {"s": "ok"}], "todos": "x", "week": "x",
                                                    "cal": {"d": "x", "days": [1.0, None]}}},
                 {"v": 1, "title": None, "elements": [None, {"t": "bar", "value": "x"}, {"t": "icon", "tile": "9"},
                                                      {"t": "list", "items": [3, "a"]}]}]:
        for theme in THEMES:
            img = picpak.render(card, theme)
            assert img.size == (400, 300) and img.mode == "P" and colors(img) <= ANCHORS


def test_text_helpers_like_render_js():
    assert picpak.fit("Ein sehr langer Text, der nicht passt", 80, False).endswith("…")
    assert picpak.text_width(picpak.fit("Ein sehr langer Text", 80, False), False) <= 80
    assert picpak.wrap("Umzug gut planen", 108, True, 2) == ["Umzug gut", "planen"]
    assert picpak.bare("*fett* und _x_") == "fett und x"
    assert picpak.js_str(3.0) == "3" and picpak.js_round(2.5) == 3 and picpak.js_round(-0.5) == 0


def test_cli_writes_png(tmp_path, capsys):
    src = tmp_path / "karte.json"
    src.write_text(json.dumps({"v": 1, "layout": "day", "day": {"date": "2026-12-02", "phase": "morgen",
                                                                 "todos": ["Kartons besorgen"]}}), encoding="utf-8")
    out = tmp_path / "karte.png"
    assert picpak.main(["--card", str(src), "-o", str(out)]) == 0
    img = Image.open(out)
    assert img.size == (400, 300) and img.mode == "P"
    rot = out.read_bytes()
    assert picpak.main(["--card", str(src), "--theme", "gelb", "-o", str(out)]) == 0
    assert out.read_bytes() != rot
    assert picpak.main(["--card", str(src), "--theme", "lila", "-o", str(out)]) == 2
    assert picpak.main(["--profile", "playdate-400x240", "--card", str(src), "-o", str(out)]) == 2
    assert picpak.main(["--card", str(tmp_path / "fehlt.json"), "-o", str(out)]) == 2
    # kein JSON → Textkarte, trotzdem ein Bild
    src.write_text("einfach nur Text", encoding="utf-8")
    assert picpak.main(["--card", str(src), "-o", str(out)]) == 0


def test_endpoint_local_with_token(server):
    main, c = server()
    raw = {"v": 1, "layout": "day", "day": {"date": "2026-12-02", "phase": "morgen", "todos": ["Kartons"]}}
    assert send_cards(main, "j1", json.dumps(raw)).status_code == 200
    raw["day"]["todos"] = ["Kartons", "Keller"]
    assert send_cards(main, "j2", json.dumps(raw)).status_code == 200
    lc = local_client(main)
    r = lc.get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "no-store"
    newest = c.get("/inbox").json()["cards"][-1]
    assert r.headers["x-pdc-card"] == str(newest["id"])
    body = {k: v for k, v in newest.items() if k not in ("id", "job", "ts")}
    # Spec 042 (FR-008): Bild nur noch aus dem Tile-Raster
    raster = tileraster.render(body, "picpak-400x300")
    assert r.content == tileraster.to_png(raster, "picpak-rot") and r.headers["x-pdc-theme"] == "rot"
    r = lc.get("/internal/render/picpak?key=heute-2026-12-02&theme=gelb", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200 and r.content == tileraster.to_png(raster, "picpak-gelb")
    assert r.headers["x-pdc-theme"] == "gelb" and r.headers["x-pdc-variante"] == "picpak-gelb"
    # jedes Profil, Variante wählbar
    r = lc.get("/internal/render/r1-240x282?key=heute-2026-12-02", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200 and r.headers["x-pdc-variante"] == "r1"
    assert r.content == tileraster.to_png(tileraster.render(body, "r1-240x282"), "r1")
    r = lc.get("/internal/render/playdate-400x240?key=heute-2026-12-02&variante=mono",
               headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200 and "x-pdc-theme" not in r.headers
    assert lc.get("/internal/render/playdate-400x240?key=heute-2026-12-02&variante=lila",
                  headers={"X-Card-Token": CARD_TOKEN}).status_code == 400
    assert lc.get("/internal/render/picpak?key=heute-2026-12-02&theme=lila",
                  headers={"X-Card-Token": CARD_TOKEN}).status_code == 400
    assert lc.get("/internal/render/picpak-400x300?key=heute-2026-12-02",
                  headers={"X-Card-Token": CARD_TOKEN}).status_code == 200
    assert lc.get("/internal/render/picpak?key=heute-2026-12-03", headers={"X-Card-Token": CARD_TOKEN}).status_code == 404
    assert lc.get("/internal/render/picpak?key=bad key!", headers={"X-Card-Token": CARD_TOKEN}).status_code == 400
    assert lc.get("/internal/render/picpak?key=heute-2026-12-02").status_code == 403
    assert lc.get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": "falsch"}).status_code == 403
    assert lc.get("/internal/render/playdate?key=x", headers={"X-Card-Token": CARD_TOKEN}).status_code in (403, 404)


def test_endpoint_never_from_tailnet_or_public(server):
    main, c = server()
    send_cards(main, "j1", json.dumps({"v": 1, "layout": "day", "day": {"date": "2026-12-02"}}))
    # Tailnet (Tailscale-Kopfzeile): /internal/* nie
    r = c.get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 403
    r = public_client(main).get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 404
    r = local_client(main).get("/internal/render/picpak?key=heute-2026-12-02",
                               headers={"X-Card-Token": CARD_TOKEN, "X-Forwarded-For": "203.0.113.9"})
    assert r.status_code == 403


def test_footer_stamp_right():
    """Spec 036: „Stand HH:MM“ rechts in der Fußzeile, links bleibt „+n weitere“; ohne Stempel rechts leer."""
    plain = rgb(picpak.render(day_card(5, 6), "gelb"))
    stamped = rgb(picpak.render(day_card(5, 6), "gelb", "Stand 13:00"))
    assert white(plain, (200, 265, 384, 284))
    assert (0, 0, 0) in colors(stamped.crop((280, 266, 376, 283)))
    assert plain.crop((0, 0, 280, 300)).tobytes() == stamped.crop((0, 0, 280, 300)).tobytes()
    assert white(stamped, (384, 0, 400, 300)) and white(stamped, (0, 284, 400, 300)), "Rand bleibt weiß"
