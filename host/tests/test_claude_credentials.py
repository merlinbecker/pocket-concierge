"""Spec 062: root prüft die volle Claude-Anmeldung aus dem Spool und ersetzt ~/.claude/.credentials.json.

Ohne root: Ziel ist die eigene Kennung mit einem Home im temporären Ordner. Werte sind erfunden.
"""
import getpass
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib" / "claude_credentials.py"
REFRESH = "sk-ant-ort01-FAKErefreshFAKErefresh0123456789"
OLD_REFRESH = "sk-ant-ort01-ALTaltALTaltALTalt0123456789"


def creds(refresh=REFRESH, days=30, **kw):
    now_ms = int(time.time() * 1000)
    o = {"accessToken": "sk-ant-oat01-FAKEaccessFAKEaccess0123456789", "refreshToken": refresh,
         "expiresAt": now_ms + 8 * 3600000, "refreshTokenExpiresAt": now_ms + days * 86400000,
         "scopes": ["user:inference", "user:profile"], "subscriptionType": "max",
         "subscriptionTypeSource": "profile", "rateLimitTier": "default_claude_max_5x",
         "accountUuid": "00000000-0000-4000-8000-000000000001", "organizationUuid": None}
    o.update(kw)
    return {"claudeAiOauth": o, "trustedDeviceToken": "FAKEtrustedDEVICEtoken0123456789"}


def run(*args):
    return subprocess.run([sys.executable, "-I", str(LIB), *args], capture_output=True, text=True, timeout=30)


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    return h


def spool(tmp_path, content) -> Path:
    p = tmp_path / "claude-anmeldung-voll"
    p.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())
    return p


def install(tmp_path, home, content):
    return run("install", "--src", str(spool(tmp_path, content)), "--user", getpass.getuser(), "--home", str(home))


def test_install_new_file(tmp_path, home):
    r = install(tmp_path, home, creds())
    assert r.returncode == 0, r.stdout + r.stderr
    target = home / ".claude" / ".credentials.json"
    assert oct(target.stat().st_mode & 0o777) == "0o600"
    data = json.loads(target.read_text())
    assert data["claudeAiOauth"]["refreshToken"] == REFRESH
    assert "Abo max" in r.stdout and REFRESH not in r.stdout + r.stderr
    assert not (home / ".claude" / ".credentials.json.vorher").exists()
    assert [p.name for p in (home / ".claude").iterdir()] == [".credentials.json"]     # keine Reste


def test_replace_keeps_backup_and_other_keys(tmp_path, home):
    target = home / ".claude" / ".credentials.json"
    old = creds(OLD_REFRESH)
    old["mcpOAuth"] = {"dienst": {"accessToken": "x"}}
    target.write_text(json.dumps(old))
    target.chmod(0o600)
    r = install(tmp_path, home, creds())
    assert r.returncode == 0, r.stdout
    data = json.loads(target.read_text())
    assert data["claudeAiOauth"]["refreshToken"] == REFRESH
    assert data["mcpOAuth"] == {"dienst": {"accessToken": "x"}}              # fremde Schlüssel bleiben
    backup = home / ".claude" / ".credentials.json.vorher"
    assert json.loads(backup.read_text())["claudeAiOauth"]["refreshToken"] == OLD_REFRESH
    assert oct(backup.stat().st_mode & 0o777) == "0o600"
    # zweites Mal: genau eine Sicherung, jetzt mit dem vorigen Stand
    r = install(tmp_path, home, creds("sk-ant-ort01-DRITTdrittDRITT0123456789"))
    assert r.returncode == 0
    assert json.loads(backup.read_text())["claudeAiOauth"]["refreshToken"] == REFRESH
    assert sorted(p.name for p in (home / ".claude").iterdir()) == [".credentials.json", ".credentials.json.vorher"]


def test_other_account_warns(tmp_path, home):
    (home / ".claude" / ".credentials.json").write_text(json.dumps(creds(OLD_REFRESH, accountUuid="anderes-konto")))
    r = install(tmp_path, home, creds())
    assert r.returncode == 0 and "WARNUNG: anderes Konto" in r.stdout


@pytest.mark.parametrize("content,msg", [
    (b"{kaputt", "kein JSON"),
    (b"[1, 2]", "kein JSON-Objekt"),
    ({**creds(), "ANTHROPIC_API_KEY": "sk-ant-api03-x"}, "unerwartete Schlüssel"),
    ({"claudeAiOauth": {**creds()["claudeAiOauth"], "neu": 1}}, "unerwartete Felder"),
    (creds(days=-1), "abgelaufen"),
    (creds(days=900), "unplausibel"),
    (creds(scopes=[]), "scopes"),
    (creds(expiresAt=True), "expiresAt"),
    (creds(refreshToken="a\nANTHROPIC_API_KEY=x"), "refreshToken"),
    (b" " * (17 * 1024), "zu groß"),
])
def test_rejects_and_changes_nothing(tmp_path, home, content, msg):
    target = home / ".claude" / ".credentials.json"
    target.write_text(json.dumps(creds(OLD_REFRESH)))
    before = target.read_bytes()
    r = install(tmp_path, home, content)
    assert r.returncode == 2 and msg in r.stdout, r.stdout
    assert target.read_bytes() == before
    assert not (home / ".claude" / ".credentials.json.vorher").exists()
    assert REFRESH not in r.stdout + r.stderr


def test_symlink_at_target_rejected(tmp_path, home):
    elsewhere = tmp_path / "fremd.json"
    elsewhere.write_text("bleibt")
    (home / ".claude" / ".credentials.json").symlink_to(elsewhere)
    r = install(tmp_path, home, creds())
    assert r.returncode == 1 and "Symlink" in r.stdout
    assert elsewhere.read_text() == "bleibt"
    assert (home / ".claude" / ".credentials.json").is_symlink()
    assert sorted(p.name for p in (home / ".claude").iterdir()) == [".credentials.json"]


def test_symlinked_claude_dir_rejected(tmp_path):
    h = tmp_path / "home2"
    h.mkdir()
    real = tmp_path / "anderswo"
    real.mkdir()
    (h / ".claude").symlink_to(real)
    r = install(tmp_path, h, creds())
    assert r.returncode == 1 and "Symlink" in r.stdout
    assert list(real.iterdir()) == []


def test_symlink_as_spool_file_rejected(tmp_path, home):
    real = tmp_path / "echt.json"
    real.write_text(json.dumps(creds()))
    link = tmp_path / "link"
    link.symlink_to(real)
    r = run("install", "--src", str(link), "--user", getpass.getuser(), "--home", str(home))
    assert r.returncode == 2 and "Symlink" in r.stdout
    assert not (home / ".claude" / ".credentials.json").exists()


def test_missing_claude_dir_is_created(tmp_path):
    h = tmp_path / "home3"
    h.mkdir()
    r = install(tmp_path, h, creds())
    assert r.returncode == 0
    assert oct((h / ".claude").stat().st_mode & 0o777) == "0o700"


def test_other_user_without_root_refused(tmp_path, home):
    if os.geteuid() == 0:
        pytest.skip("als root")
    r = run("install", "--src", str(spool(tmp_path, creds())), "--user", "root", "--home", str(home))
    assert r.returncode == 1 and not (home / ".claude" / ".credentials.json").exists()


def test_check_command_prints_no_values(tmp_path):
    r = run("check", str(spool(tmp_path, creds())))
    assert r.returncode == 0 and "in Ordnung" in r.stdout and REFRESH not in r.stdout
    r = run("check", str(spool(tmp_path, b"{}")))
    assert r.returncode == 2
    assert run("quatsch").returncode == 64
