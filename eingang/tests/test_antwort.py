"""Spec 025: Quittung an das Herkunftsgerät, Knöpfe passend zum Zustand, Antworten über den Rollen-Socket."""
import json

from conftest import CONCIERGE, SERVER
from fastapi.testclient import TestClient
from test_service import svc  # noqa: F401  (Fixture)

from pocket_eingang.app import create_role_app

KARTEN = "dienst:pocket-karten"


def cards(svc):
    return [(c[0], json.loads(c[1])) for c in svc.run.calls if c[0][0] == "pocket-card"]


def client(svc, who):
    return TestClient(create_role_app(svc, identify=lambda _r: who))


def answer(c, value, entry="m1", iid="i1"):
    return c.post("/v1/karten/antwort", json={"id": iid, "action": "choose", "value": value, "geraet": "Playdate",
                                              "card": {"key": f"eingang-{entry}", "id": 7}})


def test_quittung_an_herkunftsgeraet_mit_knoepfen(svc):
    svc.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Milch kaufen", "geraet": "Playdate",
                              "geraet_id": "gabcdefghij"})
    svc.step()
    cmd, card = cards(svc)[-1]
    assert cmd[:3] == ["pocket-card", "--job", "m1"]
    assert cmd[cmd.index("--typ") + 1] == "eingang" and cmd[cmd.index("--an-geraet") + 1] == "gabcdefghij"
    # Spec 052: Okay vorn (schließt nur), dann Dringend und Zurückziehen, kein Parken
    assert [c["label"] for c in card["choices"]] == ["Okay", "Dringend", "Zurückziehen"]
    assert card["choices"][0] == {"label": "Okay", "value": "close", "action": "close"}
    assert [c["value"] for c in card["choices"]] == ["close", "eingang:dringend", "eingang:zurueckziehen"]
    e = svc.queue.show("m1")
    assert e["geraet"] == "Playdate" and e["meta"]["geraet_id"] == "gabcdefghij"


def test_ohne_geraet_id_kein_ziel(svc):
    svc.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Milch", "geraet_id": "../boese"})
    svc.step()
    cmd, _card = cards(svc)[-1]
    assert "--an-geraet" not in cmd and "geraet_id" not in svc.queue.show("m1")["meta"]


def test_knoepfe_wirken_und_karte_folgt(svc):
    svc.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Milch kaufen", "geraet_id": "gabcdefghij"})
    svc.step()
    c = client(svc, KARTEN)
    assert answer(c, "eingang:dringend").json() == {"ok": True, "id": "m1", "zustand": "queued"}
    assert svc.queue.show("m1")["dringend"] is True
    cmd, card = cards(svc)[-1]
    assert "--an-geraet" in cmd and card["choices"][1]["value"] == "eingang:normal" and "dringend" in \
        card["elements"][1]["s"]
    # alte Quittungen mit „Parken“ wirken weiter (Spec 052)
    assert answer(c, "eingang:parken", iid="i2").json()["zustand"] == "parked"
    _cmd, card = cards(svc)[-1]
    assert card["title"] == "Geparkt" and [x["value"] for x in card["choices"]] == \
        ["close", "eingang:einreihen", "eingang:zurueckziehen"]
    assert answer(c, "eingang:einreihen", iid="i3").json()["zustand"] == "queued"
    assert answer(c, "eingang:zurueckziehen", iid="i4").json()["zustand"] == "done"
    _cmd, card = cards(svc)[-1]
    assert card["title"] == "Zurückgezogen" and "choices" not in card
    akteure = {v["akteur"] for v in svc.queue.show("m1")["verlauf"]}
    assert "geraet:Playdate" in akteure


def test_veralteter_knopf_aendert_nichts_zeigt_stand(svc):
    svc.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Milch"})
    svc.step()
    client(svc, CONCIERGE).post("/v1/claim", json={})
    n = len(cards(svc))
    out = answer(client(svc, KARTEN), "eingang:parken").json()
    assert out["ok"] is False and out["zustand"] == "in_progress" and out["grund"] == "zustand:in_progress"
    assert len(cards(svc)) == n + 1 and cards(svc)[-1][1]["title"] == "In Arbeit"
    assert "choices" not in cards(svc)[-1][1]


def test_rechte_und_eingaben_pruefen(svc):
    svc.queue.submit(SERVER, {"art": "text", "id": "m1", "text": "Milch"})
    svc.step()
    assert answer(client(svc, CONCIERGE), "eingang:parken").status_code == 403
    assert answer(client(svc, "rolle:bauen"), "eingang:parken").status_code == 403
    assert answer(client(svc, SERVER), "eingang:dringend").status_code == 200      # Bestandsweg über pocket-server
    k = client(svc, KARTEN)
    assert answer(k, "ja").status_code == 400
    assert answer(k, "close").status_code == 400        # Okay schließt am Gerät, geht nie an die Queue
    assert k.post("/v1/karten/antwort", json={"value": "eingang:parken", "card": {"key": "heute-1"}}).status_code == 400
    assert answer(k, "eingang:parken", entry="fehlt").status_code == 404
