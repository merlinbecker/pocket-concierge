"""Spec 009: Antworten auf Erinnerungskarten wirken ohne Modell, Karten des Concierge quittieren."""
import json
import stat

import pytest

from conftest import CARD_TOKEN, csrf, local_client, login, tailnet_client


@pytest.fixture
def fake_remind(tmp_path):
    """Attrappe für pocket-remind: protokolliert Aufrufe, Exit-Code aus der Datei remind-code."""
    calls = tmp_path / "remind-calls"
    code = tmp_path / "remind-code"
    script = tmp_path / "pocket-remind"
    script.write_text(
        "#!/usr/bin/env bash\n"
        f'echo "$*" >> "{calls}"\n'
        f'c=$(cat "{code}" 2>/dev/null || echo 0)\n'
        'case $c in 0) echo "Neu um Mo 01.12. 10:00" ;; 3) echo "Erinnerung gibt es nicht mehr" ;; esac\n'
        'exit "$c"\n'
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)

    def read():
        return calls.read_text().splitlines() if calls.exists() else []

    return script, code, read


def reminder_card(main, c, n=1):
    main.emit("concierge", {"v": 1, "title": "Erinnerung", "kind": "question", "key": "remind-r7",
                            "topic": "erinnerung", "elements": [{"t": "text", "s": "Werkstatt anrufen"}],
                            "choices": [{"label": "Erledigt", "value": f"remind:r7:{n}:done"},
                                        {"label": "In 1 Stunde", "value": f"remind:r7:{n}:1h"},
                                        {"label": "Morgen", "value": f"remind:r7:{n}:tomorrow"}]})
    return c.get("/inbox").json()["cards"][-1]


def choose(c, iid, card, value):
    return c.post("/interaction", content=json.dumps({"id": iid, "card": card["id"], "value": value}))


def test_answer_works_without_model(server, fake_remind, fake_inbox):
    script, _, calls = fake_remind
    inbox, out = fake_inbox
    main, c = server(PDC_AGENT="concierge", PDC_REMIND_CMD=str(script), PDC_INBOX_CMD=str(inbox))
    card = reminder_card(main, c)
    r = choose(c, "ir1", card, "remind:r7:1:1h")
    assert r.json() == {"job": "ir1", "remind": "ok"}
    assert calls() == ["answer remind:r7:1:1h"]
    # sofort, ohne Worker: Bestätigung mit demselben Schlüssel ersetzt die Erinnerungskarte
    new = c.get("/inbox").json()["cards"][-1]
    assert new["key"] == "remind-r7" and new["kind"] == "status"
    assert any(e.get("s") == "Neu um Mo 01.12. 10:00" for e in new["elements"])
    assert "choices" not in new
    # danach geht die Interaktion an den Concierge, ohne Statuskarte und ohne Antwortpflicht
    main.process_next()
    body = (out / "0.body").read_text()
    assert "„In 1 Stunde“ (Wert remind:r7:1:1h)" in body and "Schlüssel remind-r7" in body
    assert "Vom Server schon ausgeführt" in body and "Keine Karte nötig" in body and "pocket-card --job" not in body
    assert main.q("SELECT status FROM jobs WHERE id='ir1'")[0]["status"] == "done"
    assert c.get("/inbox").json()["cards"][-1]["id"] == new["id"]   # keine Karte „An Concierge übergeben“


def test_duplicate_answer_runs_once(server, fake_remind):
    script, _, calls = fake_remind
    main, c = server(PDC_REMIND_CMD=str(script))
    card = reminder_card(main, c)
    assert choose(c, "ir2", card, "remind:r7:1:done").json()["remind"] == "ok"
    assert choose(c, "ir2", card, "remind:r7:1:done").json() == {"job": "ir2", "already": True}
    assert calls() == ["answer remind:r7:1:done"]


def test_echo_agent_ignores_reminder_answer(server, fake_remind):
    script, _, _ = fake_remind
    main, c = server(PDC_REMIND_CMD=str(script))
    card = reminder_card(main, c)
    choose(c, "ir3", card, "remind:r7:1:tomorrow")
    before = len(c.get("/inbox").json()["cards"])
    main.process_next()
    assert len(c.get("/inbox").json()["cards"]) == before
    assert main.q("SELECT status FROM jobs WHERE id='ir3'")[0]["status"] == "done"


def test_stale_answer_shows_hint_and_skips_concierge(server, fake_remind, fake_inbox):
    script, code, _ = fake_remind
    inbox, out = fake_inbox
    code.write_text("3")
    main, c = server(PDC_AGENT="concierge", PDC_REMIND_CMD=str(script), PDC_INBOX_CMD=str(inbox))
    card = reminder_card(main, c)
    assert choose(c, "ir4", card, "remind:r7:1:done").json() == {"job": "ir4", "remind": "stale"}
    new = c.get("/inbox").json()["cards"][-1]
    assert new["key"] == "remind-r7" and "Erinnerung gibt es nicht mehr" in json.dumps(new, ensure_ascii=False)
    assert main.process_next() is False and not list(out.iterdir())
    assert choose(c, "ir4", card, "remind:r7:1:done").json()["already"] is True


def test_missing_command_does_not_crash(server, tmp_path):
    main, c = server(PDC_REMIND_CMD=str(tmp_path / "fehlt"))
    card = reminder_card(main, c)
    assert choose(c, "ir5", card, "remind:r7:1:1h").json()["remind"] == "error"
    assert "nicht änderbar" in json.dumps(c.get("/inbox").json()["cards"][-1], ensure_ascii=False)


@pytest.mark.parametrize("value", ["remind:r7:1:löschen", "remind:r7:x:done", "remind:../x:1:done",
                                   "remind:r7:1:done;rm", "REMIND:r7:1:done"])
def test_other_values_are_normal_interactions(server, fake_remind, value):
    script, _, calls = fake_remind
    main, c = server(PDC_REMIND_CMD=str(script))
    card = reminder_card(main, c)
    assert choose(c, "ir6", card, value).json() == {"job": "ir6"}
    assert calls() == []


def test_check_action_is_not_an_answer(server, fake_remind):
    script, _, calls = fake_remind
    main, c = server(PDC_REMIND_CMD=str(script))
    card = reminder_card(main, c)
    c.post("/interaction", content=json.dumps({"id": "ir7", "card": card["id"], "action": "check",
                                               "item": "1", "value": "remind:r7:1:done"}))
    assert calls() == []


def test_web_ui_answer(server, fake_remind):
    script, _, calls = fake_remind
    main, _ = server(PDC_REMIND_CMD=str(script))
    t = tailnet_client(main)
    assert login(t).status_code == 200
    main.emit("concierge", {"v": 1, "title": "Erinnerung", "key": "remind-r7", "elements": [],
                            "choices": [{"label": "Erledigt", "value": "remind:r7:1:done"}]})
    seq = main.q("SELECT max(seq) AS s FROM cards")[0]["s"]
    r = t.post("/concierge/api/interaction", content=json.dumps({"id": "ir8", "card": seq, "value": "remind:r7:1:done"}),
               headers=csrf(t))
    assert r.json()["remind"] == "ok" and calls() == ["answer remind:r7:1:done"]


def test_concierge_card_acknowledges(server, fake_remind):
    script, _, calls = fake_remind
    main, _ = server(PDC_REMIND_CMD=str(script))
    lc = local_client(main)
    body = json.dumps([{"v": 1, "title": "Werkstatt", "key": "remind-r7", "elements": [{"t": "text", "s": "Anrufen"}]},
                       {"v": 1, "title": "Andere", "key": "todos-heute", "elements": [{"t": "text", "s": "x"}]}])
    r = lc.post("/internal/cards", content=body, headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200
    assert calls() == ["ack r7"]


def test_fallback_card_is_not_acknowledged(server, fake_remind):
    script, _, calls = fake_remind
    main, _ = server(PDC_REMIND_CMD=str(script))
    lc = local_client(main)
    body = json.dumps({"v": 1, "title": "Erinnerung", "key": "remind-r7", "elements": [{"t": "text", "s": "x"}]})
    r = lc.post("/internal/cards?job=remind-r7", content=body, headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200 and calls() == []
    assert main.q("SELECT job FROM cards ORDER BY seq DESC LIMIT 1")[0]["job"] == "remind-r7"
