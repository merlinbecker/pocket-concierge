"""Gemeinsame Hilfen: Kartenverteiler mit Testordner, Uhr, Attrappen für Inbox, Broker und pocket-server."""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import os

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "karten"))
sys.path.insert(0, str(ROOT / "server"))

from pocket_karten.config import Config  # noqa: E402
from pocket_karten.core import Verteiler  # noqa: E402

LEGACY_TOKEN = "geraet-test-gemeinsam"
SERVER = "dienst:pocket-server"


class Clock:
    def __init__(self, t=1_764_570_000.0):   # 2025-12-01 06:20 UTC
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, s):
        self.t += s


class Runner:
    """Attrappe für subprocess.run: merkt Aufrufe, Antwort je Befehlsanfang einstellbar."""

    def __init__(self):
        self.calls, self.answers = [], {}

    def __call__(self, cmd, **kw):
        self.calls.append(list(cmd))
        rc, err, body = self.answers.get(cmd[1] if len(cmd) > 1 else "", (0, "", b""))
        if "-o" in cmd and body is not None:
            Path(cmd[cmd.index("-o") + 1]).write_bytes(body)
        return subprocess.CompletedProcess(cmd, rc, b"", err.encode())

    def inbox(self):
        return [c for c in self.calls if c[0] == "pocket-inbox"]


@pytest.fixture
def make(tmp_path):
    made = []

    def _make(legacy_cards=(), token=LEGACY_TOKEN, frames=(), picpak="schatten", clock=None, **extra):
        legacy = tmp_path / "pdc.db"
        if legacy_cards and not legacy.exists():
            con = sqlite3.connect(legacy)
            con.execute("CREATE TABLE cards (seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT, body TEXT, ts REAL)")
            for seq, card in legacy_cards:
                con.execute("INSERT INTO cards VALUES (?,?,?,?)", (seq, "j1", json.dumps(card), 1_764_560_000))
            con.commit()
            con.close()
        cfg = Config(data=tmp_path / "karten", role_socket=tmp_path / "r.sock", web_socket=tmp_path / "w.sock",
                     server_dir=ROOT / "server", legacy_token=token, legacy_db=legacy, frame_push=list(frames),
                     picpak_mode=picpak, card_token="karte-test", secret_cmd=["pocket-secret"],
                     inbox_cmd=["pocket-inbox"], **{"device_overlays": ("*",), **extra})
        runner, forwarded = Runner(), []
        v = Verteiler(cfg, clock=clock or Clock(), run=runner,
                      forward=lambda src, payload: forwarded.append((src, payload)) or True)
        v.runner, v.forwarded = runner, forwarded
        made.append(v)
        return v

    return _make


def day_card(date="2025-12-01", todos=("t1", "t2")):
    return {"layout": "day", "day": {"date": date, "todos": [{"id": t, "s": f"Punkt {t}"} for t in todos]}}


# --- Schutz vor dem Live-System (Fund 2026-12-01: Tests schrieben in die echte Karten-DB) ----------
# Jeder Test läuft mit eigenem HOME, Attrappen für die Host-Werkzeuge im PATH und ohne echte Sockets.
_FAKES = ("pocket-inbox", "pocket-card", "pocket-ausgang", "pocket-remind", "pocket-queue")


@pytest.fixture(autouse=True)
def _kein_live_system(tmp_path_factory, monkeypatch):
    base = tmp_path_factory.mktemp("isoliert")
    fakebin = base / "bin"
    fakebin.mkdir()
    for name in _FAKES:
        p = fakebin / name
        p.write_text(f'#!/bin/sh\necho "{name} $*" >> "{base}/aufrufe.log"\ncat >/dev/null 2>&1 </dev/null\nexit 0\n')
        p.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fakebin}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setenv("HOME", str(base / "home"))
    monkeypatch.setenv("PDC_KARTEN_SOCKET", str(base / "kein-karten.sock"))
    monkeypatch.setenv("PKK_INBOX_CMD", str(fakebin / "pocket-inbox"))
    yield
