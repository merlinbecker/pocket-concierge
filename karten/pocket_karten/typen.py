"""Kartentypen (Spec 040, ADR 74; Spec 041, ADR 77): Matrix nur für die Tageskarte, alles andere ist Overlay.

``heute`` schaltet der Nutzer je Gerät in der Matrix. ``abend`` (die frühere Abendkarte) ist seit Spec 041
stillgelegt: Der Abschluss am Abend ist die Tageskarte in Phase ``abend``; Karten vom Typ ``abend`` gehen an kein
Gerät mehr und fallen beim nächsten Aufräumen weg (ADR 79). Jeder andere Typ (``antwort``, ``frage``,
``eingang``, ``erinnerung``, ``quota``, ``test`` und neue Typen einer Rolle) erscheint bei interaktiven Geräten als
Fenster über der Übersicht (Spec 033) und ist dort immer an, bei nicht-interaktiven (Bilderrahmen) immer aus.
"""
from __future__ import annotations

MATRIX_TYPES = ("heute",)
RETIRED_TYPES = ("abend",)   # Spec 041: nie zustellen; Einliefern biegt sie auf heute um (core.ingest)
# Overlays, die die Seite /karten/ immer nennt (weitere kommen aus der Tabelle typen dazu)
KNOWN_OVERLAYS = ("antwort", "frage", "eingang", "erinnerung", "quota", "test")
MIGRATION_KEY = "matrix_nur_tageskarten"
ONLY_TODAY_KEY = "nur_heute"   # Spec 041


def is_overlay(typ: str) -> bool:
    return typ not in MATRIX_TYPES and typ not in RETIRED_TYPES


def is_retired(typ: str) -> bool:
    return typ in RETIRED_TYPES


def migrate_matrix(v) -> None:
    """Einmalig (Meta ``matrix_nur_tageskarten``): interaktive Geräte bekommen ``heute``, ``abend`` und die
    bekannten Overlays an, Bilderrahmen nur ``heute`` und ``abend`` (alles andere aus). Die Overlay-Zeilen zählen
    für ``is_on`` nicht mehr; sie stehen nur da, damit ein Rückweg auf den alten Stand dasselbe zeigt."""
    store = v.store
    if store.meta(MIGRATION_KEY):
        return
    n = 0
    with store.tx():
        for dev in store.q("SELECT id, interaktiv FROM geraete"):
            on = MATRIX_TYPES + (KNOWN_OVERLAYS if dev["interaktiv"] else ())
            for t in on:
                row = store.one("SELECT an FROM matrix WHERE typ=? AND geraet=?", (t, dev["id"]))
                if not (row and row["an"]):
                    store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES (?,?,1)", (t, dev["id"]))
                    n += 1
            if not dev["interaktiv"]:
                n += store.db.execute(
                    f"UPDATE matrix SET an=0 WHERE geraet=? AND an=1 AND typ NOT IN ({','.join('?' * len(on))})",
                    (dev["id"], *on)).rowcount
        store.set_meta(MIGRATION_KEY, str(v.clock()))
    if n:
        store.audit("karten", "matrix-vorgabe", typen=list(MATRIX_TYPES), overlays="interaktiv", eintraege=n)


def migrate_only_today(v) -> None:
    """Spec 041, einmalig (Meta ``nur_heute``): Matrix-Zeilen und Typ ``abend`` entfernen, Abschluss im Profil der
    Bilderrahmen von ``abend`` auf ``heute`` setzen und noch zugestellte Abendkarten an allen Geräten zurücknehmen.
    Die Karten selbst bleiben bis zum nächsten Aufräumen (ADR 79) in der Datenbank."""
    import json  # noqa: PLC0415

    store = v.store
    if store.meta(ONLY_TODAY_KEY):
        return
    marks = ",".join("?" * len(RETIRED_TYPES))
    profiles = 0
    with store.tx():
        rows = store.db.execute(f"DELETE FROM matrix WHERE typ IN ({marks})", RETIRED_TYPES).rowcount
        store.db.execute(f"DELETE FROM typen WHERE name IN ({marks})", RETIRED_TYPES)
        for dev in store.q("SELECT id, aktualisierung FROM geraete"):
            try:
                prof = json.loads(dev["aktualisierung"] or "{}")
            except ValueError:
                continue
            if isinstance(prof, dict) and prof.get("abschluss") in RETIRED_TYPES:
                prof["abschluss"] = "heute"
                store.x("UPDATE geraete SET aktualisierung=? WHERE id=?", (json.dumps(prof), dev["id"]))
                profiles += 1
        store.set_meta(ONLY_TODAY_KEY, str(v.clock()))
    withdrawn = 0
    for dev in store.q("SELECT id FROM geraete"):
        before = len(v.removals.get(dev["id"], []))
        v._withdraw(dev["id"])   # noqa: SLF001  is_on(abend) ist jetzt falsch → Entfernen-Meldung
        if len(v.removals.get(dev["id"], [])) > before:
            withdrawn += len(v.removals[dev["id"]]) - before
            v.bump(dev["id"])
    if rows or profiles or withdrawn:
        store.audit("karten", "nur-heute", typen=list(RETIRED_TYPES), matrix=rows, profile=profiles,
                    zurueckgenommen=withdrawn)
