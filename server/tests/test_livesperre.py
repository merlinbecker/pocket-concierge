"""Sperre gegen Live-Daten in Tests (Nachtrag Spec 039, 02.12.): zweite Linie hinter den autouse-Fixtures."""
import os
from pathlib import Path

import pytest

import livesperre

ROOT = Path(__file__).resolve().parents[2]
LIVE_DATA = os.path.join(livesperre.real_home(), ".local/share/pocket-concierge")


def test_live_pfade_erkannt(tmp_path):
    assert livesperre.is_live("/run/pocket-karten/rolle.sock")
    assert livesperre.is_live("/run/pocket-eingang/rolle.sock")
    assert livesperre.is_live(LIVE_DATA + "/karten")
    assert livesperre.is_live(LIVE_DATA)
    assert not livesperre.is_live(tmp_path / "karten")
    assert not livesperre.is_live("/run/user/1000/x.sock")
    assert not livesperre.is_live("")


def test_echtes_home_trotz_umgebogenem_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))     # wie die Fixtures: $HOME zeigt woanders hin
    assert livesperre.real_home() != str(tmp_path)
    assert livesperre.is_live(LIVE_DATA + "/server/pdc.db")
    assert not livesperre.is_live(tmp_path / ".local/share/pocket-concierge/karten")


def test_guard_nur_unter_pytest(monkeypatch):
    assert os.environ.get("PYTEST_CURRENT_TEST")
    with pytest.raises(livesperre.LiveDataError, match="Live-Daten"):
        livesperre.guard("/run/pocket-karten/rolle.sock", "Socket")
    livesperre.guard("/tmp/x.sock")                     # Testpfad: nichts
    monkeypatch.delenv("PYTEST_CURRENT_TEST")
    livesperre.guard("/run/pocket-karten/rolle.sock")   # Betrieb: keine Wirkung


def test_rueckfallwege_schlucken_die_sperre_nicht():
    with pytest.raises(livesperre.LiveDataError):
        try:
            livesperre.guard("/run/pocket-karten/rolle.sock")
        except Exception:  # noqa: BLE001  so sehen die Rückfallwege aus
            pass


def test_kopien_gleich():
    a = (ROOT / "server/livesperre.py").read_text()
    assert (ROOT / "karten/pocket_karten/livesperre.py").read_text() == a
    assert (ROOT / "eingang/pocket_eingang/livesperre.py").read_text() == a


def test_server_bricht_mit_echtem_karten_socket_ab(server):
    with pytest.raises(livesperre.LiveDataError, match="PDC_KARTEN_SOCKET"):
        server(PDC_KARTEN_SOCKET="/run/pocket-karten/rolle.sock")


def test_server_bricht_mit_echten_daten_ab(server):
    target = LIVE_DATA + "/server-test-sperre"
    with pytest.raises(livesperre.LiveDataError, match="PDC_DATA"):
        server(PDC_DATA=target)
    assert not os.path.exists(target)


def test_server_prueft_den_socket_auch_bei_der_nutzung(server):
    main, _ = server()
    main.KARTEN_SOCKET = "/run/pocket-karten/rolle.sock"
    with pytest.raises(livesperre.LiveDataError):
        main.karten_request("GET", "/v1/status")


def test_eingangs_weiche_mit_echtem_socket(monkeypatch):
    import eingang_client
    monkeypatch.setenv("PDC_EINGANG_SOCKET", "/run/pocket-eingang/rolle.sock")
    with pytest.raises(livesperre.LiveDataError):
        eingang_client.request("GET", "/v1/status")
