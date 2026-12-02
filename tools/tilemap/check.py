#!/usr/bin/env python3
"""Prüft Tiles und Schriften nach dem Bearbeiten im Pixel-Editor.

    python3 tools/tilemap/check.py                      # alles unter assets/
    python3 tools/tilemap/check.py meine-datei-table-16-16.png

Geprüft wird: lesbare PNG ohne Interlace, Größe ein Vielfaches der Zelle (aus dem
Dateinamen -table-<breite>-<höhe>), nur Schwarz, Weiß oder Durchsichtig, und die
Zellenzahl passend zur .fnt (Schrift) bzw. std.json (Tiles). Rückgabe 0 = alles gut,
1 = Fehler gefunden. Nur Standardbibliothek.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngio  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def check_png(path: Path) -> tuple[list[str], list[str], pngio.Table | None]:
    """(Fehler, Hinweise, Tabelle oder None)."""
    errors, notes = [], []
    size = pngio.cell_size(path)
    if not size:
        return [f"Dateiname muss auf -table-<breite>-<höhe>.png enden (z. B. std-table-16-16.png), "
                f"ist aber „{path.name}“"], notes, None
    try:
        img = pngio.read_png(path)
    except OSError as e:
        return [f"kann die Datei nicht lesen: {e}"], notes, None
    except pngio.PngError as e:
        return [str(e)], notes, None
    cw, ch = size
    if img.width % cw or img.height % ch:
        errors.append(f"Größe {img.width}×{img.height} ist kein Vielfaches der Zelle {cw}×{ch} "
                      f"(z. B. {max(1, round(img.width / cw)) * cw}×{max(1, round(img.height / ch)) * ch})")
    bad = []
    kinds = Counter()
    for y in range(img.height):
        for x in range(img.width):
            k = pngio.classify(img.at(x, y))
            kinds[k] += 1
            if k == pngio.OTHER:
                bad.append((x, y))
    if bad:
        cols = max(1, img.width // cw)
        where = ", ".join(f"({x}|{y}) Zelle {(y // ch) * cols + x // cw + 1}" for x, y in bad[:5])
        more = f" und {len(bad) - 5} weitere" if len(bad) > 5 else ""
        errors.append(f"{len(bad)} Pixel sind weder Schwarz noch Weiß noch ganz durchsichtig "
                      f"(Grau, Farbe oder halbtransparent): {where}{more}. "
                      "Im Editor nur reines Schwarz #000000 und Weiß #FFFFFF bzw. Transparenz nutzen, "
                      "Kantenglättung ausschalten.")
    notes.append(f"{img.width}×{img.height}, {img.info['type_name']} {img.info['bit_depth']} Bit, "
                 f"Zelle {cw}×{ch}")
    if errors:
        return errors, notes, None
    return errors, notes, pngio.load_table(path, size)


def check_fnt(fnt: Path, table: pngio.Table) -> tuple[list[str], list[str]]:
    errors, notes = [], []
    try:
        font = pngio.parse_fnt(fnt.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return [f"{fnt.name} ist nicht in UTF-8 gespeichert"], notes
    errors += [f"{fnt.name}: {e}" for e in font.errors]
    n = len(font.glyphs)
    if n > table.count:
        errors.append(f"{fnt.name} nennt {n} Zeichen, die Tabelle hat aber nur {table.count} Zellen "
                      f"({table.columns}×{table.rows}); es fehlen {n - table.count} Zellen")
    dup = [c for c, k in Counter(c for c, _ in font.glyphs).items() if k > 1]
    if dup:
        errors.append(f"{fnt.name}: Zeichen doppelt: {' '.join(pngio.fnt_token(c) for c in dup)}")
    wide = [c for c, w in font.glyphs if w > table.cw or w < 0]
    if wide:
        errors.append(f"{fnt.name}: Breite größer als die Zelle ({table.cw}) oder negativ bei: "
                      f"{' '.join(pngio.fnt_token(c) for c in wide)}")
    extra = [i + 1 for i in range(n, table.count) if not table.empty(i)]
    if extra:
        notes.append(f"Zellen ohne Zeichen in der .fnt, aber nicht leer: {extra} (werden ignoriert)")
    notes.append(f"{n} Zeichen, tracking={font.tracking}")
    return errors, notes


def check_json(js: Path, table: pngio.Table, png: Path) -> tuple[list[str], list[str]]:
    errors, notes = [], []
    try:
        meta = json.loads(js.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return [f"{js.name} ist kein gültiges JSON: {e}"], notes
    cell = meta.get("cell")
    if cell and list(cell) != [table.cw, table.ch]:
        errors.append(f"{js.name}: Zelle {cell} passt nicht zum Dateinamen ({table.cw}×{table.ch})")
    if meta.get("image") and meta["image"] != png.name:
        errors.append(f"{js.name}: image „{meta['image']}“, Datei heißt aber „{png.name}“")
    if meta.get("columns") and meta["columns"] != table.columns:
        errors.append(f"{js.name}: {meta['columns']} Spalten erwartet, das Bild hat {table.columns} "
                      f"(Breite {table.columns * table.cw})")
    for t in meta.get("tiles", []):
        c = t.get("cell")
        if not isinstance(c, int) or not 1 <= c <= table.count:
            errors.append(f"{js.name}: Tile „{t.get('name')}“ hat Zelle {c}, das Bild hat 1–{table.count}")
        elif table.empty(c - 1):
            notes.append(f"Zelle {c} ({t.get('name')}) ist leer")
    # Meta-Tiles (Spec 013): Gruppen von Zellen, Zeilen gleicher Länge, alle im Bild
    for m in meta.get("meta", []):
        rows = m.get("cells")
        name = m.get("name")
        if not isinstance(rows, list) or not rows or not all(isinstance(r, list) and r for r in rows):
            errors.append(f"{js.name}: Meta-Tile „{name}“ ohne Zellen (cells = Liste von Zeilen)")
            continue
        if len({len(r) for r in rows}) != 1:
            errors.append(f"{js.name}: Meta-Tile „{name}“ hat Zeilen unterschiedlicher Länge")
        for c in (c for r in rows for c in r):
            if not isinstance(c, int) or not 1 <= c <= table.count:
                errors.append(f"{js.name}: Meta-Tile „{name}“ hat Zelle {c}, das Bild hat 1–{table.count}")
    if meta.get("meta"):
        notes.append(f"{len(meta['meta'])} Meta-Tiles")
    if isinstance(meta.get("glyphs"), dict):
        e, n = check_pocket(meta, table, js)
        errors += e
        notes += n
    return errors, notes


def check_pocket(meta: dict, table: pngio.Table, js: Path) -> tuple[list[str], list[str]]:
    """Tilemap `pocket` (Spec 042): Pflicht-Glyphs, Schriften und Farbvarianten nach dem Vertrag."""
    import hansdither
    errors, notes = [], []
    glyphs = meta["glyphs"]
    for name, (w, h) in hansdither.REQUIRED.items():
        rows = glyphs.get(name)
        if not isinstance(rows, list) or len(rows) != h or any(not isinstance(r, list) or len(r) != w for r in rows):
            errors.append(f"{js.name}: Pflicht-Glyph „{name}“ fehlt oder hat nicht {w}×{h} Zellen")
    for name, rows in glyphs.items():
        ids = [n for r in rows for n in r] if isinstance(rows, list) else []
        if any(not isinstance(n, int) or not 1 <= n <= table.count for n in ids):
            errors.append(f"{js.name}: Glyph „{name}“ hat Zellen außerhalb 1–{table.count}")
        elif ids and all(table.empty(n - 1) for n in ids):
            errors.append(f"{js.name}: Glyph „{name}“ ist leer (Zellen {ids})")
    chars = meta.get("chars") or ""
    fnt = js.parent.parent / "fonts" / "pocket-8x16.fnt"
    if fnt.exists():
        order = "".join(c for c, _ in pngio.parse_fnt(fnt.read_text(encoding="utf-8")).glyphs)
        if order != chars:
            errors.append(f"{js.name}: chars passt nicht zur Reihenfolge in {fnt.name}")
    for font in ("regular", "bold"):
        base = (meta.get("fonts") or {}).get(font)
        if not isinstance(base, int) or base < 1 or base + len(chars) - 1 > table.count:
            errors.append(f"{js.name}: Schrift „{font}“ fehlt oder passt nicht ins Bild")
        elif "A" in chars and table.empty(base + chars.index("A") - 1):
            errors.append(f"{js.name}: Schrift „{font}“: Zelle von „A“ ist leer")
    for name in ("mono", "r1", "picpak-rot", "picpak-gelb"):
        styles = (meta.get("variants") or {}).get(name) or {}
        missing = [s for s in ("0", "1", "2", "3", "5", "7") if s not in styles]
        if missing:
            errors.append(f"{js.name}: Farbvariante „{name}“ ohne Stil {', '.join(missing)}")
    notes.append(f"Tilemap pocket Version {meta.get('version')}: {len(glyphs)} Glyphs, {len(chars)} Zeichen")
    return errors, notes


def check(path: Path) -> tuple[list[str], list[str]]:
    errors, notes, table = check_png(path)
    if table is None:
        return errors, notes
    fnt, js = pngio.companion(path, ".fnt"), pngio.companion(path, ".json")
    if fnt.exists():
        e, n = check_fnt(fnt, table)
    elif js.exists():
        e, n = check_json(js, table, path)
    else:
        e, n = [], [f"keine {fnt.name} oder {js.name} daneben, nur das Bild geprüft"]
    return errors + e, notes + n


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    files = [Path(a) for a in args] or sorted((ROOT / "assets").rglob("*-table-*.png"))
    if not files:
        print("keine Dateien gefunden")
        return 1
    failed = 0
    for f in files:
        if f.suffix == ".fnt":
            f = next(f.parent.glob(f.stem + "-table-*-*.png"), f.with_name(f.stem + "-table-?-?.png"))
        if not f.exists():
            print(f"FEHLER {f}: Datei fehlt")
            failed += 1
            continue
        errors, notes = check(f)
        print(f"{'FEHLER' if errors else 'OK    '} {f}")
        for e in errors:
            print(f"  ✗ {e}")
        for n in notes:
            print(f"  · {n}")
        failed += bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
