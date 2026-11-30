"""Spec 008: Login, Sitzungen, CSRF, Bremse und Trennung der Eingänge."""
import json
import threading
import time

import pytest
from conftest import (CARD_TOKEN, HASH, LOGIN, PASSWORD, PUBLIC_PORT, TOKEN, csrf, local_client, login,
                      public_client, tailnet_client)

import webauth

DEVICE_PATHS = [("GET", "/inbox"), ("GET", "/events?once=1"), ("POST", "/task-text"), ("POST", "/interaction"),
                ("PUT", "/rec/r1/chunk/0"), ("GET", "/rec/r1"), ("POST", "/rec/r1/done"), ("GET", "/assets/x.png")]
INTERNAL_PATHS = [("GET", "/health"), ("POST", "/internal/cards"), ("GET", "/internal/anything"),
                  ("GET", "/docs"), ("GET", "/openapi.json"), ("GET", "/favicon.ico")]
SPOOF = {"Tailscale-User-Login": LOGIN, "Tailscale-User-Name": "x", "tailscale_user_login": LOGIN,
         "X-Token": TOKEN, "X-Card-Token": CARD_TOKEN, "Forwarded": "for=127.0.0.1", "Host": "127.0.0.1"}


class Clock:
    def __init__(self, main, monkeypatch, t=1_800_000_000.0):
        self.t = t
        monkeypatch.setattr(main.WEB, "now", lambda: self.t)

    def tick(self, s):
        self.t += s


@pytest.fixture
def clock_for(monkeypatch):
    return lambda main: Clock(main, monkeypatch)


# ---------- US1: Login ----------

def test_without_session_only_login_page(server):
    main, _ = server()
    c = public_client(main)
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/login"
    r = c.get("/concierge/", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/login?next=/concierge/"
    r = c.get("/login")
    assert r.status_code == 200 and 'id="login-form"' in r.text and "screen" not in r.text
    assert c.get("/index.html").text == r.text   # alte Adresse → /concierge/ → Anmeldung
    assert c.get("/auth/login.js").status_code == 200 and c.get("/auth/style.css").status_code == 200
    for path in ("/concierge/app.js", "/concierge/render.js", "/concierge/style.css", "/auth/home.js",
                 "/concierge/api/inbox", "/auth/session", "/concierge/api/events?once=1"):
        assert c.get(path).status_code == 401, path


def test_login_ok_and_web_ui_works(server):
    main, _ = server()
    c = public_client(main)
    r = login(c)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    for attr in ("__Host-pdc-pub=", "HttpOnly", "Secure", "SameSite=strict", "Path=/", "Max-Age=2592000"):
        assert attr.lower() in cookie.lower(), attr
    assert "Domain" not in cookie
    assert 'id="screen"' in c.get("/concierge/").text
    assert 'href="/concierge/"' in c.get("/").text
    assert c.get("/concierge/app.js").status_code == 200
    h = csrf(c)
    job = c.post("/concierge/api/task-text", content="Hallo", headers=h).json()["job"]
    main.process_next()
    cards = c.get("/concierge/api/inbox").json()["cards"]
    assert cards[-1]["job"] == job and cards[-1]["title"] == "Echo"
    body = c.get("/concierge/api/events?once=1").text
    assert f'"job": "{job}"' in body


def test_wrong_password_no_session(server):
    main, _ = server()
    c = public_client(main)
    r = login(c, "falsch-falsch-falsch-falsch")
    assert r.status_code == 401 and r.json()["detail"] == "Anmeldung fehlgeschlagen"
    assert "set-cookie" not in r.headers
    assert c.get("/auth/session").status_code == 401


def test_new_session_id_on_each_login(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    first = c.cookies["__Host-pdc-pub"]
    login(c)
    second = c.cookies["__Host-pdc-pub"]
    assert first != second
    old = public_client(main)
    old.cookies.set("__Host-pdc-pub", first)
    assert old.get("/auth/session").status_code == 401   # alte Kennung nach Login nicht weiter gültig


def test_session_expires(server, clock_for):
    main, _ = server(PDC_WEB_SESSION_DAYS="2")
    clock = clock_for(main)
    c = public_client(main)
    login(c)
    clock.tick(2 * 86400 - 10)
    assert c.get("/auth/session").status_code == 200
    clock.tick(20)
    assert c.get("/auth/session").status_code == 401
    assert 'id="login-form"' in c.get("/").text


def test_session_survives_restart_and_stored_hashed(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    secret = c.cookies["__Host-pdc-pub"]
    main2, _ = server()   # gleicher Datenordner, neuer Prozess
    c2 = public_client(main2)
    c2.cookies.set("__Host-pdc-pub", secret)
    assert c2.get("/auth/session").status_code == 200
    dump = "\n".join(main2.db.iterdump())
    assert secret not in dump and main2.WEB.csrf_for(secret) not in dump


def test_shorter_lifetime_applies_to_existing(server, clock_for):
    main, _ = server()
    c = public_client(main)
    login(c)
    secret = c.cookies["__Host-pdc-pub"]
    main2, _ = server(PDC_WEB_SESSION_DAYS="1")
    clock = clock_for(main2)
    clock.t = time.time() + 86400 + 60
    c2 = public_client(main2)
    c2.cookies.set("__Host-pdc-pub", secret)
    assert c2.get("/auth/session").status_code == 401


def test_missing_hash_fail_closed(server, caplog):
    for value in (None, "", "kein-hash", "$argon2id$kaputt"):
        main, _ = server(PDC_WEB_PASSWORD_HASH=value)
        for c in (public_client(main), tailnet_client(main)):
            assert 'id="login-form"' in c.get("/").text
            r = login(c)
            assert r.status_code == 503 and r.json()["detail"] == "Zugang nicht eingerichtet"
            assert c.get("/concierge/app.js").status_code == 401 and c.get("/concierge/api/inbox").status_code == 401
        assert local_client(main).get("/health").json()["web"]["password"] is False
        assert tailnet_client(main).get("/inbox", headers={"X-Token": TOKEN}).status_code == 200
    with caplog.at_level("WARNING"):
        with public_client(main):
            pass
    assert any("PDC_WEB_PASSWORD_HASH" in r.getMessage() for r in caplog.records)


def test_hash_in_quotes_accepted(server):
    main, _ = server(PDC_WEB_PASSWORD_HASH=f"'{HASH}'")
    assert login(public_client(main)).status_code == 200


# ---------- CSRF und Kopfzeilen ----------

def test_csrf_rejected(server):
    main, _ = server()
    c = public_client(main)
    assert c.post("/auth/login", json={"password": PASSWORD}).status_code == 403          # ohne X-PDC-CSRF
    assert login(c, **{"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert login(c, Origin="https://angreifer.example").status_code == 403
    assert login(c, Origin="null").status_code == 403
    assert login(c, Origin=f"https://testserver:{PUBLIC_PORT}", **{"Sec-Fetch-Site": "same-origin"}).status_code == 200
    h = csrf(c)
    assert c.post("/concierge/api/task-text", content="x").status_code == 403
    assert c.post("/concierge/api/task-text", content="x", headers={"X-PDC-CSRF": "falsch"}).status_code == 403
    assert c.post("/concierge/api/task-text", content="x", headers={**h, "Sec-Fetch-Site": "same-site"}).status_code == 403
    assert c.post("/concierge/api/task-text", content="x", headers={**h, "Origin": "https://testserver"}).status_code == 403
    assert c.post("/auth/logout").status_code == 403
    assert c.post("/concierge/api/task-text", content="x", headers=h).status_code == 200


def test_security_headers(server):
    main, _ = server()
    c = public_client(main)
    for r in (c.get("/login"), c.get("/auth/login.js"), login(c), c.get("/concierge/api/inbox")):
        assert r.headers["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert r.headers["cache-control"] == "no-store"


def test_https_required_in_tailnet(server):
    main, _ = server()
    c = tailnet_client(main)
    del c.headers["X-Forwarded-Proto"]
    r = login(c)
    assert r.status_code == 400 and "HTTPS" in r.json()["detail"]


# ---------- US2: nur die Web-UI ist öffentlich ----------

def test_public_entrance_never_reaches_device_or_internal(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    for method, path in DEVICE_PATHS + INTERNAL_PATHS:
        for headers in ({}, SPOOF):
            r = c.request(method, path, headers=headers, content="x")
            assert r.status_code == 404, (method, path, headers)
            assert r.json() == {"detail": "Not Found"}


def test_spoofed_identity_on_public_unlocks_nothing(server):
    main, _ = server(PDC_ALLOW_LOCAL="1")
    c = public_client(main)
    r = c.get("/", headers={"Tailscale-User-Login": LOGIN})
    assert 'id="login-form"' in r.text
    assert c.get("/concierge/api/inbox", headers=SPOOF).status_code == 401
    # auch ohne Funnel-Kopfzeile: der Socket-Port entscheidet
    del c.headers["Tailscale-Funnel-Request"]
    assert c.get("/inbox", headers=SPOOF).status_code == 404


def test_funnel_header_on_private_port_counts_as_public(server):
    main, _ = server()
    c = tailnet_client(main)
    r = c.get("/inbox", headers={"X-Token": TOKEN, "Tailscale-Funnel-Request": "?1"})
    assert r.status_code == 404
    local = local_client(main)
    assert local.get("/health", headers={"Tailscale-Funnel-Request": "?1"}).status_code == 404


def test_public_session_not_valid_in_tailnet(server):
    main, _ = server()
    p = public_client(main)
    login(p)
    t = tailnet_client(main)
    t.cookies.set("__Host-pdc-ts", p.cookies["__Host-pdc-pub"])
    t.cookies.set("__Host-pdc-pub", p.cookies["__Host-pdc-pub"])
    assert t.get("/auth/session").status_code == 401


def test_device_api_in_tailnet_unchanged(server):
    main, _ = server()
    t = tailnet_client(main)
    assert t.post("/task-text", content="x", headers={"X-Token": TOKEN}).status_code == 200
    assert t.get("/inbox").status_code == 401
    assert t.get("/inbox", headers={"X-Token": TOKEN}).status_code == 200
    assert local_client(main).post("/internal/cards", content="Hallo",
                                   headers={"X-Card-Token": CARD_TOKEN}).status_code == 200


def test_without_public_port_no_public_zone(server):
    main, _ = server(PDC_PUBLIC_PORT=None)
    c = public_client(main)
    del c.headers["Tailscale-Funnel-Request"]
    assert c.get("/").status_code == 403   # ohne öffentlichen Socket: kein Eingang ohne Identität
    assert local_client(main).get("/health").json()["web"]["public"] is False


# ---------- US3: Bremse ----------

def test_lock_after_five_failures(server, clock_for, caplog):
    main, _ = server()
    clock = clock_for(main)
    c = public_client(main)
    with caplog.at_level("WARNING"):
        for _ in range(5):
            assert login(c, "falsch-falsch-falsch-falsch").status_code == 401
        r = login(c)   # richtiges Passwort, aber gesperrt: ohne Prüfung abgelehnt
    assert r.status_code == 429 and r.json()["detail"] == "Zu viele Versuche, bitte später erneut"
    assert 0 < int(r.headers["retry-after"]) <= 61
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "eingang=öffentlich" in text and "quelle=pub:203.0.113.7" in text and "stufe=1" in text
    assert "falsch-falsch" not in text and PASSWORD not in text and HASH not in text
    clock.tick(61)
    assert login(c).status_code == 200


def test_lock_doubles_up_to_24h(server, clock_for):
    main, _ = server()
    clock = clock_for(main)
    c = public_client(main)
    durations = []
    for _ in range(13):
        for _ in range(5):
            login(c, "falsch-falsch-falsch-falsch")
        r = login(c, "falsch-falsch-falsch-falsch")
        assert r.status_code == 429
        wait = int(r.headers["retry-after"])
        durations.append(wait)
        clock.tick(wait)
    assert durations[:4] == [61, 121, 241, 481]
    assert durations[-1] == 86401 and max(durations) == 86401


def test_success_resets_level(server, clock_for):
    main, _ = server()
    clock = clock_for(main)
    c = public_client(main)
    for _ in range(5):
        login(c, "falsch-falsch-falsch-falsch")
    clock.tick(61)
    assert login(c).status_code == 200
    for _ in range(5):
        login(c, "falsch-falsch-falsch-falsch")
    assert int(login(c).headers["retry-after"]) == 61


def test_other_source_unaffected(server):
    main, _ = server()
    bad = public_client(main, ip="198.51.100.9")
    for _ in range(6):
        login(bad, "falsch-falsch-falsch-falsch")
    assert login(bad).status_code == 429
    assert login(public_client(main, ip="203.0.113.50")).status_code == 200


def test_ipv6_by_prefix_and_unknown_source():
    assert webauth.source_key("public", "2001:db8:1:2:aaaa::1", None) == "pub:2001:db8:1:2::/64"
    assert webauth.source_key("public", "2001:db8:1:2:bbbb::9", None) == "pub:2001:db8:1:2::/64"
    assert webauth.source_key("public", "::ffff:198.51.100.1", None) == "pub:198.51.100.1"
    assert webauth.source_key("public", "1.2.3.4, 198.51.100.1", None) == "pub:198.51.100.1"
    assert webauth.source_key("public", "kaputt", None) == "pub:unbekannt"
    assert webauth.source_key("public", None, LOGIN) == "pub:unbekannt"
    assert webauth.source_key("tailnet", "100.64.0.5", "Nutzer@Example.org") == "ts:nutzer@example.org"


def test_unknown_source_is_one_shared_source(server):
    main, _ = server()
    a = public_client(main, ip="")
    b = public_client(main, ip="kein-ip")
    for _ in range(5):
        login(a, "falsch-falsch-falsch-falsch")
    assert login(b).status_code == 429


def test_global_brake_only_public_and_until_minute_end(server, clock_for):
    main, _ = server()
    clock = clock_for(main)
    clock.t = 1_800_000_000.0 - 1_800_000_000.0 % 60 + 5   # Sekunde 5 einer Minute
    c = public_client(main)
    login(c)
    h = csrf(c)
    for i in range(30):
        assert login(public_client(main, ip=f"198.51.100.{i + 1}"), "falsch-falsch-falsch-1").status_code == 401
    r = login(public_client(main, ip="203.0.113.99"))
    assert r.status_code == 429 and int(r.headers["retry-after"]) == 56
    assert c.post("/concierge/api/task-text", content="x", headers=h).status_code == 200      # Sitzung unberührt
    assert login(tailnet_client(main)).status_code == 200                           # Tailnet unberührt
    assert local_client(main).get("/health").json()["web"]["brake_last_hour"] is True
    clock.tick(56)
    assert login(public_client(main, ip="203.0.113.99")).status_code == 200


def test_tailnet_brake_per_login_separate(server):
    main, _ = server(PDC_ALLOWED_LOGINS=f"{LOGIN},zweite@example.org")
    t = tailnet_client(main)
    for _ in range(5):
        login(t, "falsch-falsch-falsch-falsch")
    assert login(t).status_code == 429
    assert login(tailnet_client(main, "zweite@example.org")).status_code == 200
    assert login(public_client(main)).status_code == 200


def test_locks_survive_restart_and_unlock(server):
    main, _ = server()
    c = public_client(main)
    for _ in range(5):
        login(c, "falsch-falsch-falsch-falsch")
    main2, _ = server()
    assert login(public_client(main2)).status_code == 429
    assert local_client(main2).get("/health").json()["web"]["locks"] == 1
    main3, _ = server(PDC_WEB_UNLOCK_AT=str(time.time()))
    assert login(public_client(main3)).status_code == 200


def test_parallel_attempts_are_serialized(server):
    main, _ = server()
    results = []

    def attempt(i):
        results.append(login(public_client(main, ip="198.51.100.77"), "falsch-falsch-falsch-falsch").status_code)

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(401) == 5 and results.count(429) == 7


# ---------- US4/US5: Widerruf und Abmelden ----------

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


def test_new_password_invalidates_sessions(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    secret = c.cookies["__Host-pdc-pub"]
    main2, _ = server(PDC_WEB_PASSWORD_HASH=webauth.hash_password("ein-ganz-anderes-passwort-42", fast=True))
    c2 = public_client(main2)
    c2.cookies.set("__Host-pdc-pub", secret)
    assert c2.get("/auth/session").status_code == 401
    assert login(c2).status_code == 401
    assert login(c2, "ein-ganz-anderes-passwort-42").status_code == 200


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


# ---------- US6: Tailnet ----------

def test_tailnet_needs_allowlist_and_login(server):
    main, _ = server()
    t = tailnet_client(main)
    assert 'id="login-form"' in t.get("/").text
    assert t.get("/concierge/api/inbox").status_code == 401
    r = login(t)
    assert r.status_code == 200 and "__Host-pdc-ts=" in r.headers["set-cookie"]
    assert t.get("/concierge/api/inbox").status_code == 200
    stranger = tailnet_client(main, "fremd@example.org")
    stranger.cookies.set("__Host-pdc-ts", t.cookies["__Host-pdc-ts"])
    assert stranger.get("/concierge/api/inbox").status_code == 403
    tagged = tailnet_client(main)
    del tagged.headers["Tailscale-User-Login"]
    tagged.cookies.set("__Host-pdc-ts", t.cookies["__Host-pdc-ts"])
    assert tagged.get("/concierge/api/inbox").status_code == 403


def test_health_web_stats(server):
    main, _ = server()
    c = public_client(main)
    login(c)
    web = local_client(main).get("/health").json()["web"]
    assert web == {"password": True, "public": True, "sessions": 1, "locks": 0, "brake_last_hour": False,
                   "mode": "password", "emergency": True,
                   "github": {"active": False, "ready": False,
                              "problem": "keine Zugangsdaten (Credential github-oauth fehlt)", "logins": {}}}
    assert HASH not in json.dumps(web)


# ---------- Kommandozeile ----------

def test_cli_hash_and_new(capsys, monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("kurz"))
    assert webauth._cli(["webauth.py", "hash"]) == 1
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    assert webauth._cli(["webauth.py", "hash"]) == 0
    out = capsys.readouterr().out.strip()
    assert out.startswith("$argon2id$") and PASSWORD not in out
    assert webauth._cli(["webauth.py", "new"]) == 0
    pw, h = capsys.readouterr().out.strip().splitlines()
    assert len(pw) == 27 and pw.count("-") == 3
    assert webauth.WebAuth(lambda *a: [], h).configured
    assert webauth._cli(["webauth.py"]) == 2
