"""Auffrischung der Tageskarte beim Abruf (Spec 039, FR-003, FR-004): reine Funktionen ohne Datenbank.

Der Kartenverteiler ruft sie, wenn sich ein Gerät meldet (``Verteiler.check``). Was hier steht, braucht kein
Modell: Phase aus der Uhrzeit (nur bei ``day.phase_auto``), vergangene Termine entfernen, ``day.now`` nach 2 h
streichen. Alles andere (neue Tageskarte, Abendkarte, Nachschub an Terminen) fordert ``core.py`` beim Concierge an.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from zoneinfo import ZoneInfo

# Termin-Zeit (Freitext, höchstens 8 Zeichen): „HH:MM“ oder „HH:MM-HH:MM“ (auch Halbgeviertstrich)
EVENT_TIME = re.compile(r"\s*([01]?\d|2[0-3]):([0-5]\d)\s*(?:[-–]\s*([01]?\d|2[0-3]):([0-5]\d))?\s*")
DAY_START = dt.time(5, 30)          # Tageswechsel des Rahmentags (wie frame_day)
NOW_MAX_AGE = 2 * 3600              # day.now „Gerade dran“ gilt höchstens 2 h nach der letzten echten Lieferung


def _at(day: dt.date, h: int, m: int, tz: ZoneInfo) -> dt.datetime:
    """Zeit auf dem Rahmentag ``day``: vor 05:30 gehört sie zum Folgetag (nach Mitternacht)."""
    t = dt.time(h, m)
    return dt.datetime.combine(day + dt.timedelta(days=1) if t < DAY_START else day, t, tzinfo=tz)


def past_event(row, day: dt.date, now: float, tz: ZoneInfo, duration_min: int = 60) -> bool:
    """FR-004: Ist der Termin ``row`` ({"s", "time"}) der Tageskarte für ``day`` jetzt vorbei?

    Nur ``HH:MM`` (Ende = Beginn + ``duration_min``) und ``HH:MM-HH:MM`` (Ende ≤ jetzt) sind erkennbar; jede andere
    Form (``Fr 18:00``, ``ganztags``, leer) ist nie vergangen."""
    if not isinstance(row, dict):
        return False
    m = EVENT_TIME.fullmatch(str(row.get("time") or ""))
    if not m:
        return False
    start = _at(day, int(m.group(1)), int(m.group(2)), tz)
    if m.group(3):
        end = _at(day, int(m.group(3)), int(m.group(4)), tz)
        if end < start:                 # z. B. 04:00-06:00: Ende am Tag darauf
            end += dt.timedelta(days=1)
    else:
        end = start + dt.timedelta(minutes=max(0, int(duration_min)))
    return end.timestamp() <= now


def after_start(start: str, now: float, tz: ZoneInfo) -> bool:
    """Liegt ``now`` auf dem laufenden Rahmentag bei oder nach ``start`` (``HH:MM``)? Nach Mitternacht (vor 05:30)
    gilt der Rahmentag noch, also ja."""
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", start or "")
    if not m:
        return True
    local = dt.datetime.fromtimestamp(now, tz).replace(tzinfo=None)
    day = (local - dt.timedelta(hours=DAY_START.hour, minutes=DAY_START.minute)).date()
    return local >= _at(day, int(m.group(1)), int(m.group(2)), tz).replace(tzinfo=None)


def refresh_day(card: dict, cardlib, now: float, tz: ZoneInfo, today: dt.date, content_ts: float | None,
                duration_min: int = 60) -> dict:
    """FR-003: aufgefrischte Tageskarte (neues Objekt) oder ``card`` unverändert.

    (1) Phase aus der Uhrzeit, nur bei ``day.phase_auto``; (2) vergangene Termine entfernen (nur, wenn die Karte für
    ``today`` gilt), die übrigen rücken nach; (3) ``day.now`` entfällt, wenn die letzte inhaltliche Fassung
    (``content_ts``) 2 h oder älter ist. Die Rückfall-``elements`` (DSL 1.1) entstehen danach neu aus ``day``."""
    if not isinstance(card, dict) or card.get("layout") != "day" or not isinstance(card.get("day"), dict):
        return card
    try:
        new = json.loads(json.dumps(cardlib.phase_at(card, dt.datetime.fromtimestamp(now, tz))))
        day = new["day"]
        if day.get("date") == today.isoformat() and isinstance(day.get("events"), list):
            day["events"] = [e for e in day["events"] if not past_event(e, today, now, tz, duration_min)]
        if day.get("now") and content_ts and now - content_ts >= NOW_MAX_AGE:
            day.pop("now", None)
        new["elements"] = cardlib._fallback_elements("day", day)   # noqa: SLF001  eine Quelle für die Rückfall-Elemente
    except Exception:  # noqa: BLE001  Auffrischung darf nie abbrechen: dann bleibt die Karte, wie sie ist
        return card
    if json.dumps(new, sort_keys=True) == json.dumps(card, sort_keys=True):
        return card
    return new


def open_events(card: dict) -> tuple[int, int]:
    """(Zahl der Termine auf der Karte, ``day.more``) für die Regel „Nachfüllen“ (FR-005)."""
    day = card.get("day") if isinstance(card, dict) else None
    if not isinstance(day, dict):
        return 0, 0
    events = day.get("events") if isinstance(day.get("events"), list) else []
    more = day.get("more") if isinstance(day.get("more"), int) else 0
    return len(events), max(0, more)
