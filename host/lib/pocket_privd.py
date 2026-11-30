#!/usr/bin/env python3
"""pocket-privd: eng begrenzter root-Helfer für privilegierte Aktionen (Spec 016, Härtung H1).

Läuft als root, nur über Socket-Aktivierung (``pocket-privd.socket``, ``Accept=yes``): eine Verbindung,
eine Zeile JSON hinein, eine Zeile JSON hinaus. Nur die Kennung des Brokers darf sprechen (Socket-Rechte
und ``SO_PEERCRED``). Rollen sprechen nie direkt mit dem Helfer.

    {"op": "render",  "action": "...", "params": [...]}             → kanonische Form, Hash, Anzeige
    {"op": "execute", "action": "...", "params": [...], "hash": ""} → nur wenn der Hash gleich ist
    {"op": "catalog"}

Der Katalog liegt nur hier. Der Helfer baut argv selbst aus Aktion und Parametern, bildet den Hash der
kanonischen Form ``{"v", "action", "argv", "env", "cwd", "timeout", "inputs"}`` und führt nur aus, wenn er
dem freigegebenen Hash gleicht. Ausführung per ``systemd-run`` als kurzlebige Unit: ``execve`` ohne Shell,
Umgebung nur ``PATH``, ``LANG``, ``HOME`` (und bei apt ``DEBIAN_FRONTEND``), ``cwd=/``, stdin leer,
Zeitlimit; Ausgabe höchstens 64 KB, ohne Steuerzeichen, bekannte Token-Muster ersetzt.

Nur Standardbibliothek; Aufruf mit ``python3 -I``.
"""
import hashlib
import json
import os
import pwd
import re
import secrets
import shlex
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Callable

VERSION = 1
SAFE = re.compile(r"[A-Za-z0-9@%+=:,./_-]+")
SAFE_TEXT = "nur Buchstaben, Ziffern und @ % + = : , . / _ - (keine Leerzeichen, keine Shell-Zeichen)"
MAX_PARAM = 200
MAX_PARAMS = 32
OUTPUT_LIMIT = 64 * 1024
RAW_LIMIT = 1024 * 1024
MAX_REQUEST = 64 * 1024
BASE_ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8", "HOME": "/root"}
ONCE_ONLY = {"paket", "netzwerk", "firewall", "system", "update", "raw"}
CLASS_LABEL = {"paket": "Paket", "netzwerk": "Netzwerk", "firewall": "Firewall", "system": "System",
               "update": "Update", "raw": "freier Befehl", "dienst": "Dienst", "lesen": "Lesen"}
REPO = "/opt/pocket-concierge"
ENV_FILE = "/etc/pocket-concierge/pocket-concierge.env"
UPDATE_FREE = re.compile(r"(docs|specs|server/web)/.+|README\.md")

# Zugang und Helfer selbst sind nicht abschießbar; Grundsystem nur über raw.
BLOCKED_UNIT = re.compile(r"(ssh|sshd|tailscaled|dbus|dbus-broker|systemd-[a-z0-9-]+|pocket-privd(@[^.]*)?)"
                          r"\.(service|socket)")


class PrivError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ================= Parametertypen =================

def safe(value, what: str, allow_dash: bool = False) -> str:
    if not isinstance(value, str) or not value:
        raise PrivError("bad_request", f"{what}: fehlt")
    if len(value) > MAX_PARAM:
        raise PrivError("bad_request", f"{what}: höchstens {MAX_PARAM} Zeichen")
    if not SAFE.fullmatch(value):
        raise PrivError("bad_request", f"{what}: {SAFE_TEXT}")
    if not allow_dash and value.startswith("-"):
        raise PrivError("bad_request", f"{what}: darf nicht mit - beginnen")
    return value


def t_regex(pattern: str, hint: str) -> Callable[[str, str], str]:
    rx = re.compile(pattern)

    def check(value: str, what: str) -> str:
        safe(value, what)
        if not rx.fullmatch(value):
            raise PrivError("bad_request", f"{what}: {hint}")
        return value
    return check


def t_enum(*values: str) -> Callable[[str, str], str]:
    def check(value: str, what: str) -> str:
        safe(value, what)
        if value not in values:
            raise PrivError("bad_request", f"{what}: erlaubt sind {', '.join(values)}")
        return value
    return check


def t_int(lo: int, hi: int) -> Callable[[str, str], str]:
    def check(value: str, what: str) -> str:
        safe(value, what)
        if not re.fullmatch(r"[1-9][0-9]{0,5}", value) or not lo <= int(value) <= hi:
            raise PrivError("bad_request", f"{what}: Zahl von {lo} bis {hi}")
        return str(int(value))
    return check


T_PKG = t_regex(r"[a-z0-9][a-z0-9+.-]{1,62}(:(amd64|arm64|all))?",
                "Paketname nach Debian-Regel (klein, Ziffern, + - .)")
T_UNIT = t_regex(r"[A-Za-z0-9][A-Za-z0-9@._-]{0,120}\.(service|socket|timer|path|target|mount)",
                 "Unit-Name mit Endung (.service, .timer, …)")
T_COMMIT = t_regex(r"[0-9a-f]{40}", "Commit als 40 Hex-Zeichen (git rev-parse)")
T_SINCE = t_regex(r"[1-9][0-9]{0,3}[mhd]", "Dauer wie 30m, 2h, 1d")
T_PORT = t_int(1, 65535)
T_PROTO = t_enum("tcp", "udp")


def t_unit_allowed(value: str, what: str) -> str:
    T_UNIT(value, what)
    if BLOCKED_UNIT.fullmatch(value):
        raise PrivError("forbidden", f"{what}: {value} ist gesperrt (Zugang oder Helfer)")
    return value


def t_program(value: str, what: str) -> str:
    safe(value, what)
    if not value.startswith("/") or "/../" in value + "/" or "//" in value:
        raise PrivError("bad_request", f"{what}: absoluter Pfad ohne .. erwartet")
    return value


def t_raw_arg(value: str, what: str) -> str:
    return safe(value, what, allow_dash=True)


@dataclass
class Param:
    name: str
    check: Callable[[str, str], str]
    optional: bool = False
    default: str | None = None
    multi: int = 0                 # >0: Rest der Liste, 1 bis multi Werte


@dataclass
class Action:
    name: str
    title: str
    klass: str
    params: list[Param]
    build: Callable[[dict], list[str]]
    env: dict = field(default_factory=dict)
    timeout: int = 300
    check: Callable[["Helper", dict], None] | None = None
    describe: Callable[["Helper", dict], dict] | None = None
    async_: bool = False
    sandbox: tuple = ("ProtectHome=read-only", "PrivateTmp=yes")

    @property
    def once_only(self) -> bool:
        return self.klass in ONCE_ONLY

    def usage(self) -> str:
        parts = []
        for p in self.params:
            n = f"<{p.name}>" + (" …" if p.multi else "")
            parts.append(f"[{n}]" if p.optional else n)
        return " ".join([self.name] + parts)


# ================= Laufzeitprüfungen =================

def path_problem(path: str, lstat=os.lstat) -> str:
    """Leer, wenn die Datei und alle Ordner darüber root gehören und für Gruppe/Andere nicht schreibbar sind."""
    real = os.path.realpath(path)
    parts = real.split("/")
    for i in range(len(parts), 0, -1):
        p = "/".join(parts[:i]) or "/"
        try:
            st = lstat(p)
        except OSError:
            return f"{p} fehlt"
        if st.st_uid != 0:
            return f"{p} gehört nicht root"
        if st.st_mode & 0o022:
            return f"{p} ist für Gruppe oder Andere schreibbar"
    return ""


def check_program(helper: "Helper", path: str) -> None:
    real = os.path.realpath(path)
    try:
        st = os.stat(real)
    except OSError:
        raise PrivError("bad_request", f"Programm {path} gibt es nicht") from None
    if not stat.S_ISREG(st.st_mode) or not st.st_mode & 0o111:
        raise PrivError("bad_request", f"{path} ist kein ausführbares Programm")
    problem = helper.path_problem(real)
    if problem:
        raise PrivError("forbidden", f"{path}: {problem}")


EXEC_PATH = re.compile(r"path=([^ ;]+)")


def check_unit(helper: "Helper", values: dict) -> None:
    """Units, die starten: Unit-Dateien und ihre Programme müssen root gehören (research 005, Abschnitt 14)."""
    if values.get("verb") in ("stop", "disable"):
        return
    unit = values["unit"]
    out = helper.run_quiet(["/usr/bin/systemctl", "show", "--no-pager", "-p", "LoadState", "-p", "FragmentPath",
                            "-p", "DropInPaths", "-p", "ExecStartPre", "-p", "ExecStart", "-p", "ExecStartPost",
                            "-p", "ExecReload", "-p", "ExecStop", "--", unit])
    props: dict[str, str] = {}
    for line in out.splitlines():
        k, _, v = line.partition("=")
        props.setdefault(k, "")
        props[k] += (" " if props[k] else "") + v
    if props.get("LoadState") != "loaded":
        raise PrivError("not_found", f"Unit {unit} nicht geladen ({props.get('LoadState') or 'unbekannt'})")
    files = [props.get("FragmentPath", "")] + props.get("DropInPaths", "").split()
    for f in filter(None, files):
        problem = helper.path_problem(f)
        if problem:
            raise PrivError("forbidden", f"Unit {unit}: {problem}")
    for key in ("ExecStartPre", "ExecStart", "ExecStartPost", "ExecReload", "ExecStop"):
        for prog in EXEC_PATH.findall(props.get(key, "")):
            problem = helper.path_problem(prog)
            if problem:
                raise PrivError("forbidden", f"Unit {unit} startet {prog}: {problem}")


def check_raw(helper: "Helper", values: dict) -> None:
    check_program(helper, values["programm"])


def update_free(path: str) -> bool:
    return bool(UPDATE_FREE.fullmatch(path))


def describe_update(helper: "Helper", values: dict) -> dict:
    """Commit-Liste, Diffstat und Pfade außerhalb der Positivliste aus dem root-eigenen Klon."""
    commit, repo, ref = values["commit"], helper.repo, helper.repo_ref()
    git = ["/usr/bin/git", "-C", repo]
    try:
        helper.run_quiet(git + ["fetch", "--quiet", "origin", ref], timeout=90)
        helper.run_quiet(git + ["cat-file", "-e", commit + "^{commit}"])
        helper.run_quiet(git + ["merge-base", "--is-ancestor", commit, f"origin/{ref}"])
    except PrivError:
        raise PrivError("not_found", f"Commit {commit[:12]} ist nicht auf origin/{ref} (oder Abruf fehlgeschlagen)") from None
    head = helper.run_quiet(git + ["rev-parse", "HEAD"]).strip()
    log = helper.run_quiet(git + ["log", "--oneline", "--no-decorate", "-n", "30", f"{head}..{commit}"])
    diffstat = helper.run_quiet(git + ["diff", "--stat=100", "--no-renames", head, commit])
    names = helper.run_quiet(git + ["diff", "--name-only", "--no-renames", head, commit]).split()
    outside = [n for n in names if not update_free(n)]
    return {"current": head, "commits": log.strip().splitlines()[:30],
            "diffstat": diffstat.strip().splitlines()[-40:], "outside": outside[:40]}


# ================= Katalog =================

def _systemctl(v: dict) -> list[str]:
    return ["/usr/bin/systemctl", v["verb"], "--", v["unit"]]


def _journal(v: dict) -> list[str]:
    argv = ["/usr/bin/journalctl", "--no-pager", "-o", "short-iso", "-u", v["unit"], "-n", v["zeilen"]]
    if v.get("seit"):
        argv.append(f"--since=-{v['seit']}")
    return argv


CATALOG: dict[str, Action] = {a.name: a for a in [
    Action("apt-install", "Pakete installieren (Paket-Skripte laufen als root)", "paket",
           [Param("paket", T_PKG, multi=10)],
           lambda v: ["/usr/bin/apt-get", "install", "-y", "--no-install-recommends", *v["paket"]],
           env={"DEBIAN_FRONTEND": "noninteractive"}, timeout=900, sandbox=("PrivateTmp=yes",)),
    Action("apt-update", "Paketlisten aktualisieren", "paket", [],
           lambda v: ["/usr/bin/apt-get", "update"], env={"DEBIAN_FRONTEND": "noninteractive"}, timeout=600),
    Action("systemctl", "Dienst steuern", "dienst",
           [Param("verb", t_enum("restart", "start", "stop", "reload", "enable", "disable")),
            Param("unit", t_unit_allowed)],
           _systemctl, timeout=180, check=check_unit),
    Action("journal", "Protokoll einer Unit lesen", "lesen",
           [Param("unit", T_UNIT), Param("zeilen", t_int(1, 5000), optional=True, default="200"),
            Param("seit", T_SINCE, optional=True)],
           _journal, timeout=60),
    Action("ufw-status", "Firewall-Regeln anzeigen", "lesen", [],
           lambda v: ["/usr/sbin/ufw", "status", "verbose"], timeout=60),
    Action("ufw-allow", "Firewall: Port öffnen", "firewall", [Param("port", T_PORT), Param("proto", T_PROTO)],
           lambda v: ["/usr/sbin/ufw", "allow", f"{v['port']}/{v['proto']}"], timeout=60),
    Action("ufw-deny", "Firewall: Port sperren", "firewall", [Param("port", T_PORT), Param("proto", T_PROTO)],
           lambda v: ["/usr/sbin/ufw", "deny", f"{v['port']}/{v['proto']}"], timeout=60),
    Action("ufw-delete-allow", "Firewall: Freigabe eines Ports entfernen", "firewall",
           [Param("port", T_PORT), Param("proto", T_PROTO)],
           lambda v: ["/usr/sbin/ufw", "--force", "delete", "allow", f"{v['port']}/{v['proto']}"], timeout=60),
    Action("reboot", "Server neu starten", "system", [], lambda v: ["/usr/bin/systemctl", "reboot"], timeout=60),
    Action("pocket-update", "Pocket Concierge auf genau diesen Commit aktualisieren (setup-host.sh als root)",
           "update", [Param("commit", T_COMMIT)],
           lambda v: ["/usr/local/bin/pocket-update", "--apply", v["commit"]],
           timeout=3600, describe=describe_update, async_=True, sandbox=()),
    Action("raw", "FREIER BEFEHL: voller root-Zugriff", "raw",
           [Param("programm", t_program), Param("argument", t_raw_arg, optional=True, multi=MAX_PARAMS - 1)],
           lambda v: [v["programm"], *v.get("argument", [])], timeout=600, check=check_raw, sandbox=()),
]}


def parse_params(action: Action, params) -> dict:
    if not isinstance(params, list) or len(params) > MAX_PARAMS:
        raise PrivError("bad_request", f"Parameter: Liste mit höchstens {MAX_PARAMS} Einträgen")
    for i, p in enumerate(params):
        if not isinstance(p, str):
            raise PrivError("bad_request", f"Parameter {i + 1}: Text erwartet")
    values: dict = {}
    rest = list(params)
    for p in action.params:
        if p.multi:
            items, rest = rest, []
            if not items and not p.optional:
                raise PrivError("bad_request", f"{p.name} fehlt ({action.usage()})")
            if len(items) > p.multi:
                raise PrivError("bad_request", f"{p.name}: höchstens {p.multi}")
            values[p.name] = [p.check(x, f"{p.name} {i + 1}") for i, x in enumerate(items)]
            continue
        if not rest:
            if not p.optional:
                raise PrivError("bad_request", f"{p.name} fehlt ({action.usage()})")
            if p.default is not None:
                values[p.name] = p.default
            continue
        values[p.name] = p.check(rest.pop(0), p.name)
    if rest:
        raise PrivError("bad_request", f"zu viele Parameter ({action.usage()})")
    return values


def canonical_json(action: Action, argv: list[str]) -> str:
    env = dict(BASE_ENV, **action.env)
    form = {"v": VERSION, "action": action.name, "argv": argv, "env": env, "cwd": "/",
            "timeout": action.timeout, "inputs": []}
    return json.dumps(form, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(canonical: str) -> str:
    return hashlib.sha256(canonical.encode()).hexdigest()


# ================= Ausgabe bereinigen =================

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[@-Z\\-_]")
SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S),
    re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}"
               r"|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|hvs\.[A-Za-z0-9_-]{20,}"
               r"|tskey-[A-Za-z0-9-]{20,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"),
    re.compile(r"(?i)\b((?:pass(?:word|wd)?|secret|token|api[_-]?key|client[_-]?secret)[\"']?\s*[=:]\s*)"
               r"[\"']?[^\s\"']{4,}"),
]


def clean_output(raw: bytes, limit: int = OUTPUT_LIMIT) -> tuple[str, bool]:
    truncated = len(raw) > RAW_LIMIT
    text = raw[:RAW_LIMIT].decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    text = ANSI.sub("", text)
    text = "".join(ch for ch in text if ch in "\n\t" or (ch.isprintable() and ch != "\x7f"))
    for i, rx in enumerate(SECRET_PATTERNS):
        text = rx.sub((lambda m: m.group(1) + "[entfernt]") if i == 2 else (lambda m: "[entfernt]"), text)
    if len(text.encode()) > limit:
        text = text.encode()[:limit].decode("utf-8", "ignore")
        truncated = True
    return text, truncated


# ================= Ausführung =================

@dataclass
class RunResult:
    exit_code: int
    output: bytes
    duration: float


def systemd_runner(argv: list[str], env: dict, timeout: int, async_: bool, sandbox: tuple, unit: str) -> RunResult:
    cmd = ["/usr/bin/systemd-run", "--quiet", "--collect", f"--unit={unit}", "--service-type=exec",
           "-p", f"RuntimeMaxSec={timeout}", "-p", "WorkingDirectory=/", "-p", "UMask=0022"]
    for prop in sandbox:
        cmd += ["-p", prop]
    for k, v in sorted(env.items()):
        cmd.append(f"--setenv={k}={v}")
    start = time.monotonic()
    if async_:
        cmd += ["--no-block", "--", *argv]
        p = subprocess.run(cmd, env=dict(BASE_ENV), cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=60, check=False)
        msg = f"gestartet als Unit {unit}.service (Ergebnis: journalctl -u {unit})\n".encode()
        return RunResult(p.returncode, msg + p.stdout, time.monotonic() - start)
    cmd += ["--wait", "--pipe", "--", *argv]
    return direct_runner(cmd, dict(BASE_ENV), timeout + 30, False, (), unit, start)


def direct_runner(argv: list[str], env: dict, timeout: int, async_: bool, sandbox: tuple, unit: str,
                  start: float | None = None) -> RunResult:
    """execve ohne Shell mit fester Umgebung und cwd=/; Zeitlimit beendet die ganze Prozessgruppe."""
    start = time.monotonic() if start is None else start
    p = subprocess.Popen(argv, env=env, cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, start_new_session=True, close_fds=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        code = p.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        out, _ = p.communicate()
        out += f"\n[Zeitlimit {timeout} s überschritten, beendet]\n".encode()
        code = 124
    return RunResult(code, out, time.monotonic() - start)


class Helper:
    def __init__(self, runner=systemd_runner, repo: str = REPO, env_file: str = ENV_FILE,
                 path_problem=path_problem, run_quiet=None, log=None):
        self.runner = runner
        self.repo = repo
        self.env_file = env_file
        self.path_problem = path_problem
        if run_quiet:
            self.run_quiet = run_quiet
        self.log = log or (lambda text: print(text, file=sys.stderr, flush=True))

    def run_quiet(self, argv: list[str], timeout: int = 30) -> str:
        try:
            p = subprocess.run(argv, env=dict(BASE_ENV), cwd="/", stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise PrivError("failed", f"{os.path.basename(argv[0])} nicht ausführbar") from None
        if p.returncode != 0:
            raise PrivError("failed", f"{os.path.basename(argv[0])} meldet Fehler {p.returncode}")
        return p.stdout.decode("utf-8", "replace")

    def repo_ref(self) -> str:
        try:
            with open(self.env_file, encoding="utf-8") as f:
                for line in f:
                    m = re.fullmatch(r"POCKET_CONCIERGE_REPO_REF=['\"]?([A-Za-z0-9._/-]{1,100})['\"]?\s*", line)
                    if m:
                        return m.group(1)
        except OSError:
            pass
        return "main"

    def action(self, name) -> Action:
        if not isinstance(name, str) or name not in CATALOG:
            raise PrivError("bad_request", f"unbekannte Aktion (bekannt: {', '.join(CATALOG)})")
        return CATALOG[name]

    def render(self, name, params, describe: bool = True) -> dict:
        action = self.action(name)
        values = parse_params(action, params)
        argv = action.build(values)
        canonical = canonical_json(action, argv)
        info = action.describe(self, values) if describe and action.describe else {}
        display = {"action": action.name, "title": action.title, "klass": action.klass,
                   "klass_label": CLASS_LABEL[action.klass], "once_only": action.once_only,
                   "raw": action.klass == "raw", "argv": argv, "command": shlex.join(argv),
                   "env": dict(BASE_ENV, **action.env), "timeout": action.timeout, "info": info}
        return {"canonical": canonical, "hash": digest(canonical), "display": display, "values": values,
                "action_obj": action}

    def execute(self, name, params, approved_hash) -> dict:
        r = self.render(name, params, describe=False)
        if not isinstance(approved_hash, str) or r["hash"] != approved_hash:
            self.log(f"pocket-privd: Hash passt nicht, nichts ausgeführt (Aktion {r['display']['action']})")
            raise PrivError("hash", "Hash der Freigabe passt nicht zur Aktion: nichts ausgeführt")
        action: Action = r["action_obj"]
        if action.check:
            action.check(self, r["values"])
        argv = r["display"]["argv"]
        env = dict(BASE_ENV, **action.env)
        suffix = r["values"]["commit"][:12] if action.name == "pocket-update" else \
            f"{r['hash'][:12]}-{secrets.token_hex(3)}"
        unit = f"pocket-{'update' if action.name == 'pocket-update' else 'priv'}-{suffix}"
        try:
            res = self.runner(argv, env, action.timeout, action.async_, action.sandbox, unit)
        except (OSError, subprocess.SubprocessError) as e:
            raise PrivError("failed", f"Start fehlgeschlagen: {type(e).__name__}") from None
        output, truncated = clean_output(res.output)
        self.log(f"pocket-privd: {action.name} hash={r['hash'][:16]} exit={res.exit_code} "
                 f"dauer={res.duration:.1f}s ausgabe={len(res.output)}B")
        return {"exit_code": res.exit_code, "output": output, "truncated": truncated,
                "duration": round(res.duration, 2), "async": action.async_, "hash": r["hash"]}

    def catalog(self) -> list[dict]:
        return [{"action": a.name, "title": a.title, "klass": a.klass, "once_only": a.once_only,
                 "usage": a.usage(), "timeout": a.timeout} for a in CATALOG.values()]

    def handle(self, req) -> dict:
        try:
            if not isinstance(req, dict):
                raise PrivError("bad_request", "JSON-Objekt erwartet")
            op = req.get("op")
            if op == "render":
                r = self.render(req.get("action"), req.get("params", []))
                return {"ok": True, "canonical": r["canonical"], "hash": r["hash"], "display": r["display"]}
            if op == "execute":
                return {"ok": True, **self.execute(req.get("action"), req.get("params", []), req.get("hash"))}
            if op == "catalog":
                return {"ok": True, "catalog": self.catalog()}
            raise PrivError("bad_request", "op: render, execute oder catalog")
        except PrivError as e:
            return {"ok": False, "error": e.code, "message": e.message}


# ================= Socket =================

def peer_uid(sock: socket.socket) -> int:
    raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return struct.unpack("3i", raw)[1]


def read_line(sock: socket.socket, limit: int = MAX_REQUEST) -> bytes:
    data = b""
    while b"\n" not in data:
        chunk = sock.recv(65536)
        if not chunk:
            break
        data += chunk
        if len(data) > limit:
            raise PrivError("too_large", "Anfrage zu groß")
    return data.split(b"\n", 1)[0]


def serve_connection(sock: socket.socket, helper: Helper, allowed_uid: int) -> None:
    try:
        if peer_uid(sock) != allowed_uid:
            helper.log("pocket-privd: Verbindung von fremder Kennung abgewiesen")
            reply = {"ok": False, "error": "forbidden", "message": "nur der Broker"}
        else:
            try:
                req = json.loads(read_line(sock) or b"null")
            except (ValueError, PrivError):
                req = None
            reply = helper.handle(req)
        sock.sendall(json.dumps(reply, ensure_ascii=False).encode() + b"\n")
    finally:
        sock.close()


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["catalog"]:
        print(json.dumps(Helper().catalog(), ensure_ascii=False, indent=1))
        return 0
    if args[:1] == ["serve"]:
        user = args[1] if len(args) > 1 else "pocket-broker"
        try:
            uid = pwd.getpwnam(user).pw_uid
        except KeyError:
            print(f"pocket-privd: Kennung {user} fehlt", file=sys.stderr)
            return 1
        os.umask(0o077)
        serve_connection(socket.socket(fileno=0), Helper(), uid)
        return 0
    print("Aufruf: pocket_privd.py serve [broker-kennung] | catalog", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
