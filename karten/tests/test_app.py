"""HTTP: Rollen-Socket (Identität, Geräte-Pfade nur für pocket-server), SSE, UI-API mit Zonen und CSRF."""
import asyncio
import json

from conftest import SERVER, Clock, day_card
from fastapi.testclient import TestClient

from pocket_karten.app import create_role_app, create_web_app, stream

TAILNET = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": "nutzer@example.org"}
PUBLIC = {"X-PDC-Zone": "public"}


def role_client(v, who):
    box = {"who": who}
    return TestClient(create_role_app(v, identify=lambda _r: box["who"])), box


def web_client(v, headers):
    c = TestClient(create_web_app(v), base_url="https://testserver")
    r = c.get("/karten/api/uebersicht", headers=headers)
    assert r.status_code == 200
    return c, {**headers, "X-PKK-CSRF": c.cookies.get("__Host-pkk"), "Origin": "https://testserver"}


def test_einliefern_quelle_aus_identitaet(make):
    v = make(token="")
    c, _ = role_client(v, "rolle:concierge")
    r = c.post("/v1/karten?typ=heute", content=json.dumps(day_card()), headers={"X-Quelle": "rolle:anders"})
    assert r.status_code == 200 and r.json()["quelle"] == "rolle:concierge"
    r = c.post("/v1/karten", content=b"Hallo", headers={"Content-Type": "text/plain"})
    assert r.json()["karten"][0]["typ"] == "antwort"
    r = c.post("/v1/karten", content=b"")
    assert r.status_code == 400


def test_geraete_pfade_nur_fuer_pocket_server(make):
    v = make(token="")
    dev, key = v.create_device("admin", "pd", "playdate")
    v.set_matrix("admin", "heute", dev, True)
    v.ingest("rolle:concierge", json.dumps(day_card()).encode())
    c, box = role_client(v, "rolle:concierge")
    assert c.get("/v1/geraet/inbox", headers={"X-PKK-Schluessel": key}).status_code == 403
    box["who"] = SERVER
    r = c.get("/v1/geraet/inbox?since=0", headers={"X-PKK-Schluessel": key})
    assert r.status_code == 200 and r.json()["cards"][0]["key"] == "heute-2025-12-01"
    assert c.get("/v1/geraet/inbox", headers={"X-PKK-Schluessel": "pkd_falsch"}).status_code == 401
    assert c.post("/v1/intern/pruefen", json={"schluessel": key}).json()["geraet"] == dev
    seq = r.json()["cards"][0]["id"]
    r = c.post("/v1/geraet/interaktion", headers={"X-PKK-Schluessel": key},
               content=json.dumps({"id": "w1", "card": seq, "action": "check", "item": "t1"}))
    assert r.status_code == 200 and r.json()["vorgemerkt"] > seq


def test_kopplung_ueber_pocket_server(make):
    v = make(token="")
    c, _ = role_client(v, SERVER)
    start = c.post("/v1/geraet/kopplung", json={"art": "playdate", "name": "Playdate"}).json()
    assert c.post("/v1/geraet/kopplung/abholen", json={"kopplung": start["kopplung"]}).status_code == 202
    w, h = web_client(v, TAILNET)
    assert w.post("/karten/api/kopplung", json={"code": start["code"]}, headers=h).status_code == 200
    got = c.post("/v1/geraet/kopplung/abholen", json={"kopplung": start["kopplung"]})
    assert got.status_code == 200 and got.json()["schluessel"].startswith("pkd_")


def test_sse_liefert_karten_und_entfernt(make):
    v = make(token="")
    dev, key = v.create_device("admin", "web", "web")
    v.set_matrix("admin", "heute", dev, True)
    a = v.ingest("rolle:concierge", json.dumps(day_card()).encode())["karten"][0]
    v.set_matrix("admin", "heute", dev, False)

    async def collect():
        return [x async for x in stream(v, dev, 0, True, None, tick=0.01)]

    out = "".join(asyncio.run(collect()))
    assert "event: entfernt" in out and str(a["seq"]) in out
    v.set_matrix("admin", "heute", dev, True)
    v.ingest("rolle:concierge", json.dumps(day_card(todos=("t9",))).encode())
    out = "".join(asyncio.run(collect()))
    assert "event: card" in out and "t9" in out
    assert v.streams.get(dev, 0) == 0


def test_sse_endet_bei_sperre(make):
    v = make(token="")
    dev, key = v.create_device("admin", "web", "web")

    async def run():
        chunks = []

        async def consume():
            async for x in stream(v, dev, 0, False, None, tick=0.01):
                chunks.append(x)
        task = asyncio.create_task(consume())
        await asyncio.sleep(0.05)
        v.update_device("admin", dev, zustand="gesperrt")
        await asyncio.wait_for(task, 2)
        return chunks

    assert asyncio.run(run())[0].startswith("retry")


def test_ui_tailnet_darf_alles(make):
    v = make(token="")
    w, h = web_client(v, TAILNET)
    r = w.post("/karten/api/geraete", json={"name": "Neu", "art": "playdate"}, headers=h)
    assert r.status_code == 200 and r.json()["schluessel"].startswith("pkd_")
    dev = r.json()["geraet"]
    assert w.post("/karten/api/matrix", json={"typ": "heute", "geraet": dev, "an": True}, headers=h).status_code == 200
    assert w.post(f"/karten/api/test/{dev}", headers=h).status_code == 200
    proto = w.get("/karten/api/protokoll", headers=TAILNET).json()
    assert proto["kette"] == "unverändert"
    assert any(e["akteur"] == "tailnet:nutzer@example.org" for e in proto["eintraege"])
    r = w.post("/karten/api/browser", json={"name": "Laptop"}, headers=h)
    assert r.status_code == 200 and "__Host-pdc-geraet" in r.headers["set-cookie"]
    assert "HttpOnly" in r.headers["set-cookie"]


def test_ui_oeffentlich_darf_alles(make):
    """Spec 040 (ADR 75): Eigentümer von außen wie im Tailnet; CSRF und Herkunft bleiben."""
    v = make(token="")
    dev, _ = v.create_device("admin", "pd", "playdate")
    v.set_matrix("admin", "heute", dev, False)
    w, h = web_client(v, PUBLIC)
    over = w.get("/karten/api/uebersicht", headers=PUBLIC).json()
    assert over["zone"] == "public" and over["erweitern"] is True
    assert w.post("/karten/api/matrix", json={"typ": "heute", "geraet": dev, "an": True}, headers=h).status_code == 200
    r = w.post("/karten/api/geraete", json={"name": "x", "art": "web"}, headers=h)
    assert r.status_code == 200 and r.json()["schluessel"].startswith("pkd_")
    assert w.post(f"/karten/api/geraete/{dev}", json={"zustand": "gesperrt"}, headers=h).status_code == 200
    assert w.post(f"/karten/api/geraete/{dev}", json={"zustand": "aktiv"}, headers=h).status_code == 200
    assert w.post(f"/karten/api/geraete/{dev}", json={"freigabe": "offen"}, headers=h).status_code == 200
    assert w.post(f"/karten/api/geraete/{dev}", json={"freigabe": "vertraulich"}, headers=h).status_code == 200
    assert w.post(f"/karten/api/test/{dev}", headers=h).status_code == 200
    start = v.pairing_start("playdate", "Playdate")
    r = w.post("/karten/api/kopplung", json={"code": start["code"], "name": "PD"}, headers=h)
    assert r.status_code == 200
    r = w.post("/karten/api/matrix", json={"typ": "antwort", "geraet": dev, "an": False}, headers=h)
    assert r.status_code == 400 and r.json()["error"] == "typ_fest"
    proto = w.get("/karten/api/protokoll", headers=PUBLIC).json()
    assert proto["kette"] == "unverändert"
    assert any(e["akteur"] == "github:eigentuemer" and e["ereignis"] == "matrix" for e in proto["eintraege"])
    bad = {k: val for k, val in h.items() if k != "X-PKK-CSRF"}
    assert w.post("/karten/api/geraete", json={"name": "y", "art": "web"}, headers=bad).status_code == 403


def test_ui_oeffentlich_mit_h1_nur_mindernd(make):
    """Spec 040: mit Härtung H1 von außen nur ansehen und mindern (wie der Broker, Spec 034)."""
    v = make(token="", hardening=True)
    dev, _ = v.create_device("admin", "pd", "playdate")
    v.set_matrix("admin", "heute", dev, False)
    w, h = web_client(v, PUBLIC)
    assert w.get("/karten/api/uebersicht", headers=PUBLIC).json()["erweitern"] is False
    r = w.post("/karten/api/matrix", json={"typ": "heute", "geraet": dev, "an": True}, headers=h)
    assert r.status_code == 403 and r.json()["error"] == "tailnet_only"
    assert w.post("/karten/api/geraete", json={"name": "x", "art": "web"}, headers=h).status_code == 403
    assert w.post("/karten/api/matrix", json={"typ": "heute", "geraet": dev, "an": False}, headers=h).status_code == 200
    assert w.post(f"/karten/api/geraete/{dev}", json={"zustand": "gesperrt"}, headers=h).status_code == 200
    assert w.post(f"/karten/api/geraete/{dev}", json={"zustand": "aktiv"}, headers=h).status_code == 403
    assert w.post(f"/karten/api/geraete/{dev}", json={"freigabe": "offen"}, headers=h).status_code == 200
    assert w.post(f"/karten/api/geraete/{dev}", json={"freigabe": "vertraulich"}, headers=h).status_code == 403
    t, th = web_client(v, TAILNET)
    assert t.get("/karten/api/uebersicht", headers=TAILNET).json()["erweitern"] is True
    assert t.post("/karten/api/matrix", json={"typ": "heute", "geraet": dev, "an": True}, headers=th).status_code == 200


def test_ui_csrf_und_zone(make):
    v = make(token="")
    w, h = web_client(v, TAILNET)
    bad = {k: val for k, val in h.items() if k != "X-PKK-CSRF"}
    assert w.post("/karten/api/geraete", json={"name": "x", "art": "web"}, headers=bad).status_code == 403
    cross = {**h, "Origin": "https://fremd.example.invalid"}
    assert w.post("/karten/api/geraete", json={"name": "x", "art": "web"}, headers=cross).status_code == 403
    assert w.get("/karten/api/uebersicht").status_code == 404
    assert w.get("/karten/api/uebersicht", headers={"X-PDC-Zone": "tailnet"}).status_code == 404
    page = w.get("/karten/", headers=TAILNET)
    assert page.status_code == 200 and page.headers["x-frame-options"] == "DENY"


def test_ui_r1_qr_lokal(make):
    """Spec 035: QR-Bibliothek und R1-Teil kommen vom Kartenverteiler selbst, unter derselben CSP."""
    v = make(token="")
    w, _h = web_client(v, TAILNET)
    page = w.get("/karten/", headers=TAILNET).text
    assert '<script src="qrcode.js">' in page and '<script src="r1qr.js">' in page
    for name in ("qrcode.js", "r1qr.js"):
        r = w.get(f"/karten/{name}", headers=TAILNET)
        assert r.status_code == 200 and "javascript" in r.headers["content-type"]
        assert r.headers["content-security-policy"].startswith("default-src 'self'")
    assert w.get("/karten/vendor/README.md", headers=TAILNET).status_code == 404


def test_vorschau_und_verlauf(make):
    v = make(token="")
    dev, _ = v.create_device("admin", "pd", "playdate")
    v.set_matrix("admin", "heute", dev, True)
    a = v.ingest("rolle:concierge", json.dumps(day_card()).encode())["karten"][0]
    w, _h = web_client(v, TAILNET)
    hist = w.get(f"/karten/api/verlauf/{dev}", headers=TAILNET).json()
    assert hist["eintraege"][0]["typ"] == "heute" and hist["eintraege"][0]["ergebnis"] == "zugestellt"
    assert w.get(f"/karten/api/fassung/{a['seq']}", headers=TAILNET).json()["key"] == "heute-2025-12-01"
    r = w.get(f"/karten/api/vorschau/{a['seq']}", headers=TAILNET)
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"


def test_inbox_prueft_bei_jedem_abruf(make):
    """Spec 039 (FR-001): jeder Abruf von /v1/geraet/inbox prüft die Tageskarte (nicht nur offline → online)."""
    clock = Clock()
    v = make(token="", clock=clock)
    dev, key = v.create_device("admin", "pd", "playdate")
    v.set_matrix("admin", "heute", dev, True)
    c, _ = role_client(v, SERVER)
    calls = []
    orig = v.check
    v.check = lambda *a, **kw: calls.append(a) or orig(*a, **kw)
    for _ in range(3):
        assert c.get("/v1/geraet/inbox", headers={"X-PKK-Schluessel": key}).status_code == 200
        clock.tick(10)
    assert len(calls) == 3
    assert len(v.runner.inbox()) == 1           # fehlende Tageskarte: ein Auftrag


def test_sse_prueft_beim_verbinden_und_hoechstens_alle_5_min(make):
    """Spec 039: Prüfung beim Verbinden und in der Lebenszeichen-Runde höchstens alle 300 s."""
    clock = Clock()
    v = make(token="", clock=clock)
    dev, _ = v.create_device("admin", "web", "web")
    calls = []
    v.check = lambda dev_id, *a, **kw: calls.append(clock())

    async def run():
        n = 0
        async for x in stream(v, dev, 0, False, None, tick=0.005, ping=0.02):
            if x.startswith(": ping"):
                clock.tick(100)              # je Lebenszeichen-Runde 100 s
                n += 1
                if n >= 12:
                    break

    asyncio.run(run())
    assert len(calls) == 4                   # beim Verbinden, dann nach 300, 600, 900 s (1200 erst nach Runde 12)
    assert all(b - a >= 300 for a, b in zip(calls, calls[1:]))
