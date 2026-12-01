"""tileraster importierbar machen; jeder Test mit eigenem HOME und ohne fremdes Asset-Verzeichnis."""
import sys
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))


@pytest.fixture(autouse=True)
def _isoliert(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("PDC_ASSETS_DIR", raising=False)
    monkeypatch.delenv("PDC_PICPAK_THEME", raising=False)
    yield
