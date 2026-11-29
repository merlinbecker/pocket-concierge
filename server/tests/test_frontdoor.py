"""Frontdoor (Spec 011): Prüfstelle /auth/check, Startseite, neue Pfade und Weiterleitungen."""
import json

from conftest import LOGIN, TOKEN, csrf, local_client, login, public_client, tailnet_client

PUB = "https://testserver:8001"


def check(c, **headers):
    return c.get("/auth/check", headers=headers, follow_redirects=False).status_code


def test_auth_check_needs_session_per_zone(server):
    main, _ = server()
    p, t = public_client(main), tailnet_client(main)
    assert check(p) == 401 and check(t) == 401
    login(p)
    assert check(p) == 204
    assert check(t) == 401                      # Sitzung gilt nur in ihrer Zone
    t.cookies.set("__Host-pdc-ts", p.cookies["__Host-pdc-pub"])
    assert check(t) == 401
    login(t)
    assert check(t) == 204


def test_auth_check_allowlist_in_tailnet(server):
    main, _ = server()
    t = tailnet_client(main)
    login(t)
    stranger = tailnet_client(main, "fremd@example.org")
    stranger.cookies.set("__Host-pdc-ts", t.cookies["__Host-pdc-ts"])
    assert check(stranger) == 403
    tagged = tailnet_client(main)
    del tagged.headers["Tailscale-User-Login"]
    tagged.cookies.set("__Host-pdc-ts", t.cookies["__Host-pdc-ts"])
    assert check(tagged) == 403


def test_auth_check_csrf_for_changing_requests(server):
    main, _ = server()
    p = public_client(main)
    login(p)
    assert check(p, **{"X-Original-Method": "GET", "Origin": "https://evil.example"}) == 204
    assert check(p, **{"X-Original-Method": "POST", "Origin": PUB}) == 204
    assert check(p, **{"X-Original-Method": "POST", "Sec-Fetch-Site": "same-origin"}) == 204
    assert check(p, **{"X-Original-Method": "POST", "Origin": "https://evil.example"}) == 403
    assert check(p, **{"X-Original-Method": "DELETE", "Sec-Fetch-Site": "cross-site"}) == 403


def test_logout_ends_all_sites(server):
    main, _ = server()
    p = public_client(main)
    login(p)
    assert check(p) == 204
    assert p.post("/auth/logout", headers=csrf(p)).status_code == 200
    assert check(p) == 401
    assert p.get("/concierge/api/inbox").status_code == 401


def test_zone_header_cannot_upgrade(server):
    main, _ = server()
    t = tailnet_client(main)
    login(t)
    # gefälschte Zonen-Kopfzeile auf dem privaten Socket: im Zweifel öffentlich
    assert check(t, **{"X-PDC-Zone": "public"}) == 401
    assert t.get("/inbox", headers={"X-Token": TOKEN, "X-PDC-Zone": "public"}).status_code == 404
    # auf dem öffentlichen Socket macht „tailnet“ nichts privat
    p = public_client(main)
    assert p.get("/inbox", headers={"X-Token": TOKEN, "X-PDC-Zone": "tailnet",
                                    "Tailscale-User-Login": LOGIN}).status_code == 404
    # mit Zonen-Kopfzeile ist eine Anfrage nie „lokal“
    assert local_client(main).get("/health", headers={"X-PDC-Zone": "tailnet"}).status_code == 403


def test_home_lists_sites_by_zone(server, tmp_path):
    sites = tmp_path / "sites.json"
    sites.write_text(json.dumps({"sites": [
        {"name": "app", "title": "Meine <App>", "type": "static", "zone": "public", "target": "/geheim/pfad"},
        {"name": "intern", "title": "Intern", "type": "upstream", "zone": "tailnet-only"},
        {"name": "../x", "title": "kaputt", "zone": "public"},
        "kein-objekt",
    ]}))
    main, _ = server(PDC_SITES_FILE=str(sites))
    p, t = public_client(main), tailnet_client(main)
    login(p)
    login(t)
    page = p.get("/").text
    assert 'href="/concierge/"' in page and 'href="/app/"' in page
    assert "Meine &lt;App&gt;" in page and "<App>" not in page
    assert "intern" not in page and "/geheim" not in page and "kaputt" not in page
    page = t.get("/").text
    assert 'href="/app/"' in page and 'href="/intern/"' in page


def test_home_without_sites_file(server, tmp_path):
    main, _ = server(PDC_SITES_FILE=str(tmp_path / "fehlt.json"))
    p = public_client(main)
    login(p)
    r = p.get("/")
    assert r.status_code == 200 and 'href="/concierge/"' in r.text


def test_login_page_redirects_when_logged_in(server):
    main, _ = server()
    p = public_client(main)
    assert p.get("/login", follow_redirects=False).status_code == 200
    login(p)
    r = p.get("/login", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/"


def test_legacy_paths_redirect(server):
    main, _ = server()
    p = public_client(main)
    expect = {
        "/index.html": "/concierge/", "/login.html": "/login", "/app.js": "/concierge/app.js",
        "/login.js": "/auth/login.js", "/concierge": "/concierge/",
        "/web/session": "/auth/session", "/web/inbox?since=3": "/concierge/api/inbox?since=3",
        "/web/gfx/fonts/pocket-8x16.fnt": "/concierge/gfx/fonts/pocket-8x16.fnt",
    }
    for old, new in expect.items():
        r = p.get(old, follow_redirects=False)
        assert r.status_code == 308 and r.headers["location"] == new, old
    r = p.post("/web/login", json={"password": "x"}, follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"] == "/auth/login"


def test_ui_files_and_types(server):
    main, _ = server()
    t = tailnet_client(main)
    login(t)
    assert t.get("/concierge/").headers["content-type"].startswith("text/html")
    assert t.get("/concierge/app.js").headers["content-type"].startswith("text/javascript")
    assert t.get("/auth/style.css").headers["content-type"].startswith("text/css")
    assert 'src="app.js"' in t.get("/concierge/").text      # relative Pfade (FR-004)
    assert t.get("/concierge/nicht-da.js").status_code == 404
    assert t.get("/auth/home.js").status_code == 200
