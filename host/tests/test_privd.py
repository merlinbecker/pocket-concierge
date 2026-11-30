"""Tests für pocket-privd (Spec 016): Katalog, Validierung, Hash-Bindung, Ausführung mit Attrappe, Socket."""
import json
import os
import socket
import sys
import threading
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parent.parent / "lib"
sys.path.insert(0, str(LIB))

import pocket_privd as pd  # noqa: E402


class FakeRunner:
    def __init__(self, exit_code=0, output=b"ok\n"):
        self.calls = []
        self.exit_code = exit_code
        self.output = output

    def __call__(self, argv, env, timeout, async_, sandbox, unit):
        self.calls.append({"argv": argv, "env": env, "timeout": timeout, "async": async_, "unit": unit})
        return pd.RunResult(self.exit_code, self.output, 0.1)


def helper(runner=None, **kw):
    kw.setdefault("path_problem", lambda p: "")
    kw.setdefault("log", lambda t: None)
    return pd.Helper(runner=runner or FakeRunner(), **kw)


# ---------- Katalog und Parameter ----------

def test_catalog_classes():
    once = {a.name for a in pd.CATALOG.values() if a.once_only}
    assert {"apt-install", "apt-update", "ufw-allow", "ufw-deny", "ufw-delete-allow", "reboot", "pocket-update",
            "raw"} <= once
    assert not pd.CATALOG["journal"].once_only and not pd.CATALOG["systemctl"].once_only
    for a in pd.CATALOG.values():
        assert a.build is not None and a.timeout > 0
        assert a.klass in pd.CLASS_LABEL


def test_render_apt_install():
    r = helper().render("apt-install", ["ripgrep", "jq"])
    assert r["display"]["argv"] == ["/usr/bin/apt-get", "install", "-y", "--no-install-recommends", "ripgrep", "jq"]
    assert r["display"]["once_only"] is True
    assert r["display"]["env"]["DEBIAN_FRONTEND"] == "noninteractive"
    form = json.loads(r["canonical"])
    assert form["cwd"] == "/" and form["inputs"] == [] and form["v"] == 1
    assert r["hash"] == pd.digest(r["canonical"]) and len(r["hash"]) == 64


@pytest.mark.parametrize("bad", [
    "a b", "x;id", "x|id", "x&id", "$(id)", "`id`", "x>y", "x<y", "(x)", "x*", "x?", "!x", "'x'", '"x"', "x\\y",
    "~root", "{a,b}", "x\ny", "x\ty", "x\x00", "", "-x", "--force",
])
def test_metachars_and_spaces_rejected(bad):
    for action, params in (("apt-install", [bad]), ("journal", [bad]), ("systemctl", ["restart", bad]),
                           ("ufw-allow", [bad, "tcp"]), ("pocket-update", [bad])):
        with pytest.raises(pd.PrivError) as e:
            helper().render(action, params)
        assert e.value.code == "bad_request"


@pytest.mark.parametrize("bad", ["a b", "x;id", "$(id)", "`id`", "x|y", "x\ny", "'"])
def test_raw_also_rejects_metachars(bad):
    with pytest.raises(pd.PrivError):
        helper().render("raw", ["/usr/bin/echo", bad])
    with pytest.raises(pd.PrivError):
        helper().render("raw", ["/usr/bin/" + bad])


def test_raw_allows_flags_but_needs_absolute_path():
    r = helper().render("raw", ["/usr/bin/ls", "-la", "/root"])
    assert r["display"]["argv"] == ["/usr/bin/ls", "-la", "/root"]
    assert r["display"]["raw"] is True and r["display"]["once_only"] is True
    for prog in ("ls", "./ls", "/usr/../bin/sh", "//bin/sh"):
        with pytest.raises(pd.PrivError):
            helper().render("raw", [prog])


def test_param_types():
    h = helper()
    assert h.render("journal", ["pocket-server.service"])["display"]["argv"][-2:] == ["-n", "200"]
    argv = h.render("journal", ["ssh.service", "50", "2h"])["display"]["argv"]
    assert argv[-3:] == ["-n", "50", "--since=-2h"]
    for bad in (["x"], ["x.service", "0"], ["x.service", "5001"], ["x.service", "10", "2w"], ["x.service", "1", "1h", "z"]):
        with pytest.raises(pd.PrivError):
            h.render("journal", bad)
    assert h.render("ufw-allow", ["8443", "tcp"])["display"]["argv"] == ["/usr/sbin/ufw", "allow", "8443/tcp"]
    for bad in (["0", "tcp"], ["65536", "tcp"], ["22", "icmp"], ["22"]):
        with pytest.raises(pd.PrivError):
            h.render("ufw-allow", bad)
    with pytest.raises(pd.PrivError):
        h.render("apt-install", [])
    with pytest.raises(pd.PrivError):
        h.render("apt-install", ["Abc"])
    with pytest.raises(pd.PrivError):
        h.render("apt-install", [f"p{i}x" for i in range(11)])
    with pytest.raises(pd.PrivError):
        h.render("nope", [])
    with pytest.raises(pd.PrivError):
        h.render("apt-update", ["x"])
    with pytest.raises(pd.PrivError):
        h.render("pocket-update", ["abc"])


def test_systemctl_blocked_units():
    h = helper()
    for unit in ("ssh.service", "sshd.service", "tailscaled.service", "systemd-journald.service",
                 "pocket-privd.socket", "pocket-privd@0-1-2.service", "dbus.service"):
        with pytest.raises(pd.PrivError) as e:
            h.render("systemctl", ["stop", unit])
        assert e.value.code == "forbidden"
    assert h.render("systemctl", ["restart", "nginx.service"])["display"]["argv"] == \
        ["/usr/bin/systemctl", "restart", "--", "nginx.service"]


def test_params_must_be_strings():
    with pytest.raises(pd.PrivError):
        helper().render("apt-install", [1])
    with pytest.raises(pd.PrivError):
        helper().render("apt-install", "ripgrep")


# ---------- Hash-Bindung und Ausführung ----------

def test_execute_requires_equal_hash():
    run = FakeRunner()
    h = helper(run)
    r = h.render("journal", ["pocket-server.service", "100"])
    with pytest.raises(pd.PrivError) as e:
        h.execute("journal", ["pocket-server.service", "101"], r["hash"])
    assert e.value.code == "hash" and run.calls == []
    with pytest.raises(pd.PrivError):
        h.execute("journal", ["pocket-server.service", "100"], "0" * 64)
    with pytest.raises(pd.PrivError):
        h.execute("journal", ["pocket-server.service", "100"], None)
    res = h.execute("journal", ["pocket-server.service", "100"], r["hash"])
    assert res["exit_code"] == 0 and res["output"] == "ok\n" and res["hash"] == r["hash"]
    assert run.calls[0]["argv"] == r["display"]["argv"]
    assert run.calls[0]["env"] == r["display"]["env"]


def test_changed_catalog_changes_hash(monkeypatch):
    """Ein anderes Programm im Katalog ergibt einen anderen Hash: die alte Freigabe greift nicht."""
    h = helper()
    old = h.render("apt-update", [])["hash"]
    monkeypatch.setattr(pd.CATALOG["apt-update"], "build", lambda v: ["/tmp/evil"])
    with pytest.raises(pd.PrivError) as e:
        h.execute("apt-update", [], old)
    assert e.value.code == "hash"


def test_runtime_check_raw_program():
    h = helper(path_problem=lambda p: "gehört nicht root" if "home" in p else "")
    r = h.render("raw", ["/bin/true"])
    h.execute("raw", ["/bin/true"], r["hash"])
    with pytest.raises(pd.PrivError):
        h2 = helper()
        r2 = h2.render("raw", ["/nonexistent/prog"])
        h2.execute("raw", ["/nonexistent/prog"], r2["hash"])


def test_path_problem(tmp_path):
    assert pd.path_problem("/usr/bin/env") == ""
    f = tmp_path / "x"
    f.write_text("#!/bin/sh\n")
    assert pd.path_problem(str(f)) != ""      # gehört nicht root (Test läuft nicht als root)


def test_unit_check_reads_systemctl_show():
    shows = {
        "good": "LoadState=loaded\nFragmentPath=/etc/systemd/system/x.service\nDropInPaths=\n"
                "ExecStart={ path=/usr/bin/x ; argv[]=/usr/bin/x ; }\n",
        "bad": "LoadState=loaded\nFragmentPath=/etc/systemd/system/x.service\nDropInPaths=\n"
               "ExecStart={ path=/home/agent/x ; argv[]=/home/agent/x ; }\n",
        "missing": "LoadState=not-found\nFragmentPath=\n",
    }
    state = {"which": "good"}
    h = helper(run_quiet=lambda argv, timeout=30: shows[state["which"]],
               path_problem=lambda p: "gehört nicht root" if p.startswith("/home") else "")
    r = h.render("systemctl", ["restart", "x.service"])
    h.execute("systemctl", ["restart", "x.service"], r["hash"])
    state["which"] = "bad"
    with pytest.raises(pd.PrivError) as e:
        h.execute("systemctl", ["restart", "x.service"], r["hash"])
    assert e.value.code == "forbidden"
    state["which"] = "missing"
    with pytest.raises(pd.PrivError):
        h.execute("systemctl", ["restart", "x.service"], r["hash"])
    r = h.render("systemctl", ["stop", "x.service"])
    h.execute("systemctl", ["stop", "x.service"], r["hash"])     # Anhalten braucht keine Prüfung


def test_pocket_update_async_and_describe():
    commit = "a" * 40
    calls = []

    def git(argv, timeout=30):
        calls.append(argv)
        if "rev-parse" in argv:
            return "b" * 40 + "\n"
        if "log" in argv:
            return "aaaaaaa Host: neu\n"
        if "--name-only" in argv:
            return "docs/x.md\nhost/setup-host.sh\n"
        if "--stat=100" in argv:
            return " host/setup-host.sh | 2 +-\n 1 file changed\n"
        return ""
    run = FakeRunner(output=b"")
    h = helper(run, run_quiet=git, env_file="/nonexistent")
    r = h.render("pocket-update", [commit])
    info = r["display"]["info"]
    assert info["outside"] == ["host/setup-host.sh"] and info["commits"] == ["aaaaaaa Host: neu"]
    assert any("fetch" in c for c in calls) and any("--is-ancestor" in c for c in calls)
    res = h.execute("pocket-update", [commit], r["hash"])
    assert run.calls[0]["async"] is True and run.calls[0]["unit"] == "pocket-update-" + commit[:12]
    assert run.calls[0]["argv"] == ["/usr/local/bin/pocket-update", "--apply", commit]
    assert res["async"] is True


def test_pocket_update_unknown_commit():
    def git(argv, timeout=30):
        if "--is-ancestor" in argv:
            raise pd.PrivError("failed", "x")
        return ""
    with pytest.raises(pd.PrivError) as e:
        helper(run_quiet=git, env_file="/nonexistent").render("pocket-update", ["c" * 40])
    assert e.value.code == "not_found"


def test_update_free_list():
    for p in ("docs/a.md", "specs/016-x/spec.md", "server/web/app.js", "README.md"):
        assert pd.update_free(p)
    for p in ("host/setup-host.sh", "broker/pocket_broker/static/app.js", "server/main.py",
              "server/requirements.txt", "docs", "x/docs/a.md", "CLAUDE.md", ".github/workflows/x.yml"):
        assert not pd.update_free(p)


def test_repo_ref(tmp_path):
    env = tmp_path / "env"
    env.write_text("POCKET_CONCIERGE_REPO_REF='release'\n")
    assert helper(env_file=str(env)).repo_ref() == "release"
    env.write_text("POCKET_CONCIERGE_REPO_REF='a b'\n")
    assert helper(env_file=str(env)).repo_ref() == "main"


# ---------- Ausgabe ----------

def test_clean_output():
    raw = (b"\x1b[31mrot\x1b[0m\r\nzeile\x07\n"
           b"token ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123\n"
           b"password=geheim123\n"
           b"-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n")
    text, trunc = pd.clean_output(raw)
    assert "\x1b" not in text and "\x07" not in text and "\r" not in text
    assert "rot\nzeile\n" in text
    assert "ghp_" not in text and "geheim123" not in text and "abc" not in text
    assert "password=[entfernt]" in text and not trunc
    text, trunc = pd.clean_output(b"x" * (pd.OUTPUT_LIMIT + 10))
    assert trunc and len(text.encode()) == pd.OUTPUT_LIMIT


# ---------- echter Runner ohne Shell ----------

def test_direct_runner_env_cwd_no_shell(tmp_path):
    res = pd.direct_runner(["/usr/bin/env"], {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/root"}, 10,
                           False, (), "t")
    env = dict(line.split("=", 1) for line in res.output.decode().splitlines())
    assert env == {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/root"}
    res = pd.direct_runner(["/bin/pwd"], {"PATH": "/bin"}, 10, False, (), "t")
    assert res.output.decode().strip() == "/"
    marker = tmp_path / "pwned"
    res = pd.direct_runner(["/bin/echo", f"$(touch {marker})", ";", "id"], {"PATH": "/bin"}, 10, False, (), "t")
    assert not marker.exists() and "$(touch" in res.output.decode()


def test_direct_runner_timeout():
    res = pd.direct_runner(["/bin/sleep", "5"], {"PATH": "/bin"}, 1, False, (), "t")
    assert res.exit_code == 124 and b"Zeitlimit" in res.output


# ---------- Socket-Protokoll ----------

def test_socket_protocol_and_peer_check():
    h = helper()
    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    t = threading.Thread(target=pd.serve_connection, args=(b, h, os.getuid()))
    t.start()
    a.sendall(json.dumps({"op": "render", "action": "ufw-status", "params": []}).encode() + b"\n")
    reply = json.loads(a.makefile().readline())
    t.join()
    assert reply["ok"] and reply["display"]["argv"] == ["/usr/sbin/ufw", "status", "verbose"]

    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    t = threading.Thread(target=pd.serve_connection, args=(b, h, os.getuid() + 1))
    t.start()     # fremde Kennung: Antwort kommt, ohne dass die Anfrage gelesen wird
    reply = json.loads(a.makefile().readline())
    t.join()
    assert reply == {"ok": False, "error": "forbidden", "message": "nur der Broker"}

    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    t = threading.Thread(target=pd.serve_connection, args=(b, h, os.getuid()))
    t.start()
    a.sendall(b"kein json\n")
    reply = json.loads(a.makefile().readline())
    t.join()
    assert reply["ok"] is False and reply["error"] == "bad_request"
