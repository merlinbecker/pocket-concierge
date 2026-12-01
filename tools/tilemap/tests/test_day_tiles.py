"""day_tiles: Tiles der Tageskarte im Tileset std (Spec 013)."""
import json
import shutil

import check
import day_tiles
import pngio
from conftest import ROOT


def setup(tmp_path):
    """Tileset im Stand von Spec 010 (8×2) in ein Arbeitsverzeichnis legen."""
    import build_std
    build_std.main(["--out", str(tmp_path)])
    return tmp_path


def run(tmp_path, *extra):
    return day_tiles.main(["--dir", str(tmp_path), "--fonts", str(ROOT / "assets" / "fonts"), *extra])


def test_extends_without_touching_old_cells(tmp_path):
    setup(tmp_path)
    before = pngio.load_table(tmp_path / "std-table-16-16.png")
    assert run(tmp_path) == 0
    t = pngio.load_table(tmp_path / "std-table-16-16.png")
    assert (t.columns, t.rows) == (8, 12)
    for i in range(13):
        assert t.cell(i) == before.cell(i), i + 1
    for n in (14, 15, 16, 17, 18, 19, 20, 21, 22, 23):
        assert not t.empty(n - 1), n
    assert t.cell(22) == day_tiles.bitmap(day_tiles.NOW)   # 23: GERADE DRAN (Spec 032)
    assert t.empty(23)                          # 24 frei
    assert t.empty(76) and t.empty(95)          # 77, 96 frei


def test_cells_have_expected_shapes(tmp_path):
    setup(tmp_path)
    run(tmp_path)
    t = pngio.load_table(tmp_path / "std-table-16-16.png")
    hatch = t.cell(17)
    assert all(not any(r) for r in hatch[4:]) and all(any(r) for r in hatch[:4])
    top = t.cell(18)
    assert all(top[0]) and sum(top[15]) == 16 - 3     # y 15 → Breite 16 - (15 >> 2)
    last = t.cell(21)
    assert sum(last[11]) == 16 - 14 and not any(last[12])  # y 59 letzte Zeile, ab y 60 leer
    assert day_tiles.digit_cell(0) == 25 and day_tiles.digit_cell(9) == 75 and day_tiles.digit_cell(4) == 49


def test_digit_is_bold_font_times_three(tmp_path):
    setup(tmp_path)
    run(tmp_path)
    t = pngio.load_table(tmp_path / "std-table-16-16.png")
    glyph = day_tiles.bold_digits(ROOT / "assets" / "fonts")[3]
    n = day_tiles.digit_cell(3)
    rows = [t.cell(n - 1 + cy * 8)[r] + t.cell(n + cy * 8)[r] for cy in range(3) for r in range(16)]
    for y in range(48):
        for x in range(24):
            assert rows[y][x] == glyph[y // 3][x // 3], (x, y)
        assert not any(rows[y][24:])


def test_json_and_check(tmp_path):
    setup(tmp_path)
    run(tmp_path)
    meta = json.loads((tmp_path / "std.json").read_text(encoding="utf-8"))
    assert meta["rows"] == 12
    names = {t["name"]: t["cell"] for t in meta["tiles"]}
    assert names["box-open"] == 10 and names["phase-morning"] == 14 and names["phase-night"] == 17
    assert names["hatch"] == 18 and names["slant-4"] == 22
    m = {x["name"]: x["cells"] for x in meta["meta"]}
    assert m["digit-0"] == [[25, 26], [33, 34], [41, 42]] and m["slant"] == [[19], [20], [21], [22]]
    errors, _ = check.check(tmp_path / "std-table-16-16.png")
    assert errors == []


def test_idempotent_and_protects_drawings(tmp_path, capsys):
    setup(tmp_path)
    assert run(tmp_path) == 0
    p = tmp_path / "std-table-16-16.png"
    first = p.read_bytes()
    assert run(tmp_path) == 0 and p.read_bytes() == first
    t = pngio.load_table(p)
    cells = [t.cell(i) for i in range(t.count)]
    cells[13] = [[True] * 16 for _ in range(16)]     # Zelle 14 selbst bemalt
    p.write_bytes(pngio.table_png(cells, 16, 16, 8, 12))
    assert run(tmp_path) == 1
    assert "--force" in capsys.readouterr().err
    assert run(tmp_path, "--force") == 0 and p.read_bytes() == first


def test_check_reports_bad_meta(tmp_path):
    setup(tmp_path)
    run(tmp_path)
    js = tmp_path / "std.json"
    meta = json.loads(js.read_text(encoding="utf-8"))
    meta["meta"].append({"name": "kaputt", "cells": [[1, 2], [500]]})
    js.write_text(json.dumps(meta), encoding="utf-8")
    errors, _ = check.check(tmp_path / "std-table-16-16.png")
    assert any("unterschiedlicher Länge" in e for e in errors) and any("Zelle 500" in e for e in errors)


def test_repo_tileset_is_current(tmp_path):
    """assets/tilemap entspricht dem Werkzeug (bis jemand im Pixel-Editor malt)."""
    shutil.copy(ROOT / "assets" / "tilemap" / "std-table-16-16.png", tmp_path)
    shutil.copy(ROOT / "assets" / "tilemap" / "std.json", tmp_path)
    assert run(tmp_path) == 0
    assert (tmp_path / "std-table-16-16.png").read_bytes() == (ROOT / "assets" / "tilemap" / "std-table-16-16.png").read_bytes()
