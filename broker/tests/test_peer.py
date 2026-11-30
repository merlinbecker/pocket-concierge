"""Rollen-Erkennung: cgroup → Identität, gefälschtes /proc, PID-Wiederverwendung, echter Socket."""
import os
import socket

import pytest

from pocket_broker import peer

STAT = "123 (python3 (x)) S 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 {start} 20\n"


@pytest.mark.parametrize("cgroup,uid,expected", [
    ("0::/system.slice/system-pocket\\x2drole.slice/pocket-role@bauen.service\n", 1000, "rolle:bauen"),
    ("0::/system.slice/system-pocket\\x2drole.slice/pocket-role@wissen.service/tmux-spawn-1.scope\n", 1000,
     "rolle:wissen"),
    ("0::/system.slice/pocket-server.service\n", 1000, "dienst:pocket-server"),
    ("0::/system.slice/pocket-broker-spool.service\n", 0, "dienst:pocket-broker-spool"),
    ("0::/user.slice/user-1000.slice/session-3.scope\n", 1000, "nutzer:1000"),
    ("0::/user.slice/user-0.slice/session-4.scope\n", 0, "admin"),
    ("0::/user.slice/user-1000.slice/user@1000.service/app.slice/pocket-role@bauen.service\n", 1000, "nutzer:1000"),   # Nutzer-Unit gleichen Namens ist keine Rolle (Spec 016)
    ("0::/system.slice/pocket-role@Böse.service\n", 1000, "nutzer:1000"),
])
def test_identity_from_cgroup(cgroup, uid, expected):
    assert peer.identity_from_cgroup(cgroup, uid) == expected


def fake_proc(tmp_path, pid, cgroup, starts):
    d = tmp_path / str(pid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "cgroup").write_text(cgroup)
    (d / "stat").write_text(STAT.format(start=starts[0]))
    return d


def test_identify_with_fake_proc(tmp_path):
    fake_proc(tmp_path, 4242, "0::/system.slice/pocket-role@bauen.service\n", ["777"])
    assert peer.identify(4242, 1000, proc=tmp_path) == "rolle:bauen"
    assert peer.identify(9999, 1000, proc=tmp_path) == "unbekannt:1000"


def test_pid_reuse_detected(tmp_path, monkeypatch):
    fake_proc(tmp_path, 5, "0::/system.slice/pocket-role@bauen.service\n", ["1"])
    starts = iter(["1", "2"])
    monkeypatch.setattr(peer, "_start_time", lambda pid, proc: next(starts))
    assert peer.identify(5, 1000, proc=tmp_path) == "unbekannt:1000"


def test_peercred_on_real_socket():
    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        pid, uid, _gid = peer.peercred(a)
        assert pid == os.getpid() and uid == os.getuid()
        p = peer.from_socket(a)
        assert p.uid == os.getuid() and p.pid == os.getpid() and ":" in p.identity or p.identity == "admin"
    finally:
        a.close()
        b.close()
