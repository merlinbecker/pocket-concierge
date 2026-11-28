"""PNG-Leser und -Schreiber, .fnt-Parser (Spec 010, T002, T017)."""
import pytest
from conftest import ROOT, chunk, make_png

import pngio

B, W, T = (0, 0, 0, 255), (255, 255, 255, 255), (255, 255, 255, 0)


def test_mask_roundtrip_1bit_with_transparency():
    mask = [[(x + y) % 3 == 0 for x in range(11)] for y in range(5)]
    img = pngio.read_png(pngio.mask_png(11, 5, mask))
    assert (img.width, img.height, img.info["bit_depth"], img.info["color_type"]) == (11, 5, 1, 0)
    for y in range(5):
        for x in range(11):
            assert img.at(x, y) == (B if mask[y][x] else T)


def test_gray8_rgb_rgba_palette():
    g = pngio.read_png(make_png(2, 1, [bytes([0, 255])], 8, 0))
    assert g.pixels == [B, W]
    rgb = pngio.read_png(make_png(2, 1, [bytes([0, 0, 0, 255, 255, 255])], 8, 2))
    assert rgb.pixels == [B, W]
    rgba = pngio.read_png(make_png(2, 1, [bytes([0, 0, 0, 255, 9, 9, 9, 0])], 8, 6))
    assert rgba.pixels[0] == B and rgba.pixels[1][3] == 0
    pal = make_png(4, 1, [bytes([0b00011011])], 2, 3,
                   chunk(b"PLTE", bytes([0, 0, 0, 255, 255, 255, 1, 2, 3, 4, 5, 6])) + chunk(b"tRNS", bytes([255, 255, 0])))
    p = pngio.read_png(pal)
    assert p.pixels[0] == B and p.pixels[1] == W and p.pixels[2] == (1, 2, 3, 0) and p.pixels[3] == (4, 5, 6, 255)
    ga16 = pngio.read_png(make_png(1, 1, [bytes([0, 0, 255, 255])], 16, 4))
    assert ga16.pixels == [B]


@pytest.mark.parametrize("ftype", [1, 2, 3, 4])
def test_all_filters(ftype):
    # zwei Zeilen RGB; zweite Zeile mit Filter ftype kodiert und geprüft gegen die Rohwerte
    r0, r1 = bytes([10, 20, 30, 40, 50, 60]), bytes([15, 25, 35, 200, 100, 0])
    bpp = 3

    def enc(cur, prev):
        out = bytearray()
        for i, v in enumerate(cur):
            a = cur[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            pred = {1: a, 2: b, 3: (a + b) >> 1, 4: pngio._paeth(a, b, c)}[ftype]
            out.append((v - pred) & 0xFF)
        return bytes(out)

    import struct
    import zlib
    raw = b"\x00" + r0 + bytes([ftype]) + enc(r1, r0)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    img = pngio.read_png(data)
    assert img.at(0, 1)[:3] == (15, 25, 35) and img.at(1, 1)[:3] == (200, 100, 0)


def test_interlace_rejected_with_clear_message():
    with pytest.raises(pngio.PngError, match="Interlace"):
        pngio.read_png(make_png(1, 1, [bytes([0, 0, 0, 255])], 8, 6, interlace=1))


def test_not_a_png():
    with pytest.raises(pngio.PngError, match="keine PNG"):
        pngio.read_png(b"GIF89a....")


def test_cell_size_and_companion():
    assert pngio.cell_size("x/std-table-16-16.png") == (16, 16)
    assert pngio.cell_size("std.png") is None
    assert pngio.companion("a/pocket-8x16-bold-table-8-16.png", ".fnt").name == "pocket-8x16-bold.fnt"


def test_parse_fnt():
    f = pngio.parse_fnt("-- Kommentar\n\ntracking = 2\nspace\t4\n-\t3\nU+00E4  7\n€ 8\nTo\t-2\nbU+20 -1\ndatalen=5\nkaputt\n")
    assert f.tracking == 2
    assert f.glyphs == [(" ", 4), ("-", 3), ("ä", 7), ("€", 8)]
    assert f.kerning == [("To", -2), ("b ", -1)]
    assert len(f.errors) == 1


def test_fnt_roundtrip():
    glyphs = [(" ", 8), ("a", 8), ("✓", 8), ("�", 8)]
    text = pngio.format_fnt(glyphs, 0, ["x"])
    assert "space\t8" in text and "U+FFFD\t8" in text
    assert pngio.parse_fnt(text).glyphs == glyphs
    assert "U+2713" in pngio.format_fnt(glyphs, ascii_names=True)


def test_committed_assets_follow_playdate_naming():
    """Playdate: <name>-table-<w>-<h>.png neben <name>.fnt; Tiles 16×16 mit 8 Spalten (T017)."""
    for base in ("pocket-8x16", "pocket-8x16-bold"):
        assert (ROOT / "assets/fonts" / f"{base}.fnt").exists()
        assert (ROOT / "assets/fonts" / f"{base}-table-8-16.png").exists()
    t = pngio.load_table(ROOT / "assets/tilemap/std-table-16-16.png")
    assert (t.cw, t.ch, t.columns) == (16, 16, 8)
    assert all(not t.empty(i) for i in range(8))   # Zelle 1–8 = DSL-Tiles
