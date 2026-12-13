#!/usr/bin/env python3
"""pocket-mcp: MCP-Dienste Dritter über den Rechte-Broker nutzen (Spec 059).

    pocket-mcp <dienst>                       stdio-Brücke für MCP-Clients (z. B. Claude Code über .mcp.json)
    pocket-mcp liste                          eigene MCP-Dienste und erlaubte Werkzeuge
    pocket-mcp einrichten [--dir DIR]         .mcp.json der Rolle abgleichen (beim Start der Rolle)
    sudo pocket-mcp einrichten --rolle R --dir DIR   dasselbe für eine Rolle (pocket-update)

Die Brücke liest JSON-RPC-Nachrichten zeilenweise von stdin, reicht jede über den Broker-Socket weiter
(``POST /v1/mcp/<dienst>``) und schreibt die Antworten zeilenweise nach stdout. Den Zugang zum Dienst (Token)
setzt der Broker ein; die Brücke sieht ihn nie. Fehler gehen als JSON-RPC-Fehler an den Client.

``einrichten`` trägt in ``.mcp.json`` nur eigene Einträge ein (``"command": "pocket-mcp"``), entfernt eigene
veraltete und lässt fremde Einträge stehen; in ``.claude/settings.local.json`` kommen die eigenen Namen nach
``enabledMcpjsonServers``, damit Claude Code sie ohne Rückfrage startet. Ist der Broker nicht erreichbar,
bleibt alles, wie es ist.

Exit-Codes: 0 ok, 1 Fehler, 2 Aufruf falsch, 69 Broker nicht erreichbar.
Nur Standardbibliothek; Aufruf mit ``python3 -I``.
"""
import argparse
import http.client
import json
import os
import re
import socket
import sys
import threading
import time
from pathlib import Path

SOCKET = os.environ.get("PKB_ROLE_SOCKET", "/run/pocket-broker/role.sock")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
ROLE = re.compile(r"[a-z][a-z0-9-]{0,30}")
COMMAND = "pocket-mcp"
CALL_TIMEOUT = float(os.environ.get("POCKET_MCP_TIMEOUT", "300"))
ERR_GATEWAY = -32000


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self.path)
        self.sock = s


class Unreachable(Exception):
    pass


def call(method: str, path: str, body: bytes | None = None, headers: dict | None = None,
         timeout: float = 30.0):
    conn = UnixConnection(SOCKET, timeout)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        r = conn.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
    except (OSError, http.client.HTTPException) as e:
        raise Unreachable(f"Broker nicht erreichbar ({type(e).__name__})") from None
    finally:
        conn.close()


def err(text: str) -> None:
    print(f"pocket-mcp: {text}", file=sys.stderr)


# ---------- Brücke ----------

class Bridge:
    def __init__(self, service: str, out=None):
        self.service = service
        self.session = ""
        self.out = out or sys.stdout
        self.out_lock = threading.Lock()
        self.threads: list[threading.Thread] = []

    def write(self, obj) -> None:
        line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        with self.out_lock:
            self.out.write(line + "\n")
            self.out.flush()

    def write_raw(self, data: bytes) -> None:
        try:
            obj = json.loads(data)
        except ValueError:
            return
        self.write(obj)      # neu serialisiert: genau eine Zeile

    def forward(self, line: str, msg_id, is_request: bool) -> None:
        headers = {"Content-Type": "application/json"}
        if self.session:
            headers["X-PKB-MCP-Session"] = self.session
        try:
            status, h, data = call("POST", f"/v1/mcp/{self.service}", line.encode(), headers, CALL_TIMEOUT)
        except Unreachable as e:
            if is_request:
                self.write({"jsonrpc": "2.0", "id": msg_id, "error": {"code": ERR_GATEWAY, "message": str(e)}})
            return
        if h.get("x-pkb-mcp-session"):
            self.session = h["x-pkb-mcp-session"]
        if status == 200 and data:
            return self.write_raw(data)
        if status == 202:
            return
        if is_request:
            try:
                message = json.loads(data).get("message") or f"HTTP {status}"
            except (ValueError, AttributeError):
                message = f"HTTP {status}"
            self.write({"jsonrpc": "2.0", "id": msg_id, "error": {"code": ERR_GATEWAY, "message": str(message)[:300]}})

    def handle_line(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        try:
            msg = json.loads(line)
        except ValueError:
            self.write({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON ungültig"}})
            return
        if not isinstance(msg, dict):
            self.write({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Batches werden nicht unterstützt"}})
            return
        msg_id = msg.get("id")
        is_request = "method" in msg and "id" in msg
        compact = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
        if msg.get("method") == "initialize" or not self.session:
            # Sitzung zuerst und der Reihe nach; danach dürfen Aufrufe parallel laufen
            self.forward(compact, msg_id, is_request)
            return
        t = threading.Thread(target=self.forward, args=(compact, msg_id, is_request), daemon=True)
        t.start()
        self.threads = [x for x in self.threads if x.is_alive()] + [t]

    def run(self, stdin=None) -> int:
        stdin = stdin or sys.stdin
        for line in stdin:
            self.handle_line(line)
        for t in self.threads:
            t.join(CALL_TIMEOUT)
        return 0


# ---------- Liste ----------

def fetch(role: str = "", wait: float = 0) -> dict:
    """Eigene MCP-Dienste vom Broker; ``wait``: so lange auf den Socket warten (nach Neustart des Brokers)."""
    path = "/v1/mcp" + (f"?rolle={role}" if role else "")
    end = time.monotonic() + wait
    while True:
        try:
            status, _h, data = call("GET", path, timeout=10)
            break
        except Unreachable:
            if time.monotonic() >= end:
                raise
            time.sleep(1)
    try:
        d = json.loads(data)
    except ValueError:
        raise SystemExit(1) from None
    if status != 200:
        err(f"{d.get('error', '?')}: {d.get('message', '')}")
        raise SystemExit(1)
    return d


def cmd_list(_a) -> int:
    d = fetch()
    print(f"Identität: {d['identity']}")
    if not d["services"]:
        print("  (keine MCP-Dienste freigegeben)")
    for s in d["services"]:
        until = time.strftime("%Y-%m-%d %H:%M", time.localtime(s["expires"])) if s.get("expires") else "bis Widerruf"
        print(f"  {s['name']:<20} {s['state']:<14} bis {until}: {', '.join(s['tools'])}")
    return 0


# ---------- .mcp.json einrichten ----------

def is_own(entry) -> bool:
    return isinstance(entry, dict) and os.path.basename(str(entry.get("command") or "")) == COMMAND


def load_json(path: Path) -> dict | None:
    """Inhalt als dict; fehlt die Datei: {}; kaputt oder kein Objekt: None (nicht anfassen)."""
    try:
        text = path.read_text()
    except FileNotFoundError:
        return {}
    except OSError:
        return None
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".pocket-mcp.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def sync(directory: Path, names: list[str]) -> tuple[list[str], list[str], list[str]]:
    """.mcp.json und settings.local.json abgleichen. Ergebnis: (neu, entfernt, übersprungen)."""
    mcp_file = directory / ".mcp.json"
    data = load_json(mcp_file)
    if data is None:
        raise ValueError(f"{mcp_file} ist kein gültiges JSON-Objekt, nicht verändert")
    servers = data.get("mcpServers")
    if servers is None:
        servers = {}
    if not isinstance(servers, dict):
        raise ValueError(f"{mcp_file}: mcpServers ist kein Objekt, nicht verändert")
    before = json.dumps(servers, sort_keys=True)
    added, removed, skipped = [], [], []
    for key in [k for k, v in servers.items() if is_own(v) and k not in names]:
        del servers[key]
        removed.append(key)
    for n in names:
        want = {"command": COMMAND, "args": [n]}
        cur = servers.get(n)
        if cur is not None and not is_own(cur):
            skipped.append(n)       # fremder Eintrag gleichen Namens bleibt
            continue
        if cur != want:
            servers[n] = want
            if cur is None:
                added.append(n)
    ours = [n for n in names if n not in skipped]
    if json.dumps(servers, sort_keys=True) != before or (servers and "mcpServers" not in data):
        data["mcpServers"] = servers
        write_json(mcp_file, data)
    settings_file = directory / ".claude" / "settings.local.json"
    settings = load_json(settings_file)
    if settings is None:
        raise ValueError(f"{settings_file} ist kein gültiges JSON-Objekt, nicht verändert")
    enabled = settings.get("enabledMcpjsonServers")
    enabled = list(enabled) if isinstance(enabled, list) else []
    new_enabled = [e for e in enabled if e not in removed]
    new_enabled += [n for n in ours if n not in new_enabled]
    if new_enabled != enabled:
        settings["enabledMcpjsonServers"] = new_enabled
        write_json(settings_file, settings)
    return added, removed, skipped


def drop_privileges(directory: Path) -> None:
    """Als root: Dateien als Eigentümer des Arbeitsverzeichnisses schreiben (nie als root ins Home der Rolle)."""
    st = directory.stat()
    if st.st_uid == 0:
        raise PermissionError(f"{directory} gehört root, nicht verändert")
    os.setgroups([])
    os.setgid(st.st_gid)
    os.setuid(st.st_uid)


def cmd_setup(a) -> int:
    role = a.rolle or ""
    if role and not ROLE.fullmatch(role):
        err("--rolle: Name der Rolle")
        return 2
    if role and os.geteuid() != 0:
        err("--rolle nur als root (pocket-update)")
        return 2
    try:
        d = fetch(role, wait=a.warte)
    except Unreachable as e:
        err(f"{e}; .mcp.json bleibt unverändert")
        return 69
    identity = str(d.get("identity") or "")
    if a.dir:
        directory = Path(a.dir)
    elif identity.startswith("rolle:"):
        directory = Path.home() / "roles" / identity.split(":", 1)[1]
    else:
        err(f"Identität {identity}: keine Rolle, --dir angeben")
        return 2
    if not directory.is_dir():
        err(f"Arbeitsverzeichnis fehlt: {directory}")
        return 1
    names = sorted({s["name"] for s in d.get("services") or [] if NAME.fullmatch(str(s.get("name") or ""))})
    try:
        if os.geteuid() == 0:
            drop_privileges(directory)
        added, removed, skipped = sync(directory, names)
    except (ValueError, OSError) as e:
        err(str(e))
        return 1
    parts = []
    if added:
        parts.append("neu: " + ", ".join(added))
    if removed:
        parts.append("entfernt: " + ", ".join(removed))
    if skipped:
        parts.append("fremder Eintrag gleichen Namens, übersprungen: " + ", ".join(skipped))
    print(f"pocket-mcp: {identity}: {'; '.join(parts) if parts else 'unverändert'} ({len(names)} Dienst(e))")
    if added or removed:
        print("pocket-mcp: wirkt ab dem nächsten Start der Rolle")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in ("liste", "einrichten", "-h", "--help") and not argv[0].startswith("-"):
        if len(argv) != 1 or not NAME.fullmatch(argv[0]):
            err("Aufruf: pocket-mcp <dienst>")
            return 2
        return Bridge(argv[0]).run()
    p = argparse.ArgumentParser(prog="pocket-mcp", description="MCP-Dienste über den Rechte-Broker (Spec 059)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("liste", help="eigene MCP-Dienste und Werkzeuge")
    s = sub.add_parser("einrichten", help=".mcp.json der Rolle abgleichen")
    s.add_argument("--dir", help="Arbeitsverzeichnis (Standard ~/roles/<rolle>)")
    s.add_argument("--rolle", help="nur root: für diese Rolle (pocket-update)")
    s.add_argument("--warte", type=float, default=0, help="Sekunden auf den Broker warten")
    a = p.parse_args(argv)
    try:
        return {"liste": cmd_list, "einrichten": cmd_setup}[a.cmd](a)
    except Unreachable as e:
        err(str(e))
        return 69


if __name__ == "__main__":
    sys.exit(main())
