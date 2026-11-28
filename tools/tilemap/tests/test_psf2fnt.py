"""psf2fnt mit synthetischen PSF1- und PSF2-Dateien (Spec 010, T004)."""
import gzip
import struct

import pngio
import psf2fnt


def glyph(n, height=16, bpr=1):
    """Glyph n: Zeile 0 trägt n als Bitmuster, Rest leer."""
    return bytes([n & 0xFF] + [0] * (bpr * height - 1))


def psf1(table):
    head = bytes([0x36, 0x04, 0x02, 16])     # 256 Glyphen, mit Unicode-Tabelle
    body = b"".join(glyph(i) for i in range(256))
    uni = b""
    for i in range(256):
        for cp in table.get(i, []):
            uni += struct.pack("<H", cp)
        if i == 66:
            uni += struct.pack("<HH", 0xFFFE, 0x41) + struct.pack("<H", 0x308)   # Folge: wird ignoriert
        uni += b"\xff\xff"
    return head + body + uni


def psf2(table, width=8):
    bpr = (width + 7) // 8
    n = 4
    head = b"\x72\xb5\x4a\x86" + struct.pack("<7I", 0, 32, 1, n, bpr * 16, 16, width)
    body = b"".join(glyph(i + 1, 16, bpr) for i in range(n))
    uni = b"".join("".join(table.get(i, "")).encode() + b"\xff" for i in range(n))
    return head + body + uni


def test_psf1_unicode_table():
    data = psf1({65: [0x41], 66: [0x42, 0xC4], 7: [0x2022]})
    psf = psf2fnt.parse_psf(gzip.compress(data))
    assert (psf["width"], psf["height"], len(psf["glyphs"])) == (8, 16, 256)
    assert psf["map"][0x41] == 65 and psf["map"][0xC4] == 66 and psf["map"][0x2022] == 7
    assert 0x308 not in psf["map"]
    cells, glyphs, missing, built, w, h = psf2fnt.convert(data, "AÄ•B✓x")
    assert [c for c, _ in glyphs] == list("AÄ•B✓")
    assert missing == ["x"] and built == ["✓"]
    assert cells[1][0] == [bool(66 & (0x80 >> i)) for i in range(8)]


def test_psf2_utf8_table_and_wide_glyphs():
    data = psf2({0: "a", 1: "bé", 3: "€"}, width=10)
    psf = psf2fnt.parse_psf(data)
    assert (psf["width"], psf["height"]) == (10, 16)
    assert psf["map"] == {ord("a"): 0, ord("b"): 1, ord("é"): 1, ord("€"): 3}
    cells, glyphs, missing, built, w, h = psf2fnt.convert(data, "é€✓")
    assert (w, h) == (10, 16) and missing == ["✓"]     # eingebaut gibt es nur für 8×16
    assert cells[1][0][:8] == [bool(4 & (0x80 >> i)) for i in range(8)]


def test_bad_file():
    import pytest
    with pytest.raises(psf2fnt.PsfError):
        psf2fnt.parse_psf(b"nope")
    with pytest.raises(psf2fnt.PsfError, match="abgeschnitten"):
        psf2fnt.parse_psf(psf1({})[:100])


def test_cli_writes_fnt_and_table(tmp_path):
    src = tmp_path / "x.psf"
    src.write_bytes(psf1({i: [i] for i in range(32, 127)}))
    assert psf2fnt.main([str(src), "--name", "demo-8x16", "--out", str(tmp_path)]) == 0
    font = pngio.parse_fnt((tmp_path / "demo-8x16.fnt").read_text(encoding="utf-8"))
    table = pngio.load_table(tmp_path / "demo-8x16-table-8-16.png")
    assert font.glyphs[0] == (" ", 8) and font.tracking == 0
    assert table.columns == 16 and table.count >= len(font.glyphs)
    i = [c for c, _ in font.glyphs].index("A")
    assert table.cell(i)[0] == [bool(65 & (0x80 >> k)) for k in range(8)]
