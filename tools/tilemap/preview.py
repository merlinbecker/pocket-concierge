#!/usr/bin/env python3
"""Vergrößerte Übersicht einer Bildtabelle (Tiles oder Schrift) mit Raster und Zellnummern.

    python3 tools/tilemap/preview.py assets/tilemap/std-table-16-16.png -o tiles.png
    python3 tools/tilemap/preview.py assets/fonts/pocket-8x16-table-8-16.png -o schrift.png

Die Nummern sind die Playdate-Zellnummern (ab 1) und in der eigenen Pixelschrift gesetzt.
Bei Schriften steht unter der Nummer das Zeichen. Nur Standardbibliothek.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngio  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LABEL_FONT = ROOT / "assets" / "fonts" / "pocket-8x16"

INK = (0, 0, 0)
PAPER = (255, 255, 255)
GRID = (150, 170, 200)
EMPTY = (244, 244, 244)
TEXT = (40, 60, 120)


class LabelFont:
    def __init__(self, base: Path):
        font = pngio.parse_fnt(base.with_suffix(".fnt").read_text(encoding="utf-8"))
        self.table = pngio.load_table(base.with_name(base.name + "-table-8-16.png"))
        self.index = {ch: i for i, (ch, _) in enumerate(font.glyphs)}
        self.width = {ch: w for ch, w in font.glyphs}
        self.tracking = font.tracking

    def measure(self, s: str) -> int:
        return sum(self.width.get(c, self.width.get("?", 8)) + self.tracking for c in s)

    def draw(self, canvas, x: int, y: int, s: str, color):
        for c in s:
            i = self.index.get(c, self.index.get("?"))
            if i is not None:
                for yy, row in enumerate(self.table.cell(i)):
                    for xx, v in enumerate(row):
                        if v:
                            canvas.put(x + xx, y + yy, color)
            x += self.width.get(c, 8) + self.tracking


class Canvas:
    def __init__(self, w: int, h: int, color):
        self.w, self.h = w, h
        self.px = [color] * (w * h)

    def put(self, x: int, y: int, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y * self.w + x] = color

    def rect(self, x: int, y: int, w: int, h: int, color):
        for yy in range(max(0, y), min(self.h, y + h)):
            self.px[yy * self.w + max(0, x):yy * self.w + min(self.w, x + w)] = [color] * (min(self.w, x + w) - max(0, x))


def render(png: Path, scale: int = 4, fnt: Path | None = None, label_font: Path = LABEL_FONT) -> bytes:
    table = pngio.load_table(png)
    font_chars = None
    fnt = fnt or pngio.companion(png, ".fnt")
    if fnt and fnt.exists():
        font_chars = [ch for ch, _ in pngio.parse_fnt(fnt.read_text(encoding="utf-8")).glyphs]
    lf = LabelFont(label_font)
    lines = 2 if font_chars else 1
    label_h = 16 * lines + 2
    cw = max(table.cw * scale, lf.measure(str(table.count)) + 4)
    ch = table.ch * scale + label_h
    gap = 1
    W = table.columns * (cw + gap) + gap
    H = table.rows * (ch + gap) + gap
    cv = Canvas(W, H, GRID)
    for i in range(table.count):
        col, row = i % table.columns, i // table.columns
        x0, y0 = gap + col * (cw + gap), gap + row * (ch + gap)
        cv.rect(x0, y0, cw, label_h, PAPER)
        lf.draw(cv, x0 + 2, y0 + 1, str(i + 1), TEXT)
        if font_chars and i < len(font_chars):
            c = font_chars[i]
            lf.draw(cv, x0 + 2, y0 + 17, "sp" if c == " " else c, INK)
        gx, gy = x0 + (cw - table.cw * scale) // 2, y0 + label_h
        unused = font_chars is not None and i >= len(font_chars)
        cv.rect(x0, gy, cw, table.ch * scale, EMPTY if unused or table.empty(i) else PAPER)
        for yy, r in enumerate(table.cell(i)):
            for xx, v in enumerate(r):
                if v:
                    cv.rect(gx + xx * scale, gy + yy * scale, scale, scale, INK)
    return pngio.rgb_png(W, H, cv.px)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Übersicht einer Bildtabelle mit Raster und Nummern")
    ap.add_argument("png", help="…-table-<b>-<h>.png")
    ap.add_argument("-o", "--out", help="Ausgabe (Standard: <name>-preview.png)")
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--fnt", help=".fnt für die Zeichen (Standard: neben der PNG)")
    a = ap.parse_args(argv)
    png = Path(a.png)
    out = Path(a.out) if a.out else Path(png.name.replace(".png", "-preview.png"))
    try:
        data = render(png, max(1, a.scale), Path(a.fnt) if a.fnt else None)
    except (OSError, pngio.PngError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 1
    out.write_bytes(data)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
