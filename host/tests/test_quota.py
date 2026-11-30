"""Quota-Management (host/lib/quota.py, Spec 003) mit synthetischen Verläufen und Auftragsdateien.

Alle Daten sind erfunden. Der Text GEHEIM steht in Verläufen und Aufträgen und darf in keiner Ausgabe auftauchen.
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE.parent.parent / "server"))

import quota  # noqa: E402

T0 = dt.datetime(2026, 11, 29, 7, 0, tzinfo=dt.timezone.utc).timestamp()   # So 07:00 UTC
SECRET = "GEHEIM"


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.home = tmp_path / "home"
        self.calls = tmp_path / "calls.jsonl"
        self.mp = monkeypatch
        for role in ("concierge", "bauen", "wissen"):
            for sub in ("", "done", "parked"):
                (self.home / "roles" / role / "inbox" / sub).mkdir(parents=True, exist_ok=True)
        fake = tmp_path / "fake"
        fake.mkdir()
        for name in ("inbox", "card"):
            p = fake / name
            p.write_text("#!/usr/bin/env python3\nimport json, sys\n"
                         f"open({str(self.calls)!r}, 'a').write(json.dumps({{'cmd': {name!r}, 'args': sys.argv[1:],"
                         " 'stdin': sys.stdin.read() if '-' in sys.argv[1:] else ''}) + '\\n')\n")
            p.chmod(0o755)
        env = {"POCKET_CONCIERGE_HOME": str(self.home), "POCKET_CONCIERGE_ROLES": "concierge bauen wissen",
               "POCKET_CONCIERGE_TZ": "UTC", "POCKET_QUOTA_NOW": str(T0),
               "POCKET_QUOTA_INBOX_CMD": str(fake / "inbox"), "POCKET_QUOTA_CARD_CMD": str(fake / "card")}
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        for k in ("POCKET_QUOTA_WARN", "POCKET_QUOTA_SAVE", "LIMIT_BACKOFF", "POCKET_QUOTA_SAFETY", "POCKET_QUOTA_CARD"):
            monkeypatch.delenv(k, raising=False)
        self.n = 0

    def at(self, t):
        self.mp.setenv("POCKET_QUOTA_NOW", str(t))

    def project(self, role):
        d = self.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.home / "roles" / role))
        d.mkdir(parents=True, exist_ok=True)
        return d

    def write(self, role, *objs, sub=False):
        d = self.project(role)
        if sub:
            d = d / "s1" / "subagents"
            d.mkdir(parents=True, exist_ok=True)
        with open(d / ("agent-1.jsonl" if sub else "s1.jsonl"), "a") as f:
            for o in objs:
                f.write(json.dumps(o) + "\n")

    def reply(self, t, mid=None, model="claude-opus-x", inp=10, out=100, cr=0, cw=0):
        self.n += 1
        return {"type": "assistant", "timestamp": iso(t), "requestId": f"r{mid or self.n}",
                "message": {"id": mid or f"m{self.n}", "model": model, "role": "assistant",
                            "content": [{"type": "text", "text": SECRET}],
                            "usage": {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr,
                                      "cache_creation_input_tokens": cw}}}

    def user(self, t):
        return {"type": "user", "timestamp": iso(t), "message": {"role": "user", "content": SECRET}}

    def limit(self, t, reset=None, rtype="five_hour", text="You've hit your 5-hour limit · resets 8am (UTC)"):
        o = {"type": "assistant", "timestamp": iso(t), "error": "rate_limit", "isApiErrorMessage": True,
             "apiError": "usage_limit_reached", "apiErrorStatus": 429,
             "message": {"id": f"x{t}", "model": "<synthetic>", "role": "assistant",
                         "content": [{"type": "text", "text": text}],
                         "usage": {"input_tokens": 0, "output_tokens": 0}}}
        if reset is not None:
            o["quotaLimits"] = {"status": "rejected", "resetsAt": reset, "rateLimitType": rtype}
        return o

    def job(self, role, name, created, sub="", priority="normal", frm="concierge", kind=None, park=None, done_at=None,
            body=SECRET):
        head = ["---", f"id: {name}", f"from: {frm}", f"to: {role}", f"created: {iso(created)}",
                f"priority: {priority}", f"reply_to: {frm}"]
        if kind:
            head.append(f"kind: {kind}")
        if park:
            head.append(f"park_reason: {park}")
        p = self.home / "roles" / role / "inbox" / sub / f"{name}.md"
        p.write_text("\n".join(head + ["---", "", body, ""]))
        if done_at is not None:
            os.utime(p, (done_at, done_at))
        return p

    def rate(self, role, week, five=10.0, ts=None, week_reset=None):
        q = self.home / ".local" / "state" / "pocket-concierge" / "quota"
        q.mkdir(parents=True, exist_ok=True)
        (q / f"rate-{role}.json").write_text(json.dumps({
            "ts": ts or T0, "five_hour": {"pct": five, "resets_at": T0 + 3600},
            "seven_day": {"pct": week, "resets_at": week_reset or T0 + 3 * 86400}}))

    def state(self):
        p = self.home / ".local" / "state" / "pocket-concierge" / "quota" / "state.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def calls_list(self):
        if not self.calls.exists():
            return []
        return [json.loads(x) for x in self.calls.read_text().splitlines()]

    def run(self, capsys, *argv, stdin=None):
        if stdin is not None:
            self.mp.setattr(sys, "stdin", __import__("io").StringIO(stdin))
        rc = quota.main(list(argv))
        out = capsys.readouterr()
        return rc, out.out, out.err


@pytest.fixture
def w(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


# --- Pause ---------------------------------------------------------------------------

def test_limit_entry_sets_pause_until_reset(w, capsys):
    reset = T0 + 3600
    w.write("concierge", w.reply(T0 - 600), w.limit(T0 - 60, reset))
    rc, out, err = w.run(capsys, "scan")
    assert rc == 0
    p = w.state()["pause"]
    assert p["until"] == reset + 120 and p["kind"] == "five_hour" and p["source"] == "transcript"
    assert p["role"] == "concierge" and p["resumed"] is False
    assert (w.home / ".local/state/pocket-concierge/paused-until").read_text().strip() == str(int(reset + 120))
    assert SECRET not in out + err


def test_reset_from_text_when_number_missing(w, capsys):
    w.write("bauen", w.limit(T0 - 30))       # „resets 8am (UTC)“, jetzt 07:00 UTC
    w.run(capsys, "scan")
    p = w.state()["pause"]
    assert p["source"] == "text" and p["until"] == T0 + 3600 + 120


def test_parse_reset_variants():
    utc = dt.timezone.utc
    assert quota.parse_reset("resets 6:20pm (UTC)", T0, utc) == T0 + 11 * 3600 + 20 * 60
    assert quota.parse_reset("· resets 6am (UTC)", T0, utc) == T0 + 23 * 3600          # vorbei → morgen
    dec3 = dt.datetime(2026, 12, 3, 9, 0, tzinfo=utc).timestamp()
    assert quota.parse_reset("You've hit your weekly limit · resets Dec 3, 9am (UTC)", T0, utc) == dec3
    berlin = quota.get_tz("Europe/Berlin")
    assert quota.parse_reset("resets 9am (Europe/Berlin)", T0, utc) == T0 + 3600       # 09:00 MEZ = 08:00 UTC
    assert berlin is not None
    assert quota.parse_reset("resets soon", T0, utc) is None
    assert quota.parse_reset("resets 14 (UTC)", T0, utc) is None


def test_implausible_reset_falls_back(w, capsys):
    w.write("concierge", w.limit(T0 - 10, T0 + 10 * 86400))
    w.run(capsys, "scan")
    p = w.state()["pause"]
    assert p["source"] == "fallback" and p["until"] == T0 - 10 + 3600


def test_pause_only_extends(w, capsys):
    w.write("concierge", w.limit(T0 - 100, T0 + 7200))
    w.run(capsys, "scan")
    w.write("bauen", w.limit(T0 - 50, T0 + 3600))
    w.run(capsys, "scan")
    assert w.state()["pause"]["until"] == T0 + 7200 + 120
    w.write("wissen", w.limit(T0 - 20, T0 + 3 * 86400, rtype="seven_day"))
    w.run(capsys, "scan")
    p = w.state()["pause"]
    assert p["until"] == T0 + 3 * 86400 + 120 and p["kind"] == "seven_day" and p["role"] == "wissen"


def test_old_limit_entry_no_pause(w, capsys):
    w.write("concierge", w.limit(T0 - 9000, T0 - 7200), w.reply(T0 - 7000))
    w.run(capsys, "scan")
    assert "pause" not in w.state()
    rc, out, _ = w.run(capsys, "mode")
    assert out.strip() == "normal"


def test_incremental_scan_reads_each_line_once(w, capsys):
    w.write("concierge", w.reply(T0 - 50))
    w.run(capsys, "scan")
    w.write("concierge", w.limit(T0 - 10, T0 + 600))
    w.run(capsys, "scan")
    assert w.state()["pause"]["until"] == T0 + 720
    w.run(capsys, "resume")
    w.run(capsys, "scan")                          # derselbe Eintrag setzt die Pause nicht erneut
    assert w.state()["pause"]["until"] == T0


def test_pane_only_new_message_counts(w, capsys):
    text = "foo\nYou've hit your 5-hour limit · resets 9am (UTC)\n"
    w.run(capsys, "scan", "--role", "bauen", "--pane", "--before", "1", stdin=text)
    assert "pause" not in w.state()
    w.run(capsys, "scan", "--role", "bauen", "--pane", "--before", "0", stdin=text)
    p = w.state()["pause"]
    assert p["source"] == "text" and p["until"] == T0 + 2 * 3600 + 120 and p["role"] == "bauen"
    rc, _, _ = w.run(capsys, "is-interrupted", "bauen")
    assert rc == 0


def test_pane_without_time_uses_fallback(w, capsys):
    w.run(capsys, "scan", "--role", "bauen", "--pane", stdin="Claude usage limit reached.\n")
    assert w.state()["pause"]["until"] == T0 + 3600


def test_count_limit_lines(w, capsys):
    _, out, _ = w.run(capsys, "count-limit-lines", stdin="a\nYou've hit your weekly limit\nb\n")
    assert out.strip() == "1"


def test_manual_pause_and_resume(w, capsys):
    rc, _, _ = w.run(capsys, "pause", "2000-01-01 10:00")
    assert rc == 2
    rc, _, _ = w.run(capsys, "pause", "kein datum")
    assert rc == 2
    rc, out, _ = w.run(capsys, "pause", "09:30")
    assert rc == 0 and w.state()["pause"]["until"] == T0 + 2.5 * 3600 and w.state()["pause"]["kind"] == "manual"
    assert w.run(capsys, "pending-resume")[0] == 1
    w.run(capsys, "resume")
    assert w.run(capsys, "pending-resume")[0] == 0
    w.run(capsys, "wake-plan", "--after-pause")
    assert w.run(capsys, "pending-resume")[0] == 1


# --- Unterbrochen und Reihenfolge ------------------------------------------------------

def test_interrupted_detection(w, capsys):
    w.write("bauen", w.reply(T0 - 3600), w.limit(T0 - 1800, T0 - 60))
    w.write("wissen", w.limit(T0 - 1800, T0 - 60), w.reply(T0 - 100))           # danach weitergemacht
    w.write("concierge", w.reply(T0 - 3600))
    w.write("concierge", w.limit(T0 - 1000, T0 - 60), sub=True)                 # Unteragent
    w.run(capsys, "scan")
    assert w.run(capsys, "is-interrupted", "bauen")[0] == 0
    assert w.run(capsys, "is-interrupted", "wissen")[0] == 1
    assert w.run(capsys, "is-interrupted", "concierge")[0] == 0
    w.run(capsys, "woke", "bauen", "--continued")
    assert w.run(capsys, "is-interrupted", "bauen")[0] == 1
    w.run(capsys, "woke", "concierge")                                           # ohne Anstoß: bleibt markiert
    assert w.run(capsys, "is-interrupted", "concierge")[0] == 0


def test_wake_plan_order(w, capsys):
    w.job("wissen", "n-old", T0 - 7200)
    w.job("concierge", "n", T0 - 9000)
    w.job("concierge", "u", T0 - 600, priority="dringend")
    w.write("bauen", w.reply(T0 - 20000), w.limit(T0 - 10000, T0 - 600))        # unterbrochen, älter als n-old
    w.run(capsys, "scan")
    _, out, _ = w.run(capsys, "wake-plan")
    assert out.split("\n")[:3] == ["concierge dringend 0", "bauen unterbrochen 1", "wissen normal 0"]


def test_wake_plan_none_and_paused(w, capsys):
    assert w.run(capsys, "wake-plan")[1] == ""
    w.job("wissen", "a", T0 - 100)
    w.run(capsys, "pause", "+1 hour")
    assert w.run(capsys, "wake-plan")[1] == ""


def test_save_mode_only_urgent(w, capsys):
    w.rate("concierge", 96)
    w.job("wissen", "a", T0 - 100)
    w.job("bauen", "b", T0 - 50, priority="dringend")
    w.write("concierge", w.reply(T0 - 9000), w.limit(T0 - 8000, T0 - 600))
    w.run(capsys, "scan")
    assert w.run(capsys, "mode")[1].strip() == "save"
    assert w.run(capsys, "wake-plan")[1].strip() == "bauen dringend 0"
    assert w.run(capsys, "is-interrupted", "concierge")[0] == 0                  # bleibt markiert


def test_after_pause_releases_only_quota_parked(w, capsys):
    w.job("wissen", "q", T0 - 100, sub="parked", park="quota")
    w.job("wissen", "r", T0 - 100, sub="parked")
    w.write("concierge", w.limit(T0 - 7200, T0 - 600))
    w.at(T0 - 7000)
    w.run(capsys, "scan")                                        # Limit während der Pause erkannt
    assert w.run(capsys, "pending-resume")[0] == 1
    w.at(T0)
    assert w.run(capsys, "pending-resume")[0] == 0
    _, out, _ = w.run(capsys, "wake-plan", "--after-pause")
    inbox = w.home / "roles" / "wissen" / "inbox"
    assert (inbox / "q.md").exists() and (inbox / "parked" / "r.md").exists()
    assert "wissen normal 0" in out and "concierge unterbrochen 1" in out
    assert w.state()["pause"]["resumed"] is True


# --- Statistik ----------------------------------------------------------------------

def test_stats_dedupe_shares_kinds(w, capsys):
    r = w.reply(T0 - 3000, mid="same", out=1000)
    w.write("concierge", r, r, r)                                # eine Antwort, drei Blöcke
    w.job("concierge", "web1", T0 - 3100, sub="done", frm="web", done_at=T0 - 2900)
    w.write("bauen", w.reply(T0 - 1000, out=1000), w.reply(T0 - 500, out=1000, model="claude-haiku-x"))
    w.job("bauen", "nacht", T0 - 1100, kind="nightly")           # offen bis jetzt
    w.write("wissen", w.reply(T0 - 200, out=1000), w.user(T0 - 210))
    rc, out, err = w.run(capsys, "stats", "--json")
    s = json.loads(out)
    assert s["estimate"] is True
    roles = {r["role"]: r for r in s["roles"]}
    unit = 10 + 5 * 1000
    assert roles["concierge"]["replies"] == 1 and roles["concierge"]["weight"] == unit
    assert roles["bauen"]["weight"] == pytest.approx(unit + 0.2 * unit)
    kinds = {k["kind"]: k["weight"] for k in s["kinds"]}
    assert kinds == pytest.approx({"web": unit, "nightly": 1.2 * unit, "direct": unit})
    assert s["days_detail"][0]["day"] == "2026-11-29"
    assert SECRET not in out + err


def test_stats_days_filter_and_subagents(w, capsys):
    w.write("concierge", w.reply(T0 - 3 * 86400))
    w.write("concierge", w.reply(T0 - 100), sub=True)
    s = json.loads(w.run(capsys, "stats", "--json", "--days", "1")[1])
    assert s["roles"][0]["replies"] == 1 and s["roles"][0]["subagents_share"] == 100.0
    assert w.run(capsys, "stats", "--days", "0")[0] == 2


def test_stats_triage_separat(w, capsys):
    """Spec 024: Verbrauch der Eingangs-Triage als eigene Rolle „triage“, Auftragsart „eingang“."""
    state = w.home / ".local" / "state" / "pocket-concierge"
    state.mkdir(parents=True, exist_ok=True)
    lines = [{"ts": T0 - 100, "model": "claude-haiku-5-5", "usage": {"input_tokens": 1000, "output_tokens": 100}},
             {"ts": T0 - 3 * 86400, "model": "claude-haiku-5-5", "usage": {"input_tokens": 1}}, "kaputt"]
    (state / "eingang-triage.jsonl").write_text("\n".join(json.dumps(x) if isinstance(x, dict) else x
                                                          for x in lines) + "\n")
    s = json.loads(w.run(capsys, "stats", "--json", "--days", "1")[1])
    roles = {r["role"]: r for r in s["roles"]}
    assert roles["triage"]["weight"] == pytest.approx(0.2 * (1000 + 5 * 100))
    assert {k["kind"] for k in s["kinds"]} == {"eingang"}
    _, out, _ = w.run(capsys, "stats", "--days", "1")
    assert "Eingangs-Triage" in out


def test_stats_no_data(w, capsys):
    _, out, _ = w.run(capsys, "stats")
    assert "keine Daten" in out and "nicht verfügbar" in out
    assert json.loads(w.run(capsys, "stats", "--json")[1])["roles"] == []


# --- Statuszeile, Stufen, Warnung ---------------------------------------------------------

def test_statusline_stores_numbers_only(w, capsys):
    data = {"workspace": {"current_dir": str(w.home / "roles" / "bauen" / "repo")}, "model": {"display_name": SECRET},
            "rate_limits": {"five_hour": {"used_percentage": 42.4, "resets_at": T0 + 3600},
                            "seven_day": {"used_percentage": 63, "resets_at": T0 + 86400}}}
    _, out, _ = w.run(capsys, "statusline", stdin=json.dumps(data))
    assert out.strip() == "Quota 5h 42 % · Woche 63 %"
    snap = (w.home / ".local/state/pocket-concierge/quota/rate-bauen.json").read_text()
    assert SECRET not in snap and json.loads(snap)["seven_day"]["pct"] == 63
    _, out, _ = w.run(capsys, "statusline", stdin="kaputt")
    assert out.startswith("Quota")
    _, out, _ = w.run(capsys, "status", "--json")
    d = json.loads(out)
    assert d["usage"]["seven_day"]["pct"] == 63 and d["stage"] == "normal"


def test_status_without_data(w, capsys):
    _, out, _ = w.run(capsys, "status", "--short")
    assert "nicht verfügbar" in out and "mangels Daten" in out
    assert json.loads(w.run(capsys, "status", "--json")[1])["stage"] == "unknown"


def test_expired_week_is_unknown(w, capsys):
    w.rate("concierge", 99, week_reset=T0 - 10)
    assert w.run(capsys, "mode")[1].strip() == "normal"
    assert json.loads(w.run(capsys, "status", "--json")[1])["stage"] == "unknown"


def test_warning_once_per_stage_and_week(w, capsys, monkeypatch):
    monkeypatch.setenv("POCKET_QUOTA_CARD", "0")
    w.run(capsys, "tick")
    assert w.calls_list() == []                                  # ohne Daten keine Warnung
    w.write("concierge", w.reply(T0 - 100))
    w.rate("concierge", 82)
    w.run(capsys, "tick")
    w.run(capsys, "tick")
    calls = [c for c in w.calls_list() if c["cmd"] == "inbox"]
    assert len(calls) == 1 and "--kind" in calls[0]["args"] and "quota" in calls[0]["args"]
    assert "dringend" not in calls[0]["args"] and "82 %" in calls[0]["stdin"] and SECRET not in calls[0]["stdin"]
    w.rate("concierge", 96)
    w.run(capsys, "tick")
    w.run(capsys, "tick")
    calls = [c for c in w.calls_list() if c["cmd"] == "inbox"]
    assert len(calls) == 2 and "dringend" in calls[1]["args"] and "Sparbetrieb" in calls[1]["stdin"]


def test_status_short_with_pause_and_interrupted(w, capsys):
    w.write("bauen", w.reply(T0 - 5000), w.limit(T0 - 60, T0 + 3600))
    w.run(capsys, "scan")
    _, out, _ = w.run(capsys, "status", "--short")
    assert "Quota-Pause bis So 29.11. 08:02" in out and "5-Stunden-Fenster" in out and "bauen" in out
    assert "Unterbrochen" in out and SECRET not in out


# --- Karte --------------------------------------------------------------------------

def card_ok(card):
    import cards
    rep = cards.Report()
    out = cards.validate_card(card, rep)
    assert out is not None and rep.items == [], rep.items
    assert out["key"] == "quota"
    return out


def test_card_with_data_and_pause(w, capsys):
    w.write("concierge", w.reply(T0 - 100, out=3000))
    w.write("bauen", w.reply(T0 - 100, out=1000))
    w.write("wissen", w.limit(T0 - 50, T0 + 3600))
    w.rate("concierge", 81)
    w.run(capsys, "scan")
    _, out, _ = w.run(capsys, "card")
    card = card_ok(json.loads(out))
    kinds = [e["t"] for e in card["elements"]]
    assert kinds.count("bar") == 3                               # Woche + zwei Rollen
    assert any(e.get("k") == "Pause bis" for e in card["elements"])
    assert any("Am meisten: concierge" in e.get("s", "") for e in card["elements"])
    assert SECRET not in out


def test_card_without_data(w, capsys):
    _, out, _ = w.run(capsys, "card")
    card = card_ok(json.loads(out))
    texts = " ".join(e.get("s", "") for e in card["elements"])
    assert "nicht verfügbar" in texts and not any(e["t"] == "bar" for e in card["elements"])


def test_tick_sends_card_only_on_change(w, capsys):
    w.write("concierge", w.reply(T0 - 100))
    w.run(capsys, "tick")
    w.run(capsys, "tick")
    sent = [c for c in w.calls_list() if c["cmd"] == "card"]
    assert len(sent) == 1
    w.write("bauen", w.reply(T0 - 50, out=50000))
    w.run(capsys, "tick")
    assert len([c for c in w.calls_list() if c["cmd"] == "card"]) == 2


def test_ack_paused_once(w, capsys):
    f = w.job("concierge", "j", T0 - 10, frm="web", body=f"Eingabe vom Gerät „web“ (Job abc-123, Text):\n\n{SECRET}")
    g = w.job("concierge", "k", T0 - 10)
    w.run(capsys, "ack-paused", str(f), str(g))
    assert w.calls_list() == []                                  # keine Pause
    w.run(capsys, "pause", "+1 hour")
    w.run(capsys, "ack-paused", str(f), str(g))
    w.run(capsys, "ack-paused", str(f))
    cards_ = [c for c in w.calls_list() if c["cmd"] == "card"]
    assert len(cards_) == 1 and cards_[0]["args"][:2] == ["--job", "abc-123"]
    assert SECRET not in json.dumps(cards_)


# --- Nachtwartung -------------------------------------------------------------------

def test_nightly_allowed_and_budget(w, capsys, monkeypatch):
    monkeypatch.setenv("POCKET_QUOTA_CARD", "0")
    assert w.run(capsys, "nightly-allowed")[0] == 0
    w.rate("concierge", 40)
    f = w.job("concierge", "nacht", T0, kind="nightly")
    w.run(capsys, "nightly-start", str(f))
    assert w.state()["nightly"]["start_pct"] == 40
    w.rate("concierge", 42)
    w.run(capsys, "tick")
    assert [c for c in w.calls_list() if c["cmd"] == "inbox"] == []
    w.rate("concierge", 43.5)
    w.run(capsys, "tick")
    w.run(capsys, "tick")
    calls = [c for c in w.calls_list() if c["cmd"] == "inbox"]
    assert len(calls) == 1 and "dringend" in calls[0]["args"] and "nightly" in calls[0]["args"]
    f.unlink()
    w.run(capsys, "tick")
    assert "nightly" not in w.state()


def test_nightly_max_minutes_without_data(w, capsys, monkeypatch):
    monkeypatch.setenv("POCKET_QUOTA_CARD", "0")
    f = w.job("concierge", "nacht", T0, kind="nightly")
    w.run(capsys, "nightly-start", str(f))
    w.at(T0 + 46 * 60)
    w.run(capsys, "tick")
    calls = [c for c in w.calls_list() if c["cmd"] == "inbox"]
    assert len(calls) == 1 and "Minuten" in calls[0]["stdin"]


def test_nightly_not_allowed_when_paused_or_saving(w, capsys):
    w.run(capsys, "pause", "+1 hour")
    rc, out, _ = w.run(capsys, "nightly-allowed")
    assert rc == 1 and "Pause" in out
    w.run(capsys, "resume")
    w.rate("concierge", 97)
    rc, out, _ = w.run(capsys, "nightly-allowed")
    assert rc == 1 and "Sparbetrieb" in out


def test_silent_wake_reported_once(w, capsys, monkeypatch):
    monkeypatch.setenv("POCKET_QUOTA_CARD", "0")
    w.write("bauen", w.reply(T0 - 5000))
    os.utime(next(w.project("bauen").glob("*.jsonl")), (T0 - 5000, T0 - 5000))
    w.run(capsys, "woke", "bauen")
    w.at(T0 + 1200)
    w.run(capsys, "tick")
    w.run(capsys, "tick")
    calls = [c for c in w.calls_list() if c["cmd"] == "inbox"]
    assert len(calls) == 1 and "bauen" in calls[0]["stdin"]
