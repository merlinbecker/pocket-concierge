"""Sperre gegen Live-Daten (Nachtrag Spec 039, 02.12.): Eingangs-Queue fasst im Test nie echte Daten an."""
from pathlib import Path

import pytest

from pocket_eingang import livesperre, serve
from pocket_eingang.store import Store

LIVE = Path(livesperre.real_home()) / ".local/share/pocket-concierge"


def test_store_mit_echten_daten():
    with pytest.raises(livesperre.LiveDataError, match="Eingangs-Queue"):
        Store(LIVE / "eingang-test-sperre" / "eingang.db")
    assert not (LIVE / "eingang-test-sperre").exists()


def test_socket():
    with pytest.raises(livesperre.LiveDataError):
        serve.unix_socket("/run/pocket-eingang/rolle.sock")
