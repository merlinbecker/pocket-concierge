#!/usr/bin/env python3
"""Server-Renderer für das Kartenprofil „picpak-400x300“ (E-Ink-Bilderrahmen, Spec 014).

Zeichnet eine geprüfte Karte als PNG 400×300, 1 Bit, nur Schwarz (0,0,0) und Weiß (255,255,255),
ohne Glättung und ohne Dithering. Reine Darstellung: keine Aktionen, kein Fokus, kein Overlay.

Das Layout ist ein Nachbau des Web-Renderers (server/web/render.js, Profil picpak-400x300) und muss
mit ihm pixelgleich bleiben. Das prüfen die Referenzbilder in server/tests/fixtures/picpak/ (pytest und
node). Bei einer gewollten Änderung beide Renderer anpassen und die Referenzbilder neu schreiben:

    server/.venv/bin/python server/picpak.py --update-fixtures

Karte als PNG:

    server/.venv/bin/python server/picpak.py --card karte.json -o karte.png
    pocket-… | server/.venv/bin/python server/picpak.py --card - -o karte.png

Pillow lädt nur die Bildtabellen und schreibt das PNG; gezeichnet wird mit ganzzahligen Rechtecken
und Bitmaps aus Tileset `std` und Schrift `pocket-8x16` (assets/).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import re
import sys
import unicodedata
from pathlib import Path

from PIL import Image

import cards as cardlib

PROFILE = "picpak-400x300"
ALIASES = {"picpak": PROFILE, PROFILE: PROFILE}
W, H, HEADER, FOOTER, PAD, LINE = 400, 300, 24, 20, 8, 18
GLYPH_Y, STRIKE_Y, UNDERLINE_Y = 1, 9, 14
ROWS, ROWS_MAX, ROWS_MIN = 9, 6, 3        # Listenzeilen der Layout-Karten (Regel: specs/014-profil-picpak/spec.md)
KIND_TILE = {"status": 4, "result": 2, "question": 8, "error": 3}
LAYOUTS = {"day", "day-summary"}
BLACK, WHITE = "#000", "#fff"

# Zellen im Tileset std (1-basiert, assets/tilemap/std.json), wie TILE in render.js
BOX_OPEN, BOX_DONE, DSL_MAX = 10, 11, 8
PHASE = {"morgen": 14, "mittag": 15, "abend": 16, "nacht": 17}
HATCH, SLANT = 18, 19


def digit_cell(d: int) -> int:
    return 25 + 24 * (d // 4) + 2 * (d % 4)


DAY = {"BLOCK_W": 96, "BLOCK_H": 60, "WEEK_X": 116, "WEEK_CW": 24, "RIGHT_X": 290, "RIGHT_W": 108,
       "BAND_Y": 60, "SEC1": 66, "ROW": 18, "ROW_X": 28, "GAP": 4}
WEEK_LETTERS = "MDMDFSS"

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = Path(os.path.expanduser(os.environ.get("PDC_ASSETS_DIR") or str(ROOT / "assets"))).resolve()
FIXTURES = Path(__file__).resolve().parent / "tests" / "fixtures" / "picpak"


# ---------- Hilfen: Verhalten von JavaScript nachbilden ----------

def js_round(x: float) -> int:
    return math.floor(x + 0.5)


def js_str(v) -> str:
    if isinstance(v, str):
        return v
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


def js_num(v) -> float:
    """Number(v) für die vorkommenden Typen; NaN als 0 (alle Aufrufer nutzen `|| 0`)."""
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return 0.0 if v != v else float(v)
    if isinstance(v, str):
        try:
            return float(v.strip() or 0)
        except ValueError:
            return 0.0
    return 0.0


def js_int(v) -> int | None:
    """Wert, wenn Number.isInteger(v), sonst None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return None


# ---------- Assets ----------

class Sheet:
    """Bildtabelle als Maske (Modus 1: gesetzt = deckend und dunkel, wie sheet() in render.js)."""

    def __init__(self, path: Path, cw: int, ch: int):
        img = Image.open(path).convert("RGBA")
        self.w, self.h, self.cw, self.ch = img.width, img.height, cw, ch
        self.cols = self.w // cw
        mask = Image.new("1", (self.w, self.h), 0)
        px = img.tobytes()
        mask.frombytes(bytes(255 if px[i + 3] >= 128 and px[i] * 0.299 + px[i + 1] * 0.587 + px[i + 2] * 0.114 < 128
                             else 0 for i in range(0, len(px), 4)), "raw", "L")
        self.mask = mask


class Font:
    def __init__(self, base: Path):
        self.map: dict[str, int] = {}
        self.width: list[int] = []
        self.tracking = 0
        for raw in base.with_suffix(".fnt").read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s or s.startswith("--"):
                continue
            t = re.fullmatch(r"tracking\s*=\s*(-?\d+)", s)
            if t:
                self.tracking = int(t.group(1))
                continue
            if re.match(r"^[A-Za-z]+\s*=", s):
                continue
            m = re.fullmatch(r"(\S+)\s+(-?\d+)", s)
            if not m:
                continue
            ch = m.group(1)
            if ch == "space":
                ch = " "
            elif re.fullmatch(r"U\+[0-9A-Fa-f]{1,6}", ch):
                ch = chr(int(ch[2:], 16))
            elif len(ch) != 1:
                continue
            self.map.setdefault(ch, len(self.width))
            self.width.append(int(m.group(2)))
        self.sheet = Sheet(base.with_name(base.name + "-table-8-16.png"), 8, 16)
        self.fallback = self.map.get("�", self.map.get("?"))

    def glyph(self, ch: str):
        i = self.map.get(ch)
        if i is None:
            plain = unicodedata.normalize("NFD", ch)[0]
            if plain != ch:
                i = self.map.get(plain)
        return self.fallback if i is None else i

    def measure(self, s: str) -> int:
        w = 0
        for ch in s:
            i = self.glyph(ch)
            w += (8 if i is None else self.width[i]) + self.tracking
        return w


class Assets:
    def __init__(self, root: Path = ASSETS_DIR):
        self.tiles = Sheet(root / "tilemap" / "std-table-16-16.png", 16, 16)
        self.regular = Font(root / "fonts" / "pocket-8x16")
        self.bold = Font(root / "fonts" / "pocket-8x16-bold")


_assets: Assets | None = None


def assets() -> Assets:
    global _assets
    if _assets is None:
        _assets = Assets()
    return _assets


# ---------- Zeichenfläche ----------

class Canvas:
    """1-Bit-Bild mit Clip-Rechteck; nur ganzzahlige Rechtecke und Bitmaps."""

    def __init__(self, w: int = W, h: int = H):
        self.img = Image.new("1", (w, h), 255)
        self.clip = (0, 0, w, h)
        self.stack: list[tuple] = []

    def save(self):
        self.stack.append(self.clip)

    def restore(self):
        self.clip = self.stack.pop()

    def clip_rect(self, x, y, w, h):
        c = self.clip
        self.clip = (max(c[0], x), max(c[1], y), min(c[2], x + w), min(c[3], y + h))

    def _box(self, x, y, w, h):
        c = self.clip
        x0, y0, x1, y1 = max(x, c[0]), max(y, c[1]), min(x + w, c[2]), min(y + h, c[3])
        return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None

    def fill(self, x, y, w, h, color):
        box = self._box(int(x), int(y), int(w), int(h))
        if box:
            self.img.paste(0 if color == BLACK else 255, box)

    def stroke_rect(self, x, y, w, h, color):
        """strokeRect mit Linienbreite 1 auf halben Pixeln: Rahmen von floor(x) bis floor(x + w)."""
        x0, y0, x1, y1 = math.floor(x), math.floor(y), math.floor(x + w), math.floor(y + h)
        self.fill(x0, y0, x1 - x0 + 1, 1, color)
        self.fill(x0, y1, x1 - x0 + 1, 1, color)
        self.fill(x0, y0, 1, y1 - y0 + 1, color)
        self.fill(x1, y0, 1, y1 - y0 + 1, color)

    def blit(self, s: Sheet, index: int, x, y, color, width=None):
        sx, sy = (index % s.cols) * s.cw, (index // s.cols) * s.ch
        if index < 0 or sy + s.ch > s.h:
            return
        w = min(s.cw, width or s.cw)
        if w <= 0:
            return
        dx, dy = js_round(x), js_round(y)
        box = self._box(dx, dy, w, s.ch)
        if not box:
            return
        x0, y0, x1, y1 = box
        mask = s.mask.crop((sx + x0 - dx, sy + y0 - dy, sx + x1 - dx, sy + y1 - dy))
        self.img.paste(0 if color == BLACK else 255, box, mask)


# ---------- Text (wie render.js) ----------

_SPACE = re.compile("[\t   ]")
_INVISIBLE = re.compile("[\u0000-\u001f\u007f-\u009f​-‍⁠︎️]")


def clean(s) -> str:
    return _INVISIBLE.sub("", _SPACE.sub(" ", js_str(s)))


def bare(s) -> str:
    return re.sub(r"[*_]", "", clean("" if s is None else s))


def font_for(bold: bool) -> Font:
    return assets().bold if bold else assets().regular


def draw_text(c: Canvas, f: Font, s: str, x, y, color) -> int:
    cx = js_round(x)
    for ch in s:
        i = f.glyph(ch)
        w = 8 if i is None else f.width[i]
        if i is not None and ch != " ":
            c.blit(f.sheet, i, cx, y, color, w)
        cx += w + f.tracking
    return cx


def text_width(text, bold: bool) -> int:
    return font_for(bold).measure(clean(text))


def runs(text: str) -> list[dict]:
    out, b, it, buf = [], False, False, ""
    for ch in js_str(text):
        if ch in "*_":
            if buf:
                out.append({"s": buf, "b": b, "i": it})
            buf = ""
            if ch == "*":
                b = not b
            else:
                it = not it
        else:
            buf += ch
    if buf:
        out.append({"s": buf, "b": b, "i": it})
    return out


def draw_rich(c: Canvas, text, x, y, w, color, strike: bool = False) -> int:
    words = []
    for r in runs(clean(text)):
        for part in re.split(r"( +)", r["s"]):
            if part:
                words.append({"s": part, "b": r["b"], "i": r["i"]})
    cx, cy, lines = x, y, 1
    for wd in words:
        f = font_for(wd["b"])
        ww = f.measure(wd["s"])
        if re.fullmatch(r" +", wd["s"]):
            if cx > x:
                cx += ww
            continue
        if cx + ww > x + w and cx > x:
            cx, cy, lines = x, cy + LINE, lines + 1
        draw_text(c, f, wd["s"], cx, cy + GLYPH_Y, color)
        if wd["i"]:
            c.fill(cx, cy + UNDERLINE_Y, ww, 1, color)
        if strike:
            c.fill(cx, cy + STRIKE_Y, ww, 1, color)
        cx += ww
    return lines


def plain(c: Canvas, text, x, y, color, bold: bool = False):
    draw_text(c, font_for(bold), clean(text), x, y, color)


def centered(c: Canvas, text, y, bold: bool):
    plain(c, text, js_round((W - text_width(text, bold)) / 2), y, BLACK, bold)


def txt(c: Canvas, s, x, y, color, bold: bool) -> int:
    return draw_text(c, font_for(bold), bare(s), x, y, color)


def fit(s, w, bold: bool) -> str:
    f = font_for(bold)
    t = bare(s)
    if f.measure(t) <= w:
        return t
    while t and f.measure(t + "…") > w:
        t = t[:-1]
    return t.rstrip() + "…"


def wrap(s, w, bold: bool, n: int) -> list[str]:
    f = font_for(bold)
    lines: list[str] = []
    for word in [x for x in re.split(r" +", bare(s)) if x]:
        if lines and f.measure(f"{lines[-1]} {word}") <= w:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(fit(word, w, bold))
    if len(lines) > n:
        del lines[n:]
        lines[n - 1] = fit(f"{lines[n - 1]} …", w, bold)
    return lines


# ---------- Tiles ----------

def tile(c: Canvas, cell: int, x, y, color):
    c.blit(assets().tiles, cell - 1, x, y, color)


def icon(c: Canvas, n, x, y, color):
    t = js_int(js_num(n)) if not isinstance(n, (int, float)) or isinstance(n, bool) else js_int(n)
    tile(c, t if t is not None and 1 <= t <= DSL_MAX else 1, x, y, color)


def checkbox(c: Canvas, done: bool, x, y, color):
    tile(c, BOX_DONE if done else BOX_OPEN, x, y, color)


# ---------- Layout-Karten (Spec 013, Zeilenregel Spec 014) ----------

def day_rows(a: int, b: int) -> tuple[int, int]:
    """Zeilen der oberen und unteren Liste: zuerst je bis zu 3, freie Zeilen zuerst oben, je höchstens 6."""
    x, y = min(a, ROWS_MIN), min(b, ROWS_MIN)
    free = ROWS - max(x, 1) - max(y, 1)
    dx = max(0, min(free, min(a, ROWS_MAX) - x))
    x += dx
    free -= dx
    y += max(0, min(free, min(b, ROWS_MAX) - y))
    return x, y


def big_number(c: Canvas, s: str, x, y, color):
    for ch in s:
        if "0" <= ch <= "9":
            base = digit_cell(int(ch))
            for dy in range(3):
                for dx in range(2):
                    tile(c, base + dy * 8 + dx, x + dx * 16, y + dy * 16, color)
        x += 24


def day_head(c: Canvas, day: dict):
    cal = day.get("cal") if isinstance(day.get("cal"), dict) else {}
    c.fill(0, 0, DAY["BLOCK_W"], DAY["BLOCK_H"], BLACK)
    for k in range(4):
        tile(c, SLANT + k, DAY["BLOCK_W"], k * 16, BLACK)
    dnum = js_int(cal.get("d"))
    d = str(dnum) if dnum is not None else ""
    big_number(c, d, 18 if len(d) == 1 else 6, 6, WHITE)
    c.fill(60, 8, 28, 20, WHITE)
    txt(c, cal.get("wd") or "", 66, 10, BLACK, True)
    txt(c, cal.get("mon") or "", 60, 34, WHITE, True)

    days = cal.get("days") if isinstance(cal.get("days"), list) else []
    week = day.get("week") if isinstance(day.get("week"), list) else []
    today = js_int(cal.get("today"))
    cw = DAY["WEEK_CW"]
    for i in range(7):
        x = DAY["WEEK_X"] + i * cw
        on = today == i
        col = WHITE if on else BLACK
        if on:
            c.fill(x, 2, cw - 2, 52, BLACK)
        txt(c, WEEK_LETTERS[i], x + 7, 4, col, True)
        n = js_str(days[i])[:2] if i < len(days) else ""
        txt(c, n, x + js_round((cw - 2 - len(n) * 8) / 2), 22, col, False)
        k = max(0, min(3, math.floor(js_num(week[i]) if i < len(week) else 0)))
        x0 = x + js_round((cw - 2 - (k * 6 - 2)) / 2)
        for j in range(k):
            c.fill(x0 + j * 6, 44, 4, 4, col)
        if i < 6 and not on and (today is None or i + 1 != today):
            c.fill(x + cw - 1, 6, 1, 44, BLACK)

    if day.get("daytype"):
        stamp = fit(js_str(day["daytype"]).upper(), DAY["RIGHT_W"] - 30, True)
        c.fill(DAY["RIGHT_X"], 2, text_width(stamp, True) + 6, 18, BLACK)
        txt(c, stamp, DAY["RIGHT_X"] + 3, 3, WHITE, True)
    phase = day.get("phase")
    tile(c, PHASE.get(phase, PHASE["mittag"]) if isinstance(phase, str) else PHASE["mittag"], W - 18, 3, BLACK)
    for i, line in enumerate(wrap(day.get("theme") or "", DAY["RIGHT_W"], True, 2)):
        txt(c, line, DAY["RIGHT_X"], 22 + i * 16, BLACK, True)

    for x in range(0, W, 16):
        tile(c, HATCH, x, DAY["BAND_Y"], BLACK)


def day_section(c: Canvas, y, cell, title):
    tile(c, cell, 4, y, BLACK)
    x = txt(c, title, 26, y, BLACK, True) + 6
    c.fill(x, y + 8, W - 4 - x, 1, BLACK)


def row_y(sec, i):
    return sec + DAY["ROW"] + i * DAY["ROW"]


def draw_layout(c: Canvas, card: dict) -> int:
    """Tageskarte bzw. Ergebniskarte; Rückgabe: Zahl der nicht gezeigten Einträge."""
    day = card.get("day") if isinstance(card.get("day"), dict) else {}

    def entries(a):
        return [r for r in a if isinstance(r, dict)] if isinstance(a, list) else []

    day_head(c, day)
    summary = card.get("layout") == "day-summary"
    top = entries(day.get("done") if summary else day.get("events"))
    bottom = entries(day.get("postponed") if summary else day.get("todos"))
    nx, ny = day_rows(len(top), len(bottom))
    sec1 = DAY["SEC1"]
    sec2 = sec1 + DAY["ROW"] + max(nx, 1) * DAY["ROW"] + DAY["GAP"]
    hidden = len(top) - nx + len(bottom) - ny
    rx = DAY["ROW_X"]
    if summary:
        day_section(c, sec1, 2, "ERLEDIGT")
        if not nx:
            txt(c, "Nichts erledigt", 10, row_y(sec1, 0), BLACK, False)
        for i, r in enumerate(top[:nx]):
            y = row_y(sec1, i)
            checkbox(c, True, 6, y, BLACK)
            txt(c, fit(r.get("s"), W - 4 - rx, False), rx, y, BLACK, False)
        day_section(c, sec2, 4, "VERSCHOBEN")
        if not ny:
            txt(c, "Nichts verschoben", 10, row_y(sec2, 0), BLACK, False)
        for i, r in enumerate(bottom[:ny]):
            y = row_y(sec2, i)
            checkbox(c, False, 6, y, BLACK)
            to = fit(r["to"], 64, True) if r.get("to") else ""
            tw = text_width(to, True) if to else 0
            if to:
                txt(c, to, W - 6 - tw, y, BLACK, True)
            txt(c, fit(r.get("s"), W - 6 - rx - (tw + 8 if tw else 0), False), rx, y, BLACK, False)
        return hidden
    day_section(c, sec1, 4, "TERMINE")
    if not nx:
        txt(c, "Keine Termine mehr", 10, row_y(sec1, 0), BLACK, False)
    for i, e in enumerate(top[:nx]):
        y = row_y(sec1, i)
        col = WHITE if i == 0 else BLACK
        if i == 0:
            c.fill(4, y - 1, W - 8, DAY["ROW"], BLACK)
        x = txt(c, fit(e["time"], 64, True), 10, y, col, True) if e.get("time") else 10
        tx = max(x + 12, 74)
        txt(c, fit(e.get("s"), W - 8 - tx, False), tx, y, col, False)
    day_section(c, sec2, BOX_DONE, "TO-DO")
    if not ny:
        txt(c, "Nichts offen", 10, row_y(sec2, 0), BLACK, False)
    for i, it in enumerate(bottom[:ny]):
        y = row_y(sec2, i)
        done = bool(it.get("done"))
        checkbox(c, done, 6, y, BLACK)
        s = fit(it.get("s"), W - 8 - rx, False)
        txt(c, s, rx, y, BLACK, False)
        if done:
            c.fill(rx, y + 8, text_width(s, False), 1, BLACK)
    return hidden


def footer(c: Canvas, info: str):
    c.fill(0, H - FOOTER, W, FOOTER, WHITE)
    c.fill(0, H - FOOTER, W, 1, BLACK)
    c.save()
    c.clip_rect(0, H - FOOTER, W, FOOTER)
    draw_rich(c, info, PAD, H - FOOTER + 2, 1000, BLACK)
    c.restore()


# ---------- Elementkarten ----------

def draw_elements(c: Canvas, card: dict):
    top, bottom = HEADER, H
    c.save()
    c.clip_rect(0, top, W, bottom - top)
    y = top + 6
    for e in card.get("elements") or []:
        if not isinstance(e, dict):
            continue
        t = e.get("t")
        if t == "text":
            n = draw_rich(c, e.get("s") or "", PAD, y, W - 2 * PAD, BLACK)
            y += max(n * LINE, LINE) + 2
        elif t == "list":
            for it in (e.get("items") or [])[:6]:
                c.fill(PAD + 2, y + 8, 4, 2, BLACK)
                c.fill(PAD + 3, y + 7, 2, 4, BLACK)
                draw_rich(c, js_str(it), PAD + 12, y, W - 2 * PAD - 12, BLACK)
                y += 20
        elif t == "icon":
            icon(c, e.get("tile"), PAD, y, BLACK)
            y += 20
        elif t == "bar":
            v = max(0.0, min(1.0, js_num(e.get("value"))))
            if e.get("label"):
                draw_rich(c, e["label"], PAD, y, W - 2 * PAD, BLACK)
                y += LINE
            c.stroke_rect(PAD + 0.5, y + 0.5, W - 2 * PAD - 1, 9, BLACK)
            c.fill(PAD + 2, y + 2, math.floor((W - 2 * PAD - 4) * v), 6, BLACK)
            y += 16
        elif t == "kv":
            draw_rich(c, js_str(e.get("k") or ""), PAD, y, W / 2, BLACK)
            val = js_str(e.get("val") or "")
            plain(c, val, W - PAD - text_width(val, True), y + GLYPH_Y, BLACK, True)
            y += 20
        elif t == "sep":
            c.fill(PAD, y + 4, W - 2 * PAD, 1, BLACK)
            y += 10
        elif t == "checklist":
            for it in (e.get("items") or [])[:6]:
                it = it if isinstance(it, dict) else {}
                done = bool(it.get("done"))
                checkbox(c, done, PAD, y + 2, BLACK)
                draw_rich(c, it.get("s") or "", PAD + 20, y + 2, W - 2 * PAD - 44, BLACK, strike=done)
                y += 22
    c.restore()

    # Kopf: schwarz, Icon auf weißem Rechteck mit abgeschnittenen Ecken, Titel fett, keine Seitenzahl
    c.fill(0, 0, W, HEADER, BLACK)
    c.save()
    c.clip_rect(28, 0, W - 28 - PAD, HEADER)
    draw_rich(c, f"*{card.get('title') or ''}*", 28, 4, 1000, WHITE)
    c.restore()
    c.fill(6, 3, 16, 18, WHITE)
    c.fill(5, 4, 18, 16, WHITE)
    kind = card.get("kind")
    icon(c, KIND_TILE.get(kind, 1) if isinstance(kind, str) else 1, 6, 4, BLACK)


# ---------- Einstieg ----------

def render(card: dict | None) -> Image.Image:
    """Karte (wie vom Server geprüft) → Bild 400×300, Modus 1."""
    c = Canvas()
    if not isinstance(card, dict):
        centered(c, "Keine Karte", 142, True)
    elif card.get("layout") in LAYOUTS:
        hidden = draw_layout(c, card)
        day = card.get("day") if isinstance(card.get("day"), dict) else {}
        more = js_int(day.get("more"))
        n = (more if more and more > 0 else 0) + hidden
        footer(c, f"+{n} weitere" if n > 0 else "")
    else:
        draw_elements(c, card)
    return c.img


def render_png(card: dict | None) -> bytes:
    buf = io.BytesIO()
    render(card).save(buf, "PNG")
    return buf.getvalue()


def profile_name(name: str) -> str | None:
    return ALIASES.get(name)


def update_fixtures() -> list[Path]:
    out = []
    for src in sorted(FIXTURES.glob("*.json")):
        dst = src.with_suffix(".png")
        dst.write_bytes(render_png(json.loads(src.read_text(encoding="utf-8"))))
        out.append(dst)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Karte im Profil picpak-400x300 als PNG (1 Bit) zeichnen.")
    ap.add_argument("--profile", default=PROFILE, help="Kartenprofil (nur picpak-400x300)")
    ap.add_argument("--card", help="Karte als JSON-Datei oder - für die Standardeingabe")
    ap.add_argument("-o", "--output", help="Ziel-PNG")
    ap.add_argument("--update-fixtures", action="store_true", help="Referenzbilder der Tests neu schreiben")
    args = ap.parse_args(argv)
    if not profile_name(args.profile):
        print(f"Unbekanntes Profil: {args.profile} (nur {PROFILE})", file=sys.stderr)
        return 2
    if args.update_fixtures:
        for p in update_fixtures():
            print(p)
        return 0
    if not args.card or not args.output:
        print("--card und -o sind nötig", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if args.card == "-" else Path(args.card).read_text(encoding="utf-8")
    except OSError as e:
        print(f"Karte nicht lesbar: {e}", file=sys.stderr)
        return 2
    result, repaired = cardlib.parse_payload(text, "picpak")
    for r in repaired:
        print(f"repariert: {r}", file=sys.stderr)
    Path(args.output).write_bytes(render_png(result[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
