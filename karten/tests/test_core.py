"""Kern: Einliefern, Vertraulichkeit, Matrix, Geräte, Abruf, Interaktion, Kopplung, Bestand, Aufräumen."""
import json

import pytest
from conftest import LEGACY_TOKEN, Clock, day_card

from pocket_karten.core import KartenError, mark_item, sha
from pocket_karten.typen import MATRIX_TYPES


def ingest(v, card, source="rolle:concierge", **kw):
    return v.ingest(source, json.dumps(card).encode(), **kw)["karten"][0]


def own(v, ids):
    return {i for i in ids if not v.device(i)["bestand"]}


def device(v, art="playdate", freigabe="vertraulich", types=("heute", "notiz")):
    dev, key = v.create_device("tailnet:test", f"Test {art}", art, freigabe=freigabe,
                               zugang="rahmen-beispiel" if art == "picpak" else "")
    for t in types:
        if t in MATRIX_TYPES:      # Spec 040: alle anderen Typen sind Overlays (nach Art des Geräts)
            v.set_matrix("tailnet:test", t, dev, True)
    return dev, key


def test_vertraulich_nie_auf_offenem_geraet(make):
    v = make(token="")
    pd, _ = device(v, "playdate", "vertraulich")
    pp, _ = device(v, "picpak", "offen")
    a = ingest(v, day_card(), typ="heute")
    assert own(v, a["zugestellt"]) == {pd, pp}
    b = ingest(v, {"title": "Notiz", "elements": [{"t": "text", "s": "privat"}]}, typ="heute",
               vertraulichkeit="vertraulich")
    assert own(v, b["zugestellt"]) == {pd}
    assert b["zurueckgehalten"][pp] == "vertraulichkeit"


def test_vorgabe_der_quelle_nur_verschaerfen(make):
    v = make(token="")
    pp, _ = device(v, "playdate", "offen", types=("info",))
    r = ingest(v, {"title": "x", "elements": [{"t": "text", "s": "y"}]}, source="rolle:wissen", typ="info",
               vertraulichkeit="offen")
    assert r["vertraulichkeit"] == "vertraulich" and own(v, r["zugestellt"]) == set()
    assert v.store.one("SELECT 1 FROM protokoll WHERE ereignis='lockerung-ignoriert'")
    v.set_source("tailnet:test", "rolle:wissen", "offen")
    r = ingest(v, {"title": "x2", "elements": [{"t": "text", "s": "y"}]}, source="rolle:wissen", typ="info")
    assert own(v, r["zugestellt"]) == {pp}


def test_neuer_typ_ist_overlay(make):
    """Spec 040: Ein neuer Typ ist Overlay, also an interaktiven Geräten an und am Bilderrahmen aus."""
    v = make(token="")
    pd, _ = device(v)
    pp, _ = device(v, "picpak", "offen")
    r = ingest(v, {"title": "Wetter", "elements": [{"t": "text", "s": "sonnig"}]}, typ="wetter")
    assert own(v, r["zugestellt"]) == {pd} and r["zurueckgehalten"][pp] == "typ-aus"
    assert v.store.one("SELECT 1 FROM typen WHERE name='wetter'")
    assert [t["name"] for t in v.overview()["typen"]] == ["heute"]
    assert "wetter" in [t["name"] for t in v.overview()["overlays"]]


def test_typ_ableitung_und_karte_je_eintrag(make):
    v = make(token="")
    pd, _ = device(v, types=("heute", "erinnerung", "antwort"))
    body = json.dumps({"cards": [day_card(), {"key": "remind-7", "title": "Erinnerung",
                                               "elements": [{"t": "text", "s": "x"}]},
                                 {"title": "Antwort", "elements": [{"t": "text", "s": "z"}], "typ": "antwort"}]})
    out = v.ingest("rolle:concierge", body.encode())["karten"]
    assert [k["typ"] for k in out] == ["heute", "erinnerung", "antwort"]


def test_geheimnis_wird_abgelehnt(make):
    v = make(token="")
    with pytest.raises(KartenError) as e:
        v.ingest("rolle:concierge", b'{"title":"t","elements":[{"t":"text","s":"ghp_' + b"a" * 36 + b'"}]}')
    assert e.value.status == 422
    row = v.store.one("SELECT daten FROM protokoll WHERE ereignis='geheimnis-abgelehnt'")
    assert "ghp_" not in row["daten"]


def test_textkarte_und_kaputtes_json(make):
    v = make(token="")
    out = v.ingest("rolle:concierge", b"nur Text ohne JSON", text=True)["karten"]
    assert out[0]["typ"] == "antwort"
    out = v.ingest("rolle:concierge", b'{"title": "kaputt"')["karten"]
    assert len(out) == 1


def test_fassung_ersetzt_und_idempotent(make):
    v = make(token="")
    pd, key = device(v)
    a = ingest(v, day_card(), typ="heute")
    b = ingest(v, day_card(), typ="heute")
    assert b.get("unveraendert") and b["seq"] == a["seq"]
    c = ingest(v, day_card(todos=("t1",)), typ="heute")
    assert c["seq"] > a["seq"] and c["id"] == a["id"]
    dev = v.device_by_key(key)
    cards = v.inbox(dev, 0)["cards"]
    # Nachtrag Spec 040: nur die aktuelle Fassung bleibt, die ältere ist sofort weg
    assert [(x["key"], x["id"]) for x in cards] == [("heute-2025-12-01", c["seq"])]
    assert not v.store.one("SELECT 1 FROM fassungen WHERE seq=?", (a["seq"],))


def test_schluessel_nur_hash_und_sperren(make):
    v = make(token="")
    pd, key = device(v)
    assert key.startswith(f"pkd_{pd}_")
    assert v.store.one("SELECT schluessel_hash FROM geraete WHERE id=?", (pd,))["schluessel_hash"] == sha(key)
    assert key not in json.dumps([dict(r) for r in v.store.q("SELECT * FROM geraete")])
    v.update_device("tailnet:test", pd, zustand="gesperrt")
    assert v.device_by_key(key)["zustand"] == "gesperrt"
    assert v.store.one("SELECT 1 FROM protokoll WHERE ereignis='geraet-gesperrt'")


def test_abruf_zukunfts_cursor_und_anzeigegeraet_ohne_choices(make):
    v = make(token="")
    pd, key = device(v)
    pp, _ = device(v, "picpak", "offen")
    ingest(v, day_card(), typ="heute")
    out = v.inbox(v.device_by_key(key), 999_999)
    assert out["cards"] and out["next"] == out["cards"][-1]["id"]
    seq = out["cards"][0]["id"]
    row = v.store.one("SELECT f.seq, f.body, f.ts, k.job FROM fassungen f JOIN karten k ON k.id=f.karte WHERE f.seq=?",
                      (seq,))
    assert "choices" not in v.card_out(row, v.device(pp))


def test_matrix_aus_nimmt_karte_vom_geraet(make):
    v = make(token="")
    pd, key = device(v)
    a = ingest(v, day_card(), typ="heute")
    v.set_matrix("tailnet:test", "heute", pd, False)
    assert v.pop_removals(pd) == [{"key": "heute-2025-12-01", "id": a["seq"]}]
    assert v.inbox(v.device_by_key(key), 0)["cards"] == []
    entry = v.store.one("SELECT daten FROM protokoll WHERE ereignis='matrix' ORDER BY id DESC")
    assert json.loads(entry["daten"]) == {"typ": "heute", "geraet": pd, "alt": True, "neu": False}


def test_abhaken_vormerken_ueberall_und_einmal_weiter(make):
    v = make(token="")
    pd, key = device(v)
    web, wkey = device(v, "web")
    pp, _ = device(v, "picpak", "offen")
    a = ingest(v, day_card(), typ="heute")
    dev = v.device_by_key(key)
    r = v.interaction(dev, {"id": "i1", "card": a["seq"], "action": "check", "item": "t1"})
    assert r["vorgemerkt"] > a["seq"]
    for k in (key, wkey):
        latest = v.inbox(v.device_by_key(k), a["seq"])["cards"][-1]
        todo = latest["day"]["todos"][0]
        assert todo["done"] and todo["pending"]
    assert v.store.one("SELECT ergebnis FROM zustellungen WHERE seq=? AND geraet=?", (r["vorgemerkt"], pp))
    again = v.interaction(dev, {"id": "i1", "card": a["seq"], "action": "check", "item": "t1"})
    assert again["already"] is True
    import time
    for _ in range(50):
        if v.forwarded:
            break
        time.sleep(0.02)
    assert len(v.forwarded) == 1 and v.forwarded[0][0] == "rolle:concierge"
    confirmed = day_card()
    confirmed["day"]["todos"][0]["done"] = True
    c = ingest(v, confirmed, typ="heute")
    assert "pending" not in json.dumps(v.version(c["seq"]))


def test_interaktion_nur_interaktiv_und_zugestellt(make):
    v = make(token="")
    pd, key = device(v, types=("antwort",))
    pp, _ = device(v, "picpak", "offen", types=("antwort",))
    a = ingest(v, {"title": "Frage", "kind": "question", "elements": [{"t": "text", "s": "?"}],
                   "choices": [{"label": "Ja", "value": "ja"}]})
    other, okey = device(v, types=())   # erst danach angelegt: Karte nie zugestellt
    with pytest.raises(KartenError) as e:
        v.interaction(v.device(pp), {"id": "x1", "card": a["seq"], "action": "choose", "value": "ja"})
    assert e.value.status == 403
    with pytest.raises(KartenError) as e:
        v.interaction(v.device_by_key(okey), {"id": "x2", "card": a["seq"], "action": "choose", "value": "ja"})
    assert e.value.status == 404
    assert v.interaction(v.device_by_key(key), {"id": "x3", "card": a["seq"], "value": "ja"}) == {"job": "x3"}
    assert v.interaction(v.device_by_key(key), {"id": "x4", "card": a["seq"], "value": "nein"})["already"] == \
        "beantwortet"


def test_kopplung_mit_geraetecode(make):
    v = make(token="")
    start = v.pairing_start("playdate", "Playdate")
    assert v.pairing_fetch(start["kopplung"])[0] == 202
    with pytest.raises(KartenError):
        v.pairing_confirm("tailnet:test", "FALSCH12")
    dev = v.pairing_confirm("tailnet:test", start["code"][:4] + "-" + start["code"][4:])
    status, body = v.pairing_fetch(start["kopplung"])
    assert status == 200 and v.device_by_key(body["schluessel"])["id"] == dev
    assert v.pairing_fetch(start["kopplung"])[0] == 410
    assert not v.store.one("SELECT schluessel FROM kopplungen WHERE geraet=?", (dev,))["schluessel"]


def test_kopplung_g1(make):
    """Spec 050: Gerätecode-Kopplung mit Art g1 legt ein interaktives Gerät im Profil g1-576x136 an."""
    v = make(token="")
    start = v.pairing_start("g1", "Brille")
    dev = v.pairing_confirm("tailnet:test", start["code"])
    d = v.device(dev)
    assert (d["art"], d["profil"], d["interaktiv"]) == ("g1", "g1-576x136", 1)
    status, body = v.pairing_fetch(start["kopplung"])
    assert status == 200 and body["schluessel"].startswith("pkd_")


def test_kopplung_app(make):
    """Spec 054: Gerätecode-Kopplung mit Art app legt ein nicht interaktives Gerät an, alle Matrix-Schalter aus."""
    v = make(token="")
    start = v.pairing_start("app", "Weitere App")
    dev = v.pairing_confirm("tailnet:test", start["code"])
    d = v.device(dev)
    assert (d["art"], d["profil"], d["interaktiv"], d["weg"]) == ("app", "playdate-400x240", 0, "pull")
    assert not any(v.is_on(t, dev) for t in MATRIX_TYPES)
    status, body = v.pairing_fetch(start["kopplung"])
    assert status == 200 and body["schluessel"].startswith("pkd_")
    assert v.device_by_key(body["schluessel"])["id"] == dev


def test_app_bekommt_keine_karten(make):
    """Spec 054: Art app bekommt ab Werk keine Karte: keine Tageskarte, keine Fenster (auch mit allen Overlays aus
    PKK_GERAETE_FENSTER), keine an das Gerät gerichtete Karte; eine Vorlage überträgt nichts."""
    v = make(token="", device_overlays=("*",))
    pd, _ = device(v, "playdate")
    app, key = v.create_device("tailnet:test", "App", "app", vorlage=pd)
    assert not any(v.is_on(t, app) for t in MATRIX_TYPES)
    for typ in ("heute", "eingang", "frage", "erinnerung", "test", "neu-typ"):
        assert not v.is_on(typ, app), typ
    a = ingest(v, day_card(), typ="heute")
    assert pd in a["zugestellt"] and app not in a["zugestellt"]
    assert a["zurueckgehalten"][app] == "typ-aus"
    b = ingest(v, {"title": "Frage", "elements": [{"t": "text", "s": "?"}], "choices": ["ja"]}, typ="frage")
    assert app not in b["zugestellt"]
    assert v.inbox(v.device_by_key(key), 0, 10)["cards"] == []
    # der Eigentümer kann die Tageskarte bewusst einschalten
    v.set_matrix("tailnet:test", "heute", app, True)
    assert v.is_on("heute", app)


def test_kopplung_laeuft_ab_und_bremse(make):
    clock = Clock()
    v = make(token="", clock=clock)
    start = v.pairing_start("playdate")
    clock.tick(601)
    assert v.pairing_fetch(start["kopplung"])[0] == 410
    for _ in range(4):
        v.pairing_start("playdate")
    with pytest.raises(KartenError):
        for _ in range(10):
            v.pairing_start("playdate")


def test_bestand_aus_gemeinsamem_token_und_alten_karten(make):
    legacy = [(41, {"v": 1, "title": "Alt", "kind": "result", "elements": [{"t": "text", "s": "a"}]}),
              (42, {"v": 1, "title": "Heute", "key": "heute-2025-12-01", "kind": "status", "elements": []})]
    v = make(legacy_cards=legacy, frames=["rahmen-beispiel"])
    dev = v.device_by_key(LEGACY_TOKEN)
    assert dev["bestand"] and dev["art"] == "playdate"
    out = v.inbox(dev, 40)
    assert [c["id"] for c in out["cards"]] == [41, 42]
    a = ingest(v, {"title": "Neu", "elements": [{"t": "text", "s": "n"}]})
    assert a["seq"] > 42
    names = {d["name"] for d in v.overview()["geraete"]}
    assert {"Playdate (Bestand)", "Web (Bestand)", "PicPak rahmen-beispiel"} <= names
    picpak = next(d for d in v.overview()["geraete"] if d["art"] == "picpak")
    assert not v.is_on("antwort", picpak["id"]) and v.is_on("heute", picpak["id"])
    assert v.web_device(None, "eigentuemer")["name"] == "Web (Bestand)"
    assert v.web_device(None, "gast") is None


def test_praesenz_und_anforderung_beim_aktivieren(make):
    clock = Clock()
    v = make(token="", clock=clock)
    pd, key = device(v)
    assert v.touch(pd) is True
    assert v.online(v.device(pd))
    clock.tick(200)
    assert not v.online(v.device(pd))
    asked = v.activate(pd)
    assert asked and asked[0].startswith("heute-")
    assert v.runner.inbox()[0][2] == "concierge"
    v.activate(pd)
    assert len(v.runner.inbox()) == 1           # höchstens einmal je 30 Minuten
    assert v.pending_request(asked)
    clock.tick(91)
    assert not v.pending_request(asked)


def test_testkarte_und_protokollkette(make):
    v = make(token="")
    pd, key = device(v, types=())
    seq = v.test_card("tailnet:test", pd)
    assert v.inbox(v.device_by_key(key), 0)["cards"][0]["id"] == seq
    assert v.protocol()["kette"] == "unverändert"
    v.store.x("UPDATE protokoll SET daten='{}' WHERE ereignis='testkarte'")
    assert v.protocol()["kette"].startswith("gebrochen")


def test_aufraeumen_overlay_nach_24_h(make):
    clock = Clock()
    v = make(token="", clock=clock)
    pd, key = device(v, types=("antwort",))
    ingest(v, {"title": "alt", "elements": [{"t": "text", "s": "a"}]})
    clock.tick(8 * 86400)      # Nachtrag Spec 040: Overlay ohne Antwort höchstens 24 h
    b = ingest(v, {"title": "neu", "elements": [{"t": "text", "s": "b"}]})
    v.cleanup()
    assert [c["id"] for c in v.inbox(v.device_by_key(key), 0)["cards"]] == [b["seq"]]


def test_mark_item_checklist():
    card = {"elements": [{"t": "checklist", "items": [{"id": "a", "s": "x", "done": False}]}]}
    new = mark_item(card, "a", True)
    assert new["elements"][0]["items"][0] == {"id": "a", "s": "x", "done": True, "pending": True}
    assert mark_item(card, "zz", True) is None
