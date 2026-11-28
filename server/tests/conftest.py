"""Gemeinsame Hilfen: frischer Server je Test, ohne Worker-Thread, ohne echte Dienste."""
import importlib
import os
import stat
import sys
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVER))

LOGIN = "nutzer@example.org"
TOKEN = "geraet-test"
CARD_TOKEN = "karte-test"


@pytest.fixture
def server(tmp_path, monkeypatch):
    """Liefert eine Funktion, die den Server mit eigener Umgebung neu lädt."""
    from fastapi.testclient import TestClient

    def make(**env):
        base = {
            "PDC_DATA": str(tmp_path / "data"),
            "PDC_TOKEN": TOKEN,
            "PDC_CARD_TOKEN": CARD_TOKEN,
            "PDC_ALLOWED_LOGINS": LOGIN,
            "PDC_ALLOW_LOCAL": "0",
            "PDC_AGENT": "echo",
            "PDC_STT": "none",
            "PDC_WORKER": "0",
        }
        base.update(env)
        for k in list(os.environ):
            if k.startswith("PDC_") or k == "MISTRAL_API_KEY":
                monkeypatch.delenv(k, raising=False)
        for k, v in base.items():
            if v is not None:
                monkeypatch.setenv(k, v)
        import cards
        import stt
        importlib.reload(cards)
        importlib.reload(stt)
        if "main" in sys.modules:
            main = importlib.reload(sys.modules["main"])
        else:
            main = importlib.import_module("main")
        client = TestClient(main.app, client=("127.0.0.1", 50000))
        client.headers.update({"Tailscale-User-Login": LOGIN, "X-Token": TOKEN})
        return main, client

    return make


@pytest.fixture
def fake_inbox(tmp_path):
    """Attrappe für pocket-inbox: schreibt Argumente und Auftragstext in Dateien."""
    out = tmp_path / "inbox-calls"
    out.mkdir()
    script = tmp_path / "pocket-inbox"
    script.write_text(
        "#!/usr/bin/env bash\n"
        f'n=$(find "{out}" -name "*.args" | wc -l)\n'
        f'echo "$*" > "{out}/$n.args"\n'
        f'cat > "{out}/$n.body"\n'
        f'echo "{out}/$n.md"\n'
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script, out


def local_client(main):
    """Client von localhost ohne Tailscale-Kopfzeilen (wie pocket-card)."""
    from fastapi.testclient import TestClient
    return TestClient(main.app, client=("127.0.0.1", 50001))
