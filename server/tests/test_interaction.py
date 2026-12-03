"""User Story 4: Vorlagen, Abhaken, Idempotenz, Kartenkontext."""
import json


def echo_card(main, c):
    c.post("/task-text", content="Spülmaschine ausräumen")
    main.process_next()
    return c.get("/inbox").json()["cards"][-1]


def test_echo_card_has_templates_and_checklist(server):
    main, c = server()
    card = echo_card(main, c)
    assert [ch["label"] for ch in card["choices"]] == ["Erinnere mich morgen", "Erledigt", "Später"]
    assert any(e["t"] == "checklist" for e in card["elements"])


def test_interaction_idempotent(server):
    main, c = server()
    card = echo_card(main, c)
    body = json.dumps({"id": "ia1", "card": card["id"], "value": "later"})
    assert c.post("/interaction", content=body).json() == {"job": "ia1"}
    assert c.post("/interaction", content=body).json() == {"job": "ia1", "already": True}
    assert len(main.q("SELECT * FROM jobs WHERE kind='interaction'")) == 1


def test_check_roundtrip_echo(server):
    main, c = server()
    card = echo_card(main, c)
    c.post("/interaction", content=json.dumps({"id": "ia2", "card": card["id"], "action": "check", "item": "1"}))
    main.process_next()
    new = c.get("/inbox").json()["cards"][-1]
    assert new["key"] == card["key"]
    items = [e for e in new["elements"] if e["t"] == "checklist"][0]["items"]
    assert items[0]["done"] is True and items[1]["done"] is False


def test_concierge_gets_card_context(server, fake_inbox):
    script, out = fake_inbox
    main, c = server(PDC_AGENT="concierge", PDC_INBOX_CMD=str(script))
    main.emit("j0", {"v": 1, "title": "Heute: To-dos", "key": "todos-heute", "topic": "todos",
                     "elements": [{"t": "checklist", "items": [{"id": "a", "s": "Spülmaschine", "done": False}]}],
                     "choices": [{"label": "Später", "value": "later"}]})
    seq = c.get("/inbox").json()["cards"][-1]["id"]
    c.post("/interaction", content=json.dumps({"id": "ia3", "card": seq, "action": "check", "item": "a"}))
    c.post("/interaction", content=json.dumps({"id": "ia4", "card": seq, "value": "later"}))
    # Spec 044: Karte gibt es nicht (mehr): 410, kein Auftrag an den Concierge
    assert c.post("/interaction", content=json.dumps({"id": "ia5", "card": 999, "value": "x"})).status_code == 410
    for _ in range(3):
        main.process_next()
    b0, b1 = ((out / f"{i}.body").read_text() for i in range(2))
    assert not (out / "2.body").exists()
    assert not main.q("SELECT 1 FROM jobs WHERE id='ia5'")
    assert "„Heute: To-dos“" in b0 and "todos-heute" in b0 and "Thema todos" in b0
    assert "„Spülmaschine“ (a) abgehakt" in b0 and "Job ia3" in b0
    assert "Auswahl „Später“ (Wert later)" in b1


def test_bad_interaction(server):
    _, c = server()
    assert c.post("/interaction", content="kein json").status_code == 400
    assert c.post("/interaction", content='{"id":"x","action":"löschen"}').status_code == 400
    assert c.post("/interaction", content='{"id":"../x"}').status_code == 400


def test_schliessen_auf_dem_bestandsweg_legt_nichts_an(server):
    """Spec 045: „close“ vom Gerät quittiert der Bestandsweg nur; kein Job, nichts an Queue oder Concierge."""
    main, c = server()
    card = echo_card(main, c)
    r = c.post("/interaction", content=json.dumps({"id": "ic1", "card": card["id"], "action": "close"}))
    assert r.status_code == 200 and r.json() == {"geschlossen": True}
    assert main.q("SELECT * FROM jobs WHERE kind='interaction'") == []
