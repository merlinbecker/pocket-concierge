"""pocket-frame-push (Spec 020): Auswahl, 05:30, Rate, Hash, Fehlerwege. Attrappen für pocket-secret und pocket-inbox."""
import datetime as dt
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import cards as cardlib
import framepush as fp

TZ = ZoneInfo("Europe/Berlin")
FRAME = "rahmen-beispiel"

FAKE_SECRET = r'''#!PYTHON
import json, os, pathlib, sys
work = pathlib.Path(os.environ["FAKE_WORK"])
args = sys.argv[1:]
with open(work / "calls.jsonl", "a") as f:
    rec = {"args": args}
    if "--data-file" in args:
        import hashlib
        rec["sha"] = hashlib.sha256(pathlib.Path(args[args.index("--data-file") + 1]).read_bytes()).hexdigest()
    f.write(json.dumps(rec) + "\n")
if args[0] == "request":
    print("Anfrage #7 gestellt: wartet auf Freigabe durch den Nutzer.")
    sys.exit(int((work / "request-rc").read_text()) if (work / "request-rc").exists() else 0)
if args[0] == "list":
    grants = (work / "grants").read_text().split() if (work / "grants").exists() else []
    print("Identität: dienst:pocket-frame-push")
    print("Freigaben:")
    print("\n".join(f"  {g:<28} benutzen  bis Widerruf" for g in grants) or "  (keine)")
    print("Anfragen:")
    print(f"  #7    {grants[0] if grants else 'rahmen-beispiel':<28} offen")
    print("Geheimnisse (Namen):")
    print("  rahmen-beispiel              PUT /api/push/v1/frames/*")
    sys.exit(0)
if args[0] == "status":
    ready = (work / "ready").exists()
    print(f"Identität: dienst:pocket-frame-push  Tresor: {'ready' if ready else 'sealed'}  Sperre: aus")
    sys.exit(0 if ready else 75)
plan = json.loads((work / "plan.json").read_text()) if (work / "plan.json").exists() else []
step = plan.pop(0) if plan else {"rc": 0, "status": 200}
(work / "plan.json").write_text(json.dumps(plan))
if "-o" in args and step.get("body") is not None:
    pathlib.Path(args[args.index("-o") + 1]).write_text(step["body"])
for line in step.get("stderr", []):
    print(line, file=sys.stderr)
if "status" in step:
    print(f"HTTP {step['status']}", file=sys.stderr)
for k, v in step.get("headers", {}).items():
    print(f"< {k}: {v}", file=sys.stderr)
sys.exit(step["rc"])
'''

FAKE_INBOX = r'''#!/usr/bin/env bash
[[ -f "$FAKE_WORK/inbox-fails" ]] && exit 1
printf '%s\n' "${@: -1}" >> "$FAKE_WORK/inbox.txt"
echo "---" >> "$FAKE_WORK/inbox.txt"
'''


def ts(y, mo, d, h, mi, s=0):
    return dt.datetime(y, mo, d, h, mi, s, tzinfo=TZ).timestamp()


def day_card(key, theme="Fokus", layout="day"):
    date = key.split("-", 1)[1]
    return {"v": 1, "kind": "result", "title": "Heute", "key": key, "layout": layout,
            "day": {"date": date, "phase": "morgen", "theme": theme,
                    "todos": [{"id": "t1", "text": f"Aufgabe {theme}"}]}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setenv("FAKE_WORK", str(work))
    secret = tmp_path / "pocket-secret"
    secret.write_text(FAKE_SECRET.replace("#!PYTHON", f"#!{sys.executable}"))
    secret.chmod(0o755)
    inbox = tmp_path / "pocket-inbox"
    inbox.write_text(FAKE_INBOX)
    inbox.chmod(0o755)
    data = tmp_path / "data"
    data.mkdir()
    db = sqlite3.connect(data / "pdc.db")
    db.execute("CREATE TABLE cards (seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT, body TEXT, ts REAL)")
    db.commit()

    class Env:
        pass

    e = Env()
    e.work, e.db, e.tmp = work, db, tmp_path
    e.vars = {"POCKET_CONCIERGE_FRAME_PUSH": FRAME, "POCKET_CONCIERGE_TZ": "Europe/Berlin", "PDC_DATA": str(data),
              "PDC_FRAME_PUSH_STATE": str(tmp_path / "state" / "frame-push.json"),
              "PDC_FRAME_PUSH_SECRET_CMD": str(secret), "PDC_FRAME_PUSH_INBOX_CMD": str(inbox), "HOME": str(tmp_path)}

    def add(key, theme="Fokus", layout=None):
        layout = layout or "day"
        card = cardlib.parse_payload(json.dumps(day_card(key, theme, layout)), "concierge")[0][0]
        db.execute("INSERT INTO cards(job, body, ts) VALUES('concierge', ?, 0)", (json.dumps(card),))
        db.commit()

    def plan(*steps):
        (work / "plan.json").write_text(json.dumps(list(steps)))

    def calls(kind="http"):
        p = work / "calls.jsonl"
        rows = [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
        return [r for r in rows if r["args"][0] == kind]

    def inbox_msgs():
        p = work / "inbox.txt"
        return [m for m in p.read_text().split("---\n") if m.strip()] if p.exists() else []

    def pusher(clock=None, **extra):
        logs = []
        cfg = fp.load_config({**e.vars, **extra})
        p = fp.Pusher(cfg, log=logs.append, clock=clock or (lambda: e.now))
        p.logs = logs
        return p

    e.add, e.plan, e.calls, e.inbox, e.pusher = add, plan, calls, inbox_msgs, pusher
    e.now = ts(2026, 12, 1, 8, 0)
    return e


def run(e, p, at):
    e.now = at
    return p.step(at)


# ---------- Konfiguration und Zeit ----------

def test_config_list_profiles_and_problems():
    cfg = fp.load_config({"POCKET_CONCIERGE_FRAME_PUSH": "a-rahmen, b-rahmen:picpak c:other BAD a-rahmen",
                          "POCKET_CONCIERGE_FRAME_PUSH_MORNING": "25:00", "POCKET_CONCIERGE_TZ": "Mars/Base",
                          "HOME": "/nirgends"})
    assert cfg.frames == [("a-rahmen", "picpak-400x300"), ("b-rahmen", "picpak-400x300")]
    assert cfg.morning == dt.time(5, 30) and cfg.tz.key == "Europe/Berlin"
    assert len(cfg.problems) == 4
    assert cfg.path == "/api/push/v1/frames/{frame_id}/image?dither=none"
    assert fp.load_config({"HOME": "/x"}).frames == []


def test_frame_day_switches_at_0530():
    m = dt.time(5, 30)
    assert fp.frame_day(ts(2026, 12, 2, 5, 29, 59), TZ, m) == dt.date(2026, 12, 1)
    assert fp.frame_day(ts(2026, 12, 2, 5, 30), TZ, m) == dt.date(2026, 12, 2)
    assert fp.frame_day(ts(2026, 12, 1, 23, 59), TZ, m) == dt.date(2026, 12, 1)
    assert fp.next_morning(ts(2026, 12, 1, 22, 0), TZ, m) == ts(2026, 12, 2, 5, 30)
    assert fp.next_morning(ts(2026, 12, 2, 5, 30), TZ, m) == ts(2026, 12, 3, 5, 30)
    # Zeitzone der Instanz, nicht die des Systems: 08:00 in Berlin ist 02:00 in New York
    ny = ZoneInfo("America/New_York")
    assert fp.next_morning(ts(2026, 12, 1, 8, 0), ny, m) == dt.datetime(2026, 12, 1, 5, 30, tzinfo=ny).timestamp()


def test_retry_after_parsing():
    assert fp.parse_retry_after("40", 0) == 40
    assert fp.parse_retry_after(None, 0) == 60
    assert fp.parse_retry_after("99999", 0) == 3600
    assert 115 <= fp.parse_retry_after("Thu, 01 Jan 1970 00:02:00 GMT", 0) <= 120
    assert fp.parse_retry_after("quatsch", 0) == 60


# ---------- Auswahl und Upload ----------

def test_new_day_card_is_uploaded_with_broker_call(env):
    env.add("heute-2026-12-01")
    env.plan({"rc": 0, "status": 200, "body": '{"etag":"e1","applied_at":"x","next_poll_eta":"y"}'})
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 8, 0))
    (c,) = env.calls()
    a = c["args"]
    assert a[:5] == ["http", FRAME, "PUT", "/api/push/v1/frames/{frame_id}/image?dither=none", "--data-file"]
    assert "Content-Type: image/png" in a and "-v" in a
    state = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert state["hash"] and state["card"].startswith("heute-2026-12-01#")    # Hash ohne Stempel (Spec 036)
    assert state["last_result"] == "ok HTTP 200"
    assert any("etag e1" in line for line in p.logs)
    # gleiche Karte: kein zweiter Upload
    run(env, p, ts(2026, 12, 1, 8, 5))
    assert len(env.calls()) == 1


def test_same_png_after_replacement_is_not_uploaded(env):
    env.add("heute-2026-12-01")
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 8, 0))
    env.add("heute-2026-12-01")          # ersetzt, aber gleiches Bild
    run(env, p, ts(2026, 12, 1, 8, 5))
    assert len(env.calls()) == 1
    # auch nach Neustart des Dienstes nicht
    p2 = env.pusher()
    run(env, p2, ts(2026, 12, 1, 8, 10))
    assert len(env.calls()) == 1


def test_changes_between_upload_times_wait_for_next_time(env):
    """Spec 027/030: je Zeitfenster (stündlich) ein Upload; Änderungen erst zur nächsten Uploadzeit, letzter Stand."""
    env.add("heute-2026-12-01", "Eins")
    p = env.pusher()
    t0 = ts(2026, 12, 1, 8, 0)
    run(env, p, t0)
    env.add("heute-2026-12-01", "Zwei")
    run(env, p, t0 + 600)
    env.add("heute-2026-12-01", "Drei")
    run(env, p, ts(2026, 12, 1, 8, 59, 59))
    assert len(env.calls()) == 1
    state = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert state["next"] == ts(2026, 12, 1, 9, 0) and state["slot"] == ts(2026, 12, 1, 8, 0)
    run(env, p, ts(2026, 12, 1, 9, 0))
    calls = env.calls()
    assert len(calls) == 2
    nine = dt.datetime(2026, 12, 1, 9, 0, tzinfo=TZ)
    expected = hashlib.sha256(fp.render(fp.select_card(Path(env.vars["PDC_DATA"]) / "pdc.db", dt.date(2026, 12, 1)),
                                        "picpak-400x300", nine, "mittag", "Stand 09:00")).hexdigest()
    assert calls[1]["sha"] == expected      # letzter Stand („Drei“), mit „Stand 09:00“
    run(env, p, ts(2026, 12, 1, 10, 0))
    assert len(env.calls()) == 2            # gleiches Bild: kein Upload


def test_upload_times_config_and_windows():
    cfg = fp.load_config({"POCKET_CONCIERGE_FRAME_PUSH": FRAME})
    names = [t.strftime("%H:%M") for t in cfg.times]
    assert names == ["05:30"] + [f"{h:02d}:00" for h in range(6, 20)] and cfg.problems == []
    cfg = fp.load_config({"POCKET_CONCIERGE_FRAME_PUSH": FRAME, "POCKET_CONCIERGE_FRAME_PUSH_TIMES": "18:00, 7:15,x"})
    assert [t.strftime("%H:%M") for t in cfg.times] == ["07:15", "18:00"]
    assert any("x" in pr for pr in cfg.problems)
    cfg = fp.load_config({"POCKET_CONCIERGE_FRAME_PUSH": FRAME,
                          "POCKET_CONCIERGE_FRAME_PUSH_TIMES": "06:00,08:00-10:00/30,21:00"})
    assert [t.strftime("%H:%M") for t in cfg.times] == ["06:00", "08:00", "08:30", "09:00", "09:30", "10:00", "21:00"]
    bad = fp.load_config({"POCKET_CONCIERGE_FRAME_PUSH": FRAME, "POCKET_CONCIERGE_FRAME_PUSH_TIMES": "25:00,08:00-09:00/1"})
    assert len(bad.times) == 15 and len(bad.problems) == 3
    times = fp.load_config({"POCKET_CONCIERGE_FRAME_PUSH": FRAME}).times
    assert fp.slot_bounds(ts(2026, 12, 1, 8, 20), TZ, times) == (ts(2026, 12, 1, 8, 0), ts(2026, 12, 1, 9, 0))
    assert fp.slot_bounds(ts(2026, 12, 1, 5, 45), TZ, times) == (ts(2026, 12, 1, 5, 30), ts(2026, 12, 1, 6, 0))
    assert fp.slot_bounds(ts(2026, 12, 1, 23, 0), TZ, times) == (ts(2026, 12, 1, 19, 0), ts(2026, 12, 2, 5, 30))
    assert fp.slot_bounds(ts(2026, 12, 2, 3, 0), TZ, times) == (ts(2026, 12, 1, 19, 0), ts(2026, 12, 2, 5, 30))
    view = [fp.slot_view(ts(2026, 12, 1, h, m), TZ, times) for h, m in ((5, 30), (6, 0), (12, 0), (18, 0), (19, 0))]
    assert view == ["morgen", "mittag", "mittag", "mittag", "abend"]


def test_phase_from_upload_time_when_card_has_none(env):
    """Spec 030: Karte ohne phase → Phase der Ansicht (Start morgen, stündlich mittag, Abschluss abend); Upload nur,
    wenn sich das Bild ändert."""
    raw = day_card("heute-2026-12-01")
    del raw["day"]["phase"]
    card = cardlib.parse_payload(json.dumps(raw), "concierge")[0][0]
    assert card["day"]["phase_auto"] is True
    env.db.execute("INSERT INTO cards(job, body, ts) VALUES('concierge', ?, 0)", (json.dumps(card),))
    env.db.commit()
    p = env.pusher()
    for h, m in ((5, 30), (6, 0), (12, 0), (18, 0), (19, 0)):
        run(env, p, ts(2026, 12, 1, h, m))
    assert len(env.calls()) == 3 and len({c["sha"] for c in env.calls()}) == 3   # 05:30, 06:00, 19:00
    c = fp.select_card(Path(env.vars["PDC_DATA"]) / "pdc.db", dt.date(2026, 12, 1))
    body = json.loads(c.body)
    assert cardlib.phase_at(body, dt.datetime(2026, 12, 1, 12, 0))["day"]["phase"] == "mittag"
    assert cardlib.phase_at(body, dt.datetime(2026, 12, 1, 7, 0), "mittag")["day"]["phase"] == "mittag"
    assert cardlib.phase_at(body, None, "abend")["day"]["phase"] == "abend"
    # Karte mit eigener Phase bleibt, wie sie ist
    fixed = cardlib.parse_payload(json.dumps(day_card("heute-2026-12-01")), "concierge")[0][0]
    assert "phase_auto" not in fixed["day"]
    assert cardlib.phase_at(fixed, dt.datetime(2026, 12, 1, 17, 0), "abend") is fixed


def test_no_card_at_upload_time_is_fetched_later_in_window(env):
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 5, 30))
    assert env.calls() == []
    env.add("heute-2026-12-01")
    run(env, p, ts(2026, 12, 1, 6, 10))
    assert len(env.calls()) == 1
    env.add("heute-2026-12-01", "Neu")
    run(env, p, ts(2026, 12, 1, 6, 20))
    assert len(env.calls()) == 1


def test_failure_is_retried_at_most_until_next_upload_time(env):
    env.add("heute-2026-12-01")
    env.plan({"rc": 1, "status": 500}, {"rc": 0, "status": 200})
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 11, 59, 30))
    state = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert state["not_before"] == ts(2026, 12, 1, 12, 0)        # Backoff 60 s, gekappt auf 12:00
    run(env, p, ts(2026, 12, 1, 12, 0))
    assert len(env.calls()) == 2
    state = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert state["slot"] == ts(2026, 12, 1, 12, 0)


def test_closing_is_day_card_in_phase_evening_and_quiet_night(env):
    """Spec 030/041: Abschluss zur letzten Uploadzeit (19:00) = Tageskarte in Phase abend, auch wenn sie eine eigene
    Phase hat; über Nacht bis 05:30 kein Upload."""
    env.add("heute-2026-12-01", "Tag")
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 8, 0))
    run(env, p, ts(2026, 12, 1, 18, 0))
    assert len(env.calls()) == 1                     # tagsüber gleiches Bild, kein Upload
    run(env, p, ts(2026, 12, 1, 19, 0))
    assert len(env.calls()) == 2                     # Abschluss: Phase abend erzwungen, neues Bild
    env.add("heute-2026-12-01", "Spaeter")
    env.add("heute-2026-12-02", "Neu")
    for h in (21, 23):
        run(env, p, ts(2026, 12, 1, h, 0))
    run(env, p, ts(2026, 12, 2, 4, 0))
    run(env, p, ts(2026, 12, 2, 5, 29, 59))
    assert len(env.calls()) == 2
    run(env, p, ts(2026, 12, 2, 5, 30))
    assert len(env.calls()) == 3


def test_legacy_evening_card_becomes_day_card(env):
    """Spec 041: eine alte Abendkarte (day-summary, abend-T) landet als heute-T in Phase abend mit done."""
    env.add("abend-2026-12-01", "Abend", layout="day-summary")
    c = fp.select_card(Path(env.vars["PDC_DATA"]) / "pdc.db", dt.date(2026, 12, 1))
    body = json.loads(c.body)
    assert c.key == "heute-2026-12-01" and body["layout"] == "day"
    assert body["day"]["phase"] == "abend" and body["day"]["done"] == []
    assert cardlib.is_closing(body["day"])


def test_newest_day_card_wins(env):
    env.add("heute-2026-12-01", "Tag")
    env.add("heute-2026-12-01", "Spaet")
    expected = fp.select_card(Path(env.vars["PDC_DATA"]) / "pdc.db", dt.date(2026, 12, 1))
    assert expected.key == "heute-2026-12-01" and "Spaet" in expected.body


# ---------- Fehlerwege ----------

def test_429_respects_retry_after(env):
    env.add("heute-2026-12-01")
    env.plan({"rc": 1, "status": 429, "headers": {"retry-after": "40"}}, {"rc": 0, "status": 200})
    p = env.pusher()
    t0 = ts(2026, 12, 1, 8, 0)
    run(env, p, t0)
    run(env, p, t0 + 39)
    assert len(env.calls()) == 1
    run(env, p, t0 + 40)
    assert len(env.calls()) == 2
    assert env.inbox() == []


def test_5xx_and_network_backoff_grows(env):
    env.add("heute-2026-12-01")
    env.plan({"rc": 1, "status": 503}, {"rc": 1, "stderr": ["pocket-secret: upstream: Ziel nicht erreichbar"]},
             {"rc": 69, "stderr": ["pocket-secret: Broker nicht erreichbar"]}, {"rc": 0, "status": 200})
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    run(env, p, t)
    run(env, p, t + 59)
    assert len(env.calls()) == 1
    run(env, p, t + 60)                  # nach 60 s
    run(env, p, t + 60 + 119)
    assert len(env.calls()) == 2
    run(env, p, t + 180)                 # nach 120 s
    assert len(env.calls()) == 3
    run(env, p, t + 180 + 240)           # nach 240 s
    assert len(env.calls()) == 4
    st = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert st["failures"] == 0 and st["last_result"] == "ok HTTP 200"
    assert any("HTTP 503" in line for line in p.logs)


def test_sealed_notifies_once_then_uploads_latest(env):
    env.add("heute-2026-12-01", "Eins")
    sealed = {"rc": 75, "stderr": ["pocket-secret: sealed: Tresor versiegelt"]}
    env.plan(*[sealed] * 5, {"rc": 0, "status": 200})
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    for i in range(5):
        run(env, p, t + i * 300)
        if i == 2:
            env.add("heute-2026-12-01", "Zwei")
    assert len(env.calls()) == 5
    msgs = env.inbox()
    assert len(msgs) == 1 and "versiegelt" in msgs[0] and FRAME in msgs[0]
    run(env, p, t + 5 * 300)
    assert len(env.calls()) == 6
    up = t + 5 * 300
    latest = fp.render(fp.select_card(Path(env.vars["PDC_DATA"]) / "pdc.db", dt.date(2026, 12, 1)), "picpak-400x300",
                       dt.datetime(2026, 12, 1, 8, 0, tzinfo=TZ), "mittag", fp.stamp_text(up, TZ))
    assert env.calls()[-1]["sha"] == hashlib.sha256(latest).hexdigest()
    # nach Erfolg darf derselbe Fehler wieder melden (nächste Uploadzeit)
    env.add("heute-2026-12-01", "Drei")
    env.plan(sealed)
    run(env, p, ts(2026, 12, 1, 12, 0))
    assert len(env.inbox()) == 2


def test_rate_limited_by_broker_is_silent(env):
    env.add("heute-2026-12-01")
    env.plan({"rc": 75, "stderr": ["pocket-secret: rate_limited: Zu viele Aufrufe je Minute"]})
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    run(env, p, t)
    run(env, p, t + 59)
    assert len(env.calls()) == 1 and env.inbox() == []
    run(env, p, t + 60)
    assert len(env.calls()) == 2


def test_no_grant_requests_once_and_notifies_once(env):
    env.add("heute-2026-12-01")
    nogrant = {"rc": 77, "stderr": ["pocket-secret: no_grant: Keine Freigabe"]}
    env.plan(nogrant, nogrant, nogrant)
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    run(env, p, t)
    run(env, p, t + 600)
    assert len(env.calls()) == 1                       # 30 min Pause
    run(env, p, t + 1800)
    run(env, p, t + 3600)
    assert len(env.calls()) == 3
    req = env.calls("request")
    assert len(req) == 1 and req[0]["args"][:2] == ["request", FRAME]
    assert "--dauer" in req[0]["args"] and "unbefristet" in req[0]["args"]
    msgs = env.inbox()
    assert len(msgs) == 1 and "dienst:pocket-frame-push" in msgs[0] and "#7" in msgs[0]


def test_failed_inbox_is_retried_on_next_error(env):
    env.add("heute-2026-12-01")
    sealed = {"rc": 75, "stderr": ["pocket-secret: sealed: x"]}
    env.plan(sealed, sealed)
    (env.work / "inbox-fails").write_text("")
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    run(env, p, t)
    assert env.inbox() == []
    (env.work / "inbox-fails").unlink()
    run(env, p, t + 300)
    assert len(env.inbox()) == 1


def test_two_frames_have_own_state(env):
    env.vars["POCKET_CONCIERGE_FRAME_PUSH"] = f"{FRAME} rahmen-zwei:picpak"
    env.add("heute-2026-12-01")
    env.plan({"rc": 0, "status": 200}, {"rc": 1, "status": 429, "headers": {"retry-after": "120"}})
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 8, 0))
    st = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"]
    assert st[FRAME]["hash"] and not st["rahmen-zwei"]["hash"]
    assert [c["args"][1] for c in env.calls()] == [FRAME, "rahmen-zwei"]


def test_missing_database_does_not_crash(env, tmp_path):
    p = env.pusher(PDC_DATA=str(tmp_path / "fehlt"))
    run(env, p, ts(2026, 12, 1, 8, 0))
    run(env, p, ts(2026, 12, 1, 8, 0, 5))
    assert len([x for x in p.logs if "nicht lesbar" in x]) == 1
    assert env.calls() == []


def test_logs_without_card_text(env):
    env.add("heute-2026-12-01", "Geheimtermin")
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 8, 0))
    assert p.logs and not any("Geheimtermin" in x for x in p.logs)


# ---------- Status ----------

def test_status_lines(env):
    cfg = fp.load_config(env.vars)
    assert fp.status_lines(cfg, ts(2026, 12, 1, 7, 0))[0].startswith(f"  {FRAME} (picpak-400x300): letzter Upload noch keiner")
    env.add("heute-2026-12-01")
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 8, 0))
    (line,) = fp.status_lines(cfg, ts(2026, 12, 1, 8, 1))
    assert "letzter Upload 01.12. 08:00, heute-2026-12-01" in line
    assert "Ergebnis ok HTTP 200 (01.12. 08:00)" in line and "nächster geplant 01.12. 09:00" in line
    off = fp.load_config({**env.vars, "POCKET_CONCIERGE_FRAME_PUSH": ""})
    assert fp.status_lines(off)[0].startswith("Bilderrahmen: aus")
    gone = fp.load_config({**env.vars, "POCKET_CONCIERGE_FRAME_PUSH": "", "PDC_FRAME_PUSH_STATE": "/nirgends/x"})
    assert fp.status_lines(gone) == []


# ---------- Neustart und Nachfrage beim Broker (Nachtrag: Backoff übersteht keinen Neustart) ----------

NOGRANT = {"rc": 77, "stderr": ["pocket-secret: no_grant: Keine Freigabe"]}
SEALED = {"rc": 75, "stderr": ["pocket-secret: sealed: Tresor versiegelt"]}


def test_restart_drops_noperm_backoff_and_tries_at_once(env):
    env.add("heute-2026-12-01")
    env.plan(NOGRANT, {"rc": 0, "status": 200})
    t = ts(2026, 12, 1, 8, 0)
    run(env, env.pusher(), t)
    st = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert st["not_before"] == t + fp.WAIT_NOPERM and st["wait"] == "noperm:no_grant"
    env.now = t + 120
    p = env.pusher()                                    # Neustart, Freigabe inzwischen erteilt
    run(env, p, t + 120)
    assert len(env.calls()) == 2 and env.calls()[-1]["args"][0] == "http"
    assert any("verworfen" in x for x in p.logs)
    st = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert st["last_result"] == "ok HTTP 200" and st["wait"] == "" and st["not_before"] == 0


def test_restart_drops_backoff_of_old_state_file(env):
    env.add("heute-2026-12-01")
    t = ts(2026, 12, 1, 8, 0)
    old = {k: v for k, v in fp.new_frame_state().items() if k not in ("wait", "probe_at")}
    old.update(not_before=t + 1700, failures=1, last_result="nicht erlaubt (no_grant, Exit-Code 77)")
    fp.save_state(Path(env.vars["PDC_FRAME_PUSH_STATE"]), {"version": 1, "frames": {FRAME: old}})
    run(env, env.pusher(), t)
    assert len(env.calls()) == 1


def test_restart_keeps_429_but_not_beyond_stored_time(env):
    env.add("heute-2026-12-01")
    env.plan({"rc": 1, "status": 429, "headers": {"retry-after": "600"}}, {"rc": 0, "status": 200})
    t = ts(2026, 12, 1, 8, 0)
    run(env, env.pusher(), t)
    env.now = t + 60
    p = env.pusher()                                    # Neustart: Retry-After gilt weiter
    run(env, p, t + 60)
    run(env, p, t + 599)
    assert len(env.calls()) == 1
    run(env, p, t + 600)
    assert len(env.calls()) == 2
    # gespeicherter Zeitpunkt weit in der Zukunft (Uhr gesprungen): höchstens RETRY_AFTER_MAX ab Start
    state = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())
    state["frames"][FRAME].update(hash="", not_before=t + 10 * 86400, wait="retry_after")
    fp.save_state(Path(env.vars["PDC_FRAME_PUSH_STATE"]), state)
    env.now = t + 700
    env.plan({"rc": 0, "status": 200})
    p = env.pusher()
    assert p.state["frames"][FRAME]["not_before"] == t + 700 + fp.RETRY_AFTER_MAX


def test_done_window_survives_restart(env):
    env.add("heute-2026-12-01", "Eins")
    t = ts(2026, 12, 1, 8, 0)
    run(env, env.pusher(), t)
    env.add("heute-2026-12-01", "Zwei")
    env.now = t + 10
    p = env.pusher()
    run(env, p, t + 10)
    run(env, p, t + 600)
    assert len(env.calls()) == 1
    run(env, p, ts(2026, 12, 1, 12, 0))
    assert len(env.calls()) == 2


def test_grant_while_waiting_uploads_within_a_minute(env):
    env.add("heute-2026-12-01")
    env.plan(NOGRANT, {"rc": 0, "status": 200})
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    for i in range(0, 300, 5):                          # 5 min ohne Freigabe: nur billige Nachfragen
        run(env, p, t + i)
    assert len(env.calls()) == 1
    assert 4 <= len(env.calls("list")) <= 5             # höchstens eine je Minute
    (env.work / "grants").write_text(FRAME)
    granted_at = t + 300
    for i in range(0, 65, 5):
        run(env, p, granted_at + i)
        if len(env.calls()) == 2:
            break
    assert len(env.calls()) == 2 and env.now - granted_at <= 60
    assert len(env.inbox()) == 1                        # Hinweis nur einmal
    st = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert st["last_result"] == "ok HTTP 200"


def test_other_grant_does_not_trigger_upload(env):
    env.add("heute-2026-12-01")
    env.plan(NOGRANT)
    (env.work / "grants").write_text("anderer-zugang")
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    for i in range(0, 200, 5):
        run(env, p, t + i)
    assert len(env.calls()) == 1 and len(env.calls("list")) >= 3


def test_unsealed_while_waiting_uploads_within_a_minute(env):
    env.add("heute-2026-12-01")
    env.plan(SEALED, SEALED, {"rc": 0, "status": 200})
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    for i in range(0, 120, 5):
        run(env, p, t + i)
    assert len(env.calls()) == 1 and len(env.calls("status")) == 1   # bei 60 s
    (env.work / "ready").write_text("")
    for i in range(120, 185, 5):
        run(env, p, t + i)
        if len(env.calls()) == 2:
            break
    assert len(env.calls()) == 2 and env.now - (t + 120) <= 60
    assert len(env.inbox()) == 1


def test_no_probe_for_429_or_server_errors(env):
    env.add("heute-2026-12-01")
    env.plan({"rc": 1, "status": 429, "headers": {"retry-after": "300"}})
    p = env.pusher()
    t = ts(2026, 12, 1, 8, 0)
    for i in range(0, 200, 5):
        run(env, p, t + i)
    assert env.calls("list") == [] and env.calls("status") == [] and len(env.calls()) == 1


def test_granted_parses_listing():
    out = ("Identität: dienst:x\nFreigaben:\n  a-rahmen                     benutzen  bis Widerruf\n"
           "Anfragen:\n  #3   b-rahmen                     offen\nGeheimnisse (Namen):\n  c  PUT /x\n")
    assert fp.granted(out) == {"a-rahmen"}
    assert fp.granted("Freigaben:\n  (keine)\nAnfragen:\n") == set()


def test_upload_has_stand_stamp_but_hash_without(env):
    """Spec 036: hochgeladen wird das Bild mit „Stand HH:MM“; die Uhrzeit allein löst keinen Upload aus."""
    env.add("heute-2026-12-01")
    p = env.pusher()
    run(env, p, ts(2026, 12, 1, 8, 0))
    run(env, p, ts(2026, 12, 1, 9, 0))
    run(env, p, ts(2026, 12, 1, 10, 0))
    assert len(env.calls()) == 1
    c = fp.select_card(Path(env.vars["PDC_DATA"]) / "pdc.db", dt.date(2026, 12, 1))
    at = dt.datetime(2026, 12, 1, 8, 0, tzinfo=TZ)
    stamped = fp.render(c, "picpak-400x300", at, "mittag", fp.stamp_text(ts(2026, 12, 1, 8, 0), TZ))
    plain = fp.render(c, "picpak-400x300", at, "mittag")
    assert env.calls()[0]["sha"] == hashlib.sha256(stamped).hexdigest() != hashlib.sha256(plain).hexdigest()
    state = json.loads(Path(env.vars["PDC_FRAME_PUSH_STATE"]).read_text())["frames"][FRAME]
    assert state["hash"] == hashlib.sha256(plain).hexdigest()
    assert fp.stamp_text(ts(2026, 12, 1, 13, 0), TZ) == "Stand 13:00"


def test_render_nur_aus_tile_raster(monkeypatch):
    """Spec 042 (FR-008): das hochgeladene Bild entsteht über to_png(render(…)), Variante aus PDC_PICPAK_THEME."""
    import tileraster
    body = {"v": 1, "layout": "day", "day": {"date": "2026-12-02", "phase": "morgen", "todos": [{"id": "t1", "s": "A"}]}}
    card = fp.Card(seq=1, key="heute-2026-12-02", body=json.dumps(body))
    monkeypatch.delenv("PDC_PICPAK_THEME", raising=False)
    png = fp.render(card, "picpak-400x300", stamp="Stand 07:00")
    assert png == tileraster.to_png(tileraster.render(body, "picpak-400x300", stamp="Stand 07:00"), "picpak-rot")
    monkeypatch.setenv("PDC_PICPAK_THEME", "gelb")
    assert fp.render(card, "picpak-400x300") == tileraster.to_png(tileraster.render(body, "picpak-400x300"),
                                                                  "picpak-gelb")
