"""Identität am Loopback-Gateway per sock_diag (Spec 022, research.md Abschnitt 12)."""
import os
import socket
from pathlib import Path

import pytest

from pocket_broker.github import peer_tcp


def _own_cgroup() -> str | None:
    try:
        for line in Path("/proc/self/cgroup").read_text().splitlines():
            if line.startswith("0::"):
                return line[3:]
    except OSError:
        pass
    return None


def test_index_maps_inode_to_path(tmp_path):
    (tmp_path / "system.slice" / "pocket-role@bauen.service").mkdir(parents=True)
    idx = peer_tcp.CgroupIndex(tmp_path)
    ino = os.stat(tmp_path / "system.slice" / "pocket-role@bauen.service").st_ino
    assert idx.path(ino) == "/system.slice/pocket-role@bauen.service"
    assert idx.path(1) is None


def test_non_loopback_is_unknown():
    class S:
        def getpeername(self):
            return ("10.0.0.2", 5000)

        def getsockname(self):
            return ("127.0.0.1", 7380)
    assert peer_tcp.from_tcp(S()).identity == "unbekannt"


def test_real_sock_diag_finds_own_cgroup():
    own = _own_cgroup()
    if not own or not Path("/sys/fs/cgroup/cgroup.controllers").exists():
        pytest.skip("kein cgroup v2")
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    cli = socket.create_connection(srv.getsockname())
    conn, addr = srv.accept()
    try:
        try:
            found = peer_tcp.lookup(addr, srv.getsockname())
        except OSError:
            pytest.skip("Netlink sock_diag nicht verfügbar")
        assert found is not None
        uid, cgid = found
        assert uid == os.getuid()
        assert os.stat("/sys/fs/cgroup" + own).st_ino == cgid
        peer = peer_tcp.from_tcp(conn)
        assert peer.uid == os.getuid()
        assert not peer.identity.startswith("unbekannt")
    finally:
        cli.close()
        conn.close()
        srv.close()
