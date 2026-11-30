"""Integration mit einem echten OpenBao (Server-Modus, pebbledb, nur Unix-Socket), wenn verfügbar.

Läuft nur mit ``PKB_TEST_BAO=/pfad/zu/bao`` (die CI lädt die im Repo festgelegte Version und prüft die
Prüfsumme). Sonst übersprungen; die übrigen Tests nutzen die Attrappe aus conftest.py.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from pocket_broker.config import Config
from pocket_broker.core import Broker, BrokerError
from pocket_broker.vault import OpenBao

from conftest import TOKEN, files_text, http_secret

BAO = os.environ.get("PKB_TEST_BAO", "")
REPO = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not BAO or not os.access(BAO, os.X_OK), reason="PKB_TEST_BAO nicht gesetzt")


class Bao:
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="bao-", dir="/tmp"))
        self.sock = self.dir / "s.sock"
        (self.dir / "data").mkdir()
        # Konfiguration aus dem Host-Setup (host/lib/broker.sh), damit die echte Binärdatei sie prüft
        grp = subprocess.run(["id", "-gn"], capture_output=True, text=True).stdout.strip()
        usr = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
        hcl = subprocess.run(["bash", "-c", 'log(){ :; }; warn(){ :; }; source "$1"; openbao_config "$2" "$3" "$4" "$5" 0600',
                              "_", str(REPO / "host" / "lib" / "broker.sh"), f"{self.dir}/data", str(self.sock), usr, grp],
                             capture_output=True, text=True, check=True).stdout
        (self.dir / "bao.hcl").write_text(hcl)
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen([BAO, "server", f"-config={self.dir}/bao.hcl"], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "HOME": str(self.dir)})
        for _ in range(100):
            if self.sock.exists():
                try:
                    OpenBao(str(self.sock)).status()
                    return
                except Exception:
                    pass
            time.sleep(0.1)
        raise RuntimeError("OpenBao startet nicht")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait(10)
            self.proc = None


@pytest.fixture
def bao():
    b = Bao()
    b.start()
    yield b
    b.stop()
    shutil.rmtree(b.dir, ignore_errors=True)


def test_init_use_reseal_unseal(bao, tmp_path, clock):
    cfg = Config(data_dir=tmp_path / "data", run_dir=tmp_path / "run", vault_socket=str(bao.sock),
                 audit_file=str(bao.dir / "audit.log"), allow_http_local=True)
    cfg.run_dir.mkdir()
    b = Broker(cfg, now=clock)
    assert b.status()["vault"] == "uninitialized"
    key = b.initialize("nutzer")
    assert len(key) >= 32 and b.status()["vault"] == "ready"
    approle = json.loads((cfg.outbox / "pocket-broker--openbao-approle").read_text())
    assert set(approle) == {"role_id", "secret_id"}

    http_secret(b)
    assert b.vault.read("bilderrahmen")["value"] == TOKEN
    # Die Policy erlaubt nur pocket/: kein sys/*
    from pocket_broker.vault import VaultError
    with pytest.raises(VaultError):
        b.vault._call("GET", "sys/mounts")
    # Root-Token ist widerrufen: Audit-Gerät und AppRole gibt es, aber kein Token außer dem des Brokers

    # Neustart von OpenBao = versiegelt; Daten auf Platte ohne Klartext
    bao.stop()
    assert TOKEN.encode() not in files_text(bao.dir / "data")
    bao.start()
    creds = tmp_path / "creds"
    creds.mkdir()
    (creds / "pocket-broker.openbao-approle").write_text(json.dumps(approle))
    cfg.credentials_dir = str(creds)
    b2 = Broker(cfg, now=clock)
    assert b2.status()["vault"] == "sealed"
    b2.grant("nutzer", "rolle:bauen", "bilderrahmen", "1d")
    with pytest.raises(BrokerError) as e:
        b2.use_http("rolle:bauen", "bilderrahmen", "PUT", "/api/info", {}, b"")
    assert e.value.code == "sealed"
    with pytest.raises(BrokerError) as e:
        b2.unseal("nutzer", "A" * 44)
    assert e.value.code == "bad_key"
    assert b2.unseal("nutzer", key) == {"sealed": False, "state": "ready"}
    assert b2.vault.read("bilderrahmen")["value"] == TOKEN
    b2.delete_secret("nutzer", "bilderrahmen")
    audit = (bao.dir / "audit.log").read_text() if (bao.dir / "audit.log").exists() else ""
    assert TOKEN not in audit and key not in audit
