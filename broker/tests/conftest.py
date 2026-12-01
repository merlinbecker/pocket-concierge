"""Gemeinsame Hilfen: Broker mit Attrappe für OpenBao, frischer Datenordner je Test, kein Netz."""
import sys
from pathlib import Path

import os

import pytest

BROKER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BROKER))

from pocket_broker.config import Config  # noqa: E402
from pocket_broker.core import Broker  # noqa: E402
from pocket_broker.vault import VaultError  # noqa: E402

TOKEN = "tok_TESTGEHEIMNIS1234567890abcdef"   # Test-Token mit Präfix wie bei echten Diensten
UNSEAL_KEY = "UNSEALtestschluessel+0123456789abcdefABCDEF="
LOGIN = "nutzer@example.org"
HOST = "broker.example.invalid"


class FakeVault:
    """Attrappe mit dem Verhalten von OpenBao, das der Broker braucht (Siegel, AppRole, KV)."""

    def __init__(self):
        self.up = True
        self.initialized = True
        self.sealed = False
        self.data: dict[str, dict] = {}
        self.token = ""
        self.approle = {"role_id": "rid-test", "secret_id": "sid-test"}
        self.unseal_calls: list[str] = []

    def _ready(self):
        if not self.up:
            raise VaultError("unavailable", "OpenBao nicht erreichbar")
        if not self.initialized:
            raise VaultError("uninitialized", "nicht eingerichtet")
        if self.sealed:
            raise VaultError("sealed", "Tresor versiegelt")

    def status(self):
        if not self.up:
            raise VaultError("unavailable", "OpenBao nicht erreichbar")
        return {"initialized": self.initialized, "sealed": self.sealed if self.initialized else True,
                "t": 1, "n": 1, "progress": 0}

    def unseal(self, key):
        self.unseal_calls.append(key)
        if key != UNSEAL_KEY:
            raise VaultError("bad_key", "Schlüssel falsch")
        self.sealed = False
        return {"sealed": False, "t": 1, "n": 1, "progress": 0}

    def initialize(self, audit_file):
        if self.initialized:
            raise VaultError("failed", "schon eingerichtet")
        self.initialized, self.sealed = True, False
        return UNSEAL_KEY, dict(self.approle)

    def login(self, role_id, secret_id):
        self._ready()
        if (role_id, secret_id) != (self.approle["role_id"], self.approle["secret_id"]):
            raise VaultError("denied", "falsch")
        self.token = "vault-token"

    def logout(self):
        self.token = ""

    def _auth(self):
        self._ready()
        if self.token != "vault-token":
            raise VaultError("denied", "kein Token")

    def write(self, name, data):
        self._auth()
        self.data[name] = dict(data)

    def read(self, name):
        self._auth()
        if name not in self.data:
            raise VaultError("missing", "fehlt")
        return dict(self.data[name])

    def delete(self, name):
        self._auth()
        self.data.pop(name, None)

    def seal(self):
        self.sealed = True
        self.token = ""


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, secs):
        self.t += secs


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def cfg(tmp_path):
    return Config(data_dir=tmp_path / "data", run_dir=tmp_path / "run", allowed_logins={LOGIN},
                  roles=["bauen", "wissen"], deliver_targets=["pocket-server"], allow_http_local=True)


@pytest.fixture
def vault():
    return FakeVault()


@pytest.fixture
def broker(cfg, vault, clock):
    cfg.run_dir.mkdir(parents=True, exist_ok=True)
    b = Broker(cfg, vault=vault, now=clock)
    b.approle = dict(vault.approle)
    return b


def http_secret(broker, name="bilderrahmen", value=TOKEN, base="http://127.0.0.1:9", **extra):
    data = {"kind": "http", "name": name, "value": value, "base_url": base, "methods": ["PUT", "GET"],
            "paths": ["/api/push/v1/frames/{frame_id}/image", "/api/info"],
            "header": "Authorization: Bearer {secret}", "attributes": {"frame_id": "rahmen-1"}}
    data.update(extra)
    return broker.put_secret("nutzer", data)


def files_text(*dirs) -> bytes:
    """Alle Dateien unter den Ordnern als Bytes (für die Suche nach Geheimnissen)."""
    out = b""
    for d in dirs:
        for p in Path(d).rglob("*"):
            if p.is_file():
                out += p.read_bytes()
    return out



@pytest.fixture
def github(broker, monkeypatch):
    """Broker mit GitHub-Zugang und Attrappe für api.github.com (Spec 022)."""
    import httpx
    from github_fakes import FakeGitHub, put_token
    from pocket_broker.github import upstream
    fake = FakeGitHub()
    monkeypatch.setattr(upstream, "TRANSPORT", httpx.MockTransport(fake.handler))
    put_token(broker)
    return fake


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
