"""Spec 010: Auslieferung von Tiles und Schriften unter /concierge/gfx/ (nur mit Sitzung, ETag, kein Pfad-Ausbruch)."""
from conftest import LOGIN, login, public_client, tailnet_client

FILES = {
    "/concierge/gfx/tilemap/std-table-16-16.png": "image/png",
    "/concierge/gfx/tilemap/std.json": "application/json",
    "/concierge/gfx/fonts/pocket-8x16.fnt": "text/plain; charset=utf-8",
    "/concierge/gfx/fonts/pocket-8x16-table-8-16.png": "image/png",
    "/concierge/gfx/fonts/pocket-8x16-bold.fnt": "text/plain; charset=utf-8",
    "/concierge/gfx/fonts/pocket-8x16-bold-table-8-16.png": "image/png",
}


def test_without_session_401_public_tailnet_by_identity(server):
    main, _ = server()
    for path in FILES:
        assert public_client(main).get(path).status_code == 401, path
        assert tailnet_client(main).get(path).status_code == 200, path   # Tailscale-Identität reicht


def test_foreign_login_in_tailnet_403(server):
    main, _ = server()
    c = tailnet_client(main, login="fremd@example.org")
    assert c.get("/concierge/gfx/fonts/pocket-8x16.fnt").status_code == 403


def test_with_session_public_and_tailnet(server):
    main, _ = server()
    for c in (public_client(main), tailnet_client(main)):
        assert login(c).status_code == 200
        for path, ctype in FILES.items():
            r = c.get(path)
            assert r.status_code == 200, path
            assert r.headers["content-type"] == ctype
            assert r.headers["cache-control"] == "private, no-cache"
            assert r.headers["etag"].startswith('"')
            assert r.headers["x-content-type-options"] == "nosniff"
            assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert c.get("/concierge/gfx/tilemap/std-table-16-16.png").content.startswith(b"\x89PNG")
        assert "tracking=" in c.get("/concierge/gfx/fonts/pocket-8x16.fnt").text


def test_etag_304_and_new_version_visible(server, tmp_path):
    (tmp_path / "a" / "fonts").mkdir(parents=True)
    f = tmp_path / "a" / "fonts" / "x.fnt"
    f.write_text("tracking=0\n")
    main, _ = server(PDC_ASSETS_DIR=str(tmp_path / "a"))
    c = public_client(main)
    login(c)
    r = c.get("/concierge/gfx/fonts/x.fnt")
    etag = r.headers["etag"]
    r2 = c.get("/concierge/gfx/fonts/x.fnt", headers={"If-None-Match": etag})
    assert r2.status_code == 304 and r2.headers["etag"] == etag and r2.content == b""
    f.write_text("tracking=1\n")
    r3 = c.get("/concierge/gfx/fonts/x.fnt", headers={"If-None-Match": etag})
    assert r3.status_code == 200 and r3.text == "tracking=1\n" and r3.headers["etag"] != etag


def test_only_asset_folders_and_names(server, tmp_path):
    root = tmp_path / "a"
    (root / "fonts").mkdir(parents=True)
    (root / "README.md").write_text("geheim")
    (root / "fonts" / "LICENSE-OFL.txt").write_text("x")
    (root / "fonts" / "Gross.png").write_text("x")
    main, _ = server(PDC_ASSETS_DIR=str(root))
    c = public_client(main)
    login(c)
    for path in ("/concierge/gfx/fonts/LICENSE-OFL.txt", "/concierge/gfx/fonts/Gross.png", "/concierge/gfx/other/x.png",
                 "/concierge/gfx/fonts/..%2FREADME.md", "/concierge/gfx/../README.md", "/concierge/gfx/fonts/fehlt.png",
                 "/concierge/gfx/fonts/.x.png", "/concierge/gfx/%2E%2E/README.md"):
        r = c.get(path)
        assert r.status_code in (401, 404), (path, r.status_code)
        assert "geheim" not in r.text


def test_other_web_paths_stay_no_store(server):
    main, c = server()
    pc = public_client(main)
    login(pc)
    assert pc.get("/auth/session").headers["cache-control"] == "no-store"
    assert pc.get("/concierge/app.js").headers["cache-control"] == "no-store"


def test_device_api_not_affected(server):
    _, c = server()
    # Tailnet: die Identität reicht auch für Grafiken; das Geräte-Token ändert daran nichts
    assert c.get("/concierge/gfx/fonts/pocket-8x16.fnt", headers={"Tailscale-User-Login": LOGIN}).status_code == 200
    assert c.get("/concierge/gfx/fonts/pocket-8x16.fnt", headers={"Tailscale-User-Login": "fremd@example.org"}).status_code == 403
