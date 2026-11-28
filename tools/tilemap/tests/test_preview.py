"""preview.py erzeugt eine lesbare, vergrößerte Übersicht (Spec 010, T014)."""
from conftest import ROOT

import pngio
import preview


def test_tiles_preview(tmp_path):
    out = tmp_path / "t.png"
    assert preview.main([str(ROOT / "assets/tilemap/std-table-16-16.png"), "-o", str(out), "--scale", "4"]) == 0
    img = pngio.read_png(out)
    assert img.width >= 8 * 64 and img.height >= 2 * 64
    assert pngio.BLACK in {pngio.classify(p) for p in img.pixels}


def test_font_preview_has_two_label_lines(tmp_path):
    out = tmp_path / "f.png"
    assert preview.main([str(ROOT / "assets/fonts/pocket-8x16-table-8-16.png"), "-o", str(out), "--scale", "2"]) == 0
    img = pngio.read_png(out)
    # 8 Zeilen à (16×2 Glyph + 2×16+2 Beschriftung + 1 Raster) + 1
    assert img.height == 8 * (32 + 34 + 1) + 1


def test_bad_input(tmp_path):
    p = tmp_path / "x-table-8-16.png"
    p.write_bytes(b"kaputt")
    assert preview.main([str(p), "-o", str(tmp_path / "o.png")]) == 1
