"""User Story 2: Katalog kaputter Sendungen → immer darstellbare Karten."""
import json

import pytest

import cards

VALID = {"v": 1, "title": "Build fertig", "kind": "result",
         "elements": [{"t": "icon", "tile": 2}, {"t": "text", "s": "*Tests: 12/12*"},
                      {"t": "bar", "value": 0.8, "label": "Coverage"}, {"t": "kv", "k": "Dauer", "val": "3 min"},
                      {"t": "sep"}, {"t": "list", "items": ["a", "b"]}],
         "choices": [{"label": "Deployen", "value": "deploy"}, {"label": "Später", "value": "later"}]}

CATALOG = [
    "",
    "   ",
    "einfach nur Text\nzweite Zeile",
    '{"v":1,"title":"abgeschnitten","elements":[{"t":"te',
    "[1, 2, 3]",
    "null",
    '{"v":1,"title":5,"elements":"keine liste","choices":7}',
    '{"v":2,"title":"Zukunft","elements":[{"t":"text","s":"x"}]}',
    '{"v":1,"title":"Bar","elements":[{"t":"bar","value":"viel"}]}',
    json.dumps({"cards": [VALID] * 8}),
    '{"v":1,"title":"' + "x" * 500 + '","elements":[{"t":"text","s":"' + "y" * 5000 + '"}]}',
    '{"v":1,"title":"Steuer\\u0007zeichen 🎉","elements":[{"t":"text","s":"a\\u0000b *fett"}]}',
    "[" * 5000,
    b"\xff\xfe kaputtes utf8",
]


@pytest.mark.parametrize("payload", CATALOG)
def test_catalog_always_renderable(payload):
    result, _ = cards.parse_payload(payload)
    assert 1 <= len(result) <= cards.MAX_CARDS
    for c in result:
        assert c["v"] == 1 and c["title"] and len(c["title"]) <= 30
        assert isinstance(c["elements"], list)
        for e in c["elements"]:
            assert e["t"] in {"text", "list", "icon", "bar", "kv", "sep", "checklist"}
            if e["t"] == "text":
                assert "{" not in e["s"] and len(e["s"]) <= 120
        if c["kind"] != "status":
            assert c.get("choices")


def test_valid_card_unchanged():
    result, repaired = cards.parse_payload(json.dumps(VALID))
    assert result == [VALID]
    assert repaired == []


def test_unknown_element_removed_and_reported():
    card = dict(VALID, elements=[{"t": "video", "src": "x"}, {"t": "text", "s": "bleibt"}])
    result, repaired = cards.parse_payload(json.dumps(card))
    assert result[0]["elements"] == [{"t": "text", "s": "bleibt"}]
    assert any("video" in r for r in repaired)


def test_truncation_visible():
    card = {"v": 1, "title": "T" * 60, "elements": [{"t": "list", "items": [f"p{i}" for i in range(10)]}]}
    result, _ = cards.parse_payload(json.dumps(card))
    c = result[0]
    assert len(c["title"]) == 30 and c["title"].endswith("…")
    items = c["elements"][0]["items"]
    assert len(items) == 6 and items[-1] == "… und 5 weitere"


def test_too_many_cards_get_more_choice():
    result, _ = cards.parse_payload(json.dumps([VALID] * 7))
    assert len(result) == 5
    assert result[-1]["choices"][-1] == {"label": "Mehr", "value": "more"}


def test_text_fallback_has_choice_and_no_json():
    result, repaired = cards.parse_payload('Klar, erledigt.\n{"v": 1, "title": "kaputt"')
    assert "Fallback Textkarte" in repaired
    c = result[0]
    assert c["choices"] == [{"label": "OK", "value": "ok"}]
    assert all("{" not in e["s"] and '"' not in e["s"] for e in c["elements"])


def test_empty_is_error_card_with_retry():
    c = cards.parse_payload("")[0][0]
    assert c["kind"] == "error" and c["choices"][0]["value"] == "again"


def test_checklist_key_topic():
    card = {"v": 1, "title": "Heute: To-dos", "key": "todos-2026-11-28", "topic": "todos",
            "elements": [{"t": "checklist", "items": [{"id": "a", "s": "Spülmaschine", "done": False},
                                                      "nur Text", {"s": "erledigt", "done": True}, 5]}]}
    c = cards.parse_payload(json.dumps(card))[0][0]
    assert c["key"] == "todos-2026-11-28" and c["topic"] == "todos"
    assert c["elements"][0]["items"] == [{"id": "a", "s": "Spülmaschine", "done": False},
                                         {"id": "2", "s": "nur Text", "done": False},
                                         {"id": "3", "s": "erledigt", "done": True}]


def test_bad_key_dropped_choice_without_value():
    card = {"v": 1, "title": "x", "key": "../../etc", "elements": [{"t": "text", "s": "a"}],
            "choices": [{"label": "Ja"}, "Nein", {"value": "ohne label"}]}
    c = cards.parse_payload(json.dumps(card))[0][0]
    assert "key" not in c
    assert c["choices"] == [{"label": "Ja", "value": "Ja"}, {"label": "Nein", "value": "Nein"}]


def test_choice_action_close_kept_others_dropped():
    """Spec 052: `action: close` an einer Auswahl bleibt, andere Aktionen fallen weg."""
    card = {"v": 1, "title": "x", "kind": "status", "elements": [{"t": "text", "s": "a"}],
            "choices": [{"label": "Okay", "value": "close", "action": "close"},
                        {"label": "Ja", "value": "ja", "action": "check"}]}
    c = cards.parse_payload(json.dumps(card))[0][0]
    assert c["choices"] == [{"label": "Okay", "value": "close", "action": "close"}, {"label": "Ja", "value": "ja"}]


def test_missing_version_repaired_unknown_version_text():
    c, rep = cards.parse_payload('{"title":"ohne v","elements":[{"t":"text","s":"a"}]}')
    assert c[0]["title"] == "ohne v" and any("Version" in r for r in rep)
    c, rep = cards.parse_payload('{"v":3,"title":"neu","elements":[{"t":"text","s":"a"}]}')
    assert c[0]["title"] == "Antwort"
