"""Spec 018: Zonen der Seiten (public, owner-only, tailnet-only) auf der Startseite und in /auth/check;
Gäste sehen /broker/ nie. Platzhalter: Konto 4242 (Eigentümer), 5151 (Gast)."""
import json
import os

import pytest
from conftest import OWNER_ID, login, public_client, tailnet_client

GUEST = 5151

SITES = [
    {"name": "broker", "title": "Rechte-Broker", "type": "broker", "zone": "owner-only"},
    {"name": "palast", "title": "Palast", "type": "static", "zone": "public"},
    {"name": "intern", "title": "Intern", "type": "static", "zone": "tailnet-only"},
    {"name": "privat", "title": "Privat", "type": "static", "zone": "owner-only"},
]


@pytest.fixture
def zones(server, tmp_path):
    (tmp_path / "sites.json").write_text(json.dumps({"sites": SITES}))
    creds = tmp_path / "github-oauth"
    creds.write_text(f"PDC_GITHUB_CLIENT_ID=Ov23liZONEN\nPDC_GITHUB_CLIENT_SECRET=TEST-ZONEN-SECRET\n")
    os.chmod(creds, 0o600)
    accounts = tmp_path / "github-accounts"
    accounts.write_text(json.dumps({"version": 1, "accounts": [
        {"id": OWNER_ID, "login": "beispiel-eigner", "owner": True, "sites": "*"},
        {"id": GUEST, "login": "beispiel-gast", "sites": "*"}]}))
    os.chmod(accounts, 0o600)
    main, _ = server(PDC_SITES_FILE=str(tmp_path / "sites.json"), PDC_GITHUB_CREDENTIAL_FILE=str(creds))
    return main


def check(c, uri, site, zone=""):
    return c.get("/auth/check", headers={"X-Original-URI": uri, "X-Original-Method": "GET", "X-PDC-Site": site,
                                         "X-PDC-Site-Zone": zone}).status_code


def test_home_owner_public(zones):
    p = public_client(zones)
    login(p, OWNER_ID)
    page = p.get("/").text
    assert 'href="/broker/"' in page and 'href="/privat/"' in page and 'href="/palast/"' in page
    assert "auch von außen (nur Eigentümer)" in page and "auch von außen (GitHub-Login)" in page
    assert 'href="/intern/"' not in page and "Intern" in page and "nur im Tailnet" in page
    assert 'class="off"' in page
    assert "öffentlich<" not in page   # altes, missverständliches Etikett


def test_home_guest_never_broker(zones):
    p = public_client(zones)
    login(p, GUEST)
    page = p.get("/").text
    assert 'href="/palast/"' in page and "Intern" in page
    assert "/broker/" not in page and "Rechte-Broker" not in page and "Privat" not in page


def test_home_tailnet_all_linked(zones):
    page = tailnet_client(zones).get("/").text
    for name in ("broker", "palast", "intern", "privat"):
        assert f'href="/{name}/"' in page
    assert 'class="off"' not in page


def test_check_owner_only_zone(zones):
    owner, guest = public_client(zones), public_client(zones)
    login(owner, OWNER_ID)
    login(guest, GUEST)
    assert check(owner, "/privat/", "privat", "owner-only") == 204
    assert check(guest, "/privat/", "privat", "owner-only") == 403
    assert check(guest, "/privat/", "privat") == 204          # ohne Zone: Seitenrechte aus 017 („alle“)
    assert check(guest, "/palast/x.js", "palast") == 204
    # /broker/ bleibt im Code owner-only, auch ohne X-PDC-Site-Zone (alte Frontdoor-Konfiguration)
    assert check(guest, "/broker/", "broker") == 403 and check(guest, "/broker/", "broker", "owner-only") == 403
    assert check(owner, "/broker/api/state", "broker", "owner-only") == 204
    assert check(tailnet_client(zones), "/privat/", "privat", "owner-only") == 204


def test_check_without_session(zones):
    assert check(public_client(zones), "/broker/", "broker", "owner-only") == 401
