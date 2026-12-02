"""Spec 044: Bestandsabgleich beim Abruf und 410 für Interaktionen auf gelöschte Karten."""
import asyncio
import json

import pytest
from conftest import Clock, day_card
from fastapi.testclient import TestClient

from pocket_karten.app import create_role_app, stream
from pocket_karten.core import KartenError


def frage(v, text="?", key="frage-1"):
    card = {"key": key, "title": "Frage", "kind": "question", "elements": [{"t": "text", "s": text}],
            "choices": [{"label": "Ja", "value": "ja"}]}
    return v.ingest("rolle:concierge", json.dumps(card).encode(), typ="frage")["karten"][0]


def test_inbox_liefert_bestand_auch_ohne_neues(make):
    """Bestand = aktuell zugestellte Fassungen dieses Geräts; nach dem Aufräumen fehlt die gelöschte Karte,
    auch wenn seit ``since`` nichts Neues kam."""
    clock = Clock()
    v = make(token="", clock=clock)
    pd, key = v.create_device("admin", "PD", "playdate")
    dev = v.device_by_key(key)
    day = v.frame_day().isoformat()
    heute = v.ingest("rolle:concierge", json.dumps(day_card(day)).encode())["karten"][0]
    q1 = frage(v, "erste", key="frage-a")
    q2 = frage(v, "zweite", key="frage-b")
    out = v.inbox(dev, 0)
    assert out["bestand"] == sorted([heute["seq"], q1["seq"], q2["seq"]])
    since = out["next"]
    v.interaction(dev, {"id": "a1", "card": q1["seq"], "value": "ja"})   # beantwortet: Aufräumen nimmt sie
    v.cleanup()
    out = v.inbox(dev, since)
    assert out["cards"] == [] and out["bestand"] == sorted([heute["seq"], q2["seq"]])
    # Format egal: Hüllen tragen dieselben IDs
    assert v.inbox(dev, since, fmt="tiles-1")["bestand"] == out["bestand"]
    # neue Fassung ersetzt die alte im Bestand
    q2b = frage(v, "zweite, neu", key="frage-b")
    assert v.inbox(dev, 0)["bestand"] == sorted([heute["seq"], q2b["seq"]])


def test_bestand_ohne_zurueckgehaltene_und_fremde(make):
    v = make(token="")
    pd, key = v.create_device("admin", "PD", "playdate")
    pp, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    frage(v)
    assert v.bestand(pp) == []                       # Overlay am Rahmen zurückgehalten
    assert len(v.bestand(pd)) == 1
    v.update_device("admin", pd, freigabe="offen")
    vertraulich = {"key": "geheim", "title": "Geheim", "elements": [{"t": "text", "s": "x"}]}
    v.ingest("rolle:concierge", json.dumps(vertraulich).encode(), typ="antwort", vertraulichkeit="vertraulich")
    assert len(v.bestand(pd)) == 1                   # nicht zugestellt, also nicht im Bestand


def test_sse_meldet_bestand_nach_aufholen_und_bei_aenderung(make):
    v = make(token="")
    dev, _ = v.create_device("admin", "web", "web")
    q1 = frage(v, "erste", key="frage-a")
    q2 = frage(v, "zweite", key="frage-b")

    async def once():
        return [x async for x in stream(v, dev, 0, True, None, tick=0.01)]

    chunks = asyncio.run(once())
    events = [c for c in chunks if c.startswith("event: bestand")]
    assert len(events) == 1 and chunks.index(events[0]) > max(i for i, c in enumerate(chunks) if "event: card" in c)
    assert json.loads(events[0].split("data: ", 1)[1]) == {"ids": [q1["seq"], q2["seq"]]}

    async def live():
        got = []
        async for x in stream(v, dev, q2["seq"], False, None, tick=0.005, ping=0.02):
            if x.startswith("event: bestand"):
                got.append(json.loads(x.split("data: ", 1)[1])["ids"])
                if len(got) == 1:
                    v.store.x("DELETE FROM zustellungen WHERE seq=?", (q1["seq"],))   # wie nach dem Aufräumen
                else:
                    break
        return got

    assert asyncio.run(asyncio.wait_for(live(), 5)) == [[q1["seq"], q2["seq"]], [q2["seq"]]]


def test_interaktion_auf_geloeschte_karte_ist_410_und_geht_nicht_weiter(make):
    v = make(token="")
    forwarded = []
    v.forward = lambda source, payload: forwarded.append(payload) or True
    pd, key = v.create_device("admin", "PD", "playdate")
    dev = v.device_by_key(key)
    q1 = frage(v, key="frage-a")
    v.interaction(dev, {"id": "a1", "card": q1["seq"], "value": "ja"})
    v.cleanup()                                      # beantwortet: Karte gelöscht
    assert not v.store.one("SELECT 1 FROM karten WHERE schluessel='frage-a'")
    n = len(forwarded)
    for action in ({"value": "ja"}, {"action": "check", "item": "t1"}):
        with pytest.raises(KartenError) as e:
            v.interaction(dev, {"id": "x" + str(len(action)), "card": q1["seq"], **action})
        assert e.value.status == 410 and e.value.code == "geloescht"
    with pytest.raises(KartenError) as e:            # nie vergeben: ebenfalls unbekannt
        v.interaction(dev, {"id": "x9", "card": 10 ** 6, "value": "ja"})
    assert e.value.status == 410
    assert len(forwarded) == n
    assert not v.store.one("SELECT 1 FROM interaktionen WHERE id IN ('x2','x3','x9')")
    c = TestClient(create_role_app(v, identify=lambda _r: "dienst:pocket-server"))
    res = c.post("/v1/geraet/interaktion", headers={"X-PKK-Schluessel": key},
                 json={"id": "x4", "card": q1["seq"], "value": "ja"})
    assert res.status_code == 410 and res.json()["error"] == "geloescht"
    res = c.get("/v1/geraet/inbox?since=0", headers={"X-PKK-Schluessel": key})
    assert res.status_code == 200 and q1["seq"] not in res.json()["bestand"]


def test_abgeloeste_fassung_bleibt_wie_in_040(make):
    """Eine ersetzte, aber noch bekannte Fassung einer bestehenden Karte: Abhaken wirkt, Auswahl 409, nicht 410."""
    v = make(token="")
    pd, key = v.create_device("admin", "PD", "playdate")
    dev = v.device_by_key(key)
    day = v.frame_day().isoformat()
    old = v.ingest("rolle:concierge", json.dumps(day_card(day)).encode())["karten"][0]
    v.ingest("rolle:concierge", json.dumps(day_card(day, todos=("t1", "t2", "t3"))).encode())
    assert v.interaction(dev, {"id": "c1", "card": old["seq"], "action": "check", "item": "t1"})["veraltet"]
    q1 = frage(v, "erste", key="frage-v")
    frage(v, "zweite", key="frage-v")
    with pytest.raises(KartenError) as e:
        v.interaction(dev, {"id": "c2", "card": q1["seq"], "value": "ja"})
    assert e.value.status == 409
