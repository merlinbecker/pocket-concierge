#!/usr/bin/env python3
"""pocket-drive: Dateien aus dem freigegebenen Google-Drive-Ordner holen, nur lesend (Spec 057).

    pocket-drive ls [pfad] [--json]
    pocket-drive get <pfad> [ziel] [--force]
    pocket-drive status

Spricht mit ``pocket-drived`` über ``/run/pocket-drive/drive.sock``; der Dienst erkennt die Rolle selbst und
hält die Zugangsdaten, die Rolle sieht sie nie. ``get`` schreibt als aufrufende Rolle, nur unterhalb ihres
Home-Verzeichnisses, zuerst in eine versteckte Datei daneben und benennt erst um, wenn alle Bytes da sind.
Ohne ``--force`` wird nichts überschrieben. Ist ``ziel`` ein Ordner (oder fehlt), behält die Datei ihren Namen.

Exit-Codes: 0 ok, 1 Fehler bei Drive (nicht gefunden, zu groß, Token abgelaufen, Abbruch), 2 Aufruf falsch,
69 Dienst nicht erreichbar, 75 später erneut (beschäftigt, Zeitlimit), 77 nicht erlaubt, 78 Zugang fehlt.

Nur Standardbibliothek; Aufruf mit ``python3 -I``.
"""
import argparse
import json
import os
import pwd
import socket
import sys

SOCKET = os.environ.get("PKD_SOCKET", "/run/pocket-drive/drive.sock")
CHUNK = 64 * 1024
EXIT = {"bad_request": 2, "forbidden": 77, "no_credential": 78, "busy": 75, "timeout": 75}


class Failure(Exception):
    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.message = message
        self.code = code


def connect(path: str = SOCKET, timeout: float = 300.0) -> socket.socket:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(path)
    except OSError as e:
        s.close()
        raise Failure(f"pocket-drived nicht erreichbar ({type(e).__name__}): Ist Google Drive eingeschaltet "
                      "(POCKET_CONCIERGE_DRIVE=1, pocket-status)?", 69) from None
    return s


class Reader:
    """Liest Zeilen und rohe Bytes von einem Socket mit eigenem Puffer."""

    def __init__(self, sock: socket.socket):
        self.sock = sock
        self.buf = b""

    def _fill(self) -> bool:
        chunk = self.sock.recv(CHUNK)
        if not chunk:
            return False
        self.buf += chunk
        return True

    def line(self, limit: int = 4 * 1024 * 1024) -> dict:
        while b"\n" not in self.buf:
            if len(self.buf) > limit or not self._fill():
                raise Failure("Antwort von pocket-drived unvollständig")
        raw, self.buf = self.buf.split(b"\n", 1)
        try:
            obj = json.loads(raw)
        except ValueError:
            raise Failure("Antwort von pocket-drived unlesbar") from None
        if not isinstance(obj, dict):
            raise Failure("Antwort von pocket-drived unlesbar")
        return obj

    def copy(self, n: int, fd: int) -> int:
        done = 0
        while done < n:
            if not self.buf and not self._fill():
                break
            part, self.buf = self.buf[:n - done], self.buf[n - done:]
            os.write(fd, part)
            done += len(part)
        return done


def check(reply: dict) -> dict:
    if not reply.get("ok"):
        code = str(reply.get("error", ""))
        raise Failure(str(reply.get("message") or code or "Fehler"), EXIT.get(code, 1))
    return reply


def request(op: str, path: str | None = None, sock_path: str = SOCKET) -> tuple[socket.socket, Reader]:
    s = connect(sock_path)
    body = {"op": op}
    if path is not None:
        body["path"] = path
    s.sendall(json.dumps(body).encode() + b"\n")
    return s, Reader(s)


def home_dir() -> str:
    """Home der aufrufenden Kennung aus der Benutzerdatenbank, nicht aus $HOME."""
    return os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)


def target_path(remote_path: str, target: str | None, home: str) -> str:
    """Zielpfad bestimmen und prüfen: unterhalb von home, Elternordner vorhanden."""
    name = remote_path.rstrip("/").rsplit("/", 1)[-1]
    if not name or name in (".", ".."):
        raise Failure("Pfad zu einer Datei fehlt", 2)
    dest = os.path.abspath(target or ".")
    if os.path.isdir(dest):
        dest = os.path.join(dest, name)
    parent = os.path.realpath(os.path.dirname(dest))
    if not os.path.isdir(parent):
        raise Failure(f"Zielordner fehlt: {os.path.dirname(dest)}", 2)
    if parent != home and not parent.startswith(home.rstrip("/") + "/"):
        raise Failure(f"Ziel nur unterhalb des eigenen Home-Verzeichnisses ({home})", 2)
    return os.path.join(parent, os.path.basename(dest))


def cmd_get(remote_path: str, target: str | None, force: bool, sock_path: str = SOCKET,
            home: str | None = None) -> str:
    dest = target_path(remote_path, target, home or home_dir())
    if os.path.lexists(dest) and not force:
        raise Failure(f"Ziel existiert schon: {dest} (überschreiben mit --force)")
    s, r = request("get", remote_path, sock_path)
    tmp = os.path.join(os.path.dirname(dest), f".{os.path.basename(dest)}.pocket-drive-{os.getpid()}.tmp")
    fd = None
    try:
        head = check(r.line())
        size = head.get("size")
        if not isinstance(size, int) or size < 0:
            raise Failure("Antwort von pocket-drived unlesbar")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        try:
            got = r.copy(size, fd)
        except OSError as e:
            raise Failure(f"Abholung abgebrochen ({type(e).__name__})") from None
        if got != size:
            raise Failure(f"Abholung abgebrochen nach {got} von {size} Bytes (pocket-status zeigt den Grund)")
        check(r.line())
        os.fsync(fd)
        os.close(fd)
        fd = None
        if force:
            os.replace(tmp, dest)
        else:
            try:
                os.link(tmp, dest)
            except FileExistsError:
                raise Failure(f"Ziel existiert schon: {dest} (überschreiben mit --force)") from None
            except OSError:
                if os.path.lexists(dest):
                    raise Failure(f"Ziel existiert schon: {dest} (überschreiben mit --force)") from None
                os.rename(tmp, dest)
        return f"geholt: {dest} ({size} Bytes)"
    finally:
        if fd is not None:
            os.close(fd)
        if os.path.lexists(tmp):
            os.unlink(tmp)
        s.close()


def human(n) -> str:
    if not isinstance(n, int):
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def cmd_ls(path: str, as_json: bool, sock_path: str = SOCKET) -> str:
    s, r = request("ls", path, sock_path)
    try:
        reply = check(r.line())
    finally:
        s.close()
    if as_json:
        return json.dumps(reply.get("entries", []), ensure_ascii=False, indent=1)
    lines = []
    for e in reply.get("entries", []):
        name = e.get("name", "") + ("/" if e.get("dir") else "")
        lines.append(f"{human(e.get('size')):>10}  {str(e.get('mtime', '')).replace('T', ' ')[:16]:16}  {name}")
    if reply.get("truncated"):
        lines.append("… (gekürzt)")
    return "\n".join(lines) if lines else "(leer)"


def cmd_status(sock_path: str = SOCKET) -> str:
    s, r = request("status", None, sock_path)
    try:
        st = check(r.line())
    finally:
        s.close()
    roles = st.get("roles")
    out = [f"Zugang: {st.get('credential')}",
           f"Rollen: {roles if isinstance(roles, str) else ', '.join(roles) or 'keine'}",
           f"Grenzen: bis {st.get('max_mb')} MB, Zeitlimit {st.get('timeout')} s"]
    if st.get("last_fetch"):
        f = st["last_fetch"]
        out.append(f"Letzte Abholung: {f.get('identity')} {f.get('bytes')} Bytes")
    if st.get("last_error"):
        out.append(f"Letzter Fehler: {st['last_error'].get('message')}")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pocket-drive", description="Google Drive nur lesend (Spec 057)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_ls = sub.add_parser("ls", help="Ordner im freigegebenen Drive-Ordner auflisten")
    p_ls.add_argument("path", nargs="?", default="")
    p_ls.add_argument("--json", action="store_true")
    p_get = sub.add_parser("get", help="Datei holen (nur ins eigene Home)")
    p_get.add_argument("path")
    p_get.add_argument("target", nargs="?")
    p_get.add_argument("--force", action="store_true", help="vorhandenes Ziel überschreiben")
    sub.add_parser("status", help="Zugang, Grenzen, letzter Fehler")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        if args.cmd == "ls":
            print(cmd_ls(args.path, args.json))
        elif args.cmd == "get":
            print(cmd_get(args.path, args.target, args.force))
        else:
            print(cmd_status())
        return 0
    except Failure as e:
        print(f"pocket-drive: {e.message}", file=sys.stderr)
        return e.code
    except (OSError, socket.timeout) as e:
        print(f"pocket-drive: Verbindung gestört ({type(e).__name__})", file=sys.stderr)
        return 75


if __name__ == "__main__":
    sys.exit(main())
