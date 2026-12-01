"""Kern: Ablegen, Idempotenz, Maskierung, Zustände, Ordnung, Batches, Eingriffe, Takt (Spec 024)."""
import json

import pytest
from conftest import CONCIERGE, SERVER

from pocket_eingang.core import QueueError


def text(q, t, i=None, **kw):
    return q.submit(SERVER, {"art": "text", "text": t, "id": i, "geraet": "web", **kw})


def triaged(q, i, theme="allgemein", **kw):
    res = {"thema": theme, "art": "aufgabe", "dringlichkeit": "normal", "ziel_rolle": "concierge", "kurz": "k", **kw}
    return q.apply_triage(i, res, "triage")


def test_ablegen_und_idempotenz(make):
    q = make()
    r = text(q, "Milch kaufen", "a1")
    assert r == {"id": "a1", "seq": 1, "zustand": "received", "neu": True}
    assert text(q, "Milch kaufen", "a1")["neu"] is False
    with pytest.raises(QueueError) as e:
        text(q, "Brot kaufen", "a1")
    assert e.value.status == 409
    v = q.show("a1")["verlauf"]
    assert v[0]["nach"] == "received" and v[0]["akteur"] == SERVER


def test_geheimnis_wird_maskiert(make):
    q = make()
    tok = "ghp_" + "A" * 36
    r = text(q, f"Token ist {tok} bitte speichern", "s1")
    assert r["warnung"] == "geheimnis:github"
    row = q.show("s1")
    assert tok not in row["text"] and "[maskiert: github]" in row["text"]
    assert tok not in json.dumps(row["verlauf"])


def test_sprache_transkript_und_fehler(make):
    q = make(max_attempts=2)
    q.submit(SERVER, {"art": "sprache", "id": "v1", "audio": "/x/v1/audio.wav"})
    assert q.open_audio()[0]["id"] == "v1"
    q.transcript(SERVER, "v1", text="Hallo Welt")
    assert q.show("v1")["zustand"] == "transcribed"
    q.submit(SERVER, {"art": "sprache", "id": "v2", "audio": "/x/v2/audio.wav"})
    q.transcript(SERVER, "v2", error="Netz")
    assert q.show("v2")["zustand"] == "received"
    q.transcript(SERVER, "v2", error="Netz")
    assert q.show("v2")["zustand"] == "error"
    # doppelt gemeldet: ignoriert
    assert q.transcript(SERVER, "v1", text="anders")["ignoriert"] is True


def test_interaktion_und_nachtrag_ohne_modell(make):
    q = make()
    r = q.submit(SERVER, {"art": "interaktion", "id": "i1", "text": "abgehakt", "meta": {"thema": "Haushalt"}})
    assert r["zustand"] == "queued"
    e = q.show("i1")
    assert e["thema"] == "haushalt" and e["einordnung"] == "regel"
    q.submit(SERVER, {"art": "nachtrag", "id": "n1", "text": "Erinnerung erledigt"})
    assert q.show("n1")["thema"] == "erinnerungen"


def test_triage_platz_und_neues_thema(make):
    q = make()
    for i in ("a", "b", "c"):
        text(q, f"Eintrag {i}", i)
        triaged(q, i, "Garten Projekt")
    assert [x["platz"] for x in q.listing(theme="garten-projekt")] == [1, 2, 3]
    assert any(t["name"] == "garten-projekt" and t["titel"] == "Garten Projekt" for t in q.themes())
    # bekanntes Thema über den Titel wiederverwendet
    text(q, "d", "d")
    assert triaged(q, "d", "garten projekt")["thema"] == "garten-projekt"


def test_vorgabe_thema_bleibt(make):
    q = make()
    q.submit(CONCIERGE, {"art": "chat", "id": "c1", "text": "Bitte prüfen", "thema": "Steuer"})
    triaged(q, "c1", "anderes")
    e = q.show("c1")
    assert e["thema"] == "steuer" and e["einordnung"] == "manuell"


def test_claim_dringend_dann_thema(make):
    q = make()
    for i, theme in (("a", "x"), ("b", "y"), ("c", "x"), ("d", "y")):
        text(q, i, i)
        triaged(q, i, theme)
    text(q, "eilig", "u")
    triaged(q, "u", "y", dringlichkeit="dringend")
    first = q.claim(CONCIERGE)
    assert [e["id"] for e in first["eintraege"]] == ["u"]
    with pytest.raises(QueueError) as e:
        q.claim(CONCIERGE, mode="paused")
    assert e.value.status == 423
    for i in ("u",):
        q.action(CONCIERGE, i, "done")
    assert q.claim(CONCIERGE, mode="save")["eintraege"] == []
    second = q.claim(CONCIERGE)
    assert [e["id"] for e in second["eintraege"]] == ["a", "c"]
    assert q.show("a")["zustand"] == "in_progress"


def test_einzelner_ausgang_und_uebergaenge(make):
    q = make()
    for i in "abcd":
        text(q, i, i)
        triaged(q, i)
    q.claim(CONCIERGE)
    q.action(CONCIERGE, "a", "done")
    q.action(CONCIERGE, "b", "park", reason="rueckfrage")
    q.action(CONCIERGE, "c", "error", reason="kaputt")
    assert [q.show(i)["zustand"] for i in "abcd"] == ["done", "parked", "error", "in_progress"]
    with pytest.raises(QueueError):
        q.action(CONCIERGE, "a", "requeue")
    with pytest.raises(QueueError):
        q.action(CONCIERGE, "b", "park", reason="egal")
    q.action(CONCIERGE, "b", "requeue")
    assert q.show("b")["zustand"] == "queued"
    q.action(CONCIERGE, "b", "prio", value="dringend")
    assert q.show("b")["dringend"] is True


def test_umordnen_und_thema_wechseln(make):
    q = make()
    for i in "abc":
        text(q, i, i)
        triaged(q, i, "x")
    q.reorder("web:tailnet", "c", before="a")
    assert [e["id"] for e in q.listing(theme="x")] == ["c", "a", "b"]
    q.reorder("web:tailnet", "a", place=3)
    assert [e["id"] for e in q.listing(theme="x")] == ["c", "b", "a"]
    q.reorder("web:tailnet", "b", theme="Neu")
    assert q.show("b")["thema"] == "neu"
    q.theme_update("web:tailnet", "neu", place=1)
    assert q.themes()[0]["name"] == "neu"
    assert q.next_batch()[0]["id"] == "b"


def test_zusammenlegen(make):
    q = make()
    for i in "ab":
        text(q, f"Text {i}", i)
        triaged(q, i)
    q.merge(CONCIERGE, "a", ["b"])
    a, b = q.show("a"), q.show("b")
    assert "Text b" in a["text"] and b["zustand"] == "done" and b["zusammengelegt_in"] == "a"
    q.claim(CONCIERGE)
    text(q, "c", "c")
    triaged(q, "c")
    with pytest.raises(QueueError):
        q.merge(CONCIERGE, "c", ["a"])   # a läuft


def test_zeitgrenze(make, clock):
    q = make(max_work_s=600, max_attempts=2)
    text(q, "a", "a")
    triaged(q, "a")
    q.claim(CONCIERGE)
    clock.tick(601)
    assert q.timeouts() == ["a"]
    assert q.show("a")["zustand"] == "queued"
    q.claim(CONCIERGE)
    clock.tick(601)
    q.timeouts()
    assert q.show("a")["zustand"] == "error"


def test_aufbewahrung_mit_aufnahme(make, clock, tmp_path):
    q = make(keep_days=90)
    rec = tmp_path / "rec" / "v1"
    rec.mkdir(parents=True)
    (rec / "audio.wav").write_bytes(b"x")
    q.submit(SERVER, {"art": "sprache", "id": "v1", "audio": str(rec / "audio.wav"), "text": "Hallo"})
    triaged(q, "v1")
    q.action(CONCIERGE, "v1", "done")
    text(q, "offen", "o")
    clock.tick(91 * 86400)
    out = q.purge()
    assert out["eintraege"] == 1 and out["aufnahmen"] == 1 and not rec.exists()
    with pytest.raises(QueueError):
        q.show("v1")
    assert q.show("o")["zustand"] == "received"


def test_benachrichtigung_sammelfenster(make, clock):
    q = make(collect_s=60, collect_max_s=300, remind_s=3600)
    assert q.pending_notification("normal") is None
    for i, theme in (("a", "x"), ("b", "y")):
        text(q, i, i)
        triaged(q, i, theme)
    assert q.pending_notification("normal") is None
    clock.tick(61)
    n = q.pending_notification("normal")
    assert n and "2 Einträge warten" in n["text"] and "x: 1" in n["text"] and not n["dringend"]
    assert q.pending_notification("paused") is None
    q.mark_notified(n["seq"])
    assert q.pending_notification("normal") is None
    text(q, "eilig", "u")
    triaged(q, "u", "x", dringlichkeit="dringend")
    assert q.pending_notification("normal")["dringend"] is True
    q.mark_notified(q.pending_notification("normal")["seq"])
    q.claim(CONCIERGE)
    assert q.pending_notification("normal") is None       # Batch offen
    q.action(CONCIERGE, "u", "done")
    clock.tick(61)
    assert q.pending_notification("normal")               # nach dem Batch wieder melden


def test_uebersicht(make):
    q = make()
    text(q, "a", "a")
    triaged(q, "a", "x")
    text(q, "roh", "r")
    o = q.overview()
    names = [t["name"] for t in o["themen"]]
    assert names[0] == "" and "x" in names
    assert o["status"]["triage_offen"] == 1


def test_sprache_nach_fehler_erneut_transkribieren(make):
    """Durchstich 01.12.: Transkriptionsfehler bleibt sichtbar (error), „wieder einreihen“ transkribiert erneut."""
    q = make(max_attempts=3)
    q.submit(SERVER, {"art": "sprache", "id": "v9", "audio": "/x/v9/audio.wav"})
    q.transcript(SERVER, "v9", error="Transkription fehlgeschlagen (HTTP 402)", final=True)
    assert q.show("v9")["zustand"] == "error" and q.status()["zustaende"]["error"] == 1
    assert q.action("rolle:concierge", "v9", "requeue")["zustand"] == "received"
    e = q.show("v9")
    assert e["versuche"] == 0 and [a["id"] for a in q.open_audio()] == ["v9"]
    q.transcript(SERVER, "v9", text="Jetzt mit Guthaben")
    assert q.show("v9")["zustand"] == "transcribed"
    # Text-Einträge im Fehler werden wie bisher wieder eingereiht
    q.submit(SERVER, {"art": "text", "id": "t9", "text": "Hallo"})
    q.action("rolle:concierge", "t9", "error", reason="kaputt")
    assert q.action("rolle:concierge", "t9", "requeue")["zustand"] == "queued"
