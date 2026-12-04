"""Spec 042, Paket B: Renderer Karte → Tile-Raster (Vertrag specs/042-tilemap-raster/contracts/tile-raster.md)."""
import copy
import io
import json

import pytest
from conftest import SERVER

import tileraster
from tileraster import PROFILES, ansicht, dump, render, to_png, to_wire, variant_for
from tileraster.__main__ import CARDS, GOLDEN, golden_cases, golden_render
from tileraster.day import LAYOUT, day_height
from tileraster.tilemap import tilemap

CASES = list(golden_cases())
FULL_LAYOUT = [p for p in PROFILES if not LAYOUT[p].get("compact")]   # G1 hat die kompakte Tageskarte (Spec 050)


def card(name):
    return json.loads((CARDS / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name,c,prof", CASES, ids=[n for n, _, _ in CASES])
def test_golden(name, c, prof):
    r = golden_render(c, prof)
    want_txt = (GOLDEN / f"{name}.txt").read_text(encoding="utf-8")
    assert dump(r) == want_txt, f"Raster geändert; prüfen und mit python -m tileraster --update-golden übernehmen"
    assert to_wire(r) == json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name,c,prof", CASES, ids=[n for n, _, _ in CASES])
def test_wire_follows_contract(name, c, prof):
    w = to_wire(golden_render(c, prof))
    p = PROFILES[prof]
    assert set(w) <= {"v", "w", "h", "t", "f", "st", "fix"}
    assert w["v"] == 1 and len(w["t"]) == w["w"] * w["h"]
    if ansicht(c) == "basis" or not p.window:
        assert (w["w"], w["h"]) == (p.size[0], day_height(p) if c is not None else p.size[1])
    else:
        assert w["w"] == p.window[0] and w.get("fix") == [2, 2]
    cells = tilemap().meta["columns"] * tilemap().meta["rows"]
    for tid in w["t"]:
        assert 0 <= tid < 0x8000 and (tid & 0x0FFF) <= cells
        if p.colors == 2:
            assert tid >> 12 in (0, 1)
    for f in w.get("f", []):
        assert {"y", "x", "w"} <= set(f) and 0 <= f["y"] < w["h"]
        assert ("a" in f) != ("close" in f)
        for x, y, tid in f.get("p", []):
            assert 0 <= x < w["w"] and 0 <= y < w["h"] and tid & 0x0FFF
    assert not p.interactive or "f" not in w or all(isinstance(f, dict) for f in w["f"])


def test_picpak_has_no_focus_and_four_colours():
    w = to_wire(render(card("heute"), "picpak-400x300"))
    assert "f" not in w and "st" not in w
    assert {t >> 12 for t in w["t"]} >= {2, 3, 5, 7}


def test_day_card_focus_targets_check_with_pending():
    c = card("heute")
    r = render(c, "playdate-400x240")
    tm = tilemap()
    assert [f["a"] for f in r.f] == [{"action": "check", "item": "t1"}, {"action": "uncheck", "item": "t2"},
                                     {"action": "check", "item": "t3"}]
    f = r.f[0]
    assert f["x"] == 0 and f["w"] == 50
    pend, clock = tm.glyph("box-pending")[0], tm.glyph("clock")[0]
    assert f["p"] == [[0, f["y"], pend[0]], [1, f["y"], pend[1]], [48, f["y"], clock[0]], [49, f["y"], clock[1]]]
    assert r.f[1]["p"][0][2] == tm.glyph("box-open")[0][0]   # zweiter Druck: wieder offen


def test_date_always_two_digits():
    c = card("heute")
    c["day"]["cal"]["d"] = 1
    r = render(c, "playdate-400x240")
    tm = tilemap()
    assert r.get(1, 0) == tm.glyph("digit-0")[0][0] | 0x1000
    assert r.get(4, 0) == tm.glyph("digit-1")[0][0] | 0x1000


def now_lines(c, prof):
    rows = dump(render(c, prof)).split("\n\n")[0].splitlines()
    i = next(k for k, line in enumerate(rows) if "GERADE DRAN" in line)
    return [line.strip("·") for line in rows[i + 1:i + 3]]


def test_now_has_heading_and_one_sentence():
    """Nachtrag 02.12.: ein Satz ohne Aufzählungszeichen; PicPak bis zu 2 Zeilen, sonst eine."""
    for prof in FULL_LAYOUT:
        lines = now_lines(card("heute"), prof)
        assert lines[0].startswith("Tageskarte mit Gerade")
        assert "•" not in "".join(lines) and " · " not in "".join(lines)
    assert now_lines(card("heute"), "picpak-400x300") == [
        "Tageskarte mit Gerade dran bauen und Urlaub", "im Frühjahr besprechen, mit sehr…"]
    assert now_lines(card("heute"), "r1-240x282")[0] == "Tageskarte mit Gerade dran…"
    assert now_lines(card("heute"), "r1-240x282")[1].startswith("─")       # nur eine Zeile


def test_now_sentence_from_list_or_text():
    from tileraster.day import clip_words, now_sentence
    assert now_sentence([{"s": "Kaffee"}, {"s": "Mails"}, {"s": "Planung."}]) == "Kaffee, Mails und Planung."
    assert now_sentence([{"s": "Nur eins"}]) == "Nur eins"
    assert now_sentence("  Schon ein   Satz ") == "Schon ein Satz"
    assert now_sentence([{"s": ""}, "Text", None]) == "Text"
    assert now_sentence(None) == "" and now_sentence(42) == ""
    # Umbruch und Kürzung an Wortgrenzen, nur ein überlanges Wort wird darin gekürzt
    assert clip_words("eins zwei drei vier", 9, 2) == ["eins zwei", "drei vier"]
    assert clip_words("eins zwei drei vier fünf", 9, 2) == ["eins zwei", "drei…"]
    assert clip_words("eins, zwei", 6, 1) == ["eins…"]
    assert clip_words("Donaudampfschifffahrt", 8, 1)[0].endswith("…")
    assert clip_words("", 8, 2) == []


def test_now_picpak_two_lines_r1_one_line():
    c = card("heute")
    c["day"]["now"] = [{"s": "Steuererklärung fertig machen"}, {"s": "Unterlagen für das Treffen sortieren"},
                       {"s": "Rückruf beim Handwerker"}]
    pp = now_lines(c, "picpak-400x300")
    assert pp == ["Steuererklärung fertig machen, Unterlagen", "für das Treffen sortieren und Rückruf beim…"]
    assert all(len(line) <= 44 for line in pp)
    r1 = now_lines(c, "r1-240x282")
    assert r1[0] == "Steuererklärung fertig…" and r1[1].startswith("─")
    pd = now_lines(c, "playdate-400x240")
    assert pd[0] == "Steuererklärung fertig machen, Unterlagen für…"
    short = card("heute")
    short["day"]["now"] = "Kurz und gut"
    assert now_lines(short, "picpak-400x300")[0] == "Kurz und gut"
    assert now_lines(short, "picpak-400x300")[1] == ""                       # zweite Zeile bleibt frei


def test_weekday_like_month_on_the_area():
    """Nachtrag 02.12.: Wochentag wie der Monat hell auf der Fläche (ACCENT_AREA), ohne eigenen Kasten."""
    from tileraster.grid import ACCENT_AREA
    for prof in FULL_LAYOUT:
        r = render(card("heute"), prof)
        style = lambda x, y: r.get(x, y) >> 12   # noqa: E731
        want = r.style(ACCENT_AREA)
        assert [style(x, 0) for x in range(8, 11)] == [want] * 3, prof
        assert [style(x, 1) for x in range(8, 11)] == [want] * 3, prof


def test_closing_view_phase_abend():
    c = card("abschluss")
    assert c["layout"] == "day" and c["day"]["phase"] == "abend"
    text = dump(render(c, "playdate-400x240"))
    assert "ERLEDIGT" in text and "VERSCHOBEN" in text and "TO-DO" not in text and "TERMINE" not in text
    assert not render(c, "playdate-400x240").f
    old = copy.deepcopy(c)
    old["layout"] = "day-summary"                 # Übergang: altes Layout wie Abschluss
    assert "ERLEDIGT" in dump(render(old, "playdate-400x240"))
    noon = copy.deepcopy(c)
    noon["day"]["phase"] = "mittag"               # nicht abend: normale Tageskarte
    assert "TERMINE" in dump(render(noon, "playdate-400x240"))


def test_choices_are_rows_with_choose():
    r = render(card("frage"), "playdate-400x240")
    assert [f["a"] for f in r.f] == [{"action": "choose", "value": v} for v in ("ja", "morgen", "nein")]
    r1 = render(card("frage"), "r1-240x282")
    assert r1.f[-1] == {"y": r1.f[-1]["y"], "x": 1, "w": 26, "close": True}


def test_long_window_scrolls():
    w = to_wire(render(card("lang"), "playdate-400x240"))
    assert w["h"] > PROFILES["playdate-400x240"].window[1] and w["fix"] == [2, 2]
    assert len(json.dumps(w)) < 8000


def test_day_card_wire_size_under_4k():
    w = to_wire(render(card("heute"), "playdate-400x240"))
    assert len(json.dumps(w, separators=(",", ":"))) < 4096   # SC-003


@pytest.mark.parametrize("bad", [None, {}, {"layout": "day"}, {"layout": "day", "day": "x"},
                                 {"layout": "day", "day": {"cal": {"d": "x", "days": "y"}, "week": [None, "3", 9],
                                                           "events": [1, {"s": None}], "todos": [{"id": 5}]}},
                                 {"elements": [None, {"t": "bar", "value": "x"}, {"t": "list", "items": "abc"}],
                                  "choices": [None, {"label": 3}]},
                                 {"elements": "kaputt", "title": {"x": 1}}, [], "text", 42])
@pytest.mark.parametrize("prof", list(PROFILES))
def test_never_raises(bad, prof):
    r = render(bad, prof)
    assert len(r.t) == r.w * r.h
    to_wire(r)


def test_render_is_pure():
    c = card("heute")
    before = copy.deepcopy(c)
    assert to_wire(render(c, "r1-240x282")) == to_wire(render(c, "r1-240x282"))
    assert c == before


def test_unknown_glyph_char_falls_back():
    tm = tilemap()
    assert tm.char("é") == tm.char("e")
    assert tm.char("😀") == tm.char("�")


def test_ansicht_and_variant():
    assert ansicht(card("heute")) == "basis" and ansicht(None) == "basis"
    assert ansicht(card("frage")) == "fenster"
    assert variant_for("picpak-400x300", "gelb") == "picpak-gelb"
    assert variant_for("picpak") == "picpak-rot"
    assert variant_for("r1-240x282", "gelb") == "r1"
    assert variant_for("playdate-400x240") == "mono"


def test_variant_from_env(monkeypatch):
    monkeypatch.setenv("PDC_PICPAK_THEME", "gelb")
    assert variant_for("picpak-400x300") == "picpak-gelb"


@pytest.mark.parametrize("prof,variant,colours", [
    ("picpak-400x300", "picpak-rot", {(0, 0, 0), (255, 255, 255), (255, 0, 0), (255, 255, 0)}),
    ("picpak-400x300", "picpak-gelb", {(0, 0, 0), (255, 255, 255), (255, 255, 0)}),
    ("r1-240x282", "r1", {(0, 0, 0), (255, 79, 0)}),
    ("playdate-400x240", "mono", {(0, 0, 0), (255, 255, 255)}),
])
def test_to_png(prof, variant, colours):
    from PIL import Image
    png = to_png(render(card("heute"), prof, stamp="Stand 13:00"), variant)
    img = Image.open(io.BytesIO(png)).convert("RGB")
    assert img.size == PROFILES[prof].screen
    assert {c for _, c in img.getcolors(10)} == colours
    ox, oy = PROFILES[prof].offset
    if ox or oy:   # Rand = Papier
        assert img.getpixel((0, 0)) == ((255, 79, 0) if variant == "r1" else (255, 255, 255))


def test_png_of_window_and_idle():
    from PIL import Image
    for c in (card("frage"), None):
        img = Image.open(io.BytesIO(to_png(render(c, "playdate-400x240"))))
        assert img.size == (400, 240)


def test_contract_names_only_from_pocket_json():
    src = "".join(p.read_text(encoding="utf-8") for p in (SERVER / "tileraster").glob("*.py"))
    for name in ("pocket-table", "0x100 +", "0x280"):
        assert name not in src.replace("pocket-table-8-16.png", "")


def test_exports():
    assert set(tileraster.__all__) >= {"render", "to_wire", "to_png", "ansicht", "variant_for", "PROFILES"}


# ---------- Spec 050: Even Realities G1 ----------

G1 = "g1-576x136"


def rows_of(r):
    return dump(r).split("\n\n")[0].splitlines()


def test_g1_profile():
    p = PROFILES[G1]
    assert p.screen == (576, 136) and p.size == (72, 8) and p.offset == (0, 4)
    assert p.offset[1] * 2 + p.size[1] * 16 == p.screen[1] and p.size[0] * 8 == p.screen[0]
    assert p.window == (72, 8, 0, 0) and p.variant == "mono" and p.colors == 2 and p.interactive and p.back
    assert variant_for(G1) == "mono"
    assert to_wire(render(card("heute"), "g1")) == to_wire(render(card("heute"), G1))   # Alias


def test_g1_day_card_two_pages():
    r = render(card("heute"), G1)
    assert (r.w, r.h) == (72, 16) and r.st == [15, 0, 71]
    rows = rows_of(r)
    assert "MI 02 DEZ" in rows[0] and "ARBEIT" in rows[0] and "Umzug gut planen" in rows[0]
    assert rows[1].startswith("¤¤·Tageskarte mit Gerade dran bauen") and "GERADE DRAN" not in "".join(rows)
    assert [rows[y][1:6] for y in (2, 3, 4, 9, 10)] == ["09:30", "11:00", "13:00", "16:30", "Fr 1…"]
    assert rows[8].startswith("·M30·D01")
    # To-dos: drei auf Seite 1, der Rest auf Seite 2, jedes ein Fokusziel über die volle Breite
    assert [(f["y"], f["a"]["item"]) for f in r.f] == [(5, "t1"), (6, "t2"), (7, "t3"), (12, "t4"), (13, "t5"),
                                                      (14, "t6")]
    assert all(f["x"] == 0 and f["w"] == 72 for f in r.f)
    # nur die Uhrzeit des nächsten Termins ist markiert, nicht die ganze Zeile (Brille blendet sonst)
    assert {r.get(x, 2) >> 12 for x in range(0, 6)} == {1} and {r.get(x, 2) >> 12 for x in range(7, 72)} == {0}
    assert len(json.dumps(to_wire(r), separators=(",", ":"))) < 8192


def test_g1_overflow_and_empty():
    c = card("heute")
    c["day"]["events"] = [{"s": f"Termin {i}", "time": "10:00"} for i in range(8)]
    c["day"]["now"] = ""
    r = render(c, G1)
    rows = rows_of(r)
    assert rows[1] == "░" * 72                                   # ohne Satz: Schraffur als Trenner
    assert rows[15].endswith("+2 weitere") and r.st == [15, 0, 61]
    leer = render(card("heute-leer"), G1)
    assert "Keine Termine mehr" in rows_of(leer)[2]


def test_g1_closing_view():
    rows = rows_of(render(card("abschluss"), G1))
    assert "ERLEDIGT" in rows[3] and "VERSCHOBEN" in rows[9] and not any("TO-DO" in x for x in rows)


def test_g1_window_full_width_and_back():
    w = to_wire(render(card("frage"), G1))
    assert w["w"] == 72 and w["h"] > 8 and w["fix"] == [2, 2]
    assert w["f"][-1] == {"y": w["f"][-1]["y"], "x": 1, "w": 70, "close": True}


def test_g1_png_one_page_or_full():
    from PIL import Image
    r = render(card("heute"), G1)
    one = Image.open(io.BytesIO(to_png(r)))
    full = Image.open(io.BytesIO(to_png(r, full=True)))
    assert one.size == (576, 136) and full.size == (576, 4 + 16 * 16 + 4)
    assert {c for _, c in full.convert("RGB").getcolors(4)} == {(0, 0, 0), (255, 255, 255)}
    # Bildschirmgröße bleibt Standard, auch für andere Profile ändert `full` nichts, solange das Raster passt
    assert Image.open(io.BytesIO(to_png(render(card("heute"), "playdate-400x240"), full=True))).size == (400, 240)


@pytest.mark.parametrize("prof", ["playdate-400x240", "r1-240x282", "g1-576x136"])
def test_quittung_okay_first_close_without_back_row(prof):
    """Spec 052: „Okay“ ist das erste Fokusziel (close), danach die Auswahlen; keine Zeile „Zurück“."""
    r = render(card("quittung"), prof)
    assert r.f[0].get("close") is True and "a" not in r.f[0]
    assert [f["a"]["value"] for f in r.f[1:]] == ["eingang:dringend", "eingang:zurueckziehen"]
    assert "Zurück\n" not in dump(r) and "← Zurück" not in dump(r)
