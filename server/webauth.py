"""Login der Web-UI: Passwort-Hash, Sitzungen, CSRF-Token und Bremse gegen Durchprobieren (Spec 008),
Anmeldemodi und Zustand der GitHub-Anmeldung (Spec 015, Ablauf in ghauth.py).

Bibliothek für main.py und kleines Kommandozeilenwerkzeug für pocket-web-password:

    printf '%s' "$pw" | python -I webauth.py hash     # Hash zu einem Passwort (stdin)
    python -I webauth.py new                           # Zeile 1: Zufallspasswort, Zeile 2: Hash
    python -I webauth.py emergency --db <pdc.db>       # Einmalwert für den Notzugang (Spec 015)

Das Passwort kommt nie über Argumente oder Umgebung. Gespeichert wird nur der argon2id-Hash
(server.env) und von Sitzungen nur der SHA-256 ihres Geheimnisses (SQLite).
"""
import hashlib
import hmac
import ipaddress
import logging
import secrets
import string
import sys
import threading
import time

try:
    import argon2
    from argon2.exceptions import InvalidHashError, VerificationError
except ImportError:  # fail-closed: ohne argon2 gibt es keinen Login
    argon2 = None

log = logging.getLogger("pdc.web")

MIN_PASSWORD = 20
FAILS_PER_MINUTE = 5        # je Quelle
GLOBAL_PER_MINUTE = 30      # öffentlicher Eingang insgesamt
LOCK_BASE = 60              # erste Sperre: 1 Minute
LOCK_MAX = 24 * 3600        # längste Sperre: 24 Stunden
LEVEL_MAX = 12              # 60 s · 2^11 > 24 h
LEVEL_RESET = 24 * 3600     # so lange ohne Fehlversuch nach Sperrende: Stufe zurück auf 0
ENTRANCE_LABEL = {"public": "öffentlich", "tailnet": "tailnet", "local": "lokal"}
# Anmeldemodi (Spec 015): Standard password, GitHub nur auf ausdrücklichen Wunsch
MODES = ("password", "both", "github")
MODE_ALIASES = {"password+github": "both", "github+password": "both"}
FLOW_TTL = 600              # Anmeldeversuch über GitHub: 10 Minuten, einmal
EMERGENCY_TTL = 600         # Notzugang (Teil B): Einmal-Link 10 Minuten gültig
EMERGENCY_SESSION = 12 * 3600   # Sitzung über den Notzugang: 12 Stunden
EMERGENCY_TAG = "emergency"     # Bindung: gilt in jedem Modus
STARTS_PER_MINUTE = 10      # Starts je Quelle und Minute

SCHEMA = """
CREATE TABLE IF NOT EXISTS web_sessions (
  id_hash TEXT PRIMARY KEY, created REAL, expires REAL, last_used REAL, entrance TEXT, pw_tag TEXT);
CREATE TABLE IF NOT EXISTS web_failures (source TEXT, entrance TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS web_failures_ts ON web_failures (ts);
CREATE TABLE IF NOT EXISTS web_locks (
  source TEXT PRIMARY KEY, level INTEGER, until REAL, locked_at REAL, last_fail REAL);
CREATE TABLE IF NOT EXISTS web_oauth (
  id_hash TEXT PRIMARY KEY, state TEXT, verifier TEXT, next TEXT, entrance TEXT, source TEXT, created REAL,
  used TEXT);
CREATE INDEX IF NOT EXISTS web_oauth_created ON web_oauth (created);
CREATE TABLE IF NOT EXISTS web_github_logins (ts REAL, entrance TEXT, two_fa INTEGER);
CREATE TABLE IF NOT EXISTS web_emergency (hash TEXT PRIMARY KEY, created REAL, expires REAL, used REAL);
"""


def normalize_mode(value: str | None) -> tuple[str, bool]:
    """(Modus, gültig). Leer = password; Unbekanntes ebenfalls password (gültig=False)."""
    v = (value or "").strip().strip("'\"").lower()
    v = MODE_ALIASES.get(v, v)
    if not v:
        return "password", True
    return (v, True) if v in MODES else ("password", False)


# ---------- Passwort ----------

def clean_hash(value: str | None) -> str:
    """Wert aus server.env: Leerraum und ein umschließendes Paar Anführungszeichen entfernen."""
    v = (value or "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1].strip()
    return v


def hash_is_valid(value: str) -> bool:
    if argon2 is None or not value.startswith("$argon2"):
        return False
    try:
        argon2.extract_parameters(value)
    except (InvalidHashError, ValueError):
        return False
    return True


def hash_password(password: str, fast: bool = False) -> str:
    """argon2id mit den Standardparametern von argon2-cffi (RFC 9106); fast nur für Tests."""
    if argon2 is None:
        raise RuntimeError("argon2-cffi fehlt")
    hasher = argon2.PasswordHasher(time_cost=1, memory_cost=8, parallelism=1) if fast else argon2.PasswordHasher()
    return hasher.hash(password)


def generate_password() -> str:
    """24 Zufallszeichen (A–Z, a–z, 0–9, rund 143 Bit) in vier Sechsergruppen."""
    alphabet = string.ascii_letters + string.digits
    chars = "".join(secrets.choice(alphabet) for _ in range(24))
    return "-".join(chars[i:i + 6] for i in range(0, 24, 6))


# ---------- Quelle ----------

def source_key(entrance: str, forwarded_for: str | None, login: str | None) -> str:
    """Wovon Fehlversuche gezählt werden (research.md Punkt 4)."""
    if entrance == "tailnet":
        return f"ts:{(login or '').strip().lower()[:200]}"
    if entrance == "local":
        return "local"
    last = (forwarded_for or "").split(",")[-1].strip()
    try:
        ip = ipaddress.ip_address(last)
    except ValueError:
        return "pub:unbekannt"
    if ip.version == 6:
        if ip.ipv4_mapped:
            return f"pub:{ip.ipv4_mapped}"
        return "pub:" + str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return f"pub:{ip}"


# ---------- Login, Sitzungen, Bremse ----------

class WebAuth:
    """Zustand in SQLite über q(sql, args); Uhr über self.now (in Tests ersetzbar)."""

    def __init__(self, q, password_hash: str = "", session_days: float = 30, not_before: float = 0,
                 unlock_at: float = 0, now=time.time, mode: str = "password", github_days: float = 7):
        self.q = q
        self.password_hash = clean_hash(password_hash)
        self.configured = hash_is_valid(self.password_hash)   # Passwort gesetzt (Spec 008)
        self.pw_tag = hashlib.sha256(self.password_hash.encode()).hexdigest()[:16] if self.configured else ""
        self.mode = mode if mode in MODES else "password"
        self.github_tags: dict = {}   # Tag → Konto (ghauth.Account); setzt main.py aus der aktuellen Kontenliste
        self.lifetime = max(1.0, min(float(session_days), 365.0)) * 86400
        self.github_lifetime = max(1.0, min(float(github_days), 365.0)) * 86400
        self.not_before = float(not_before or 0)
        self.unlock_at = float(unlock_at or 0)
        self.now = now
        self._verify = threading.Lock()
        self._hasher = argon2.PasswordHasher() if argon2 else None
        for stmt in SCHEMA.strip().split(";"):
            if stmt.strip():
                self.q(stmt)
        if "origin" not in {r["name"] for r in self.q("PRAGMA table_info(web_sessions)")}:
            self.q("ALTER TABLE web_sessions ADD COLUMN origin TEXT DEFAULT 'password'")

    # --- Modus ---

    @property
    def password_allowed(self) -> bool:
        return self.configured and self.mode in ("password", "both")

    @property
    def github_allowed(self) -> bool:
        return bool(self.github_tags) and self.mode in ("both", "github")

    def _tag_for(self, origin: str) -> str:
        """Erwartete Bindung einer Sitzung dieser Herkunft im aktuellen Zustand, '' = ungültig.
        GitHub-Sitzungen sind je Konto gebunden (siehe account_of)."""
        if origin == "github":
            return ""
        if origin in (None, "", "password"):
            return self.pw_tag if self.password_allowed else ""
        if origin == "emergency":
            return EMERGENCY_TAG
        return ""

    def startup(self):
        """Beim Start: widerrufene und abgelaufene Sitzungen löschen, Laufzeit kürzen, Sperren ggf. aufheben."""
        now = self.now()
        self.q("DELETE FROM web_sessions WHERE expires<=? OR created<?", (now, self.not_before))
        self.q("UPDATE web_sessions SET expires=MIN(expires, ?) WHERE COALESCE(origin, 'password')<>'github'",
               (now + self.lifetime,))
        self.q("UPDATE web_sessions SET expires=MIN(expires, ?) WHERE origin='github'", (now + self.github_lifetime,))
        self.q("DELETE FROM web_oauth WHERE created<?", (now - 3600,))
        self.q("DELETE FROM web_emergency WHERE expires<?", (now - 86400,))
        done = self.q("SELECT v FROM state WHERE k='web_unlock_done'")
        if self.unlock_at and (not done or float(done[0]["v"]) < self.unlock_at):
            self.unlock()
            self.q("INSERT OR REPLACE INTO state VALUES ('web_unlock_done', ?)", (str(self.unlock_at),))
            log.warning("Alle Login-Sperren aufgehoben (PDC_WEB_UNLOCK_AT)")

    def unlock(self):
        self.q("DELETE FROM web_locks")
        self.q("DELETE FROM web_failures")
        self.q("DELETE FROM state WHERE k='web_brake_at'")

    # --- Sitzungen ---

    @staticmethod
    def _id(secret: str) -> str:
        return hashlib.sha256(secret.encode()).hexdigest()

    @staticmethod
    def csrf_for(secret: str) -> str:
        return hmac.new(secret.encode(), b"csrf", hashlib.sha256).hexdigest()

    def create_session(self, entrance: str, origin: str = "password", tag: str = "") -> tuple[str, float]:
        """Neue Sitzung; bei origin='github' ist tag die Bindung an das Konto (ghauth.Account.tag)."""
        now = self.now()
        secret = secrets.token_urlsafe(32)
        expires = now + {"github": self.github_lifetime, "emergency": EMERGENCY_SESSION}.get(origin, self.lifetime)
        self.q("DELETE FROM web_sessions WHERE expires<=?", (now,))
        self.q("INSERT INTO web_sessions (id_hash, created, expires, last_used, entrance, pw_tag, origin) "
               "VALUES (?,?,?,?,?,?,?)", (self._id(secret), now, expires, now, entrance,
                                          tag if origin == "github" else self._tag_for(origin), origin))
        return secret, expires

    def session(self, secret: str | None, entrance: str):
        """Gültige Sitzung (Zeile) oder None. Gilt nur am eigenen Eingang und für den aktuellen Hash."""
        if not secret or len(secret) > 200:
            return None
        rows = self.q("SELECT * FROM web_sessions WHERE id_hash=?", (self._id(secret),))
        if not rows:
            return None
        row, now = rows[0], self.now()
        if row["origin"] == "github":
            valid = self.account_of(row) is not None
        else:
            tag = self._tag_for(row["origin"])
            valid = bool(tag) and hmac.compare_digest(row["pw_tag"] or "", tag)
        if (row["expires"] <= now or row["created"] < self.not_before or row["entrance"] != entrance
                or not valid):
            return None
        if now - (row["last_used"] or 0) > 60:
            self.q("UPDATE web_sessions SET last_used=? WHERE id_hash=?", (now, row["id_hash"]))
        return row

    def delete_session(self, secret: str):
        self.q("DELETE FROM web_sessions WHERE id_hash=?", (self._id(secret),))

    def account_of(self, row):
        """Konto einer GitHub-Sitzung (ghauth.Account) oder None (andere Herkunft, Konto nicht mehr erlaubt)."""
        if not row or row["origin"] != "github" or not self.github_allowed:
            return None
        return self.github_tags.get(row["pw_tag"] or "")

    def drop_github_sessions(self, keep_tags) -> int:
        """GitHub-Sitzungen löschen, deren Konto nicht mehr in der Liste steht (Spec 017, FR-006)."""
        keep = list(keep_tags)
        sql = "SELECT COUNT(*) AS n FROM web_sessions WHERE origin='github'"
        cond = f" AND pw_tag NOT IN ({','.join('?' * len(keep))})" if keep else ""
        n = self.q(sql + cond, keep)[0]["n"]
        if n:
            self.q("DELETE FROM web_sessions WHERE origin='github'" + cond, keep)
            log.warning("%d GitHub-Sitzung(en) beendet: Konto nicht mehr erlaubt", n)
        return n

    # --- Bremse ---

    def _lock_row(self, source: str):
        rows = self.q("SELECT * FROM web_locks WHERE source=?", (source,))
        return rows[0] if rows else None

    def blocked(self, source: str, entrance: str) -> int:
        """Sekunden bis zum nächsten erlaubten Versuch, 0 = frei."""
        now = self.now()
        row = self._lock_row(source)
        if row and row["until"] > now:
            return int(row["until"] - now) + 1
        if entrance == "public":
            minute = now - now % 60
            n = self.q("SELECT COUNT(*) AS n FROM web_failures WHERE entrance='public' AND ts>=?", (minute,))[0]["n"]
            if n >= GLOBAL_PER_MINUTE:
                last = self.q("SELECT v FROM state WHERE k='web_brake_at'")
                if not last or float(last[0]["v"]) < minute:
                    log.warning("Gesamtbremse aktiv: %d Fehlversuche über den öffentlichen Eingang in dieser Minute", n)
                self.q("INSERT OR REPLACE INTO state VALUES ('web_brake_at', ?)", (str(now),))
                return int(minute + 60 - now) + 1
        return 0

    def failure(self, source: str, entrance: str):
        """Fehlversuch von außen melden (z. B. fremdes GitHub-Konto, falscher state)."""
        self._failure(source, entrance)

    def _failure(self, source: str, entrance: str):
        now = self.now()
        self.q("DELETE FROM web_failures WHERE ts<?", (now - 3600,))
        self.q("INSERT INTO web_failures VALUES (?,?,?)", (source, entrance, now))
        row = self._lock_row(source)
        quiet = now - max(row["last_fail"] or 0, row["until"] or 0) if row else 0
        level = row["level"] if row and quiet <= LEVEL_RESET else 0   # 24 h ruhig nach Sperrende: Stufe 0
        since = max(now - 60, row["locked_at"] if row and level else 0)
        n = self.q("SELECT COUNT(*) AS n FROM web_failures WHERE source=? AND ts>?", (source, since))[0]["n"]
        until, locked_at = (row["until"], row["locked_at"]) if row and level else (0, 0)
        if n >= FAILS_PER_MINUTE:
            level = min(level + 1, LEVEL_MAX)
            until, locked_at = now + min(LOCK_BASE * 2 ** (level - 1), LOCK_MAX), now
            log.warning("Login-Sperre: eingang=%s quelle=%s stufe=%d dauer=%ds",
                        ENTRANCE_LABEL.get(entrance, entrance), source, level, int(until - now))
        self.q("INSERT OR REPLACE INTO web_locks VALUES (?,?,?,?,?)", (source, level, until, locked_at, now))
        log.warning("Login fehlgeschlagen: eingang=%s quelle=%s versuche=%d stufe=%d",
                    ENTRANCE_LABEL.get(entrance, entrance), source, n, level)

    def attempt(self, source: str, entrance: str, password: str) -> tuple[str, int]:
        """Ein Login-Versuch: ("ok", 0), ("fail", 0) oder ("blocked", Sekunden). Prüfungen nacheinander."""
        wait = self.blocked(source, entrance)
        if wait:
            return "blocked", wait
        with self._verify:
            wait = self.blocked(source, entrance)   # während des Wartens kann eine Sperre entstanden sein
            if wait:
                return "blocked", wait
            ok = False
            if self.configured and self._hasher:
                try:
                    ok = self._hasher.verify(self.password_hash, password)
                except (VerificationError, InvalidHashError):
                    ok = False
            if not ok:
                self._failure(source, entrance)
                return "fail", 0
        self.q("DELETE FROM web_locks WHERE source=?", (source,))
        self.q("DELETE FROM web_failures WHERE source=?", (source,))
        return "ok", 0

    # --- GitHub: Anmeldeversuche (state, PKCE-Verifier, Ziel) ---

    def starts_last_minute(self, source: str) -> int:
        return self.q("SELECT COUNT(*) AS n FROM web_oauth WHERE source=? AND created>?",
                      (source, self.now() - 60))[0]["n"]

    def start_flow(self, entrance: str, source: str, nxt: str, verifier: str) -> tuple[str, str]:
        """Neuer Anmeldeversuch: (Geheimnis für das Cookie, state). Gespeichert nur serverseitig."""
        now = self.now()
        secret, state = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.q("DELETE FROM web_oauth WHERE created<?", (now - 3600,))
        self.q("INSERT INTO web_oauth VALUES (?,?,?,?,?,?,?,NULL)",
               (self._id(secret), state, verifier, nxt, entrance, source, now))
        return secret, state

    def take_flow(self, secret: str | None):
        """Anmeldeversuch zum Cookie, höchstens einmal und höchstens FLOW_TTL alt; sonst None."""
        if not secret or len(secret) > 200:
            return None
        mark = secrets.token_hex(8)
        self.q("UPDATE web_oauth SET used=? WHERE id_hash=? AND used IS NULL AND created>?",
               (mark, self._id(secret), self.now() - FLOW_TTL))
        rows = self.q("SELECT * FROM web_oauth WHERE id_hash=? AND used=?", (self._id(secret), mark))
        return rows[0] if rows else None

    def record_github_login(self, entrance: str, two_fa):
        self.q("DELETE FROM web_github_logins WHERE ts<?", (self.now() - 90 * 86400,))
        self.q("INSERT INTO web_github_logins VALUES (?,?,?)",
               (self.now(), entrance, None if two_fa is None else int(bool(two_fa))))

    def github_logins(self) -> dict:
        """Letzte erfolgreiche GitHub-Anmeldung je Zone: {zone: {"ts": …, "two_fa": …}}."""
        out = {}
        for r in self.q("SELECT entrance, MAX(ts) AS ts FROM web_github_logins GROUP BY entrance"):
            two = self.q("SELECT two_fa FROM web_github_logins WHERE entrance=? AND ts=?", (r["entrance"], r["ts"]))
            out[r["entrance"]] = {"ts": int(r["ts"]), "two_fa": None if two[0]["two_fa"] is None else bool(two[0]["two_fa"])}
        return out

    # --- Notzugang (Teil B): Einmal-Link vom Terminal ---

    def take_emergency(self, value: str | None) -> bool:
        """Einmalwert einlösen: True genau einmal, solange nicht abgelaufen."""
        if not value or len(value) > 200:
            return False
        now = self.now()
        h = self._id(value)
        mark = now + secrets.randbelow(10**6) / 1e9   # eindeutige Marke: bei gleichzeitigen Anfragen gewinnt eine
        self.q("UPDATE web_emergency SET used=? WHERE hash=? AND used IS NULL AND expires>?", (mark, h, now))
        return bool(self.q("SELECT 1 FROM web_emergency WHERE hash=? AND used=?", (h, mark)))

    def stats(self) -> dict:
        now = self.now()
        tags = [t for t in (self._tag_for("password"), EMERGENCY_TAG) if t]
        if self.github_allowed:
            tags += list(self.github_tags)
        sessions = self.q(f"SELECT COUNT(*) AS n FROM web_sessions WHERE expires>? AND created>=? AND pw_tag IN "
                          f"({','.join('?' * len(tags))})", (now, self.not_before, *tags))[0]["n"] if tags else 0
        locks = self.q("SELECT COUNT(*) AS n FROM web_locks WHERE until>?", (now,))[0]["n"]
        brake = self.q("SELECT v FROM state WHERE k='web_brake_at'")
        return {"password": self.configured, "sessions": sessions, "locks": locks,
                "brake_last_hour": bool(brake and now - float(brake[0]["v"]) < 3600)}


# ---------- Kommandozeile (pocket-web-password, pocket-web-login) ----------

def new_emergency(db_path: str, now: float | None = None) -> str:
    """Legt einen Einmalwert für den Notzugang an (nur der SHA-256 wird gespeichert) und gibt ihn zurück.

    Läuft als Dienstnutzer (pocket-web-login), damit die Datenbank dessen Eigentum bleibt."""
    import sqlite3
    now = time.time() if now is None else now
    value = secrets.token_urlsafe(32)
    con = sqlite3.connect(db_path, timeout=10)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS web_emergency "
                    "(hash TEXT PRIMARY KEY, created REAL, expires REAL, used REAL)")
        con.execute("DELETE FROM web_emergency WHERE expires<?", (now - 86400,))
        con.execute("INSERT INTO web_emergency VALUES (?,?,?,NULL)",
                    (hashlib.sha256(value.encode()).hexdigest(), now, now + EMERGENCY_TTL))
        con.commit()
    finally:
        con.close()
    return value


def _cli(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    try:
        if cmd == "hash":
            password = sys.stdin.read().removesuffix("\n")
            if len(password) < MIN_PASSWORD:
                print(f"Passwort zu kurz: mindestens {MIN_PASSWORD} Zeichen.", file=sys.stderr)
                return 1
            print(hash_password(password))
            return 0
        if cmd == "emergency" and len(argv) == 4 and argv[2] == "--db":
            print(new_emergency(argv[3]))
            return 0
        if cmd == "new":
            password = generate_password()
            print(password)
            print(hash_password(password))
            return 0
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 1
    print("Aufruf: webauth.py hash|new|emergency --db <pdc.db>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv))
