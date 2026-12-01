"""Spec 039 (contracts/picpak-pull.md): Bild-Abruf des Bilderrahmens über pocket-server (/geraet/v1/picpak/bild).

Von außen nur mit PDC_PUBLIC_DEVICES=1 (sonst 404), Nachweis nur Authorization: Bearer pkd_… eines PicPak-Geräts,
Antwort des Kartenverteilers unverändert durchgereicht, ohne Kartenverteiler 503."""
import datetime as dt
import json
import subprocess

from conftest import TOKEN, public_client, tailnet_client
from test_karten_weiche import karten  # noqa: F401  (Fixture)

PATH = "/geraet/v1/picpak/bild"


def quiet(v):
    """Keine Aufträge an einen echten Concierge: pocket-inbox nur als Attrappe."""
    v.run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, b"", b"")


def frame(v):
    quiet(v)
    dev, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    return dev, v.issue_pull_key("admin", dev)


def today_card(v):
    return v.ingest("rolle:concierge", json.dumps({"layout": "day", "day": {
        "date": v.frame_day().isoformat(), "todos": [{"id": "t1", "s": "Punkt"}]}}).encode())["karten"][0]


def test_oeffentlich_standard_aus(server, karten):  # noqa: F811
    v, sock = karten
    main, _ = server(PDC_KARTEN_SOCKET=sock)
    _, key = frame(v)
    assert public_client(main).get(PATH, headers={"Authorization": f"Bearer {key}"}).status_code == 404


def test_vertrag_von_aussen(server, karten):  # noqa: F811
    v, sock = karten
    main, _ = server(PDC_KARTEN_SOCKET=sock, PDC_PUBLIC_DEVICES="1")
    p = public_client(main)
    dev, key = frame(v)
    _, web_key = v.create_device("admin", "Web", "web")
    for auth in (None, f"Bearer {TOKEN}", "Bearer pkd_falsch_abcdefgh", f"Bearer {web_key}", key):
        r = p.get(PATH, headers={"Authorization": auth} if auth else {})
        assert r.status_code == 401, auth
        assert r.headers["www-authenticate"] == "Bearer" and r.json() == {"error": "unauthorized"}
    # der Schlüssel steht nie in der URL: Query-Parameter zählen nicht
    assert p.get(f"{PATH}?key={key}").status_code == 401
    h = {"Authorization": f"Bearer {key}"}
    assert p.get(PATH, headers=h).status_code == 204                    # noch keine Karte
    today_card(v)
    eta = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).replace(microsecond=0)
    r = p.get(PATH, headers={**h, "X-Next-Poll-Eta": eta.strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "User-Agent": "PicPakFeeder/test"})
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    assert r.headers["content-type"] == "image/png" and r.headers["cache-control"] == "no-store"
    assert r.headers["x-pkk-ansicht"] in ("morgen", "mittag", "abend")
    etag = r.headers["etag"]
    assert v.device(dev)["naechstes_wecken"] == eta.timestamp()
    r = p.get(PATH, headers={**h, "If-None-Match": etag})
    assert r.status_code == 304 and r.headers["etag"] == etag and not r.content
    # nur GET; der PicPak-Schlüssel öffnet keine andere Geräte-API
    assert p.post(PATH, headers=h, content=b"").status_code in (404, 405)
    assert p.get("/inbox?since=0", headers={"X-Token": key}).status_code == 401
    assert p.put("/rec/rahmen1/chunk/0", headers={"X-Token": key}, content=b"\0\0").status_code == 401
    # gesperrt: sofort 401
    v.update_device("admin", dev, zustand="gesperrt")
    assert p.get(PATH, headers=h).status_code == 401


def test_tailnet_und_ohne_kartenverteiler(server, karten):  # noqa: F811
    v, sock = karten
    main, _ = server(PDC_KARTEN_SOCKET=sock)
    _, key = frame(v)
    assert tailnet_client(main).get(PATH, headers={"Authorization": f"Bearer {key}"}).status_code == 204
    main2, _ = server(PDC_KARTEN_SOCKET="/nonexistent/pkk.sock", PDC_PUBLIC_DEVICES="1")
    assert public_client(main2).get(PATH, headers={"Authorization": f"Bearer {key}"}).status_code == 503
