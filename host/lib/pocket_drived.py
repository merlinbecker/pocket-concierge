#!/usr/bin/env python3
"""pocket-drived: Google Drive nur lesend, auf Abruf (Spec 057).

Läuft als eigener Dienst ``pocket-drived.service`` unter der Kennung ``pocket-drive``. Rollen sprechen über
den Unix-Socket ``/run/pocket-drive/drive.sock`` (Befehl ``pocket-drive``); der Dienst erkennt die Rolle an
``SO_PEERCRED`` und cgroup (wie Broker und Kartenverteiler), prüft Recht, Pfad und Größe und ruft ``rclone``
ohne Shell auf. Den Inhalt streamt er über den Socket; geschrieben wird beim Client als aufrufende Rolle.

Protokoll: eine Zeile JSON hinein (``{"op": "ls"|"get"|"status", "path": "…"}``), eine Zeile JSON hinaus.
Bei ``get`` folgen nach der Kopfzeile ``{"ok": true, "size": n, …}`` genau ``n`` Bytes und eine Schlusszeile
``{"ok": true}`` bzw. ``{"ok": false, …}``. Bricht die Verbindung vorher ab, ist die Abholung gescheitert.

Zugangsdaten kommen nur aus der Credential-Datei des Rechte-Brokers (Dienst-Zugang für ``pocket-drived``,
Credential ``drive``; Felder ``TOKEN``, ``ROOT_FOLDER_ID``, optional ``CLIENT_ID``/``CLIENT_SECRET``). Die
Datei wird bei jedem Aufruf neu gelesen; rclone bekommt den Remote nur über Umgebungsvariablen
(``RCLONE_CONFIG_DRIVE_*``) und ``--config ""``, schreibt also keine Konfigurationsdatei. Den Access-Token
erneuert rclone im Speicher aus dem Refresh-Token; für einen Remote aus der Umgebung speichert es nichts.

Nur Standardbibliothek; Aufruf mit ``python3 -I``.
"""
import json
import os
import re
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

REMOTE = "drive"
SCOPE = "drive.readonly"
MAX_REQUEST = 4096
MAX_PATH = 1024
MAX_ENTRIES = 2000
CHUNK = 64 * 1024
LS_TIMEOUT = 120
PARALLEL = 2
ROLE_UNIT = re.compile(r"pocket-role@([a-z][a-z0-9-]{0,30})\.service")
SERVICE_UNIT = re.compile(r"([a-zA-Z0-9][a-zA-Z0-9_.@-]{0,80})\.service")
ROLE_NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
FOLDER_ID = re.compile(r"[A-Za-z0-9_-]{5,200}")
CLIENT_VALUE = re.compile(r"[A-Za-z0-9_.:-]{5,300}")
# Muster von Google-Token und -Secrets; tauchen sie in Meldungen von rclone auf, werden sie ersetzt
TOKEN_PATTERNS = re.compile(r"(ya29\.[A-Za-z0-9._-]+|1//[A-Za-z0-9._-]+|GOCSPX-[A-Za-z0-9_-]+|"
                            r"\"(access|refresh)_token\"\s*:\s*\"[^\"]*\")")
HINT = "docs/anleitung-drive.md"


class DriveError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def reply(self) -> dict:
        return {"ok": False, "error": self.code, "message": self.message}


# ================= Einstellungen =================

def _int(value, default: int, lo: int, hi: int) -> int:
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return n if lo <= n <= hi else default


@dataclass
class Config:
    socket: str = "/run/pocket-drive/drive.sock"
    run_dir: str = "/run/pocket-drive"
    credential: str = "/etc/pocket-concierge/credentials/pocket-drived/drive"
    rclone: str = "/usr/local/bin/rclone"
    roles: list[str] | None = None        # None = alle Rollen
    max_bytes: int = 200 * 1024 * 1024
    timeout: int = 600
    parallel: int = PARALLEL
    extra_env: dict = field(default_factory=dict)   # nur Tests (z. B. Verhalten der Attrappe)

    @property
    def status_file(self) -> Path:
        return Path(self.run_dir) / "status.json"

    @classmethod
    def from_env(cls, env=os.environ) -> "Config":
        raw = (env.get("POCKET_CONCIERGE_DRIVE_ROLES", "") or "").replace(",", " ").split()
        roles = None if not raw or "alle" in raw else [r for r in raw if ROLE_NAME.fullmatch(r)]
        return cls(
            socket=env.get("PKD_SOCKET", cls.socket),
            run_dir=env.get("PKD_RUN", cls.run_dir),
            credential=env.get("PKD_CREDENTIAL", cls.credential),
            rclone=env.get("PKD_RCLONE", cls.rclone),
            roles=roles,
            max_bytes=_int(env.get("POCKET_CONCIERGE_DRIVE_MAX_MB"), 200, 1, 10240) * 1024 * 1024,
            timeout=_int(env.get("POCKET_CONCIERGE_DRIVE_TIMEOUT"), 600, 10, 7200),
        )


# ================= Wer ruft an? =================

def identity_from_cgroup(text: str, uid: int) -> str:
    """Wie broker/pocket_broker/peer.py: Rolle aus pocket-role@<name>.service, sonst Dienst, root = admin."""
    path = ""
    for line in text.splitlines():
        if line.startswith("0::"):
            path = line[3:]
            break
    parts = [p for p in path.split("/") if p]
    if parts and parts[0] == "system.slice":
        for part in reversed(parts):
            m = ROLE_UNIT.fullmatch(part)
            if m:
                return f"rolle:{m.group(1)}"
        for part in reversed(parts):
            m = SERVICE_UNIT.fullmatch(part)
            if m:
                return f"dienst:{m.group(1)}"
    if uid == 0:
        return "admin"
    return f"nutzer:{uid}"


def _start_time(pid: int) -> str:
    text = Path(f"/proc/{pid}/stat").read_text()
    return text.rsplit(")", 1)[1].split()[19]


def identify(sock: socket.socket) -> str:
    raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, uid, _gid = struct.unpack("3i", raw)
    try:
        before = _start_time(pid)
        text = Path(f"/proc/{pid}/cgroup").read_text()
        after = _start_time(pid)
    except (OSError, IndexError):
        return f"unbekannt:{uid}"
    if before != after:
        return f"unbekannt:{uid}"
    return identity_from_cgroup(text, uid)


def allowed(cfg: Config, identity: str, op: str) -> bool:
    """Rollen nach Konfiguration (Standard: alle); root am Terminal nur ansehen; sonst niemand."""
    if op == "status":
        return not identity.startswith("unbekannt:")
    if identity.startswith("rolle:"):
        return cfg.roles is None or identity[6:] in cfg.roles
    if identity == "admin":
        return op == "ls"
    return False


# ================= Pfade und Zugang =================

def norm_path(value) -> str:
    """Pfad relativ zum freigegebenen Ordner: ohne leere Teile, ohne . und .., ohne Steuerzeichen."""
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise DriveError("bad_request", "Pfad: Text erwartet")
    if len(value) > MAX_PATH:
        raise DriveError("bad_request", f"Pfad: höchstens {MAX_PATH} Zeichen")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise DriveError("bad_request", "Pfad: keine Steuerzeichen")
    parts = [p for p in value.split("/") if p]
    if any(p in (".", "..") for p in parts):
        raise DriveError("bad_request", "Pfad: . und .. sind nicht erlaubt, nur Pfade im freigegebenen Ordner")
    return "/".join(parts)


def read_credential(path: str) -> dict:
    """Felder aus der Credential-Datei des Brokers (``NAME=wert`` je Zeile). Fehlt etwas: DriveError."""
    try:
        text = Path(path).read_text()
    except FileNotFoundError:
        raise DriveError("no_credential", "Kein Zugang: Der Dienst-Zugang für pocket-drived (Credential drive) "
                                          f"ist nicht ausgeliefert ({HINT}, Schritt 4)") from None
    except OSError as e:
        raise DriveError("no_credential", f"Zugang nicht lesbar ({type(e).__name__})") from None
    fields = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        fields[k.strip()] = v.strip()
    token = fields.get("TOKEN", "")
    try:
        parsed = json.loads(token) if token else None
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict) or not parsed.get("refresh_token"):
        raise DriveError("no_credential", "Zugang unvollständig: TOKEN fehlt oder ist kein Token-JSON mit "
                                          f"refresh_token (Ausgabe von rclone authorize, {HINT}, Schritt 2)")
    folder = fields.get("ROOT_FOLDER_ID", "")
    if not FOLDER_ID.fullmatch(folder):
        raise DriveError("no_credential", "Zugang unvollständig: ROOT_FOLDER_ID fehlt oder ist ungültig; ohne sie "
                                          f"wäre das ganze Drive sichtbar ({HINT}, Schritt 3)")
    cid, csecret = fields.get("CLIENT_ID", ""), fields.get("CLIENT_SECRET", "")
    if bool(cid) != bool(csecret) or (cid and not (CLIENT_VALUE.fullmatch(cid) and CLIENT_VALUE.fullmatch(csecret))):
        raise DriveError("no_credential", "Zugang unvollständig: CLIENT_ID und CLIENT_SECRET nur zusammen "
                                          f"({HINT}, Schritt 1)")
    return {"token": token, "folder": folder, "client_id": cid, "client_secret": csecret}


def rclone_env(cfg: Config, cred: dict) -> dict:
    """Umgebung für rclone: nur das Nötige, Remote ``drive`` nur aus Variablen, Cache im RuntimeDirectory."""
    p = "RCLONE_CONFIG_" + REMOTE.upper() + "_"
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": cfg.run_dir, "TMPDIR": cfg.run_dir,
           "RCLONE_CACHE_DIR": os.path.join(cfg.run_dir, "cache"),
           p + "TYPE": "drive", p + "SCOPE": SCOPE, p + "TOKEN": cred["token"],
           p + "ROOT_FOLDER_ID": cred["folder"], p + "SKIP_GDOCS": "true"}
    if cred["client_id"]:
        env[p + "CLIENT_ID"] = cred["client_id"]
        env[p + "CLIENT_SECRET"] = cred["client_secret"]
    env.update(cfg.extra_env)
    return env


def rclone_argv(cfg: Config, *args: str) -> list[str]:
    return [cfg.rclone, "--config", "", "--ask-password=false", "--low-level-retries", "3",
            "--contimeout", "30s", "--timeout", "120s", *args]


def remote(path: str) -> str:
    return f"{REMOTE}:{path}"


def clean(text: str, limit: int = 300) -> str:
    text = TOKEN_PATTERNS.sub("***", text or "")
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    return text.strip()[:limit]


def classify(stderr: str) -> DriveError:
    s = stderr.lower()
    if "invalid_grant" in s:
        return DriveError("auth", "Google lehnt das Refresh-Token ab (invalid_grant): Token neu holen und den "
                                  "Dienst-Zugang ersetzen. Steht die OAuth-App auf „Testen“, verfällt es nach "
                                  f"7 Tagen ({HINT}, Schritt 1)")
    if "invalid_client" in s or "unauthorized_client" in s:
        return DriveError("auth", f"Google kennt die Client-ID nicht oder sie passt nicht zum Token ({HINT})")
    if "not found" in s or "notfound" in s:
        return DriveError("not_found", "Nicht gefunden (Pfad im freigegebenen Ordner prüfen: pocket-drive ls)")
    lines = [ln for ln in (stderr or "").splitlines() if ln.strip()]
    return DriveError("upstream", "rclone meldet einen Fehler: " + clean(lines[-1] if lines else "ohne Meldung"))


def plain_runner(argv: list[str], env: dict, timeout: float) -> tuple[int, bytes, bytes]:
    try:
        p = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                           cwd="/")
    except subprocess.TimeoutExpired:
        raise DriveError("timeout", f"Zeitlimit ({int(timeout)} s) überschritten") from None
    except OSError:
        raise DriveError("upstream", "rclone fehlt oder startet nicht (sudo pocket-update)") from None
    return p.returncode, p.stdout, p.stderr


# ================= Dienst =================

class Drive:
    def __init__(self, cfg: Config, runner=plain_runner, log=None, now=time.time):
        self.cfg = cfg
        self.runner = runner
        self.now = now
        self.log = log or (lambda text: print(text, file=sys.stderr, flush=True))
        self.slots = threading.BoundedSemaphore(cfg.parallel)
        self.lock = threading.Lock()
        self.last_error: dict | None = None
        self.last_fetch: dict | None = None

    # ---------- Zustand für pocket-status (ohne Pfade, ohne Werte) ----------

    def credential_state(self) -> str:
        try:
            read_credential(self.cfg.credential)
        except DriveError as e:
            return "fehlt" if "nicht ausgeliefert" in e.message else "unvollständig"
        return "ausgeliefert"

    def status(self) -> dict:
        return {"ok": True, "credential": self.credential_state(),
                "roles": "alle" if self.cfg.roles is None else self.cfg.roles,
                "max_mb": self.cfg.max_bytes // (1024 * 1024), "timeout": self.cfg.timeout,
                "last_error": self.last_error, "last_fetch": self.last_fetch, "updated": int(self.now())}

    def write_status(self) -> None:
        path = self.cfg.status_file
        try:
            tmp = path.with_name(".status.json.tmp")
            tmp.write_text(json.dumps(self.status(), ensure_ascii=False) + "\n")
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)
        except OSError:
            pass

    def _error(self, identity: str, op: str, err: DriveError) -> None:
        with self.lock:
            self.last_error = {"time": int(self.now()), "op": op, "error": err.code, "message": err.message}
        self.log(f"pocket-drived: {op} {identity} fehler={err.code}: {err.message}")
        self.write_status()

    # ---------- Vorgänge ----------

    def _run(self, timeout: float, *args: str) -> bytes:
        cred = read_credential(self.cfg.credential)
        rc, out, err = self.runner(rclone_argv(self.cfg, *args), rclone_env(self.cfg, cred), timeout)
        cred.clear()
        if rc != 0:
            raise classify(err.decode("utf-8", "replace"))
        return out

    def ls(self, path: str) -> dict:
        out = self._run(min(LS_TIMEOUT, self.cfg.timeout), "lsjson", "--no-mimetype", remote(path))
        try:
            items = json.loads(out.decode("utf-8") or "[]")
        except ValueError:
            raise DriveError("upstream", "Antwort von rclone unlesbar") from None
        entries = []
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict):
                continue
            entries.append({"name": clean(str(it.get("Name", "")), 400), "dir": bool(it.get("IsDir")),
                            "size": it.get("Size") if isinstance(it.get("Size"), int) and not it.get("IsDir") else None,
                            "mtime": str(it.get("ModTime", ""))[:19]})
        entries.sort(key=lambda e: (not e["dir"], e["name"].lower()))
        return {"ok": True, "path": path, "entries": entries[:MAX_ENTRIES], "truncated": len(entries) > MAX_ENTRIES}

    def stat(self, path: str) -> dict:
        if not path:
            raise DriveError("bad_request", "Pfad zu einer Datei fehlt")
        out = self._run(min(LS_TIMEOUT, self.cfg.timeout), "lsjson", "--stat", "--no-mimetype", remote(path))
        try:
            info = json.loads(out.decode("utf-8") or "null")
        except ValueError:
            raise DriveError("upstream", "Antwort von rclone unlesbar") from None
        if not isinstance(info, dict):
            raise DriveError("not_found", "Nicht gefunden (pocket-drive ls)")
        if info.get("IsDir"):
            raise DriveError("bad_request", "Das ist ein Ordner; geholt werden nur Dateien")
        size = info.get("Size")
        if not isinstance(size, int) or size < 0:
            raise DriveError("bad_request", "Größe unbekannt (Google-Dokumente lassen sich nicht holen, nur Dateien)")
        if size > self.cfg.max_bytes:
            raise DriveError("too_large", f"Datei zu groß: {size} Bytes, erlaubt bis "
                                          f"{self.cfg.max_bytes // (1024 * 1024)} MB "
                                          "(POCKET_CONCIERGE_DRIVE_MAX_MB)")
        return {"name": os.path.basename(path), "size": size}

    def get(self, conn: socket.socket, identity: str, path: str) -> None:
        """Kopfzeile, genau size Bytes, Schlusszeile. Fehler nach der Kopfzeile: Schlusszeile ok=false."""
        deadline = self.now() + self.cfg.timeout
        info = self.stat(path)
        cred = read_credential(self.cfg.credential)
        try:
            proc = subprocess.Popen(rclone_argv(self.cfg, "cat", remote(path)), env=rclone_env(self.cfg, cred),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    cwd="/")
        except OSError:
            raise DriveError("upstream", "rclone fehlt oder startet nicht (sudo pocket-update)") from None
        finally:
            cred.clear()
        timer = threading.Timer(max(1.0, deadline - self.now()), proc.kill)
        timer.start()
        errbuf: list[bytes] = []
        reader = threading.Thread(target=lambda: errbuf.append(proc.stderr.read(64 * 1024)), daemon=True)
        reader.start()
        sent = 0
        failure: DriveError | None = None
        try:
            send_line(conn, {"ok": True, "size": info["size"], "name": info["name"]})
            while True:
                chunk = proc.stdout.read(CHUNK)
                if not chunk:
                    break
                if sent + len(chunk) > info["size"]:
                    failure = DriveError("upstream", "Datei hat sich während der Abholung geändert (größer)")
                    break
                conn.sendall(chunk)
                sent += len(chunk)
        except OSError:
            failure = DriveError("aborted", "Verbindung zum Client abgebrochen")
        finally:
            if proc.poll() is None and failure is not None:
                proc.kill()
            try:
                rc = proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                rc = -9
            timer.cancel()
            reader.join(timeout=5)
        if failure is None and rc != 0:
            failure = (DriveError("timeout", f"Zeitlimit ({self.cfg.timeout} s) überschritten")
                       if self.now() >= deadline - 0.5 else classify(b"".join(errbuf).decode("utf-8", "replace")))
        if failure is None and sent != info["size"]:
            failure = DriveError("upstream", f"Datei unvollständig ({sent} von {info['size']} Bytes)")
        if failure is not None:
            self.log(f"pocket-drived: abholung {identity} pfad={clean(path, 400)} bytes={sent} ergebnis=abbruch")
            if sent < info["size"]:
                # Client erwartet noch Bytes: Verbindung schließen, er meldet den Abbruch selbst
                self._error(identity, "get", failure)
                return
            try:
                send_line(conn, failure.reply())
            except OSError:
                pass
            self._error(identity, "get", failure)
            return
        send_line(conn, {"ok": True})
        with self.lock:
            self.last_fetch = {"time": int(self.now()), "identity": identity, "bytes": sent}
        self.log(f"pocket-drived: abholung {identity} pfad={clean(path, 400)} bytes={sent} ergebnis=ok")
        self.write_status()

    # ---------- Verbindung ----------

    def handle(self, conn: socket.socket, identity: str) -> None:
        op = "?"
        try:
            try:
                req = json.loads(read_line(conn) or b"null")
            except ValueError:
                req = None
            if not isinstance(req, dict):
                raise DriveError("bad_request", "JSON-Objekt erwartet")
            op = str(req.get("op", ""))[:10]
            if op not in ("ls", "get", "status"):
                raise DriveError("bad_request", "op: ls, get oder status")
            if not allowed(self.cfg, identity, op):
                raise DriveError("forbidden", f"{identity} darf hier nicht {op} (POCKET_CONCIERGE_DRIVE_ROLES)")
            if op == "status":
                send_line(conn, self.status())
                return
            path = norm_path(req.get("path"))
            if not self.slots.acquire(blocking=False):
                raise DriveError("busy", f"Schon {self.cfg.parallel} Abrufe gleichzeitig, bitte gleich erneut")
            try:
                if op == "ls":
                    reply = self.ls(path)
                    self.log(f"pocket-drived: ls {identity} pfad={clean(path, 400)} eintraege={len(reply['entries'])}")
                    send_line(conn, reply)
                else:
                    self.get(conn, identity, path)
            finally:
                self.slots.release()
        except DriveError as e:
            if e.code not in ("bad_request", "forbidden", "busy"):
                self._error(identity, op, e)
            else:
                self.log(f"pocket-drived: {op} {identity} abgewiesen={e.code}")
            try:
                send_line(conn, e.reply())
            except OSError:
                pass


def send_line(conn: socket.socket, obj: dict) -> None:
    conn.sendall(json.dumps(obj, ensure_ascii=False).encode() + b"\n")


def read_line(conn: socket.socket, limit: int = MAX_REQUEST) -> bytes:
    data = b""
    while b"\n" not in data:
        chunk = conn.recv(4096)
        if not chunk:
            break
        data += chunk
        if len(data) > limit:
            raise DriveError("bad_request", "Anfrage zu groß")
    return data.split(b"\n", 1)[0]


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, drive: Drive, identify_fn=identify):
        self.drive = drive
        self.identify_fn = identify_fn
        path = drive.cfg.socket
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        super().__init__(path, Handler)
        os.chmod(path, 0o666)   # jede Kennung darf verbinden; das Recht prüft allowed() an der Identität


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        conn = self.request
        conn.settimeout(300)
        try:
            identity = self.server.identify_fn(conn)
            self.server.drive.handle(conn, identity)
        except OSError:
            pass


def status_loop(drive: Drive, stop: threading.Event, every: float = 60.0) -> None:
    while not stop.wait(every):
        drive.write_status()


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] != ["serve"]:
        print("Aufruf: pocket_drived.py serve", file=sys.stderr)
        return 2
    os.umask(0o077)
    cfg = Config.from_env()
    os.makedirs(os.path.join(cfg.run_dir, "cache"), exist_ok=True)
    drive = Drive(cfg)
    drive.write_status()
    stop = threading.Event()
    threading.Thread(target=status_loop, args=(drive, stop), daemon=True).start()
    server = Server(drive)
    roles = "alle Rollen" if cfg.roles is None else ", ".join(cfg.roles) or "keine Rolle"
    drive.log(f"pocket-drived: bereit an {cfg.socket} ({roles}, bis {cfg.max_bytes // (1024 * 1024)} MB, "
              f"Zeitlimit {cfg.timeout} s, Zugang {drive.credential_state()})")
    try:
        server.serve_forever()
    finally:
        stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
