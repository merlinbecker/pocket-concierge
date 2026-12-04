"""Gewöhnliche Karten (`elements`, `choices`) als Fenster bzw. ganzflächig (Spec 042, plan.md Entscheidung 4).

Inhalt wie `server/web/render.js` (Elemente text, list, icon, bar, kv, sep, checklist; höchstens 6 Einträge je
Liste). `choices` stehen als Zeilen im Fenster und sind Fokusziele mit `choose` (Entscheidung 01.12.), eine Auswahl
mit `action: close` ist ein Fokusziel `close` und ersetzt die Zeile „Zurück“ (Spec 052).
"""
from __future__ import annotations

from .grid import ACCENT, ACCENT_AREA, INVERT, NORMAL, Raster
from .tilemap import bare, fit, rich_wrap, runs, to_str

KIND_ICON = {"status": "clock", "result": "check", "question": "question", "error": "error"}
MAX_ITEMS = 6
MAX_ROWS = 64            # Inhaltszeilen eines Fensters, danach „…“


def _num(v) -> float:
    try:
        return float(v) if not isinstance(v, bool) else 0.0
    except (TypeError, ValueError):
        return 0.0


class Rows:
    """Inhalt zeilenweise sammeln; jede Zeile ist eine Funktion (raster, y, x0, breite)."""

    def __init__(self, width: int):
        self.width = width
        self.rows: list = []

    def add(self, fn) -> None:
        self.rows.append(fn)


def content(card: dict, width: int, interactive: bool, rich_line) -> Rows:
    out = Rows(width)
    for e in card.get("elements") or []:
        if not isinstance(e, dict):
            continue
        t = e.get("t")
        if t == "text":
            for line in rich_wrap(e.get("s") or "", width) or [[]]:
                out.add(lambda r, y, x, w, line=line: r.rich(x, y, line))
        elif t == "list":
            for it in (e.get("items") or [])[:MAX_ITEMS]:
                line = rich_line(to_str(it), width - 2)
                out.add(lambda r, y, x, w, line=line: (r.text(x, y, "•"), r.rich(x + 2, y, line)))
        elif t == "icon":
            out.add(lambda r, y, x, w, n=e.get("tile"): r.glyph(x, y, r.tm.icon(n)))
        elif t == "bar":
            if e.get("label"):
                line = rich_line(to_str(e["label"]), width)
                out.add(lambda r, y, x, w, line=line: r.rich(x, y, line))
            v = max(0.0, min(1.0, _num(e.get("value"))))
            out.add(lambda r, y, x, w, v=v: bar(r, x, y, w, v))
        elif t == "kv":
            k = rich_line(to_str(e.get("k")), width // 2)
            val = bare(e.get("val"))

            def kv(r, y, x, w, k=k, val=val):
                r.rich(x, y, k)
                r.right(y, fit(val, w - len(k) - 1), True, end=x + w)
            out.add(kv)
        elif t == "sep":
            out.add(lambda r, y, x, w: r.hline(x, y, w))
        elif t == "checklist":
            for it in (e.get("items") or [])[:MAX_ITEMS]:
                it = it if isinstance(it, dict) else {}
                out.add(lambda r, y, x, w, it=it: check_row(r, x, y, w, it))
    return out


def bar(r: Raster, x: int, y: int, w: int, v: float) -> None:
    inner = max(1, w - 2)
    eighths = round(inner * 8 * v)
    r.glyph(x, y, "bar-left")
    for i in range(inner):
        r.glyph(x + 1 + i, y, f"bar-{max(0, min(8, eighths - 8 * i))}", ACCENT)
    r.glyph(x + 1 + inner, y, "bar-right")


def check_row(r: Raster, x: int, y: int, w: int, it: dict) -> None:
    done = it.get("done") is True
    r.glyph(x, y, "box-done" if done else "box-open")
    r.rich(x + 3, y, _line(it.get("s"), w - 6))
    item = to_str(it.get("id")) or None
    if item is None:
        return
    pend = r.tm.glyph("box-open" if done else "box-pending")[0]
    clock = r.tm.glyph("clock")[0]
    end = x + w
    r.target(y, x, w, a={"action": "uncheck" if done else "check", "item": item},
             p=[[x, y, pend[0]], [x + 1, y, pend[1]], [end - 2, y, clock[0]], [end - 1, y, clock[1]]])


def _line(text, n: int) -> list[tuple[str, bool]]:
    """Eine Zeile mit *fett*, gekürzt mit „…“."""
    line = runs(text)
    while line and line[0][0] == " ":
        line = line[1:]
    if len(line) > n:
        line = line[:max(0, n - 1)] + [("…", line[n - 1][1] if n >= 1 else False)]
    return line


def choices(card: dict) -> list[dict]:
    return [c for c in card.get("choices") or [] if isinstance(c, dict)]


def window_card(r_new, card: dict) -> Raster:
    """Fenster mit Rahmen, Titelzeile, Inhalt, Auswahl und Fußzeile. r_new(w, h) legt das Raster an."""
    prof = r_new(1, 1).prof
    ww = prof.window[0]
    cw = ww - 4
    body = content(card, cw, True, _line)
    rows = list(body.rows)
    ch = choices(card)
    if ch:
        rows.append(None)
        for c in ch:
            label = fit(bare(c.get("label") or c.get("value")), cw - 2)
            value = to_str(c.get("value"))
            # Spec 052: Auswahl mit action close („Okay“) schließt nur, wie „Zurück“
            rows.append(("close" if c.get("action") == "close" else "choose", label, value))
    if prof.back and not any(c.get("action") == "close" for c in ch):
        rows.append(None)
        rows.append(("back", "Zurück", None))
    if len(rows) > MAX_ROWS:
        rows = rows[:MAX_ROWS - 1] + [lambda r, y, x, w: r.text(x, y, "…")]
    h = 2 + max(1, len(rows)) + 2
    r = r_new(ww, h)
    r.window = True
    r.fix = [2, 2]
    # Rahmen
    r.glyph(0, 0, "frame-tl")
    r.hline(1, 0, ww - 2, "frame-t")
    r.glyph(ww - 1, 0, "frame-tr")
    for y in range(1, h - 1):
        r.glyph(0, y, "frame-l")
        r.glyph(ww - 1, y, "frame-r")
    r.glyph(0, h - 1, "frame-bl")
    r.hline(1, h - 1, ww - 2, "frame-b")
    r.glyph(ww - 1, h - 1, "frame-br")
    # Titelzeile
    r.fill(1, 1, ww - 2, 1, INVERT)
    kind = card.get("kind")
    r.glyph(2, 1, KIND_ICON.get(kind, "info") if isinstance(kind, str) else "info", NORMAL)
    r.rich(5, 1, [(c, True) for c, _ in _line(card.get("title"), ww - 7)], INVERT)
    # Inhalt
    for i, row in enumerate(rows):
        y = 2 + i
        if row is None:
            continue
        if isinstance(row, tuple):
            kind_, label, value = row
            r.text(3, y, "← " + label if kind_ == "back" else "→ " + label)
            if kind_ == "choose":
                r.target(y, 1, ww - 2, a={"action": "choose", "value": value})
            else:
                r.target(y, 1, ww - 2, close=True)
        else:
            row(r, y, 2, cw)
    if prof.hint:
        r.text(2, h - 2, fit(prof.hint if (ch or prof.back) else prof.hint.split(" · ")[-1], cw))
    return r


def full_card(r: Raster, card: dict) -> None:
    """Ohne Fenster (PicPak): Kopf über die volle Breite wie heute (Spec 021), Inhalt darunter, ohne Auswahl."""
    r.fill(0, 0, r.w, 1, ACCENT_AREA)
    kind = card.get("kind")
    r.glyph(1, 0, KIND_ICON.get(kind, "info") if isinstance(kind, str) else "info", NORMAL)
    r.rich(4, 0, [(c, True) for c, _ in _line(card.get("title"), r.w - 5)], ACCENT_AREA)
    body = content(card, r.w - 2, False, _line)
    for i, row in enumerate(body.rows[:r.h - 1]):
        row(r, 1 + i, 1, r.w - 2)
