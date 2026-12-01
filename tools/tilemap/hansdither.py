#!/usr/bin/env python3
"""HansDither-Projekt „pocket-tilemap“ ↔ Tilemap `pocket` (Spec 042, Paket A).

    python3 tools/tilemap/hansdither.py import [projekt]          # → assets/tilemap/pocket-table-8-16.png, pocket.json
    python3 tools/tilemap/hansdither.py export <alt> <neu>        # neue Version des Projekts (sheet.pdi, frames.json, layout.json)

Quelle der Wahrheit ist Frame 1 des HansDither-Projekts (16×16-Tiles, Raster 25×15). Eine Zelle der
Tilemap ist ein halbes Tile (8×16): Zell-ID n = 2·p + h + 1 mit p = Zeile·25 + Spalte und h = links/rechts,
also die Nummer im 50×15-Raster ab 1 (Vertrag specs/042-tilemap-raster/contracts/tile-raster.md, § 1).
Was wo in Frame 1 liegt, beschreibt `layout.json` neben dem Export.

Format PDI (wie playdate.datastore.writeImage): "Playdate IMG", <I Flags (0x80000000 = zlib)>,
<4I Länge, Breite, Höhe, 0>, zlib(<8H Breite, Höhe, Zeilenlänge, …> + Bitebene, 1 = weiß).
Nur Standardbibliothek; nichts wird hochgeladen.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngio  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "assets" / "hansdither" / "pocket-tilemap"
T, GW, GH = 16, 25, 15                 # Tile, Raster von Frame 1
W, H = GW * T, GH * T                  # 400×240
CW, CH = 8, 16                         # Zelle der Tilemap
COLS = W // CW                         # 50 Zellen je Zeile
MAGIC = b"Playdate IMG"

# Pflicht-Glyphs aus dem Vertrag (§ 1): Name → (Breite, Höhe) in Zellen
REQUIRED = {
    **{n: (2, 1) for n in ("info", "check", "error", "clock", "file", "git", "web", "question",
                           "box-open", "box-done", "box-pending", "checkmark", "phase-morning", "phase-noon",
                           "phase-evening", "phase-night", "now", "hatch")},
    "slant": (2, 4),
    **{f"digit-{d}": (3, 3) for d in range(10)},
    **{n: (1, 1) for n in ("rule-top", "rule-mid", "rule-bottom", "dots-1", "dots-2", "dots-3",
                           "frame-tl", "frame-t", "frame-tr", "frame-l", "frame-r", "frame-bl", "frame-b", "frame-br",
                           "bar-left", "bar-right", *[f"bar-{k}" for k in range(9)])},
}
ICONS = ["info", "check", "error", "clock", "file", "git", "web", "question"]

# Stile und Farbvarianten (Vertrag § 5): Stil → [Tinte, Papier]
BLACK, WHITE, RED, YELLOW, ORANGE = "#000000", "#FFFFFF", "#FF0000", "#FFFF00", "#FF4F00"
STYLES = {"0": "normal", "1": "invertiert", "2": "Akzent", "3": "Akzentfläche", "5": "markiert", "7": "heute"}


def _two(ink, paper):
    a, b = [ink, paper], [paper, ink]
    return {"0": a, "1": b, "2": a, "3": b, "5": b, "7": b}


VARIANTS = {
    "mono": _two(BLACK, WHITE),
    "r1": _two(BLACK, ORANGE),
    "picpak-rot": {"0": [BLACK, WHITE], "1": [WHITE, BLACK], "2": [RED, WHITE], "3": [WHITE, RED],
                   "5": [BLACK, YELLOW], "7": [WHITE, RED]},
    "picpak-gelb": {"0": [BLACK, WHITE], "1": [WHITE, BLACK], "2": [BLACK, WHITE], "3": [WHITE, BLACK],
                    "5": [BLACK, YELLOW], "7": [BLACK, YELLOW]},
}

Mask = list[list[bool]]   # [y][x], True = schwarz


# ---------- PDI ----------

def read_pdi(data: bytes) -> Mask:
    if not data.startswith(MAGIC) or len(data) < 16:
        raise ValueError("keine PDI-Datei (Kopf „Playdate IMG“ fehlt)")
    flags = struct.unpack("<I", data[12:16])[0]
    if flags & 0x80000000:
        if len(data) < 32:
            raise ValueError("PDI abgeschnitten")
        body = zlib.decompress(data[32:])
    else:
        body = data[16:]
    w, h, stride = struct.unpack("<3H", body[:6])
    bits = body[16:16 + stride * h]
    if len(bits) < stride * h:
        raise ValueError("PDI: Bitebene zu kurz")
    return [[not (bits[y * stride + (x >> 3)] & (0x80 >> (x & 7))) for x in range(w)] for y in range(h)]


def write_pdi(mask: Mask) -> bytes:
    """Wie HansDither (backend pdi_encoder) und playdate.datastore.writeImage: 1 = weiß, zlib."""
    h, w = len(mask), len(mask[0])
    stride = (w + 31) // 32 * 4
    color = bytearray()
    for row in mask:
        b = bytearray(stride)
        for x, black in enumerate(row):
            if not black:
                b[x >> 3] |= 0x80 >> (x & 7)
        color += b
    cell = struct.pack("<8H", w, h, stride, 0, 0, 0, 0, 0) + bytes(color)
    return MAGIC + struct.pack("<I", 0x80000000) + struct.pack("<4I", len(cell), w, h, 0) + zlib.compress(cell, 9)


# ---------- Projekt ----------

def blank(w: int = W, h: int = H) -> Mask:
    return [[False] * w for _ in range(h)]


def crop(m: Mask, x: int, y: int, w: int, h: int) -> Mask:
    return [row[x:x + w] for row in m[y:y + h]]


def paste(dst: Mask, src: Mask, x: int, y: int) -> None:
    for yy, row in enumerate(src):
        dst[y + yy][x:x + len(row)] = row


def sheet_tiles(sheet: Mask, count: int) -> list[tuple]:
    """Tile k (ab 1) liegt im Sheet bei ((k−1) % 25, (k−1) // 25); fehlende Tiles: weiß (wie HansDither)."""
    out = []
    for k in range(count):
        x, y = (k % GW) * T, (k // GW) * T
        if y + T <= len(sheet) and x + T <= len(sheet[0]):
            out.append(tuple(v for row in crop(sheet, x, y, T, T) for v in row))
        else:
            out.append((k == 1,) * (T * T))
    return out


def load(folder: Path) -> tuple[dict, list[tuple]]:
    """(frames.json, Tiles als Tupel von 256 Bool)."""
    frames = json.loads((folder / "frames.json").read_text(encoding="utf-8"))
    sheet = read_pdi((folder / "sheet.pdi").read_bytes())
    return frames, sheet_tiles(sheet, int(frames["tileCount"]))


def positions(frames: dict, index: int) -> list[int]:
    return frames["frames"][index]["layers"][0]["positions"]


def compose(tiles: list[tuple], pos: list[int]) -> Mask:
    m = blank()
    for i, k in enumerate(pos[:GW * GH]):
        t = tiles[k - 1] if 1 <= k <= len(tiles) else tiles[0]
        x0, y0 = (i % GW) * T, (i // GW) * T
        for j in range(T):
            m[y0 + j][x0:x0 + T] = t[j * T:(j + 1) * T]
    return m


def slice_frame(m: Mask) -> list[tuple]:
    return [tuple(v for row in crop(m, (i % GW) * T, (i // GW) * T, T, T) for v in row) for i in range(GW * GH)]


def build_frames(name: str, frame_tiles: list[list[tuple]]) -> tuple[dict, Mask]:
    """Sheet wie HansDither: Tile 1 weiß, 2 schwarz, dann ohne Doppel in Reihenfolge der Frames."""
    white, black = (False,) * (T * T), (True,) * (T * T)
    tiles, index = [white, black], {white: 1, black: 2}
    all_pos = []
    for ft in frame_tiles:
        pos = []
        for t in ft:
            if t not in index:
                tiles.append(t)
                index[t] = len(tiles)
            pos.append(index[t])
        all_pos.append(pos)
    rows = -(-len(tiles) // GW)
    sheet = blank(min(len(tiles), GW) * T, rows * T)
    for n, t in enumerate(tiles):
        x0, y0 = (n % GW) * T, (n // GW) * T
        for j in range(T):
            sheet[y0 + j][x0:x0 + T] = t[j * T:(j + 1) * T]
    frames = {"version": "1.1", "name": name, "gridWidth": GW, "gridHeight": GH, "tileCount": len(tiles),
              "frames": [{"frameIndex": i, "duration": 100,
                          "layers": [{"layerIndex": 0, "name": "Layer 1", "positions": p, "visible": True}]}
                         for i, p in enumerate(all_pos)]}
    return frames, sheet


# ---------- Version 2: Ergänzung ----------

def bitmap(rows: list[str]) -> Mask:
    return [[c == "#" for c in r.ljust(CW, ".")[:CW]] for r in rows]


def _cell(fn) -> Mask:
    return [[bool(fn(x, y)) for x in range(CW)] for y in range(CH)]


def new_glyphs() -> dict[str, Mask]:
    """Neue 8×16-Glyphs für Zeile 1 von Frame 1 (Reihenfolge = Lage)."""
    g: dict[str, Mask] = {
        "rule-top": _cell(lambda x, y: y == 0),
        "rule-mid": _cell(lambda x, y: y == 8),
        "rule-bottom": _cell(lambda x, y: y == 15),
        "dots-1": _cell(lambda x, y: 7 <= y <= 8 and x in (3, 4)),
        "dots-2": _cell(lambda x, y: 7 <= y <= 8 and x in (1, 2, 5, 6)),
        "dots-3": _cell(lambda x, y: 7 <= y <= 8 and x in (0, 1, 3, 4, 6, 7)),
        # Fensterrahmen: Linie bei x 3 (links) bzw. x 4 (rechts), y 8 (oben) bzw. y 7 (unten), Ecken gerundet
        "frame-tl": _cell(lambda x, y: (y == 8 and x >= 6) or (x == 3 and y >= 11) or (x, y) in ((4, 10), (5, 9))),
        "frame-t": _cell(lambda x, y: y == 8),
        "frame-tr": _cell(lambda x, y: (y == 8 and x <= 1) or (x == 4 and y >= 11) or (x, y) in ((3, 10), (2, 9))),
        "frame-l": _cell(lambda x, y: x == 3),
        "frame-r": _cell(lambda x, y: x == 4),
        "frame-bl": _cell(lambda x, y: (y == 7 and x >= 6) or (x == 3 and y <= 4) or (x, y) in ((4, 5), (5, 6))),
        "frame-b": _cell(lambda x, y: y == 7),
        "frame-br": _cell(lambda x, y: (y == 7 and x <= 1) or (x == 4 and y <= 4) or (x, y) in ((3, 5), (2, 6))),
        # Balken: Kasten y 4–11, Füllung y 6–9 in Achteln
        "bar-left": _cell(lambda x, y: (x == 7 and 4 <= y <= 11)),
        "bar-right": _cell(lambda x, y: (x == 0 and 4 <= y <= 11)),
    }
    for k in range(9):
        g[f"bar-{k}"] = _cell(lambda x, y, k=k: y in (4, 11) or (6 <= y <= 9 and x < k))
    return g


STD_NAMES = {14: "phase-morning", 15: "phase-noon", 16: "phase-evening", 17: "phase-night", 18: "hatch",
             19: "slant-1", 20: "slant-2", 21: "slant-3", 22: "slant-4", 23: "now"}
V1_NAMES = {1: "info", 2: "check", 3: "error", 4: "clock", 5: "file", 6: "git", 7: "web", 8: "question",
            9: "frame", 10: "box-open", 11: "box-done", 12: "box-pending", 13: "checkmark"}
DIGIT_ROW = 12        # Tile-Zeile der großen Ziffern (3 Zeilen, Ziffer d bei Zelle 3d)
NEW_ROW = 1           # Tile-Zeile der neuen 8×16-Glyphs


def std_digit_cell(d: int) -> int:
    """Linke obere Zelle (ab 1) der großen Ziffer d in std-table-16-16.png (8 Spalten)."""
    return 25 + 24 * (d // 4) + 2 * (d % 4)


def layout_v2() -> dict:
    glyphs = {}
    for n, name in {**V1_NAMES, **STD_NAMES}.items():
        glyphs[name] = {"cell": [2 * (n - 1), 0], "size": [2, 1]}
    for i, name in enumerate(new_glyphs()):
        glyphs[name] = {"cell": [i, NEW_ROW], "size": [1, 1]}
    for d in range(10):
        glyphs[f"digit-{d}"] = {"cell": [3 * d, DIGIT_ROW], "size": [3, 3]}
    return {
        "version": 2,
        "note": "Lage der Tiles in Frame 1 (Spec 042). cell = [x, y] in 8×16-Zellen (50×15), size = [Breite, Höhe] "
                "in Zellen; Schriften: zwei Zeichen je Tile in der Reihenfolge der .fnt ab Tile-Zeile row.",
        "grid": [GW, GH],
        "fonts": {"regular": {"row": 2, "fnt": "pocket-8x16"},
                  "bold": {"row": 6, "fnt": "pocket-8x16-bold"},
                  "bold-inverted": {"row": 9, "fnt": "pocket-8x16-bold", "inverted": True}},
        "glyphs": glyphs,
        "composite": {"slant": ["slant-1", "slant-2", "slant-3", "slant-4"]},
    }


V1_FONT_ROWS = {"regular": 2, "bold": 6, "bold-inverted": 10}


def export_v2(src: Path, dst: Path, std_png: Path) -> list[str]:
    """Heutiger Stand (Version 1) + fehlende std-Tiles + neue Glyphs → Version 2. Rückgabe: Liste der Ergänzungen."""
    frames, tiles = load(src)
    old = compose(tiles, positions(frames, 0))
    v1 = json.loads((src / "layout.json").read_text(encoding="utf-8")) if (src / "layout.json").exists() else {}
    if v1.get("version", 1) >= 2:
        raise SystemExit(f"{src} ist schon Version {v1['version']}; export erwartet Version 1")
    for row in (1, 9, 13, 14):
        if any(any(r) for r in crop(old, 0, row * T, W, T)):
            raise SystemExit(f"Frame 1, Tile-Zeile {row} ist nicht leer; Version 2 würde sie überschreiben")
    new = blank()
    paste(new, crop(old, 0, 0, W, T), 0, 0)                       # std 1–13
    paste(new, crop(old, 0, 2 * T, W, 7 * T), 0, 2 * T)           # normal (2–4), frei (5), fett (6–8)
    paste(new, crop(old, 0, 10 * T, W, 3 * T), 0, 9 * T)          # fett invertiert 10–12 → 9–11
    added = ["fett invertiert: Tile-Zeilen 10–12 → 9–11 (Platz für die großen Ziffern)"]
    std = pngio.load_table(std_png)
    for n, name in STD_NAMES.items():
        if any(any(r) for r in crop(old, (n - 1) * T, 0, T, T)):
            raise SystemExit(f"Frame 1, Tile {n} (Zeile 0) ist schon belegt")
        paste(new, std.cell(n - 1), (n - 1) * T, 0)
        added.append(f"{name}: std-Tile {n} → Zeile 0, Spalte {n - 1}")
    for i, (name, g) in enumerate(new_glyphs().items()):
        paste(new, g, i * CW, NEW_ROW * T)
    added.append(f"neu gezeichnet (Zeile 1): {', '.join(new_glyphs())}")
    for d in range(10):
        c = std_digit_cell(d) - 1
        x, y = (c % std.columns) * T, (c // std.columns) * T
        paste(new, crop(std.mask, x, y, 3 * CW, 3 * CH), 3 * d * CW, DIGIT_ROW * T)
    added.append("große Ziffern 0–9 aus std (24×48) → Zeilen 12–14, je 3×3 Zellen")
    others = [slice_frame(compose(tiles, positions(frames, i))) for i in range(1, len(frames["frames"]))]
    out, sheet = build_frames(frames.get("name", "pocket-tilemap"), [slice_frame(new)] + others)
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "sheet.pdi").write_bytes(write_pdi(sheet))
    (dst / "frames.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    (dst / "layout.json").write_text(json.dumps(layout_v2(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (dst / "frame1-vorschau.png").write_bytes(pngio.mask_png(W, H, new))
    return added


# ---------- Import ----------

def cell_id(cx: int, cy: int) -> int:
    return cy * COLS + cx + 1


def cell_mask(m: Mask, n: int) -> Mask:
    i = n - 1
    return crop(m, (i % COLS) * CW, (i // COLS) * CH, CW, CH)


def import_project(src: Path, out_dir: Path, fonts_dir: Path) -> tuple[dict, list[str]]:
    """Frame 1 → pocket-table-8-16.png und pocket.json. Rückgabe: (pocket.json, Warnungen)."""
    layout = json.loads((src / "layout.json").read_text(encoding="utf-8"))
    frames, tiles = load(src)
    m = compose(tiles, positions(frames, 0))
    warnings = []
    fnt = {}
    for key in ("pocket-8x16", "pocket-8x16-bold"):
        fnt[key] = [c for c, _ in pngio.parse_fnt((fonts_dir / f"{key}.fnt").read_text(encoding="utf-8")).glyphs]
    chars = fnt["pocket-8x16"]
    if fnt["pocket-8x16-bold"] != chars:
        warnings.append("Reihenfolge der Zeichen in fett und normal unterschiedlich; genutzt: normal")
    fonts = {name: f["row"] * GW * 2 + 1 for name, f in layout["fonts"].items()}
    glyphs = {}
    for name, g in layout["glyphs"].items():
        (cx, cy), (gw, gh) = g["cell"], g["size"]
        glyphs[name] = [[cell_id(cx + c, cy + r) for c in range(gw)] for r in range(gh)]
    for name, parts in layout.get("composite", {}).items():
        glyphs[name] = [row for p in parts for row in glyphs[p]]
    if "bold-inverted" in fonts and "bold" in fonts:
        bad = [chars[i] for i in range(len(chars))
               if [[not v for v in r] for r in cell_mask(m, fonts["bold"] + i)] != cell_mask(m, fonts["bold-inverted"] + i)]
        if bad:
            warnings.append(f"fett invertiert weicht von fett ab bei {''.join(bad)!r} (der Renderer nutzt Bit 12)")
    meta = {
        "name": "pocket",
        "version": layout["version"],
        "note": "Erzeugt mit tools/tilemap/hansdither.py import aus Frame 1 des HansDither-Projekts; nicht von Hand "
                "ändern. Zell-ID n = 2·Tile + Hälfte + 1 = Zeile·50 + Spalte + 1 (8×16), 0 = leer. Schrift s: "
                "Zeichen chars[i] = fonts[s] + i. Vertrag: specs/042-tilemap-raster/contracts/tile-raster.md",
        "source": {"project": frames.get("name", src.name), "frame": 1, "grid": [GW, GH]},
        "image": "pocket-table-8-16.png",
        "cell": [CW, CH],
        "columns": COLS,
        "rows": H // CH,
        "chars": "".join(chars),
        "fonts": fonts,
        "glyphs": glyphs,
        "icons": ICONS,
        "styles": STYLES,
        "variants": VARIANTS,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "pocket-table-8-16.png").write_bytes(pngio.mask_png(W, H, m))
    (out_dir / "pocket.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return meta, warnings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="HansDither-Projekt pocket-tilemap importieren bzw. ergänzt exportieren")
    sub = ap.add_subparsers(dest="cmd", required=True)
    im = sub.add_parser("import", help="Frame 1 → assets/tilemap/pocket-table-8-16.png und pocket.json")
    im.add_argument("project", nargs="?", default=str(PROJECT))
    im.add_argument("--out", default=str(ROOT / "assets" / "tilemap"))
    im.add_argument("--fonts", default=str(ROOT / "assets" / "fonts"))
    ex = sub.add_parser("export", help="Version 1 + fehlende Tiles → Version 2 (Ordner mit sheet.pdi, frames.json)")
    ex.add_argument("src")
    ex.add_argument("dst")
    ex.add_argument("--std", default=str(ROOT / "assets" / "tilemap" / "std-table-16-16.png"))
    a = ap.parse_args(argv)
    if a.cmd == "import":
        meta, warnings = import_project(Path(a.project), Path(a.out), Path(a.fonts))
        for w in warnings:
            print(f"Warnung: {w}", file=sys.stderr)
        print(f"pocket Version {meta['version']}: {len(meta['glyphs'])} Glyphs, {len(meta['chars'])} Zeichen → {a.out}")
        return 0
    for line in export_v2(Path(a.src), Path(a.dst), Path(a.std)):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
