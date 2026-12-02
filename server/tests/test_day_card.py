"""Spec 013: Layout-Karten „day“ und „day-summary“ (Karten-DSL 1.3)."""
import datetime as dt
import json

import pytest

import cards
from test_concierge import send_cards

DAY = {
    "v": 1, "layout": "day", "title": "Heute",
    "day": {
        "date": "2026-12-02", "phase": "mittag", "daytype": "arbeit", "theme": "Umzug planen",
        "week": [0, 2, 1, 0, 3, 0, 0],
        "events": [{"time": "09:30", "s": "Team-Runde"}, {"time": "13:00", "s": "Mittagessen"},
                   {"time": "Fr 18:00", "s": "Konzert"}],
        "todos": [{"id": "t1", "s": "Kartons besorgen", "done": False},
                  {"id": "t2", "s": "Zählerstand ablesen", "done": True},
                  {"id": "t3", "s": "Nachsendeauftrag stellen"}],
        "more": 4,
    },
}
SUMMARY = {
    "v": 1, "layout": "day-summary",
    "day": {"date": "2026-12-02", "theme": "Umzug planen",
            "done": ["Kartons besorgen", "Zählerstand ablesen", {"s": "Team-Runde"}, "Konzertkarten"],
            "postponed": [{"s": "Nachsendeauftrag stellen", "to": "Do"}, "Keller aufräumen"]},
}


def check(card):
    r = cards.Report()
    return cards.validate_card(json.loads(json.dumps(card)), r), r.items


def test_day_valid_and_complete():
    card, rep = check(DAY)
    assert rep == []
    assert card["layout"] == "day" and card["v"] == 1 and card["kind"] == "status"
    assert card["key"] == "heute-2026-12-02" and card["topic"] == "heute"
    assert "choices" not in card                      # status: keine erzwungene OK-Auswahl
    d = card["day"]
    assert d["phase"] == "mittag" and d["daytype"] == "arbeit" and d["theme"] == "Umzug planen"
    assert d["week"] == [0, 2, 1, 0, 3, 0, 0] and d["more"] == 4
    assert d["events"][0] == {"s": "Team-Runde", "time": "09:30"}
    assert d["todos"][2] == {"s": "Nachsendeauftrag stellen", "id": "t3", "done": False}
    assert d["cal"] == {"d": 2, "wd": "MI", "mon": "DEZ", "days": [30, 1, 2, 3, 4, 5, 6], "today": 2}


def test_day_fallback_elements_for_old_clients():
    card, _ = check(DAY)
    els = card["elements"]
    assert els[0] == {"t": "text", "s": "*MI 02. DEZ* · Mittag · ARBEIT"}
    assert {"t": "text", "s": "Thema: Umzug planen"} in els
    assert {"t": "list", "items": ["09:30 Team-Runde", "13:00 Mittagessen", "Fr 18:00 Konzert"]} in els
    cl = [e for e in els if e["t"] == "checklist"][0]
    assert [i["id"] for i in cl["items"]] == ["t1", "t2", "t3"] and cl["items"][1]["done"] is True
    assert els[-1] == {"t": "text", "s": "_+4 weitere_"}
    # Rückfall ist selbst eine gültige Karte nach DSL 1.1
    plain = {k: v for k, v in card.items() if k not in ("layout", "day")}
    again, rep = check(plain)
    assert again["elements"] == els and rep == []


def test_overflow_goes_to_more_and_texts_are_cut():
    c = json.loads(json.dumps(DAY))
    c["day"]["events"] += [{"time": "20:00", "s": "x"}, {"time": "21:00", "s": "y"}]
    c["day"]["todos"] += ["a", "b", "c"]
    c["day"]["todos"][0]["s"] = "Sehr langer Eintrag " * 5
    c["day"]["events"][0]["time"] = "Samstag 13:00"
    c["day"]["todos"] += ["d", "e"]
    card, rep = check(c)
    d = card["day"]
    # Spec 026: der Server behält bis zu 7 je Liste, more zählt nur den Rest
    assert len(d["events"]) == 5 and len(d["todos"]) == 7
    assert d["more"] == 3 + 2
    assert len(d["todos"][0]["s"]) <= cards.MAX_LINE and d["todos"][0]["s"].endswith("…")
    assert len(d["events"][0]["time"]) <= cards.MAX_TIME
    assert any("day.todos gekürzt" in r for r in rep) and not any("day.events gekürzt" in r for r in rep)
    # Rückfall-elements zeigen je 3 und zählen den Rest dazu
    els = card["elements"]
    assert len(next(e for e in els if e["t"] == "list")["items"]) == 3
    assert len(next(e for e in els if e["t"] == "checklist")["items"]) == 3
    assert {"t": "text", "s": "_+11 weitere_"} in els


def test_theme_three_words_24_chars():
    c = json.loads(json.dumps(DAY))
    c["day"]["theme"] = "Familie 🎉 und *Handwerk* im Haus"
    d = check(c)[0]["day"]
    assert d["theme"] == "Familie und Handwerk"
    c["day"]["theme"] = "Donaudampfschifffahrtsgesellschaft"
    assert len(check(c)[0]["day"]["theme"]) == cards.MAX_THEME


@pytest.mark.parametrize("bad", [None, 3, "x", [], {"date": "2026-02-30"}, {"events": "x", "todos": {"a": 1}},
                                 {"events": [None, 3, {"s": ""}], "todos": [[], {"id": "bad id!", "s": "ok"}]},
                                 {"more": -3, "week": "x"}, {"more": 2.5, "week": [1, True, 9, -1]},
                                 {"phase": "dämmerung", "daytype": "egal"}])
def test_bad_input_never_breaks(bad):
    card, _ = check({"v": 1, "layout": "day", "day": bad})
    assert card and card["layout"] == "day" and card["elements"]
    d = card["day"]
    assert d["phase"] in cards.PHASE_LABEL and "daytype" not in d
    assert isinstance(d["more"], int) and d["more"] >= 0
    assert all(set(t) == {"id", "s", "done"} for t in d["todos"])
    if "week" in d:
        assert len(d["week"]) == 7 and all(0 <= w <= 3 for w in d["week"])


def test_week_padded_and_clamped():
    c = json.loads(json.dumps(DAY))
    c["day"]["week"] = [1, True, 9, -1]
    assert check(c)[0]["day"]["week"] == [1, 0, 3, 0, 0, 0, 0]


def test_missing_date_and_phase_from_clock():
    r = cards.Report()
    d = cards._day("day", {}, r, now=dt.datetime(2026, 11, 30, 19, 5))
    assert d["date"] == "2026-11-30" and d["phase"] == "abend"
    assert d["cal"]["wd"] == "MO" and d["cal"]["today"] == 0 and d["cal"]["days"][0] == 30
    assert any("date" in x for x in r.items)
    assert cards._day("day", {}, r, now=dt.datetime(2026, 11, 30, 8))["phase"] == "morgen"
    assert cards._day("day", {}, r, now=dt.datetime(2026, 11, 30, 12))["phase"] == "mittag"
    assert cards._day("day", {}, r, now=dt.datetime(2026, 11, 30, 23))["phase"] == "nacht"
    assert cards._day("day-summary", {}, r, now=dt.datetime(2026, 11, 30, 8))["phase"] == "abend"


def test_english_values_and_fields_on_top_level():
    card, _ = check({"v": 1, "layout": "day", "date": "2026-12-05", "phase": "Evening", "daytype": "vacation",
                     "events": ["Kino"]})
    d = card["day"]
    assert d["phase"] == "abend" and d["daytype"] == "urlaub" and d["events"] == [{"s": "Kino"}]
    assert d["cal"]["wd"] == "SA" and d["cal"]["mon"] == "DEZ"


def test_agent_elements_replaced_key_topic_choices_kept():
    c = dict(DAY, key="mein-tag", topic="tag", kind="question", elements=[{"t": "text", "s": "x"}],
             choices=[{"label": "Später", "value": "later"}])
    card, rep = check(c)
    assert card["key"] == "mein-tag" and card["topic"] == "tag" and card["kind"] == "question"
    assert card["choices"] == [{"label": "Später", "value": "later"}]
    assert card["elements"][0]["s"].startswith("*MI") and any("ersetzt" in x for x in rep)


def test_unknown_layout_dropped():
    card, rep = check({"v": 1, "layout": "woche", "title": "X", "elements": [{"t": "text", "s": "a"}]})
    assert "layout" not in card and card["elements"] == [{"t": "text", "s": "a"}]
    assert any("layout unbekannt" in x for x in rep)
    card, _ = check({"v": 1, "layout": ["day"], "title": "X", "elements": [{"t": "text", "s": "a"}]})
    assert "layout" not in card


def test_revalidation_is_stable():
    card, _ = check(DAY)
    again, rep = check(card)
    assert again == card and rep == []


def test_summary_is_legacy_day_in_evening():
    """Spec 041: day-summary wird angenommen, als day in Phase abend mit Schlüssel heute-T, mit Hinweis."""
    card, rep = check(SUMMARY)
    assert rep == ["layout day-summary veraltet: als day mit Phase abend übernommen (DSL 1.9)"]
    assert card["layout"] == "day" and card["key"] == "heute-2026-12-02" and card["kind"] == "status"
    d = card["day"]
    assert d["phase"] == "abend" and "phase_auto" not in d and d["events"] == [] and d["todos"] == []
    assert cards.is_closing(d)
    assert len(d["done"]) == 4 and [r["s"] for r in d["done"][:3]] == ["Kartons besorgen", "Zählerstand ablesen", "Team-Runde"]
    assert d["postponed"] == [{"s": "Nachsendeauftrag stellen", "to": "Do"}, {"s": "Keller aufräumen"}]
    assert d["more"] == 0
    els = card["elements"]
    assert {"t": "text", "s": "_+1 weitere_"} in els
    assert {"t": "list", "items": ["Nachsendeauftrag stellen → Do", "Keller aufräumen"]} in els
    assert not any(e["t"] == "checklist" for e in els)
    again, rep = check(card)
    assert again == card and rep == []


def test_closing_view_in_day():
    """Spec 041 (DSL 1.9): done/postponed in day; Abschluss nur in Phase abend und nur, wenn geliefert."""
    base = json.loads(json.dumps(DAY))
    base["day"]["phase"] = "abend"
    card, rep = check(base)                       # ohne done/postponed: Tagesansicht mit To-dos
    assert rep == [] and not cards.is_closing(card["day"]) and "done" not in card["day"]
    assert any(e["t"] == "checklist" for e in card["elements"])
    base["day"]["done"] = []                      # geliefert, aber leer: Abschluss mit Hinweisen
    card, _ = check(base)
    assert cards.is_closing(card["day"]) and card["day"]["postponed"] == []
    texts = [e.get("s") for e in card["elements"] if e["t"] == "text"]
    assert "Nichts erledigt" in texts and "Nichts verschoben" in texts
    assert not any(e["t"] == "checklist" for e in card["elements"])
    base["day"]["phase"] = "mittag"               # mittags zählt done nicht
    card, _ = check(base)
    assert not cards.is_closing(card["day"]) and any(e["t"] == "checklist" for e in card["elements"])


def test_closing_rows_and_fallback_order():
    """Spec 041: im Abschluss ein Termin, dann je 2 (mit Termin) bzw. je 3; Gerade dran bleibt am Ende."""
    assert cards.closing_rows(0, 5, 5) == (0, 3, 3)
    assert cards.closing_rows(3, 5, 1) == (1, 2, 1)
    c = {"v": 1, "layout": "day", "day": {"date": "2026-12-02", "phase": "abend",
                                          "events": [{"time": "20:00", "s": "Kino"}, {"time": "22:00", "s": "Bett"}],
                                          "todos": ["offen"] * 5, "done": ["a", "b", "c"], "postponed": ["d"],
                                          "now": ["Tagebuch"]}}
    card, _ = check(c)
    els = card["elements"]
    assert els[1] == {"t": "list", "items": ["20:00 Kino"]}
    assert els[2:6] == [{"t": "text", "s": "*Erledigt*"}, {"t": "list", "items": ["a", "b"]},
                        {"t": "text", "s": "*Verschoben*"}, {"t": "list", "items": ["d"]}]
    assert els[-2] == {"t": "text", "s": "_+2 weitere_"}        # 1 Termin + 1 Erledigt, To-dos zählen nicht
    assert els[-1] == {"t": "text", "s": "Gerade dran: Tagebuch"}


def test_phase_at_force():
    """Spec 041: Abschluss des Bilderrahmens erzwingt Phase abend auch bei eigener Phase."""
    card, _ = check(DAY)
    fixed = dict(card, day={**card["day"], "phase": "morgen"})
    fixed["day"].pop("phase_auto", None)
    assert cards.phase_at(fixed, None, "abend") is fixed
    assert cards.phase_at(fixed, None, "abend", force=True)["day"]["phase"] == "abend"


def test_parse_payload_list_of_day_and_summary():
    out, _ = cards.parse_payload(json.dumps([DAY, SUMMARY]))
    assert [c["layout"] for c in out] == ["day", "day"]
    assert [c["key"] for c in out] == ["heute-2026-12-02", "heute-2026-12-02"]


def test_pocket_card_route_and_echo_check(server):
    main, c = server()
    r = send_cards(main, "j-day", json.dumps(DAY))
    assert r.status_code == 200 and r.json()["cards"] == 1
    card = c.get("/inbox").json()["cards"][-1]
    assert card["layout"] == "day" and card["day"]["cal"]["wd"] == "MI"
    c.post("/interaction", content=json.dumps({"id": "ia-day", "card": card["id"], "action": "check", "item": "t1"}))
    main.process_next()
    new = c.get("/inbox").json()["cards"][-1]
    assert new["key"] == "heute-2026-12-02"
    assert new["day"]["todos"][0]["done"] is True
    assert [e for e in new["elements"] if e["t"] == "checklist"][0]["items"][0]["done"] is True


def test_focus_is_accepted_without_effect():
    """Spec 032: day.focus (Spec 026) wird angenommen und verworfen, ohne Hinweis im Prüfbericht."""
    c = json.loads(json.dumps(DAY))
    without, _ = check(c)
    for value in (" ToDos ", "verschoben", "irgendwas", 3):
        c["day"]["focus"] = value
        card, rep = check(c)
        assert "focus" not in card["day"] and not any("focus" in r for r in rep), value
        assert card["elements"] == without["elements"]
    s = {"v": 1, "layout": "day-summary", "day": {"date": "2026-12-02", "done": ["a"], "postponed": ["b"],
                                                  "focus": "verschoben"}}
    card, rep = check(s)
    assert "focus" not in card["day"] and not any("focus" in r for r in rep)


def test_now_is_checked():
    """Spec 032: day.now höchstens 2 Einträge à 40 Zeichen, Text oder {"s"}; Rückfall-elements am Ende."""
    c = json.loads(json.dumps(DAY))
    c["day"]["now"] = ["Spec bauen", {"s": "x" * 60}, "", "Dritter"]
    card, rep = check(c)
    assert card["day"]["now"] == [{"s": "Spec bauen"}, {"s": "x" * 39 + "…"}]
    assert any("day.now gekürzt" in r for r in rep)
    assert card["elements"][-1] == {"t": "text", "s": "Gerade dran: Spec bauen und " + "x" * 39 + "…"}
    c["day"]["now"] = "Nur ein Text"
    card, rep = check(c)
    assert card["day"]["now"] == [{"s": "Nur ein Text"}] and rep == []
    for empty in ([], [""], None):
        c["day"]["now"] = empty
        card, _ = check(c)
        assert "now" not in card["day"] and not card["elements"][-1]["s"].startswith("Gerade dran")
    # Spec 041: im Abschluss bleibt now
    s = {"v": 1, "layout": "day-summary", "day": {"date": "2026-12-02", "done": ["a"], "now": ["x"]}}
    card, rep = check(s)
    assert card["day"]["now"] == [{"s": "x"}] and card["elements"][-1] == {"t": "text", "s": "Gerade dran: x"}
