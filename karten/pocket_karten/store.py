"""SQLite des Kartenverteilers (data-model.md): Schema, Zugriff mit Lock, Protokoll mit Hash-Kette."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path

from . import livesperre

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS quellen (id TEXT PRIMARY KEY, vorgabe TEXT NOT NULL, erstmals REAL);
CREATE TABLE IF NOT EXISTS typen (name TEXT PRIMARY KEY, quelle TEXT, erstmals REAL);
CREATE TABLE IF NOT EXISTS geraete (
  id TEXT PRIMARY KEY, name TEXT, art TEXT, profil TEXT, interaktiv INTEGER, weg TEXT, freigabe TEXT,
  zustand TEXT, schluessel_hash TEXT, zugang TEXT, bestand INTEGER DEFAULT 0, gaeste INTEGER DEFAULT 0,
  aktualisierung TEXT, angelegt REAL, zuletzt REAL, naechstes_wecken REAL, letzte_zustellung REAL);
CREATE UNIQUE INDEX IF NOT EXISTS geraete_hash ON geraete(schluessel_hash) WHERE schluessel_hash <> '';
CREATE TABLE IF NOT EXISTS matrix (typ TEXT, geraet TEXT, an INTEGER, PRIMARY KEY (typ, geraet));
CREATE TABLE IF NOT EXISTS karten (
  id INTEGER PRIMARY KEY AUTOINCREMENT, schluessel TEXT UNIQUE, quelle TEXT, typ TEXT, thema TEXT, job TEXT,
  aktuell INTEGER, ziel TEXT);
CREATE TABLE IF NOT EXISTS fassungen (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, karte INTEGER, nummer INTEGER, body TEXT, vertraulichkeit TEXT,
  abgeleitet INTEGER DEFAULT 0, ts REAL);
CREATE INDEX IF NOT EXISTS fassungen_karte ON fassungen(karte, seq);
CREATE TABLE IF NOT EXISTS zustellungen (
  seq INTEGER, geraet TEXT, ergebnis TEXT, grund TEXT, bild TEXT, ts REAL, PRIMARY KEY (seq, geraet));
CREATE INDEX IF NOT EXISTS zustellungen_geraet ON zustellungen(geraet, seq);
-- zustellungen.bild: nur der SHA-256 des gelieferten Bildes; PNGs speichert der Verteiler nicht (Spec 040)
CREATE TABLE IF NOT EXISTS interaktionen (
  id TEXT PRIMARY KEY, geraet TEXT, seq INTEGER, karte INTEGER, aktion TEXT, eintrag TEXT, wert TEXT, ziel TEXT,
  ergebnis TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS kopplungen (
  id TEXT PRIMARY KEY, code_hash TEXT, geheim_hash TEXT, art TEXT, name TEXT, zustand TEXT, geraet TEXT,
  schluessel TEXT, ablauf REAL, ts REAL);
CREATE TABLE IF NOT EXISTS anforderungen (schluessel TEXT PRIMARY KEY, quelle TEXT, geraet TEXT, ts REAL, frist REAL);
-- Nachtrag Spec 040 (02.12.): nur die Zuordnung gelöschter Fassungen zu ihrer Karte (für veraltete Antworten)
CREATE TABLE IF NOT EXISTS abgeloest (seq INTEGER PRIMARY KEY, karte INTEGER, ts REAL);
-- Spec 045: Fenster, die ein Gerät geschlossen oder beantwortet hat; jede weitere Fassung dieser Karte bleibt dort weg
CREATE TABLE IF NOT EXISTS geschlossen (karte INTEGER, geraet TEXT, ts REAL, PRIMARY KEY (karte, geraet));
CREATE TABLE IF NOT EXISTS upload_zustand (geraet TEXT PRIMARY KEY, zustand TEXT);
CREATE TABLE IF NOT EXISTS protokoll (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, akteur TEXT, ereignis TEXT, daten TEXT, prev TEXT, hash TEXT);
"""

GENESIS = "0" * 64


def chain_hash(prev: str, ts: float, actor: str, event: str, data: str) -> str:
    canon = json.dumps({"ts": round(ts, 3), "akteur": actor, "ereignis": event, "daten": data},
                       sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((prev + canon).encode()).hexdigest()


class Store:
    def __init__(self, path: Path):
        livesperre.guard(path, "Datenbank des Kartenverteilers")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.executescript(SCHEMA)
        # Spec 025: Zielgerät je Karte (leer = alle Geräte nach Matrix); ältere Datenbanken nachziehen
        if "ziel" not in [r[1] for r in self.db.execute("PRAGMA table_info(karten)")]:
            self.db.execute("ALTER TABLE karten ADD COLUMN ziel TEXT")
        # Nachtrag Spec 039 (02.12.): vom Verteiler vorgerollte Tageskarte (Schlüssel der Vorlage, '' = geliefert)
        if "vorgerollt" not in [r[1] for r in self.db.execute("PRAGMA table_info(karten)")]:
            self.db.execute("ALTER TABLE karten ADD COLUMN vorgerollt TEXT DEFAULT ''")
        # Nachtrag Spec 040 (02.12.): Zeit der letzten echten Lieferung (ältere Fassungen sind dann schon weg)
        if "geliefert" not in [r[1] for r in self.db.execute("PRAGMA table_info(karten)")]:
            self.db.execute("ALTER TABLE karten ADD COLUMN geliefert REAL")
        # Spec 042: zuletzt genutztes Format je Gerät ('' = noch nie abgerufen, 'alt' oder 'tiles-1'); additiv
        if "format" not in [r[1] for r in self.db.execute("PRAGMA table_info(geraete)")]:
            self.db.execute("ALTER TABLE geraete ADD COLUMN format TEXT DEFAULT ''")
        self.lock = threading.RLock()
        self.depth = 0

    # ---------- Zugriff ----------
    def q(self, sql: str, args=()) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def one(self, sql: str, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args=()) -> int:
        with self.lock:
            return self.db.execute(sql, args).lastrowid

    def tx(self):
        """Transaktion: ``with store.tx(): …`` (verschachtelt über das RLock)."""
        store = self

        class _Tx:
            def __enter__(self):
                store.lock.acquire()
                if store.depth == 0:
                    store.db.execute("BEGIN IMMEDIATE")
                store.depth += 1
                return store

            def __exit__(self, exc_type, *_):
                try:
                    store.depth -= 1
                    if store.depth == 0:
                        store.db.execute("ROLLBACK" if exc_type else "COMMIT")
                finally:
                    store.lock.release()
                return False

        return _Tx()

    def meta(self, k: str, default: str = "") -> str:
        row = self.one("SELECT v FROM meta WHERE k=?", (k,))
        return row["v"] if row else default

    def set_meta(self, k: str, v: str) -> None:
        self.x("INSERT INTO meta (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))

    # ---------- Protokoll ----------
    def audit(self, actor: str, event: str, **data) -> None:
        text = json.dumps(data, sort_keys=True, ensure_ascii=False)
        with self.lock:
            last = self.one("SELECT hash FROM protokoll ORDER BY id DESC LIMIT 1")
            prev = last["hash"] if last else self.meta("protokoll_anker", GENESIS)
            ts = time.time()
            self.x("INSERT INTO protokoll (ts, akteur, ereignis, daten, prev, hash) VALUES (?,?,?,?,?,?)",
                   (ts, actor, event, text, prev, chain_hash(prev, ts, actor, event, text)))

    def verify(self) -> str:
        prev = self.meta("protokoll_anker", GENESIS)
        for r in self.q("SELECT * FROM protokoll ORDER BY id"):
            if r["prev"] != prev or chain_hash(prev, r["ts"], r["akteur"], r["ereignis"], r["daten"]) != r["hash"]:
                return f"gebrochen bei {r['id']}"
            prev = r["hash"]
        return "unverändert"

    def prune_audit(self, before: float) -> None:
        with self.lock:
            last = self.one("SELECT id, hash FROM protokoll WHERE ts < ? ORDER BY id DESC LIMIT 1", (before,))
            if last:
                self.set_meta("protokoll_anker", last["hash"])
                self.x("DELETE FROM protokoll WHERE id <= ?", (last["id"],))
