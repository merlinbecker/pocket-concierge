"""Karten als Tile-Raster (Spec 042): ein Renderer für alle Geräte.

    from tileraster import render, to_wire, to_png, ansicht, variant_for, PROFILES

Vertrag: specs/042-tilemap-raster/contracts/tile-raster.md (§ 6). `render` ist rein und wirft nie.
"""
from __future__ import annotations

import logging
import os

from .day import day_card, day_height
from .grid import PROFILES, Raster, profile, to_wire
from .image import to_png
from .tilemap import tilemap
from .window import full_card, window_card

__all__ = ["render", "to_wire", "to_png", "ansicht", "variant_for", "dump", "PROFILES", "Raster"]
log = logging.getLogger("pdc.tileraster")
LAYOUTS = {"day", "day-summary"}
THEMES = {"rot", "gelb"}


def ansicht(card) -> str:
    """basis = Tageskarte (und Leerlauf), fenster = alles andere (Spec 033)."""
    if not isinstance(card, dict) or card.get("layout") in LAYOUTS:
        return "basis"
    return "fenster"


def variant_for(profile_name: str, theme: str | None = None) -> str:
    p = profile(profile_name)
    if p.colors == 2:
        return p.variant
    if theme not in THEMES:
        env = (os.environ.get("PDC_PICPAK_THEME") or "").strip().lower()
        theme = env if env in THEMES else "rot"
    return f"picpak-{theme}"


def _idle(r: Raster, text: str | None = None) -> Raster:
    lines = (text,) if text else r.prof.idle
    mid = r.h // 2 - 1
    for i, line in enumerate(lines):
        r.center(mid - 1 + i, line, bold=i == 0)
    if r.prof.interactive:
        r.st = [mid + 2, 2, r.w - 4]
    return r


def render(card, profile_name: str = "playdate-400x240", stamp: str = "", window=None) -> Raster:
    """Karte (wie von cards.validate_card geprüft) → Raster des Profils. card None → Leerlauf."""
    prof = profile(profile_name)
    tm = tilemap()

    def new(w=None, h=None):
        return Raster(tm, prof, w or prof.size[0], h or prof.size[1])

    try:
        if not isinstance(card, dict):
            return _idle(new())
        if ansicht(card) == "basis":
            r = new(None, day_height(prof))   # G1: zwei Seiten (Spec 050)
            day_card(r, card, stamp or "")
            return r
        if window is not False and prof.window:
            return window_card(new, card)
        r = new()
        full_card(r, card)
        return r
    except Exception:   # nie werfen (Verfassung III): Hinweis statt Absturz
        log.exception("Raster für %s nicht darstellbar", prof.name)
        return _idle(new(), "Karte nicht darstellbar")


GLYPH_SYMBOL = {"frame-tl": "╭", "frame-tr": "╮", "frame-bl": "╰", "frame-br": "╯",
                "rule": "─", "frame-t": "─", "frame-b": "─", "frame-l": "│", "frame-r": "│", "frame": "+",
                "bar": "=", "dots": ":", "slant": "/", "hatch": "░", "phase": "☼", "now": "¤",
                "box-open": "□", "box-done": "■", "box-pending": "▣", "checkmark": "✓"}
_ORDERED = sorted(GLYPH_SYMBOL.items(), key=lambda kv: -len(kv[0]))


def _symbol(name: str) -> str:
    if name.startswith("digit-"):
        return name[-1]
    return next((v for k, v in _ORDERED if name.startswith(k)), "@")


def dump(r: Raster) -> str:
    """Textansicht für Golden-Tests: Glyphs, dann Stile, dann Statusfeld und Fokusziele."""
    tm = r.tm
    rows, styles = [], []
    for y in range(r.h):
        line, sl = "", ""
        for x in range(r.w):
            tid = r.get(x, y)
            n, s = tid & 0x0FFF, tid >> 12 & 7
            sl += str(s) if s else "."
            if n == 0:
                line += "█" if s & 1 else "·"
            elif n in tm.char_of:
                line += tm.char_of[n][0]
            else:
                line += _symbol(tm.name_of.get(n, "?"))
        rows.append(line)
        styles.append(sl)
    extra = [f"st {r.st}", f"fix {r.fix}"] + [f"f {t}" for t in r.f]
    return "\n".join(rows + [""] + styles + [""] + extra) + "\n"
