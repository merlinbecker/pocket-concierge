#!/usr/bin/env python3
"""Ergänzt das Tileset `std` um die Tiles der Tageskarte (Spec 013).

    python3 tools/tilemap/day_tiles.py            # assets/tilemap erweitern
    python3 tools/tilemap/day_tiles.py --force    # bemalte Zielzellen überschreiben

Neu (Zellen ab 1, 8 je Zeile, Bild danach 8×12 Zellen):
  14–17  Tagesphasen morgen, mittag, abend, nacht (16×16)
  18     Schraffur (oberste 4 Zeilen, nahtlos kachelbar)
  19–22  Schrägkante des Datumsblocks, von oben nach unten (Meta-Tile 1×4)
  23     Abschnitt GERADE DRAN (Sprechblase, Spec 032)
  25 …   große Ziffern 0–9 aus der fetten Schrift, dreifach vergrößert (24×48),
         je Meta-Tile 2×3 Zellen; linke obere Zelle = 25 + 24·(d // 4) + 2·(d % 4)

Zellen 1–13 bleiben unverändert. Die PNG ist die Quelle der Wahrheit: Ist eine Zielzelle
schon bemalt und weicht ab, bricht das Skript ohne --force ab. Nur Standardbibliothek.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngio  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CELL, COLUMNS, ROWS = 16, 8, 12
BASE_CELLS = 13          # Zellen 1–13 aus Spec 010
SCALE = 3                # Ziffern: Schrift 8×16 → 24×48
SLANT_HEIGHT = 60        # Datumsblock y 0–59

# Tagesphasen aus dem Entwurf der Tageskarte; „#“ = Pixel gesetzt
PHASES = {
    "phase-morning": ("Tagesphase morgen (Sonnenaufgang)", """
................
................
................
.......#........
...#...#...#....
....#.....#.....
.......#........
.....#####......
....#######.....
...#########....
..###########...
################
................
..#..#..#..#..#.
................
................"""),
    "phase-noon": ("Tagesphase mittag (Sonne)", """
.......#........
...#...#...#....
....#.....#.....
.......#........
.....#####......
....#######.....
.##.#######.##..
....#######.....
.....#####......
.......#........
....#.....#.....
...#...#...#....
.......#........
................
................
................"""),
    "phase-evening": ("Tagesphase abend (Sonnenuntergang)", """
................
................
................
................
................
.....#####......
...#########....
..###########...
.#############..
################
................
.#.#.#.#.#.#.#.#
................
..#.#.#.#.#.#.#.
................
................"""),
    "phase-night": ("Tagesphase nacht (Mond)", """
................
......####......
....##..........
...##.......#...
..##............
..##.......###..
.###........#...
.###............
.###............
.####...........
..####......#...
..######....##..
...##########...
....########....
......####......
................"""),
}


# Abschnitts-Icon GERADE DRAN (Spec 032): Sprechblase mit drei Punkten, Umriss wie Uhr und Häkchen
NOW = """
................
..############..
.#............#.
#..............#
#..............#
#..............#
#..##..##..##..#
#..##..##..##..#
#..............#
#..............#
.#............#.
..###..#######..
....#.#.........
....##..........
....#...........
................"""


def bitmap(text: str) -> list[list[bool]]:
    rows = [r.strip() for r in text.strip().splitlines()]
    return [[c == "#" for c in r.ljust(CELL, ".")[:CELL]] for r in rows]


def empty() -> list[list[bool]]:
    return [[False] * CELL for _ in range(CELL)]


def hatch() -> list[list[bool]]:
    """Diagonale Schraffur wie im Entwurf ((x + y) % 4 == 0), nur die oberen 4 Zeilen."""
    return [[y < 4 and (x + y) % 4 == 0 for x in range(CELL)] for y in range(CELL)]


def slant(k: int) -> list[list[bool]]:
    """Teil k (0–3) der Schrägkante bei x 96–111: gesetzt für x < 112 - (y >> 2), y < 60."""
    out = empty()
    for r in range(CELL):
        y = k * CELL + r
        if y >= SLANT_HEIGHT:
            continue
        for x in range(CELL):
            out[r][x] = x < CELL - (y >> 2)
    return out


def digit_cell(d: int) -> int:
    """Linke obere Zelle (ab 1) der großen Ziffer d."""
    return 25 + 24 * (d // 4) + 2 * (d % 4)


def digit_parts(glyph: list[list[bool]]) -> list[list[list[bool]]]:
    """Glyph 8×16 ×3 → 32×48 (links bündig) → 6 Zellen in der Reihenfolge oben links … unten rechts."""
    w, h = 2 * CELL, 3 * CELL
    big = [[False] * w for _ in range(h)]
    for y, row in enumerate(glyph):
        for x, on in enumerate(row):
            if on:
                for dy in range(SCALE):
                    for dx in range(SCALE):
                        big[y * SCALE + dy][x * SCALE + dx] = True
    return [[r[cx * CELL:(cx + 1) * CELL] for r in big[cy * CELL:(cy + 1) * CELL]]
            for cy in range(3) for cx in range(2)]


def bold_digits(fonts: Path) -> dict[int, list[list[bool]]]:
    table = pngio.load_table(fonts / "pocket-8x16-bold-table-8-16.png")
    font = pngio.parse_fnt((fonts / "pocket-8x16-bold.fnt").read_text(encoding="utf-8"))
    index = {ch: i for i, (ch, _w) in enumerate(font.glyphs)}
    return {d: table.cell(index[str(d)]) for d in range(10)}


def new_cells(fonts: Path) -> dict[int, tuple[str, str, list[list[bool]]]]:
    """Zelle (ab 1) → (Name, Bedeutung, Bitmap)."""
    cells = {}
    for n, (name, (meaning, art)) in enumerate(PHASES.items(), start=14):
        cells[n] = (name, meaning, bitmap(art))
    cells[18] = ("hatch", "Schraffur, oberste 4 Zeilen, nahtlos kachelbar", hatch())
    for k in range(4):
        cells[19 + k] = (f"slant-{k + 1}", f"Schrägkante Datumsblock, Teil {k + 1} von 4 (oben nach unten)", slant(k))
    cells[23] = ("now", "Abschnitt GERADE DRAN (Sprechblase)", bitmap(NOW))
    for d, glyph in bold_digits(fonts).items():
        base = digit_cell(d)
        for i, part in enumerate(digit_parts(glyph)):
            cy, cx = divmod(i, 2)
            cells[base + cy * COLUMNS + cx] = (f"digit-{d}", f"große Ziffer {d}", part)
    return cells


def meta() -> list[dict]:
    out = [{"name": "slant", "meaning": "Schrägkante des Datumsblocks (1×4), bei x 96, y 0",
            "cells": [[19], [20], [21], [22]]}]
    for d in range(10):
        n = digit_cell(d)
        out.append({"name": f"digit-{d}", "meaning": f"große Ziffer {d}, Glyph 24×48 links in 32×48",
                    "cells": [[n, n + 1], [n + 8, n + 9], [n + 16, n + 17]]})
    return out


def describe(old: dict) -> dict:
    tiles = [t for t in old.get("tiles", []) if t.get("cell", 0) <= BASE_CELLS]
    tiles += [{"cell": c, "name": n, "meaning": m, "dsl": False}
              for c, n, m in [(14, "phase-morning", "Tagesphase morgen"), (15, "phase-noon", "Tagesphase mittag"),
                              (16, "phase-evening", "Tagesphase abend"), (17, "phase-night", "Tagesphase nacht"),
                              (18, "hatch", "Schraffur (oberste 4 Zeilen)")]
              + [(19 + k, f"slant-{k + 1}", f"Schrägkante Datumsblock {k + 1}/4") for k in range(4)]
              + [(23, "now", "Abschnitt GERADE DRAN (Sprechblase, Spec 032)")]]
    return {
        **{k: v for k, v in old.items() if k not in ("rows", "tiles", "meta", "note")},
        "rows": ROWS,
        "note": "Zelle n ab 1, links nach rechts, oben nach unten (Playdate imagetable:getImage(n)). "
                "Zellen 1–8 = Tiles der Karten-DSL, ab 9 nur für den Renderer. Meta-Tiles (meta) sind "
                "Gruppen von Zellen, die zusammen gezeichnet werden; cells = Zeilen von Zellnummern. "
                "Tiles der Tageskarte: Spec 013 (Zelle 23: Spec 032), erzeugt mit tools/tilemap/day_tiles.py.",
        "tiles": tiles,
        "meta": meta(),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tiles der Tageskarte ins Tileset std eintragen")
    ap.add_argument("--dir", default=str(ROOT / "assets" / "tilemap"))
    ap.add_argument("--fonts", default=str(ROOT / "assets" / "fonts"))
    ap.add_argument("--force", action="store_true", help="bemalte Zielzellen überschreiben")
    a = ap.parse_args(argv)
    folder = Path(a.dir)
    png, js = folder / "std-table-16-16.png", folder / "std.json"
    table = pngio.load_table(png)
    if table.columns != COLUMNS:
        print(f"{png.name}: {table.columns} Spalten, erwartet {COLUMNS}", file=sys.stderr)
        return 1
    cells = [table.cell(i) if i < table.count else empty() for i in range(COLUMNS * ROWS)]
    targets = new_cells(Path(a.fonts))
    clash = [n for n, (_name, _m, bmp) in targets.items()
             if n <= table.count and not table.empty(n - 1) and table.cell(n - 1) != bmp]
    if clash and not a.force:
        print(f"Zellen {', '.join(map(str, clash))} sind schon anders bemalt; die PNG ist die Quelle der "
              "Wahrheit. Überschreiben nur mit --force.", file=sys.stderr)
        return 1
    for n, (_name, _m, bmp) in targets.items():
        cells[n - 1] = bmp
    png.write_bytes(pngio.table_png(cells, CELL, CELL, COLUMNS, ROWS))
    old = json.loads(js.read_text(encoding="utf-8")) if js.exists() else {"name": "std", "image": png.name,
                                                                         "cell": [CELL, CELL], "columns": COLUMNS}
    js.write_text(json.dumps(describe(old), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{png.name}: {COLUMNS}×{ROWS} Zellen, {len(targets)} Zellen der Tageskarte; std.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
