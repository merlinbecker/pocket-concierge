"""Spec 015: Anmeldung über GitHub (OAuth App) mit einer GitHub-Attrappe (httpx.MockTransport, kein Netz)."""
import json
import logging
import os
import sqlite3
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from conftest import LOGIN, csrf, local_client, public_client, tailnet_client

import ghauth

ORIGIN = "https://knoten.example.invalid"
CLIENT_ID = "Ov23liTESTCLIENT"
SECRET = "TEST-SECRET-0123456789abcdef"
ALLOWED = 4242
TOKEN_PREFIX = "gho_TESTTOKEN"
CODE_PREFIX = "TESTCODE"


class FakeGitHub:
    """Autorisieren (Code ausgeben), Token-Tausch mit PKCE-Prüfung, GET /user, Widerruf."""

    def __init__(self):
        self.user = {"id": ALLOWED, "login": "erlaubt", "two_factor_authentication": True}
        self.codes = {}           # code → challenge
        self.exchanges = []       # Formulardaten der Token-Tausche
        self.revoked = []
        self.issued = []
        self.fail = set()         # "token", "user", "revoke"
        self.n = 0

    def authorize(self, location: str) -> tuple[str, str]:
        """Wie GitHub nach „Authorize“: (code, state) für die Weiterleitung von /auth/github/start."""
        params = parse_qs(urlsplit(location).query)
        self.n += 1
        code = f"{CODE_PREFIX}{self.n}"
        self.codes[code] = params["code_challenge"][0]
        return code, params["state"][0]

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == ghauth.TOKEN_URL and request.method == "POST":
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            self.exchanges.append(form)
            if "token" in self.fail:
                return httpx.Response(500)
            challenge = self.codes.pop(form.get("code"), None)
            ok = (challenge and form.get("client_secret") == SECRET and form.get("client_id") == CLIENT_ID
                  and form.get("redirect_uri") == ORIGIN + "/auth/github/callback"
                  and ghauth.challenge_for(form.get("code_verifier", "")) == challenge)
            if not ok:
                return httpx.Response(200, json={"error": "bad_verification_code"})
            token = f"{TOKEN_PREFIX}{self.n}"
            self.issued.append(token)
            return httpx.Response(200, json={"access_token": token, "token_type": "bearer", "scope": "read:user"})
        if url == ghauth.API + "/user":
            if "user" in self.fail:
                return httpx.Response(502)
            assert request.headers["authorization"].startswith(f"Bearer {TOKEN_PREFIX}")
            return httpx.Response(200, json=self.user)
        if url == f"{ghauth.API}/applications/{CLIENT_ID}/token" and request.method == "DELETE":
            if "revoke" in self.fail:
                return httpx.Response(500)
            assert request.headers["authorization"].startswith("Basic ")
            self.revoked.append(json.loads(request.content)["access_token"])
            return httpx.Response(204)
        return httpx.Response(404)


@pytest.fixture
def github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(ghauth, "TRANSPORT", httpx.MockTransport(fake.handler))
    return fake


def write_creds(path, allowed=ALLOWED, mode=0o600, extra=""):
    path.write_text(f"# Test\nPDC_GITHUB_CLIENT_ID={CLIENT_ID}\nPDC_GITHUB_CLIENT_SECRET='{SECRET}'\n"
                    f"PDC_GITHUB_ALLOWED_ID={allowed}\n{extra}")
    os.chmod(path, mode)
    return path


@pytest.fixture
def gh_server(server, tmp_path):
    """Server im Modus both mit gültiger Credential-Datei."""
    creds = write_creds(tmp_path / "github-oauth")

    def make(**env):
        base = {"PDC_GITHUB_CREDENTIAL_FILE": str(creds), "PDC_WEB_ORIGIN": ORIGIN}
        base.update(env)
        return server(**base)
    make.creds = creds
    return make


def start(c, nxt=None):
    r = c.get("/auth/github/start", params={"next": nxt} if nxt else None, follow_redirects=False)
    assert r.status_code == 302, r.text
    return r


def full_login(c, github, nxt=None):
    r = start(c, nxt)
    code, state = github.authorize(r.headers["location"])
    return c.get("/auth/github/callback", params={"code": code, "state": state}, follow_redirects=False)


def fehler(r):
    assert r.status_code == 302, r.text
    loc = r.headers["location"]
    assert loc.startswith("/login?fehler="), loc
    return loc.split("=", 1)[1]


def session_cookie(r, name):
    return [h for h in r.headers.get_list("set-cookie") if h.startswith(name + "=") and "Max-Age=0" not in h]


# ---------- US1: Anmeldung ----------

def test_start_redirect_has_state_pkce_and_fixed_redirect(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    r = start(c)
    loc = urlsplit(r.headers["location"])
    assert f"{loc.scheme}://{loc.netloc}{loc.path}" == ghauth.AUTHORIZE_URL
    p = {k: v[0] for k, v in parse_qs(loc.query).items()}
    assert p["client_id"] == CLIENT_ID and p["scope"] == "read:user"
    assert p["redirect_uri"] == ORIGIN + "/auth/github/callback"   # nie aus Host
    assert p["code_challenge_method"] == "S256" and len(p["code_challenge"]) == 43
    assert len(p["state"]) >= 43 and p["allow_signup"] == "false"
    cookie = r.headers["set-cookie"]
    for attr in ("__Host-pdc-oauth=", "HttpOnly", "Secure", "SameSite=lax", "Path=/", "Max-Age=600"):
        assert attr.lower() in cookie.lower(), attr
    assert p["state"] not in cookie and SECRET not in r.text + str(r.headers)


def test_host_header_does_not_change_redirect_uri(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    r = c.get("/auth/github/start", headers={"Host": "evil.example"}, follow_redirects=False)
    assert "redirect_uri=https%3A%2F%2Fknoten.example.invalid%2Fauth%2Fgithub%2Fcallback" in r.headers["location"]


def test_login_public_ok_token_revoked(gh_server, github, caplog):
    caplog.set_level(logging.INFO)
    main, _ = gh_server()
    c = public_client(main)
    r = full_login(c, github, "/concierge/")
    assert r.status_code == 200 and 'url=/concierge/' in r.text
    cookie = session_cookie(r, "__Host-pdc-pub")[0]
    for attr in ("HttpOnly", "Secure", "SameSite=strict", "Path=/", "Max-Age=604800"):   # 7 Tage
        assert attr.lower() in cookie.lower(), attr
    assert github.revoked == github.issued and len(github.issued) == 1
    assert github.exchanges[0]["code_verifier"]
    assert c.get("/auth/session").status_code == 200
    assert 'id="screen"' in c.get("/concierge/").text
    assert c.get("/login", follow_redirects=False).status_code == 302   # schon angemeldet
    health = local_client(main).get("/health").json()["web"]
    assert health["github"]["active"] is True and health["github"]["probed"] > 0
    assert health["github"]["logins"]["public"]["two_fa"] is True
    assert "Login über GitHub" in caplog.text


def test_login_tailnet_separate_cookie(gh_server, github):
    main, _ = gh_server()
    t = tailnet_client(main)
    r = full_login(t, github)
    assert session_cookie(r, "__Host-pdc-ts") and not session_cookie(r, "__Host-pdc-pub")
    assert 'url=/"' in r.text
    assert t.get("/auth/session").json()["entrance"] == "tailnet"
    # Dieselbe Sitzung gilt nicht in der öffentlichen Zone, auch nicht unter dem Namen der anderen Zone
    secret = t.cookies.get("__Host-pdc-ts")
    p = public_client(main)
    p.cookies.set("__Host-pdc-pub", secret)
    assert p.get("/auth/session").status_code == 401


@pytest.mark.parametrize("nxt", ["//evil.example/x", "https://evil.example/", "/\\evil.example", "/login?x=1",
                                 "/auth/github/start", "/ leer", "/a\tb", "x", "/" + "a" * 2100])
def test_next_only_own_paths(gh_server, github, nxt):
    main, _ = gh_server()
    c = public_client(main)
    r = full_login(c, github, nxt)
    assert r.status_code == 200 and 'url=/"' in r.text, nxt


def test_next_is_escaped(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    r = full_login(c, github, '/seite"><script>x</script>')
    assert "<script>x" not in r.text and "&quot;&gt;&lt;script&gt;" in r.text


# ---------- US2: fremde und unsichere Konten ----------

def test_wrong_id_no_session(gh_server, github, caplog):
    caplog.set_level(logging.INFO)
    github.user = {"id": 999, "login": "fremd", "two_factor_authentication": True}
    main, _ = gh_server()
    c = public_client(main)
    r = full_login(c, github)
    assert fehler(r) == "konto" and not session_cookie(r, "__Host-pdc-pub")
    assert github.revoked == github.issued   # auch bei Ablehnung widerrufen
    assert c.get("/auth/session").status_code == 401
    assert "fremdes Konto id=999 login=fremd" in caplog.text
    assert str(ALLOWED) not in caplog.text


def test_id_as_string_or_bool_rejected(gh_server, github):
    main, _ = gh_server()
    for uid in (str(ALLOWED), True, None):
        github.user = {"id": uid, "two_factor_authentication": True}
        assert fehler(full_login(public_client(main), github)) == "konto", uid


def test_2fa_off_rejected(gh_server, github):
    github.user = {**github.user, "two_factor_authentication": False}
    main, _ = gh_server()
    c = public_client(main)
    assert fehler(full_login(c, github)) == "2fa"
    assert c.get("/auth/session").status_code == 401


def test_2fa_missing_always_rejected(gh_server, github):
    github.user = {"id": ALLOWED, "login": "erlaubt"}
    main, _ = gh_server()
    assert fehler(full_login(public_client(main), github)) == "2fa-fehlt"
    write_creds(gh_server.creds, extra="PDC_GITHUB_REQUIRE_2FA=0\n")
    main, _ = gh_server()
    assert fehler(full_login(public_client(main), github)) == "2fa-fehlt"   # Vorgabe: ohne Angabe nie


def test_2fa_check_switchable(gh_server, github):
    write_creds(gh_server.creds, extra="PDC_GITHUB_REQUIRE_2FA=0\n")
    github.user = {**github.user, "two_factor_authentication": False}
    main, _ = gh_server()
    c = public_client(main)
    assert full_login(c, github).status_code == 200
    assert c.get("/auth/session").status_code == 200


# ---------- state, PKCE, Cookie ----------

def test_state_mismatch_no_exchange(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    code, _state = github.authorize(start(c).headers["location"])
    r = c.get("/auth/github/callback", params={"code": code, "state": "falsch"}, follow_redirects=False)
    assert fehler(r) == "abgelaufen" and github.exchanges == []


def test_state_missing_no_exchange(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    code, _ = github.authorize(start(c).headers["location"])
    assert fehler(c.get("/auth/github/callback", params={"code": code}, follow_redirects=False)) == "abgelaufen"
    assert github.exchanges == []


def test_callback_without_cookie_other_browser(gh_server, github):
    main, _ = gh_server()
    code, state = github.authorize(start(public_client(main)).headers["location"])
    other = public_client(main, ip="203.0.113.99")
    r = other.get("/auth/github/callback", params={"code": code, "state": state}, follow_redirects=False)
    assert fehler(r) == "abgelaufen" and github.exchanges == []


def test_flow_only_once(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    r = start(c)
    flow_cookie = c.cookies.get("__Host-pdc-oauth")
    code, state = github.authorize(r.headers["location"])
    assert c.get("/auth/github/callback", params={"code": code, "state": state}, follow_redirects=False).status_code == 200
    c.cookies.set("__Host-pdc-oauth", flow_cookie)
    r = c.get("/auth/github/callback", params={"code": code, "state": state}, follow_redirects=False)
    assert fehler(r) == "abgelaufen" and len(github.exchanges) == 1


def test_flow_expires_after_10_minutes(gh_server, github, monkeypatch):
    main, _ = gh_server()
    t = [1_800_000_000.0]
    monkeypatch.setattr(main.WEB, "now", lambda: t[0])
    c = public_client(main)
    code, state = github.authorize(start(c).headers["location"])
    t[0] += 601
    r = c.get("/auth/github/callback", params={"code": code, "state": state}, follow_redirects=False)
    assert fehler(r) == "abgelaufen" and github.exchanges == []


def test_flow_bound_to_zone(gh_server, github):
    """Start im Tailnet, Rückruf über die öffentliche Zone (mit dem Cookie): abgelehnt."""
    main, _ = gh_server()
    t = tailnet_client(main)
    code, state = github.authorize(start(t).headers["location"])
    p = public_client(main)
    p.cookies.set("__Host-pdc-oauth", t.cookies.get("__Host-pdc-oauth"))
    r = p.get("/auth/github/callback", params={"code": code, "state": state}, follow_redirects=False)
    assert fehler(r) == "abgelaufen" and github.exchanges == []


def test_pkce_verifier_must_match(gh_server, github):
    """Die Attrappe prüft S256(verifier) == challenge; ein fremder Code (andere Challenge) scheitert."""
    main, _ = gh_server()
    c = public_client(main)
    r1 = start(c)
    _, state = github.authorize(r1.headers["location"])
    other = public_client(main, ip="203.0.113.50")
    code_other, _ = github.authorize(start(other).headers["location"])   # Code zu einer anderen Challenge
    r = c.get("/auth/github/callback", params={"code": code_other, "state": state}, follow_redirects=False)
    assert fehler(r) == "github" and github.issued == []


def test_user_cancelled(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    _, state = github.authorize(start(c).headers["location"])
    r = c.get("/auth/github/callback", params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert fehler(r) == "abgebrochen" and github.exchanges == []


# ---------- GitHub-Fehler, Widerruf, Geheimnisse ----------

def test_github_down(gh_server, github):
    main, _ = gh_server()
    github.fail = {"token"}
    c = public_client(main)
    assert fehler(full_login(c, github)) == "github"
    github.fail = {"user"}
    c = public_client(main)
    assert fehler(full_login(c, github)) == "github"
    assert github.revoked == github.issued and len(github.issued) == 1   # Token trotzdem widerrufen


def test_revoke_fails_login_still_ok(gh_server, github, caplog):
    main, _ = gh_server()
    github.fail = {"revoke"}
    c = public_client(main)
    assert full_login(c, github).status_code == 200
    assert "nicht widerrufen" in caplog.text


def test_existing_sessions_survive_github_outage(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    full_login(c, github)
    github.fail = {"token", "user", "revoke"}
    assert fehler(full_login(public_client(main, ip="203.0.113.8"), github)) == "github"
    assert c.get("/auth/session").status_code == 200


def test_no_secrets_in_logs_db_responses(gh_server, github, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    main, _ = gh_server()
    bodies = []
    for user in ({"id": ALLOWED, "two_factor_authentication": True}, {"id": 1, "login": "x"},
                 {"id": ALLOWED, "two_factor_authentication": False}):
        github.user = user
        c = public_client(main)
        r = full_login(c, github)
        bodies.append(r.text + str(r.headers))
        bodies.append(json.dumps(local_client(main).get("/health").json()))
    github.fail = {"user", "revoke"}
    r = full_login(public_client(main), github)
    bodies.append(r.text + str(r.headers))
    db = sqlite3.connect(tmp_path / "data" / "pdc.db")
    dump = "\n".join(db.iterdump())
    haystack = caplog.text + "\n".join(bodies) + dump
    for secret in [SECRET, TOKEN_PREFIX, CODE_PREFIX, CLIENT_ID]:
        assert secret not in haystack, secret


def test_config_repr_hides_secret():
    cfg, _ = ghauth.make_config({"PDC_GITHUB_CLIENT_ID": "a", "PDC_GITHUB_CLIENT_SECRET": SECRET,
                                 "PDC_GITHUB_ALLOWED_ID": "1"}, ORIGIN)
    assert SECRET not in repr(cfg)


# ---------- Bremse ----------

def test_starts_rate_limited(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    for _ in range(10):
        start(c)
    assert fehler(c.get("/auth/github/start", follow_redirects=False)) == "gesperrt"
    assert start(public_client(main, ip="198.51.100.1"))   # andere Quelle frei


def test_failed_callbacks_count_for_brake(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    for _ in range(5):
        c.get("/auth/github/callback", params={"code": "x", "state": "y"}, follow_redirects=False)
    assert fehler(c.get("/auth/github/start", follow_redirects=False)) == "gesperrt"
    assert fehler(c.get("/auth/github/callback", params={"code": "x", "state": "y"},
                        follow_redirects=False)) == "gesperrt"


# ---------- Nur GitHub öffentlich, kein Passwort (Nachtrag Spec 015 vom 2026-11-30) ----------

def test_methods_github_only(gh_server, github):
    main, _ = gh_server()
    assert public_client(main).get("/auth/methods").json() == {"github": True, "password": False,
                                                               "github_missing": False}


def test_password_login_gone(gh_server, github):
    main, _ = gh_server(PDC_WEB_PASSWORD_HASH="$argon2id$v=19$m=8,t=1,p=1$x$y", PDC_WEB_LOGIN_MODE="password")
    for c in (public_client(main), tailnet_client(main)):
        r = c.post("/auth/login", json={"password": "x" * 30}, headers={"X-PDC-CSRF": "login"})
        assert r.status_code == 410
    assert main.OLD_LOGIN_SETTINGS == ["PDC_WEB_LOGIN_MODE", "PDC_WEB_PASSWORD_HASH"]
    assert main.github_config() is not None   # alter Modus „password“ schaltet GitHub nicht mehr ab


def test_old_password_sessions_dropped(gh_server, github, tmp_path):
    main, _ = gh_server()
    main.q("INSERT INTO web_sessions (id_hash, created, expires, last_used, entrance, pw_tag, origin) "
           "VALUES ('alt', 1, 9e12, 1, 'public', 'x', 'password')")
    main, _ = gh_server()
    assert not main.q("SELECT 1 FROM web_sessions WHERE origin='password'")


def test_without_credentials_public_closed(gh_server, github):
    """Ohne gültige GitHub-Zugangsdaten ist der öffentliche Eingang zu: 404, nur die Anmeldeseite sagt es."""
    main, _ = gh_server(PDC_GITHUB_CREDENTIAL_FILE="/nicht/da")
    c = public_client(main)
    assert c.get("/auth/methods").json() == {"github": False, "password": False, "github_missing": True}
    assert c.get("/login").status_code == 200
    for path in ("/", "/concierge/", "/concierge/api/inbox", "/auth/session", "/auth/github/start",
                 "/auth/github/callback", "/web/inbox"):
        assert c.get(path, follow_redirects=False).status_code == 404, path
    assert c.get("/auth/check").status_code == 401
    assert c.post("/auth/login", json={"password": "x"}, headers={"X-PDC-CSRF": "login"}).status_code == 404
    # im Tailnet geht es ohne GitHub weiter (Tailscale-Identität)
    assert tailnet_client(main).get("/concierge/api/inbox").status_code == 200


def test_allowed_id_change_ends_sessions_without_restart(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    full_login(c, github)
    assert c.get("/auth/session").status_code == 200
    write_creds(gh_server.creds, allowed=ALLOWED + 1)
    os.utime(gh_server.creds, ns=(1, 1))
    assert c.get("/auth/session").status_code == 401


def test_credential_file_readable_by_others_rejected(gh_server, github):
    os.chmod(gh_server.creds, 0o644)
    main, _ = gh_server()
    assert public_client(main).get("/auth/methods").json()["github"] is False
    assert "lesbar" in main.GITHUB.problem


def test_credentials_from_systemd_directory(server, tmp_path, github):
    d = tmp_path / "creds"
    d.mkdir()
    write_creds(d / "github-oauth", extra=f"PDC_WEB_ORIGIN={ORIGIN}\n", mode=0o400)
    main, _ = server(PDC_GITHUB_CREDENTIAL_FILE=None, CREDENTIALS_DIRECTORY=str(d))
    c = public_client(main)
    assert full_login(c, github).status_code == 200


@pytest.mark.parametrize("origin", ["", "http://knoten.example.invalid", "https://x.example/pfad", "knoten"])
def test_origin_must_be_https_without_path(gh_server, github, origin):
    main, _ = gh_server(PDC_WEB_ORIGIN=origin)
    assert public_client(main).get("/auth/methods").json()["github"] is False


def test_github_session_7_days_absolute(gh_server, github, monkeypatch):
    main, _ = gh_server()
    t = [1_800_000_000.0]
    monkeypatch.setattr(main.WEB, "now", lambda: t[0])
    c = public_client(main)
    full_login(c, github)
    t[0] += 7 * 86400 - 60
    assert c.get("/auth/session").status_code == 200
    t[0] += 120
    assert c.get("/auth/session").status_code == 401


def test_logout_needs_csrf(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    full_login(c, github)
    assert c.post("/auth/logout").status_code == 403
    assert c.post("/auth/logout", headers={**csrf(c), "Origin": "https://evil.example"}).status_code == 403
    assert c.post("/auth/logout", headers=csrf(c)).status_code == 200
    assert c.get("/auth/session").status_code == 401


# ---------- Zonen: Fälschung von außen ----------

def test_forged_identity_on_public_entrance_stays_public(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    c.headers.update({"Tailscale-User-Login": LOGIN, "X-PDC-Zone": "tailnet", "tailscale_user_login": LOGIN})
    r = full_login(c, github)
    assert session_cookie(r, "__Host-pdc-pub") and not session_cookie(r, "__Host-pdc-ts")
    assert c.get("/auth/session").json()["entrance"] == "public"
    assert c.get("/inbox").status_code == 404   # Geräte-API bleibt zu


def test_github_endpoints_not_on_local_entrance(gh_server, github):
    main, _ = gh_server(PDC_ALLOW_LOCAL="1")
    c = local_client(main)
    assert c.get("/auth/github/start", follow_redirects=False).status_code == 404


# ---------- Spec 060: Rückruf fremder Anmeldedienste ohne Strict-Cookie ----------

RUECKRUF = "/broker/oauth/rueckruf?code=" + "c" * 900 + "&state=s0-_.~"
NAV = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8", "Sec-Fetch-Mode": "navigate"}


def weiter(c, uri, site=None, method="GET", accept=True):
    """Wie @pdc_login der Frontdoor: /auth/check meldete 401, nginx reicht die Adresse als X-Original-URI weiter."""
    headers = dict(NAV) if accept else {}
    headers["X-Original-URI"] = uri
    if site:
        headers["Sec-Fetch-Site"] = site
    return c.request(method, "/auth/weiter", headers=headers, follow_redirects=False)


def test_cross_site_callback_gets_same_origin_page(gh_server, github):
    """Rücksprung vom Dienst: Zwischenseite auf derselben Herkunft zur selben Adresse samt Query (ohne 302)."""
    main, _ = gh_server()
    for c in (public_client(main), tailnet_client(main)):
        r = weiter(c, RUECKRUF, "cross-site")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        url = RUECKRUF.replace("&", "&amp;")
        assert f'content="0;url={url}"' in r.text and f'href="{url}"' in r.text


def test_same_origin_without_session_keeps_query_for_login(gh_server, github):
    """Nach der Zwischenseite ohne Sitzung (abgelaufen): Anmeldung, next kodiert samt code und state."""
    main, _ = gh_server()
    c = public_client(main)
    r = weiter(c, RUECKRUF, "same-origin")
    assert r.status_code == 302
    loc = r.headers["location"]
    assert loc.startswith("/login?next=%2Fbroker%2Foauth%2Frueckruf%3Fcode%3Dccc") and "%26state%3Ds0-_.~" in loc
    nxt = parse_qs(urlsplit(loc).query)["next"][0]
    assert nxt == RUECKRUF
    # … und nach dem Login über GitHub zurück zur vollständigen Adresse
    r = full_login(c, github, nxt)
    assert r.status_code == 200 and "url=" + RUECKRUF.replace("&", "&amp;") + '"' in r.text


def test_cross_site_other_paths_still_go_to_login(gh_server, github):
    """Nur Rückrufpfade bekommen die Zwischenseite; sonst bleibt Strict wirksam (Anmeldung)."""
    main, _ = gh_server()
    c = public_client(main)
    for uri in ("/concierge/", "/broker/", "/broker/api/x?a=1", "/broker/oauth/rueckruf/../api"):
        r = weiter(c, uri, "cross-site")
        assert r.status_code == 302 and r.headers["location"].startswith("/login?next="), uri
    r = weiter(c, "/", "cross-site")
    assert r.status_code == 302 and r.headers["location"] == "/login"


@pytest.mark.parametrize("uri", ["//evil.example/broker/oauth/rueckruf", "https://evil.example/",
                                 "/broker/oauth/rueckruf?x=\"><script>", "/\\evil", ""])
def test_relay_only_own_paths(gh_server, github, uri):
    main, _ = gh_server()
    r = weiter(public_client(main), uri, "cross-site")
    if r.status_code == 200:
        assert "<script>" not in r.text and "evil" not in r.text
    else:
        assert r.status_code == 302 and r.headers["location"] == "/login", uri


def test_no_navigation_is_401(gh_server, github):
    main, _ = gh_server()
    c = public_client(main)
    assert weiter(c, RUECKRUF, "cross-site", accept=False).status_code == 401
    r = weiter(c, RUECKRUF, "cross-site", method="POST")
    assert r.status_code == 401 and r.text == "Anmeldung noetig\n"


def test_relay_open_when_public_closed(gh_server, github):
    """Ohne GitHub-Zugangsdaten ist /auth/weiter wie /login offen (sonst 404 statt Anmeldeseite)."""
    main, _ = gh_server(PDC_GITHUB_CREDENTIAL_FILE="/nicht/da")
    r = weiter(public_client(main), "/concierge/", "same-origin")
    assert r.status_code == 302 and r.headers["location"].startswith("/login?next=")
