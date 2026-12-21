"""Claude-Anmeldung im Broker (Spec 061).

Der Broker verwaltet das langlebige Token aus ``claude setup-token``: Wert nur im Tresor (reservierter Name
``claude-anmeldung``), Ablaufdatum, Herkunft und Erinnerungen in der eigenen Datenbank. Er ist die Quelle der
Wahrheit, aber nicht die Laufzeitquelle: Nach jedem Eintragen legt er eine Spool-Marke ab, aus der root eine
geschützte Kopie für den Start der Rollen schreibt (``EnvironmentFile=-`` in ``pocket-role@.service``). So starten
die Rollen auch, wenn der Tresor nach einem Reboot versiegelt ist.

„Claude neu anmelden“ startet das offizielle, unveränderte ``claude setup-token`` in einem Pseudo-Terminal (os.openpty, Popen) unter
der Kennung des Brokers mit eigenem, temporärem ``HOME``. Der Broker zeigt nur den Link, reicht den Code des Nutzers
durch und liest das Token aus der Ausgabe; den OAuth-Ablauf von Claude Code baut er nicht nach.

Spec 062 ergänzt die volle Anmeldung: „Claude neu anmelden (volle Anmeldung …)“ startet ``claude auth login`` im selben
Rahmen. Nach dem Code liest der Broker die neue ``.credentials.json`` aus dem temporären ``HOME``, prüft sie und legt
sie als Spool-Marke ``claude-anmeldung-voll`` ab; root prüft noch einmal und ersetzt ``~/.claude/.credentials.json``
der Rollen-Kennung (``host/lib/claude_credentials.py``). Im Broker bleiben nur Ende der Anmeldung und Abo-Art für
Status und Erinnerungen, kein Wert: Nach der ersten Erneuerung durch Claude Code wäre eine Kopie ohnehin veraltet.

Der Wert erscheint nie im Protokoll, in Hinweisen, Antworten oder der Statusdatei.
"""
import json
import datetime
import fcntl
import logging
import os
import re
import select
import shutil
import signal
import struct
import subprocess
import tempfile
import termios
import threading
import time
import urllib.parse
from pathlib import Path

log = logging.getLogger("pkb.claude")

NAME = "claude-anmeldung"          # reservierter Name im Tresor und Spool-Marke
FULL = "claude-anmeldung-voll"     # Spec 062: Spool-Marke der vollen Anmeldung (.credentials.json)
YEAR = 365 * 86400
STAGES = (("14", 14), ("3", 3))    # Erinnerungen: Tage vor Ablauf
TOKEN_VALUE = re.compile(r"[A-Za-z0-9._-]{20,1000}")
TOKEN_OUT = re.compile(rb"sk-ant-oat\d\d-[A-Za-z0-9_-]{20,}(?=[^A-Za-z0-9_-])")
TOKEN_ANY = re.compile(r"sk-ant-[A-Za-z0-9_-]{6,}")
CODE = re.compile(r"[A-Za-z0-9_#.~+/=-]{8,600}")
OSC8 = re.compile(rb"\x1b\]8;[^;\x07\x1b]*;(https://[^\x07\x1b\s]+)")
URL_PLAIN = re.compile(rb"https://[A-Za-z0-9.-]+/[^\s\x07\x1b]+")
URL_HOSTS = ("claude.ai", "claude.com", "anthropic.com")
ERROR_LINE = re.compile(r"(OAuth error[^\n]*|[Ee]rror:[^\n]*)")
MAX_BUF = 256 * 1024
FLOW_TIMEOUT = 600.0               # Sekunden für den ganzen Vorgang
VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")
VARIANTS = {"token": ["setup-token"], "login": ["auth", "login"]}
CREDS_FILE = ".credentials.json"
CREDS_MAX = 16 * 1024
CREDS_AHEAD = 400 * 86400
CREDS_TOP = {"claudeAiOauth", "trustedDeviceToken"}
CREDS_SECRET = re.compile(r"[A-Za-z0-9._~+/=:-]{10,8192}")
CREDS_WORD = re.compile(r"[A-Za-z0-9._:-]{0,200}")
CREDS_SCOPE = re.compile(r"[A-Za-z0-9._:-]{1,100}")
CREDS_FIELDS = {"accessToken": "secret", "refreshToken": "secret", "expiresAt": "ms", "refreshTokenExpiresAt": "ms",
                "scopes": "scopes", "subscriptionType": "word", "subscriptionTypeSource": "word",
                "rateLimitTier": "word", "accountUuid": "word", "organizationUuid": "word"}
CREDS_REQUIRED = ("accessToken", "refreshToken", "expiresAt", "refreshTokenExpiresAt", "scopes")


def check_credentials(raw: bytes, now: float) -> dict:
    """Spec 062: .credentials.json aus ``claude auth login`` prüfen (dieselben Regeln wie root in
    host/lib/claude_credentials.py) und nur die erlaubten Schlüssel neu aufbauen. Fehlertexte ohne Werte."""
    if len(raw) > CREDS_MAX:
        raise ValueError("Anmeldedatei zu groß")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("Anmeldedatei ist kein JSON") from None
    if not isinstance(data, dict) or set(data) - CREDS_TOP:
        raise ValueError("Anmeldedatei hat unerwartete Schlüssel")
    o = data.get("claudeAiOauth")
    if not isinstance(o, dict) or set(o) - set(CREDS_FIELDS) or any(k not in o for k in CREDS_REQUIRED):
        raise ValueError("Anmeldedatei: claudeAiOauth fehlt oder hat unerwartete Felder")
    for k, kind in CREDS_FIELDS.items():
        if k not in o:
            continue
        v = o[k]
        good = (kind == "secret" and isinstance(v, str) and CREDS_SECRET.fullmatch(v)) \
            or (kind == "ms" and isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 10 ** 14) \
            or (kind == "scopes" and isinstance(v, list) and 0 < len(v) <= 50
                and all(isinstance(x, str) and CREDS_SCOPE.fullmatch(x) for x in v)) \
            or (kind == "word" and (v is None or (isinstance(v, str) and CREDS_WORD.fullmatch(v))))
        if not good:
            raise ValueError(f"Anmeldedatei: Feld {k} ungültig")
    end = o["refreshTokenExpiresAt"] / 1000
    if not now < end <= now + CREDS_AHEAD:
        raise ValueError("Anmeldedatei: Ende der Anmeldung (refreshTokenExpiresAt) unplausibel")
    out = {"claudeAiOauth": {k: o[k] for k in CREDS_FIELDS if k in o}}
    if "trustedDeviceToken" in data:
        t = data["trustedDeviceToken"]
        if t is not None and not (isinstance(t, str) and CREDS_SECRET.fullmatch(t)):
            raise ValueError("Anmeldedatei: trustedDeviceToken ungültig")
        out["trustedDeviceToken"] = t
    return out


def clean_output(raw: bytes) -> str:
    """Ausgabe des Terminals als lesbarer Text: Cursor nach rechts → Leerzeichen, Escape-Folgen weg."""
    t = re.sub(rb"\x1b\[([0-9]*)C", lambda m: b" " * min(int(m.group(1) or 1), 80), raw)
    t = re.sub(rb"\x1b\][^\x07\x1b]*(\x07|\x1b\\)", b"", t)
    t = re.sub(rb"\x1b\[[0-9;?<>=]*[ -/]*[@-~]", b"", t)
    t = re.sub(rb"\x1b[()][0-9A-Za-z]|\x1b[=>78]", b"", t)
    t = t.replace(b"\r", b"")
    text = t.decode("utf-8", "replace")
    text = "".join(ch for ch in text if ch == "\n" or ch.isprintable())
    return TOKEN_ANY.sub("[entfernt]", text)


def find_url(raw: bytes) -> str:
    for rx in (OSC8, URL_PLAIN):
        for m in rx.finditer(raw):
            url = m.group(1 if rx is OSC8 else 0).decode("ascii", "replace")
            host = (urllib.parse.urlsplit(url).hostname or "").lower()
            if any(host == h or host.endswith("." + h) for h in URL_HOSTS):
                return url[:4000]
    return ""


def resolve_bin(setting: str) -> str:
    """Pfad zu ``claude``: Datei, oder Ordner ``versions/`` → höchste Version."""
    p = Path(setting or "")
    if not setting:
        return ""
    if p.is_dir():
        best = None
        for e in p.iterdir():
            if VERSION.fullmatch(e.name) and e.is_file() and os.access(e, os.X_OK):
                key = tuple(int(x) for x in e.name.split("."))
                if best is None or key > best[0]:
                    best = (key, e)
        return str(best[1]) if best else ""
    return str(p) if p.is_file() and os.access(p, os.X_OK) else ""


class Flow:
    """Ein laufendes ``claude setup-token`` (nur im Speicher)."""

    def __init__(self, actor: str, variant: str = "token"):
        self.actor = actor
        self.variant = variant       # token: claude setup-token (Spec 061) | login: claude auth login (Spec 062)
        self.state = "startet"       # startet | wartet-auf-code | prueft | fertig | fehler | abgebrochen
        self.url = ""
        self.error = ""
        self.started = time.monotonic()
        self.pid = 0
        self.proc: subprocess.Popen | None = None
        self.fd = -1
        self.home = ""
        self.buf = bytearray()
        self.code_at = 0            # Länge des Puffers, als der Code ging
        self.thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        return self.state in ("startet", "wartet-auf-code", "prueft")


class ClaudeLogin:
    def __init__(self, broker):
        self.b = broker
        self.lock = threading.RLock()
        self.flow: Flow | None = None
        self.timeout = FLOW_TIMEOUT

    # ================= Verwaltung =================

    def status(self) -> dict:
        st = self.b.store
        exp = st.get_state("claude_expires")
        if not exp:
            return {"state": "fehlt", "expires": None, "days": None, "source": "", "updated": None}
        expires = int(float(exp))
        days = (expires - self.b.now()) / 86400
        state = "abgelaufen" if days <= 0 else "bald" if days <= STAGES[0][1] else "gueltig"
        upd = st.get_state("claude_updated")
        return {"state": state, "expires": expires, "days": int(days) if days > 0 else 0,
                "source": st.get_state("claude_source"), "updated": int(float(upd)) if upd else None}

    @staticmethod
    def parse_expires(value, now: float) -> int:
        """Datum JJJJ-MM-TT (Ende des Tages, Ortszeit) oder leer → jetzt + 365 Tage."""
        from .core import BrokerError
        v = str(value or "").strip()
        if not v:
            return int(now + YEAR)
        try:
            d = datetime.date.fromisoformat(v)
        except ValueError:
            raise BrokerError("bad_request", "Ablaufdatum: JJJJ-MM-TT") from None
        ts = int(datetime.datetime(d.year, d.month, d.day, 23, 59, 59).timestamp())
        if ts <= now or ts > now + 2 * YEAR:
            raise BrokerError("bad_request", "Ablaufdatum: in der Zukunft, höchstens zwei Jahre")
        return ts

    @staticmethod
    def check_token(value) -> str:
        from .core import BrokerError
        v = str(value or "").strip()
        if v.startswith("CLAUDE_CODE_OAUTH_TOKEN="):
            v = v.split("=", 1)[1].strip()
        if v.startswith("sk-ant-api"):
            raise BrokerError("bad_request", "Das ist ein API-Schlüssel, kein Token aus „claude setup-token“. "
                                             "API-Schlüssel würden das Abo verdrängen und werden nie gesetzt.")
        if not TOKEN_VALUE.fullmatch(v):
            raise BrokerError("bad_request", "Token: 20 bis 1000 Zeichen A–Z, a–z, 0–9, '.', '_' oder '-'")
        return v

    def set_token(self, actor: str, token: str, expires=None, source: str = "eingetragen") -> dict:
        """Eintragen oder ersetzen: Tresor, Metadaten, Spool-Marke für die geschützte Kopie."""
        token = self.check_token(token)
        with self.b.lock:
            now = self.b.now()
            exp = expires if isinstance(expires, int) else self.parse_expires(expires, now)
            old = bool(self.b.store.get_state("claude_expires"))
            try:
                self.b._vault_call(self.b.vault.write, NAME, {"value": token})
                self.b._atomic(self.b.cfg.outbox / NAME, token.encode())
            finally:
                token = ""
            st = self.b.store
            st.set_state("claude_expires", str(exp))
            st.set_state("claude_updated", str(int(now)))
            st.set_state("claude_source", source)
            st.set_state("claude_reminded", "")
            st.audit(actor, "claude-anmeldung-ersetzt" if old else "claude-anmeldung-eingetragen", secret=NAME,
                     target="rollen", detail=f"{source}, gültig bis {self._day(exp)}; Kopie für den Start, "
                                             "Rollen starten im Leerlauf neu")
        return self.status()

    def set_expires(self, actor: str, expires) -> dict:
        """Nur das Datum ändern, ohne das Token neu einzugeben (wie Spec 056)."""
        from .core import BrokerError
        if not self.b.store.get_state("claude_expires"):
            raise BrokerError("not_found", "Keine Claude-Anmeldung eingetragen")
        exp = self.parse_expires(expires, self.b.now())
        self.b.store.set_state("claude_expires", str(exp))
        self.b.store.set_state("claude_reminded", "")
        self.b.store.audit(actor, "claude-anmeldung-geändert", secret=NAME, detail=f"gültig bis {self._day(exp)}")
        return self.status()

    def delete(self, actor: str) -> None:
        from .core import BrokerError
        if not self.b.store.get_state("claude_expires"):
            raise BrokerError("not_found", "Keine Claude-Anmeldung eingetragen")
        self.b._vault_call(self.b.vault.delete, NAME)
        self.b._atomic(self.b.cfg.outbox / (NAME + ".delete"), b"")
        for k in ("claude_expires", "claude_updated", "claude_source", "claude_reminded"):
            self.b.store.set_state(k, "")
        self.b.store.audit(actor, "claude-anmeldung-gelöscht", secret=NAME,
                           detail="Kopie wird entfernt, Rollen mit Token starten im Leerlauf neu")

    def remind(self) -> None:
        """Aus dem tick: Hinweis an den Concierge bei 14 und 3 Tagen und nach Ablauf, je Stufe einmal.
        Für das Token (Spec 061) und für die volle Anmeldung (Spec 062) getrennt."""
        self._remind(self.status(), "claude_reminded", "Die Claude-Anmeldung der Rollen (Token)",
                     "„Claude neu anmelden“", NAME)
        self._remind(self.full_status(), "claude_full_reminded",
                     "Die volle Claude-Anmeldung der Rollen (mit Remote Control)",
                     "„Claude neu anmelden (volle Anmeldung, mit Remote Control)“", FULL)

    def _remind(self, s: dict, key: str, what: str, button: str, secret: str) -> None:
        if s["state"] == "fehlt":
            return
        days = (s["expires"] - self.b.now()) / 86400
        stage = "0" if days <= 0 else next((n for n, d in reversed(STAGES) if days <= d), "")
        done = self.b.store.get_state(key)
        order = {"": 99, "14": 14, "3": 3, "0": 0}
        if not stage or order[stage] >= order.get(done, 99):
            return
        self.b.store.set_state(key, stage)
        day = self._day(s["expires"])
        if stage == "0":
            text = (f"Rechte-Broker: {what} ist am {day} abgelaufen. Bitte den Nutzer, "
                    f"auf /broker/ {button} zu klicken (ohne Terminal).")
        else:
            text = (f"Rechte-Broker: {what} läuft am {day} ab (in {int(days) + 1} Tagen). "
                    f"Bitte den Nutzer, auf /broker/ {button} zu klicken (ohne Terminal).")
        self.b.notify(text)
        self.b.store.audit("broker", "claude-anmeldung-erinnerung", secret=secret, result=f"stufe {stage}")

    # ================= Volle Anmeldung (Spec 062) =================

    def full_status(self) -> dict:
        """Ende der vollen Anmeldung (refreshTokenExpiresAt) aus der letzten Anmeldung über die Seite, ohne Wert."""
        st = self.b.store
        exp = st.get_state("claude_full_expires")
        if not exp:
            return {"state": "fehlt", "expires": None, "days": None, "subscription": "", "updated": None}
        expires = int(float(exp))
        days = (expires - self.b.now()) / 86400
        state = "abgelaufen" if days <= 0 else "bald" if days <= STAGES[0][1] else "gueltig"
        upd = st.get_state("claude_full_updated")
        return {"state": state, "expires": expires, "days": int(days) if days > 0 else 0,
                "subscription": st.get_state("claude_full_subscription") or "",
                "updated": int(float(upd)) if upd else None}

    def set_full_login(self, actor: str, creds: dict) -> dict:
        """Geprüfte Anmeldung als Spool-Marke für root; im Broker bleiben nur Ende und Abo-Art."""
        o = creds["claudeAiOauth"]
        exp = int(o["refreshTokenExpiresAt"] // 1000)
        sub = str(o.get("subscriptionType") or "")[:40]
        with self.b.lock:
            data = json.dumps(creds).encode()
            try:
                self.b._atomic(self.b.cfg.outbox / FULL, data)
            finally:
                data = b""
            st = self.b.store
            old = bool(st.get_state("claude_full_expires"))
            st.set_state("claude_full_expires", str(exp))
            st.set_state("claude_full_updated", str(int(self.b.now())))
            st.set_state("claude_full_subscription", sub)
            st.set_state("claude_full_reminded", "")
            st.audit(actor, "claude-anmeldung-voll-ersetzt" if old else "claude-anmeldung-voll-eingetragen",
                     secret=FULL, target="rollen",
                     detail=f"gültig bis {self._day(exp)}" + (f", Abo {sub}" if sub else "")
                            + "; root ersetzt ~/.claude/.credentials.json, Rollen starten im Leerlauf neu")
        return self.full_status()

    @staticmethod
    def _day(ts: float) -> str:
        return time.strftime("%Y-%m-%d", time.localtime(ts))

    # ================= Anmeldevorgang mit claude setup-token =================

    def view(self) -> dict:
        with self.lock:
            f = self.flow
            if not f:
                return {"state": "keiner"}
            left = max(0, int(self.timeout - (time.monotonic() - f.started))) if f.active else 0
            return {"state": f.state, "url": f.url if f.state == "wartet-auf-code" else "",
                    "error": f.error, "seconds_left": left, "variant": f.variant}

    def start(self, actor: str, wait: float = 15.0, variant: str = "token") -> dict:
        from .core import BrokerError
        if variant not in VARIANTS:
            raise BrokerError("bad_request", "Art der Anmeldung: token oder login")
        with self.lock:
            if self.flow and self.flow.active:
                if self.flow.variant != variant:
                    raise BrokerError("conflict", "Es läuft schon eine andere Anmeldung; erst abschließen oder abbrechen")
                return self.view()
            if self.b.locked():
                raise BrokerError("locked", "„Alles sperren“ ist aktiv")
            if variant == "token":
                self._need_vault_for_token()
            binary = resolve_bin(self.b.cfg.claude_bin)
            if not binary:
                raise BrokerError("unavailable", "Claude Code für den Broker nicht gefunden (PKB_CLAUDE_BIN). "
                                                 "Rückfall: Token von Hand eintragen.")
            f = Flow(actor, variant)
            f.home = tempfile.mkdtemp(prefix="claude-anmeldung-", dir=str(self.b.cfg.data_dir))
            os.chmod(f.home, 0o700)
            env = {"HOME": f.home, "CLAUDE_CONFIG_DIR": os.path.join(f.home, ".claude"), "PATH": "/usr/bin:/bin",
                   "TERM": "xterm-256color", "LANG": "C.UTF-8", "BROWSER": "/bin/false",
                   "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1"}
            # Pseudo-Terminal: setup-token braucht ein TTY (Ink). Popen statt pty.fork, weil der Broker Threads hat.
            master, slave = os.openpty()
            try:
                fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 400, 0, 0))   # nichts bricht um
                f.proc = subprocess.Popen([binary, *VARIANTS[variant]], stdin=slave, stdout=slave, stderr=slave, env=env,
                                          cwd=f.home, start_new_session=True, close_fds=True)
            except OSError as e:
                os.close(master)
                shutil.rmtree(f.home, ignore_errors=True)
                raise BrokerError("unavailable", f"Claude Code ließ sich nicht starten ({e.strerror})") from None
            finally:
                os.close(slave)
            f.pid, f.fd = f.proc.pid, master
            self.flow = f
            self.b.store.audit(actor, "claude-anmeldung-start", secret=NAME if variant == "token" else FULL,
                               detail="claude " + " ".join(VARIANTS[variant]))
            f.thread = threading.Thread(target=self._run, args=(f,), daemon=True, name="claude-anmeldung")
            f.thread.start()
        end = time.monotonic() + wait
        while time.monotonic() < end:
            with self.lock:
                if f.state != "startet":
                    break
            time.sleep(0.05)
        return self.view()

    def submit_code(self, actor: str, code) -> dict:
        from .core import BrokerError
        code = str(code or "").strip()
        if not CODE.fullmatch(code):
            raise BrokerError("bad_request", "Code: so einfügen, wie claude.ai ihn zeigt (ohne Leerzeichen)")
        with self.lock:
            f = self.flow
            if not f or f.state != "wartet-auf-code":
                raise BrokerError("conflict", "Kein Anmeldevorgang wartet auf einen Code; neu starten")
            f.actor = actor
            f.code_at = len(f.buf)
            f.state = "prueft"
            try:
                os.write(f.fd, code.encode() + b"\r")
            except OSError:
                self._fail(f, "Programm nimmt keine Eingabe mehr an")
            finally:
                code = ""
        return self.view()

    def wait(self, timeout: float = 30.0) -> dict:
        """Auf das Ende des Prüfens warten (Seite und Tests)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                if not self.flow or self.flow.state != "prueft":
                    break
            time.sleep(0.05)
        return self.view()

    def cancel(self, actor: str) -> dict:
        with self.lock:
            f = self.flow
            if f and f.active:
                f.state, f.error = "abgebrochen", "Abgebrochen."
                self._stop(f)
                self.b.store.audit(actor, "claude-anmeldung-abbruch", secret=NAME)
        return self.view()

    # ---------- intern ----------

    def _need_vault_for_token(self) -> None:
        self.b._need_vault()           # versiegelt: Token gar nicht erst erzeugen lassen (es ginge in den Tresor)

    def _run(self, f: Flow) -> None:
        try:
            while True:
                with self.lock:
                    if not f.active:
                        return
                    if time.monotonic() - f.started > self.timeout:
                        self._fail(f, "Zeitgrenze erreicht (10 Minuten). Bitte neu starten.")
                        return
                try:
                    r, _, _ = select.select([f.fd], [], [], 0.25)
                except (OSError, ValueError):
                    r = []
                    with self.lock:
                        if not f.active:
                            return
                data = b""
                if r:
                    try:
                        data = os.read(f.fd, 65536)
                    except OSError:
                        data = b""
                    if not data:          # Ende des Programms (EIO am Pseudo-Terminal)
                        self._ended(f)
                        return
                with self.lock:
                    if not f.active:
                        return
                    if data:
                        f.buf += data
                        if len(f.buf) > MAX_BUF:
                            cut = len(f.buf) - MAX_BUF
                            f.buf[:cut] = b"\0" * cut
                            del f.buf[:cut]
                            f.code_at = max(0, f.code_at - cut)
                    self._scan(f)
        except Exception:                  # noqa: BLE001  nie den Broker stören, nie Ausgaben ins Journal
            log.error("Anmeldevorgang: unerwarteter Fehler")
            with self.lock:
                if f.active:
                    self._fail(f, "Unerwarteter Fehler im Anmeldevorgang")

    def _scan(self, f: Flow) -> None:
        if f.state == "startet":
            url = find_url(bytes(f.buf))
            if url:
                f.url, f.state = url, "wartet-auf-code"
        elif f.state == "prueft" and f.variant == "login":
            if self._take_credentials(f):
                return
            text = clean_output(bytes(f.buf[f.code_at:]))
            m2 = ERROR_LINE.search(text)
            if m2:
                self._fail(f, "Claude Code meldet: " + m2.group(1).strip()[:300])
        elif f.state == "prueft":
            tail = bytes(f.buf[f.code_at:])
            m = TOKEN_OUT.search(tail)
            if m:
                token = m.group(0).decode("ascii")
                tail = b""
                try:
                    self.set_token(f.actor, token, int(self.b.now() + YEAR), source="anmeldung")
                    f.state = "fertig"
                except Exception as e:     # noqa: BLE001
                    f.state, f.error = "fehler", getattr(e, "message", "Speichern gescheitert")
                finally:
                    token = ""
                    self._stop(f)
                return
            text = clean_output(tail)
            m2 = ERROR_LINE.search(text)
            if m2 and ("retry" in text.lower() or "again" in text.lower()):
                self._fail(f, "Claude Code meldet: " + m2.group(1).strip()[:300])

    def _creds_path(self, f: Flow) -> str:
        return os.path.join(f.home, ".claude", CREDS_FILE) if f.home else ""

    def _take_credentials(self, f: Flow) -> bool:
        """Spec 062: neue .credentials.json aus dem temporären HOME lesen, prüfen, als Spool-Marke ablegen.
        False, solange die Datei fehlt. Bei Erfolg oder Fehler endet der Vorgang (True)."""
        path = self._creds_path(f)
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            return False
        try:
            raw = os.read(fd, CREDS_MAX + 1)
        finally:
            os.close(fd)
        try:
            creds = check_credentials(raw, self.b.now())
        except ValueError as e:
            if not raw.strip():
                return False               # wird gerade geschrieben
            try:
                json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                return False               # noch unvollständig: beim nächsten Durchlauf wieder
            raw = b""
            self._fail(f, f"{e}. Nichts geändert.")
            return True
        raw = b""
        try:
            self.set_full_login(f.actor, creds)
            f.state = "fertig"
        except Exception as e:             # noqa: BLE001
            f.state, f.error = "fehler", getattr(e, "message", "Speichern gescheitert")
        finally:
            creds = {}
            self._stop(f)
        return True

    def _ended(self, f: Flow) -> None:
        with self.lock:
            if f.active:
                if f.state == "prueft":
                    self._scan(f)
                if f.active and f.variant == "login" and f.state == "prueft":
                    # Datei kann einen Augenblick nach dem Ende vollständig sein
                    end = time.monotonic() + 3
                    while f.active and time.monotonic() < end and not self._take_credentials(f):
                        time.sleep(0.1)
                if f.active and f.variant == "login":
                    tail = clean_output(bytes(f.buf[-2000:])).strip().splitlines()
                    last = " ".join(x.strip() for x in tail[-3:] if x.strip())[:300]
                    self._fail(f, "Claude Code hat sich beendet, ohne die Anmeldung abzuschließen"
                               + (f" ({last})" if last else "") + ".")
                if f.active:
                    tail = clean_output(bytes(f.buf[-2000:])).strip().splitlines()
                    last = " ".join(x.strip() for x in tail[-3:] if x.strip())[:300]
                    self._fail(f, "Claude Code hat sich beendet, ohne ein Token zu liefern"
                               + (f" ({last})" if last else "") + ". Rückfall: Token von Hand eintragen.")

    def _fail(self, f: Flow, message: str) -> None:
        f.state, f.error = "fehler", message
        self._stop(f)
        self.b.store.audit(f.actor, "claude-anmeldung-fehler", secret=NAME, result="fehler", detail=message[:200])

    def _stop(self, f: Flow) -> None:
        """Prozessgruppe beenden, Puffer überschreiben, temporäres HOME löschen."""
        if f.pid:
            try:
                os.killpg(f.pid, signal.SIGKILL)
            except OSError:
                try:
                    os.kill(f.pid, signal.SIGKILL)
                except OSError:
                    pass
            if f.proc:
                try:
                    f.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass
                f.proc = None
            f.pid = 0
        if f.fd >= 0:
            try:
                os.close(f.fd)
            except OSError:
                pass
            f.fd = -1
        f.buf[:] = b"\0" * len(f.buf)
        f.buf.clear()
        path = self._creds_path(f)
        if path and os.path.isfile(path) and not os.path.islink(path):
            try:                           # Spec 062: Anmeldedatei vor dem Löschen überschreiben
                with open(path, "r+b") as fh:
                    fh.write(b"\0" * os.fstat(fh.fileno()).st_size)
                    fh.flush()
                    os.fsync(fh.fileno())
            except OSError:
                pass
        if f.home:
            shutil.rmtree(f.home, ignore_errors=True)
            f.home = ""
