#!/usr/bin/env python3
"""Server-Renderer für das Kartenprofil „picpak-400x300“ (E-Ink-Bilderrahmen, Spec 014 und 021).

Zeichnet eine geprüfte Karte als Palettenbild 400×300 mit genau vier Farben, den Ankerfarben des
Rahmens: Schwarz (0,0,0), Weiß (255,255,255), Rot (255,0,0), Gelb (255,255,0). Ohne Glättung und ohne
Dithering. Reine Darstellung: keine Aktionen, kein Fokus, kein Overlay.

Eigenes Layout (Spec 021): rundum 16 px weißer Rand, gezeichnet wird nur in der Nutzfläche 368×268 ab
(16,16). Mit Playdate und Web 400×240 gemeinsam sind nur Tileset, Schrift und Kartenlogik. Zwei
Farbvarianten (Themes): `rot` (kräftig, Standard) und `gelb` (dezent); Standard über PDC_PICPAK_THEME.

Der Web-Renderer (server/web/render.js, drawPicpak) zeichnet dasselbe pixelgleich. Das prüfen die
Referenzbilder in server/tests/fixtures/picpak/ (<karte>-<theme>.png, pytest und node). Bei einer
gewollten Änderung beide Renderer anpassen und die Referenzbilder neu schreiben:

    server/.venv/bin/python server/picpak.py --update-fixtures

Karte als PNG:

    server/.venv/bin/python server/picpak.py --card karte.json --theme gelb -o karte.png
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
W, H, PAD, LINE = 400, 300, 8, 18
GLYPH_Y, STRIKE_Y, UNDERLINE_Y = 1, 9, 14
KIND_TILE = {"status": 4, "result": 2, "question": 8, "error": 3}
LAYOUTS = {"day", "day-summary"}   # day-summary nur noch als Altlast (Spec 041: wie day in Phase abend)

# Ankerfarben des Rahmens; Reihenfolge = Palettenindex im PNG
BLACK, WHITE, RED, YELLOW = "#000", "#fff", "#f00", "#ff0"
PALETTE = {BLACK: (0, 0, 0), WHITE: (255, 255, 255), RED: (255, 0, 0), YELLOW: (255, 255, 0)}
INDEX = {c: i for i, c in enumerate(PALETTE)}
# Erlaubte Textfarben und ihre Hintergründe: schwarz auf weiß/gelb, weiß auf rot/schwarz
TEXT_ON = {BLACK: {WHITE, YELLOW}, WHITE: {RED, BLACK}}

# Themes (Spec 021): Rolle → Farbe. *_fg sind Textfarben auf der Fläche davor.
THEMES = {
    "rot": {"block": RED, "today": RED, "today_fg": WHITE, "stamp": RED, "hatch": RED, "icon": RED,
            "rule": BLACK, "next": YELLOW, "next_fg": BLACK, "head": RED, "accent": RED},
    "gelb": {"block": BLACK, "today": YELLOW, "today_fg": BLACK, "stamp": RED, "hatch": BLACK, "icon": BLACK,
             "rule": BLACK, "next": YELLOW, "next_fg": BLACK, "head": BLACK, "accent": BLACK},
}
DEFAULT_THEME = "rot"

# Nutzfläche (Spec 021): 16 px Rand, 368×268
MARGIN = 16
X0, Y0, X1, Y1 = MARGIN, MARGIN, W - MARGIN, H - MARGIN

# Zellen im Tileset std (1-basiert, assets/tilemap/std.json), wie TILE in render.js
BOX_OPEN, BOX_DONE, DSL_MAX = 10, 11, 8
PHASE = {"morgen": 14, "mittag": 15, "abend": 16, "nacht": 17}
HATCH, SLANT, NOW = 18, 19, 23


def digit_cell(d: int) -> int:
    return 25 + 24 * (d // 4) + 2 * (d % 4)


# Layout der Tages- und Abendkarte, absolute Pixel (Begründung: specs/021-picpak-farbe/plan.md)
DAY = {"BLOCK_W": 96, "BLOCK_H": 60, "WEEK_X": 132, "WEEK_CW": 22, "RIGHT_X": 292, "RIGHT_W": 92,
       "BAND_Y": 76, "SEC1": 81, "ROW": 18, "ROW_TIGHT": 16, "ROW_X": 44, "GAP": 2, "FOOT_Y": 264, "FOOT_H": 20}
ROWS_MIN = 3     # fest 3 + 3 Listenzeilen der Layout-Karten (Spec 032)
NOW_ROWS = 2     # Zeilen „Gerade dran“ (day.now, nur Tageskarte); mit ihnen Zeilenhöhe ROW_TIGHT
HEAD_H = 24                               # Kopf der Elementkarten
WEEK_LETTERS = "MDMDFSS"


def theme_name(theme: str | None = None) -> str:
    """Theme oder Standard: PDC_PICPAK_THEME, sonst rot. Unbekannte Namen → Standard."""
    if theme in THEMES:
        return theme
    env = (os.environ.get("PDC_PICPAK_THEME") or "").strip().lower()
    return env if env in THEMES else DEFAULT_THEME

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
    """Palettenbild (vier Ankerfarben) mit Clip-Rechteck; nur ganzzahlige Rechtecke und Bitmaps.

    texts protokolliert jede Textstelle als (Farbe, Rechteck im Clip) für den Farbtest (Spec 021).
    """

    def __init__(self, w: int = W, h: int = H):
        self.img = Image.new("P", (w, h), INDEX[WHITE])
        self.img.putpalette([v for rgb in PALETTE.values() for v in rgb])
        self.clip = (0, 0, w, h)
        self.stack: list[tuple] = []
        self.texts: list[tuple[str, tuple[int, int, int, int]]] = []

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
            self.img.paste(INDEX[color], box)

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
        self.img.paste(INDEX[color], box, mask)

    def note_text(self, color, x, y, w, h):
        box = self._box(int(x), int(y), int(w), int(h))
        if box:
            self.texts.append((color, box))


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
    c.note_text(color, js_round(x), y, cx - js_round(x), f.sheet.ch)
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


def clip_words(s: str, w, bold: bool, n: int) -> list[str]:
    """Satz auf höchstens n Zeilen der Breite w, Umbruch und Kürzung („…“) an Wortgrenzen (Nachtrag 02.12.)."""
    f = font_for(bold)
    words, lines, i = [x for x in re.split(r" +", s) if x], [], 0
    while i < len(words) and len(lines) < n:
        cur = ""
        while i < len(words):
            cand = f"{cur} {words[i]}" if cur else words[i]
            if f.measure(cand) <= w:
                cur, i = cand, i + 1
            elif not cur:
                cur, i = fit(words[i], w, bold), i + 1
                break
            else:
                break
        lines.append(cur)
    if i < len(words) and lines and not lines[-1].endswith("…"):
        last = lines[-1]
        while f.measure(f"{last}…") > w and " " in last:
            last = last[:last.rindex(" ")]
        lines[-1] = fit(last.rstrip(",;:") + "…", w, bold)
    return lines


def now_lines(day: dict) -> list[dict]:
    """GERADE DRAN als ein Satz (``cards.now_sentence``) auf höchstens ``NOW_ROWS`` Zeilen."""
    s = bare(cardlib.now_sentence(day.get("now")))
    return [{"s": t} for t in clip_words(s, X1 - 8 - DAY["ROW_X"], False, NOW_ROWS)] if s else []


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




# ---------- Layout-Karten (Spec 013, eigenes Layout und Zeilenregel Spec 021) ----------

def day_rows(a: int, b: int) -> tuple[int, int]:
    """Zeilen der oberen und unteren Liste: fest je bis zu 3 (Spec 032, ersetzt die Regel aus Spec 026)."""
    return min(a, ROWS_MIN), min(b, ROWS_MIN)


def big_number(c: Canvas, s: str, x, y, color):
    for ch in s:
        if "0" <= ch <= "9":
            base = digit_cell(int(ch))
            for dy in range(3):
                for dx in range(2):
                    tile(c, base + dy * 8 + dx, x + dx * 16, y + dy * 16, color)
        x += 24


def day_head(c: Canvas, day: dict, th: dict):
    cal = day.get("cal") if isinstance(day.get("cal"), dict) else {}
    c.fill(X0, Y0, DAY["BLOCK_W"], DAY["BLOCK_H"], th["block"])
    for k in range(4):
        tile(c, SLANT + k, X0 + DAY["BLOCK_W"], Y0 + k * 16, th["block"])
    dnum = js_int(cal.get("d"))
    d = f"{dnum:02d}" if dnum is not None else ""   # immer zweistellig (Nachtrag 01.12.)
    big_number(c, d, X0 + (18 if len(d) == 1 else 6), Y0 + 6, WHITE)
    c.fill(X0 + 60, Y0 + 8, 28, 20, WHITE)
    txt(c, cal.get("wd") or "", X0 + 66, Y0 + 10, BLACK, True)
    txt(c, cal.get("mon") or "", X0 + 60, Y0 + 34, WHITE, True)

    days = cal.get("days") if isinstance(cal.get("days"), list) else []
    week = day.get("week") if isinstance(day.get("week"), list) else []
    today = js_int(cal.get("today"))
    cw = DAY["WEEK_CW"]
    for i in range(7):
        x = DAY["WEEK_X"] + i * cw
        on = today == i
        col = th["today_fg"] if on else BLACK
        if on:
            c.fill(x, Y0 + 2, cw - 2, 52, th["today"])
        txt(c, WEEK_LETTERS[i], x + (cw - 2 - 8) // 2, Y0 + 4, col, True)
        n = js_str(days[i])[:2].rjust(2, "0") if i < len(days) else ""
        txt(c, n, x + js_round((cw - 2 - len(n) * 8) / 2), Y0 + 22, col, False)
        k = max(0, min(3, math.floor(js_num(week[i]) if i < len(week) else 0)))
        x0 = x + js_round((cw - 2 - (k * 6 - 2)) / 2)
        for j in range(k):
            c.fill(x0 + j * 6, Y0 + 44, 4, 4, col)
        if i < 6 and not on and (today is None or i + 1 != today):
            c.fill(x + cw - 1, Y0 + 6, 1, 44, BLACK)

    rx, rw = DAY["RIGHT_X"], DAY["RIGHT_W"]
    if day.get("daytype"):
        stamp = fit(js_str(day["daytype"]).upper(), rw - 26, True)
        c.fill(rx, Y0 + 2, text_width(stamp, True) + 6, 18, th["stamp"])
        txt(c, stamp, rx + 3, Y0 + 3, WHITE, True)
    phase = day.get("phase")
    tile(c, PHASE.get(phase, PHASE["mittag"]) if isinstance(phase, str) else PHASE["mittag"], X1 - 16, Y0 + 3,
         th["icon"])
    for i, line in enumerate(wrap(day.get("theme") or "", rw, True, 2)):
        txt(c, line, rx, Y0 + 22 + i * 16, BLACK, True)

    for x in range(X0, X1, 16):
        tile(c, HATCH, x, DAY["BAND_Y"], th["hatch"])


def day_section(c: Canvas, y, cell, title, th: dict):
    tile(c, cell, X0 + 4, y, th["icon"])
    x = txt(c, title, X0 + 26, y, BLACK, True) + 6
    c.fill(x, y + 8, X1 - 4 - x, 1, th["rule"])


def row_y(sec, i, row=DAY["ROW"]):
    return sec + row + i * row


def legacy_day(card: dict) -> dict:
    """Spec 041: alte Ergebniskarte (``day-summary``, ungeprüft) wie die Tageskarte im Abschluss zeichnen."""
    if card.get("layout") != "day-summary":
        return card
    day = card.get("day") if isinstance(card.get("day"), dict) else {}
    return {**card, "layout": "day", "day": {**day, "phase": "abend", "done": day.get("done") or [],
                                             "postponed": day.get("postponed") or []}}


def draw_closing(c: Canvas, day: dict, th: dict, entries) -> int:
    """Spec 041: Abschluss am Abend: nächster Termin als eine Zeile (Symbol, ohne Kopf), ERLEDIGT, VERSCHOBEN,
    GERADE DRAN. Zeilen nach ``cards.closing_rows``; Rückgabe: Zahl der nicht gezeigten Einträge."""
    events, done, later = entries(day.get("events")), entries(day.get("done")), entries(day.get("postponed"))
    now = now_lines(day)
    ne, nd, np_ = cardlib.closing_rows(len(events), len(done), len(later))
    hidden = len(events) - ne + len(done) - nd + len(later) - np_
    row = DAY["ROW_TIGHT"] if now or ne else DAY["ROW"]
    rx, hint_x, box_x = DAY["ROW_X"], X0 + 10, X0 + 6
    y = DAY["SEC1"]
    for e in events[:ne]:
        c.fill(X0 + 4, y, X1 - X0 - 8, row, th["next"])
        tile(c, 4, X0 + 4, y, th["next_fg"])
        x = txt(c, fit(e["time"], 64, True), X0 + 26, y, th["next_fg"], True) if e.get("time") else X0 + 26
        tx = max(x + 12, X0 + 74)
        txt(c, fit(e.get("s"), X1 - 8 - tx, False), tx, y, th["next_fg"], False)
        y += row + DAY["GAP"]
    day_section(c, y, 2, "ERLEDIGT", th)
    if not nd:
        txt(c, "Nichts erledigt", hint_x, row_y(y, 0, row), BLACK, False)
    for i, r in enumerate(done[:nd]):
        ry = row_y(y, i, row)
        checkbox(c, True, box_x, ry, BLACK)
        txt(c, fit(r.get("s"), X1 - 4 - rx, False), rx, ry, BLACK, False)
    y += row + max(nd, 1) * row + DAY["GAP"]
    day_section(c, y, 4, "VERSCHOBEN", th)
    if not np_:
        txt(c, "Nichts verschoben", hint_x, row_y(y, 0, row), BLACK, False)
    for i, r in enumerate(later[:np_]):
        ry = row_y(y, i, row)
        checkbox(c, False, box_x, ry, BLACK)
        to = fit(r["to"], 64, True) if r.get("to") else ""
        tw = text_width(to, True) if to else 0
        if to:
            txt(c, to, X1 - 6 - tw, ry, BLACK, True)
        txt(c, fit(r.get("s"), X1 - 6 - rx - (tw + 8 if tw else 0), False), rx, ry, BLACK, False)
    if now:
        y += row + max(np_, 1) * row + DAY["GAP"]
        draw_now(c, y, now, row, th)
    return hidden


def draw_now(c: Canvas, sec: int, now: list, row: int, th: dict):
    """Abschnitt GERADE DRAN (Spec 032; Nachtrag 02.12.): ein Satz über bis zu 2 Zeilen, ohne Aufzählungszeichen."""
    rx = DAY["ROW_X"]
    day_section(c, sec, NOW, "GERADE DRAN", th)
    for i, r in enumerate(now):
        txt(c, fit(r.get("s"), X1 - 8 - rx, False), rx, row_y(sec, i, row), BLACK, False)


def draw_layout(c: Canvas, card: dict, th: dict) -> int:
    """Tageskarte, am Abend mit Abschluss (Spec 041); Rückgabe: Zahl der nicht gezeigten Einträge."""
    card = legacy_day(card)
    day = card.get("day") if isinstance(card.get("day"), dict) else {}

    def entries(a):
        return [r for r in a if isinstance(r, dict)] if isinstance(a, list) else []

    day_head(c, day, th)
    if cardlib.is_closing(day):
        return draw_closing(c, day, th, entries)
    top, bottom = entries(day.get("events")), entries(day.get("todos"))
    now = now_lines(day)
    nx, ny = day_rows(len(top), len(bottom))
    row = DAY["ROW_TIGHT"] if now else DAY["ROW"]
    sec1 = DAY["SEC1"]
    sec2 = sec1 + row + max(nx, 1) * row + DAY["GAP"]
    hidden = len(top) - nx + len(bottom) - ny
    rx, hint_x, box_x = DAY["ROW_X"], X0 + 10, X0 + 6
    day_section(c, sec1, 4, "TERMINE", th)
    if not nx:
        txt(c, "Keine Termine mehr", hint_x, row_y(sec1, 0, row), BLACK, False)
    for i, e in enumerate(top[:nx]):
        y = row_y(sec1, i, row)
        col = th["next_fg"] if i == 0 else BLACK
        if i == 0:   # gedrängt ab y, sonst schnitte die Markierung das Icon des Abschnitts an
            c.fill(X0 + 4, y if now else y - 1, X1 - X0 - 8, row, th["next"])
        x = txt(c, fit(e["time"], 64, True), hint_x, y, col, True) if e.get("time") else hint_x
        tx = max(x + 12, X0 + 74)
        txt(c, fit(e.get("s"), X1 - 8 - tx, False), tx, y, col, False)
    day_section(c, sec2, BOX_DONE, "TO-DO", th)
    if not ny:
        txt(c, "Nichts offen", hint_x, row_y(sec2, 0, row), BLACK, False)
    for i, it in enumerate(bottom[:ny]):
        y = row_y(sec2, i, row)
        done = bool(it.get("done"))
        checkbox(c, done, box_x, y, BLACK)
        s = fit(it.get("s"), X1 - 8 - rx, False)
        txt(c, s, rx, y, BLACK, False)
        if done:
            c.fill(rx, y + 8, text_width(s, False), 1, BLACK)
    if now:   # Gerade dran (Spec 032)
        draw_now(c, sec2 + row + max(ny, 1) * row + DAY["GAP"], now, row, th)
    return hidden


def footer(c: Canvas, info: str, th: dict | None = None, stamp: str = ""):
    """Fußzeile der Layout-Karten: links „+n weitere“, rechts optional „Stand HH:MM“ (Spec 036, nur beim Upload)."""
    th = th or THEMES[DEFAULT_THEME]
    fy, fh = DAY["FOOT_Y"], DAY["FOOT_H"]
    c.fill(X0, fy, X1 - X0, fh, WHITE)
    c.fill(X0, fy, X1 - X0, 1, th["rule"])
    c.save()
    c.clip_rect(X0, fy, X1 - X0, fh)
    draw_rich(c, info, X0 + PAD, fy + 2, 1000, BLACK)
    if stamp:
        txt(c, stamp, X1 - PAD - text_width(stamp, False), fy + 2, BLACK, False)
    c.restore()


# ---------- Elementkarten ----------

def draw_elements(c: Canvas, card: dict, th: dict):
    top, left, width = Y0 + HEAD_H, X0 + PAD, X1 - X0 - 2 * PAD
    c.save()
    c.clip_rect(X0, top, X1 - X0, Y1 - top)
    y = top + 6
    for e in card.get("elements") or []:
        if not isinstance(e, dict):
            continue
        t = e.get("t")
        if t == "text":
            n = draw_rich(c, e.get("s") or "", left, y, width, BLACK)
            y += max(n * LINE, LINE) + 2
        elif t == "list":
            for it in (e.get("items") or [])[:6]:
                c.fill(left + 2, y + 8, 4, 2, th["accent"])
                c.fill(left + 3, y + 7, 2, 4, th["accent"])
                draw_rich(c, js_str(it), left + 12, y, width - 12, BLACK)
                y += 20
        elif t == "icon":
            icon(c, e.get("tile"), left, y, BLACK)
            y += 20
        elif t == "bar":
            v = max(0.0, min(1.0, js_num(e.get("value"))))
            if e.get("label"):
                draw_rich(c, e["label"], left, y, width, BLACK)
                y += LINE
            c.stroke_rect(left + 0.5, y + 0.5, width - 1, 9, BLACK)
            c.fill(left + 2, y + 2, math.floor((width - 4) * v), 6, th["accent"])
            y += 16
        elif t == "kv":
            draw_rich(c, js_str(e.get("k") or ""), left, y, width / 2, BLACK)
            val = js_str(e.get("val") or "")
            plain(c, val, X1 - PAD - text_width(val, True), y + GLYPH_Y, BLACK, True)
            y += 20
        elif t == "sep":
            c.fill(left, y + 4, width, 1, th["rule"])
            y += 10
        elif t == "checklist":
            for it in (e.get("items") or [])[:6]:
                it = it if isinstance(it, dict) else {}
                done = bool(it.get("done"))
                checkbox(c, done, left, y + 2, BLACK)
                draw_rich(c, it.get("s") or "", left + 20, y + 2, width - 20, BLACK, strike=done)
                y += 22
    c.restore()

    # Kopf: Fläche in Theme-Farbe, Icon auf weißem Rechteck mit abgeschnittenen Ecken, Titel fett weiß
    c.fill(X0, Y0, X1 - X0, HEAD_H, th["head"])
    c.save()
    c.clip_rect(X0 + 28, Y0, X1 - PAD - X0 - 28, HEAD_H)
    draw_rich(c, f"*{card.get('title') or ''}*", X0 + 28, Y0 + 4, 1000, WHITE)
    c.restore()
    c.fill(X0 + 6, Y0 + 3, 16, 18, WHITE)
    c.fill(X0 + 5, Y0 + 4, 18, 16, WHITE)
    kind = card.get("kind")
    icon(c, KIND_TILE.get(kind, 1) if isinstance(kind, str) else 1, X0 + 6, Y0 + 4, BLACK)


# ---------- Einstieg ----------

def render_canvas(card: dict | None, theme: str | None = None, stamp: str = "") -> Canvas:
    """``stamp``: Text rechts in der Fußzeile der Layout-Karten, z. B. „Stand 13:00“ (Spec 036)."""
    th = THEMES[theme_name(theme)]
    c = Canvas()
    if not isinstance(card, dict):
        centered(c, "Keine Karte", 142, True)
    elif card.get("layout") in LAYOUTS:
        hidden = draw_layout(c, card, th)
        day = card.get("day") if isinstance(card.get("day"), dict) else {}
        more = js_int(day.get("more"))
        n = (more if more and more > 0 else 0) + hidden
        footer(c, f"+{n} weitere" if n > 0 else "", th, stamp)
    else:
        draw_elements(c, card, th)
    return c


def render(card: dict | None, theme: str | None = None, stamp: str = "") -> Image.Image:
    """Karte (wie vom Server geprüft) → Palettenbild 400×300 mit vier Farben."""
    return render_canvas(card, theme, stamp).img


def render_png(card: dict | None, theme: str | None = None, stamp: str = "") -> bytes:
    buf = io.BytesIO()
    render(card, theme, stamp).save(buf, "PNG")
    return buf.getvalue()


def profile_name(name: str) -> str | None:
    return ALIASES.get(name)


def update_fixtures() -> list[Path]:
    out = []
    for old in FIXTURES.glob("*.png"):
        old.unlink()
    for src in sorted(FIXTURES.glob("*.json")):
        card = json.loads(src.read_text(encoding="utf-8"))
        for theme in THEMES:
            dst = src.with_name(f"{src.stem}-{theme}.png")
            dst.write_bytes(render_png(card, theme))
            out.append(dst)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Karte im Profil picpak-400x300 als PNG (vier Farben) zeichnen.")
    ap.add_argument("--profile", default=PROFILE, help="Kartenprofil (nur picpak-400x300)")
    ap.add_argument("--theme", help=f"Farbvariante: {', '.join(THEMES)} (Standard PDC_PICPAK_THEME, sonst "
                                    f"{DEFAULT_THEME})")
    ap.add_argument("--card", help="Karte als JSON-Datei oder - für die Standardeingabe")
    ap.add_argument("-o", "--output", help="Ziel-PNG")
    ap.add_argument("--update-fixtures", action="store_true", help="Referenzbilder der Tests neu schreiben")
    args = ap.parse_args(argv)
    if not profile_name(args.profile):
        print(f"Unbekanntes Profil: {args.profile} (nur {PROFILE})", file=sys.stderr)
        return 2
    if args.theme is not None and args.theme not in THEMES:
        print(f"Unbekanntes Theme: {args.theme} (nur {', '.join(THEMES)})", file=sys.stderr)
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
    Path(args.output).write_bytes(render_png(result[0], args.theme))
    return 0


if __name__ == "__main__":
    sys.exit(main())
