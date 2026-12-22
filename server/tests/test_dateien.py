"""Spec 058: Ablage für Dateien in der Web-UI (Hochladen, Liste, Herunterladen, Löschen, Ordner, Hinweis)."""
import hashlib
import json
import os
import time

import pytest

from conftest import LOGIN, OWNER_ID, csrf, login, public_client, tailnet_client

import dateien

API = "/concierge/dateien/api/"


@pytest.fixture
def ablage(server, tmp_path, fake_inbox):
    root = tmp_path / "ablage"
    root.mkdir()
    script, calls = fake_inbox

    def make(max_mb="1", **env):
        main, _ = server(PDC_FILES_DIR=str(root), PDC_FILES_MAX_MB=max_mb, PDC_FILES_MIN_FREE_MB="0",
                         PDC_INBOX_CMD=str(script), **env)
        c = tailnet_client(main)
        return main, c, csrf(c)

    make.root = root
    make.calls = calls
    return make


def put(c, h, data, name="a.pdf", ordner="", **kw):
    return c.put(API + "hochladen", params={"name": name, "ordner": ordner}, content=data, headers=h, **kw)


# ---------- Hochladen ----------

def asgi_put(main, path, chunks, headers):
    """PUT direkt an die ASGI-App mit mehreren Körper-Nachrichten (TestClient fasst den Körper zusammen)."""
    import asyncio
    from urllib.parse import urlsplit
    u = urlsplit(path)
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "PUT", "scheme": "https",
             "path": u.path, "raw_path": u.path.encode(), "query_string": u.query.encode(), "root_path": "",
             "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
             "client": ("127.0.0.1", 50003), "server": ("testserver", 443)}
    msgs = [{"type": "http.request", "body": c, "more_body": True} for c in chunks]
    msgs.append({"type": "http.request", "body": b"", "more_body": False})
    sent = []

    async def receive():
        return msgs.pop(0) if msgs else {"type": "http.disconnect"}

    async def send(m):
        sent.append(m)
    asyncio.run(main.app(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, body


def test_upload_streamed_in_chunks(ablage):
    """Großer Upload in vielen Stücken: jedes Stück geht einzeln auf Platte, nie die ganze Datei im Speicher."""
    main, _, h = ablage(max_mb="1")
    blob = os.urandom(900 * 1024)
    chunks = [blob[i:i + 64 * 1024] for i in range(0, len(blob), 64 * 1024)]
    seen = []
    real_write = main.FILES.write

    def spy(up, chunk):
        seen.append(len(chunk))
        assert up.tmp.exists() and up.tmp.name.startswith(".upload-")   # schreibt in die temporäre Datei
        real_write(up, chunk)
    main.FILES.write = spy
    headers = {"host": "testserver", "tailscale-user-login": LOGIN, "x-forwarded-for": "100.64.0.5",
               "content-length": str(len(blob)), **h}
    status, body = asgi_put(main, API + "hochladen?name=gross.pdf&ordner=", chunks, headers)
    assert status == 200, body
    assert json.loads(body) == {"pfad": "gross.pdf", "name": "gross.pdf", "groesse": len(blob)}
    assert len(seen) == len(chunks) and max(seen) == 64 * 1024
    got = (ablage.root / "gross.pdf").read_bytes()
    assert hashlib.sha256(got).digest() == hashlib.sha256(blob).digest()
    assert oct((ablage.root / "gross.pdf").stat().st_mode & 0o777) == "0o660"
    assert [p.name for p in ablage.root.iterdir()] == ["gross.pdf"]   # keine temporäre Datei übrig


def test_upload_disconnect_leaves_nothing(ablage):
    main, _, h = ablage(max_mb="1")
    headers = {"host": "testserver", "tailscale-user-login": LOGIN, "x-forwarded-for": "100.64.0.5",
               "content-length": str(10 * 1024), **h}
    import asyncio  # noqa: F401
    status, _ = asgi_put(main, API + "hochladen?name=halb.pdf", [b"x" * 1024], headers)   # dann Disconnect
    assert status in (400, 499)
    assert list(ablage.root.iterdir()) == []


def test_upload_too_large_by_header_is_413(ablage):
    _, c, h = ablage(max_mb="1")
    r = put(c, h, b"x" * (1024 * 1024 + 1))
    assert r.status_code == 413
    assert list(ablage.root.iterdir()) == []


def test_upload_too_large_while_streaming_is_413(ablage):
    _, c, h = ablage(max_mb="1")

    def gen():   # ohne Content-Length (chunked): Grenze greift beim Lesen
        for _ in range(20):
            yield b"y" * (64 * 1024)
    r = put(c, h, gen())
    assert r.status_code == 413
    assert list(ablage.root.iterdir()) == []


def test_upload_needs_free_space(ablage):
    main, c, h = ablage()
    main.FILES_MIN_FREE = 10 ** 18
    r = put(c, h, b"abc")
    assert r.status_code == 507
    assert list(ablage.root.iterdir()) == []


@pytest.mark.parametrize("raw, want", [
    ("../../etc/passwd", "_.._etc_passwd"),
    ("a/b\\c.pdf", "a_b_c.pdf"),
    ("..", "datei"),
    (".versteckt", "versteckt"),
    ("zeile\nneu\x00.txt", "zeile_neu_.txt"),
    ("  ", "datei"),
])
def test_clean_name(raw, want):
    assert dateien.clean_name(raw) == want


def test_clean_name_long_keeps_extension():
    n = dateien.clean_name("ä" * 300 + ".pdf")
    assert n.endswith(".pdf") and len(n.encode()) <= dateien.NAME_BYTES


def test_upload_name_is_cleaned(ablage):
    _, c, h = ablage()
    r = put(c, h, b"1", name="../böse/\x07name.pdf")
    assert r.status_code == 200
    assert r.json()["pfad"] == "_böse__name.pdf"
    assert (ablage.root / r.json()["pfad"]).read_bytes() == b"1"
    assert not (ablage.root.parent / "böse").exists()


def test_upload_never_overwrites(ablage):
    _, c, h = ablage()
    assert put(c, h, b"eins", name="x.pdf").json()["pfad"] == "x.pdf"
    assert put(c, h, b"zwei", name="x.pdf").json()["pfad"] == "x (2).pdf"
    assert put(c, h, b"drei", name="x.pdf").json()["pfad"] == "x (3).pdf"
    assert (ablage.root / "x.pdf").read_bytes() == b"eins"
    assert (ablage.root / "x (2).pdf").read_bytes() == b"zwei"


def test_upload_into_folder_and_breakout_rejected(ablage):
    _, c, h = ablage()
    (ablage.root / "scans").mkdir()
    assert put(c, h, b"1", ordner="scans").json()["pfad"] == "scans/a.pdf"
    for bad in ("..", "../x", "scans/..", "/etc", "scans/../.."):
        r = put(c, h, b"1", ordner=bad)
        assert r.status_code in (400, 404), bad
    assert put(c, h, b"1", ordner="fehlt").status_code == 404


def test_symlink_folder_rejected(ablage, tmp_path):
    _, c, h = ablage()
    outside = tmp_path / "draussen"
    outside.mkdir()
    (ablage.root / "link").symlink_to(outside)
    assert put(c, h, b"1", ordner="link").status_code == 404
    assert list(outside.iterdir()) == []


def test_incomplete_upload_leaves_nothing(ablage):
    main, c, h = ablage()

    def broken(up, chunk):
        raise OSError("Platte voll")
    main.FILES.write = broken
    r = put(c, h, b"abc")
    assert r.status_code == 400
    assert list(ablage.root.iterdir()) == []


# ---------- Zugang ----------

def test_without_login_401_and_redirect(ablage):
    main, _, _ = ablage()
    p = public_client(main)
    r = p.get("/concierge/dateien/", headers={"Accept": "text/html"}, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith("/login")
    assert p.get(API + "liste").status_code == 401
    assert p.put(API + "hochladen", params={"name": "a"}, content=b"1").status_code == 401


def test_page_served_with_login(ablage):
    main, c, _ = ablage()
    r = c.get("/concierge/dateien/")
    assert r.status_code == 200 and "dateien.js" in r.text
    assert c.get("/concierge/dateien/dateien.js").status_code == 200
    css = c.get("/concierge/dateien/dateien.css")
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")
    # Spec 073: nichts von fremden Servern, keine Inline-Stile oder -Skripte (CSP unverändert)
    assert "http" not in r.text and "style=" not in r.text and "<style" not in r.text and "<script>" not in r.text
    assert "url(" not in css.text and "@import" not in css.text
    assert public_client(main).get("/concierge/dateien/dateien.css").status_code == 401
    assert "content-security-policy" in r.headers


def test_public_owner_may_other_account_not(ablage):
    main, _, _ = ablage()
    p = public_client(main)
    login(p)
    h = csrf(p)
    assert put(p, h, b"1").status_code == 200
    (ablage.root.parent / "github-accounts").write_text(json.dumps({"version": 1, "updated": 1, "accounts": [
        {"id": OWNER_ID, "login": "beispiel-eigentuemer", "owner": True, "sites": "*"},
        {"id": 5151, "login": "beispiel-gast", "sites": "*"}]}))
    os.chmod(ablage.root.parent / "github-accounts", 0o600)
    guest = public_client(main, ip="203.0.113.9")
    login(guest, account_id=5151)
    assert guest.get("/concierge/").status_code == 200              # die Web-UI darf der Gast öffnen …
    assert guest.get(API + "liste").status_code == 403                # … die Ablage nicht
    assert put(guest, csrf(guest), b"2", name="gast.pdf").status_code == 403
    assert 'href="/concierge/dateien/"' not in guest.get("/").text


def test_csrf_missing_is_403(ablage):
    _, c, h = ablage()
    assert put(c, {}, b"1").status_code == 403
    assert put(c, {**h, "Origin": "https://fremd.example.invalid"}, b"1").status_code == 403
    assert c.post(API + "loeschen", json={"pfad": "x"}).status_code == 403
    assert list(ablage.root.iterdir()) == []


def test_not_configured_503(server, tmp_path):
    main, _ = server(PDC_FILES_DIR="")
    c = tailnet_client(main)
    assert c.get(API + "liste").status_code == 503
    assert put(c, csrf(c), b"1").status_code == 503


# ---------- Liste, Herunterladen, Löschen, Ordner ----------

def test_list_newest_first_hides_dotfiles_and_symlinks(ablage):
    _, c, _ = ablage()
    (ablage.root / "alt.md").write_text("a")
    os.utime(ablage.root / "alt.md", (time.time() - 100, time.time() - 100))
    (ablage.root / "neu.md").write_text("bb")
    (ablage.root / ".upload-1.part").write_text("x")
    (ablage.root / "ordner").mkdir()
    (ablage.root / "link.md").symlink_to(ablage.root / "neu.md")
    data = c.get(API + "liste").json()
    names = [e["name"] for e in data["eintraege"]]
    assert names == ["ordner", "neu.md", "alt.md"]
    assert data["eintraege"][1]["groesse"] == 2 and data["max_mb"] == 1


def test_list_sweeps_old_parts(ablage):
    _, c, _ = ablage()
    old = ablage.root / ".upload-abc.part"
    old.write_text("x")
    os.utime(old, (time.time() - 2 * 86400, time.time() - 2 * 86400))
    c.get(API + "liste")
    assert not old.exists()


def test_download_attachment_and_range(ablage):
    _, c, _ = ablage()
    (ablage.root / "sub").mkdir()
    (ablage.root / "sub" / "bericht ä.md").write_bytes(b"0123456789")
    r = c.get(API + "datei", params={"pfad": "sub/bericht ä.md"})
    assert r.status_code == 200 and r.content == b"0123456789"
    assert r.headers["content-disposition"].startswith("attachment")
    assert "filename*=utf-8''bericht%20%C3%A4.md" in r.headers["content-disposition"]
    r = c.get(API + "datei", params={"pfad": "sub/bericht ä.md"}, headers={"Range": "bytes=2-5"})
    assert r.status_code == 206 and r.content == b"2345"
    assert r.headers["content-range"] == "bytes 2-5/10"
    r = c.get(API + "datei", params={"pfad": "sub/bericht ä.md"}, headers={"Range": "bytes=50-60"})
    assert r.status_code == 416


def test_download_breakout_and_symlink_rejected(ablage, tmp_path):
    _, c, _ = ablage()
    secret = tmp_path / "geheim.txt"
    secret.write_text("nein")
    (ablage.root / "link.txt").symlink_to(secret)
    for bad in ("../geheim.txt", "link.txt", "/etc/passwd", "", "sub"):
        r = c.get(API + "datei", params={"pfad": bad})
        assert r.status_code in (400, 404), bad


def test_delete_file_and_folder(ablage):
    _, c, h = ablage()
    (ablage.root / "a.md").write_text("x")
    (ablage.root / "voll").mkdir()
    (ablage.root / "voll" / "b.md").write_text("y")
    assert c.post(API + "loeschen", json={"pfad": "a.md"}, headers=h).status_code == 200
    assert not (ablage.root / "a.md").exists()
    assert c.post(API + "loeschen", json={"pfad": "voll"}, headers=h).status_code == 409
    assert c.post(API + "loeschen", json={"pfad": "voll/b.md"}, headers=h).status_code == 200
    assert c.post(API + "loeschen", json={"pfad": "voll"}, headers=h).status_code == 200
    assert c.post(API + "loeschen", json={"pfad": "../ablage"}, headers=h).status_code == 400
    assert c.post(API + "loeschen", json={"pfad": "fehlt.md"}, headers=h).status_code == 404


def test_mkdir(ablage):
    _, c, h = ablage()
    r = c.post(API + "ordner", json={"ordner": "", "name": "Scans/2026"}, headers=h)
    assert r.status_code == 200 and r.json()["pfad"] == "Scans_2026"
    assert (ablage.root / "Scans_2026").is_dir()
    assert c.post(API + "ordner", json={"ordner": "", "name": "Scans/2026"}, headers=h).status_code == 409
    assert c.post(API + "ordner", json={"ordner": "Scans_2026", "name": "innen"}, headers=h).json()["pfad"] == \
        "Scans_2026/innen"


# ---------- Hinweis an den Concierge und Journal ----------

def wait_for(path, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if list(path.glob("*.body")):
            return True
        time.sleep(0.05)
    return False


def test_notice_bundled_to_concierge(ablage):
    _, c, h = ablage()
    p1 = put(c, h, b"1" * 2048, name="eins.pdf").json()["pfad"]
    p2 = put(c, h, b"2", name="zwei.pdf").json()["pfad"]
    r = c.post(API + "fertig", json={"pfade": [p1, p2, "gibtsnicht.pdf", "../x"]}, headers=h)
    assert r.status_code == 200 and r.json() == {"hinweis": True, "dateien": 2}
    assert wait_for(ablage.calls)
    bodies = list(ablage.calls.glob("*.body"))
    assert len(bodies) == 1
    args = (ablage.calls / "0.args").read_text()
    assert "--to concierge" in args
    text = bodies[0].read_text()
    assert "eins.pdf (2,0 KB)" in text and "zwei.pdf (1 B)" in text
    assert str(ablage.root / "eins.pdf") in text and "gibtsnicht" not in text and "tailnet" in text


def test_notice_needs_csrf_and_existing_files(ablage):
    _, c, h = ablage()
    assert c.post(API + "fertig", json={"pfade": ["a.pdf"]}).status_code == 403
    assert c.post(API + "fertig", json={"pfade": ["fehlt.pdf"]}, headers=h).json() == {"hinweis": False}


def test_journal_without_cookies(ablage, caplog):
    _, c, h = ablage()
    with caplog.at_level("INFO", logger="pdc.dateien"):
        put(c, h, b"abc", name="j.pdf")
        c.get(API + "datei", params={"pfad": "j.pdf"})
        c.post(API + "loeschen", json={"pfad": "j.pdf"}, headers=h)
    text = "\n".join(r.getMessage() for r in caplog.records if r.name == "pdc.dateien")
    assert "hochgeladen pfad=j.pdf bytes=3 zone=tailnet" in text
    assert "heruntergeladen pfad=j.pdf bytes=3 zone=tailnet" in text
    assert "gelöscht datei pfad=j.pdf bytes=3 zone=tailnet" in text
    assert "csrf" not in text.lower() and "cookie" not in text.lower()


def test_home_links_files_for_owner(ablage):
    _, c, _ = ablage()
    assert 'href="/concierge/dateien/"' in c.get("/").text
