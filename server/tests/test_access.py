"""Spec 007, User Story 6: Zugang im Tailnet nur für Logins aus der Allowlist (Web-UI zusätzlich mit Login, Spec 008)."""
from conftest import CARD_TOKEN, LOGIN, TOKEN, local_client
from fastapi.testclient import TestClient


def test_allowed_login_passes(server):
    _, c = server()
    assert c.get("/inbox").status_code == 200
    assert c.get("/").status_code == 200


def test_login_case_and_spaces(server):
    _, c = server(PDC_ALLOWED_LOGINS=" Andere@Example.org , NUTZER@example.org ")
    assert c.get("/inbox").status_code == 200


def test_foreign_login_forbidden_even_with_token(server):
    _, c = server()
    r = c.get("/inbox", headers={"Tailscale-User-Login": "fremd@example.org"})
    assert r.status_code == 403
    assert c.get("/", headers={"Tailscale-User-Login": "fremd@example.org"}).status_code == 403


def test_missing_header_forbidden(server):
    main, _ = server()
    c = local_client(main)
    assert c.get("/inbox", headers={"X-Token": TOKEN}).status_code == 403
    # Web-Zone lokal erreichbar (Notzugang über SSH-Tunnel, Spec 015), aber nur mit Sitzung
    assert c.get("/", follow_redirects=False).status_code == 302
    assert c.get("/concierge/api/inbox").status_code == 401
    assert c.post("/task-text", content="x", headers={"X-Token": TOKEN}).status_code == 403


def test_missing_header_from_remote_forbidden(server):
    main, _ = server()
    c = TestClient(main.app, client=("100.64.0.9", 50000))
    assert c.get("/health").status_code == 403
    assert c.post("/internal/cards", content="x", headers={"X-Card-Token": CARD_TOKEN}).status_code == 403


def test_empty_allowlist_fail_closed(server):
    main, c = server(PDC_ALLOWED_LOGINS="")
    assert c.get("/inbox").status_code == 403
    assert c.get("/").status_code == 403
    r = c.get("/health")
    assert r.status_code == 403
    assert "PDC_ALLOWED_LOGINS" in r.json()["detail"]
    h = local_client(main).get("/health")
    assert h.status_code == 200 and h.json()["access"] == "closed"


def test_empty_allowlist_logs_warning(server, caplog):
    main, c = server(PDC_ALLOWED_LOGINS="")
    with caplog.at_level("WARNING"):
        with c:
            pass
    assert any("PDC_ALLOWED_LOGINS" in r.getMessage() for r in caplog.records)


def test_local_exception_only_internal(server):
    main, _ = server()
    c = local_client(main)
    assert c.get("/health").status_code == 200
    r = c.post("/internal/cards", content='{"v":1,"title":"Hi","elements":[{"t":"text","s":"x"}]}',
               headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200


def test_internal_never_via_serve(server):
    _, c = server()
    r = c.post("/internal/cards", content="x", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 403


def test_forwarded_headers_block_local_exception(server):
    main, _ = server()
    c = local_client(main)
    for h in ({"X-Forwarded-For": "1.2.3.4"}, {"Forwarded": "for=1.2.3.4"}, {"Tailscale-User-Name": "x"}):
        r = c.post("/internal/cards", content="x", headers={"X-Card-Token": CARD_TOKEN, **h})
        assert r.status_code == 403, h


def test_allow_local_for_development(server):
    main, _ = server(PDC_ALLOW_LOCAL="1")
    c = local_client(main)
    assert c.get("/inbox", headers={"X-Token": TOKEN}).status_code == 200


def test_token_still_required(server):
    _, c = server()
    assert c.get("/inbox", headers={"X-Token": "falsch"}).status_code == 401
    assert c.get("/inbox", headers={"Tailscale-User-Login": LOGIN, "X-Token": ""}).status_code == 401
