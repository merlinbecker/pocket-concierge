"""Identität für Verbindungen über Loopback-TCP (Git-Gateway) per ``sock_diag`` (research.md, Abschnitte 3 und 12).

``git`` kennt für HTTP keinen Unix-Socket, also gibt es kein ``SO_PEERCRED``. Stattdessen fragt der Broker den
Kernel (Netlink ``NETLINK_SOCK_DIAG``, ``inet_diag``) nach dem Socket des Clients mit genau diesem 4-Tupel und
liest dessen cgroup-ID (``INET_DIAG_CGROUP_ID``). Die ID ist die Inode des cgroup-Ordners unter
``/sys/fs/cgroup``; daraus wird der Pfad und mit ``peer.identity_from_cgroup`` die Identität.

Die cgroup gehört zum Socket (gesetzt bei dessen Anlage), nicht zu einer Angabe der Rolle. Nur Verbindungen
von ``127.0.0.1`` an ``127.0.0.1`` werden geprüft; alles andere ist ``unbekannt``.
"""
import os
import socket
import struct
import threading
from pathlib import Path

from ..peer import Peer, identity_from_cgroup

NETLINK_SOCK_DIAG = 4
SOCK_DIAG_BY_FAMILY = 20
NLM_F_REQUEST = 1
NLMSG_ERROR = 2
INET_DIAG_CGROUP_ID = 21
NOCOOKIE = 0xFFFFFFFF
CGROUP_ROOT = Path("/sys/fs/cgroup")


class CgroupIndex:
    """cgroup-ID (Inode) → Pfad relativ zur Wurzel, mit Zwischenspeicher; bei Fehlschlag einmal neu einlesen."""

    def __init__(self, root: Path = CGROUP_ROOT):
        self.root = Path(root)
        self.cache: dict[int, str] = {}
        self.lock = threading.Lock()

    def _scan(self) -> None:
        found: dict[int, str] = {}
        for dirpath, dirnames, _files in os.walk(self.root):
            try:
                ino = os.stat(dirpath).st_ino
            except OSError:
                continue
            rel = "/" + os.path.relpath(dirpath, self.root)
            found[ino] = "/" if rel == "/." else rel
            # nur Ordner, keine Symlinks; tiefe Bäume von Containern sind hier nicht zu erwarten
            dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        self.cache = found

    def path(self, cgroup_id: int) -> str | None:
        with self.lock:
            if cgroup_id not in self.cache:
                self._scan()
            return self.cache.get(cgroup_id)


def _sockid(sport: int, dport: int, src: str, dst: str) -> bytes:
    return (struct.pack("!HH", sport, dport) + socket.inet_aton(src) + b"\0" * 12 + socket.inet_aton(dst)
            + b"\0" * 12 + struct.pack("=I", 0) + struct.pack("=II", NOCOOKIE, NOCOOKIE))


def lookup(client: tuple[str, int], server: tuple[str, int]) -> tuple[int, int] | None:
    """(uid, cgroup_id) des TCP-Sockets mit Quelle ``client`` und Ziel ``server`` oder None."""
    req = struct.pack("=BBBBI", socket.AF_INET, socket.IPPROTO_TCP, 0, 0, 0xFFFFFFFF)
    req += _sockid(client[1], server[1], client[0], server[0])
    msg = struct.pack("=IHHII", 16 + len(req), SOCK_DIAG_BY_FAMILY, NLM_F_REQUEST, 1, 0) + req
    s = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_SOCK_DIAG)
    try:
        s.settimeout(2.0)
        s.sendto(msg, (0, 0))
        data = s.recv(65536)
    finally:
        s.close()
    if len(data) < 16:
        return None
    length, typ = struct.unpack_from("=IH", data)
    if typ == NLMSG_ERROR or typ != SOCK_DIAG_BY_FAMILY or length > len(data):
        return None
    base = 16
    # inet_diag_msg: 4 Bytes, sockid (48), expires, rqueue, wqueue, uid, inode
    sport, dport = struct.unpack_from("!HH", data, base + 4)
    if (sport, dport) != (client[1], server[1]):
        return None
    uid = struct.unpack_from("=I", data, base + 4 + 48 + 12)[0]
    pos = base + 4 + 48 + 20
    while pos + 4 <= length:
        alen, atype = struct.unpack_from("=HH", data, pos)
        if alen < 4:
            break
        if atype == INET_DIAG_CGROUP_ID and alen >= 12:
            return uid, struct.unpack_from("=Q", data, pos + 4)[0]
        pos += (alen + 3) & ~3
    return None


_INDEX = CgroupIndex()


def from_tcp(sock: socket.socket, index: CgroupIndex | None = None) -> Peer:
    """Identität der Gegenseite einer angenommenen Loopback-Verbindung; sonst ``unbekannt``."""
    try:
        client = sock.getpeername()[:2]
        server = sock.getsockname()[:2]
    except OSError:
        return Peer("unbekannt", -1, 0)
    if client[0] != "127.0.0.1" or server[0] != "127.0.0.1":
        return Peer("unbekannt", -1, 0)
    try:
        found = lookup(client, server)
    except OSError:
        return Peer("unbekannt", -1, 0)
    if not found:
        return Peer("unbekannt", -1, 0)
    uid, cgid = found
    path = (index or _INDEX).path(cgid)
    if path is None:
        return Peer(f"unbekannt:{uid}", uid, 0)
    return Peer(identity_from_cgroup("0::" + path, uid), uid, 0)
