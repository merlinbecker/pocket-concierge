"""check.py mit guten und kaputten Dateien (Spec 010, T014, SC-004)."""
import shutil

from conftest import ROOT, make_png

import check
import pngio


def font_pair(tmp_path, cells=4, glyphs="ab", name="f"):
    png = tmp_path / f"{name}-table-8-16.png"
    png.write_bytes(pngio.table_png([[[False] * 8 for _ in range(16)]] * cells, 8, 16, cells))
    (tmp_path / f"{name}.fnt").write_text(pngio.format_fnt([(c, 8) for c in glyphs]), encoding="utf-8")
    return png


def test_real_assets_pass(capsys):
    assert check.main([]) == 0
    out = capsys.readouterr().out
    assert "std-table-16-16.png" in out and "pocket-8x16-table-8-16.png" in out


def test_good_font(tmp_path):
    assert check.main([str(font_pair(tmp_path))]) == 0


def test_too_few_cells(tmp_path, capsys):
    assert check.main([str(font_pair(tmp_path, cells=2, glyphs="abc"))]) == 1
    assert "nur 2 Zellen" in capsys.readouterr().out


def test_wrong_size(tmp_path, capsys):
    p = tmp_path / "x-table-16-16.png"
    p.write_bytes(pngio.mask_png(20, 16, [[False] * 20 for _ in range(16)]))
    assert check.main([str(p)]) == 1
    assert "kein Vielfaches der Zelle 16×16" in capsys.readouterr().out


def test_gray_pixels_reported_with_cell(tmp_path, capsys):
    p = tmp_path / "x-table-8-16.png"
    row = bytes([0, 0, 0, 255] * 8 + [128, 128, 128, 255] + [255] * 28)
    p.write_bytes(make_png(16, 16, [row] * 16))
    assert check.main([str(p)]) == 1
    out = capsys.readouterr().out
    assert "16 Pixel sind weder Schwarz" in out and "Zelle 2" in out


def test_rgba_with_transparency_ok(tmp_path):
    p = tmp_path / "x-table-8-16.png"
    row = bytes([0, 0, 0, 255] * 4 + [0, 0, 0, 0] * 4)
    p.write_bytes(make_png(8, 16, [row] * 16))
    assert check.main([str(p)]) == 0


def test_interlace_and_bad_name(tmp_path, capsys):
    p = tmp_path / "x-table-8-16.png"
    p.write_bytes(make_png(8, 16, [bytes(32)] * 16, interlace=1))
    q = tmp_path / "ohne-raster.png"
    shutil.copy(p, q)
    assert check.main([str(p), str(q)]) == 1
    out = capsys.readouterr().out
    assert "Interlace" in out and "-table-<breite>-<höhe>.png" in out


def test_tileset_json_mismatch(tmp_path, capsys):
    shutil.copy(ROOT / "assets/tilemap/std-table-16-16.png", tmp_path / "std-table-16-16.png")
    (tmp_path / "std.json").write_text('{"image": "std-table-16-16.png", "cell": [16,16], "columns": 8,'
                                       ' "tiles": [{"cell": 400, "name": "zu-weit"}]}', encoding="utf-8")
    assert check.main([str(tmp_path / "std-table-16-16.png")]) == 1
    assert "zu-weit" in capsys.readouterr().out
