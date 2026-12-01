"""Spec 039 (SC-003): Bild-Abruf des Bilderrahmens nach contracts/picpak-pull.md, Seite Kartenverteiler.

200 mit PNG und ETag ohne Stempel, 304 bei passendem If-None-Match, 204 ohne Karte, 401 ohne gültigen
PicPak-Schlüssel, Abschluss per X-Next-Poll-Eta, Abruf-Schlüssel nur für picpak und nur für das Bild.
429 kommt aus der Frontdoor (host/tests/test_frontdoor_generator.py)."""
import datetime as dt
import io
import json
from zoneinfo import ZoneInfo

from conftest import SERVER, Clock
from fastapi.testclient import TestClient

from pocket_karten.app import create_role_app, create_web_app
from pocket_karten.config import Config
from pocket_karten.picpak_adapter import FrameAdapter

TZ = ZoneInfo("Europe/Berlin")
PATH = "/v1/geraet/picpak/bild"
TAILNET = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": "nutzer@example.org"}
PUBLIC = {"X-PDC-Zone": "public"}


def local(h, m=0, day=1):
    return dt.datetime(2025, 12, day, h, m, tzinfo=TZ).timestamp()


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def setup(make, at, mode="schatten"):
    clock = Clock(at)
    v = make(token="", clock=clock, picpak=mode)
    dev, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    key = v.issue_pull_key("admin", dev)
    frames = FrameAdapter(v)
    box = {"who": SERVER}
    c = TestClient(create_role_app(v, identify=lambda _r: box["who"], frames=frames))
    return v, dev, key, c, clock, box


def deliver(v, layout="day", events=("09:30", "15:00")):
    day = {"date": v.frame_day().isoformat()}
    if layout == "day":
        day["events"] = [{"s": f"Termin {t}", "time": t} for t in events]
    else:
        day["done"] = [{"s": "fertig"}]
    return v.ingest("rolle:concierge", json.dumps({"layout": layout, "day": day}).encode())["karten"][0]


def get(c, key, **headers):
    h = {"X-PKK-Schluessel": key} if key else {}
    h.update({k.replace("_", "-"): val for k, val in headers.items()})
    return c.get(PATH, headers=h)


def test_401_ohne_gueltigen_picpak_schluessel(make):
    v, dev, key, c, clock, box = setup(make, local(8, 0))
    web, web_key = v.create_device("admin", "Web", "web")
    for k in (None, "pkd_falsch", web_key):
        r = get(c, k)
        assert r.status_code == 401 and r.json() == {"error": "unauthorized"}
        assert r.headers["www-authenticate"] == "Bearer"
    v.update_device("admin", dev, zustand="gesperrt")
    assert get(c, key).status_code == 401
    box["who"] = "rolle:concierge"
    assert get(c, key).status_code == 403            # nur pocket-server


def test_204_ohne_karte_und_auftrag(make):
    v, dev, key, c, clock, _ = setup(make, local(6, 10))
    r = get(c, key)
    assert r.status_code == 204 and not r.content
    assert len(v.runner.inbox()) == 1 and "heute-2025-12-01" in v.runner.inbox()[0][-1]
    clock.tick(3600)
    get(c, key)
    assert len(v.runner.inbox()) == 1                 # je Anlass einmal


def test_200_304_etag_ohne_stempel(make):
    from PIL import Image
    v, dev, key, c, clock, _ = setup(make, local(8, 0))
    deliver(v)
    r = get(c, key, X_Next_Poll_Eta=iso(local(9, 0)))
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "no-store" and r.headers["x-pkk-ansicht"] == "mittag"
    etag = r.headers["etag"]
    assert etag.startswith('"') and len(etag) == 66
    assert Image.open(io.BytesIO(r.content)).size == (400, 300)
    # Präsenz aus der Weckzeit
    assert v.device(dev)["naechstes_wecken"] == local(9, 0)
    # innerhalb von 30 s dieselbe Antwort, mit passendem ETag 304
    clock.tick(10)
    again = get(c, key, If_None_Match=etag)
    assert again.status_code == 304 and again.headers["etag"] == etag and not again.content
    # eine Stunde später: neuer Stempel, gleicher Inhalt → gleiches ETag → 304
    clock.tick(1800)
    assert get(c, key, If_None_Match=etag).status_code == 304
    # ohne If-None-Match wieder 200 mit Bild
    assert get(c, key).status_code == 200
    # neuer Inhalt → neues ETag
    clock.tick(40)
    deliver(v, events=("16:00",))
    r = get(c, key, If_None_Match=etag)
    assert r.status_code == 200 and r.headers["etag"] != etag
    state = v.pull_state(dev)
    assert state["status"] == 200 and state["ergebnis"] == "abgeholt" and state["etag"] == r.headers["etag"][1:13]


def test_hoechstens_ein_rendern_je_30_s(make, monkeypatch):
    v, dev, key, c, clock, _ = setup(make, local(8, 0))
    deliver(v)
    frames = FrameAdapter(v)
    c = TestClient(create_role_app(v, identify=lambda _r: SERVER, frames=frames))
    calls = []
    orig = frames.stamped
    monkeypatch.setattr(frames, "stamped", lambda *a: calls.append(1) or orig(*a))
    for _ in range(5):
        assert get(c, key).status_code == 200
        clock.tick(5)
    assert len(calls) == 1
    clock.tick(10)
    get(c, key)
    assert len(calls) == 2


def test_abschluss_per_weckzeit(make):
    v, dev, key, c, clock, _ = setup(make, local(18, 35))
    deliver(v)
    deliver(v, "day-summary")
    # 18:35, nächste Weckzeit 19:35: noch kein Abschluss
    r = get(c, key, X_Next_Poll_Eta=iso(local(19, 35)))
    assert r.headers["x-pkk-ansicht"] == "mittag"
    # 18:35, nächste Weckzeit morgen früh (Rahmen schläft danach): Abschluss mit Abendkarte
    clock.tick(31)
    r = get(c, key, X_Next_Poll_Eta=iso(local(5, 35, day=2)))
    assert r.headers["x-pkk-ansicht"] == "abend"
    assert v.store.one("SELECT k.schluessel FROM karten k WHERE k.aktuell=?", (v.pull_state(dev)["seq"],))[
        "schluessel"].startswith("abend-")
    # 12:35 pausiert bis morgen: keine Abendkarte am Mittag
    v2, dev2, key2, c2, clock2, _ = setup(make, local(12, 35))
    deliver(v2)
    deliver(v2, "day-summary")
    assert get(c2, key2, X_Next_Poll_Eta=iso(local(5, 35, day=2))).headers["x-pkk-ansicht"] == "mittag"
    # ab der letzten Profilzeit (19:00) immer Abschluss, auch ohne Weckzeit
    clock2.t = local(19, 5)
    assert get(c2, key2).headers["x-pkk-ansicht"] == "abend"
    # morgens: erste Zeit des Profils
    clock2.t = local(5, 40, day=2)
    v2.ingest("rolle:concierge", json.dumps({"layout": "day", "day": {"date": "2025-12-02"}}).encode())
    assert get(c2, key2).headers["x-pkk-ansicht"] == "morgen"


def test_abruf_schluessel_nur_fuer_das_bild(make):
    v, dev, key, c, clock, _ = setup(make, local(8, 0))
    for method, path in (("GET", "/v1/geraet/inbox"), ("GET", "/v1/geraet/events?once=1"),
                         ("POST", "/v1/geraet/interaktion")):
        r = c.request(method, path, headers={"X-PKK-Schluessel": key}, content=b"{}")
        assert r.status_code == 403, path
    assert c.post("/v1/intern/pruefen", json={"schluessel": key}).status_code == 403
    # neu ausstellen ersetzt den alten Schlüssel sofort
    new = v.issue_pull_key("admin", dev)
    assert get(c, key).status_code == 401 and get(c, new).status_code in (200, 204)
    view = next(d for d in v.overview()["geraete"] if d["id"] == dev)
    assert view["abruf_schluessel"] and not view["gemeinsames_token"] and view["letzter_abruf"]["ts"]
    events = [e["ereignis"] for e in v.protocol()["eintraege"]]
    assert events.count("abruf-schluessel") == 2
    assert key not in json.dumps(v.protocol())


def test_web_api_abruf_schluessel(make):
    v, dev, key, c, clock, _ = setup(make, local(8, 0))
    web, _ = v.create_device("admin", "Web", "web")

    def client(headers):
        w = TestClient(create_web_app(v), base_url="https://testserver")
        w.get("/karten/api/uebersicht", headers=headers)
        return w, {**headers, "X-PKK-CSRF": w.cookies.get("__Host-pkk"), "Origin": "https://testserver"}

    w, h = client(TAILNET)
    r = w.post(f"/karten/api/geraete/{dev}/abrufschluessel", headers=h)
    assert r.status_code == 200 and r.json()["schluessel"].startswith(f"pkd_{dev}_")
    assert get(c, r.json()["schluessel"]).status_code in (200, 204)
    assert w.post(f"/karten/api/geraete/{web}/abrufschluessel", headers=h).status_code == 400
    assert w.post("/karten/api/geraete/gunbekannt/abrufschluessel", headers=h).status_code == 404
    assert w.post(f"/karten/api/geraete/{dev}/abrufschluessel", headers=TAILNET).status_code == 403   # CSRF
    p, ph = client(PUBLIC)
    assert p.post(f"/karten/api/geraete/{dev}/abrufschluessel", headers=ph).status_code == 200    # Spec 040: auch von außen
    v.cfg.hardening = True
    p, ph = client(PUBLIC)
    assert p.post(f"/karten/api/geraete/{dev}/abrufschluessel", headers=ph).status_code == 403    # mit H1 nur im Tailnet


def test_modus_pull_laedt_nie_hoch(make):
    v, dev, key, c, clock, _ = setup(make, local(8, 0), mode="pull")
    v.runner.answers["http"] = (0, "HTTP 200\n", b"{}")
    deliver(v)
    frames = FrameAdapter(v)
    for _ in range(3):
        clock.tick(3600)
        frames.step()
    assert [x for x in v.runner.calls if x[:2] == ["pocket-secret", "http"]] == []
    assert get(c, key).status_code == 200
    assert Config.from_env({"HOME": "/tmp", "POCKET_CONCIERGE_KARTEN_PICPAK": "pull"}).picpak_mode == "pull"
    assert Config.from_env({"HOME": "/tmp", "POCKET_CONCIERGE_KARTEN_PICPAK": "quatsch"}).picpak_mode == "schatten"


def test_status_letzter_abruf_und_warnung(make):
    """A012: pocket-status zeigt den letzten Abruf je Rahmen, warnt nach 3 h ohne Abruf nur im Tagesfenster."""
    from pocket_karten.cli import pull_line
    v, dev, key, c, clock, _ = setup(make, local(8, 0))
    deliver(v)

    def line(at, mode="schatten"):
        d = next(x for x in v.overview()["geraete"] if x["id"] == dev)
        return pull_line(v, d, mode, at)

    assert line(local(8, 0)) == "noch kein Abruf"
    assert "WARNUNG" in line(local(8, 31))                 # 3 h nach 05:30 ohne Abruf
    get(c, key)
    assert line(local(8, 1)).startswith("letzter Abruf") and "200" in line(local(8, 1))
    assert "WARNUNG" not in line(local(11, 0))
    assert "WARNUNG" in line(local(11, 1))
    assert "WARNUNG" not in line(local(21, 0))             # nach der letzten Zeit (19:00): Nachtruhe
    assert "WARNUNG" not in line(local(5, 0, day=2))
    # ohne Abruf-Schlüssel nichts, außer im Modus pull
    v2, dev2, _, _, _, _ = setup(make, local(8, 0))
    v2.store.x("UPDATE geraete SET schluessel_hash='' WHERE id=?", (dev2,))
    d2 = next(x for x in v2.overview()["geraete"] if x["id"] == dev2)
    assert pull_line(v2, d2, "schatten") == "" and "kein Abruf-Schlüssel" in pull_line(v2, d2, "pull")
