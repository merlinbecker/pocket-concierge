"""Nachtrag Spec 039 (02.12.): Karte immer ausliefern. Gültig ist nur eine heute-T des Concierge; fehlt sie, rollt
der Verteiler die letzte Tageskarte des Concierge auf heute vor, und parallel geht einmal der Auftrag heute-T raus."""
import asyncio
import datetime as dt
import json
from zoneinfo import ZoneInfo

from conftest import SERVER, Clock
from fastapi.testclient import TestClient

from pocket_karten import frische
from pocket_karten.app import create_role_app, stream

TZ = ZoneInfo("Europe/Berlin")
OTHER = "rolle:test"     # eine andere Rolle (z. B. ein Testlauf)


def local(day, h, m=0):
    return dt.datetime(2025, 12, day, h, m, tzinfo=TZ).timestamp()


def concierge_day(v, date, theme="Umzug", todos=("t1", "t2"), events=("09:00", "15:00")):
    day = {"date": date, "theme": theme, "phase": "morgen", "now": [{"s": "Kaffee"}],
           "events": [{"s": f"T {t}", "time": t} for t in events],
           "todos": [{"id": t, "s": f"Punkt {t}"} for t in todos], "more": 2,
           "done": [{"s": "fertig"}], "postponed": [{"s": "später", "to": "Mo"}]}
    card = {"layout": "day", "day": day, "choices": ["Ja", "Nein"]}
    return v.ingest("rolle:concierge", json.dumps(card).encode(), typ="heute")["karten"][0]


def foreign_day(v, date):
    card = {"layout": "day", "title": "Testkarte", "day": {"date": date, "todos": [{"id": "x", "s": "Test"}]}}
    return v.ingest(OTHER, json.dumps(card).encode(), typ="heute")["karten"][0]


def setup(make, at, art="r1"):
    clock = Clock(at)
    v = make(token="", clock=clock)
    dev, key = v.create_device("admin", "Gerät", art)
    v.set_matrix("admin", "heute", dev, True)
    return v, dev, key, clock


def karte(v, key):
    return v.store.one("SELECT * FROM karten WHERE schluessel=?", (key,))


def aktuell(v, key):
    row = v.store.one("SELECT f.* FROM karten k JOIN fassungen f ON f.seq=k.aktuell WHERE k.schluessel=?", (key,))
    return row, json.loads(row["body"])


def heute_auftraege(v, key):
    return [c for c in v.runner.inbox() if f"„{key}“" in c[-1]]


# ---------- reine Funktion ----------

def test_roll_day_deterministisch(make):
    v, *_ = setup(make, local(1, 8))
    concierge_day(v, "2025-12-01")
    _, body = aktuell(v, "heute-2025-12-01")
    now = local(3, 14, 10)
    new = frische.roll_day(body, v.cards, now, TZ, dt.date(2025, 12, 3))
    day = new["day"]
    assert new["key"] == "heute-2025-12-03" and day["date"] == "2025-12-03"
    assert day["cal"] == {"d": 3, "wd": "MI", "mon": "DEZ", "days": [1, 2, 3, 4, 5, 6, 7], "today": 2}
    assert day["phase"] == "mittag" and day["phase_auto"] is True
    assert day["events"] == [] and day["more"] == 0
    assert "now" not in day and "done" not in day and "postponed" not in day and "choices" not in new
    assert day["theme"] == "Umzug" and [t["id"] for t in day["todos"]] == ["t1", "t2"]
    assert "Gerade dran" not in json.dumps(new["elements"]) and "T 09:00" not in json.dumps(new["elements"])
    assert new == frische.roll_day(body, v.cards, now, TZ, dt.date(2025, 12, 3))   # ohne Modell, wiederholbar
    assert body["day"]["date"] == "2025-12-01"                                    # Vorlage bleibt unverändert
    assert frische.roll_day({"layout": "text"}, v.cards, now, TZ, dt.date(2025, 12, 3)) is None


def test_roll_day_wochenzaehlung_nur_in_derselben_woche(make):
    v, *_ = setup(make, local(1, 8))
    body = {"layout": "day", "day": {"date": "2025-12-07", "week": [1, 2, 0, 0, 0, 0, 1], "todos": []}}
    assert "week" not in frische.roll_day(body, v.cards, local(8, 8), TZ, dt.date(2025, 12, 8))["day"]
    body["day"]["date"] = "2025-12-02"
    assert frische.roll_day(body, v.cards, local(3, 8), TZ, dt.date(2025, 12, 3))["day"]["week"][0] == 1


# ---------- der Fall vom 02.12. ----------

def test_fremde_heute_karte_wird_durch_vorgerollte_ersetzt(make):
    """Eine heute-T aus einer anderen Quelle liegt vor. Das Gerät ruft ab, bekommt die vorgerollte Karte des
    Concierge statt der fremden, und der Auftrag heute-T geht einmal an den Concierge."""
    v, dev, key, clock = setup(make, local(1, 8))
    concierge_day(v, "2025-12-01")
    clock.t = local(1, 21, 33)                         # Testlauf am Vorabend liefert schon die Karte für morgen
    fremd = foreign_day(v, "2025-12-02")
    assert dev in fremd["zugestellt"]
    clock.t = local(2, 6, 10)
    c = TestClient(create_role_app(v, identify=lambda _r: SERVER))
    r = c.get(f"/v1/geraet/inbox?since={fremd['seq']}", headers={"X-PKK-Schluessel": key})
    assert r.status_code == 200
    cards = r.json()["cards"]
    assert len(cards) == 1 and cards[0]["key"] == "heute-2025-12-02" and cards[0]["id"] > fremd["seq"]
    day = cards[0]["day"]
    assert day["date"] == "2025-12-02" and day["theme"] == "Umzug" and day["events"] == []
    assert cards[0].get("title") != "Testkarte"
    k = karte(v, "heute-2025-12-02")
    assert k["quelle"] == "rolle:concierge" and k["vorgerollt"] == "heute-2025-12-01"
    assert aktuell(v, "heute-2025-12-02")[0]["abgeleitet"] == 1
    assert not frische.valid_today(v, "heute-2025-12-02")
    # Auftrag an den Concierge, einmal, auch bei weiteren Abrufen
    sent = heute_auftraege(v, "heute-2025-12-02")
    assert len(sent) == 1 and sent[0][sent[0].index("--to") + 1] == "concierge"
    for _ in range(10):
        clock.tick(300)
        assert c.get("/v1/geraet/inbox", headers={"X-PKK-Schluessel": key}).status_code == 200
    assert len(heute_auftraege(v, "heute-2025-12-02")) == 1
    assert not any(OTHER.split(":")[1] in " ".join(call) for call in v.runner.inbox())   # nie an die andere Rolle
    rolled = [r["seq"] for r in v.store.q("SELECT f.seq FROM fassungen f JOIN karten k ON k.id=f.karte "
                                          "WHERE k.schluessel='heute-2025-12-02' AND f.abgeleitet=1")]
    assert len(rolled) == 1                            # einmal vorgerollt, danach nur noch Auffrischen
    assert v.store.one("SELECT 1 FROM protokoll WHERE ereignis='vorgerollt'")


def test_vorgerollt_beim_verbinden_des_stroms(make):
    v, dev, key, clock = setup(make, local(1, 8), art="web")
    concierge_day(v, "2025-12-01")
    fremd = foreign_day(v, "2025-12-02")
    clock.t = local(2, 7)

    async def collect():
        return [x async for x in stream(v, dev, fremd["seq"], True, None, tick=0.01)]

    out = "".join(asyncio.run(collect()))
    assert "event: card" in out and '"date": "2025-12-02"' in out and "Testkarte" not in out
    assert len(heute_auftraege(v, "heute-2025-12-02")) == 1


def test_folgetag_ohne_neue_karte_wird_vorgerollt_und_dann_ersetzt(make):
    v, dev, key, clock = setup(make, local(1, 8))
    concierge_day(v, "2025-12-01", todos=("a",))
    clock.t = local(2, 6)
    res = v.check(dev)
    assert res.derived and res.asked == ["heute-2025-12-02"]
    assert karte(v, "heute-2025-12-02")["vorgerollt"] == "heute-2025-12-01"
    # Folgetag, der Concierge hat wieder nicht geliefert: vom vorgerollten Stand weiter
    clock.t = local(3, 5, 40)
    res = v.check(dev)
    assert res.derived and res.asked == ["heute-2025-12-03"]
    row, body = aktuell(v, "heute-2025-12-03")
    assert row["abgeleitet"] == 1 and body["day"]["date"] == "2025-12-03" and body["day"]["phase"] == "morgen"
    assert [t["id"] for t in body["day"]["todos"]] == ["a"]
    assert len(heute_auftraege(v, "heute-2025-12-03")) == 1
    # später am Tag: die vorgerollte Karte frischt sich wie jede Tageskarte auf (Phase)
    clock.t = local(3, 14)
    assert v.check(dev).derived
    assert aktuell(v, "heute-2025-12-03")[1]["day"]["phase"] == "mittag"
    assert len(heute_auftraege(v, "heute-2025-12-03")) == 1
    # der Concierge liefert: seine Karte ersetzt die vorgerollte wie eine neue Fassung
    before = aktuell(v, "heute-2025-12-03")[0]["seq"]
    echt = concierge_day(v, "2025-12-03", theme="Neu", todos=("b",), events=("16:00",))
    assert echt["seq"] > before and dev in echt["zugestellt"]
    assert karte(v, "heute-2025-12-03")["vorgerollt"] == "" and frische.valid_today(v, "heute-2025-12-03")
    got = v.inbox(v.device(dev), before)["cards"]
    assert [c["id"] for c in got] == [echt["seq"]] and got[0]["day"]["theme"] == "Neu"
    assert aktuell(v, "heute-2025-12-03")[0]["abgeleitet"] == 0
    clock.tick(120)
    res = v.check(dev)
    assert res.asked == [] and len(heute_auftraege(v, "heute-2025-12-03")) == 1
    assert aktuell(v, "heute-2025-12-03")[1]["day"]["theme"] == "Neu"   # nicht wieder vorgerollt


def test_ohne_concierge_karte_bleibt_es_beim_heutigen_verhalten(make):
    """Frische Installation: nichts vorzurollen. Auch eine fremde heute-T zählt nicht; der Auftrag geht an den
    Concierge, nicht an die Quelle der fremden Karte."""
    v, dev, key, clock = setup(make, local(2, 6))
    foreign_day(v, "2025-12-02")
    res = v.check(dev)
    assert res.derived is None and res.asked == ["heute-2025-12-02"]
    assert karte(v, "heute-2025-12-02")["quelle"] == OTHER
    sent = heute_auftraege(v, "heute-2025-12-02")
    assert len(sent) == 1 and sent[0][sent[0].index("--to") + 1] == "concierge"
    v2, dev2, _, _ = setup(make, local(2, 6))
    v2.store.x("DELETE FROM karten")
    assert v2.check(dev2).derived is None


def test_gelieferte_karte_wird_nicht_angefasst(make):
    v, dev, key, clock = setup(make, local(2, 6))
    concierge_day(v, "2025-12-01")
    a = concierge_day(v, "2025-12-02", theme="Heute")
    clock.tick(30)
    res = v.check(dev)
    assert res.asked == [] and v.runner.inbox() == []
    assert karte(v, "heute-2025-12-02")["vorgerollt"] == ""
    assert aktuell(v, "heute-2025-12-02")[1]["day"]["theme"] == "Heute" and a["seq"]
