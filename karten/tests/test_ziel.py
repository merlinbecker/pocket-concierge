"""Spec 025: Karte an genau ein Gerät, Typ eingang bei interaktiven Geräten AN, Rückkanal zur Eingangs-Queue."""
import json
import socket
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import LEGACY_TOKEN

from pocket_karten.config import Config
from pocket_karten.core import KartenError, Verteiler
from pocket_karten.store import Store

EINGANG = "dienst:pocket-eingang"


def quittung(entry="m1", choices=True):
    card = {"v": 1, "title": "Abgelegt", "kind": "status", "key": f"eingang-{entry}", "topic": "eingang",
            "elements": [{"t": "text", "s": "Thema Haushalt, Platz 1"}]}
    if choices:
        card["choices"] = [{"label": "Okay", "value": "close", "action": "close"},
                           {"label": "Dringend", "value": "eingang:dringend"},
                           {"label": "Zurückziehen", "value": "eingang:zurueckziehen"}]
    return json.dumps(card).encode()


def test_typ_eingang_bei_interaktiven_geraeten_an(make):
    v = make(frames=["rahmen-beispiel"])
    devs = {d["art"]: d["id"] for d in v.overview()["geraete"]}
    assert v.is_on("eingang", devs["playdate"]) and v.is_on("eingang", devs["web"])
    assert not v.is_on("eingang", devs["picpak"])
    pd, _ = v.create_device("tailnet:test", "Neu", "playdate")
    pp, _ = v.create_device("tailnet:test", "Rahmen", "picpak", zugang="rahmen-zwei")
    assert v.is_on("eingang", pd) and not v.is_on("eingang", pp)
    with pytest.raises(KartenError) as e:                     # Spec 040: Overlays sind nicht schaltbar
        v.set_matrix("tailnet:test", "eingang", pd, False)
    assert e.value.status == 400 and e.value.code == "typ_fest"


def test_overlay_folgt_der_art_nicht_der_tabelle(make):
    """Spec 040: Zeilen der Tabelle matrix zählen für Overlays nicht (Altbestand mit eingang aus)."""
    v = make()
    pd, _ = v.create_device("tailnet:test", "Alt", "playdate")
    legacy = v.device_by_key(LEGACY_TOKEN)["id"]
    v.store.x("UPDATE matrix SET an=0 WHERE typ='eingang'")
    pp, _ = v.create_device("tailnet:test", "Rahmen", "picpak", zugang="rahmen-zwei")
    v.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES ('eingang', ?, 1)", (pp,))
    v2 = Verteiler(v.cfg, clock=v.clock, run=v.run, forward=v.forward)
    assert v2.is_on("eingang", pd) and v2.is_on("eingang", legacy)
    assert not v2.is_on("eingang", pp)


def test_alte_datenbank_bekommt_spalte_ziel(tmp_path):
    db = tmp_path / "alt.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE karten (id INTEGER PRIMARY KEY AUTOINCREMENT, schluessel TEXT UNIQUE, quelle TEXT, "
                "typ TEXT, thema TEXT, job TEXT, aktuell INTEGER)")
    con.commit()
    con.close()
    s = Store(db)
    assert "ziel" in [r[1] for r in s.q("PRAGMA table_info(karten)")]


def test_quittung_nur_an_herkunftsgeraet(make):
    v = make(token="")
    a, _ = v.create_device("tailnet:test", "Playdate", "playdate")
    b, _ = v.create_device("tailnet:test", "Laptop", "web")
    out = v.ingest(EINGANG, quittung(), job="m1", ziel=a)["karten"][0]
    assert out["typ"] == "eingang" and out["zugestellt"] == [a]
    assert out["zurueckgehalten"][b] == "anderes-geraet"
    # Folgefassung ohne Angabe (z. B. „Verstanden“ des Servers) bleibt beim selben Gerät
    nxt = v.ingest("dienst:pocket-server", quittung(choices=False), job="m1")["karten"][0]
    assert nxt["zugestellt"] == [a]
    # Sperre gilt auch am Zielgerät (Overlays sind seit Spec 040 nicht schaltbar)
    v.update_device("tailnet:test", a, zustand="gesperrt")
    out = v.ingest(EINGANG, quittung("m2"), ziel=a)["karten"][0]
    assert out["zugestellt"] == [] and out["zurueckgehalten"][a] == "gesperrt"


def test_ohne_oder_mit_unbekanntem_geraet_nur_bestandsgeraete(make):
    """Spec 051: Quittung ohne bekanntes Herkunftsgerät nur an Bestandsgeräte, nie an gekoppelte."""
    v = make(token="")
    a, _ = v.create_device("tailnet:test", "Playdate", "playdate")
    b, _ = v.create_device("tailnet:test", "Laptop", "web")
    web = v.web_device(None, "eigentuemer")["id"]               # Web (Bestand), ebenfalls interaktiv
    assert set(v.ingest(EINGANG, quittung())["karten"][0]["zugestellt"]) == {web}
    out = v.ingest(EINGANG, quittung("m3"), ziel="gunbekannt00")["karten"][0]
    assert set(out["zugestellt"]) == {web}
    assert out["zurueckgehalten"][a] == out["zurueckgehalten"][b] == "anderes-geraet"
    assert v.store.one("SELECT 1 FROM protokoll WHERE ereignis='ziel-unbekannt'")


def test_ziel_nur_fuer_erlaubte_quellen(make):
    v = make(token="")
    a, _ = v.create_device("tailnet:test", "Playdate", "playdate")
    with pytest.raises(KartenError) as e:
        v.ingest("rolle:concierge", quittung(), ziel=a)
    assert e.value.status == 403
    with pytest.raises(KartenError) as e:
        v.ingest(EINGANG, quittung(), ziel="../x")
    assert e.value.status == 400


def test_knoepfe_je_fassung_und_antwort_an_quelle(make):
    v = make(token="")
    a, key = v.create_device("tailnet:test", "Playdate", "playdate")
    dev = v.device_by_key(key)
    first = v.ingest(EINGANG, quittung(), ziel=a)["karten"][0]
    assert v.interaction(dev, {"id": "i1", "card": first["seq"], "value": "eingang:dringend"}) == {"job": "i1"}
    assert v.interaction(dev, {"id": "i2", "card": first["seq"], "value": "eingang:zurueckziehen"})["already"] == \
        "beantwortet"
    body = json.loads(quittung())
    body["choices"] = [{"label": "Normal", "value": "eingang:normal"}]
    second = v.ingest(EINGANG, json.dumps(body).encode())["karten"][0]
    # Spec 045: nach der Antwort ist die Quittung auf diesem Gerät zu, auch neue Fassungen kommen nicht mehr
    assert a not in second["zugestellt"] and v.bestand(a) == []
    for _ in range(100):
        if len(v.forwarded) == 1:
            break
        threading.Event().wait(0.01)
    src, payload = next(f for f in v.forwarded if f[1]["id"] == "i1")
    assert src == EINGANG and payload["card"]["key"] == "eingang-m1" and payload["geraet_id"] == a
    assert payload["geraet"] == "Playdate" and payload["value"] == "eingang:dringend"


def test_okay_im_altformat_schliesst_nur(make):
    """Spec 052: choose auf die Auswahl mit action close („Okay“) wirkt wie close, nichts geht an die Queue."""
    v = make(token="")
    a, key = v.create_device("tailnet:test", "Playdate", "playdate")
    dev = v.device_by_key(key)
    first = v.ingest(EINGANG, quittung(), ziel=a)["karten"][0]
    assert v.interaction(dev, {"id": "i1", "card": first["seq"], "value": "close"}) == {"job": "i1",
                                                                                          "geschlossen": True}
    assert v.bestand(a) == []
    threading.Event().wait(0.05)
    assert v.forwarded == []
    second = v.ingest(EINGANG, quittung())["karten"][0]
    assert a not in second["zugestellt"]


class _Handler(BaseHTTPRequestHandler):
    seen: list = []

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("content-length") or 0)
        _Handler.seen.append((self.path, json.loads(self.rfile.read(n))))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *_a):
        pass


class _UnixServer(HTTPServer):
    address_family = socket.AF_UNIX

    def server_bind(self):
        self.socket.bind(self.server_address)

    def get_request(self):
        req, _ = self.socket.accept()
        return req, ("unix", 0)


def test_rueckkanal_ueber_unix_socket(tmp_path):
    import tempfile
    path = tempfile.mktemp(prefix="pkkant", dir="/tmp")
    srv = _UnixServer(path, _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        assert Verteiler._forward_unix(path, {"id": "i1", "value": "eingang:parken"}) is True
        assert _Handler.seen[-1] == ("/v1/karten/antwort", {"id": "i1", "value": "eingang:parken"})
    finally:
        srv.shutdown()
        srv.server_close()
    with pytest.raises(OSError):
        Verteiler._forward_unix(str(tmp_path / "fehlt.sock"), {})


def test_konfiguration_aus_umgebung(tmp_path):
    cfg = Config.from_env({"HOME": str(tmp_path)})
    assert cfg.target_sources == ("dienst:pocket-eingang", "dienst:pocket-server")
    assert cfg.answer_targets == {EINGANG: "/run/pocket-eingang/rolle.sock"}
    cfg = Config.from_env({"HOME": str(tmp_path), "PKK_ZIEL_QUELLEN": "rolle:concierge dienst:x",
                           "PKK_ANTWORT_ZIELE": "dienst:y=/run/y.sock rolle:z=/run/z.sock dienst:w=relativ"})
    assert cfg.target_sources == ("dienst:x",) and cfg.answer_targets == {"dienst:y": "/run/y.sock"}
