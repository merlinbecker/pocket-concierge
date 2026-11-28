"""User Story 1: Text → Inbox des Concierge → pocket-card → Karte."""
import json

from conftest import CARD_TOKEN, local_client


def concierge(server, fake_inbox, **env):
    script, out = fake_inbox
    main, c = server(PDC_AGENT="concierge", PDC_INBOX_CMD=str(script), **env)
    return main, c, out


def send_cards(main, job, body, token=CARD_TOKEN):
    return local_client(main).post(f"/internal/cards?job={job}" if job else "/internal/cards",
                                   content=body, headers={"X-Card-Token": token})


def test_text_goes_to_concierge_inbox(server, fake_inbox):
    main, c, out = concierge(server, fake_inbox)
    job = c.post("/task-text", content="Ich muss noch die Spülmaschine ausräumen").json()["job"]
    assert main.process_next()
    args = (out / "0.args").read_text()
    assert "--to concierge" in args and "--from web" in args
    body = (out / "0.body").read_text()
    assert job in body and "Spülmaschine" in body and f"pocket-card --job {job}" in body
    assert main.q("SELECT status FROM jobs WHERE id=?", (job,))[0]["status"] == "waiting"
    cards = c.get("/inbox").json()["cards"]
    assert cards[-1]["title"] == "An Concierge übergeben" and cards[-1]["kind"] == "status"


def test_pocket_card_delivers_and_finishes_job(server, fake_inbox):
    main, c, _ = concierge(server, fake_inbox)
    job = c.post("/task-text", content="Hallo").json()["job"]
    main.process_next()
    card = {"v": 1, "title": "Heute: To-dos", "key": "todos-heute", "topic": "todos",
            "elements": [{"t": "checklist", "items": [{"id": "1", "s": "Spülmaschine ausräumen"}]}],
            "choices": [{"label": "Erinnere mich morgen", "value": "remind"}, {"label": "Später", "value": "later"}]}
    r = send_cards(main, job, json.dumps(card))
    assert r.status_code == 200 and r.json()["cards"] == 1
    last = c.get("/inbox").json()["cards"][-1]
    assert last["title"] == "Heute: To-dos" and last["job"] == job and last["key"] == "todos-heute"
    assert main.q("SELECT status FROM jobs WHERE id=?", (job,))[0]["status"] == "done"


def test_pocket_card_text_and_broken(server, fake_inbox):
    main, c, _ = concierge(server, fake_inbox)
    assert send_cards(main, "abc", "Erledigt, steht auf der Liste.").status_code == 200
    assert send_cards(main, "abc", '{"v":1,"title":').status_code == 200
    titles = [x["title"] for x in c.get("/inbox").json()["cards"]]
    assert titles == ["Antwort", "Antwort"]


def test_pocket_card_without_job(server, fake_inbox):
    main, c, _ = concierge(server, fake_inbox)
    assert send_cards(main, "", '{"v":1,"title":"Erinnerung","elements":[{"t":"text","s":"Müll raus"}]}').status_code == 200
    assert c.get("/inbox").json()["cards"][-1]["job"] == "concierge"


def test_card_endpoint_rejects_bad_token_and_disabled(server, fake_inbox):
    main, _, _ = concierge(server, fake_inbox)
    assert send_cards(main, "x", "a", token="falsch").status_code == 403
    main, _, _ = concierge(server, fake_inbox, PDC_CARD_TOKEN="")
    assert send_cards(main, "x", "a", token="").status_code == 403


def test_card_endpoint_rejects_bad_job_and_size(server, fake_inbox):
    main, _, _ = concierge(server, fake_inbox)
    assert send_cards(main, "../x", "a").status_code == 400
    assert send_cards(main, "x", "a" * (65 * 1024)).status_code == 413


def test_inbox_failure_gives_error_card(server, tmp_path):
    bad = tmp_path / "kaputt"
    bad.write_text("#!/usr/bin/env bash\necho 'Inbox fehlt' >&2\nexit 1\n")
    bad.chmod(0o755)
    main, c = server(PDC_AGENT="concierge", PDC_INBOX_CMD=str(bad))
    job = c.post("/task-text", content="Hallo").json()["job"]
    main.process_next()
    last = c.get("/inbox").json()["cards"][-1]
    assert last["kind"] == "error" and "Concierge nicht erreichbar" in last["elements"][0]["s"]
    assert main.q("SELECT status FROM jobs WHERE id=?", (job,))[0]["status"] == "error"


def test_missing_inbox_command(server, tmp_path):
    main, c = server(PDC_AGENT="concierge", PDC_INBOX_CMD=str(tmp_path / "gibt-es-nicht"))
    c.post("/task-text", content="Hallo")
    main.process_next()
    assert c.get("/inbox").json()["cards"][-1]["kind"] == "error"


def test_no_claude_called_in_concierge_mode(server, fake_inbox, monkeypatch):
    main, c, _ = concierge(server, fake_inbox)
    monkeypatch.setattr(main, "claude_agent", lambda *_: (_ for _ in ()).throw(AssertionError("claude")))
    c.post("/task-text", content="Hallo")
    main.process_next()
