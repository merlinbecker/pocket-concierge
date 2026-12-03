"""R1-Creation und Geräte von außen (Spec 028 B, ADR 66): /r1/ statisch, öffentlich nur mit PDC_PUBLIC_DEVICES=1
und nur mit Geräteschlüssel pkd_… (nie das gemeinsame Token); seit Spec 037 (ADR 72) dazu die Gerätecode-Kopplung."""
import json

from conftest import TOKEN, public_client, tailnet_client
from test_karten_weiche import card, karten  # noqa: F401  (Fixture)


def test_r1_seite_im_tailnet(server):
    main, _ = server()
    c = tailnet_client(main)
    r = c.get("/r1/")
    assert r.status_code == 200 and "R1" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["referrer-policy"] == "no-referrer"
    assert c.get("/r1/app.js").status_code == 200
    assert "r1-240x282" in c.get("/r1/render.js").text
    assert "r1-240x282" in c.get("/r1/tiles.js").text   # Spec 042: Tile-Zeichner
    assert c.get("/r1/gfx/tilemap/pocket.json").status_code == 200
    assert c.get("/r1/gfx/tilemap/pocket-table-8-16.png").headers["content-type"] == "image/png"
    assert c.get("/r1/gfx/tilemap/std-table-16-16.png").headers["content-type"] == "image/png"
    assert c.get("/r1/gfx/fonts/pocket-8x16.fnt").status_code == 200
    assert c.get("/r1/../main.py").status_code == 404
    assert c.get("/r1/main.py").status_code == 404
    assert c.get("/r1/gfx/geheim/x.png").status_code == 404
    assert c.get("/r1", follow_redirects=False).headers["location"] == "/r1/"


def test_oeffentlich_standard_aus(server):
    main, _ = server()
    p = public_client(main)
    for path in ("/r1/", "/r1/app.js", "/inbox", "/events?once=1", "/rec/abc", "/geraet/v1/kopplung"):
        assert p.get(path, headers={"X-Token": "pkd_x_abcdefgh"}).status_code == 404, path
    for path in ("/geraet/v1/kopplung", "/geraet/v1/kopplung/abholen"):
        assert p.post(path, content=b"{}").status_code == 404, path


def test_oeffentlich_nur_mit_geraeteschluessel(server, karten):  # noqa: F811
    v, sock = karten
    main, _ = server(PDC_KARTEN_SOCKET=sock, PDC_PUBLIC_DEVICES="1")
    p = public_client(main)
    # statisch ohne Schlüssel
    assert p.get("/r1/").status_code == 200
    assert p.get("/r1/gfx/fonts/pocket-8x16.fnt").status_code == 200
    # gemeinsames Token und kein Token: abgelehnt, auch im Modus parallel
    assert p.get("/inbox", headers={"X-Token": TOKEN}).status_code == 401
    assert p.get("/inbox").status_code == 401
    assert p.get("/inbox", headers={"X-Token": "pkd_falsch_abcdefgh"}).status_code == 401
    # Assets, übrige /geraet/-Pfade und interne Pfade bleiben zu (Kopplung: Spec 037, eigener Test)
    assert p.post("/geraet/v1/andere", content=b"{}").status_code == 404
    assert p.post("/geraet/v1/kopplung/x", content=b"{}").status_code == 404
    assert p.get("/assets/x.png").status_code == 404
    assert p.get("/health").status_code == 404
    # eigener Schlüssel: Karten vom Kartenverteiler, Abhaken über ihn
    dev, key = v.create_device("admin", "R1", "r1")
    # Spec 040: antwort ist Overlay, an interaktiven Geräten immer an
    a = card(v)
    r = p.get("/inbox?since=0", headers={"X-Token": key})
    assert r.status_code == 200
    got = r.json()["cards"]
    assert [c["id"] for c in got] == [a["seq"]]
    r = p.post("/interaction", headers={"X-Token": key},
               content=json.dumps({"id": "r1a", "card": a["seq"], "action": "choose", "value": "ja"}))
    assert r.status_code == 200, r.text
    # Upload eines Diktats (s16le, 16 kHz) über denselben Weg
    assert p.put("/rec/r1rec/chunk/0", headers={"X-Token": key}, content=b"\0\0" * 800).status_code == 200
    assert p.get("/rec/r1rec", headers={"X-Token": key}).json()["have"] == [0]
    # gesperrt: binnen 5 s 401 (Zwischenspeicher im Test leeren)
    v.update_device("admin", dev, zustand="gesperrt")
    main._KEY_CACHE.clear()
    assert p.get("/inbox?since=0", headers={"X-Token": key}).status_code == 401


def test_web_ui_oeffentlich_unveraendert(server):
    main, _ = server(PDC_PUBLIC_DEVICES="1")
    p = public_client(main)
    # Web-UI weiter nur mit Anmeldung
    assert p.get("/concierge/", follow_redirects=False).status_code in (302, 401)


def test_qr_inhalt_wie_creations_sdk():
    """tools/r1_qr.py: JSON wie der QR-Generator des Creations SDK, Schlüssel nur im Fragment."""
    import importlib.util
    from pathlib import Path

    import pytest
    spec = importlib.util.spec_from_file_location("r1_qr", Path(__file__).resolve().parents[2] / "tools" / "r1_qr.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    key = "pkd_r1_" + "a" * 43
    p = mod.payload("https://host.example.invalid/r1/", key)
    assert set(p) == {"title", "url", "description", "iconUrl", "themeColor"}
    assert p["url"] == f"https://host.example.invalid/r1/#k={key}"
    assert mod.payload("https://host.example.invalid/r1", key)["url"].startswith("https://host.example.invalid/r1/#k=")
    for url in ("http://host.example.invalid/r1/", "https://host.example.invalid/r1/?k=x", "https:///r1/"):
        with pytest.raises(ValueError):
            mod.payload(url, key)
    with pytest.raises(ValueError):
        mod.payload("https://host.example.invalid/r1/", "geraet-test")


def test_aufnahme_doppelt_aus_dem_puffer(server):
    """Spec 028 (Puffer): Client sendet eine schon abgeschlossene Aufnahme erneut → nichts geschrieben,
    done erneut ignoriert, GET /rec liefert den Zustand (der Client löscht den Eintrag)."""
    main, c = server()
    assert c.put("/rec/puffer1/chunk/0", content=b"\x80" * 100).json() == {"ok": True, "n": 0}
    assert c.post("/rec/puffer1/done", content=json.dumps({"rate": 8820, "chunks": 1})).json()["ok"]
    status = c.get("/rec/puffer1").json()["status"]
    assert status and status != "uploading"
    r = c.put("/rec/puffer1/chunk/1", content=b"\x80" * 100).json()
    assert r["ok"] and r["already"]
    assert not (main.DATA / "rec" / "puffer1" / "1.chunk").exists()
    assert c.post("/rec/puffer1/done", content=json.dumps({"rate": 8820, "chunks": 1})).json()["ok"]


def test_aufnahme_am_stueck(server):
    """Spec 047: Der Playdate schickt eine Aufnahme als einen Chunk (bis 512 KB); größer ergibt 413."""
    main, c = server()
    assert main.CHUNK_MAX == 512 * 1024
    assert c.put("/rec/stueck1/chunk/0", content=b"\x80" * (300 * 1024)).json() == {"ok": True, "n": 0}
    assert c.post("/rec/stueck1/done", content=json.dumps({"rate": 8820, "chunks": 1})).json()["ok"]
    assert c.put("/rec/stueck2/chunk/0", content=b"\x80" * (512 * 1024 + 1)).status_code == 413


def test_kopplung_von_aussen_mit_schalter(server, karten):  # noqa: F811
    """Spec 037 (ADR 72): Gerätecode-Kopplung von außen nur mit PDC_PUBLIC_DEVICES=1; bestätigen kann nur
    der Eigentümer (hier direkt im Kartenverteiler), abholen nur mit dem Geheimnis der Kopplung."""
    v, sock = karten
    main, _ = server(PDC_KARTEN_SOCKET=sock, PDC_PUBLIC_DEVICES="1")
    p = public_client(main)
    r = p.post("/geraet/v1/kopplung", content=json.dumps({"art": "playdate", "name": "Playdate"}))
    assert r.status_code == 200, r.text
    start = r.json()
    assert set(start) == {"kopplung", "code", "ablauf", "intervall"}
    # offen, bis der Eigentümer bestätigt; falsches Geheimnis: abgelaufen
    assert p.post("/geraet/v1/kopplung/abholen", content=json.dumps({"kopplung": start["kopplung"]})).status_code == 202
    assert p.post("/geraet/v1/kopplung/abholen", content=json.dumps({"kopplung": "falsch"})).status_code == 410
    # mit dem Code allein gibt es keinen Schlüssel
    assert p.post("/geraet/v1/kopplung/abholen", content=json.dumps({"kopplung": start["code"]})).status_code == 410
    dev = v.pairing_confirm("admin", start["code"])
    r = p.post("/geraet/v1/kopplung/abholen", content=json.dumps({"kopplung": start["kopplung"]}))
    assert r.status_code == 200
    got = r.json()
    assert got["geraet"] == dev and got["schluessel"].startswith("pkd_") and got["name"] == "Playdate"
    # genau einmal abholbar
    assert p.post("/geraet/v1/kopplung/abholen", content=json.dumps({"kopplung": start["kopplung"]})).status_code == 410
    # der Schlüssel gilt dann an der Geräte-API von außen
    assert p.get("/inbox?since=0", headers={"X-Token": got["schluessel"]}).status_code == 200
    # nur POST; GET bleibt ohne Route
    assert p.get("/geraet/v1/kopplung").status_code in (404, 405)


def test_kopplung_von_aussen_gebremst(server, karten):  # noqa: F811
    """Bremse des Kartenverteilers gilt auch von außen: höchstens 5 offene Kopplungen."""
    _, sock = karten
    main, _ = server(PDC_KARTEN_SOCKET=sock, PDC_PUBLIC_DEVICES="1")
    p = public_client(main)
    codes = [p.post("/geraet/v1/kopplung", content=b"{}").status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_r1_config_schalter(server):
    """Spec 046: /r1/config.json nennt den Schalter PDC_R1_STT (Standard rabbit, unbekannt = rabbit)."""
    main, _ = server()
    r = tailnet_client(main).get("/r1/config.json")
    assert r.status_code == 200 and r.json() == {"stt": "rabbit"}
    assert r.headers["cache-control"] == "no-store"
    main, _ = server(PDC_R1_STT="aus")
    assert tailnet_client(main).get("/r1/config.json").json() == {"stt": "aus"}
    main, _ = server(PDC_R1_STT="quatsch")
    assert tailnet_client(main).get("/r1/config.json").json() == {"stt": "rabbit"}
    # von außen wie /r1/: nur mit PDC_PUBLIC_DEVICES=1
    assert public_client(main).get("/r1/config.json").status_code == 404
    main, _ = server(PDC_PUBLIC_DEVICES="1")
    assert public_client(main).get("/r1/config.json").json() == {"stt": "rabbit"}
