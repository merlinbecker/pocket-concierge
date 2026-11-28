"""since-Cursor und Push per Server-Sent Events."""
import json


def test_since_cursor(server):
    main, c = server()
    for i in range(3):
        main.emit("j", {"v": 1, "title": f"K{i}", "elements": []})
    r = c.get("/inbox?since=0&limit=2").json()
    assert [x["title"] for x in r["cards"]] == ["K0", "K1"]
    r2 = c.get(f"/inbox?since={r['next']}").json()
    assert [x["title"] for x in r2["cards"]] == ["K2"]
    assert c.get(f"/inbox?since={r2['next']}").json() == {"cards": [], "next": r2["next"]}


def parse_sse(text):
    events = []
    for block in text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if fields.get("event") == "card":
            events.append((int(fields["id"]), json.loads(fields["data"])))
    return events


def test_events_stream_resumes_from_cursor(server):
    main, c = server()
    for i in range(3):
        main.emit("j", {"v": 1, "title": f"K{i}", "elements": []})
    r = c.get("/events?since=1&once=1")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = parse_sse(r.text)
    assert [e[0] for e in ev] == [2, 3] and ev[0][1]["title"] == "K1" and ev[0][1]["id"] == 2


def test_events_last_event_id(server):
    main, c = server()
    for i in range(2):
        main.emit("j", {"v": 1, "title": f"K{i}", "elements": []})
    ev = parse_sse(c.get("/events?once=1", headers={"Last-Event-ID": "1"}).text)
    assert [e[0] for e in ev] == [2]


def test_events_need_token(server):
    _, c = server()
    assert c.get("/events?once=1", headers={"X-Token": "x"}).status_code == 401
