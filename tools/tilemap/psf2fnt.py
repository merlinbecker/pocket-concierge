#!/usr/bin/env python3
"""Wandelt eine PSF-Konsolenschrift (PSF1 oder PSF2) in eine Playdate-Schrift um.

Ergebnis: NAME.fnt (Zeichen und Breiten) und NAME-table-<w>-<h>.png (Glyphen als
1-Bit-Bildtabelle). Beispiel (Startschrift, Spec 010):

    python3 tools/tilemap/psf2fnt.py /usr/share/consolefonts/Uni2-Terminus16.psf.gz \\
        --name pocket-8x16 --out assets/fonts

Nur Standardbibliothek.
"""
from __future__ import annotations

import argparse
import gzip
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngio  # noqa: E402

PSF1_MAGIC = b"\x36\x04"
PSF2_MAGIC = b"\x72\xb5\x4a\x86"

# Zeichenumfang laut Spec 010 FR-006, in dieser Reihenfolge in der Tabelle
DEFAULT_CHARS = ("".join(chr(c) for c in range(32, 127))
                 + "ÄÖÜäöüß€°„“”‚‘’–—…•·←↑→↓✓�")

# Selbst gezeichnete Glyphen für Zeichen, die in der Quelle fehlen (8×16, „#“ = gesetzt).
BUILTIN_8x16 = {
    "✓": ["", "", "", "", "", ".......#", "......##", "......#.", ".....##.", "#...##..",
          "##.##...", ".###....", "..#....."],
}
BUILTIN_8x16_BOLD = {
    "✓": ["", "", "", "", "", "......##", ".....###", ".....##.", "#...###.", "##.###..",
          "#####...", ".###....", "..#....."],
}


class PsfError(ValueError):
    pass


def parse_psf(data: bytes) -> dict:
    """{'width', 'height', 'glyphs': [rows als Liste von bool-Listen], 'map': {codepoint: index}}"""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    if data[:2] == PSF1_MAGIC:
        mode, height = data[2], data[3]
        count = 512 if mode & 0x01 else 256
        width, bpr, size, start = 8, 1, height, 4
        has_table = bool(mode & 0x06)
    elif data[:4] == PSF2_MAGIC:
        _, header, flags, count, size, height, width = struct.unpack("<7I", data[4:32])
        bpr, start = (width + 7) // 8, header
        has_table = bool(flags & 0x01)
        if size != bpr * height:
            raise PsfError(f"PSF2: Glyphgröße {size} passt nicht zu {width}×{height}")
    else:
        raise PsfError("keine PSF1- oder PSF2-Datei")
    end = start + count * size
    if len(data) < end:
        raise PsfError("PSF-Datei ist abgeschnitten")
    glyphs = []
    for g in range(count):
        raw = data[start + g * size:start + (g + 1) * size]
        rows = []
        for y in range(height):
            line = raw[y * bpr:(y + 1) * bpr]
            rows.append([bool(line[x // 8] & (0x80 >> (x % 8))) for x in range(width)])
        glyphs.append(rows)
    cmap: dict[int, int] = {}
    if not has_table:
        cmap = {i: i for i in range(count)}
    elif data[:2] == PSF1_MAGIC:
        table, g, seq = data[end:], 0, False
        for i in range(0, len(table) - 1, 2):
            v = table[i] | table[i + 1] << 8
            if v == 0xFFFF:
                g, seq = g + 1, False
                if g >= count:
                    break
            elif v == 0xFFFE:
                seq = True          # ab hier Zeichenfolgen (kombinierte Zeichen): nicht genutzt
            elif not seq:
                cmap.setdefault(v, g)
    else:
        table, g = data[end:], 0
        for entry in table.split(b"\xff")[:count]:
            single = entry.split(b"\xfe")[0]
            for ch in single.decode("utf-8", "replace"):
                cmap.setdefault(ord(ch), g)
            g += 1
    return {"width": width, "height": height, "glyphs": glyphs, "map": cmap}


def builtin(ch: str, width: int, height: int, bold: bool):
    table = BUILTIN_8x16_BOLD if bold else BUILTIN_8x16
    if (width, height) != (8, 16) or ch not in table:
        return None
    rows = [r.ljust(8, ".") for r in table[ch]] + ["." * 8] * 16
    return [[c == "#" for c in r] for r in rows[:16]]


def convert(data: bytes, chars: str = DEFAULT_CHARS, bold: bool = False):
    """Gibt (cells, glyphs, missing, built, w, h) zurück."""
    psf = parse_psf(data)
    w, h = psf["width"], psf["height"]
    cells, glyphs, missing, built = [], [], [], []
    for ch in dict.fromkeys(chars):   # Reihenfolge behalten, doppelte entfernen
        idx = psf["map"].get(ord(ch))
        if idx is not None:
            cells.append(psf["glyphs"][idx])
        else:
            cell = builtin(ch, w, h, bold)
            if cell is None:
                missing.append(ch)
                continue
            cells.append(cell)
            built.append(ch)
        glyphs.append((ch, w))
    return cells, glyphs, missing, built, w, h


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PSF-Konsolenschrift → Playdate .fnt + Bildtabelle")
    ap.add_argument("source", help="PSF1/PSF2-Datei, auch .gz")
    ap.add_argument("--name", required=True, help="Name der Schrift, z. B. pocket-8x16")
    ap.add_argument("--out", default=".", help="Zielordner")
    ap.add_argument("--columns", type=int, default=16, help="Zellen pro Zeile der Tabelle")
    ap.add_argument("--chars", default=DEFAULT_CHARS, help="Zeichen in dieser Reihenfolge")
    ap.add_argument("--bold", action="store_true", help="fette Varianten der eingebauten Glyphen nehmen")
    ap.add_argument("--ascii-names", action="store_true", help="Nicht-ASCII in der .fnt als U+xxxx schreiben")
    ap.add_argument("--source-name", help="Herkunft für den Kommentar in der .fnt (Standard: Dateiname)")
    a = ap.parse_args(argv)
    try:
        cells, glyphs, missing, built, w, h = convert(Path(a.source).read_bytes(), a.chars,
                                                      a.bold or "bold" in a.name.lower())
    except (OSError, PsfError, EOFError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    png = out / f"{a.name}-table-{w}-{h}.png"
    fnt = out / f"{a.name}.fnt"
    png.write_bytes(pngio.table_png(cells, w, h, a.columns))
    comments = [f"{a.name}: {w}x{h}, erzeugt mit tools/tilemap/psf2fnt.py",
                f"Quelle: {a.source_name or Path(a.source).name}",
                "Lizenz und Herkunft: README.md und LICENSE-OFL.txt in diesem Ordner"]
    if built:
        comments.append("selbst gezeichnet: " + " ".join(built))
    fnt.write_text(pngio.format_fnt(glyphs, 0, comments, a.ascii_names), encoding="utf-8")
    print(f"{fnt.name}: {len(glyphs)} Zeichen, {png.name}")
    if built:
        print("selbst gezeichnet: " + " ".join(built))
    if missing:
        print("fehlt in der Quelle, weggelassen: " + " ".join(f"U+{ord(c):04X}" for c in missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
