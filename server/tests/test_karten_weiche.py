"""Weiche zum Kartenverteiler (Spec 023): PDC_KARTEN_MODE parallel (Standard) und karten, echter Kartenverteiler
auf einem Unix-Socket im Test (Identität fest dienst:pocket-server)."""
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest
from conftest import CARD_TOKEN, TOKEN, local_client, tailnet_client

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def karten(tmp_path):
    sys.path.insert(0, str(ROOT / "karten"))
    import uvicorn
    from pocket_karten.app import create_role_app
    from pocket_karten.config import Config
    from pocket_karten.core import Verteiler
    from pocket_karten.serve import unix_socket

    run = Path(tempfile.mkdtemp(prefix="pkk", dir="/tmp"))
    cfg = Config(data=tmp_path / "karten", role_socket=run / "r.sock", web_socket=run / "w.sock",
                 server_dir=ROOT / "server", legacy_token=TOKEN, legacy_db=tmp_path / "data" / "pdc.db",
                 device_overlays=("*",))   # Spec 045: hier alle Fenster wie bis Spec 044
    forwarded = []
    v = Verteiler(cfg, forward=lambda src, payload: forwarded.append((src, payload)) or True)
    v.forwarded = forwarded
    sock = unix_socket(str(cfg.role_socket))
    server = uvicorn.Server(uvicorn.Config(create_role_app(v, identify=lambda _r: "dienst:pocket-server"),
                                           log_level="warning"))
    t = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.02)
    yield v, str(cfg.role_socket)
    server.should_exit = True
    t.join(5)
    shutil.rmtree(run, ignore_errors=True)


def card(v, typ="antwort"):
    return v.ingest("rolle:concierge", json.dumps({"title": "K", "elements": [{"t": "text", "s": "x"}],
                                                   "choices": [{"label": "Ja", "value": "ja"}]}).encode(),
                    typ=typ)["karten"][0]


def test_parallel_altes_token_wie_bisher_neuer_schluessel_zum_verteiler(server, karten):
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    main.emit("j", {"v": 1, "title": "Alt", "elements": []}, mirror=False)
    assert c.get("/inbox?since=0").json()["cards"][0]["title"] == "Alt"
    dev, key = v.create_device("admin", "pd", "playdate")
    # Spec 040: antwort ist Overlay, an interaktiven Geräten immer an
    a = card(v)
    r = c.get("/inbox?since=0", headers={"X-Token": key})
    assert r.status_code == 200 and [x["id"] for x in r.json()["cards"]] == [a["seq"]]
    assert c.get("/inbox?since=0", headers={"X-Token": "pkd_gfalsch_xxx"}).status_code == 401
    r = c.post("/interaction", headers={"X-Token": key},
               json={"id": "i1", "card": a["seq"], "action": "choose", "value": "ja"})
    assert r.status_code == 200 and r.json() == {"job": "i1"}


def test_bestand_und_410_gehen_durch(server, karten):
    """Spec 044: ``bestand`` kommt unverändert beim Gerät an, 410 des Verteilers auch; nichts wird weitergegeben."""
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    dev, key = v.create_device("admin", "pd", "playdate")
    a, b = card(v), card(v)
    assert c.get("/inbox?since=0", headers={"X-Token": key}).json()["bestand"] == [a["seq"], b["seq"]]
    v.store.x("DELETE FROM zustellungen WHERE seq=?", (a["seq"],))
    v.store.x("DELETE FROM fassungen WHERE seq=?", (a["seq"],))
    v.store.x("DELETE FROM karten WHERE aktuell=?", (a["seq"],))
    r = c.get(f"/inbox?since={b['seq']}", headers={"X-Token": key})
    assert r.json() == {"cards": [], "next": b["seq"], "bestand": [b["seq"]]}
    r = c.post("/interaction", headers={"X-Token": key}, json={"id": "i410", "card": a["seq"], "value": "ja"})
    assert r.status_code == 410 and r.json()["error"] == "geloescht"
    assert v.forwarded == []
    assert not main.q("SELECT 1 FROM jobs WHERE id='i410'")


def test_modus_karten_bestandstoken_sperrbar(server, karten):
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock, PDC_KARTEN_MODE="karten")
    bestand = v.device_by_key(TOKEN)
    assert bestand["bestand"]
    a = card(v)
    assert c.get("/inbox?since=0").json()["cards"][-1]["id"] == a["seq"]
    v.update_device("admin", bestand["id"], zustand="gesperrt")
    main._KEY_CACHE.clear()
    assert c.get("/inbox?since=0").status_code == 401
    assert c.post("/task-text", content=b"Hallo").status_code == 401


def test_kartenverteiler_fehlt(server):
    main, c = server(PDC_KARTEN_SOCKET="/nicht/da.sock")
    assert c.get("/inbox?since=0").status_code == 200                    # parallel: gemeinsames Token wie bisher
    assert c.get("/inbox", headers={"X-Token": "pkd_gx_y"}).status_code == 401
    main2, c2 = server(PDC_KARTEN_SOCKET="/nicht/da.sock", PDC_KARTEN_MODE="karten")
    assert c2.get("/inbox?since=0").status_code == 401


def test_sse_durchgereicht(server, karten):
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    dev, key = v.create_device("admin", "web", "web")
    # Spec 040: antwort ist Overlay, an interaktiven Geräten immer an
    a = card(v)
    r = c.get("/events?since=0&once=1", headers={"X-Token": key})
    assert r.status_code == 200 and f"id: {a['seq']}" in r.text and "event: card" in r.text


def test_browser_mit_geraetecookie(server, karten):
    v, sock = karten
    main, _c = server(PDC_KARTEN_SOCKET=sock)
    main.emit("j", {"v": 1, "title": "Alt", "elements": []}, mirror=False)
    dev, key = v.create_device("admin", "Laptop", "web")
    # Spec 040: antwort ist Overlay, an interaktiven Geräten immer an
    a = card(v)
    t = tailnet_client(main)
    assert t.get("/concierge/api/inbox?since=0").json()["cards"][0]["title"] == "Alt"
    t.cookies.set("__Host-pdc-geraet", key)
    assert [x["id"] for x in t.get("/concierge/api/inbox?since=0").json()["cards"]] == [a["seq"]]


def test_kopplung_ueber_geraete_zone(server, karten):
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    t = tailnet_client(main)
    r = t.post("/geraet/v1/kopplung", json={"art": "playdate"})
    assert r.status_code == 200 and len(r.json()["code"]) == 8
    assert t.post("/geraet/v1/kopplung/abholen", json={"kopplung": r.json()["kopplung"]}).status_code == 202


def test_interne_antwort_an_concierge(server):
    main, c = server()
    lc = local_client(main)
    body = {"id": "kv1", "action": "check", "item": "t1",
            "card": {"id": 77, "title": "Heute", "key": "heute-2025-12-01",
                     "elements": [{"t": "checklist", "items": [{"id": "t1", "s": "Spülen"}]}]}}
    assert lc.post("/internal/karten/interaktion", json=body).status_code == 403
    r = lc.post("/internal/karten/interaktion", json=body, headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200 and r.json() == {"job": "kv1"}
    row = main.q("SELECT input, meta FROM jobs WHERE id='kv1'")[0]
    assert "Spülen" in row["input"] and "abgehakt" in row["input"] and json.loads(row["meta"])["card"] == 77


def test_eigene_karten_des_servers_gehen_mit(server, karten):
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    main.emit("j9", main.status_card("Verstanden", "Hallo"))
    for _ in range(100):
        row = v.store.one("SELECT quelle, typ, job FROM karten WHERE job='j9'")
        if row:
            break
        time.sleep(0.02)
    assert row and row["quelle"] == "dienst:pocket-server" and row["typ"] == "antwort"
    lc = local_client(main)
    lc.post("/internal/cards?job=j8", content=b'{"title":"x","elements":[{"t":"text","s":"y"}]}',
            headers={"X-Card-Token": CARD_TOKEN})
    time.sleep(0.2)
    assert v.store.one("SELECT 1 FROM karten WHERE job='j8'") is None    # pocket-card liefert selbst


def test_bisheriger_weg_ohne_pruefung(server, karten):
    """Spec 039 (FR-007): gemeinsames Token im Modus parallel bleibt beim Bestand, ohne Prüfung im Verteiler;
    ein Geräteschlüssel prüft bei jedem Abruf."""
    v, sock = karten
    main, c = server(PDC_KARTEN_SOCKET=sock)
    v.run = lambda cmd, **kw: __import__("subprocess").CompletedProcess(cmd, 0, b"", b"")   # kein echter Concierge
    calls = []
    orig = v.check
    v.check = lambda *a, **kw: calls.append(a) or orig(*a, **kw)
    main.emit("j", {"v": 1, "title": "Alt", "elements": []}, mirror=False)
    for _ in range(3):
        assert c.get("/inbox?since=0").json()["cards"][0]["title"] == "Alt"
    assert calls == []
    dev, key = v.create_device("admin", "pd", "playdate")
    assert c.get("/inbox?since=0", headers={"X-Token": key}).status_code == 200
    assert len(calls) == 1
