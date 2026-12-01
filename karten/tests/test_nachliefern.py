"""Nachtrag 01.12. (R1): neues Gerät bekommt die vorhandene Tageskarte; eigene Quittung trotz Freigabe „offen“."""
import json

from conftest import day_card

EINGANG = "dienst:pocket-eingang"


def heute(v):
    return v.ingest("rolle:concierge", json.dumps(day_card(v.frame_day().isoformat())).encode(), typ="heute",
                    vertraulichkeit="offen")["karten"][0]


def test_neues_geraet_bekommt_vorhandene_tageskarte(make):
    v = make(token="")
    seq = heute(v)["seq"]
    dev, _ = v.create_device("admin", "R1", "r1")          # nach der Karte angelegt
    out = v.inbox(v.device(dev), 0)
    assert [c["id"] for c in out["cards"]] == [seq]


def test_nachliefern_beim_einschalten_und_freigabe(make):
    v = make(token="")
    dev, _ = v.create_device("admin", "R1", "r1", freigabe="offen")
    v.set_matrix("admin", "heute", dev, False)
    vertraulich = v.ingest("rolle:concierge", json.dumps(day_card(v.frame_day().isoformat())).encode(),
                           typ="heute", vertraulichkeit="vertraulich")["karten"][0]["seq"]
    assert v.inbox(v.device(dev), 0)["cards"] == []
    v.set_matrix("admin", "heute", dev, True)               # an, aber Freigabe zu niedrig
    assert v.inbox(v.device(dev), 0)["cards"] == []
    v.update_device("admin", dev, freigabe="vertraulich")   # Freigabe erhöht → nachgeliefert
    assert [c["id"] for c in v.inbox(v.device(dev), 0)["cards"]] == [vertraulich]


def test_eigene_quittung_trotz_freigabe_offen(make):
    v = make(token="")
    dev, _ = v.create_device("admin", "R1", "r1", freigabe="offen")
    other, _ = v.create_device("admin", "Web", "web", freigabe="offen")
    card = {"v": 1, "title": "Abgelegt", "kind": "status", "key": "eingang-x1", "elements": [{"t": "text", "s": "ok"}]}
    r = v.ingest(EINGANG, json.dumps(card).encode(), typ="eingang", vertraulichkeit="vertraulich", ziel=dev)["karten"][0]
    assert dev in r["zugestellt"]
    assert r["zurueckgehalten"].get(other) == "anderes-geraet"
