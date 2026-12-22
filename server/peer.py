"""Wer ruft an? Erkennung am Unix-Socket per SO_PEERCRED und cgroup (Spec 065: nur die Frontdoor am Socket für sie).

Kopie aus dem Kartenverteiler (Spec 023, research.md Abschnitt 5), gleich in Broker, Queue und pocket-server;
Zusammenführen später (Architektur-Review 2026-12, Abschnitt 2.2).

- Prozesse einer Rolle laufen in ``system.slice/pocket-role@<name>.service`` → ``rolle:<name>``
- andere systemd-Dienste → ``dienst:<unit ohne .service>``
- root außerhalb eines Dienstes → ``admin`` (nur für ``pocket-broker`` am Terminal: sperren, Einrichtungscode)
- alles andere (Shell per SSH, Nutzer-Sitzungen) → ``nutzer:<uid>``

Angaben des Aufrufers zählen nie. Gegen Wiederverwendung einer PID wird die Startzeit des Prozesses vor
und nach dem Lesen der cgroup verglichen. Grenze: Unter derselben Unix-Kennung kann eine Rolle in eine
andere hineinwirken (Bedrohungsmodell, Stufe C); die Erkennung verhindert Verwechslung, keine Übernahme.
"""
import re
import socket
import struct
from dataclasses import dataclass
from pathlib import Path

ROLE_UNIT = re.compile(r"pocket-role@([a-z][a-z0-9-]{0,30})\.service")
SERVICE_UNIT = re.compile(r"([a-zA-Z0-9][a-zA-Z0-9_.@-]{0,80})\.service")
PROC = Path("/proc")


@dataclass(frozen=True)
class Peer:
    identity: str
    uid: int
    pid: int


def peercred(sock: socket.socket) -> tuple[int, int, int]:
    """(pid, uid, gid) der Gegenseite."""
    raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return struct.unpack("3i", raw)


def _start_time(pid: int, proc: Path) -> str:
    text = (proc / str(pid) / "stat").read_text()
    # Feld 22 nach dem Programmnamen in Klammern (der Leerzeichen enthalten kann)
    return text.rsplit(")", 1)[1].split()[19]


def identity_from_cgroup(text: str, uid: int) -> str:
    """Identität aus dem Inhalt von /proc/<pid>/cgroup (cgroup v2: ``0::/pfad``)."""
    path = ""
    for line in text.splitlines():
        if line.startswith("0::"):
            path = line[3:]
            break
    else:
        path = text.splitlines()[-1].split(":", 2)[-1] if text.strip() else ""
    parts = [p for p in path.split("/") if p]
    # Nur Dienste des Systemmanagers: Eine Nutzer-Unit gleichen Namens (user.slice/…) ist keine Rolle.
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


def identify(pid: int, uid: int, proc: Path = PROC) -> str:
    try:
        before = _start_time(pid, proc)
        text = (proc / str(pid) / "cgroup").read_text()
        after = _start_time(pid, proc)
    except (OSError, IndexError):
        return f"unbekannt:{uid}"
    if before != after:
        return f"unbekannt:{uid}"
    return identity_from_cgroup(text, uid)


def from_socket(sock: socket.socket, proc: Path = PROC) -> Peer:
    pid, uid, _gid = peercred(sock)
    return Peer(identify(pid, uid, proc), uid, pid)
