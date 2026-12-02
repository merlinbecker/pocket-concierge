"""Spec 040, Nachtrag 02.12. (ADR 79): Aufbewahrung minimal, der Kartenverteiler hortet nichts."""
import datetime as dt
import json

import pytest
from conftest import Clock, day_card
from fastapi.testclient import TestClient

from pocket_karten.app import create_role_app
from pocket_karten.core import KartenError
from pocket_karten.picpak_adapter import FrameAdapter

DAY = 86400


def frage(v, text="?", key="frage-1"):
    card = {"key": key, "title": "Frage", "kind": "question", "elements": [{"t": "text", "s": text}],
            "choices": [{"label": "Ja", "value": "ja"}]}
    return v.ingest("rolle:concierge", json.dumps(card).encode(), typ="frage")["karten"][0]


def seqs(v):
    return {r["seq"] for r in v.store.q("SELECT seq FROM fassungen")}


def keys(v, typ=None):
    sql, args = ("SELECT schluessel FROM karten WHERE typ=?", (typ,)) if typ else ("SELECT schluessel FROM karten", ())
    return {r["schluessel"] for r in v.store.q(sql, args)}


def test_aeltere_fassung_sofort_weg_ausser_rahmen_zeigt_sie(make):
    clock = Clock()
    v = make(token="", clock=clock)
    pd, key = v.create_device("admin", "PD", "playdate")
    pp, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    fa = FrameAdapter(v)
    day = v.frame_day().isoformat()
    first = v.ingest("rolle:concierge", json.dumps(day_card(day)).encode())["karten"][0]
    second = v.ingest("rolle:concierge", json.dumps(day_card(day, todos=("t1",))).encode())["karten"][0]
    assert seqs(v) == {second["seq"]} and first["seq"] != second["seq"]   # sofort beim Anlegen weg
    clock.tick(6)
    fa.step()                                     # Rahmen zeigt die Tageskarte (Schatten)
    shown = json.loads(v.store.one("SELECT zustand FROM upload_zustand WHERE geraet=?", (pp,))["zustand"])
    assert shown["shown_seq"] == second["seq"]
    third = v.ingest("rolle:concierge", json.dumps(day_card(day, todos=("t2",))).encode())["karten"][0]
    assert seqs(v) == {second["seq"], third["seq"]}   # gezeigte Fassung bleibt
    assert v.cleanup()["fassungen"] == 0              # weiter geschützt
    v.store.x("DELETE FROM upload_zustand")           # Rahmen zeigt sie nicht mehr
    out = v.cleanup()
    assert seqs(v) == {third["seq"]} and out["fassungen"] == 1 and out["karten"] == 0
    assert [c["id"] for c in v.inbox(v.device_by_key(key), 0)["cards"]] == [third["seq"]]
    assert v.store.verify() == "unverändert"
    entry = v.store.one("SELECT daten FROM protokoll WHERE ereignis='aufgeraeumt'")
    assert json.loads(entry["daten"])["fassungen"] == 1
    assert v.cleanup() == {"zustellungen": 0, "fassungen": 0, "karten": 0}   # idempotent


def test_nur_die_letzte_tageskarte_und_vorrollen_geht_weiter(make):
    """Ältere Tageskarten weg; die letzte des Concierge bleibt Vorlage für das Vorrollen (frische.roll_forward)."""
    clock = Clock()
    v = make(token="", clock=clock)
    pd, _ = v.create_device("admin", "PD", "playdate")
    d1 = v.frame_day()
    for i in range(3):
        v.ingest("rolle:concierge", json.dumps(day_card((d1 + dt.timedelta(days=i)).isoformat())).encode())
        clock.tick(DAY)
    last = f"heute-{(d1 + dt.timedelta(days=2)).isoformat()}"
    today = f"heute-{v.frame_day().isoformat()}"
    v.cleanup()
    assert keys(v, "heute") == {last}
    assert v.check(pd).derived                    # heute fehlt: die letzte wird vorgerollt
    assert v.store.one("SELECT vorgerollt FROM karten WHERE schluessel=?", (today,))["vorgerollt"] == last
    v.cleanup()
    assert keys(v, "heute") == {today}            # die vorgerollte ist jetzt die letzte des Concierge
    clock.tick(DAY)
    assert v.check(pd).derived                    # und rollt am nächsten Tag weiter
    assert keys(v, "heute") >= {f"heute-{v.frame_day().isoformat()}"}


def test_fremde_neueste_tageskarte_und_heutige_bleiben(make):
    """Behalten: neueste Fassung (Nachlieferung), letzte heute-T des Concierge, Karte des laufenden Tags."""
    clock = Clock()
    v = make(token="", clock=clock)
    d = v.frame_day()
    today, tomorrow = f"heute-{d.isoformat()}", f"heute-{(d + dt.timedelta(days=1)).isoformat()}"
    v.ingest("rolle:concierge", json.dumps(day_card((d - dt.timedelta(days=1)).isoformat())).encode())
    v.ingest("rolle:concierge", json.dumps(day_card(d.isoformat())).encode())
    v.ingest("rolle:concierge", json.dumps(day_card((d + dt.timedelta(days=1)).isoformat())).encode())
    v.ingest("rolle:test", json.dumps(day_card((d - dt.timedelta(days=3)).isoformat())).encode(), typ="heute")
    v.cleanup()
    assert keys(v, "heute") == {today, tomorrow, f"heute-{(d - dt.timedelta(days=3)).isoformat()}"}


def test_stillgelegte_abendkarten_fallen_weg(make):
    v = make(token="")
    kid = v.store.x("INSERT INTO karten (schluessel, quelle, typ, thema, job) VALUES "
                    "('abend-2025-11-30', 'rolle:concierge', 'abend', 'heute', '')")
    v._new_version(kid, json.dumps({"v": 1, "key": "abend-2025-11-30"}), "offen", derived=False)
    v.cleanup()
    assert not keys(v)


def test_overlay_weg_wenn_zugestellt_und_beantwortet_sonst_nach_24h(make):
    clock = Clock()
    v = make(token="", clock=clock)
    pd, key = v.create_device("admin", "PD", "playdate")
    dev = v.device_by_key(key)
    a, b = frage(v, key="frage-a"), frage(v, key="frage-b")
    frage(v, key="frage-c")
    v.interaction(dev, {"id": "ia", "card": a["seq"], "value": "ja"})
    v.interaction(dev, {"id": "ib", "card": b["seq"], "value": "ja"})
    frage(v, "neue Frage", key="frage-b")         # nach der Antwort ersetzt: die neue Fassung ist offen
    v.cleanup()
    assert keys(v) == {"frage-b", "frage-c"}
    assert not v.store.one("SELECT 1 FROM interaktionen WHERE id='ia'")   # Interaktion geht mit der Karte
    clock.tick(23 * 3600)
    v.cleanup()
    assert keys(v) == {"frage-b", "frage-c"}
    clock.tick(2 * 3600)                          # 24 h nach der letzten Fassung
    out = v.cleanup()
    assert out["karten"] == 2 and not keys(v)
    assert not v.store.q("SELECT 1 FROM zustellungen") and not v.store.q("SELECT 1 FROM interaktionen")


def test_unzugestelltes_overlay_bleibt_trotz_antwortzeile(make):
    """Beantwortet zählt nur zusammen mit zugestellt (z. B. Gerät inzwischen gesperrt: Fassung zurückgehalten)."""
    v = make(token="")
    pd, key = v.create_device("admin", "PD", "playdate")
    q = frage(v, key="frage-x")
    v.store.x("UPDATE zustellungen SET ergebnis='zurueckgehalten' WHERE seq=?", (q["seq"],))
    v.store.x("INSERT INTO interaktionen (id, geraet, seq, karte, aktion, ergebnis, ts) "
              "VALUES ('i', ?, ?, ?, 'choose', 'weitergegeben', ?)", (pd, q["seq"], q["id"], v.clock()))
    v.cleanup()
    assert keys(v) == {"frage-x"}


def test_zustellungen_je_geraet_und_karte_nur_die_letzte(make):
    v = make(token="")
    pd, _ = v.create_device("admin", "PD", "playdate")
    web, _ = v.create_device("admin", "Web", "web")
    for i in range(5):
        frage(v, f"Stand {i}", key="frage-z")
    rows = v.store.q("SELECT seq, geraet FROM zustellungen")
    current = v.store.one("SELECT aktuell FROM karten WHERE schluessel='frage-z'")["aktuell"]
    assert len(rows) == len({r["geraet"] for r in rows}) and {pd, web} <= {r["geraet"] for r in rows}
    assert {r["seq"] for r in rows} == {current}


def test_quota_karte_waechst_nicht(make):
    """71 Updates der Quota-Karte: eine Fassung, je Gerät eine Zustellung, auch ohne periodischen Lauf."""
    clock = Clock()
    v = make(token="", clock=clock)
    pd, key = v.create_device("admin", "PD", "playdate")
    for i in range(71):
        card = {"key": "quota", "title": "Quota", "elements": [{"t": "text", "s": f"{i} %"}]}
        v.ingest("rolle:concierge", json.dumps(card).encode(), typ="quota")
        clock.tick(60)
    assert v.store.one("SELECT COUNT(*) n FROM fassungen")["n"] == 1
    per_device = v.store.q("SELECT COUNT(*) n FROM zustellungen GROUP BY geraet")
    assert per_device and all(r["n"] == 1 for r in per_device)
    assert len(v.inbox(v.device_by_key(key), 0)["cards"]) == 1


def test_antwort_auf_alte_fassung(make):
    """Gerät zeigt noch eine ältere Fassung: Abhaken wirkt auf die aktuelle (``veraltet``), eine Auswahl ist
    veraltet (409); eine ganz gelöschte oder unbekannte Karte ist 410 (Spec 044); nie zugestellt bleibt 404."""
    v = make(token="")
    pd, key = v.create_device("admin", "PD", "playdate")
    dev = v.device_by_key(key)
    day = v.frame_day().isoformat()
    old = v.ingest("rolle:concierge", json.dumps(day_card(day)).encode())["karten"][0]
    new = v.ingest("rolle:concierge", json.dumps(day_card(day, todos=("t1", "t2", "t3"))).encode())["karten"][0]
    assert old["seq"] not in seqs(v)
    r = v.interaction(dev, {"id": "c1", "card": old["seq"], "action": "check", "item": "t2"})
    assert r["veraltet"] is True and r["vorgemerkt"] > new["seq"]
    todos = v.version(r["vorgemerkt"])["day"]["todos"]
    assert [t["done"] for t in todos] == [False, True, False]   # auf der aktuellen Fassung
    q1 = frage(v, "erste", key="frage-v")
    frage(v, "zweite", key="frage-v")
    with pytest.raises(KartenError) as e:
        v.interaction(dev, {"id": "c2", "card": q1["seq"], "value": "ja"})
    assert e.value.status == 409 and e.value.code == "veraltet"
    other, okey = v.create_device("admin", "Neu", "playdate")   # nie zugestellt: weiter 404
    with pytest.raises(KartenError) as e:
        v.interaction(v.device_by_key(okey), {"id": "c5", "card": q1["seq"], "value": "ja"})
    assert e.value.status == 404 and other
    v.store.x("DELETE FROM abgeloest")            # Zuordnung abgelaufen (48 h) oder Karte weg: Spec 044, 410
    with pytest.raises(KartenError) as e:
        v.interaction(dev, {"id": "c3", "card": q1["seq"], "action": "check", "item": "t1"})
    assert e.value.status == 410 and e.value.code == "geloescht"
    with pytest.raises(KartenError) as e:
        v.interaction(dev, {"id": "c4", "card": 99999, "value": "ja"})
    assert e.value.status == 410
    c = TestClient(create_role_app(v, identify=lambda _r: "dienst:pocket-server"))
    res = c.post("/v1/geraet/interaktion", headers={"X-PKK-Schluessel": key},
                 json={"id": "c6", "card": q1["seq"], "action": "choose", "value": "ja"})
    assert res.status_code == 410 and "geloescht" in res.text   # Zuordnung weg: Spec 044


def test_jetzt_entfaellt_auch_ohne_alte_fassung(make):
    """„Gerade dran“ entfällt 2 h nach der letzten echten Lieferung, auch wenn diese Fassung schon gelöscht ist
    (Zeit in ``karten.geliefert``)."""
    clock = Clock()
    v = make(token="", clock=clock)
    pd, _ = v.create_device("admin", "PD", "playdate")
    card = day_card(v.frame_day().isoformat())
    card["day"]["now"] = [{"s": "Kaffee"}]
    first = v.ingest("rolle:concierge", json.dumps(card).encode())["karten"][0]
    clock.tick(120)
    v.check(pd)
    v.interaction(v.device(pd), {"id": "n1", "card": first["seq"], "action": "check", "item": "t1"})
    assert first["seq"] not in seqs(v)            # ursprüngliche Fassung ist weg
    clock.tick(2 * 3600)
    seq = v.check(pd).derived
    assert seq and "now" not in v.version(seq)["day"]
