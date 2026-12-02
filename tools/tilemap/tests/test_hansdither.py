"""Spec 042, Paket A: Import und Ergänzung der HansDither-Tilemap."""
import json
import shutil
import subprocess

import pytest
from conftest import ROOT

import check
import hansdither as hd
import pngio

PROJECT = ROOT / "assets" / "hansdither" / "pocket-tilemap"


def test_pdi_round_trip():
    m = [[(x * 7 + y * 3) % 5 == 0 for x in range(37)] for y in range(9)]
    assert hd.read_pdi(hd.write_pdi(m)) == m


def test_pdi_rejects_garbage():
    with pytest.raises(ValueError):
        hd.read_pdi(b"kein Bild")


def test_cell_id_is_half_tile():
    # Tile p (ab 0) in Frame 1 → Zellen 2p+1 (links), 2p+2 (rechts); zugleich Zeile·50 + Spalte + 1
    p = 3 * 25 + 4
    assert hd.cell_id(2 * 4, 3) == 2 * p + 1
    assert hd.cell_id(2 * 4 + 1, 3) == 2 * p + 2


@pytest.fixture(scope="module")
def imported(tmp_path_factory):
    out = tmp_path_factory.mktemp("pocket")
    meta, warnings = hd.import_project(PROJECT, out, ROOT / "assets" / "fonts")
    return out, meta, warnings


def test_import_matches_repo(imported):
    out, meta, warnings = imported
    assert not warnings
    assert (out / "pocket-table-8-16.png").read_bytes() == (ROOT / "assets/tilemap/pocket-table-8-16.png").read_bytes()
    assert json.loads((out / "pocket.json").read_text()) == json.loads((ROOT / "assets/tilemap/pocket.json").read_text())


def test_required_glyphs_and_fonts(imported):
    out, meta, _ = imported
    table = pngio.load_table(out / "pocket-table-8-16.png")
    assert (table.columns, table.rows) == (50, 15)
    for name, (w, h) in hd.REQUIRED.items():
        rows = meta["glyphs"][name]
        assert len(rows) == h and all(len(r) == w for r in rows), name
        assert not all(table.empty(n - 1) for r in rows for n in r), name
    fnt = pngio.parse_fnt((ROOT / "assets/fonts/pocket-8x16-bold.fnt").read_text(encoding="utf-8"))
    bold = pngio.load_table(ROOT / "assets/fonts/pocket-8x16-bold-table-8-16.png")
    for i, (ch, _) in enumerate(fnt.glyphs):
        assert table.cell(meta["fonts"]["bold"] + i - 1) == bold.cell(i), ch
    assert meta["chars"].index("A") == ord("A") - 32


def test_big_digit_is_cut_from_std(imported):
    out, meta, _ = imported
    table = pngio.load_table(out / "pocket-table-8-16.png")
    std = pngio.load_table(ROOT / "assets/tilemap/std-table-16-16.png")
    c = hd.std_digit_cell(7) - 1
    x, y = (c % std.columns) * 16, (c // std.columns) * 16
    want = hd.crop(std.mask, x, y, 24, 48)
    rows = meta["glyphs"]["digit-7"]
    got = [sum((table.cell(n - 1)[j] for n in rows[r]), []) for r in range(3) for j in range(16)]
    assert got == want


def test_export_from_v1_is_deterministic(tmp_path):
    # Version 1 aus der Git-Geschichte nachbauen ist zu aufwendig; Export einer v1-Kopie aus dem v2-Stand:
    frames, tiles = hd.load(PROJECT)
    frame1 = hd.compose(tiles, hd.positions(frames, 0))
    v1 = hd.blank()
    hd.paste(v1, hd.crop(frame1, 0, 0, 13 * 16, 16), 0, 0)          # nur std 1–13
    hd.paste(v1, hd.crop(frame1, 0, 32, 400, 112), 0, 32)            # Schriften normal, fett
    hd.paste(v1, hd.crop(frame1, 0, 144, 400, 48), 0, 160)           # fett invertiert in Zeile 10–12
    others = [hd.slice_frame(hd.compose(tiles, hd.positions(frames, i))) for i in range(1, len(frames["frames"]))]
    out, sheet = hd.build_frames("pocket-tilemap", [hd.slice_frame(v1)] + others)
    src = tmp_path / "v1"
    src.mkdir()
    (src / "sheet.pdi").write_bytes(hd.write_pdi(sheet))
    (src / "frames.json").write_text(json.dumps(out))
    a, b = tmp_path / "a", tmp_path / "b"
    hd.export_v2(src, a, ROOT / "assets/tilemap/std-table-16-16.png")
    hd.export_v2(src, b, ROOT / "assets/tilemap/std-table-16-16.png")
    for f in ("sheet.pdi", "frames.json", "layout.json"):
        assert (a / f).read_bytes() == (b / f).read_bytes()
    fa, ta = hd.load(a)
    assert hd.compose(ta, hd.positions(fa, 0)) == frame1                # v1 + Ergänzung = Stand im Repo
    assert fa["frames"][0]["layers"][0]["positions"][0] != 1
    for i in range(1, len(fa["frames"])):                               # Vorschau-Frames unverändert
        assert hd.compose(ta, hd.positions(fa, i)) == hd.compose(tiles, hd.positions(frames, i))
    assert ta[0] == (False,) * 256 and ta[1] == (True,) * 256           # Tile 1 weiß, 2 schwarz
    with pytest.raises(SystemExit):                                     # Version 2 nicht noch einmal ergänzen
        hd.export_v2(a, tmp_path / "c", ROOT / "assets/tilemap/std-table-16-16.png")


def test_check_reports_missing_glyph(tmp_path):
    shutil.copy(ROOT / "assets/tilemap/pocket-table-8-16.png", tmp_path)
    meta = json.loads((ROOT / "assets/tilemap/pocket.json").read_text())
    del meta["glyphs"]["frame-tl"]
    meta["variants"]["r1"].pop("7")
    (tmp_path / "pocket.json").write_text(json.dumps(meta))
    errors, _ = check.check(tmp_path / "pocket-table-8-16.png")
    assert any("frame-tl" in e for e in errors)
    assert any("r1" in e for e in errors)


def test_cli_import(tmp_path):
    r = subprocess.run(["python3", "-I", str(ROOT / "tools/tilemap/hansdither.py"), "import", "--out", str(tmp_path)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "pocket.json").exists()
