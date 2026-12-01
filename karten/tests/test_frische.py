"""Spec 039: Prüfung beim Abruf mit fester Uhr (SC-001, SC-002): Auffrischung der Tageskarte und Aufträge an den
Concierge höchstens einmal je Anlass."""
import datetime as dt
import json
from zoneinfo import ZoneInfo

from conftest import Clock

from pocket_karten import frische
from pocket_karten.config import parse_rules

TZ = ZoneInfo("Europe/Berlin")
DAY = dt.date(2025, 12, 1)


def local(h, m=0, day=1):
    """Ortszeit Berlin (Dezember: UTC+1) als Zeitstempel."""
    return dt.datetime(2025, 12, day, h, m, tzinfo=TZ).timestamp()


def ev(time, s="Termin"):
    return {"s": s, "time": time} if time is not None else {"s": s}


# ---------- reine Funktionen ----------

def test_vergangen_nur_bei_erkennbarer_zeit():
    assert not frische.past_event(ev("09:30"), DAY, local(10, 29), TZ)
    assert frische.past_event(ev("09:30"), DAY, local(10, 30), TZ)            # ohne Ende: 60 min
    assert not frische.past_event(ev("09:30"), DAY, local(10, 0), TZ, duration_min=31)
    assert frische.past_event(ev("09:30-10:00"), DAY, local(10, 0), TZ)
    assert frische.past_event(ev("9:30–10:00"), DAY, local(10, 0), TZ)        # Halbgeviertstrich, ohne Null
    assert not frische.past_event(ev("09:30-11:00"), DAY, local(10, 59), TZ)
    for other in ("Fr 18:00", "ganztags", "", None, "25:00", "abends"):
        assert not frische.past_event(ev(other), DAY, local(23, 59), TZ), other
    assert not frische.past_event("09:30", DAY, local(23, 0), TZ)


def test_zeiten_vor_0530_gehoeren_zum_folgetag():
    assert not frische.past_event(ev("01:00"), DAY, local(23, 0), TZ)
    assert frische.past_event(ev("01:00"), DAY, local(2, 0, day=2), TZ)
    assert not frische.past_event(ev("23:00-01:00"), DAY, local(0, 59, day=2), TZ)
    assert frische.past_event(ev("23:00-01:00"), DAY, local(1, 0, day=2), TZ)


def test_startzeit_im_rahmentag():
    assert not frische.after_start("19:00", local(18, 59), TZ)
    assert frische.after_start("19:00", local(19, 0), TZ)
    assert frische.after_start("19:00", local(0, 30, day=2), TZ)       # nach Mitternacht: noch derselbe Rahmentag
    assert not frische.after_start("19:00", local(5, 31, day=2), TZ)   # neuer Rahmentag
    assert frische.after_start("", local(3, 0), TZ)


def test_regeln_mit_startzeit():
    rules, starts = parse_rules("heute=heute-{T},abend=abend-{T}@19:00")
    assert rules == {"heute": "heute-{T}", "abend": "abend-{T}"} and starts == {"abend": "19:00"}
    assert parse_rules("heute=heute-{T}") == ({"heute": "heute-{T}"}, {})
    assert parse_rules("kaputt,=x,abend=abend-{T}@25:00") == ({"abend": "abend-{T}"}, {})


# ---------- im Verteiler ----------

def setup(make, at, types=("heute", "abend")):
    clock = Clock(at)
    v = make(token="", clock=clock)
    dev, key = v.create_device("admin", "Web", "web")
    for t in ("heute", "abend"):                   # Spec 040: neue Geräte haben beide an
        v.set_matrix("admin", t, dev, t in types)
    return v, dev, clock


def deliver(v, events=("09:30", "15:00"), more=0, now=None, phase=None):
    day = {"date": v.frame_day().isoformat(), "events": [ev(t, f"T {t}") for t in events],
           "todos": [{"id": "t1", "s": "Punkt"}], "more": more}
    if now:
        day["now"] = now
    if phase:
        day["phase"] = phase
    return v.ingest("rolle:concierge", json.dumps({"layout": "day", "day": day}).encode())["karten"][0]


def current(v, key):
    row = v.store.one("SELECT f.* FROM karten k JOIN fassungen f ON f.seq=k.aktuell WHERE k.schluessel=?", (key,))
    return row, json.loads(row["body"])


def test_phase_und_vergangene_termine_beim_abruf(make):
    v, dev, clock = setup(make, local(8, 0))
    a = deliver(v)
    v.check(dev)                                          # Phase beim Einliefern hängt an der echten Uhr
    clock.tick(61)
    assert v.check(dev).derived is None                  # 08:01: nichts vorbei, Phase passt
    seq = current(v, a["schluessel"])[0]["seq"]
    clock.t = local(14, 10)
    res = v.check(dev)
    assert res.derived and res.derived > seq
    row, card = current(v, a["schluessel"])
    assert row["abgeleitet"] == 1
    assert card["day"]["phase"] == "mittag" and [e["time"] for e in card["day"]["events"]] == ["15:00"]
    assert "T 09:30" not in json.dumps(card["elements"]) and "T 15:00" in json.dumps(card["elements"])
    # das Gerät bekommt die neue Fassung im selben Abruf
    got = v.inbox(v.device(dev), seq)["cards"]
    assert [c["id"] for c in got] == [res.derived]
    # nichts mehr geändert: keine weitere Fassung
    clock.tick(120)
    assert v.check(dev).derived is None
    assert v.runner.inbox() == []                         # Karte vorhanden: kein Auftrag


def test_feste_phase_bleibt_und_hoechstens_eine_fassung_je_minute(make):
    v, dev, clock = setup(make, local(8, 0))
    a = deliver(v, phase="morgen")
    clock.t = local(10, 31)
    first = v.check(dev).derived
    assert first and current(v, a["schluessel"])[1]["day"]["phase"] == "morgen"
    clock.t = local(10, 31) + 30
    assert v.check(dev).derived is None                   # höchstens eine abgeleitete Fassung je Minute
    clock.t = local(16, 0)
    assert v.check(dev).derived                           # 15:00 vorbei


def test_gerade_dran_entfaellt_nach_zwei_stunden(make):
    v, dev, clock = setup(make, local(8, 0))
    a = deliver(v, events=(), now="Kaffee mit Team")
    clock.t = local(9, 59)
    v.check(dev)
    assert current(v, a["schluessel"])[1]["day"].get("now")
    clock.t = local(10, 0)
    assert v.check(dev).derived
    assert "now" not in current(v, a["schluessel"])[1]["day"]


def test_abhaken_bleibt_bei_auffrischung(make):
    v, dev, clock = setup(make, local(8, 0))
    a = deliver(v)
    v.interaction(v.device(dev), {"id": "i1", "card": a["seq"], "action": "check", "item": "t1"})
    clock.t = local(14, 10)
    assert v.check(dev).derived
    todo = current(v, a["schluessel"])[1]["day"]["todos"][0]
    assert todo["done"] is True and todo["pending"] is True


def test_fremde_karte_und_gesperrtes_geraet(make):
    v, dev, clock = setup(make, local(14, 0))
    v.ingest("rolle:concierge", json.dumps({"layout": "day", "day": {"date": "2025-11-30", "events": [
        ev("09:00")]}}).encode())
    assert v.check(dev).derived is None                  # gestrige Karte: nicht anfassen
    v.update_device("admin", dev, zustand="gesperrt")
    assert v.check(dev).asked == []


def test_simulierter_tag_je_anlass_ein_auftrag(make):
    """SC-002: Abrufe alle 5 min über einen Rahmentag (05:30 bis 05:25) ohne Karten → 1 × heute, 1 × abend."""
    v, dev, clock = setup(make, local(5, 30))
    t = local(5, 30)
    while t < local(5, 30, day=2):
        clock.t = t
        v.check(dev)
        t += 300
    sent = [c[-1] for c in v.runner.inbox()]
    heute = [s for s in sent if "„heute-2025-12-01“" in s]
    abend = [s for s in sent if "„abend-2025-12-01“" in s]
    assert len(heute) == 1 and len(abend) == 1, sent
    assert len(sent) == 2
    # der Abend-Auftrag kam erst ab 19:00
    row = v.store.one("SELECT ts FROM anforderungen WHERE schluessel='abend-2025-12-01'")
    assert row["ts"] >= local(19, 0)


def test_kein_auftrag_ohne_abruf_und_typ_aus(make):
    v, dev, clock = setup(make, local(6, 10), types=("heute",))
    clock.t = local(20, 0)
    assert v.runner.inbox() == []                         # die Uhr allein löst nichts aus
    v.check(dev)
    sent = [c[-1] for c in v.runner.inbox()]
    assert len(sent) == 1 and "heute-" in sent[0]         # abend ist für dieses Gerät aus


def test_nachfuellen_hoechstens_stuendlich(make):
    v, dev, clock = setup(make, local(8, 0), types=("heute",))
    deliver(v, events=("08:00", "09:00"), more=3)
    t = local(10, 0)
    while t < local(13, 0):
        clock.t = t
        v.check(dev)
        t += 300
    sent = [c[-1] for c in v.runner.inbox()]
    assert len(sent) == 3 and all("alle Termine vorbei" in s and "3 weitere" in s for s in sent)
    # ohne „more“ nichts
    v2, dev2, clock2 = setup(make, local(8, 0), types=("heute",))
    deliver(v2, events=("08:00",), more=0)
    clock2.t = local(12, 0)
    v2.check(dev2)
    assert v2.runner.inbox() == []


def test_activate_ist_check(make):
    v, dev, clock = setup(make, local(6, 10), types=("heute",))
    asked = v.activate(dev)
    assert asked == ["heute-2025-12-01"] and v.pending_request(asked)
    for _ in range(20):
        clock.tick(150)
        assert v.activate(dev) == asked
    assert len(v.runner.inbox()) == 1                     # 20 Abrufe am Morgen → 1 Auftrag
