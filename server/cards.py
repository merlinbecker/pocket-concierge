"""Prüfung von Karten: Adapter „Kartenprofil 400×240“ (Karten-DSL v1, docs/karten-dsl.md).

Alles, was ein Agent schickt, läuft hier durch. Gültiges bleibt, Kaputtes wird repariert,
Unbrauchbares wird zur Textkarte. Keine Funktion hier wirft bei schlechten Eingaben.
"""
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
        choices.append({"label": label, "value": value})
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
