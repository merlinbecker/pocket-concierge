"""Kartentypen (Spec 040, ADR 74): Matrix nur für die Tageskarten, alles andere ist Overlay.

``heute`` und ``abend`` schaltet der Nutzer je Gerät in der Matrix. Jeder andere Typ (``antwort``, ``frage``,
``eingang``, ``erinnerung``, ``quota``, ``test`` und neue Typen einer Rolle) erscheint bei interaktiven Geräten als
Fenster über der Übersicht (Spec 033) und ist dort immer an, bei nicht-interaktiven (Bilderrahmen) immer aus.
"""
from __future__ import annotations

MATRIX_TYPES = ("heute", "abend")
# Overlays, die die Seite /karten/ immer nennt (weitere kommen aus der Tabelle typen dazu)
KNOWN_OVERLAYS = ("antwort", "frage", "eingang", "erinnerung", "quota", "test")
MIGRATION_KEY = "matrix_nur_tageskarten"


def is_overlay(typ: str) -> bool:
    return typ not in MATRIX_TYPES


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
