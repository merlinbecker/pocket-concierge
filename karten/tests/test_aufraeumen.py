"""Spec 040/041: Matrix nur heute (Migrationen), keine Bilder in der Datenbank, Aufbewahrung 7 Tage."""
import json
import sqlite3

from conftest import Clock, day_card

from pocket_karten.core import Verteiler
from pocket_karten.picpak_adapter import FrameAdapter
from pocket_karten.typen import KNOWN_OVERLAYS, MIGRATION_KEY, ONLY_TODAY_KEY

DAY = 86400


def on(v, dev):
    return {r["typ"] for r in v.store.q("SELECT typ FROM matrix WHERE geraet=? AND an=1", (dev,))}


def test_migration_einmalig_interaktiv_und_picpak(make):
    v = make(token="")
    web, _ = v.create_device("admin", "Web", "web")
    pp, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    # Altbestand: heute am Web aus, Antwort am Rahmen an
    v.store.x("UPDATE matrix SET an=0 WHERE geraet=?", (web,))
    v.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES ('antwort', ?, 1)", (pp,))
    v.store.x("DELETE FROM meta WHERE k=?", (MIGRATION_KEY,))
    v2 = Verteiler(v.cfg, clock=v.clock, run=v.run, forward=v.forward)
    assert on(v2, web) >= {"heute", *KNOWN_OVERLAYS}
    assert on(v2, pp) == {"heute"}
    assert v2.store.one("SELECT 1 FROM protokoll WHERE ereignis='matrix-vorgabe' AND daten LIKE '%interaktiv%'")
    # zweiter Start ändert nichts mehr
    v2.set_matrix("admin", "heute", web, False)
    v3 = Verteiler(v.cfg, clock=v.clock, run=v.run, forward=v.forward)
    assert not v3.is_on("heute", web) and v3.is_on("antwort", web) and not v3.is_on("antwort", pp)


def test_neue_geraete_heute_vorlage_nur_diese(make):
    v = make(token="")
    pd, _ = v.create_device("admin", "PD", "playdate")
    assert on(v, pd) == {"heute"}
    v.set_matrix("admin", "heute", pd, False)
    clone, _ = v.create_device("admin", "Kopie", "web", vorlage=pd)
    assert on(v, clone) == set() and v.is_on("frage", clone)


def test_nur_heute_migration_einmalig(make):
    """Spec 041: Matrix-Zeilen und Typ abend weg, Profil-Abschluss heute, zugestellte Abendkarten zurückgenommen,
    aber nicht gelöscht; neue Abendkarten gehen an kein Gerät."""
    v = make(token="")
    web, _ = v.create_device("admin", "Web", "web")
    pp, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    # Altbestand: abend in der Matrix, Profil mit Abschluss abend, zugestellte Abendkarte
    old = {"art": "zeitplan", "zeiten": ["05:30", "19:00"], "rotation": ["heute"], "abschluss": "abend"}
    v.store.x("UPDATE geraete SET aktualisierung=? WHERE id=?", (json.dumps(old), pp))
    for dev in (web, pp):
        v.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES ('abend', ?, 1)", (dev,))
    v.store.x("INSERT OR IGNORE INTO typen (name, quelle, erstmals) VALUES ('abend', 'karten', 0)")
    kid = v.store.x("INSERT INTO karten (schluessel, quelle, typ, thema, job) VALUES "
                    "('abend-2025-11-30', 'rolle:concierge', 'abend', 'heute', '')")
    seq = v._new_version(kid, json.dumps({"v": 1, "layout": "day-summary", "key": "abend-2025-11-30"}), "offen",
                         derived=False)
    v.store.x("INSERT INTO zustellungen (seq, geraet, ergebnis, grund, ts) VALUES (?, ?, 'zugestellt', '', 0)",
              (seq, web))
    v.store.x("DELETE FROM meta WHERE k=?", (ONLY_TODAY_KEY,))
    v2 = Verteiler(v.cfg, clock=v.clock, run=v.run, forward=v.forward)
    assert "abend" not in on(v2, web) | on(v2, pp)
    assert not v2.store.one("SELECT 1 FROM typen WHERE name='abend'")
    prof = json.loads(v2.store.one("SELECT aktualisierung FROM geraete WHERE id=?", (pp,))["aktualisierung"])
    assert prof["abschluss"] == "heute"
    assert v2.store.one("SELECT ergebnis FROM zustellungen WHERE seq=? AND geraet=?", (seq, web))["ergebnis"] == \
        "entfernt"
    assert v2.removals[web] == [{"key": "abend-2025-11-30", "id": seq}]
    assert v2.store.one("SELECT 1 FROM karten WHERE schluessel='abend-2025-11-30'")   # bleibt bis zur Frist
    assert v2.store.one("SELECT 1 FROM protokoll WHERE ereignis='nur-heute'")
    assert not v2.is_on("abend", web) and not v2.is_on("abend", pp)
    import pytest
    from pocket_karten.core import KartenError
    with pytest.raises(KartenError):
        v2.set_matrix("admin", "abend", web, True)
    # zweiter Start ändert nichts mehr
    n = v2.store.one("SELECT COUNT(*) n FROM protokoll WHERE ereignis='nur-heute'")["n"]
    v3 = Verteiler(v.cfg, clock=v.clock, run=v.run, forward=v.forward)
    assert v3.store.one("SELECT COUNT(*) n FROM protokoll WHERE ereignis='nur-heute'")["n"] == n


def test_testkarte_am_picpak(make):
    v = make(token="")
    pp, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    seq = v.test_card("admin", pp)
    row = v.store.one("SELECT ergebnis FROM zustellungen WHERE seq=? AND geraet=?", (seq, pp))
    assert row["ergebnis"] == "zugestellt"


def test_alte_tabelle_bilder_wird_entfernt(make, tmp_path):
    v = make(token="")
    path = v.cfg.data / "karten.db"
    v.store.db.close()
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE bilder (sha TEXT PRIMARY KEY, png BLOB, ts REAL)")
    con.execute("INSERT INTO bilder VALUES ('a', ?, 1)", (b"\x89PNG" + b"0" * 5000,))
    con.execute("DELETE FROM meta WHERE k='bilder_entfernt'")
    con.commit()
    con.close()
    v2 = Verteiler(v.cfg, clock=v.clock, run=v.run, forward=v.forward)
    assert not v2.store.one("SELECT 1 FROM sqlite_master WHERE name='bilder'")
    assert v2.store.one("SELECT daten FROM protokoll WHERE ereignis='bilder-entfernt'")
    assert v2.store.verify() == "unverändert"


def test_aufbewahrung_7_tage_mit_schutz(make):
    clock = Clock()
    v = make(token="", clock=clock)
    pd, key = v.create_device("admin", "PD", "playdate")
    pp, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    fa = FrameAdapter(v)
    day = v.frame_day().isoformat()
    first = v.ingest("rolle:concierge", json.dumps(day_card(day)).encode())["karten"][0]
    second = v.ingest("rolle:concierge", json.dumps(day_card(day, todos=("t1",))).encode())["karten"][0]
    old = v.ingest("rolle:concierge", b'{"title": "alt", "elements": [{"t": "text", "s": "a"}]}')["karten"][0]
    clock.tick(6)
    fa.step()                                     # Rahmen zeigt die Tageskarte (Schatten)
    shown = json.loads(v.store.one("SELECT zustand FROM upload_zustand WHERE geraet=?", (pp,))["zustand"])
    assert shown["shown_seq"] == second["seq"]
    clock.tick(8 * DAY)                           # Concierge still: keine neue Tageskarte
    young = v.ingest("rolle:concierge", b'{"title": "neu", "elements": [{"t": "text", "s": "b"}]}')["karten"][0]
    out = v.cleanup()
    seqs = {r["seq"] for r in v.store.q("SELECT seq FROM fassungen")}
    assert seqs == {second["seq"], young["seq"]}  # alte Fassung und alte Antwort weg, gezeigte Tageskarte bleibt
    assert first["seq"] not in seqs and old["seq"] not in seqs
    assert out["fassungen"] == 2 and out["karten"] == 1
    cards = [c["id"] for c in v.inbox(v.device_by_key(key), 0)["cards"]]
    assert cards == [second["seq"], young["seq"]]
    assert v.store.verify() == "unverändert"
    entry = v.store.one("SELECT daten FROM protokoll WHERE ereignis='aufgeraeumt'")
    assert json.loads(entry["daten"])["fassungen"] == 2
    assert v.cleanup() == {"zustellungen": 0, "fassungen": 0, "karten": 0}   # idempotent


def test_bild_endpunkt_nur_aus_dem_cache(make):
    from fastapi.testclient import TestClient

    from pocket_karten.app import create_web_app
    v = make(token="")
    v.last_image["g1"] = ("a" * 64, b"\x89PNGtest")
    c = TestClient(create_web_app(v), base_url="https://testserver")
    h = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": "nutzer@example.org"}
    r = c.get(f"/karten/api/bild/{'a' * 64}", headers=h)
    assert r.status_code == 200 and r.content == b"\x89PNGtest"
    assert c.get(f"/karten/api/bild/{'b' * 64}", headers=h).status_code == 404
