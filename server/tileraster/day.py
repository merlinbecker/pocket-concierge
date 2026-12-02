"""Tageskarte und Abschluss-Ansicht als Raster (Spec 042, plan.md Entscheidung 3; Spec 013, 032, 041).

Inhalt und Reihenfolge wie `server/picpak.py` und `server/web/render.js`, aber auf Zellen zu 8×16:
Kopf (Datumsblock, Woche, Stempel, Phase, Thema), Schraffur, TERMINE (3), TO-DO (3), GERADE DRAN (ein Satz, PicPak bis zu 2 Zeilen),
Fußzeile mit Statusfeld und „+n weitere“. Am Abend mit `done`/`postponed`: Abschluss-Ansicht.
"""
from __future__ import annotations

from .grid import ACCENT, ACCENT_AREA, MARKED, NORMAL, TODAY, Raster
from .tilemap import bare, fit, to_str, wrap

ROWS = 3                 # Einträge je Liste (Spec 032)
CLOSING_EVENTS = 1       # Abschluss: höchstens ein Termin (Spec 041)
WEEK_LETTERS = "MDMDFSS"
PHASE = {"morgen": "phase-morning", "mittag": "phase-noon", "abend": "phase-evening", "nacht": "phase-night"}

# Lage je Profil: Woche als Raster (3 Zeilen) oder als eine Zeile (R1); erste Zeile nach dem Kopf;
# Zeile der Fußzeile; Linie über der Fußzeile (None = keine, Playdate hat dafür keine Zeile frei);
# Zeilen für den Satz unter GERADE DRAN (Nachtrag 02.12.: PicPak hat Platz für zwei)
LAYOUT = {
    "playdate-400x240": {"week": "grid", "right": 36, "hatch": 3, "sec": 4, "foot": 14, "rule": None, "time_x": 7,
                         "now": 1},
    "picpak-400x300": {"week": "grid", "right": 36, "hatch": 3, "sec": 4, "foot": 16, "rule": 15, "time_x": 7,
                       "now": 2},
    "r1-240x282": {"week": "row", "right": 15, "hatch": 4, "sec": 5, "foot": 16, "rule": 15, "time_x": 0, "now": 1},
}


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _rows(a) -> list[dict]:
    return [r for r in a if isinstance(r, dict)] if isinstance(a, list) else []


def is_closing(card: dict, day: dict) -> bool:
    """Spec 041: Phase abend mit done/postponed; übergangsweise auch das alte Layout day-summary."""
    if card.get("layout") == "day-summary":
        return True
    return day.get("phase") == "abend" and ("done" in day or "postponed" in day)


def head(r: Raster, day: dict, lay: dict) -> None:
    cal = day.get("cal") if isinstance(day.get("cal"), dict) else {}
    # Datumsblock 12×3, Datum immer zweistellig
    r.fill(0, 0, 12, 3, ACCENT_AREA)
    d = _int(cal.get("d"))
    if d is not None and 0 <= d <= 99:
        for i, ch in enumerate(f"{d:02d}"):
            r.glyph(1 + 3 * i, 0, f"digit-{ch}", ACCENT_AREA)
    # Nachtrag 02.12.: Wochentag wie der Monat, hell auf der Fläche, ohne eigenen Kasten
    r.text(8, 0, fit(bare(cal.get("wd")), 3), True, ACCENT_AREA, 3)
    r.text(8, 1, fit(bare(cal.get("mon")), 3), True, ACCENT_AREA, 3)
    r.glyph(12, 0, "slant", ACCENT, rows=3)

    days = cal.get("days") if isinstance(cal.get("days"), list) else []
    week = day.get("week") if isinstance(day.get("week"), list) else []
    today = _int(cal.get("today"))
    for i in range(7):
        on = today == i
        num = _int(days[i]) if i < len(days) else None
        n = f"{num:02d}" if num is not None and 0 <= num <= 99 else ""
        k = _int(week[i]) if i < len(week) else 0
        k = max(0, min(3, k or 0))
        st = TODAY if on else NORMAL
        if lay["week"] == "grid":
            x = 15 + 3 * i
            if on:
                r.fill(x, 0, 2, 3, st)
            r.text(x, 0, WEEK_LETTERS[i], True, st)
            r.text(x, 1, n, False, st, 2)
            if k:
                r.glyph(x, 2, f"dots-{k}", st)
        else:   # R1: eine Zeile unter dem Kopf, je Tag 4 Zellen: Buchstabe, Tag, Punkte
            x, y = 1 + 4 * i, 3
            if on:
                r.fill(x, y, 4, 1, st)
            r.text(x, y, WEEK_LETTERS[i], True, st)
            r.text(x + 1, y, n, False, st, 2)
            if k:
                r.glyph(x + 3, y, f"dots-{k}", st)

    rx = lay["right"]
    rw = r.w - rx
    phase = day.get("phase")
    r.glyph(r.w - 2, 0, PHASE.get(phase, "phase-noon") if isinstance(phase, str) else "phase-noon", ACCENT)
    if day.get("daytype"):
        stamp = fit(bare(day["daytype"]).upper(), rw - 4)
        r.fill(rx, 0, len(stamp) + 2, 1, ACCENT_AREA)
        r.text(rx + 1, 0, stamp, True, ACCENT_AREA)
    for i, line in enumerate(wrap(bare(day.get("theme")), rw, 2)):
        r.text(rx, 1 + i, line, True)
    r.hline(0, lay["hatch"], r.w, "hatch", ACCENT)


def section(r: Raster, y: int, icon: str, title: str) -> None:
    r.glyph(0, y, icon, ACCENT)
    x = r.text(3, y, title, True) + 1
    r.hline(x, y, r.w - x)


def event_row(r: Raster, y: int, e: dict, lay: dict, marked: bool, icon: bool = False) -> None:
    st = MARKED if marked else NORMAL
    if marked:
        r.fill(0, y, r.w, 1, st)
    x = 1
    if icon:
        r.glyph(0, y, "clock", st)
        x = 3
    t = fit(bare(e.get("time")), 5)
    if t:
        x = r.text(x, y, t, True, st) + 1
    tx = max(x, lay["time_x"]) if not icon else x
    r.text(tx, y, bare(e.get("s")), False, st, r.w - tx - 1)


def todo_row(r: Raster, y: int, it: dict) -> None:
    done = it.get("done") is True
    r.glyph(0, y, "box-done" if done else "box-open")
    r.text(3, y, bare(it.get("s")), False, NORMAL, r.w - 6)
    item = to_str(it.get("id")) or None
    if item is None:
        return
    pend = r.tm.glyph("box-open" if done else "box-pending")[0]
    clock = r.tm.glyph("clock")[0]
    r.target(y, 0, r.w, a={"action": "uncheck" if done else "check", "item": item},
             p=[[0, y, pend[0]], [1, y, pend[1]], [r.w - 2, y, clock[0]], [r.w - 1, y, clock[1]]])


def now_sentence(now) -> str:
    """GERADE DRAN als ein Satz (Nachtrag 02.12.): Text bleibt, wie er ist; eine Liste wird verbunden
    („A, B und C“), ohne Aufzählungszeichen."""
    if isinstance(now, str):
        return bare(now)
    parts = [bare(x.get("s") if isinstance(x, dict) else x) for x in now] if isinstance(now, list) else []
    parts = [p for p in parts if p]
    parts = [p.rstrip(".;,") for p in parts[:-1]] + parts[-1:]
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " und " + parts[-1]


def clip_words(s: str, n: int, lines: int) -> list[str]:
    """Höchstens ``lines`` Zeilen zu ``n`` Zeichen, Umbruch an Wortgrenzen; was nicht passt, endet mit „…“ hinter
    dem letzten ganzen Wort (nur ein überlanges Wort wird darin gekürzt)."""
    words, out, i = s.split(), [], 0
    while i < len(words) and len(out) < lines:
        cur = ""
        while i < len(words):
            cand = f"{cur} {words[i]}" if cur else words[i]
            if len(cand) <= n:
                cur, i = cand, i + 1
            elif not cur:
                cur, i = fit(words[i], n), i + 1
                break
            else:
                break
        out.append(cur)
    if i < len(words) and out and not out[-1].endswith("…"):
        last = out[-1]
        while len(last) + 1 > n and " " in last:
            last = last.rsplit(" ", 1)[0]
        out[-1] = fit(last.rstrip(",;:") + "…", n)
    return out


def now_rows(r: Raster, y: int, day: dict, lines: int = 1) -> None:
    """GERADE DRAN (Spec 032; Nachtrag 02.12.): Überschrift und ein Satz darunter, ohne Aufzählungszeichen."""
    text = now_sentence(day.get("now"))
    if not text:
        return
    section(r, y, "now", "GERADE DRAN")
    for i, line in enumerate(clip_words(text, r.w - 2, lines)):
        r.text(1, y + 1 + i, line, n=r.w - 2)


def day_card(r: Raster, card: dict, stamp: str = "") -> None:
    day = card.get("day") if isinstance(card.get("day"), dict) else {}
    lay = LAYOUT[r.prof.name]
    head(r, day, lay)
    y = lay["sec"]
    hidden = 0
    if is_closing(card, day):
        events = _rows(day.get("events"))
        done, later = _rows(day.get("done")), _rows(day.get("postponed"))
        ne = min(len(events), CLOSING_EVENTS)
        cap = ROWS - 1 if ne else ROWS
        nd, nl = min(len(done), cap), min(len(later), cap)
        hidden = len(events) - ne + len(done) - nd + len(later) - nl
        for e in events[:ne]:
            event_row(r, y, e, lay, True, icon=True)
            y += 1
        section(r, y, "check", "ERLEDIGT")
        if not nd:
            r.text(1, y + 1, "Nichts erledigt")
        for i, it in enumerate(done[:nd]):
            r.glyph(0, y + 1 + i, "box-done")
            r.text(3, y + 1 + i, bare(it.get("s")), n=r.w - 4)
        y += 1 + max(nd, 1)
        section(r, y, "clock", "VERSCHOBEN")
        if not nl:
            r.text(1, y + 1, "Nichts verschoben")
        for i, it in enumerate(later[:nl]):
            yy = y + 1 + i
            r.glyph(0, yy, "box-open")
            to = fit(bare(it.get("to")), 8)
            end = r.right(yy, to, True, end=r.w - 1) - 1 if to else r.w - 1
            r.text(3, yy, bare(it.get("s")), n=end - 3)
    else:
        events, todos = _rows(day.get("events")), _rows(day.get("todos"))
        hidden = max(0, len(events) - ROWS) + max(0, len(todos) - ROWS)
        section(r, y, "clock", "TERMINE")
        if not events:
            r.text(1, y + 1, "Keine Termine mehr")
        for i, e in enumerate(events[:ROWS]):
            event_row(r, y + 1 + i, e, lay, i == 0)
        y += 1 + ROWS
        section(r, y, "box-done", "TO-DO")
        if not todos:
            r.text(1, y + 1, "Nichts offen")
        for i, it in enumerate(todos[:ROWS]):
            todo_row(r, y + 1 + i, it)
    now_rows(r, lay["sec"] + 2 * (1 + ROWS), day, lay["now"])
    more = (_int(day.get("more")) or 0)
    more = (more if more > 0 else 0) + hidden
    footer(r, lay, f"+{more} weitere" if more else "", stamp)


def footer(r: Raster, lay: dict, more: str, stamp: str) -> None:
    fy = lay["foot"]
    if lay["rule"] is not None:
        r.hline(0, lay["rule"], r.w, "rule-bottom")
    if r.prof.interactive:
        x = r.right(fy, more) if more else r.w
        end = r.right(fy, stamp, end=x - 1) if stamp else x
        r.st = [fy, 0, max(0, end - 1)]
    else:
        r.text(0, fy, more)
        if stamp:
            r.right(fy, fit(bare(stamp), r.w - len(more) - 1))
