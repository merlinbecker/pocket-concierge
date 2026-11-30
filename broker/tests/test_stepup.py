"""Spec 018: /broker/ öffentlich für den Eigentümer. Ansehen ohne Step-up, Ändern nur mit frischem GitHub-Step-up,
den der Broker selbst prüft (eigener OAuth-Ablauf mit PKCE, Konto-ID des Eigentümers, 2FA, 5 Minuten).
Platzhalter: Konto 4242 (Eigentümer), 5151 (anderes Konto), Origin knoten.example.invalid."""
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from pocket_broker import stepup as stepup_mod
from pocket_broker import web

from conftest import HOST, LOGIN, UNSEAL_KEY, files_text

ORIGIN = "https://knoten.example.invalid"
CLIENT_SECRET = "TEST-STEPUP-CLIENT-SECRET-0123456789"
PUB = {"X-PDC-Zone": "public", "Host": HOST}
SECRET = {"kind": "http", "name": "bilderrahmen", "value": "tok_TESTSTEPUP1234567890", "base_url": "https://frame.example",
          "methods": ["PUT"], "paths": ["/api/x"], "attributes": {}}


class FakeGitHub:
    def __init__(self):
        self.user = {"id": 4242, "login": "beispiel-eigner", "two_factor_authentication": True}
        self.challenges: dict[str, str] = {}     # code → challenge
        self.calls: list[str] = []
        self.revoked = 0

    def authorize(self, url: str, uid=None) -> tuple[str, str]:
        """Wie GitHub nach Zustimmung: Code an die Challenge binden, (code, state) zurück."""
        q = parse_qs(urlsplit(url).query)
        # Nachtrag 2026-11-30: dieselbe Callback-URL wie der Login, Weiche über den state-Präfix brk.
        assert q["redirect_uri"] == [ORIGIN + "/auth/github/callback"]
        assert q["state"][0].startswith("brk.") and "." not in q["state"][0][4:]
        assert q["code_challenge_method"] == ["S256"] and q["scope"] == ["read:user"]
        code = f"code-{len(self.challenges)}"
        self.challenges[code] = q["code_challenge"][0]
        return code, q["state"][0]

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(f"{request.method} {request.url.path}")
        if request.url.path == "/login/oauth/access_token":
            form = parse_qs(request.content.decode())
            code, verifier = form["code"][0], form["code_verifier"][0]
            assert form["client_secret"] == [CLIENT_SECRET]
            want = self.challenges.pop(code, None)
            got = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            if want != got:
                return httpx.Response(200, json={"error": "bad_verification_code"})
            return httpx.Response(200, json={"access_token": "gho_TESTTOKEN", "token_type": "bearer"})
        if request.url.path == "/user":
            assert request.headers["authorization"] == "Bearer gho_TESTTOKEN"
            return httpx.Response(200, json=self.user)
        if request.method == "DELETE":
            self.revoked += 1
            return httpx.Response(204)
        return httpx.Response(404)


@pytest.fixture
def github(monkeypatch):
    gh = FakeGitHub()
    monkeypatch.setattr(stepup_mod, "TRANSPORT", httpx.MockTransport(gh.handler))
    return gh


@pytest.fixture
def setup(broker, cfg):
    """Dienst-Zugang github-oauth (ausgeliefert an pocket-server) und Eigentümer 4242 in der Kontenliste."""
    cfg.web_origin = ORIGIN
    broker.put_secret("nutzer", {"kind": "service", "name": "github-oauth", "service": "pocket-server",
                                 "credential": "github-oauth",
                                 "fields": {"PDC_GITHUB_CLIENT_ID": "Ov23liSTEPUP", "PDC_GITHUB_CLIENT_SECRET": CLIENT_SECRET,
                                            "PDC_GITHUB_ALLOWED_ID": "4242"}})
    assert [a["id"] for a in broker.web_accounts.accounts()] == [4242]   # Übernahme aus PDC_GITHUB_ALLOWED_ID
    broker.web_accounts.add("nutzer", 5151, "beispiel-gast", "*")
    return broker


@pytest.fixture
def pub(setup, clock):
    c = TestClient(web.create_app(setup, now=clock), base_url=f"https://{HOST}")
    c.headers.update(PUB)
    c.token = c.get("/broker/api/state").json()["csrf"]
    return c


def post(c, path, body=None):
    return c.post("/broker/api/" + path, json=body or {}, headers={"X-PKB-CSRF": c.token})


def do_stepup(c, github, code=None, state=None):
    r = post(c, "stepup/github")
    assert r.status_code == 200, r.text
    assert "__Host-pkb-flow=" in r.headers["set-cookie"] and "samesite=lax" in r.headers["set-cookie"].lower()
    real_code, real_state = github.authorize(r.json()["url"])
    return c.get("/broker/api/stepup/callback", params={"code": code or real_code, "state": state or real_state})


def test_public_view_without_stepup(pub):
    st = pub.get("/broker/api/state").json()
    assert st["zone"] == "public" and st["stepup"] == 0 and st["stepup_ready"] is True
    assert st["actor"] == "github:?"
    assert pub.get("/broker/api/audit").status_code == 200
    assert pub.get("/broker/").status_code == 200


def test_public_change_without_stepup_forbidden(pub, setup):
    for path, body in (("secrets", SECRET), ("lock", {}), ("unlock", {}), ("web-accounts", {"id": 6161}),
                       ("web-accounts/5151/delete", {}), ("unseal", {"key": UNSEAL_KEY}), ("grants", {})):
        r = post(pub, path, body)
        assert r.status_code == 403 and r.json()["error"] == "stepup", path
    assert not setup.secret("bilderrahmen") and len(setup.web_accounts.accounts()) == 2


def test_stepup_403_is_machine_readable(pub, setup):
    """Nachtrag 2026-11-30: die Seite erkennt den fehlenden Step-up und bietet den Weg dorthin an."""
    r = post(pub, "secrets", SECRET)
    data = r.json()
    assert r.status_code == 403 and data["error"] == "stepup" and "GitHub" in data["message"]
    assert data["stepup"] == {"required": True, "ready": True, "problem": "", "start": "/broker/api/stepup/github",
                              "seconds": 300}
    assert SECRET["value"] not in r.text


def test_stepup_then_change_ok_and_actor(pub, setup, github):
    r = do_stepup(pub, github)
    assert r.status_code == 200 and 'http-equiv="refresh"' in r.text and "/broker/?bestaetigt=1" in r.text
    assert github.revoked == 1   # Token gleich widerrufen
    st = pub.get("/broker/api/state").json()
    assert 0 < st["stepup"] <= 300 and st["actor"] == "github:beispiel-eigner"
    assert post(pub, "secrets", SECRET).status_code == 200
    assert post(pub, "lock").status_code == 200
    actors = {e["actor"] for e in pub.get("/broker/api/audit").json()["entries"]
              if e["event"] in ("geheimnis-gespeichert", "gesperrt", "sperre", "alles-gesperrt", "step-up")
              or e["secret"] == "bilderrahmen"}
    assert actors == {"github:beispiel-eigner"}
    ok = pub.get("/broker/api/audit", params={"event": "step-up"}).json()["entries"][0]
    assert ok["result"] == "ok" and "4242" in ok["detail"]


def test_stepup_expires_after_5_minutes(pub, github, clock):
    assert do_stepup(pub, github).status_code == 200
    clock.advance(299)
    assert post(pub, "lock").status_code == 200
    clock.advance(2)
    r = post(pub, "unlock")
    assert r.status_code == 403 and r.json()["error"] == "stepup"


def test_wrong_account_rejected(pub, github):
    github.user = {"id": 5151, "login": "beispiel-gast", "two_factor_authentication": True}
    r = do_stepup(pub, github)
    assert r.status_code == 403 and "refresh" not in r.text
    assert post(pub, "lock").status_code == 403
    e = pub.get("/broker/api/audit", params={"event": "step-up"}).json()["entries"][0]
    assert e["result"] == "abgelehnt" and e["actor"] == "github:beispiel-gast"


def test_without_2fa_rejected(pub, github):
    github.user = {"id": 4242, "login": "beispiel-eigner", "two_factor_authentication": False}
    assert do_stepup(pub, github).status_code == 403
    assert post(pub, "lock").status_code == 403


def test_state_cookie_and_reuse(pub, github, setup, clock):
    # falscher state
    assert do_stepup(pub, github, state="falsch").status_code == 403
    # ohne Ablauf-Cookie (z. B. fremder Browser, Login-CSRF)
    r = post(pub, "stepup/github")
    code, state = github.authorize(r.json()["url"])
    pub.cookies.delete("__Host-pkb-flow")
    assert pub.get("/broker/api/stepup/callback", params={"code": code, "state": state}).status_code == 403
    # einmalig
    r = post(pub, "stepup/github")
    code, state = github.authorize(r.json()["url"])
    flow = r.cookies.get("__Host-pkb-flow")
    assert pub.get("/broker/api/stepup/callback", params={"code": code, "state": state}).status_code == 200
    pub.cookies.set("__Host-pkb-flow", flow)
    assert pub.get("/broker/api/stepup/callback", params={"code": code, "state": state}).status_code == 403
    # abgelaufen (10 Minuten)
    r = post(pub, "stepup/github")
    code, state = github.authorize(r.json()["url"])
    clock.advance(601)
    assert pub.get("/broker/api/stepup/callback", params={"code": code, "state": state}).status_code == 403


def test_code_from_other_flow_fails_pkce(pub, github):
    """Ein Code, der nicht zur Challenge dieses Ablaufs gehört (z. B. aus der Anmeldung bei pocket-server),
    lässt sich nicht einlösen."""
    r = post(pub, "stepup/github")
    _, state = github.authorize(r.json()["url"])
    github.challenges["fremd"] = "andere-challenge"
    assert pub.get("/broker/api/stepup/callback", params={"code": "fremd", "state": state}).status_code == 403
    assert post(pub, "lock").status_code == 403


def test_stepup_bound_to_session(pub, setup, clock, github):
    """Ein Step-up gilt nur für die Broker-Sitzung, die ihn gestartet hat."""
    assert do_stepup(pub, github).status_code == 200
    other = TestClient(pub.app, base_url=f"https://{HOST}")
    other.headers.update(PUB)
    other.token = other.get("/broker/api/state").json()["csrf"]
    assert post(other, "lock").status_code == 403


def test_tailnet_unchanged_no_stepup(setup, clock):
    c = TestClient(web.create_app(setup, now=clock), base_url=f"https://{HOST}")
    c.headers.update({"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST})
    c.token = c.get("/broker/api/state").json()["csrf"]
    assert post(c, "lock").status_code == 200
    assert post(c, "stepup/github").status_code == 404
    assert c.get("/broker/api/stepup/callback", params={"code": "x", "state": "y"}).status_code == 404
    assert c.get("/broker/api/state").json()["actor"] == f"tailnet:{LOGIN}"


def test_forged_headers_do_not_help(pub):
    """Öffentlich zählt ein mitgeschickter Tailscale-Login nicht (die Frontdoor leert ihn ohnehin)."""
    r = pub.post("/broker/api/lock", json={}, headers={"X-PKB-CSRF": pub.token, "Tailscale-User-Login": LOGIN})
    assert r.status_code == 403 and r.json()["error"] == "stepup"


def test_credential_copy_for_broker(setup, cfg, broker, vault):
    """Beim Ausliefern an pocket-server legt der Broker eine eigene Kopie in den Spool (ohne Wert im Protokoll)."""
    text = (cfg.outbox / "pocket-broker--github-oauth").read_text()
    assert "PDC_GITHUB_CLIENT_SECRET=" + CLIENT_SECRET in text and "PDC_GITHUB_CLIENT_ID=Ov23liSTEPUP" in text
    assert CLIENT_SECRET.encode() not in files_text(cfg.data_dir / "notify")
    assert CLIENT_SECRET not in str(broker.store.audit_entries(500))
    # Nach einem Neustart: aus dem systemd-Credential
    creds = cfg.data_dir.parent / "creds"
    creds.mkdir()
    (creds / "pocket-broker.github-oauth").write_text(text)
    cfg.credentials_dir = str(creds)
    broker.stepup.values = None
    vault.seal()
    assert broker.stepup.ready() == (True, "")
    # Löschen des Dienst-Zugangs entfernt auch die Kopie
    vault.sealed = False
    vault.token = ""
    broker.delete_secret("nutzer", "github-oauth")
    assert (cfg.outbox / "pocket-broker--github-oauth.delete").exists() and broker.stepup.values is None


def test_not_ready_without_credentials(broker, cfg, clock):
    cfg.web_origin = ORIGIN
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update(PUB)
    c.token = c.get("/broker/api/state").json()["csrf"]
    st = c.get("/broker/api/state").json()
    assert st["stepup_ready"] is False and "Zugangsdaten" in st["stepup_problem"]
    r = post(c, "stepup/github")
    assert r.status_code == 409 and r.json()["error"] == "stepup_unavailable"
    r = post(c, "lock")
    assert r.status_code == 403 and r.json()["stepup"]["ready"] is False
    assert "Zugangsdaten" in r.json()["stepup"]["problem"]


def test_credentials_from_vault_when_no_copy(setup, broker, cfg):
    """Bestehende Instanz ohne Kopie: bei entsperrtem Tresor liest der Broker die Werte und legt die Kopie ab."""
    (cfg.outbox / "pocket-broker--github-oauth").unlink()
    broker.stepup.values = None
    assert broker.stepup.ready()[0] is True
    assert (cfg.outbox / "pocket-broker--github-oauth").exists()


def test_page_scripts_served(pub):
    """Nachtrag 2026-11-30: draft.js (Formularentwurf ohne geheime Werte) wird wie app.js ausgeliefert."""
    for name in ("app.js", "draft.js"):
        r = pub.get(f"/broker/static/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/javascript"), name
    assert 'src="/broker/static/draft.js"' in pub.get("/broker/").text
    assert pub.get("/broker/static/andere.js").status_code == 404
