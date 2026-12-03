"""Raster → PNG in Bildschirmgröße mit der Palette einer Farbvariante (Spec 042, Vertrag § 4, § 5).

Ersetzt `picpak.render_png`: Das Bild des Rahmens entsteht nur aus Tiles der Tilemap.
"""
from __future__ import annotations

import io
from functools import lru_cache

from .grid import Raster
from .tilemap import Tilemap


def _rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


@lru_cache(maxsize=4)
def _cells(path: str, cw: int, ch: int):
    """Zell-ID → Maske (Pillow, Modus 1: gesetzt = Tinte)."""
    from PIL import Image
    img = Image.open(path).convert("RGBA")
    w, h = img.size
    px = img.load()
    mask = Image.new("1", (w, h), 0)
    mp = mask.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            mp[x, y] = 1 if a >= 128 and (r * 299 + g * 587 + b * 114) / 1000 < 128 else 0
    cols = w // cw
    return {n + 1: mask.crop(((n % cols) * cw, (n // cols) * ch, (n % cols + 1) * cw, (n // cols + 1) * ch))
            for n in range(cols * (h // ch))}


def to_png(r: Raster, variant: str | None = None, full: bool = False) -> bytes:
    """PNG in Bildschirmgröße. ``full``: so hoch, dass das ganze Raster passt (Rand unten wie oben), z. B. für die
    zwei Seiten der G1-Tageskarte in der Vorschau (Spec 050); sonst wird abgeschnitten wie am Gerät."""
    from PIL import Image, ImageDraw
    tm: Tilemap = r.tm
    styles = tm.variants.get(variant or r.prof.variant) or tm.variants[r.prof.variant]
    colors: list[str] = []
    for ink, paper in styles.values():
        for c in (ink, paper):
            if c.upper() not in colors:
                colors.append(c.upper())
    index = {c: i for i, c in enumerate(colors)}
    sw, sh = r.prof.screen
    ox, oy = r.prof.offset
    cw, ch = tm.cell
    if full:
        sh = max(sh, 2 * oy + r.h * ch)
    img = Image.new("P", (sw, sh), index[styles["0"][1].upper()])
    img.putpalette([v for c in colors for v in _rgb(c)])
    cells = _cells(str(tm.image), cw, ch)
    draw = ImageDraw.Draw(img)
    for i, tid in enumerate(r.t):
        x, y = ox + (i % r.w) * cw, oy + (i // r.w) * ch
        if x >= sw or y >= sh:
            continue
        ink, paper = styles.get(str(tid >> 12 & 7), styles["0"])
        draw.rectangle((x, y, x + cw - 1, y + ch - 1), fill=index[paper.upper()])
        cell = cells.get(tid & 0x0FFF)
        if cell is not None:
            img.paste(index[ink.upper()], (x, y), cell)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
