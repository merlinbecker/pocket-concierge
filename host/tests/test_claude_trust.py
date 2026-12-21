"""Spec 063: Vertrauensdialog in ~/.claude.json vorab bestätigen (Wettlauf, Symlink, Eigentum).

Eigenes HOME im temporären Ordner, nie die echte Datei.
"""
import importlib.util
import json
import os
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib" / "claude_trust.py"


@pytest.fixture()
def trust(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    spec = importlib.util.spec_from_file_location("claude_trust", LIB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    return mod


def write(path, data, mode=0o600):
    path.write_text(json.dumps(data, indent=2))
    os.chmod(path, mode)


def test_sets_key_and_keeps_rest(trust, tmp_path):
    cfg = tmp_path / ".claude.json"
    role = tmp_path / "roles" / "neue-rolle"
    role.mkdir(parents=True)
    write(cfg, {"a": 1, "projects": {str(role): {"allowedTools": ["x"]}}}, 0o640)
    assert trust.main(["accept", str(role)]) == 0
    data = json.loads(cfg.read_text())
    assert data["projects"][str(role)] == {"allowedTools": ["x"], "hasTrustDialogAccepted": True}
    assert data["a"] == 1
    assert oct(cfg.stat().st_mode & 0o777) == oct(0o640)
    assert not cfg.read_text().endswith("\n")


def test_retries_when_session_writes_meanwhile(trust, tmp_path, monkeypatch):
    cfg = tmp_path / ".claude.json"
    role = tmp_path / "r"
    role.mkdir()
    write(cfg, {"projects": {}})
    real_fsync = os.fsync
    state = {"n": 0}

    def fsync(fd):
        real_fsync(fd)
        if state["n"] == 0:  # eine Sitzung schreibt genau zwischen Lesen und Umbenennen
            state["n"] += 1
            write(cfg, {"projects": {}, "fromSession": True})

    monkeypatch.setattr(trust.os, "fsync", fsync)
    trust.main(["accept", str(role)])
    data = json.loads(cfg.read_text())
    assert data["fromSession"] is True, "Änderung der Sitzung darf nicht verloren gehen"
    assert data["projects"][str(role)]["hasTrustDialogAccepted"] is True
    assert list(tmp_path.glob(".claude.json.pocket-*")) == []


def test_gives_up_when_file_keeps_changing(trust, tmp_path, monkeypatch, capsys):
    cfg = tmp_path / ".claude.json"
    write(cfg, {"projects": {}})
    real_fsync = os.fsync
    counter = {"n": 0}

    def fsync(fd):
        real_fsync(fd)
        counter["n"] += 1
        write(cfg, {"projects": {}, "n": counter["n"]})

    monkeypatch.setattr(trust.os, "fsync", fsync)
    assert trust.main(["accept", str(tmp_path)]) == 0
    assert "hasTrustDialogAccepted" not in cfg.read_text()
    assert "ändert sich laufend" in capsys.readouterr().err
    assert list(tmp_path.glob(".claude.json.pocket-*")) == []


def test_symlink_left_alone(trust, tmp_path, capsys):
    real = tmp_path / "echt.json"
    write(real, {"projects": {}})
    (tmp_path / ".claude.json").symlink_to(real)
    trust.main(["accept", str(tmp_path)])
    assert json.loads(real.read_text()) == {"projects": {}}
    assert (tmp_path / ".claude.json").is_symlink()
    assert "Symlink" in capsys.readouterr().err


@pytest.mark.parametrize("content", ["[]", '{"projects": []}', '{"projects": {"/x": 1}}'])
def test_unexpected_structure_unchanged(trust, tmp_path, content):
    cfg = tmp_path / ".claude.json"
    cfg.write_text(content.replace("/x", str(tmp_path)))
    before = cfg.read_text()
    trust.main(["accept", str(tmp_path)])
    assert cfg.read_text() == before


def test_resolves_symlinked_role_dir(trust, tmp_path):
    cfg = tmp_path / ".claude.json"
    write(cfg, {})
    real = tmp_path / "echt"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    trust.main(["accept", str(tmp_path / "link")])
    assert json.loads(cfg.read_text())["projects"] == {str(real): {"hasTrustDialogAccepted": True}}


def test_claude_config_dir(trust, tmp_path, monkeypatch):
    conf = tmp_path / "conf"
    conf.mkdir()
    write(conf / ".claude.json", {})
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(conf))
    trust.main(["accept", str(tmp_path)])
    assert json.loads((conf / ".claude.json").read_text())["projects"][str(tmp_path)]["hasTrustDialogAccepted"]


def test_usage(trust):
    assert trust.main([]) == 2
