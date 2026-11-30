"""Spec 017: weitere GitHub-Konten aus der Kontenliste des Brokers, Seitenrechte, /broker/ nur für den Eigentümer.

Platzhalter: Konto-IDs 4242 (Eigentümer, wie in test_github_login) und 5151/6161 (Gäste), keine echten Logins.
"""
import json
import os
import sqlite3

import pytest
from conftest import local_client, login, public_client, tailnet_client
from test_github_login import ALLOWED, ORIGIN, fehler, full_login, github, write_creds  # noqa: F401

import ghauth

GUEST = 5151
OTHER = 6161


def write_accounts(path, accounts, mode=0o600, stamp=None):
    path.write_text(json.dumps({"version": 1, "updated": 1, "accounts": accounts}))
    os.chmod(path, mode)
    if stamp is not None:   # mtime sicher ändern, auch bei grober Zeitauflösung
        os.utime(path, ns=(stamp, stamp))
    return path


OWNER = {"id": ALLOWED, "login": "beispiel-eigentuemer", "owner": True, "sites": "*"}


@pytest.fixture
def acc_server(server, tmp_path):
    """Server im Modus both; Credential-Datei mit PDC_GITHUB_ALLOWED_ID, daneben die Kontenliste."""
    creds = write_creds(tmp_path / "github-oauth")
    accounts = tmp_path / "github-accounts"

    def make(**env):
        base = {"PDC_GITHUB_CREDENTIAL_FILE": str(creds), "PDC_WEB_ORIGIN": ORIGIN,
                "PDC_SITES_FILE": str(tmp_path / "sites.json")}
        base.update(env)
        return server(**base)
    (tmp_path / "sites.json").write_text(json.dumps({"sites": [
        {"name": "broker", "title": "Rechte-Broker", "zone": "tailnet-only"},
        {"name": "palast", "title": "Palast", "zone": "public"},
        {"name": "testseite", "title": "Testseite", "zone": "public"}]}))
    make.creds, make.accounts = creds, accounts
    return make


def as_user(github, uid, two_fa=True):
    github.user = {"id": uid, "login": f"konto-{uid}", "two_factor_authentication": two_fa}


def check(c, uri, site=None, method="GET", **headers):
    h = {"X-Original-URI": uri, "X-Original-Method": method, **headers}
    if site is not None:
        h["X-PDC-Site"] = site
    return c.get("/auth/check", headers=h).status_code


# ---------- Kontenliste: Anmeldung, Neu-Einlesen ----------

def test_guest_from_list_can_login(acc_server, github):
    write_accounts(acc_server.accounts, [OWNER, {"id": GUEST, "login": "beispiel-gast", "sites": "*"}])
    main, _ = acc_server()
    as_user(github, GUEST)
    c = public_client(main)
    assert full_login(c, github).status_code == 200
    assert c.get("/auth/session").status_code == 200


def test_unknown_account_rejected(acc_server, github):
    write_accounts(acc_server.accounts, [OWNER])
    main, _ = acc_server()
    as_user(github, OTHER)
    assert fehler(full_login(public_client(main), github)) == "konto"


def test_list_wins_over_allowed_id(acc_server, github):
    """Liegt die Kontenliste vor, zählt PDC_GITHUB_ALLOWED_ID nicht mehr."""
    write_accounts(acc_server.accounts, [{"id": GUEST, "owner": True, "sites": "*"}])
    main, _ = acc_server()
    as_user(github, ALLOWED)
    assert fehler(full_login(public_client(main), github)) == "konto"


def test_add_without_restart(acc_server, github):
    write_accounts(acc_server.accounts, [OWNER], stamp=1_000_000_000)
    main, _ = acc_server()
    as_user(github, GUEST)
    assert fehler(full_login(public_client(main), github)) == "konto"
    write_accounts(acc_server.accounts, [OWNER, {"id": GUEST, "sites": ["palast"]}], stamp=2_000_000_000)
    assert full_login(public_client(main, ip="198.51.100.4"), github).status_code == 200


def test_remove_ends_only_that_accounts_sessions(acc_server, github, caplog):
    write_accounts(acc_server.accounts, [OWNER, {"id": GUEST, "sites": "*"}], stamp=1_000_000_000)
    main, _ = acc_server()
    owner = public_client(main)
    as_user(github, ALLOWED)
    full_login(owner, github)
    guest = public_client(main, ip="198.51.100.5")
    as_user(github, GUEST)
    full_login(guest, github)
    pw = public_client(main, ip="198.51.100.6")
    assert login(pw).status_code == 200
    assert guest.get("/auth/session").status_code == 200
    write_accounts(acc_server.accounts, [OWNER], stamp=2_000_000_000)
    assert guest.get("/auth/session").status_code == 401
    assert owner.get("/auth/session").status_code == 200
    assert pw.get("/auth/session").status_code == 200
    db = sqlite3.connect(acc_server.accounts.parent / "data" / "pdc.db")
    tags = {r[0] for r in db.execute("SELECT pw_tag FROM web_sessions WHERE origin='github'")}
    assert tags == {ghauth.account_tag(ALLOWED)}   # Sitzung des Gasts gelöscht
    assert "GitHub-Sitzung(en) beendet" in caplog.text


def test_spec015_session_survives_switch_to_list(acc_server, github):
    """Übernahme: dieselbe ID als Eigentümer in der Liste, die alte Sitzung bleibt gültig."""
    main, _ = acc_server()
    c = public_client(main)
    as_user(github, ALLOWED)
    full_login(c, github)
    write_accounts(acc_server.accounts, [OWNER])
    assert c.get("/auth/session").status_code == 200
    assert check(c, "/broker/", "broker") == 204


def test_without_list_allowed_id_is_owner(acc_server, github):
    main, _ = acc_server()
    cfg = main.github_config()
    assert [(a.id, a.owner, a.sites) for a in cfg.accounts] == [(ALLOWED, True, None)]


def test_without_list_and_without_allowed_id_off(acc_server, github, tmp_path):
    acc_server.creds.write_text("PDC_GITHUB_CLIENT_ID=x\nPDC_GITHUB_CLIENT_SECRET=geheim-test\n")
    os.chmod(acc_server.creds, 0o600)
    main, _ = acc_server()
    assert main.github_config() is None and "Konto-ID" in main.GITHUB.problem
    write_accounts(acc_server.accounts, [OWNER])
    assert main.github_config() is not None


@pytest.mark.parametrize("content", ["kein json", json.dumps({"version": 2, "accounts": []}),
                                     json.dumps({"version": 1, "accounts": []}),
                                     json.dumps({"version": 1, "accounts": [{"id": "4242"}]}),
                                     json.dumps({"version": 1, "accounts": [{"id": 1}, {"id": 1}]}),
                                     json.dumps({"version": 1, "accounts": [{"id": 1, "sites": ["../x"]}]})])
def test_broken_list_fails_closed(acc_server, github, content):
    acc_server.accounts.write_text(content)
    os.chmod(acc_server.accounts, 0o600)
    main, _ = acc_server()
    assert main.github_config() is None
    assert public_client(main).get("/auth/methods").json()["github"] is False
    assert public_client(main).get("/").status_code == 404           # öffentlich zu
    assert tailnet_client(main).get("/concierge/api/inbox").status_code == 200   # Tailnet bleibt


def test_list_readable_by_others_rejected(acc_server, github):
    write_accounts(acc_server.accounts, [OWNER], mode=0o644)
    main, _ = acc_server()
    assert main.github_config() is None and "lesbar" in main.GITHUB.problem


def test_explicit_accounts_path(acc_server, github, tmp_path):
    other = write_accounts(tmp_path / "anderswo.json", [{"id": GUEST, "owner": True}])
    main, _ = acc_server(PDC_GITHUB_ACCOUNTS_FILE=str(other))
    assert [a.id for a in main.github_config().accounts] == [GUEST]


def test_2fa_required_for_every_account(acc_server, github):
    write_accounts(acc_server.accounts, [OWNER, {"id": GUEST, "sites": "*"}])
    main, _ = acc_server()
    as_user(github, GUEST, two_fa=False)
    assert fehler(full_login(public_client(main), github)) == "2fa"


def test_owner_normalized():
    accounts, _ = ghauth.parse_accounts(json.dumps({"version": 1, "accounts": [
        {"id": 1, "sites": ["a"]}, {"id": 2, "owner": True, "sites": ["b"]}, {"id": 3, "owner": True}]}))
    assert [(a.id, a.owner, a.sites) for a in accounts] == [(1, False, ("a",)), (2, True, None), (3, False, None)]
    accounts, _ = ghauth.parse_accounts(json.dumps({"version": 1, "accounts": [{"id": 7, "sites": ["x"]}]}))
    assert accounts[0].owner and accounts[0].sites is None


# ---------- Seitenrechte und /broker/ ----------

@pytest.fixture
def guest_session(acc_server, github):
    write_accounts(acc_server.accounts, [OWNER, {"id": GUEST, "login": "beispiel-gast", "sites": ["palast"]},
                                         {"id": OTHER, "sites": "*"}])
    main, _ = acc_server()

    def make(uid=GUEST, client=public_client, **kw):
        c = client(main, **kw)
        as_user(github, uid)
        assert full_login(c, github).status_code == 200
        return c
    make.main = main
    return make


def test_site_selection(guest_session):
    c = guest_session()
    assert check(c, "/palast/", "palast") == 204
    assert check(c, "/palast/assets/x.js?v=1", "palast") == 204
    assert check(c, "/testseite/", "testseite") == 403
    assert check(c, "/concierge/", "concierge") == 403


def test_concierge_blocked_in_server_too(guest_session):
    c = guest_session()
    assert c.get("/concierge/").status_code == 403
    assert c.get("/concierge/api/inbox").status_code == 403
    assert c.get("/auth/session").status_code == 200   # gemeinsame Teile bleiben


def test_home_lists_only_allowed(guest_session):
    page = guest_session().get("/").text
    assert 'href="/palast/"' in page
    assert 'href="/concierge/"' not in page and 'href="/testseite/"' not in page and "/broker/" not in page


@pytest.mark.parametrize("uri", ["/broker/", "/broker/api/state", "/%62roker/", "//broker/", "/x/../broker/",
                                 "/BROKER/", "/./broker/x"])
def test_broker_never_for_guests(guest_session, uri):
    """Auch ein Konto mit „alle Seiten“ bekommt /broker/ nicht, egal wie der Pfad geschrieben ist."""
    c = guest_session(OTHER)
    assert check(c, uri) == 403
    assert check(c, "/palast/", "broker") == 403   # Kopfzeile der Frontdoor zählt ebenfalls
    assert check(c, "/testseite/", "testseite") == 204


def test_forged_site_header_cannot_grant(guest_session):
    c = guest_session()
    assert check(c, "/testseite/", "palast") == 403   # Pfad zählt mit


def test_owner_gets_everything(guest_session):
    c = guest_session(ALLOWED, client=tailnet_client)
    for uri, site in (("/broker/", "broker"), ("/concierge/", "concierge"), ("/testseite/", "testseite")):
        assert check(c, uri, site) == 204
    assert 'href="/broker/"' in c.get("/").text


def test_tailnet_identity_is_owner(guest_session):
    """Tailnet: die Tailscale-Identität aus der Allowlist reicht für alle Seiten, auch /broker/."""
    assert check(tailnet_client(guest_session.main), "/broker/", "broker") == 204


def test_site_change_applies_immediately(guest_session, acc_server):
    c = guest_session()
    assert check(c, "/testseite/", "testseite") == 403
    write_accounts(acc_server.accounts, [OWNER, {"id": GUEST, "sites": ["palast", "testseite"]}],
                   stamp=3_000_000_000)
    assert check(c, "/testseite/", "testseite") == 204


def test_check_without_session_401(guest_session):
    assert check(public_client(guest_session.main), "/palast/", "palast") == 401


def test_site_of_uri():
    import main
    for uri, site in (("/", ""), ("/palast/x?y=1", "palast"), ("/%70alast/", "palast"), ("//broker", "broker"),
                      ("/a/../broker/x", "broker"), ("/../broker", "broker"), ("", "")):
        assert main.site_of_uri(uri) == site, uri


def test_health_unchanged_without_list(acc_server, github):
    main, _ = acc_server()
    assert local_client(main).get("/health").json()["web"]["github"]["active"] is True
