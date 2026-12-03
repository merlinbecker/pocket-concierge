"""Aufbewahrung des Kartenverteilers (Spec 040, Nachtrag 02.12., ADR 79 ersetzt ADR 76): nichts horten.

Der Verteiler ist kein Archiv. Archiv ist allein das Tagebuch des Concierge (Markdown, außerhalb des Verteilers).
Es bleibt nur, was ein Gerät gerade braucht:

1. Je Karte nur die aktuelle Fassung. Ältere Fassungen fallen sofort beim Anlegen einer neuen Fassung weg
   (``prune_card`` aus ``Verteiler._distribute``), außer ein Bilderrahmen zeigt sie gerade (``upload_zustand``,
   auch der Abruf aus Spec 039; ``protected``). Der periodische Lauf (``cleanup``) holt nach, was dabei geschützt war.
2. Tageskarte ``heute``: nur die letzte. Behalten werden die Karte mit der neuesten Fassung (Nachlieferung,
   ``_backfill``), die neueste ``heute-T`` des Concierge (Vorlage für ``frische.roll_forward``) und die Karte des
   laufenden Rahmentags; alle anderen Tageskarten fallen weg. Stillgelegte Typen (``abend``) fallen ganz weg.
3. Overlays (alle anderen Typen): weg, sobald die aktuelle Fassung zugestellt und beantwortet ist (Auswahl auf
   genau dieser Fassung), spätestens ``OVERLAY_MAX`` nach der letzten Fassung. Schließen (B) bleibt am Gerät und
   kommt beim Server nicht an; ein Fenster ohne Antwort endet daher mit der Frist.
4. Zustellungen: je Gerät und Karte nur die letzte; Zustellungen zu gelöschten Fassungen fallen weg.

Für Antworten auf eine gelöschte Fassung merkt sich ``abgeloest`` nur die Zuordnung Fassung → Karte (keine
Inhalte), solange die Karte besteht, höchstens ``INTERACTIONS_MAX``. Interaktionen gehen mit ihrer Karte,
spätestens nach ``INTERACTIONS_MAX``. Das Protokoll kürzt ``Store.prune_audit`` mit Anker-Hash (unverändert).
"""
from __future__ import annotations

import json
import logging

from . import typen

log = logging.getLogger("pkk")

OVERLAY_MAX = 24 * 3600          # Overlay spätestens 24 h nach der letzten Fassung weg
INTERACTIONS_MAX = 48 * 3600     # Interaktionen und Zuordnungen gelöschter Fassungen höchstens 48 h
CONCIERGE = "rolle:concierge"


def protected(v) -> set[int]:
    """Fassungen, die ein Bilderrahmen gerade zeigt (``upload_zustand``: ``shown_seq`` bzw. ``seq`` des Abrufs)."""
    keep: set[int] = set()
    for r in v.store.q("SELECT zustand FROM upload_zustand"):
        try:
            state = json.loads(r["zustand"])
        except ValueError:
            continue
        for k in ("shown_seq", "seq"):
            if isinstance(state, dict) and isinstance(state.get(k), int) and state[k] > 0:
                keep.add(state[k])
    return keep


def _drop_versions(v, seqs: list[int]) -> int:
    """Fassungen löschen, Zuordnung Fassung → Karte merken, Zustellungen dazu entfernen."""
    if not seqs:
        return 0
    ex = v.store.db.execute
    now = v.clock()
    n = 0
    for i in range(0, len(seqs), 500):
        part = seqs[i:i + 500]
        marks = ",".join("?" * len(part))
        ex(f"INSERT OR REPLACE INTO abgeloest (seq, karte, ts) SELECT seq, karte, ? FROM fassungen "
           f"WHERE seq IN ({marks})", (now, *part))
        n += ex(f"DELETE FROM fassungen WHERE seq IN ({marks})", part).rowcount
        ex(f"DELETE FROM zustellungen WHERE seq IN ({marks})", part)
    return n


def _trim_deliveries(v, kid: int | None = None) -> int:
    """Je Gerät und Karte nur die letzte Zustellung; Zustellungen ohne Fassung weg."""
    ex = v.store.db.execute
    n = 0
    if kid is None:
        n += ex("DELETE FROM zustellungen WHERE seq NOT IN (SELECT seq FROM fassungen)").rowcount
    where, args = ("AND f.karte=?", (kid,)) if kid is not None else ("", ())
    n += ex("DELETE FROM zustellungen WHERE rowid IN (SELECT z.rowid FROM zustellungen z "
            "JOIN fassungen f ON f.seq=z.seq WHERE z.seq < (SELECT MAX(z2.seq) FROM zustellungen z2 "
            f"JOIN fassungen f2 ON f2.seq=z2.seq WHERE z2.geraet=z.geraet AND f2.karte=f.karte) {where})",
            args).rowcount
    return n


def prune_card(v, kid: int) -> int:
    """Beim Anlegen einer neuen Fassung (in der Transaktion des Aufrufers): ältere, ungeschützte Fassungen der
    Karte und überzählige Zustellungen entfernen. Rückgabe: gelöschte Fassungen."""
    keep = protected(v)
    rows = v.store.q("SELECT f.seq FROM fassungen f JOIN karten k ON k.id=f.karte "
                     "WHERE f.karte=? AND f.seq<>k.aktuell", (kid,))
    n = _drop_versions(v, [r["seq"] for r in rows if r["seq"] not in keep])
    _trim_deliveries(v, kid)
    return n


def _today_keep(v, now: float) -> set[int]:
    """Tageskarten, die bleiben: neueste Fassung (Nachlieferung), neueste heute-T des Concierge (Vorrollen),
    Karte des laufenden Rahmentags."""
    keep = set()
    marks = ",".join("?" * len(typen.MATRIX_TYPES))
    row = v.store.one(f"SELECT id FROM karten WHERE typ IN ({marks}) ORDER BY aktuell DESC LIMIT 1",
                      typen.MATRIX_TYPES)
    if row:
        keep.add(row["id"])
    for r in v.store.q("SELECT id, schluessel FROM karten WHERE typ='heute' AND quelle=? "
                       "AND schluessel LIKE 'heute-____-__-__' ORDER BY schluessel DESC LIMIT 1", (CONCIERGE,)):
        keep.add(r["id"])
    key = v.cfg.refresh_rules.get("heute", "heute-{T}").replace("{T}", v.frame_day(now).isoformat())
    row = v.store.one("SELECT id FROM karten WHERE schluessel=?", (key,))
    if row:
        keep.add(row["id"])
    return keep


def _done_overlays(v, now: float) -> list[int]:
    """Overlays, die fertig sind: aktuelle Fassung zugestellt und beantwortet, oder älter als ``OVERLAY_MAX``."""
    out = []
    for k in v.store.q("SELECT k.id, k.typ, k.aktuell, f.ts FROM karten k JOIN fassungen f ON f.seq=k.aktuell"):
        if not typen.is_overlay(k["typ"]):
            continue
        if k["ts"] < now - OVERLAY_MAX:
            out.append(k["id"])
            continue
        given = v.store.one("SELECT 1 FROM zustellungen WHERE seq=? AND ergebnis='zugestellt'", (k["aktuell"],))
        answered = v.store.one("SELECT 1 FROM interaktionen WHERE seq=? AND aktion='choose' "
                               "AND ergebnis='weitergegeben'", (k["aktuell"],))
        if given and answered:
            out.append(k["id"])
    return out


def cleanup(v, audit: float) -> dict:
    """Periodischer Lauf (beim Start und alle ``serve.CLEANUP_EVERY``). Rückgabe: gelöschte Zeilen je Tabelle."""
    now = v.clock()
    with v.store.tx():
        keep = protected(v)
        ex = v.store.db.execute
        doomed: set[int] = set()
        # (1) ältere Fassungen jeder Karte
        doomed |= {r["seq"] for r in v.store.q(
            "SELECT f.seq FROM fassungen f JOIN karten k ON k.id=f.karte WHERE f.seq<>k.aktuell")}
        # (2) Tageskarten anderer Tage und stillgelegte Typen ganz
        today = _today_keep(v, now)
        marks = ",".join("?" * len(typen.MATRIX_TYPES + typen.RETIRED_TYPES))
        for r in v.store.q(f"SELECT f.seq, k.id, k.typ FROM fassungen f JOIN karten k ON k.id=f.karte "
                           f"WHERE k.typ IN ({marks})", typen.MATRIX_TYPES + typen.RETIRED_TYPES):
            if typen.is_retired(r["typ"]) or r["id"] not in today:
                doomed.add(r["seq"])
        # (3) fertige Overlays ganz
        done = _done_overlays(v, now)
        for i in range(0, len(done), 500):
            part = done[i:i + 500]
            doomed |= {r["seq"] for r in v.store.q(
                f"SELECT seq FROM fassungen WHERE karte IN ({','.join('?' * len(part))})", part)}
        out = {"fassungen": _drop_versions(v, sorted(doomed - keep))}
        # (4) Zustellungen
        out["zustellungen"] = _trim_deliveries(v)
        out["karten"] = ex("DELETE FROM karten WHERE id NOT IN (SELECT karte FROM fassungen)").rowcount
        # aktuelle Fassung gelöscht, ältere geschützt (Rahmen zeigt sie noch): die geschützte wird aktuell
        ex("UPDATE karten SET aktuell=(SELECT MAX(seq) FROM fassungen WHERE karte=karten.id) "
           "WHERE aktuell NOT IN (SELECT seq FROM fassungen)")
        ex("DELETE FROM abgeloest WHERE karte NOT IN (SELECT id FROM karten) OR ts<?", (now - INTERACTIONS_MAX,))
        ex("DELETE FROM interaktionen WHERE karte IS NULL OR karte NOT IN (SELECT id FROM karten) OR ts<?",
           (now - INTERACTIONS_MAX,))
        ex("DELETE FROM geschlossen WHERE karte NOT IN (SELECT id FROM karten)")   # Spec 045
        ex("DELETE FROM kopplungen WHERE ts<?", (now - 86400,))
        ex("DELETE FROM anforderungen WHERE ts<?", (now - 86400,))
    v.store.prune_audit(now - audit)
    v.store.set_meta("aufgeraeumt", str(now))
    if any(out.values()):
        log.info("Aufgeräumt: %s", out)
        v.store.audit("karten", "aufgeraeumt", geschuetzt=len(keep), **out)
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
