"""Tests für pocket-drived und pocket-drive (Spec 057) mit gefälschtem rclone, ohne Netz und ohne Google.

Geprüft: Rollenprüfung, Pfadprüfung, Größenlimit, ls und get über den echten Socket, fehlender oder
unvollständiger Zugang, Umgebung für rclone (Scope, Ordner, keine Konfigurationsdatei), Abbruch, Zeitlimit,
abgelaufenes Token, Ziel nur im Home und ohne --force nichts überschreiben.
"""
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parent.parent / "lib"
sys.path.insert(0, str(LIB))

import pocket_drive as client  # noqa: E402
import pocket_drived as pd  # noqa: E402

TOKEN = '{"access_token":"ya29.geheim-access","token_type":"Bearer","refresh_token":"1//geheim-refresh","expiry":"2026-12-05T20:00:00Z"}'
FOLDER = "1AbCdEfGhIjKlMnOpQrStUvWxYz012345"

FAKE_RCLONE = r'''#!/usr/bin/env python3
# Attrappe für rclone: lsjson [--stat], cat; Ordner aus FAKE_DRIVE_ROOT, Verhalten aus FAKE_MODE
import json, os, sys, time
args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"argv": args, "env": {k: v for k, v in os.environ.items()
                                             if k.startswith(("RCLONE_", "HOME", "TMPDIR"))}}) + "\n")
mode = os.environ.get("FAKE_MODE", "")
if mode == "invalid_grant":
    sys.stderr.write('Failed to create file system: couldn\'t fetch token: oauth2: "invalid_grant" "Token has been expired or revoked." token=1//geheim-refresh\n')
    sys.exit(1)
skip = {"--config", "--low-level-retries", "--contimeout", "--timeout"}
rest, i = [], 0
while i < len(args):
    if args[i] in skip:
        i += 2
        continue
    if args[i].startswith("--ask-password"):
        i += 1
        continue
    rest.append(args[i]); i += 1
cmd = rest[0]
target = [a for a in rest if a.startswith("drive:")][0][len("drive:"):]
path = os.path.join(os.environ["FAKE_DRIVE_ROOT"], target)
def info(p, name):
    return {"Path": name, "Name": name, "Size": -1 if os.path.isdir(p) else os.path.getsize(p),
            "ModTime": "2026-12-05T10:00:00.000Z", "IsDir": os.path.isdir(p)}
if not os.path.exists(path):
    sys.stderr.write("2026/12/05 10:00:00 ERROR : : error listing: directory not found\n")
    sys.exit(3)
if cmd == "lsjson":
    if "--stat" in rest:
        print(json.dumps(info(path, os.path.basename(path))))
    elif os.path.isdir(path):
        print(json.dumps([info(os.path.join(path, n), n) for n in sorted(os.listdir(path))]))
    else:
        print(json.dumps([info(path, os.path.basename(path))]))
    sys.exit(0)
if cmd == "cat":
    data = open(path, "rb").read()
    out = sys.stdout.buffer
    if mode == "die_mid":
        out.write(data[: len(data) // 2]); out.flush()
        sys.stderr.write("ERROR : connection reset\n")
        sys.exit(1)
    if mode == "slow":
        out.write(data[:10]); out.flush()
        time.sleep(30)
    if mode == "grow":
        data = data + b"mehr"
    out.write(data)
    sys.exit(0)
sys.exit(2)
'''


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = tmp_path / "rclone"
    fake.write_text(FAKE_RCLONE)
    fake.chmod(0o755)
    root = tmp_path / "drive"
    (root / "Scans").mkdir(parents=True)
    (root / "Scans" / "gross.pdf").write_bytes(os.urandom(300_000))
    (root / "klein.pdf").write_bytes(b"%PDF-1.7 hallo")
    run = tmp_path / "run"
    (run / "cache").mkdir(parents=True)
    cred = tmp_path / "cred" / "drive"
    cred.parent.mkdir()
    cred.write_text(f"# Vom Rechte-Broker geliefert\nROOT_FOLDER_ID={FOLDER}\nTOKEN={TOKEN}\n")
    home = tmp_path / "home"
    home.mkdir()
    log = tmp_path / "rclone.log"
    cfg = pd.Config(socket=str(run / "drive.sock"), run_dir=str(run), credential=str(cred), rclone=str(fake),
                    roles=None, max_bytes=1024 * 1024, timeout=20,
                    extra_env={"FAKE_DRIVE_ROOT": str(root), "FAKE_LOG": str(log)})
    lines = []
    drive = pd.Drive(cfg, log=lines.append)
    who = {"id": "rolle:wissen"}
    server = pd.Server(drive, identify_fn=lambda conn: who["id"])
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    ns = type("Env", (), {})()
    ns.cfg, ns.drive, ns.who, ns.home, ns.cred, ns.log, ns.lines, ns.root = cfg, drive, who, home, cred, log, lines, root
    ns.sock = cfg.socket
    yield ns
    server.shutdown()
    server.server_close()


def rclone_calls(ns):
    if not ns.log.exists():
        return []
    return [json.loads(x) for x in ns.log.read_text().splitlines()]


def get(ns, path, target=None, force=False):
    return client.cmd_get(path, str(target) if target else str(ns.home), force, sock_path=ns.sock,
                          home=os.path.realpath(ns.home))


# ---------- Pfade ----------

@pytest.mark.parametrize("raw,norm", [("", ""), ("/", ""), ("Scans//gross.pdf", "Scans/gross.pdf"),
                                      ("/Scans/", "Scans"), ("Ä b/c.pdf", "Ä b/c.pdf")])
def test_norm_path_ok(raw, norm):
    assert pd.norm_path(raw) == norm


@pytest.mark.parametrize("bad", ["..", "../x", "a/../../b", "a/./b", "x\ny", "x\x00", "a" * 1100, 5])
def test_norm_path_rejected(bad):
    with pytest.raises(pd.DriveError) as e:
        pd.norm_path(bad)
    assert e.value.code == "bad_request"


# ---------- Rollen ----------

def test_allowed_roles():
    alle = pd.Config(roles=None)
    nur = pd.Config(roles=["wissen"])
    assert pd.allowed(alle, "rolle:bauen", "get")
    assert pd.allowed(nur, "rolle:wissen", "get") and not pd.allowed(nur, "rolle:bauen", "get")
    assert pd.allowed(alle, "admin", "ls") and not pd.allowed(alle, "admin", "get")
    assert not pd.allowed(alle, "nutzer:1000", "ls") and not pd.allowed(alle, "dienst:pocket-server", "get")
    assert pd.allowed(alle, "nutzer:1000", "status") and not pd.allowed(alle, "unbekannt:1000", "status")


def test_config_from_env():
    c = pd.Config.from_env({"POCKET_CONCIERGE_DRIVE_ROLES": "wissen, bauen BÖSE", "POCKET_CONCIERGE_DRIVE_MAX_MB": "50",
                            "POCKET_CONCIERGE_DRIVE_TIMEOUT": "x"})
    assert c.roles == ["wissen", "bauen"] and c.max_bytes == 50 * 1024 * 1024 and c.timeout == 600
    assert pd.Config.from_env({"POCKET_CONCIERGE_DRIVE_ROLES": "alle"}).roles is None
    assert pd.Config.from_env({}).roles is None and pd.Config.from_env({}).max_bytes == 200 * 1024 * 1024


def test_identity_from_cgroup():
    assert pd.identity_from_cgroup("0::/system.slice/pocket-role@wissen.service\n", 1000) == "rolle:wissen"
    assert pd.identity_from_cgroup("0::/system.slice/pocket-server.service\n", 1000) == "dienst:pocket-server"
    assert pd.identity_from_cgroup("0::/user.slice/user-1000.slice/session-3.scope\n", 0) == "admin"
    assert pd.identity_from_cgroup("0::/user.slice/user-1000.slice/pocket-role@wissen.service\n", 1000) == "nutzer:1000"


def test_forbidden_role(env):
    env.cfg.roles = ["wissen"]
    env.who["id"] = "rolle:bauen"
    with pytest.raises(client.Failure) as e:
        client.cmd_ls("", False, sock_path=env.sock)
    assert e.value.code == 77
    with pytest.raises(client.Failure) as e:
        get(env, "klein.pdf")
    assert e.value.code == 77 and not rclone_calls(env)


def test_admin_only_ls(env):
    env.who["id"] = "admin"
    assert "klein.pdf" in client.cmd_ls("", False, sock_path=env.sock)
    with pytest.raises(client.Failure) as e:
        get(env, "klein.pdf")
    assert e.value.code == 77


# ---------- ls und get ----------

def test_ls(env):
    out = client.cmd_ls("", False, sock_path=env.sock)
    assert out.splitlines()[0].endswith("Scans/") and "klein.pdf" in out
    entries = json.loads(client.cmd_ls("Scans", True, sock_path=env.sock))
    assert entries == [{"name": "gross.pdf", "dir": False, "size": 300_000, "mtime": "2026-12-05T10:00:00"}]
    assert any("ls rolle:wissen pfad=Scans" in x for x in env.lines)


def test_rclone_env_and_argv(env):
    client.cmd_ls("", False, sock_path=env.sock)
    call = rclone_calls(env)[-1]
    e = call["env"]
    assert e["RCLONE_CONFIG_DRIVE_TYPE"] == "drive" and e["RCLONE_CONFIG_DRIVE_SCOPE"] == "drive.readonly"
    assert e["RCLONE_CONFIG_DRIVE_ROOT_FOLDER_ID"] == FOLDER and e["RCLONE_CONFIG_DRIVE_TOKEN"] == TOKEN
    assert e["RCLONE_CONFIG_DRIVE_SKIP_GDOCS"] == "true" and "RCLONE_CONFIG_DRIVE_CLIENT_ID" not in e
    assert e["HOME"] == env.cfg.run_dir and e["RCLONE_CACHE_DIR"].startswith(env.cfg.run_dir)
    assert call["argv"][:2] == ["--config", ""]   # keine Konfigurationsdatei, Token nur im Speicher
    assert call["argv"][-1] == "drive:"


def test_client_id_passed(env):
    env.cred.write_text(env.cred.read_text() + "CLIENT_ID=123-abc.apps.googleusercontent.com\nCLIENT_SECRET=GOCSPX-xyz12\n")
    client.cmd_ls("", False, sock_path=env.sock)
    e = rclone_calls(env)[-1]["env"]
    assert e["RCLONE_CONFIG_DRIVE_CLIENT_ID"] == "123-abc.apps.googleusercontent.com"
    assert e["RCLONE_CONFIG_DRIVE_CLIENT_SECRET"] == "GOCSPX-xyz12"


def test_get_file(env):
    msg = get(env, "Scans/gross.pdf")
    dest = env.home / "gross.pdf"
    assert dest.read_bytes() == (env.root / "Scans" / "gross.pdf").read_bytes()
    assert "300000 Bytes" in msg
    assert not [p for p in os.listdir(env.home) if p.startswith(".")]
    assert any("abholung rolle:wissen pfad=Scans/gross.pdf bytes=300000 ergebnis=ok" in x for x in env.lines)
    st = env.drive.status()
    assert st["last_fetch"]["bytes"] == 300000 and st["last_fetch"]["identity"] == "rolle:wissen"
    saved = json.loads(env.cfg.status_file.read_text())
    assert saved["credential"] == "ausgeliefert" and "pfad" not in json.dumps(saved)


def test_get_to_named_target_and_no_overwrite(env):
    sub = env.home / "eingang"
    sub.mkdir()
    get(env, "klein.pdf", sub / "rechnung.pdf")
    assert (sub / "rechnung.pdf").read_bytes() == b"%PDF-1.7 hallo"
    (sub / "rechnung.pdf").write_bytes(b"alt")
    n = len(rclone_calls(env))
    with pytest.raises(client.Failure) as e:
        get(env, "klein.pdf", sub / "rechnung.pdf")
    assert "--force" in e.value.message and (sub / "rechnung.pdf").read_bytes() == b"alt"
    assert len(rclone_calls(env)) == n        # gar nicht erst geholt
    get(env, "klein.pdf", sub / "rechnung.pdf", force=True)
    assert (sub / "rechnung.pdf").read_bytes() == b"%PDF-1.7 hallo"


def test_target_outside_home(env, tmp_path):
    with pytest.raises(client.Failure) as e:
        get(env, "klein.pdf", tmp_path)
    assert e.value.code == 2 and "Home" in e.value.message
    (env.home / "link").symlink_to(tmp_path)
    with pytest.raises(client.Failure):
        get(env, "klein.pdf", env.home / "link" / "x.pdf")


def test_get_too_large(env):
    env.cfg.max_bytes = 100_000
    with pytest.raises(client.Failure) as e:
        get(env, "Scans/gross.pdf")
    assert e.value.code == 1 and "zu groß" in e.value.message
    assert not any(c["argv"][-2:-1] == ["cat"] or "cat" in c["argv"] for c in rclone_calls(env))
    assert not (env.home / "gross.pdf").exists()
    assert env.drive.last_error["error"] == "too_large"


def test_get_directory_and_missing(env):
    with pytest.raises(client.Failure) as e:
        get(env, "Scans")
    assert "Ordner" in e.value.message
    with pytest.raises(client.Failure) as e:
        get(env, "fehlt.pdf")
    assert e.value.code == 1 and "Nicht gefunden" in e.value.message


def test_path_traversal_rejected(env):
    with pytest.raises(client.Failure) as e:
        client.cmd_ls("../geheim", False, sock_path=env.sock)
    assert e.value.code == 2 and not rclone_calls(env)


def test_aborted_transfer_leaves_nothing(env):
    env.cfg.extra_env["FAKE_MODE"] = "die_mid"
    with pytest.raises(client.Failure) as e:
        get(env, "Scans/gross.pdf")
    assert "abgebrochen" in e.value.message
    assert os.listdir(env.home) == []
    assert env.drive.last_error["op"] == "get"


def test_file_grows_during_transfer(env):
    env.cfg.extra_env["FAKE_MODE"] = "grow"
    with pytest.raises(client.Failure):
        get(env, "klein.pdf")
    assert os.listdir(env.home) == []


def test_timeout(env):
    env.cfg.timeout = 2
    env.cfg.extra_env["FAKE_MODE"] = "slow"
    t = time.time()
    with pytest.raises(client.Failure):
        get(env, "klein.pdf")
    assert time.time() - t < 15 and os.listdir(env.home) == []
    assert env.drive.last_error["error"] == "timeout"


def test_invalid_grant_message_without_token(env):
    env.cfg.extra_env["FAKE_MODE"] = "invalid_grant"
    with pytest.raises(client.Failure) as e:
        client.cmd_ls("", False, sock_path=env.sock)
    assert "invalid_grant" in e.value.message and "7 Tagen" in e.value.message
    assert "geheim" not in json.dumps(env.drive.status()) and not any("geheim" in x for x in env.lines)


def test_clean_masks_tokens():
    s = pd.clean('x ya29.abc-def 1//0gXYZ GOCSPX-aa_bb "refresh_token": "r"')
    assert "abc" not in s and "0gXYZ" not in s and "aa_bb" not in s and '"r"' not in s


def test_busy(env):
    env.drive.slots = threading.BoundedSemaphore(1)
    env.drive.slots.acquire()
    with pytest.raises(client.Failure) as e:
        client.cmd_ls("", False, sock_path=env.sock)
    assert e.value.code == 75


# ---------- Zugang ----------

def test_missing_credential(env):
    env.cred.unlink()
    with pytest.raises(client.Failure) as e:
        client.cmd_ls("", False, sock_path=env.sock)
    assert e.value.code == 78 and "nicht ausgeliefert" in e.value.message and "anleitung-drive" in e.value.message
    assert env.drive.status()["credential"] == "fehlt" and not rclone_calls(env)
    assert "Zugang: fehlt" in client.cmd_status(sock_path=env.sock)


@pytest.mark.parametrize("text,word", [
    (f"TOKEN={TOKEN}\n", "ROOT_FOLDER_ID"),
    (f"ROOT_FOLDER_ID={FOLDER}\nTOKEN=kein-json\n", "TOKEN"),
    (f"ROOT_FOLDER_ID={FOLDER}\nTOKEN={{\"access_token\":\"a\"}}\n", "refresh_token"),
    (f"ROOT_FOLDER_ID={FOLDER}\nTOKEN={TOKEN}\nCLIENT_ID=123-abc.apps.googleusercontent.com\n", "CLIENT_SECRET"),
])
def test_incomplete_credential(env, text, word):
    env.cred.write_text(text)
    with pytest.raises(client.Failure) as e:
        client.cmd_ls("", False, sock_path=env.sock)
    assert e.value.code == 78 and word in e.value.message
    assert env.drive.status()["credential"] == "unvollständig"


def test_status(env):
    out = client.cmd_status(sock_path=env.sock)
    assert "Zugang: ausgeliefert" in out and "Rollen: alle" in out and "bis 1 MB" in out


def test_unreachable(tmp_path):
    with pytest.raises(client.Failure) as e:
        client.cmd_ls("", False, sock_path=str(tmp_path / "nix.sock"))
    assert e.value.code == 69


def test_bad_request_raw(env):
    s = socket.socket(socket.AF_UNIX)
    s.connect(env.sock)
    s.sendall(b'{"op":"rm","path":"x"}\n')
    reply = json.loads(s.makefile().readline())
    s.close()
    assert reply == {"ok": False, "error": "bad_request", "message": "op: ls, get oder status"}


def test_socket_mode(env):
    assert oct(os.stat(env.sock).st_mode & 0o777) == "0o666"


def test_cli_main_usage():
    assert client.main(["kaputt"]) == 2
