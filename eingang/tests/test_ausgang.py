"""Ausgang: Meldungen, Fragen, Status, Zeile, Import (Spec 024, US5)."""
import pytest

from pocket_eingang.ausgang import Ausgang
from pocket_eingang.core import QueueError


@pytest.fixture
def out(make, clock):
    q = make()
    return Ausgang(q.store, q.cfg.roles, clock=clock)


def test_ablegen_status_zeile(out):
    assert out.short_line() == ""
    a = out.add("bauen", "meldung", "Spec 024 fertig")["id"]
    out.add("wissen", "frage", "Notizen umziehen?")
    out.add("bauen", "frage", "Schalter umlegen?")
    assert out.short_line() == "Ausgang: 1 Meldung (bauen), 2 offene Fragen (bauen, wissen)"
    out.set_status(a, "besprochen", note="gelesen")
    assert out.get(a)["status"] == "besprochen" and out.get(a)["notiz"] == "gelesen"
    with pytest.raises(QueueError):
        out.set_status(a, "weg")
    assert out.add("bauen", "meldung", "Spec  024 fertig")["neu"] is False


def test_import_probelauf_und_echt(out):
    text = """# Meldungen

- [ ] 2026-11-29 bauen: Frontdoor umgebaut, bitte ansehen
- [x] [wissen] Notizen importiert
- Frage: Soll die Queue schon umgeleitet werden?
  (zweite Zeile)
## Entscheidung Kartenverteiler
Matrix entschieden
"""
    dry = out.import_text(text, apply=False, default_role="concierge")
    assert dry["neu"] == 4 and out.listing() == []
    items = dry["erkannt"]
    assert items[0]["rolle"] == "bauen" and items[0]["erstellt"]
    assert items[1]["status"] == "besprochen" and items[1]["rolle"] == "wissen"
    assert items[2]["art"] == "frage" and "zweite Zeile" in items[2]["text"]
    assert items[3]["status"] == "entschieden"
    real = out.import_text(text, apply=True)
    assert real["neu"] == 4
    again = out.import_text(text, apply=True)
    assert again["neu"] == 0 and again["doppelt"] == 4
