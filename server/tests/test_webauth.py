"""Zugang zur Web-UI nach dem Nachtrag zu Spec 015 (2026-11-30): Tailnet über die Tailscale-Identität ohne
Web-Sitzung, öffentlich nur GitHub, kein Passwort; CSRF, Trennung der Eingänge, Abmelden, Bestätigung für den
Broker (Step-up per GitHub)."""
import time

import pytest
from conftest import (CARD_TOKEN, LOGIN, OWNER_ID, PUBLIC_PORT, TOKEN, csrf, local_client, login, public_client,
                      tailnet_client)

import ghauth
import webauth

DEVICE_PATHS = [("GET", "/inbox"), ("GET", "/events?once=1"), ("POST", "/task-text"), ("POST", "/interaction"),
                ("PUT", "/rec/r1/chunk/0"), ("GET", "/rec/r1"), ("POST", "/rec/r1/done"), ("GET", "/assets/x.png")]
INTERNAL_PATHS = [("GET", "/health"), ("POST", "/internal/cards"), ("GET", "/internal/anything"),
                  ("GET", "/internal/github-stepup"), ("GET", "/docs"), ("GET", "/openapi.json")]
SPOOF = {"Tailscale-User-Login": LOGIN, "Tailscale-User-Name": "x", "tailscale_user_login": LOGIN,
         "X-Token": TOKEN, "X-Card-Token": CARD_TOKEN, "Forwarded": "for=127.0.0.1", "Host": "127.0.0.1"}


# ---------- Tailnet: Identität reicht ----------

def test_tailnet_without_session(server):
    main, _ = server()
    t = tailnet_client(main)
    assert t.get("/", follow_redirects=False).status_code == 200
    assert t.get("/login", follow_redirects=False).headers["location"] == "/"
    assert t.get("/concierge/api/inbox").status_code == 200
    s = t.get("/auth/session").json()
    assert s["entrance"] == "tailnet" and s["csrf"]
    assert "set-cookie" not in t.get("/concierge/").headers   # keine Web-Sitzung


def test_tailnet_csrf_still_needed(server):
    main, _ = server()
    t = tailnet_client(main)
    h = csrf(t)
    assert t.post("/concierge/api/task-text", content="x").status_code == 403
    assert t.post("/concierge/api/task-text", content="x", headers={"X-PDC-CSRF": "falsch"}).status_code == 403
    assert t.post("/concierge/api/task-text", content="x",
                  headers={**h, "Origin": "https://angreifer.example"}).status_code == 403
    assert t.post("/concierge/api/task-text", content="x", headers=h).status_code == 200


def test_tailnet_csrf_differs_per_identity(server):
    main, _ = server(PDC_ALLOWED_LOGINS=f"{LOGIN},zweite@example.org")
    a, b = csrf(tailnet_client(main)), csrf(tailnet_client(main, "zweite@example.org"))
    assert a != b
    t = tailnet_client(main, "zweite@example.org")
    assert t.post("/concierge/api/task-text", content="x", headers=a).status_code == 403


def test_tailnet_allowlist(server):
    main, _ = server()
    assert tailnet_client(main, "fremd@example.org").get("/concierge/api/inbox").status_code == 403
    tagged = tailnet_client(main)
    del tagged.headers["Tailscale-User-Login"]
    assert tagged.get("/concierge/api/inbox").status_code == 403   # ohne Identität: kein Tailnet
    main, _ = server(PDC_ALLOWED_LOGINS="")
    assert tailnet_client(main).get("/concierge/api/inbox").status_code == 403


def test_tailnet_ignores_cookies(server):
    main, _ = server()
    t = tailnet_client(main)
    t.cookies.set("__Host-pdc-ts", "irgendwas")
    assert t.get("/auth/session").status_code == 200
    assert t.post("/auth/logout", headers=csrf(t)).status_code == 200   # ohne Wirkung, Identität bleibt
    assert t.get("/concierge/api/inbox").status_code == 200


# ---------- öffentlich: nie Tailnet, nur GitHub ----------

def test_public_entrance_never_reaches_device_or_internal(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    for method, path in DEVICE_PATHS + INTERNAL_PATHS:
        for headers in ({}, SPOOF):
            r = c.request(method, path, headers=headers, content="x")
            assert r.status_code == 404, (method, path, headers)


def test_spoofed_identity_on_public_unlocks_nothing(server):
    """Tailscale-Kopfzeilen mit Funnel-Kennung oder am öffentlichen Socket machen nichts zum Tailnet."""
    main, _ = server(PDC_ALLOW_LOCAL="1")
    c = public_client(main)
    r = c.get("/", headers=SPOOF, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/login"
    assert c.get("/concierge/api/inbox", headers=SPOOF).status_code == 401
    assert c.get("/auth/check", headers=SPOOF).status_code == 401
    del c.headers["Tailscale-Funnel-Request"]   # der Socket-Port entscheidet
    assert c.get("/concierge/api/inbox", headers=SPOOF).status_code == 401
    assert c.get("/inbox", headers=SPOOF).status_code == 404


def test_funnel_header_on_private_port_counts_as_public(server):
    main, _ = server()
    t = tailnet_client(main)
    assert t.get("/inbox", headers={"X-Token": TOKEN, "Tailscale-Funnel-Request": "?1"}).status_code == 404
    assert t.get("/concierge/api/inbox", headers={"Tailscale-Funnel-Request": "?1"}).status_code == 401
    assert t.get("/concierge/api/inbox", headers={"X-PDC-Zone": "public"}).status_code == 401
    assert local_client(main).get("/health", headers={"Tailscale-Funnel-Request": "?1"}).status_code == 404


def test_public_session_not_valid_in_tailnet_or_other_zone(server):
    main, _ = server()
    p = public_client(main)
    login(p)
    stranger = tailnet_client(main, "fremd@example.org")
    stranger.cookies.set("__Host-pdc-ts", p.cookies["__Host-pdc-pub"])
    stranger.cookies.set("__Host-pdc-pub", p.cookies["__Host-pdc-pub"])
    assert stranger.get("/auth/session").status_code == 403


def test_without_public_port_no_public_zone(server):
    main, _ = server(PDC_PUBLIC_PORT=None)
    c = public_client(main)
    del c.headers["Tailscale-Funnel-Request"]
    assert c.get("/").status_code == 403
    assert local_client(main).get("/health").json()["web"]["public"] is False


def test_security_headers(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    for r in (c.get("/login"), c.get("/auth/login.js"), c.get("/concierge/api/inbox"),
              tailnet_client(main).get("/concierge/")):
        assert r.headers["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert r.headers["cache-control"] == "no-store"


def test_public_csrf(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    h = csrf(c)
    assert c.post("/concierge/api/task-text", content="x").status_code == 403
    assert c.post("/concierge/api/task-text", content="x", headers={**h, "Sec-Fetch-Site": "same-site"}).status_code == 403
    assert c.post("/concierge/api/task-text", content="x",
                  headers={**h, "Origin": f"https://testserver:{PUBLIC_PORT}"}).status_code == 200


def test_device_api_in_tailnet_unchanged(server):
    main, _ = server()
    t = tailnet_client(main)
    assert t.post("/task-text", content="x", headers={"X-Token": TOKEN}).status_code == 200
    assert t.get("/inbox").status_code == 401   # Geräte-API braucht weiter das Token
    assert local_client(main).post("/internal/cards", content="Hallo",
                                   headers={"X-Card-Token": CARD_TOKEN}).status_code == 200


# ---------- Sitzungen (GitHub, öffentlich) ----------

def test_logout_ends_only_this_session(server):
    main, _ = server()
    mac, phone = public_client(main), public_client(main, ip="203.0.113.8")
    login(mac)
    login(phone)
    old = mac.cookies["__Host-pdc-pub"]
    r = mac.post("/auth/logout", headers=csrf(mac))
    assert r.status_code == 200 and "max-age=0" in r.headers["set-cookie"].lower()
    stale = public_client(main)
    stale.cookies.set("__Host-pdc-pub", old)
    assert stale.get("/auth/session").status_code == 401
    assert phone.get("/auth/session").status_code == 200


def test_logout_all_via_not_before(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    secret = c.cookies["__Host-pdc-pub"]
    main2, _ = server(PDC_WEB_SESSIONS_NOT_BEFORE=str(time.time() + 1))
    c2 = public_client(main2)
    c2.cookies.set("__Host-pdc-pub", secret)
    assert c2.get("/auth/session").status_code == 401
    assert local_client(main2).get("/health").json()["web"]["sessions"] == 0


def test_events_stream_ends_after_logout(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    secret = c.cookies["__Host-pdc-pub"]
    t0 = time.time()
    with c.stream("GET", "/concierge/api/events") as r:
        assert r.status_code == 200
        main.WEB.delete_session(secret)
        body = "".join(r.iter_text())
    assert "retry: 3000" in body
    assert time.time() - t0 < 5


def test_health_web(server):
    main, _ = server()
    login(public_client(main))
    web = local_client(main).get("/health").json()["web"]
    assert web["sessions"] == 1 and web["public"] is True and web["tailnet"] == "tailscale"
    assert web["github"]["active"] is True and "password" not in web


def test_ipv6_by_prefix_and_unknown_source():
    assert webauth.source_key("public", "2001:db8:1:2:aaaa::1", None) == "pub:2001:db8:1:2::/64"
    assert webauth.source_key("public", "::ffff:198.51.100.1", None) == "pub:198.51.100.1"
    assert webauth.source_key("public", "1.2.3.4, 198.51.100.1", None) == "pub:198.51.100.1"
    assert webauth.source_key("public", "kaputt", None) == "pub:unbekannt"
    assert webauth.source_key("tailnet", "100.64.0.5", "Nutzer@Example.org") == "ts:nutzer@example.org"


def test_cli_password_commands_gone(capsys):
    assert webauth._cli(["webauth.py", "hash"]) == 1
    assert webauth._cli(["webauth.py", "new"]) == 1
    assert "entfällt" in capsys.readouterr().err


# ---------- Bestätigung für den Broker (Step-up per GitHub) ----------

NONCE = "N" * 40


def test_internal_stepup_only_local(server):
    main, _ = server()
    assert tailnet_client(main).get("/internal/github-stepup").status_code == 403
    assert public_client(main).get("/internal/github-stepup").status_code == 404
    r = local_client(main).get("/internal/github-stepup", params={"nonce": NONCE})
    assert r.json() == {"ready": True, "confirmed": None}
    main, _ = server(PDC_GITHUB_CREDENTIAL_FILE=None)
    assert local_client(main).get("/internal/github-stepup").json()["ready"] is False


@pytest.mark.parametrize("age,ok", [(10, True), (webauth.STEPUP_TTL + 5, False)])
def test_stepup_once_and_fresh(server, monkeypatch, age, ok):
    main, _ = server()
    t = [1_800_000_000.0]
    monkeypatch.setattr(main.WEB, "now", lambda: t[0])
    main.WEB.record_stepup(main.WEB._id(NONCE), OWNER_ID)
    t[0] += age
    first = local_client(main).get("/internal/github-stepup", params={"nonce": NONCE}).json()["confirmed"]
    assert bool(first) is ok
    assert local_client(main).get("/internal/github-stepup", params={"nonce": NONCE}).json()["confirmed"] is None


def test_stepup_only_owner(server):
    main, _ = server()
    main.WEB.record_stepup(main.WEB._id(NONCE), OWNER_ID + 1)
    assert local_client(main).get("/internal/github-stepup", params={"nonce": NONCE}).json()["confirmed"] is None


def test_account_tag_stable():
    assert ghauth.account_tag(OWNER_ID) == ghauth.account_tag(OWNER_ID)
