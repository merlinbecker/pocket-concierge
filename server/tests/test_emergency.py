"""Spec 015 Teil B: Notzugang per Einmal-Link, Umleitung beim GitHub-Start, Angaben in /health."""
import time
from urllib.parse import parse_qs, urlsplit

from conftest import local_client, login, public_client, tailnet_client
from test_github_login import github, write_creds  # noqa: F401  (Fixture)

import webauth


def link(main, now=None):
    return webauth.new_emergency(str(main.DATA / "pdc.db"), now)


def set_cookie(r, name):
    return [h for h in r.headers.get_list("set-cookie") if h.startswith(name + "=")]


def test_emergency_only_local(server):
    """Nachtrag Spec 015: Notzugang nur lokal (SSH-Tunnel); im Tailnet und öffentlich gibt es ihn nicht."""
    main, _ = server()
    t = link(main)
    assert tailnet_client(main).get("/auth/emergency", params={"t": t}, follow_redirects=False).status_code == 404
    assert public_client(main).get("/auth/emergency", params={"t": t}, follow_redirects=False).status_code == 404
    c = local_client(main)
    assert c.get("/concierge/api/inbox").status_code == 401
    r = c.get("/auth/emergency", params={"t": t}, follow_redirects=False)   # nicht verbraucht
    assert r.status_code == 302 and r.headers["location"] == "/"
    cookie = set_cookie(r, "__Host-pdc-local")[0]
    for attr in ("HttpOnly", "Secure", "SameSite=strict", "Path=/", f"Max-Age={12 * 3600}"):
        assert attr.lower() in cookie.lower(), attr
    assert local_client(main).get("/auth/emergency", params={"t": t}, follow_redirects=False).status_code == 403
    rows = main.q("SELECT hash FROM web_emergency")
    assert rows and t not in rows[0]["hash"]                          # nur der Hash liegt in der Datenbank


def test_emergency_expired_and_wrong(server):
    main, _ = server()
    old = link(main, now=time.time() - webauth.EMERGENCY_TTL - 1)
    c = local_client(main)
    assert c.get("/auth/emergency", params={"t": old}, follow_redirects=False).status_code == 403
    assert c.get("/auth/emergency", params={"t": "falsch"}, follow_redirects=False).status_code == 403
    assert c.get("/auth/emergency", follow_redirects=False).status_code == 403


def test_emergency_brake(server):
    main, _ = server()
    c = local_client(main)
    codes = [c.get("/auth/emergency", params={"t": f"x{i}"}, follow_redirects=False).status_code for i in range(7)]
    assert codes[:5] == [403] * 5 and codes[-1] == 429
    t = link(main)
    assert c.get("/auth/emergency", params={"t": t}, follow_redirects=False).status_code == 429


def test_emergency_local(server):
    main, _ = server()
    t = link(main)
    c = local_client(main)
    r = c.get("/auth/emergency", params={"t": t}, follow_redirects=False)
    assert r.status_code == 302
    value = set_cookie(r, "__Host-pdc-local")[0].split(";")[0]
    assert c.get("/concierge/api/inbox", headers={"Cookie": value}).status_code == 200
    assert c.get("/inbox").status_code == 403                         # Geräte-API lokal weiter gesperrt


def test_emergency_session_not_public(server):
    main, _ = server()
    t = link(main)
    r = local_client(main).get("/auth/emergency", params={"t": t}, follow_redirects=False)
    value = set_cookie(r, "__Host-pdc-local")[0].split(";")[0].split("=", 1)[1]
    p = public_client(main)
    assert p.get("/concierge/api/inbox", headers={"Cookie": f"__Host-pdc-pub={value}"}).status_code == 401


def test_emergency_cli(tmp_path, capsys):
    db = tmp_path / "x.db"
    assert webauth._cli(["webauth.py", "emergency", "--db", str(db)]) == 0
    value = capsys.readouterr().out.strip()
    assert len(value) >= 43


# ---------- Umleitung beim Start, /health ----------

def gh(server, tmp_path, origin):
    creds = write_creds(tmp_path / "github-oauth")
    return server(PDC_GITHUB_CREDENTIAL_FILE=str(creds), PDC_WEB_ORIGIN=origin)


def test_start_redirects_to_origin_port(server, tmp_path, github):  # noqa: F811
    main, _ = gh(server, tmp_path, "https://testserver:8001")
    r = tailnet_client(main).get("/auth/github/start", params={"next": "/concierge/"}, follow_redirects=False)
    assert r.status_code == 302
    loc = urlsplit(r.headers["location"])
    assert f"{loc.scheme}://{loc.netloc}{loc.path}" == "https://testserver:8001/auth/github/start"
    assert parse_qs(loc.query) == {"next": ["/concierge/"]}
    assert "set-cookie" not in r.headers                              # kein Anmeldeversuch in der falschen Zone
    r = public_client(main).get("/auth/github/start", follow_redirects=False)
    assert r.headers["location"].startswith("https://github.com/login/oauth/authorize?")


def test_start_no_redirect_for_other_host(server, tmp_path, github):  # noqa: F811
    main, _ = gh(server, tmp_path, "https://knoten.example.invalid:8443")
    r = tailnet_client(main).get("/auth/github/start", headers={"Host": "evil.example"}, follow_redirects=False)
    assert r.headers["location"].startswith("https://github.com/login/oauth/authorize?")


def test_health_github(server, tmp_path):
    main, _ = gh(server, tmp_path, "https://knoten.example.invalid")
    web = local_client(main).get("/health").json()["web"]
    assert web["github"]["ready"] is True and web["github"]["active"] is True and web["github"]["problem"] == ""
    assert web["emergency"] is True and web["tailnet"] == "tailscale" and web["github"]["probed"] == 0
    assert "password" not in web and "mode" not in web
