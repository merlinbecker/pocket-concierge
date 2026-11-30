"""Gemeinsame Hilfen: Queue mit Testordner, Uhr, Attrappen für Befehle."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eingang"))

from pocket_eingang.config import Config  # noqa: E402
from pocket_eingang.core import Queue  # noqa: E402

SERVER = "dienst:pocket-server"
CONCIERGE = "rolle:concierge"


class Clock:
    def __init__(self, t=1_764_570_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, s):
        self.t += s


class Runner:
    """Attrappe für subprocess.run: merkt Aufrufe mit stdin, Antwort einstellbar."""

    def __init__(self, stdout="", rc=0):
        self.calls, self.stdout, self.rc = [], stdout, rc

    def __call__(self, cmd, **kw):
        self.calls.append((list(cmd), kw.get("input")))
        out = self.stdout(cmd, kw) if callable(self.stdout) else self.stdout
        return subprocess.CompletedProcess(cmd, self.rc, out, "")


def make_cfg(tmp_path, **extra) -> Config:
    base = dict(data=tmp_path / "eingang", role_socket=tmp_path / "r.sock", web_socket=tmp_path / "w.sock",
                usage_file=tmp_path / "state" / "eingang-triage.jsonl", triage_dir=tmp_path / "state" / "triage",
                audio_root=tmp_path / "rec", roles=["concierge", "bauen", "wissen"],
                card_cmd=["pocket-card"], inbox_cmd=["pocket-inbox"], quota_cmd=["pocket-quota"])
    base.update(extra)
    return Config(**base)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make(tmp_path, clock):
    def _make(**extra):
        return Queue(make_cfg(tmp_path, **extra), clock=clock)
    return _make
