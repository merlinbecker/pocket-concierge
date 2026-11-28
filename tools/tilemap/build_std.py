#!/usr/bin/env python3
"""Erzeugt das Tileset `std` (assets/tilemap/std-table-16-16.png und std.json) EINMAL
aus den ASCII-Bitmaps, die bis Spec 010 in server/web/render.js standen.

Danach ist die PNG die Quelle der Wahrheit: Icons werden im Pixel-Editor geändert,
nicht hier. Deshalb überschreibt das Skript eine vorhandene PNG nur mit --force.
Nur Standardbibliothek.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngio  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CELL, COLUMNS, ROWS = 16, 8, 2

# Wörtlich aus server/web/render.js (Stand vor Spec 010); „#“ = Pixel gesetzt.
MOTIFS = {
    1: ["", "", "", ".......##", ".......##", "", "......###", ".......##", ".......##",
        ".......##", ".......##", "......####"],
    2: ["", "", "", "", "...........##", "..........##", ".........##", "........##",
        "...##..##", "....####", ".....##"],
    3: ["", "", "", "", "....##....##", ".....##..##", "......####", "......####",
        ".....##..##", "....##....##"],
    4: ["", "", "", ".....######", "....#......#", "...#...##...#", "...#...##...#", "...#...####.#",
        "...#........#", "...#........#", "....#......#", ".....######"],
    5: ["", "", "", "....######", "....#....##", "....#....#.#", "....#....####", "....#.......#",
        "....#.####.#", "....#.......#", "....#.####.#", "....#.......#", "....#########"],
    6: ["", "", "....##......##", "...#..#....#..#", "....##......##", ".....#.......#",
        ".....#......#", ".....#.....#", ".....#...##", ".....#.##", "....###", "...#..#", "....##"],
    7: ["", "", "", ".....######", "....#..##..#", "...#..#..#..#", "...#..#..#..#", "...##########",
        "...#..#..#..#", "...#..#..#..#", "....#..##..#", ".....######"],
    8: ["", "", "", "......####", ".....##..##", ".........##", "........##", ".......##",
        ".......##", "", ".......##", ".......##"],
}
FRAME = [
    "..############", ".#............#", "#..............#", "#..............#", "#..............#",
    "#..............#", "#..............#", "#..............#", "#..............#", "#..............#",
    "#..............#", "#..............#", "#..............#", "#..............#", ".#............#",
    "..############"]
BOX = [
    "", "", "..############", "..#..........#", "..#..........#", "..#..........#", "..#..........#",
    "..#..........#", "..#..........#", "..#..........#", "..#..........#", "..#..........#",
    "..#..........#", "..############"]
BOX_FILL = ["", "", ""] + ["...##########"] * 10
CHECK = [
    "", "", "", "", "", "...........#", "..........##", ".........##", "....#...##",
    "....##.##", ".....###", "......#"]

TILES = [
    (1, "info", "Info", True), (2, "check", "Häkchen", True), (3, "error", "Fehler", True),
    (4, "clock", "Uhr / läuft", True), (5, "file", "Datei", True), (6, "git", "Git", True),
    (7, "web", "Globus / Web", True), (8, "question", "Frage", True),
    (9, "frame", "leerer Icon-Rahmen, Vorlage für neue Icons", False),
    (10, "box-open", "Kästchen offen (checklist)", False),
    (11, "box-done", "Kästchen erledigt: gefüllt, Haken ausgespart", False),
    (12, "box-pending", "Kästchen vorgemerkt: offen mit Haken", False),
    (13, "checkmark", "Haken allein", False),
]


def grid(rows: list[str]) -> list[list[bool]]:
    rows = [r.ljust(CELL, ".") for r in rows] + ["." * CELL] * CELL
    return [[c == "#" for c in r[:CELL]] for r in rows[:CELL]]


def union(*layers):
    return [[any(l[y][x] for l in layers) for x in range(CELL)] for y in range(CELL)]


def minus(a, b):
    return [[a[y][x] and not b[y][x] for x in range(CELL)] for y in range(CELL)]


def cells() -> list[list[list[bool]]]:
    """Zellen 1–13 (Liste ab Index 0) genau so, wie render.js sie bisher zusammensetzte."""
    frame, box, fill, check = grid(FRAME), grid(BOX), grid(BOX_FILL), grid(CHECK)
    out = [union(frame, grid(MOTIFS[n])) for n in range(1, 9)]
    out += [frame, box, minus(union(box, fill), check), union(box, check), check]
    return out


def describe() -> dict:
    return {
        "name": "std",
        "image": "std-table-16-16.png",
        "cell": [CELL, CELL],
        "columns": COLUMNS,
        "rows": ROWS,
        "note": "Zelle n ab 1, links nach rechts, oben nach unten (Playdate imagetable:getImage(n)). "
                "Zellen 1–8 = Tiles der Karten-DSL, ab 9 nur für den Renderer.",
        "tiles": [{"cell": c, "name": n, "meaning": m, "dsl": d} for c, n, m, d in TILES],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tileset std einmalig aus den alten ASCII-Bitmaps erzeugen")
    ap.add_argument("--out", default=str(ROOT / "assets" / "tilemap"))
    ap.add_argument("--force", action="store_true", help="vorhandene PNG überschreiben (Zeichnungen gehen verloren)")
    a = ap.parse_args(argv)
    out = Path(a.out)
    png = out / "std-table-16-16.png"
    if png.exists() and not a.force:
        print(f"{png} gibt es schon; die PNG ist die Quelle der Wahrheit. Überschreiben nur mit --force.",
              file=sys.stderr)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    png.write_bytes(pngio.table_png(cells(), CELL, CELL, COLUMNS, ROWS))
    (out / "std.json").write_text(json.dumps(describe(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{png.name}: {len(TILES)} Tiles, {COLUMNS * ROWS} Zellen; std.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
