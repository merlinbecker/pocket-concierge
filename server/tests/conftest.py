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
OWNER_ID = 4242                       # Platzhalter-Konto (Eigentümer) der GitHub-Anmeldung
GH_ORIGIN = "https://knoten.example.invalid"
PUBLIC_PORT = 8001
PUBLIC_URL = f"https://testserver:{PUBLIC_PORT}"
PRIVATE_URL = "https://testserver"


@pytest.fixture
def server(tmp_path, monkeypatch):
    """Liefert eine Funktion, die den Server mit eigener Umgebung neu lädt."""
    from fastapi.testclient import TestClient

    gh_creds = tmp_path / "github-oauth-default"
    gh_creds.write_text(f"PDC_GITHUB_CLIENT_ID=Ov23liDEFAULT\nPDC_GITHUB_CLIENT_SECRET=TEST-DEFAULT-SECRET\n"
                        f"PDC_GITHUB_ALLOWED_ID={OWNER_ID}\n")
    os.chmod(gh_creds, 0o600)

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
            "PDC_GITHUB_CREDENTIAL_FILE": str(gh_creds),
            "PDC_WEB_ORIGIN": GH_ORIGIN,
            "PDC_PUBLIC_PORT": str(PUBLIC_PORT),
            "PDC_KARTEN_SOCKET": str(tmp_path / "kein-karten.sock"),   # nie der echte Socket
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


def public_client(main, ip="203.0.113.7"):
    """Wie Funnel: öffentlicher Socket, von tailscaled über 127.0.0.1, mit X-Forwarded-For."""
    from fastapi.testclient import TestClient
    c = TestClient(main.app, base_url=PUBLIC_URL, client=("127.0.0.1", 50002))
    c.headers.update({"X-Forwarded-For": ip, "X-Forwarded-Proto": "https", "Tailscale-Funnel-Request": "?1"})
    return c


def tailnet_client(main, login=LOGIN):
    """Wie tailscale serve: privater Socket, mit Identität und HTTPS."""
    from fastapi.testclient import TestClient
    c = TestClient(main.app, base_url=PRIVATE_URL, client=("127.0.0.1", 50003))
    c.headers.update({"Tailscale-User-Login": login, "X-Forwarded-For": "100.64.0.5", "X-Forwarded-Proto": "https"})
    return c


def make_wav(tmp_path):
    """Kurze WAV-Datei (16 kHz, mono, 0,1 s) mit erkennbarem Muster für die STT-Tests."""
    import wave
    p = tmp_path / "a.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x01\x02" * 1600)
    return p


def login(c, account_id=OWNER_ID):
    """Sitzung wie nach einer GitHub-Anmeldung (ohne den OAuth-Ablauf, der steht in test_github_login).
    Im Tailnet braucht es keine Anmeldung (Tailscale-Identität); dort ändert login() nichts."""
    from types import SimpleNamespace
    import ghauth
    main = sys.modules["main"]
    entrance = "public" if str(c.base_url).startswith(PUBLIC_URL) else (
        "tailnet" if "tailscale-user-login" in {k.lower() for k in c.headers} else "local")
    if entrance == "tailnet":
        return SimpleNamespace(status_code=200)
    main.github_config()
    secret, _ = main.WEB.create_session(entrance, "github", tag=ghauth.account_tag(account_id))
    c.cookies.set(main.COOKIE[entrance], secret)
    return SimpleNamespace(status_code=200)


def csrf(c):
    r = c.get("/auth/session")
    assert r.status_code == 200, r.text
    return {"X-PDC-CSRF": r.json()["csrf"]}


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
