"""Spec 054 (contracts/datenpakete.md): Datenpakete für gekoppelte Geräte über /geraet/v1/paket/{name}/{pfad}.

Nachweis nur ``X-Token: pkd_…`` (Kartenverteiler), Art aus PDC_PAKETE_ARTEN (Standard app), nur reguläre Dateien
im Paketverzeichnis, starker ETag mit 304, ohne PDC_PAKETE aus (404)."""
import os
import subprocess

import pytest
from conftest import TOKEN, public_client, tailnet_client
from test_karten_weiche import karten  # noqa: F401  (Fixture)

import pakete

URL = "/geraet/v1/paket/welt"


def quiet(v):
    v.run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, b"", b"")


@pytest.fixture
def paket(tmp_path):
    base = tmp_path / "pakete" / "welt"
    (base / "texte").mkdir(parents=True)
    (base / "karte.json").write_text('{"w": 3}')
    (base / "texte" / "a.txt").write_text("Hallo")
    (base / ".geheim.txt").write_text("versteckt")
    (base / "bild.png").write_bytes(b"\x89PNG....")
    (base / "skript.sh").write_text("echo")
    (base / "gross.bin").write_bytes(b"\0" * (pakete.MAX_BYTES + 1))
    outside = tmp_path / "draussen.txt"
    outside.write_text("fremd")
    (base / "link-raus.txt").symlink_to(outside)
    (base / "texte" / "link-rein.txt").symlink_to(base / "texte" / "a.txt")
    (base / "ordner-raus").symlink_to(tmp_path)
    (base / "link-versteckt.txt").symlink_to(base / ".geheim.txt")
    return base


def device(v, art="app"):
    quiet(v)
    return v.create_device("admin", f"Gerät {art}", art)


def env(sock, base, **extra):
    return {"PDC_KARTEN_SOCKET": sock, "PDC_PAKETE": f"welt={base};kaputt=relativ/pfad", **extra}


def test_aus_ohne_konfiguration(server, karten, paket):  # noqa: F811
    v, sock = karten
    main, _ = server(PDC_KARTEN_SOCKET=sock)
    _, key = device(v)
    r = tailnet_client(main).get(f"{URL}/karte.json", headers={"X-Token": key})
    assert r.status_code == 404
    main, _ = server(PDC_KARTEN_SOCKET=sock, PDC_PAKETE="", PDC_PUBLIC_DEVICES="1")
    assert public_client(main).get(f"{URL}/karte.json", headers={"X-Token": key}).status_code == 404


def test_abruf_mit_etag_und_304(server, karten, paket):  # noqa: F811
    v, sock = karten
    main, _ = server(**env(sock, paket))
    _, key = device(v)
    c = tailnet_client(main)
    h = {"X-Token": key}
    r = c.get(f"{URL}/karte.json", headers=h)
    assert r.status_code == 200 and r.json() == {"w": 3}
    assert r.headers["content-type"] == "application/json"
    assert r.headers["cache-control"] == "no-cache"
    etag = r.headers["etag"]
    assert etag.startswith('"') and not etag.startswith("W/")
    r = c.get(f"{URL}/karte.json", headers={**h, "If-None-Match": etag})
    assert r.status_code == 304 and not r.content and r.headers["etag"] == etag
    assert c.get(f"{URL}/karte.json", headers={**h, "If-None-Match": f'"alt", W/{etag}'}).status_code == 304
    # geänderter Inhalt: neuer ETag, wieder 200
    (paket / "karte.json").write_text('{"w": 4, "neu": true}')
    r = c.get(f"{URL}/karte.json", headers={**h, "If-None-Match": etag})
    assert r.status_code == 200 and r.json()["w"] == 4 and r.headers["etag"] != etag
    # Unterordner, Text, PNG; HEAD ohne Körper mit Länge
    r = c.get(f"{URL}/texte/a.txt", headers=h)
    assert r.status_code == 200 and r.text == "Hallo" and r.headers["content-type"].startswith("text/plain")
    assert c.get(f"{URL}/bild.png", headers=h).headers["content-type"] == "image/png"
    r = c.head(f"{URL}/texte/a.txt", headers=h)
    assert r.status_code == 200 and not r.content and r.headers["content-length"] == "5"
    assert r.headers["etag"]
    # Link innerhalb des Pakets ist erlaubt
    assert c.get(f"{URL}/texte/link-rein.txt", headers=h).text == "Hallo"


def test_kopplung_als_app_und_abruf(server, karten, paket):  # noqa: F811
    """Ganzer Weg von außen: Kopplung mit Art app per Gerätecode, Bestätigung durch den Eigentümer, Schlüssel
    abholen, Datei holen; die Inbox des Geräts bleibt leer."""
    v, sock = karten
    quiet(v)
    main, _ = server(**env(sock, paket, PDC_PUBLIC_DEVICES="1"))
    p = public_client(main)
    p.headers.pop("X-Token", None)
    start = p.post("/geraet/v1/kopplung", json={"art": "app", "name": "Weitere App"}).json()
    dev = v.pairing_confirm("tailnet:test", start["code"])
    assert v.device(dev)["art"] == "app"
    got = p.post("/geraet/v1/kopplung/abholen", json={"kopplung": start["kopplung"]})
    key = got.json()["schluessel"]
    assert p.get(f"{URL}/texte/a.txt", headers={"X-Token": key}).text == "Hallo"
    assert p.get("/inbox?since=0", headers={"X-Token": key}).json()["cards"] == []


def test_von_aussen_nur_mit_schalter(server, karten, paket):  # noqa: F811
    v, sock = karten
    _, key = device(v)
    main, _ = server(**env(sock, paket))
    assert public_client(main).get(f"{URL}/karte.json", headers={"X-Token": key}).status_code == 404
    main, _ = server(**env(sock, paket, PDC_PUBLIC_DEVICES="1"))
    p = public_client(main)
    assert p.get(f"{URL}/karte.json", headers={"X-Token": key}).status_code == 200
    assert p.post(f"{URL}/karte.json", headers={"X-Token": key}).status_code in (404, 405)


@pytest.mark.parametrize("pfad", [
    "../draussen.txt", "texte/../../draussen.txt", "%2e%2e/draussen.txt", "texte/%2e%2e/%2e%2e/draussen.txt",
    "link-raus.txt", "ordner-raus/draussen.txt", ".geheim.txt", "link-versteckt.txt", "texte//a.txt",
    "%2e/karte.json", "texte%2F%2E%2E%2F%2E%2E%2Fdraussen.txt", "skript.sh", "gross.bin", "fehlt.json", "texte", "texte/", "%2Fetc%2Fhostname",
])
def test_pfade_ausserhalb_und_ungueltig(server, karten, paket, pfad):  # noqa: F811
    v, sock = karten
    main, _ = server(**env(sock, paket))
    _, key = device(v)
    r = tailnet_client(main).get(f"{URL}/{pfad}", headers={"X-Token": key})
    assert r.status_code == 404, pfad
    assert "fremd" not in r.text and "versteckt" not in r.text


def test_unbekanntes_paket(server, karten, paket):  # noqa: F811
    v, sock = karten
    main, _ = server(**env(sock, paket))
    _, key = device(v)
    c = tailnet_client(main)
    for url in ("/geraet/v1/paket/andere/karte.json", "/geraet/v1/paket/kaputt/karte.json"):
        assert c.get(url, headers={"X-Token": key}).status_code == 404


def test_schluessel_fehlt_oder_falsch(server, karten, paket):  # noqa: F811
    v, sock = karten
    main, _ = server(**env(sock, paket, PDC_PUBLIC_DEVICES="1"))
    _, key = device(v)
    for c in (tailnet_client(main), public_client(main)):
        for h in ({}, {"X-Token": TOKEN}, {"X-Token": "pkd_falsch_abcdefgh"}, {"Authorization": f"Bearer {key}"}):
            r = c.get(f"{URL}/karte.json", headers=h)
            assert r.status_code == 401, h
            assert r.json() == {"error": "unauthorized"}
        # unbekanntes Paket verrät sich ohne Schlüssel nicht
        assert c.get("/geraet/v1/paket/andere/x.json").status_code == 401
    # gesperrtes Gerät
    dev, key2 = device(v)
    v.update_device("admin", dev, zustand="gesperrt")
    assert tailnet_client(main).get(f"{URL}/karte.json", headers={"X-Token": key2}).status_code == 401


def test_art_nicht_erlaubt(server, karten, paket):  # noqa: F811
    v, sock = karten
    main, _ = server(**env(sock, paket))
    _, pd_key = device(v, "playdate")
    c = tailnet_client(main)
    r = c.get(f"{URL}/karte.json", headers={"X-Token": pd_key})
    assert r.status_code == 403 and r.json() == {"error": "forbidden"}
    assert c.get("/geraet/v1/paket/andere/x.json", headers={"X-Token": pd_key}).status_code == 403
    # PicPak-Abruf-Schlüssel gilt nie (Kartenverteiler lehnt ihn für die Geräte-API ab)
    frame, _ = v.create_device("admin", "Rahmen", "picpak", zugang="rahmen-beispiel", freigabe="offen")
    pull = v.issue_pull_key("admin", frame)
    assert c.get(f"{URL}/karte.json", headers={"X-Token": pull}).status_code == 401
    # eigene Liste der Arten: dann darf der Playdate, die App nicht mehr
    main, _ = server(**env(sock, paket, PDC_PAKETE_ARTEN="playdate, r1"))
    _, app_key = device(v)
    c = tailnet_client(main)
    assert c.get(f"{URL}/karte.json", headers={"X-Token": pd_key}).status_code == 200
    assert c.get(f"{URL}/karte.json", headers={"X-Token": app_key}).status_code == 403


def test_konfiguration_lesen(tmp_path):
    got = pakete.parse_packages("welt=/srv/a; texte-2 = /srv/b ;Gross=/x;rel=x/y;leer=;=/z;welt=/srv/c;" + "a" * 33
                                + "=/q")
    assert {k: str(p) for k, p in got.items()} == {"welt": "/srv/a", "texte-2": "/srv/b"}
    assert pakete.parse_arts(None) == frozenset({"app"})
    assert pakete.parse_arts(" ") == frozenset({"app"})
    assert pakete.parse_arts("app,playdate r1") == frozenset({"app", "playdate", "r1"})
    assert pakete.etag_matches("*", '"x"') and not pakete.etag_matches("", '"x"')
    # ohne Normalisierung durch einen Client: der Pfad selbst wird geprüft
    for bad in ("..", "../a.txt", "a/../b.txt", "/etc/passwd", ".a", "a/.b/c.txt", "a//b", "a\\b", "a\x00b", ""):
        assert pakete.safe_relative(bad) is None, bad
    assert pakete.safe_relative("texte/a.txt") == ["texte", "a.txt"]


def test_symlink_auf_paketverzeichnis(tmp_path):
    """Das Paketverzeichnis selbst darf ein Link sein (z. B. auf den aktuellen Stand eines Builds)."""
    real = tmp_path / "build-1"
    real.mkdir()
    (real / "a.txt").write_text("x")
    link = tmp_path / "aktuell"
    link.symlink_to(real)
    p = pakete.Packages({"welt": link}, frozenset({"app"}))
    found = p.find("welt", "a.txt")
    assert found and p.load(found)[1] == b"x"
    os.chmod(real / "a.txt", 0)
    if os.geteuid() != 0:
        assert p.load(p.find("welt", "a.txt")) is None


def test_teilabruf_range_206(server, karten, paket):  # noqa: F811
    """Spec 055: Range bytes=a-b → 206 mit Content-Range; Stücke ergeben die Datei; 304 geht vor; 416; If-Range."""
    v, sock = karten
    body = bytes(range(256)) * 50                      # 12 800 Bytes
    (paket / "gross.json").write_bytes(body)
    main, _ = server(**env(sock, paket))
    _, key = device(v)
    c = tailnet_client(main)
    h = {"X-Token": key}
    full = c.get(f"{URL}/gross.json", headers=h)
    assert full.status_code == 200 and full.headers["accept-ranges"] == "bytes"
    etag = full.headers["etag"]
    parts, start = [], 0
    while start < len(body):
        r = c.get(f"{URL}/gross.json", headers={**h, "Range": f"bytes={start}-{start + 8191}", "If-Range": etag})
        assert r.status_code == 206 and r.headers["etag"] == etag
        end = min(start + 8191, len(body) - 1)
        assert r.headers["content-range"] == f"bytes {start}-{end}/{len(body)}"
        assert r.headers["content-length"] == str(end - start + 1)
        parts.append(r.content)
        start = end + 1
    assert b"".join(parts) == body and len(parts) == 2
    # offene und End-Bereiche
    assert c.get(f"{URL}/gross.json", headers={**h, "Range": "bytes=12700-"}).content == body[12700:]
    assert c.get(f"{URL}/gross.json", headers={**h, "Range": "bytes=-100"}).content == body[-100:]
    # HEAD mit Range
    r = c.head(f"{URL}/gross.json", headers={**h, "Range": "bytes=0-9"})
    assert r.status_code == 206 and r.headers["content-length"] == "10" and not r.content
    # 304 geht vor Range
    r = c.get(f"{URL}/gross.json", headers={**h, "Range": "bytes=0-9", "If-None-Match": etag})
    assert r.status_code == 304
    # hinter dem Ende → 416
    r = c.get(f"{URL}/gross.json", headers={**h, "Range": f"bytes={len(body)}-"})
    assert r.status_code == 416 and r.headers["content-range"] == f"bytes */{len(body)}"
    # mehrere Bereiche oder kaputt → ganze Datei
    assert c.get(f"{URL}/gross.json", headers={**h, "Range": "bytes=0-1,5-6"}).status_code == 200
    assert c.get(f"{URL}/gross.json", headers={**h, "Range": "zeilen=1-2"}).status_code == 200
    # If-Range mit altem ETag: Datei geändert → ganze neue Datei mit 200
    r = c.get(f"{URL}/gross.json", headers={**h, "Range": "bytes=0-9", "If-Range": '"alt"'})
    assert r.status_code == 200 and r.content == body


def test_parse_range():
    pr = pakete.parse_range
    assert pr(None, 10) is None and pr("bytes=0-4", 10) == (0, 4) and pr("bytes=5-", 10) == (5, 9)
    assert pr("bytes=0-99", 10) == (0, 9) and pr("bytes=-3", 10) == (7, 9) and pr("bytes=-30", 10) == (0, 9)
    assert pr("bytes=10-", 10) == "unerfuellbar" and pr("bytes=-0", 10) == "unerfuellbar"
    assert pr("bytes=4-2", 10) is None and pr("bytes=a-b", 10) is None and pr("bytes=-", 10) is None
