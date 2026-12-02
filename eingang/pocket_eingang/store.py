"""SQLite der Eingangs-Queue (data-model.md): Schema, Zugriff mit Lock, Transaktionen."""
from __future__ import annotations

import contextlib
import sqlite3
import threading
from pathlib import Path

from . import livesperre

VERSION = "1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS themen (name TEXT PRIMARY KEY, titel TEXT, pos REAL, erstellt REAL);
CREATE TABLE IF NOT EXISTS eintraege (
  id TEXT PRIMARY KEY, seq INTEGER UNIQUE, art TEXT, quelle TEXT, geraet TEXT, erstellt REAL, text TEXT,
  audio TEXT, meta TEXT, zustand TEXT, park_grund TEXT, versuche INTEGER DEFAULT 0, thema TEXT, projekt TEXT,
  typ TEXT, dringend INTEGER DEFAULT 0, ziel_rolle TEXT, kurz TEXT, einordnung TEXT, pos REAL, batch TEXT,
  zusammengelegt_in TEXT, warnung TEXT, notiz TEXT, inhalt_hash TEXT, geaendert REAL, seit REAL);
CREATE INDEX IF NOT EXISTS eintraege_ordnung ON eintraege(zustand, thema, pos);
CREATE TABLE IF NOT EXISTS verlauf (
  id INTEGER PRIMARY KEY AUTOINCREMENT, eintrag TEXT, ts REAL, von TEXT, nach TEXT, grund TEXT, akteur TEXT);
CREATE INDEX IF NOT EXISTS verlauf_eintrag ON verlauf(eintrag, id);
CREATE TABLE IF NOT EXISTS batches (id TEXT PRIMARY KEY, erstellt REAL, akteur TEXT, eintraege TEXT);
CREATE TABLE IF NOT EXISTS ausgang (
  id TEXT PRIMARY KEY, rolle TEXT, art TEXT, thema TEXT, text TEXT, bezug TEXT, status TEXT, notiz TEXT,
  erstellt REAL, geaendert REAL, hash TEXT UNIQUE);
"""


class Store:
    def __init__(self, path: Path):
        livesperre.guard(path, "Datenbank der Eingangs-Queue")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")     # Quittung erst nach dauerhaftem Schreiben
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.executescript(SCHEMA)
        self.lock = threading.RLock()
        self.depth = 0
        self.x("INSERT OR IGNORE INTO meta VALUES ('version', ?)", (VERSION,))

    def q(self, sql: str, args=()) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def one(self, sql: str, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args=()) -> int:
        with self.lock:
            return self.db.execute(sql, args).rowcount

    @contextlib.contextmanager
    def tx(self):
        """Transaktion (verschachtelbar; nur die äußerste schreibt)."""
        with self.lock:
            outer = self.depth == 0
            if outer:
                self.db.execute("BEGIN IMMEDIATE")
            self.depth += 1
            try:
                yield
            except BaseException:
                self.depth -= 1
                if outer:
                    self.db.execute("ROLLBACK")
                raise
            self.depth -= 1
            if outer:
                self.db.execute("COMMIT")

    def meta(self, key: str, default: str = "") -> str:
        row = self.one("SELECT v FROM meta WHERE k=?", (key,))
        return row["v"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self.x("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))
