"""Prüfung von Karten: Adapter „Kartenprofil 400×240“ (Karten-DSL v1, Stand 1.4, docs/karten-dsl.md).

Alles, was ein Agent schickt, läuft hier durch. Gültiges bleibt, Kaputtes wird repariert,
Unbrauchbares wird zur Textkarte. Keine Funktion hier wirft bei schlechten Eingaben.
"""
import datetime as dt
import json
import logging
import re

log = logging.getLogger("pdc.cards")

VERSION = 1
KINDS = {"status", "result", "question", "error"}
MAX_TITLE = 30
MAX_TEXT = 120
MAX_LINE = 40
MAX_ITEMS = 6
MAX_ELEMENTS = 12
MAX_CHOICES = 4
MAX_LABEL = 24
MAX_CARDS = 5
MAX_KV = 20
MAX_TOPIC = 24
KEY_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏ -‮﻿]")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")
DEFAULT_CHOICE = {"label": "OK", "value": "ok"}

# Layout-Karten (Spec 013, DSL 1.3): Agent liefert Daten in `day`, der Renderer gestaltet. Seit Spec 041 (DSL 1.9)
# gibt es nur noch `day`; der Abschluss am Abend ist dieselbe Karte in Phase `abend` mit `done`/`postponed`.
LAYOUTS = {"day": ("Heute", "heute")}
LEGACY_LAYOUTS = {"day-summary"}   # Spec 041: angenommen als `day` mit Phase `abend`, mit Hinweis
PHASES = {"morgen": "morgen", "mittag": "mittag", "abend": "abend", "nacht": "nacht",
          "morning": "morgen", "noon": "mittag", "midday": "mittag", "afternoon": "mittag",
          "evening": "abend", "night": "nacht"}
PHASE_LABEL = {"morgen": "Morgen", "mittag": "Mittag", "abend": "Abend", "nacht": "Nacht"}
DAYTYPES = {"urlaub": "urlaub", "arbeit": "arbeit", "frei": "frei",
            "vacation": "urlaub", "holiday": "urlaub", "work": "arbeit", "off": "frei", "free": "frei"}
WEEKDAYS = ["MO", "DI", "MI", "DO", "FR", "SA", "SO"]
MONTHS = ["JAN", "FEB", "MÄR", "APR", "MAI", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEZ"]
MAX_DAY_ROWS = 3    # gezeigte Einträge je Liste in allen Profilen und in den Rückfall-elements (Spec 032)
MAX_DAY_KEEP = 7    # Einträge je Liste, die der Server behält (Rest zählt in „+n weitere“, Spec 026)
MAX_NOW = 2         # day.now „Gerade dran“: höchstens 2 Einträge (Spec 032)
MAX_NOW_LEN = 40    # … je höchstens 40 Zeichen
MAX_THEME = 24
MAX_THEME_WORDS = 3
MAX_TIME = 8
MAX_MORE = 999
CLOSING_EVENTS = 1  # Spec 041: im Abschluss höchstens der nächste Termin (Abschnitt fehlt ohne Termine)


def clean(value, limit: int) -> str:
    """Text ohne Steuerzeichen und Emojis, Leerraum zusammengefasst, gekürzt mit „…“."""
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value) if isinstance(value, (int, float)) else ""
    s = _EMOJI.sub("", _CTRL.sub(" ", value))
    s = re.sub(r"\s+", " ", s).strip()
    # unpaarige Formatierungszeichen verwerfen, damit der Text lesbar bleibt
    for mark in "*_":
        if s.count(mark) % 2:
            s = s.replace(mark, "")
    if len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s


class Report:
    """Sammelt Reparaturen einer Sendung für das Protokoll und die Antwort."""

    def __init__(self):
        self.items: list[str] = []

    def add(self, msg: str):
        self.items.append(msg)


def _items(raw, report: Report, name: str) -> list:
    if not isinstance(raw, list):
        report.add(f"{name}: keine Liste")
        return []
    return raw


def _element(e, report: Report):
    if not isinstance(e, dict):
        report.add("Element ohne Objekt entfernt")
        return None
    t = e.get("t")
    if t == "text":
        s = clean(e.get("s"), MAX_TEXT)
        return {"t": "text", "s": s} if s else None
    if t == "list":
        items = [clean(i, MAX_LINE) for i in _items(e.get("items"), report, "list")]
        items = [i for i in items if i]
        if len(items) > MAX_ITEMS:
            rest = len(items) - (MAX_ITEMS - 1)
            items = items[: MAX_ITEMS - 1] + [f"… und {rest} weitere"]
            report.add("list gekürzt")
        return {"t": "list", "items": items} if items else None
    if t == "icon":
        tile = e.get("tile")
        if not isinstance(tile, int) or isinstance(tile, bool) or not 1 <= tile <= 8:
            report.add("icon: ungültiges Tile")
            tile = 1
        return {"t": "icon", "tile": tile}
    if t == "bar":
        v = e.get("value")
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            report.add("bar: Wert keine Zahl")
            v = 0
        out = {"t": "bar", "value": max(0.0, min(1.0, float(v)))}
        label = clean(e.get("label"), MAX_LINE)
        if label:
            out["label"] = label
        return out
    if t == "kv":
        return {"t": "kv", "k": clean(e.get("k"), MAX_KV), "val": clean(e.get("val"), MAX_KV)}
    if t == "sep":
        return {"t": "sep"}
    if t == "checklist":
        out = []
        for n, it in enumerate(_items(e.get("items"), report, "checklist")):
            if isinstance(it, str):
                it = {"s": it}
            if not isinstance(it, dict):
                continue
            s = clean(it.get("s"), MAX_LINE)
            if not s:
                continue
            iid = str(it.get("id", n + 1))
            if not KEY_RE.fullmatch(iid):
                iid = str(n + 1)
            out.append({"id": iid, "s": s, "done": it.get("done") is True})
        if len(out) > MAX_ITEMS:
            report.add(f"checklist gekürzt ({len(out)} Einträge)")
            out = out[:MAX_ITEMS]
        return {"t": "checklist", "items": out} if out else None
    report.add(f"unbekanntes Element entfernt: {clean(t, 20) or '?'}")
    return None


def _rows(raw, report: Report, name: str, extra: tuple = ()) -> tuple[list[dict], int]:
    """Einträge als Text oder {"s", …} → (höchstens MAX_DAY_KEEP bereinigte Einträge, Zahl der überzähligen)."""
    if raw is None:
        return [], 0
    out = []
    for n, it in enumerate(_items(raw, report, name)):
        if isinstance(it, str):
            it = {"s": it}
        if not isinstance(it, dict):
            continue
        s = clean(it.get("s"), MAX_LINE)
        if not s:
            continue
        row = {"s": s}
        for key in extra:
            if key == "id":
                iid = str(it.get("id", n + 1))
                row["id"] = iid if KEY_RE.fullmatch(iid) else str(n + 1)
            elif key == "done":
                row["done"] = it.get("done") is True
            else:
                v = clean(it.get(key), MAX_TIME)
                if v:
                    row[key] = v
        out.append(row)
    if len(out) > MAX_DAY_KEEP:
        report.add(f"{name} gekürzt ({len(out)} Einträge)")
    return out[:MAX_DAY_KEEP], max(0, len(out) - MAX_DAY_KEEP)


def _now(raw, report: Report) -> list[dict]:
    """day.now „Gerade dran“ (Spec 032): Text oder {"s"} → höchstens MAX_NOW Einträge à MAX_NOW_LEN Zeichen."""
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [raw]
    out = []
    for it in _items(raw, report, "day.now"):
        s = clean(it.get("s") if isinstance(it, dict) else it if isinstance(it, str) else None, MAX_NOW_LEN)
        if s:
            out.append({"s": s})
    if len(out) > MAX_NOW:
        report.add(f"day.now gekürzt ({len(out)} Einträge)")
    return out[:MAX_NOW]


def now_sentence(now) -> str:
    """„Gerade dran“ als ein Satz (Nachtrag 02.12.): Text bleibt; eine Liste ({"s"} oder Text) wird zu
    „A, B und C“ verbunden, ohne Aufzählungszeichen."""
    if isinstance(now, str):
        return clean(now, MAX_TEXT)
    parts = [clean(x.get("s") if isinstance(x, dict) else x if isinstance(x, str) else None, MAX_TEXT)
             for x in now] if isinstance(now, list) else []
    parts = [p for p in parts if p]
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(p.rstrip(".;,") for p in parts[:-1]) + " und " + parts[-1]


def _phase_now(now: dt.datetime) -> str:
    h = now.hour
    return "morgen" if 5 <= h < 11 else "mittag" if 11 <= h < 17 else "abend" if 17 <= h < 22 else "nacht"


def is_closing(day) -> bool:
    """Spec 041: Abschluss-Ansicht der Tageskarte = Phase ``abend`` und der Agent hat ``done`` oder ``postponed``
    geliefert (auch leer). Dann zeigen alle Profile statt der To-dos ERLEDIGT und VERSCHOBEN."""
    return isinstance(day, dict) and day.get("phase") == "abend" and ("done" in day or "postponed" in day)


def closing_rows(n_events: int, n_done: int, n_postponed: int) -> tuple[int, int, int]:
    """Spec 041: gezeigte Zeilen im Abschluss (Termine, Erledigt, Verschoben). Termine höchstens 1, ohne Termin
    entfällt der Abschnitt; Erledigt und Verschoben je 3, mit Termin je 2. Eine leere Liste belegt eine Zeile für
    ihren Hinweis (das zählt hier nicht)."""
    e = min(n_events, CLOSING_EVENTS)
    cap = MAX_DAY_ROWS - 1 if e else MAX_DAY_ROWS
    return e, min(n_done, cap), min(n_postponed, cap)


def phase_at(card: dict, when: dt.datetime | None = None, phase: str | None = None, force: bool = False) -> dict:
    """Spec 027/030: Karte für eine bestimmte Uploadzeit des Bilderrahmens. Hat die Karte keine eigene
    Tagesphase (``day.phase_auto``), kommt sie aus ``phase`` (Ansicht des Zeitplans) bzw. aus der Uhrzeit ``when``;
    sonst bleibt die Karte unverändert. ``force`` (Spec 041, Abschluss des Bilderrahmens): ``phase`` gilt auch für
    eine Karte mit eigener Phase."""
    if not isinstance(card, dict) or card.get("layout") != "day":
        return card
    day = card.get("day")
    if not isinstance(day, dict) or (day.get("phase_auto") is not True and not (force and phase in PHASES.values())):
        return card
    name = phase if phase in PHASES.values() else (_phase_now(when) if when else None)
    return {**card, "day": {**day, "phase": name}} if name else card


def _day(layout: str, src: dict, report: Report, now: dt.datetime | None = None) -> dict:
    """Daten einer Layout-Karte prüfen, kürzen und um den Kalender ergänzen."""
    now = now or dt.datetime.now()
    try:
        date = dt.date.fromisoformat(src.get("date")) if isinstance(src.get("date"), str) else None
    except ValueError:
        date = None
    if date is None:
        report.add("day.date fehlt oder ungültig, heute angenommen")
        date = now.date()
    day = {"date": date.isoformat()}
    phase = PHASES.get(str(src.get("phase", "")).strip().lower())
    if layout == "day-summary":           # Spec 041: alte Ergebniskarte = Abschluss, Phase immer abend
        phase = "abend"
    elif not phase:
        phase = _phase_now(now)
        day["phase_auto"] = True          # Spec 027: Bilderrahmen leitet die Phase aus der Uploadzeit ab
    elif src.get("phase_auto") is True:   # schon geprüfte Karte erneut geprüft (z. B. im Kartenverteiler)
        day["phase_auto"] = True
    day["phase"] = phase
    daytype = DAYTYPES.get(str(src.get("daytype", "")).strip().lower())
    if daytype:
        day["daytype"] = daytype
    elif src.get("daytype") is not None:
        report.add("day.daytype unbekannt")
    theme = " ".join(clean(src.get("theme"), 200).replace("*", "").replace("_", " ").split()[:MAX_THEME_WORDS])
    theme = clean(theme, MAX_THEME)
    if theme:
        day["theme"] = theme
    week = src.get("week")
    if isinstance(week, list):
        counts = [w if isinstance(w, int) and not isinstance(w, bool) else 0 for w in week[:7]]
        day["week"] = [max(0, min(3, w)) for w in counts + [0] * (7 - len(counts))]
    # day.focus (Spec 026) hat seit Spec 032 keine Wirkung mehr: angenommen und still verworfen
    now = _now(src.get("now"), report)
    if now:
        day["now"] = now
    more = src.get("more", 0)
    more = more if isinstance(more, int) and not isinstance(more, bool) and more > 0 else 0
    day["events"], extra = _rows(src.get("events"), report, "day.events", ("time",))
    day["todos"], extra_t = _rows(src.get("todos"), report, "day.todos", ("id", "done"))
    # Spec 041 (DSL 1.9): Abschluss am Abend in derselben Karte; nur übernehmen, was der Agent schickt (auch leer),
    # damit „nicht geliefert“ (To-dos bleiben) und „nichts erledigt“ unterscheidbar bleiben
    closing_given = layout == "day-summary" or src.get("done") is not None or src.get("postponed") is not None
    if closing_given:
        day["done"], extra_d = _rows(src.get("done"), report, "day.done")
        day["postponed"], extra_p = _rows(src.get("postponed"), report, "day.postponed", ("to",))
        extra += extra_d + extra_p if is_closing(day) else extra_t
    else:
        extra += extra_t
    day["more"] = min(more + extra, MAX_MORE)
    monday = date - dt.timedelta(days=date.weekday())
    day["cal"] = {"d": date.day, "wd": WEEKDAYS[date.weekday()], "mon": MONTHS[date.month - 1],
                  "days": [(monday + dt.timedelta(days=i)).day for i in range(7)], "today": date.weekday()}
    return day


def _fallback_elements(layout: str, day: dict) -> list[dict]:
    """Gewöhnliche Elemente (DSL 1.1) für Clients ohne Layout, z. B. den Playdate: je Liste 3 Einträge, am Ende
    „Gerade dran: …“ (Spec 032). Im Abschluss (Spec 041) der nächste Termin, Erledigt und Verschoben."""
    cal = day["cal"]
    head = f"*{cal['wd']} {cal['d']:02d}. {cal['mon']}* · {PHASE_LABEL[day['phase']]}"
    if day.get("daytype"):
        head += f" · {day['daytype'].upper()}"
    out = [{"t": "text", "s": head}]
    if day.get("theme"):
        out.append({"t": "text", "s": f"Thema: {day['theme']}"})
    def rows(k):
        return day.get(k) if isinstance(day.get(k), list) else []

    def event_line(e):
        return clean(f"{e.get('time', '')} {e['s']}", MAX_LINE)

    if is_closing(day):     # Spec 041: Abschluss am Abend
        ev, dn, pp = rows("events"), rows("done"), rows("postponed")
        ne, nd, np_ = closing_rows(len(ev), len(dn), len(pp))
        hidden = len(ev) - ne + len(dn) - nd + len(pp) - np_
        if ne:
            out.append({"t": "list", "items": [event_line(e) for e in ev[:ne]]})
        out += [{"t": "text", "s": "*Erledigt*"},
                {"t": "list", "items": [r["s"] for r in dn[:nd]]} if nd else {"t": "text", "s": "Nichts erledigt"}]
        out += [{"t": "text", "s": "*Verschoben*"},
                {"t": "list", "items": [clean(r["s"] + (f" → {r['to']}" if r.get("to") else ""), MAX_LINE)
                                        for r in pp[:np_]]} if np_ else {"t": "text", "s": "Nichts verschoben"}]
    else:
        a, b = rows("events")[:MAX_DAY_ROWS], rows("todos")[:MAX_DAY_ROWS]
        hidden = len(rows("events")) + len(rows("todos")) - len(a) - len(b)
        if a:
            out.append({"t": "list", "items": [event_line(e) for e in a]})
        else:
            out.append({"t": "text", "s": "Keine Termine mehr"})
        if b:
            out.append({"t": "checklist", "items": [dict(t) for t in b]})
    more = day["more"] + hidden
    if more:
        out.append({"t": "text", "s": f"_+{more} weitere_"})
    if day.get("now"):
        out.append({"t": "text", "s": clean("Gerade dran: " + now_sentence(day["now"]), MAX_TEXT)})
    return out


def _layout_card(c: dict, layout: str, report: Report) -> tuple[dict, str]:
    src = c.get("day")
    if not isinstance(src, dict):
        if src is not None:
            report.add("day ist kein Objekt")
        src = c
    day = _day(layout, src, report)
    title_default, key_prefix = LAYOUTS["day"]
    title = clean(c.get("title"), MAX_TITLE)
    card = {"v": VERSION, "layout": "day", "title": title or title_default,
            "kind": c.get("kind") if c.get("kind") in KINDS else "status", "day": day,
            "elements": _fallback_elements("day", day)}
    if isinstance(c.get("elements"), list) and c["elements"] and c["elements"] != card["elements"]:
        report.add("elements einer Layout-Karte ersetzt")
    return card, f"{key_prefix}-{day['date']}"


def validate_card(c, report: Report | None = None) -> dict | None:
    """Prüft und repariert eine Karte. None = nicht als Karte verwertbar."""
    report = report or Report()
    if not isinstance(c, dict):
        return None
    v = c.get("v", None)
    if v is None:
        report.add("Version fehlte, 1 angenommen")
    elif v != VERSION or isinstance(v, bool):
        report.add(f"unbekannte Version {clean(v, 10)}")
        return None
    layout = c.get("layout")
    if isinstance(layout, str) and layout in LEGACY_LAYOUTS:
        report.add("layout day-summary veraltet: als day mit Phase abend übernommen (DSL 1.9)")
        if isinstance(c.get("key"), str) and c["key"].startswith("abend-"):
            c = dict(c, key="heute-" + c["key"][len("abend-"):])
    elif layout is not None and (not isinstance(layout, str) or layout not in LAYOUTS):
        report.add(f"layout unbekannt: {clean(layout, 20) or '?'}")
        layout = None
    if layout:
        card, default_key = _layout_card(c, layout, report)
        kind = card["kind"]
        c = dict(c, key=c.get("key") if c.get("key") is not None else default_key,
                 topic=c.get("topic") if c.get("topic") is not None else "heute")
        return _common(c, card, kind, report)
    elements_raw = c.get("elements")
    if not isinstance(elements_raw, list):
        report.add("elements fehlt oder ist keine Liste")
        elements_raw = []
    elements = [x for x in (_element(e, report) for e in elements_raw) if x]
    if len(elements) > MAX_ELEMENTS:
        report.add("zu viele Elemente")
        elements = elements[:MAX_ELEMENTS]
    title = clean(c.get("title"), MAX_TITLE)
    if not title:
        report.add("Titel fehlte")
        title = "Antwort"
    if not elements and not c.get("choices") and title == "Antwort":
        return None
    kind = c.get("kind", "result")
    if kind not in KINDS:
        report.add("kind unbekannt")
        kind = "result"
    card = {"v": VERSION, "title": title, "kind": kind, "elements": elements}
    return _common(c, card, kind, report)


def _common(c: dict, card: dict, kind: str, report: Report) -> dict:
    """Felder, die jede Karte haben kann: tileset, key, topic, choices."""
    tileset = c.get("tileset")
    if tileset is not None:
        card["tileset"] = "std" if not isinstance(tileset, str) or not KEY_RE.fullmatch(tileset) else tileset
    key = c.get("key")
    if isinstance(key, str) and KEY_RE.fullmatch(key):
        card["key"] = key
    elif key is not None:
        report.add("key ungültig")
    topic = clean(c.get("topic"), MAX_TOPIC)
    if topic:
        card["topic"] = topic
    choices = []
    raw = c.get("choices", [])
    if not isinstance(raw, list):
        report.add("choices keine Liste")
        raw = []
    for ch in raw:
        if isinstance(ch, str):
            ch = {"label": ch}
        if not isinstance(ch, dict):
            continue
        label = clean(ch.get("label"), MAX_LABEL)
        if not label:
            continue
        value = clean(ch.get("value", label), 64) or label
        choice = {"label": label, "value": value}
        if ch.get("action") == "close":
            choice["action"] = "close"      # Spec 052: Auswahl schließt nur das Fenster („Okay“)
        choices.append(choice)
    if len(choices) > MAX_CHOICES:
        report.add("zu viele Auswahlen")
        choices = choices[:MAX_CHOICES]
    if not choices and kind != "status":
        choices = [dict(DEFAULT_CHOICE)]
    if choices:
        card["choices"] = choices
    return card


def text_to_card(text: str, title: str = "Antwort", kind: str = "result") -> dict:
    """Fließtext oder kaputte Ausgabe → lesbare Textkarte ohne JSON-Reste."""
    if not isinstance(text, str):
        text = ""
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("CARD:"):
            continue
        # JSON-Reste entfernen: Klammern, Anführungszeichen, Schlüssel
        line = re.sub(r'"?[A-Za-z_]+"?\s*:\s*', " ", line) if re.search(r'[{}\[\]]', line) else line
        line = re.sub(r'[{}\[\]"]', " ", line)
        line = clean(line, MAX_LINE)
        if line and re.search(r"\w", line):
            lines.append(line)
    lines = lines[:6] or ["(leere Antwort)"]
    return {"v": VERSION, "title": clean(title, MAX_TITLE) or "Antwort", "kind": kind if kind in KINDS else "result",
            "elements": [{"t": "text", "s": s} for s in lines], "choices": [dict(DEFAULT_CHOICE)]}


def parse_payload(body: bytes | str, job: str = "") -> tuple[list[dict], list[str]]:
    """Sendung eines Agenten (Karte, Liste, {"cards": [...]}, Text) → geprüfte Karten.

    Liefert immer mindestens eine Karte und die Liste der Reparaturen.
    """
    report = Report()
    try:
        text = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
    except Exception:  # noqa: BLE001
        text = ""
    cards: list[dict] = []
    try:
        data = json.loads(text) if text.strip()[:1] in ("{", "[") else None
    except (json.JSONDecodeError, ValueError, RecursionError):
        report.add("kein gültiges JSON")
        data = None
    if data is not None:
        if isinstance(data, dict) and isinstance(data.get("cards"), list):
            data = data["cards"]
        candidates = data if isinstance(data, list) else [data]
        for c in candidates:
            try:
                card = validate_card(c, report)
            except Exception as e:  # noqa: BLE001  Prüfung darf nie den Auftrag abbrechen
                report.add(f"Prüfung fehlgeschlagen: {type(e).__name__}")
                card = None
            if card:
                cards.append(card)
            else:
                report.add("Karte unbrauchbar")
        if len(cards) > MAX_CARDS:
            report.add(f"zu viele Karten ({len(cards)})")
            cards = cards[:MAX_CARDS]
            last = cards[-1]
            last["choices"] = (last.get("choices", [])[: MAX_CHOICES - 1]) + [{"label": "Mehr", "value": "more"}]
    if not cards:
        if text.strip():
            report.add("Fallback Textkarte")
            cards = [text_to_card(text)]
        else:
            report.add("leere Sendung")
            cards = [{"v": VERSION, "title": "Keine Antwort", "kind": "error",
                      "elements": [{"t": "icon", "tile": 3}, {"t": "text", "s": "Der Agent hat nichts geschickt."}],
                      "choices": [{"label": "Nochmal", "value": "again"}]}]
    if report.items:
        log.info("Karten repariert (Job %s): %s", job or "-", "; ".join(report.items))
    return cards, report.items
