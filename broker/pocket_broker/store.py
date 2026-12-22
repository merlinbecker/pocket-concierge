"""SQLite des Brokers: alles außer den Geheimniswerten (die liegen nur in OpenBao).

Tabellen: ``secrets`` (Metadaten, Ziel-Bindung, Attribute), ``requests`` (Anfragen der Rollen),
``grants`` (Freigaben), ``web_accounts`` (GitHub-Konten der Webseite, Spec 017), ``state`` (Schlüssel/Wert), ``audit`` (verkettetes Protokoll) und mit
Härtung H1 ``priv_requests``/``priv_grants`` (privilegierte Aktionen, Spec 016).

Das Protokoll ist eine Hash-Kette: ``hash = SHA-256(prev_hash || kanonisches JSON des Eintrags)``.
Wird ein Eintrag geändert, gelöscht oder eingefügt, passt die Kette ab dort nicht mehr (``verify``).
Alte Einträge (Standard 90 Tage) werden mit einem Anker entfernt: Der Hash des letzten entfernten
Eintrags bleibt in ``state.audit_anchor``, die Prüfung beginnt dort.
"""
import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS secrets (
  name TEXT PRIMARY KEY, kind TEXT NOT NULL, base_url TEXT, methods TEXT, paths TEXT, header TEXT,
  attributes TEXT, redact_prefix TEXT, service TEXT, credential TEXT, fields TEXT, hint TEXT,
  created REAL, updated REAL, delivered REAL);
CREATE TABLE IF NOT EXISTS requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL, secret TEXT NOT NULL, mode TEXT NOT NULL,
  duration TEXT, purpose TEXT, state TEXT NOT NULL, reason TEXT, created REAL, decided REAL, grant_id INTEGER);
CREATE INDEX IF NOT EXISTS requests_state ON requests (state);
CREATE TABLE IF NOT EXISTS grants (
  id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL, secret TEXT NOT NULL, mode TEXT NOT NULL,
  created REAL, expires REAL, state TEXT NOT NULL, request_id INTEGER, ended REAL, tools TEXT);
CREATE INDEX IF NOT EXISTS grants_lookup ON grants (identity, secret, state);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS web_accounts (
  id INTEGER PRIMARY KEY, login TEXT, owner INTEGER NOT NULL DEFAULT 0, sites TEXT NOT NULL DEFAULT '*',
  created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL,
  secret TEXT, target TEXT, result TEXT, size INTEGER, detail TEXT, prev TEXT NOT NULL, hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS audit_ts ON audit (ts);
CREATE TABLE IF NOT EXISTS priv_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL, action TEXT NOT NULL, params TEXT NOT NULL,
  purpose TEXT, canonical TEXT NOT NULL, hash TEXT NOT NULL, display TEXT, klass TEXT, once_only INTEGER,
  state TEXT NOT NULL, mode TEXT, duration TEXT, created REAL, decided REAL, finished REAL, exit_code INTEGER,
  output TEXT, truncated INTEGER, reason TEXT, grant_id INTEGER);
CREATE INDEX IF NOT EXISTS priv_requests_state ON priv_requests (state);
CREATE TABLE IF NOT EXISTS priv_grants (
  id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL, action TEXT NOT NULL, hash TEXT NOT NULL,
  created REAL, expires REAL NOT NULL, state TEXT NOT NULL, request_id INTEGER, ended REAL);
CREATE INDEX IF NOT EXISTS priv_grants_lookup ON priv_grants (identity, hash, state);
"""

GENESIS = "0" * 64
AUDIT_FIELDS = ("ts", "actor", "event", "secret", "target", "result", "size", "detail")


def entry_hash(prev: str, entry: dict) -> str:
    body = json.dumps([entry.get(k) for k in AUDIT_FIELDS], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((prev + body).encode()).hexdigest()


def clip(value, n: int) -> str:
    """Text für Protokoll und Anzeige: druckbar, gekürzt."""
    text = "".join(ch if ch.isprintable() else " " for ch in str(value or ""))
    return text[:n]


# Bereiche des Protokolls auf der Seite (Spec 071): Präfixe der Ereignisse; ``betrieb`` ist alles andere
AUDIT_AREAS: dict[str, tuple[str, ...]] = {
    "github": ("github*",),
    "mcp": ("mcp-*",),
    "claude": ("claude-*",),
    "priv": ("priv-*",),
    "geheimnisse": ("geheimnis-*", "anfrage*", "freigabe*", "nutzung", "ausgeliefert"),
    "konten": ("webkonto-*",),
}

class Store:
    def __init__(self, path: Path, now=time.time):
        self.path = Path(path)
        self.now = now
        self.lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        old = os.umask(0o077)
        try:
            self.db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        finally:
            os.umask(old)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.executescript(SCHEMA)
        # Spec 059: Werkzeugliste je Freigabe (MCP); ältere Datenbanken bekommen die Spalte nachträglich
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(grants)").fetchall()}
        if "tools" not in cols:
            self.db.execute("ALTER TABLE grants ADD COLUMN tools TEXT")

    # ---------- Hilfen ----------

    def q(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def one(self, sql: str, args=()) -> dict | None:
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args=()) -> int:
        with self.lock:
            cur = self.db.execute(sql, args)
            return cur.lastrowid

    def get_state(self, key: str, default: str = "") -> str:
        row = self.one("SELECT value FROM state WHERE key=?", (key,))
        return row["value"] if row else default

    def set_state(self, key: str, value: str) -> None:
        self.x("INSERT INTO state(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, str(value)))

    # ---------- Protokoll ----------

    def audit(self, actor: str, event: str, secret: str = "", target: str = "", result: str = "",
              size: int | None = None, detail: str = "") -> dict:
        entry = {"ts": round(self.now(), 3), "actor": clip(actor, 80), "event": clip(event, 40),
                 "secret": clip(secret, 80), "target": clip(target, 300), "result": clip(result, 80),
                 "size": int(size) if size is not None else None, "detail": clip(detail, 200)}
        with self.lock:
            last = self.db.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
            prev = last["hash"] if last else self.get_state("audit_anchor", GENESIS)
            entry["prev"] = prev
            entry["hash"] = entry_hash(prev, entry)
            self.db.execute(
                "INSERT INTO audit(ts, actor, event, secret, target, result, size, detail, prev, hash) "
                "VALUES(:ts, :actor, :event, :secret, :target, :result, :size, :detail, :prev, :hash)", entry)
        return entry

    def verify_audit(self) -> tuple[bool, str]:
        """(in Ordnung, Meldung). Prüft die ganze Kette ab dem Anker."""
        with self.lock:
            prev = self.get_state("audit_anchor", GENESIS)
            last_id = None
            for row in self.db.execute("SELECT * FROM audit ORDER BY id"):
                r = dict(row)
                if last_id is not None and r["id"] != last_id + 1:
                    return False, f"Lücke vor Eintrag {r['id']}"
                if r["prev"] != prev or entry_hash(prev, r) != r["hash"]:
                    return False, f"Eintrag {r['id']} verändert oder Kette unterbrochen"
                prev, last_id = r["hash"], r["id"]
        return True, "unverändert"

    def prune_audit(self, days: int) -> int:
        cutoff = self.now() - days * 86400
        with self.lock:
            rows = self.db.execute("SELECT id, hash FROM audit WHERE ts < ? ORDER BY id", (cutoff,)).fetchall()
            if not rows:
                return 0
            self.db.execute("BEGIN")
            try:
                self.db.execute("DELETE FROM audit WHERE id <= ?", (rows[-1]["id"],))
                self.db.execute("INSERT INTO state(key, value) VALUES('audit_anchor', ?) "
                                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (rows[-1]["hash"],))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
        return len(rows)

    def audit_entries(self, limit: int = 200, actor: str = "", secret: str = "", event: str = "",
                      before: int | None = None, area: str = "", identity: str = "") -> list[dict]:
        """Neueste zuerst. ``before``: nur Einträge mit kleinerer ID (Seiten, Spec 071); ``area``: Bereich nach
        dem Präfix des Ereignisses (``AUDIT_AREAS``, ``betrieb`` = alles andere); ``identity``: Akteur oder Ziel."""
        sql, args = "SELECT id, ts, actor, event, secret, target, result, size, detail FROM audit WHERE 1=1", []
        for col, val in (("actor", actor), ("secret", secret), ("event", event)):
            if val:
                sql += f" AND {col} = ?"
                args.append(val)
        if identity:
            sql += " AND (actor = ? OR target = ?)"
            args += [identity, identity]
        if area:
            if area == "betrieb":
                pats = [p for ps in AUDIT_AREAS.values() for p in ps]
                sql += " AND NOT (" + " OR ".join("event GLOB ?" for _ in pats) + ")"
            elif area in AUDIT_AREAS:
                pats = list(AUDIT_AREAS[area])
                sql += " AND (" + " OR ".join("event GLOB ?" for _ in pats) + ")"
            else:
                raise ValueError("Bereich unbekannt")
            args += pats
        if before is not None:
            sql += " AND id < ?"
            args.append(int(before))
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(max(1, min(int(limit), 1000)))
        return self.q(sql, args)
