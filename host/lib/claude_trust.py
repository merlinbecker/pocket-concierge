#!/usr/bin/env python3
"""Vertrauensdialog von Claude Code für Rollen-Ordner vorab bestätigen (Spec 063).

Startet Claude Code zum ersten Mal in einem Ordner, fragt es „Trust this folder?“ (Vorgabe „No, exit“).
Ohne Antwort beendet es sich, systemd startet die Rolle neu, und das wiederholt sich. pocket-run ruft
dieses Skript als Rollen-Kennung vor dem Start auf:

    python3 -I claude_trust.py accept <ordner> [...]

Claude Code merkt sich die Antwort in ~/.claude.json unter projects["<absoluter Pfad>"].hasTrustDialogAccepted
(geprüft mit Version 2.1.353). Das Skript setzt genau diesen einen Schlüssel, wenn er fehlt, und sonst nichts:
lesen, ändern, in eine temporäre Datei im selben Ordner schreiben (gleiche Rechte, gleicher Eigentümer), umbenennen.
Ist die Datei kaputt, fehlt sie oder ist sie ein Symlink, bleibt sie unverändert; es gibt nur eine Warnung.

Wettlauf: Laufende Sitzungen schreiben die Datei ständig. Eine flock-Sperre ordnet nur die Aufrufe dieses Skripts
(alle Rollen starten nach einem Reboot gleichzeitig). Gegen Claude Code selbst hilft ein kurzes Fenster: Kurz vor dem
Umbenennen wird geprüft, ob die Datei sich seit dem Lesen geändert hat; dann von vorn. Geht trotzdem eine Änderung
verloren, betrifft das Anzeige- und Zähldaten einer Sitzung, die sie beim nächsten Schreiben ohnehin neu setzt.
Und weil der Schlüssel nur beim ersten Start fehlt, gibt es das Fenster nur einmal je Rolle.

Ausgaben nennen nie Werte aus der Datei. Exit 0 auch bei Warnungen: Der Start der Rolle hängt nie davon ab.
"""

from __future__ import annotations

import fcntl
import json
import os
import sys
import tempfile
import time

KEY = "hasTrustDialogAccepted"
ATTEMPTS = 5


def warn(msg: str) -> None:
    print(f"claude_trust: {msg}", file=sys.stderr)


def config_path() -> str:
    # Wie Claude Code: mit CLAUDE_CONFIG_DIR liegt die Datei dort, sonst im Home.
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~")
    return os.path.join(base, ".claude.json")


def lock_path() -> str:
    state = os.path.join(os.path.expanduser("~"), ".local", "state", "pocket-concierge")
    os.makedirs(state, exist_ok=True)
    return os.path.join(state, "claude-json.lock")


def _fingerprint(st: os.stat_result) -> tuple[int, int, int]:
    return (st.st_ino, st.st_size, st.st_mtime_ns)


def accept_once(path: str, dirs: list[str]) -> str:
    """Ein Versuch. Ergebnis: "schon", "gesetzt", "geändert" (von vorn) oder "aus" (nichts tun)."""
    if os.path.islink(path):
        warn(f"{path} ist ein Symlink, bleibt unverändert")
        return "aus"
    try:
        with open(path, "rb") as fh:
            st = os.fstat(fh.fileno())
            raw = fh.read()
    except FileNotFoundError:
        warn(f"{path} fehlt (Claude Code noch nie gestartet), Vertrauensdialog bleibt")
        return "aus"
    except OSError as exc:
        warn(f"{path} nicht lesbar ({exc.__class__.__name__}), bleibt unverändert")
        return "aus"
    try:
        data = json.loads(raw)
    except ValueError:
        warn(f"{path} ist kein gültiges JSON, bleibt unverändert")
        return "aus"
    if not isinstance(data, dict):
        warn(f"{path}: oberste Ebene ist kein Objekt, bleibt unverändert")
        return "aus"
    projects = data.setdefault("projects", {})
    if not isinstance(projects, dict):
        warn(f"{path}: projects ist kein Objekt, bleibt unverändert")
        return "aus"

    changed = False
    for d in dirs:
        entry = projects.setdefault(d, {})
        if not isinstance(entry, dict):
            warn(f"{path}: Eintrag für {d} ist kein Objekt, bleibt unverändert")
            return "aus"
        if entry.get(KEY) is not True:
            entry[KEY] = True
            changed = True
    if not changed:
        return "schon"

    # Format wie Claude Code: zwei Leerzeichen, kein Zeilenende am Schluss.
    out = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    folder = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".claude.json.pocket-", dir=folder)
    try:
        os.fchmod(fd, st.st_mode & 0o7777)
        if (st.st_uid, st.st_gid) != (os.getuid(), os.getgid()):
            try:
                os.fchown(fd, st.st_uid, st.st_gid)
            except PermissionError:
                warn(f"{path}: Eigentümer nicht übernehmbar, bleibt unverändert")
                return "aus"
        with os.fdopen(fd, "wb") as fh:
            fd = -1
            fh.write(out)
            fh.flush()
            os.fsync(fh.fileno())
        # Kurzes Fenster: hat eine Sitzung inzwischen geschrieben, von vorn.
        try:
            now = os.stat(path, follow_symlinks=False)
        except FileNotFoundError:
            return "geändert"
        if _fingerprint(now) != _fingerprint(st):
            return "geändert"
        os.replace(tmp, path)
        tmp = ""
        return "gesetzt"
    finally:
        if fd >= 0:
            os.close(fd)
        if tmp:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass


def accept(dirs: list[str]) -> int:
    path = config_path()
    dirs = [os.path.realpath(d) for d in dirs]
    try:
        lock = open(lock_path(), "a")
    except OSError:
        lock = None
    try:
        if lock is not None:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        for attempt in range(ATTEMPTS):
            result = accept_once(path, dirs)
            if result == "gesetzt":
                print(f"claude_trust: Vertrauensdialog bestätigt für {', '.join(dirs)}", file=sys.stderr)
                return 0
            if result != "geändert":
                return 0
            time.sleep(0.2 * (attempt + 1))
        warn(f"{path} ändert sich laufend, Vertrauensdialog nicht gesetzt (nächster Start versucht es wieder)")
        return 0
    finally:
        if lock is not None:
            lock.close()


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] != "accept":
        print("Aufruf: claude_trust.py accept <ordner> [...]", file=sys.stderr)
        return 2
    return accept(argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
