"""PicPak-Adapter: Schatten, Upload über die Broker-Attrappe, 60-s-Regel, Sammelzeit, Zeitplan mit Rotation."""
import datetime as dt
import json

from conftest import Clock, day_card

from pocket_karten.picpak_adapter import FrameAdapter


def setup(make, mode="schatten", profile=None, clock=None):
    clock = clock or Clock()
    v = make(token="", picpak=mode, clock=clock)
    dev, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    for t in ("heute", "abend"):
        v.set_matrix("admin", t, dev, True)
    v.update_device("admin", dev, aktualisierung=profile or {"art": "live"})
    return v, dev, FrameAdapter(v), clock


def today(v):
    return v.frame_day().isoformat()


def uploads(v):
    return [c for c in v.runner.calls if c[:2] == ["pocket-secret", "http"]]


def test_schatten_rendert_ohne_upload(make):
    v, dev, fa, clock = setup(make)
    a = v.ingest("rolle:concierge", json.dumps(day_card(today(v))).encode())["karten"][0]
    clock.tick(6)
    fa.step()
    row = v.store.one("SELECT bild, grund FROM zustellungen WHERE seq=? AND geraet=?", (a["seq"], dev))
    assert row["grund"] == "schatten" and row["bild"]
    assert v.store.one("SELECT png FROM bilder WHERE sha=?", (row["bild"],))["png"][:4] == b"\x89PNG"
    assert uploads(v) == []


def test_upload_sammelzeit_60s_hash_und_aufwachen(make):
    v, dev, fa, clock = setup(make, "upload")
    eta = clock() + 900
    v.runner.answers["http"] = (0, "HTTP 200\n", json.dumps({"next_poll_eta": eta}).encode())
    v.ingest("rolle:concierge", json.dumps(day_card(today(v))).encode())
    fa.step()
    assert uploads(v) == []                       # Sammelzeit 5 s
    clock.tick(6)
    fa.step()
    assert len(uploads(v)) == 1 and "dither=none" in uploads(v)[0][4]
    assert v.device(dev)["naechstes_wecken"] == eta and v.online(v.device(dev))
    v.ingest("rolle:concierge", json.dumps(day_card(today(v), todos=("t1",))).encode())
    clock.tick(10)
    fa.step()
    assert len(uploads(v)) == 1                   # höchstens einmal je 60 s
    clock.tick(60)
    fa.step()
    assert len(uploads(v)) == 2
    v.ingest("rolle:concierge", json.dumps(day_card(today(v), todos=("t1",)) | {"topic": "heute"}).encode())
    clock.tick(70)
    fa.step()
    assert len(uploads(v)) == 2                   # gleiches Bild: kein Upload


def test_abhaken_zieht_rahmen_nach(make):
    v, dev, fa, clock = setup(make, "upload")
    v.runner.answers["http"] = (0, "HTTP 200\n", b"{}")
    pd, key = v.create_device("admin", "pd", "playdate")
    v.set_matrix("admin", "heute", pd, True)
    a = v.ingest("rolle:concierge", json.dumps(day_card(today(v))).encode())["karten"][0]
    clock.tick(6)
    fa.step()
    v.interaction(v.device_by_key(key), {"id": "c1", "card": a["seq"], "action": "check", "item": "t1"})
    clock.tick(61)
    fa.step()
    assert len(uploads(v)) == 2


def test_keine_freigabe_einmal_anfragen_und_melden(make):
    v, dev, fa, clock = setup(make, "upload")
    v.runner.answers["http"] = (77, "pocket-secret: no_grant: keine Freigabe\n", b"")
    v.ingest("rolle:concierge", json.dumps(day_card(today(v))).encode())
    for _ in range(3):
        clock.tick(3600)
        fa.step()
    requests = [c for c in v.runner.calls if c[:2] == ["pocket-secret", "request"]]
    assert len(requests) == 1
    assert len(v.runner.inbox()) == 1


def test_zeitplan_mit_rotation(make):
    clock = Clock(dt.datetime(2025, 12, 1, 11, 0, tzinfo=dt.timezone.utc).timestamp())   # 12:00 Ortszeit
    profile = {"art": "zeitplan", "zeiten": ["12:30", "18:00"], "rotation": ["heute", "abend"],
               "sofort_bei_abhaken": False}
    v, dev, fa, clock = setup(make, "upload", profile, clock)
    v.runner.answers["http"] = (0, "HTTP 200\n", b"{}")
    day = today(v)
    v.ingest("rolle:concierge", json.dumps(day_card(day)).encode())
    v.ingest("rolle:concierge", json.dumps({"layout": "day-summary", "day": {"date": day, "done": [
        {"id": "d1", "s": "fertig"}]}}).encode())
    clock.tick(6)
    fa.step()
    assert len(uploads(v)) == 1                   # erster Start: eine Karte zeigen
    v.ingest("rolle:concierge", json.dumps(day_card(day, todos=("t5",))).encode())
    clock.tick(120)
    fa.step()
    assert len(uploads(v)) == 1                   # zwischen den Zeiten nichts
    clock.t = dt.datetime(2025, 12, 1, 11, 31, tzinfo=dt.timezone.utc).timestamp()
    fa.step()
    assert len(uploads(v)) == 2                   # 12:30: nächste Karte der Rotation
