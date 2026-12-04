"""Spec 045: Geräte bekommen vorerst nur die Tageskarte und die Quittung; geschlossene Fenster kommen nie wieder."""
import json

import pytest
from conftest import day_card

from pocket_karten.config import Config
from pocket_karten.core import KartenError

EINGANG = "dienst:pocket-eingang"


def quota(v, n=1):
    card = {"key": "quota", "title": "Quota", "elements": [{"t": "text", "s": f"Stand {n}"}]}
    return v.ingest("dienst:pocket-quota", json.dumps(card).encode())["karten"][0]


def quittung(v, dev_id, rid="r1", state="eingegangen"):
    card = {"key": f"eingang-{rid}", "title": "Eingang", "elements": [{"t": "text", "s": state}],
            "choices": [{"label": "Dringend", "value": f"eingang:{rid}:dringend"}]}
    return v.ingest(EINGANG, json.dumps(card).encode(), ziel=dev_id)["karten"][0]


@pytest.fixture
def nur(make):
    """Verteiler mit der Vorgabe des Dienstes (eingang test), nicht der Testvorgabe „alle“."""
    return lambda **kw: make(token="", device_overlays=("eingang", "test"), **kw)


def test_vorgabe_aus_der_umgebung():
    assert Config.from_env({"HOME": "/tmp"}).device_overlays == ("eingang", "test")
    assert Config.from_env({"HOME": "/tmp", "PKK_GERAETE_FENSTER": "*"}).device_overlays == ("*",)
    assert Config.from_env({"HOME": "/tmp", "PKK_GERAETE_FENSTER": "eingang, Böse quota"}).device_overlays == \
        ("eingang", "quota")


def test_nur_tageskarte_und_quittung(nur):
    v = nur()
    pd, key = v.create_device("admin", "PD", "playdate")
    v.update_device("admin", pd, freigabe="offen")
    heute = v.ingest("rolle:concierge", json.dumps(day_card(v.frame_day().isoformat())).encode())["karten"][0]
    q = quota(v)
    antwort = {"key": "kv-1", "title": "Antwort", "elements": [{"t": "text", "s": "x"}]}
    a = v.ingest("rolle:concierge", json.dumps(antwort).encode(), typ="antwort")["karten"][0]
    e = quittung(v, pd)
    assert v.bestand(pd) == sorted([heute["seq"], e["seq"]])
    assert pd not in q["zugestellt"] and pd not in a["zugestellt"]


def test_alte_fenster_fallen_beim_start_weg(make, tmp_path):
    """Karten, die vor der Umstellung zugestellt wurden, nimmt der Neustart vom Gerät (Bestand ohne sie)."""
    v = make(token="")
    pd, _ = v.create_device("admin", "PD", "playdate")
    q = quota(v)
    assert v.bestand(pd) == [q["seq"]]
    v2 = make(token="", device_overlays=("eingang", "test"))
    assert v2.bestand(pd) == []
    assert v2.versions.get(pd)   # Strom geweckt, damit der Bestand gleich ankommt


def test_weggeklickte_quittung_kommt_nie_wieder(nur):
    v = nur()
    pd, key = v.create_device("admin", "PD", "playdate")
    dev = v.device_by_key(key)
    e = quittung(v, pd)
    out = v.interaction(dev, {"id": "c1", "card": e["seq"], "action": "close"})
    assert out["geschlossen"] is True
    assert v.bestand(pd) == [] and v.inbox(dev, 0)["cards"] == []
    assert v.forwarded == []                                  # Schließen geht an niemanden weiter
    e2 = quittung(v, pd, state="in Arbeit")                   # neue Fassung derselben Quittung
    assert pd not in e2["zugestellt"] and v.bestand(pd) == []
    assert v.interaction(dev, {"id": "c1", "card": e["seq"], "action": "close"})["already"]
    # eine neue Aufnahme bringt eine neue Quittung
    e3 = quittung(v, pd, rid="r2")
    assert v.bestand(pd) == [e3["seq"]]


def test_auswahl_schliesst_auch_am_server(nur):
    v = nur()
    pd, key = v.create_device("admin", "PD", "playdate")
    dev = v.device_by_key(key)
    e = quittung(v, pd)
    v.interaction(dev, {"id": "w1", "card": e["seq"], "value": "eingang:r1:dringend"})
    assert v.forwarded and v.forwarded[0][0] == EINGANG       # die Auswahl geht weiter wie bisher
    assert v.bestand(pd) == []
    assert pd not in quittung(v, pd, state="dringend")["zugestellt"]


def test_geschlossen_gilt_je_geraet(make):
    v = make(token="")
    pd, key = v.create_device("admin", "PD", "playdate")
    r1, _ = v.create_device("admin", "R1", "r1")
    card = {"key": "frage-1", "title": "F", "elements": [{"t": "text", "s": "?"}]}
    f = v.ingest("rolle:concierge", json.dumps(card).encode(), typ="frage")["karten"][0]
    v.interaction(v.device_by_key(key), {"id": "c2", "card": f["seq"], "action": "close"})
    assert v.bestand(pd) == [] and v.bestand(r1) == [f["seq"]]


def test_tageskarte_laesst_sich_nicht_schliessen(nur):
    v = nur()
    pd, key = v.create_device("admin", "PD", "playdate")
    heute = v.ingest("rolle:concierge", json.dumps(day_card(v.frame_day().isoformat())).encode())["karten"][0]
    with pytest.raises(KartenError) as err:
        v.interaction(v.device_by_key(key), {"id": "c3", "card": heute["seq"], "action": "close"})
    assert err.value.status == 400 and v.bestand(pd) == [heute["seq"]]


def test_schliessen_einer_geloeschten_karte_ist_410(nur):
    v = nur()
    _, key = v.create_device("admin", "PD", "playdate")
    with pytest.raises(KartenError) as err:
        v.interaction(v.device_by_key(key), {"id": "c4", "card": 9999, "action": "close"})
    assert err.value.status == 410


def test_aufraeumen_nimmt_geschlossen_mit(nur):
    v = nur()
    pd, key = v.create_device("admin", "PD", "playdate")
    e = quittung(v, pd)
    v.interaction(v.device_by_key(key), {"id": "c5", "card": e["seq"], "action": "close"})
    v.clock.tick(25 * 3600)
    v.cleanup()
    assert v.store.one("SELECT COUNT(*) n FROM geschlossen")["n"] == 0


def test_quittung_ohne_ziel_nur_an_bestandsgeraete(nur):
    """Spec 051: Herkunft unbekannt (Bestandsweg): gekoppelte Browser, Playdate und R1 bekommen sie nicht."""
    v = nur()
    web, _ = v.create_device("admin", "Browser", "web")
    pd, _ = v.create_device("admin", "PD", "playdate")
    card = {"key": "eingang-alt", "title": "Eingang", "elements": [{"t": "text", "s": "x"}]}
    e = v.ingest(EINGANG, json.dumps(card).encode())["karten"][0]
    assert web not in e["zugestellt"] and pd not in e["zugestellt"]
    assert e["zurueckgehalten"][web] == "anderes-geraet"
    bestand = {d["id"] for d in v.store.q("SELECT id FROM geraete WHERE bestand=1")}
    assert bestand and bestand <= set(e["zugestellt"])


def test_quittung_einer_playdate_aufnahme_nicht_am_browser(nur):
    """Spec 051: Mit Zielgerät bleibt alles wie in Spec 045: nur dort."""
    v = nur()
    web, _ = v.create_device("admin", "Browser", "web")
    pd, _ = v.create_device("admin", "PD", "playdate")
    e = quittung(v, pd)
    assert e["zugestellt"] == [pd] and v.bestand(web) == []


def test_browser_schliesst_fenster_am_server(nur):
    """Spec 051 (FR-007): close aus der Web-UI (Gerät der Art web) wirkt wie am Playdate."""
    v = nur()
    web, key = v.create_device("admin", "Browser", "web")
    e = quittung(v, web, rid="w1")
    assert v.bestand(web) == [e["seq"]]
    out = v.interaction(v.web_device(key, "eigentuemer"), {"id": "c9", "card": e["seq"], "action": "close"})
    assert out["geschlossen"] is True
    assert v.bestand(web) == []
    assert web not in quittung(v, web, rid="w1", state="in Arbeit")["zugestellt"]
