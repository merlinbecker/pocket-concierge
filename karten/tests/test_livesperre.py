"""Sperre gegen Live-Daten (Nachtrag Spec 039, 02.12.): Kartenverteiler fasst im Test nie echte Daten an."""
import os
from pathlib import Path

import pytest
from conftest import ROOT, Clock, Runner

from pocket_karten import livesperre, serve
from pocket_karten.config import Config
from pocket_karten.core import Verteiler
from pocket_karten.store import Store

LIVE = Path(livesperre.real_home()) / ".local/share/pocket-concierge"


def test_store_mit_echten_daten():
    target = LIVE / "karten-test-sperre"
    with pytest.raises(livesperre.LiveDataError, match="Kartenverteiler"):
        Store(target / "karten.db")
    assert not target.exists()


def test_verteiler_mit_echten_daten(tmp_path):
    cfg = Config(data=LIVE / "karten-test-sperre", role_socket=tmp_path / "r.sock", web_socket=tmp_path / "w.sock",
                 server_dir=ROOT / "server")
    with pytest.raises(livesperre.LiveDataError):
        Verteiler(cfg, clock=Clock(), run=Runner())
    assert not (LIVE / "karten-test-sperre").exists()


def test_standardpfade_sind_live_und_die_nutzung_bricht_ab():
    cfg = Config.from_env({"HOME": livesperre.real_home()})
    assert livesperre.is_live(cfg.data) and livesperre.is_live(cfg.role_socket)
    with pytest.raises(livesperre.LiveDataError):
        Store(cfg.data / "karten.db")


def test_socket_und_antwortweg():
    with pytest.raises(livesperre.LiveDataError):
        serve.unix_socket("/run/pocket-karten/rolle.sock")
    with pytest.raises(livesperre.LiveDataError):
        Verteiler._forward_unix("/run/pocket-eingang/rolle.sock", {"x": 1})   # noqa: SLF001


def test_testpfad_geht(tmp_path):
    Store(tmp_path / "k" / "karten.db")
    assert os.path.exists(tmp_path / "k" / "karten.db")
