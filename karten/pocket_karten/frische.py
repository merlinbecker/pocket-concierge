"""Auffrischung der Tageskarte beim Abruf (Spec 039, FR-003, FR-004): reine Funktionen ohne Datenbank.

Der Kartenverteiler ruft sie, wenn sich ein Gerät meldet (``Verteiler.check``). Was hier steht, braucht kein
Modell: Phase aus der Uhrzeit (nur bei ``day.phase_auto``), vergangene Termine entfernen, ``day.now`` nach 2 h
streichen. Alles andere (neue Tageskarte, Abschluss am Abend, Nachschub an Terminen) fordert ``core.py`` an.

Nachtrag 02.12. (Karte immer ausliefern): Gültig ist nur eine ``heute-T`` aus ``rolle:concierge``. Fehlt sie, rollt
``roll_forward`` die letzte Tageskarte des Concierge deterministisch auf heute vor (``roll_day``); parallel geht der
Auftrag ``heute-T`` an den Concierge. ``valid_today`` und ``roll_forward`` lesen und schreiben über den Verteiler.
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


# ---------- Rollover der Tageskarte (Nachtrag 02.12.: Karte immer ausliefern) ----------

DAY_KEY = re.compile(r"heute-\d{4}-\d{2}-\d{2}")
CONCIERGE = "rolle:concierge"     # einzige gültige Quelle einer Tageskarte


def roll_day(card: dict, cardlib, now: float, tz: ZoneInfo, today: dt.date) -> dict | None:
    """Tageskarte eines früheren Tages deterministisch auf ``today`` vorrollen (neues Objekt) oder None.

    Datum und Wochenleiste (``cal``) auf heute, Phase nach Uhrzeit (``phase_auto``), alle Termine fallen heraus
    (sie stammen vom Vortag oder früher), ``now`` leer, kein ``done``/``postponed``. To-dos und Thema bleiben.
    Tagesbezogenes ohne Quelle für heute entfällt ebenfalls: ``daytype``, ``more`` (zählte Termine mit),
    ``choices``; die Wochenzählung ``week`` bleibt nur in derselben Kalenderwoche."""
    if not isinstance(card, dict) or card.get("layout") != "day" or not isinstance(card.get("day"), dict):
        return None
    try:
        new = json.loads(json.dumps(card))
        old = new["day"]
        day = {k: old[k] for k in ("theme", "todos") if k in old}
        if not isinstance(day.get("todos"), list):
            day["todos"] = []
        try:
            before = dt.date.fromisoformat(old.get("date"))
        except (TypeError, ValueError):
            before = None
        monday = today - dt.timedelta(days=today.weekday())
        if isinstance(old.get("week"), list) and before and before - dt.timedelta(days=before.weekday()) == monday:
            day["week"] = old["week"]
        day.update({"date": today.isoformat(), "events": [], "more": 0, "phase_auto": True,
                    "phase": cardlib._phase_now(dt.datetime.fromtimestamp(now, tz)),   # noqa: SLF001
                    "cal": {"d": today.day, "wd": cardlib.WEEKDAYS[today.weekday()],
                            "mon": cardlib.MONTHS[today.month - 1],
                            "days": [(monday + dt.timedelta(days=i)).day for i in range(7)],
                            "today": today.weekday()}})
        new["day"] = day
        new["key"] = f"heute-{today.isoformat()}"
        new.pop("choices", None)
        new["elements"] = cardlib._fallback_elements("day", day)   # noqa: SLF001
    except Exception:  # noqa: BLE001  Vorrollen darf nie abbrechen: dann bleibt das heutige Verhalten
        return None
    return new


def valid_today(v, key: str) -> bool:
    """Gilt die Tageskarte ``key`` als geliefert? Nur, wenn ihre Quelle der Concierge ist und der Verteiler sie
    nicht selbst vorgerollt hat. Eine Karte aus einer anderen Quelle (z. B. einem Testlauf) zählt nicht."""
    row = v.store.one("SELECT quelle, vorgerollt FROM karten WHERE schluessel=?", (key,))
    return bool(row and row["quelle"] == CONCIERGE and not row["vorgerollt"])


def roll_forward(v, day: dt.date, now: float, key: str) -> int | None:
    """Fehlt eine Tageskarte des Concierge unter ``key``, die letzte Tageskarte des Concierge (früherer Tag) als
    abgeleitete Fassung unter ``key`` ausliefern; Nummer der Fassung oder None.

    Die Karte trägt danach ``quelle = rolle:concierge`` und ``vorgerollt = <Schlüssel der Vorlage>``: Sie zählt nicht
    als geliefert (der Auftrag ``heute-T`` geht trotzdem raus), und die nächste echte Lieferung des Concierge ersetzt
    sie wie eine neue Fassung (``_karte_for`` leert ``vorgerollt``). Ohne Tageskarte des Concierge (frische
    Installation) passiert nichts."""
    with v.store.tx():
        row = v.store.one("SELECT * FROM karten WHERE schluessel=?", (key,))
        if row and row["quelle"] == CONCIERGE:
            return None             # geliefert oder schon vorgerollt; das Auffrischen übernimmt refresh_today
        src = None
        for cand in v.store.q("SELECT k.schluessel, k.thema, f.body, f.vertraulichkeit FROM karten k "
                              "JOIN fassungen f ON f.seq=k.aktuell WHERE k.typ='heute' AND k.quelle=? "
                              "AND k.schluessel LIKE 'heute-%' AND k.schluessel < ? "
                              "ORDER BY k.schluessel DESC LIMIT 7", (CONCIERGE, key)):
            if DAY_KEY.fullmatch(cand["schluessel"] or ""):
                src = cand
                break
        new = roll_day(json.loads(src["body"]), v.cards, now, v.tz, day) if src else None
        if new is None:
            return None
        if row:
            kid = row["id"]
            v.store.x("UPDATE karten SET quelle=?, typ='heute', thema=?, job='', ziel='', vorgerollt=? WHERE id=?",
                      (CONCIERGE, src["thema"], src["schluessel"], kid))
        else:
            kid = v.store.x("INSERT INTO karten (schluessel, quelle, typ, thema, job, ziel, vorgerollt) "
                            "VALUES (?,?,?,?,?,?,?)",
                            (key, CONCIERGE, "heute", src["thema"], "", "", src["schluessel"]))
        seq = v._new_version(kid, json.dumps(new, ensure_ascii=False, sort_keys=True),   # noqa: SLF001
                             src["vertraulichkeit"], derived=True)
        result = v._distribute(seq, kid, "heute", src["vertraulichkeit"])                 # noqa: SLF001
    v.store.audit("karten", "vorgerollt", karte=key, vorlage=src["schluessel"], ersetzt=row["quelle"] if row else "")
    v._notify(result["zugestellt"] + list(result["entfernt"]), seq)                      # noqa: SLF001
    return seq
