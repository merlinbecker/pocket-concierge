"""Aufbewahrung des Kartenverteilers (Spec 040, ADR 76): Karteninhalte 7 Tage, keine Bilder.

Gelöscht werden Fassungen und Zustellungen, die älter als ``KEEP`` sind. Es bleibt, was noch an einem Gerät hängt:
je Gerät die neueste zugestellte Fassung der Tageskarte ``heute`` (darauf fällt die Übersicht zurück, Spec 041) und
die Fassung, die ein Bilderrahmen gerade zeigt (``upload_zustand``, auch der Abruf aus Spec 039). Die neueste
Fassung einer Karte ist immer ihre jüngste; ist sie älter als ``KEEP`` und hängt nirgends, ist die Karte nicht mehr
aktuell und fällt ganz weg. Das Protokoll kürzt ``Store.prune_audit`` mit Anker-Hash, die Kette bleibt prüfbar.
Ein Archiv der Tageskarten führt der Concierge selbst.
"""
from __future__ import annotations

import json
import logging

from .typen import MATRIX_TYPES

log = logging.getLogger("pkk")

KEEP = 7 * 86400


def protected(v) -> set[int]:
    """Fassungen, die noch an Geräten hängen (unabhängig vom Alter)."""
    marks = ",".join("?" * len(MATRIX_TYPES))
    keep = {r["s"] for r in v.store.q(
        "SELECT MAX(z.seq) s FROM zustellungen z JOIN fassungen f ON f.seq=z.seq JOIN karten k ON k.id=f.karte "
        f"WHERE z.ergebnis='zugestellt' AND k.typ IN ({marks}) GROUP BY z.geraet, k.typ", MATRIX_TYPES)}
    for r in v.store.q("SELECT zustand FROM upload_zustand"):
        try:
            state = json.loads(r["zustand"])
        except ValueError:
            continue
        for k in ("shown_seq", "seq"):
            if isinstance(state, dict) and isinstance(state.get(k), int) and state[k] > 0:
                keep.add(state[k])
    return {s for s in keep if s}


def cleanup(v, interactions: float, audit: float) -> dict:
    """Ein Lauf (beim Start und alle 6 Stunden aus serve.py). Rückgabe: gelöschte Zeilen je Tabelle."""
    now = v.clock()
    cut = now - KEEP
    with v.store.tx():
        keep = protected(v)
        v.store.x("CREATE TEMP TABLE IF NOT EXISTS pkk_keep (seq INTEGER PRIMARY KEY)")
        v.store.x("DELETE FROM pkk_keep")
        v.store.db.executemany("INSERT OR IGNORE INTO pkk_keep (seq) VALUES (?)", [(s,) for s in keep])
        ex = v.store.db.execute
        out = {
            "zustellungen": ex("DELETE FROM zustellungen WHERE ts<? AND seq NOT IN (SELECT seq FROM pkk_keep)",
                               (cut,)).rowcount,
            "fassungen": ex("DELETE FROM fassungen WHERE ts<? AND seq NOT IN (SELECT seq FROM pkk_keep)",
                            (cut,)).rowcount,
        }
        out["zustellungen"] += ex("DELETE FROM zustellungen WHERE seq NOT IN (SELECT seq FROM fassungen)").rowcount
        out["karten"] = ex("DELETE FROM karten WHERE id NOT IN (SELECT karte FROM fassungen)").rowcount
        # Karte mit gelöschter neuester Fassung kann es nicht geben (die neueste ist die jüngste); sicherheitshalber
        ex("UPDATE karten SET aktuell=(SELECT MAX(seq) FROM fassungen WHERE karte=karten.id) "
           "WHERE aktuell NOT IN (SELECT seq FROM fassungen)")
        ex("DELETE FROM interaktionen WHERE ts<?", (now - interactions,))
        ex("DELETE FROM kopplungen WHERE ts<?", (now - 86400,))
        ex("DELETE FROM anforderungen WHERE ts<?", (now - 86400,))
        v.store.x("DELETE FROM pkk_keep")
    v.store.prune_audit(now - audit)
    v.store.set_meta("aufgeraeumt", str(now))
    if any(out.values()):
        log.info("Aufgeräumt: %s", out)
        v.store.audit("karten", "aufgeraeumt", tage=KEEP // 86400, geschuetzt=len(keep), **out)
    return out


def drop_images(v) -> None:
    """Einmalig (Meta ``bilder_entfernt``): Tabelle ``bilder`` mit allen PNGs löschen und die Datei verkleinern."""
    store = v.store
    if store.meta("bilder_entfernt"):
        return
    with store.lock:
        n = 0
        if store.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bilder'"):
            n = store.one("SELECT COUNT(*) n FROM bilder")["n"]
            store.x("DROP TABLE bilder")
            if n:
                store.x("VACUUM")
        store.set_meta("bilder_entfernt", str(v.clock()))
    if n:
        store.audit("karten", "bilder-entfernt", bilder=n)
