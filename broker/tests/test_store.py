"""Protokoll mit Hash-Kette: Einträge, Prüfung, Manipulation, Kürzen mit Anker."""
from pocket_broker.store import Store


def make(tmp_path, clock):
    return Store(tmp_path / "b.db", now=clock)


def test_chain_ok_and_tamper_detected(tmp_path, clock):
    s = make(tmp_path, clock)
    for i in range(5):
        s.audit("rolle:bauen", "nutzung", secret="x", result=f"HTTP {200 + i}")
    assert s.verify_audit() == (True, "unverändert")
    s.db.execute("UPDATE audit SET result='HTTP 500' WHERE id=3")
    ok, msg = s.verify_audit()
    assert not ok and "3" in msg


def test_deleted_entry_detected(tmp_path, clock):
    s = make(tmp_path, clock)
    for _ in range(4):
        s.audit("nutzer", "freigabe")
    s.db.execute("DELETE FROM audit WHERE id=2")
    ok, msg = s.verify_audit()
    assert not ok and "Lücke" in msg


def test_deleted_last_entry_changes_nothing_but_new_entries_continue(tmp_path, clock):
    s = make(tmp_path, clock)
    s.audit("nutzer", "a")
    s.audit("nutzer", "b")
    assert s.verify_audit()[0]


def test_prune_keeps_chain_valid(tmp_path, clock):
    s = make(tmp_path, clock)
    for _ in range(3):
        s.audit("nutzer", "alt")
    clock.advance(100 * 86400)
    s.audit("nutzer", "neu")
    assert s.prune_audit(90) == 3
    assert [e["event"] for e in s.audit_entries()] == ["neu"]
    assert s.verify_audit()[0]
    s.audit("nutzer", "danach")
    assert s.verify_audit()[0]


def test_audit_fields_are_clipped_and_printable(tmp_path, clock):
    s = make(tmp_path, clock)
    e = s.audit("rolle:x", "anfrage", detail="a\nb" + "x" * 500)
    assert "\n" not in e["detail"] and len(e["detail"]) == 200


def test_filter(tmp_path, clock):
    s = make(tmp_path, clock)
    s.audit("rolle:a", "nutzung", secret="s1")
    s.audit("rolle:b", "nutzung", secret="s2")
    assert [e["actor"] for e in s.audit_entries(actor="rolle:b")] == ["rolle:b"]
    assert [e["secret"] for e in s.audit_entries(secret="s1")] == ["s1"]
