"""Protokoll seitenweise (Spec 071): ``GET /broker/api/audit`` mit ``before``, ``area``, ``identity`` und
``next_before``; erledigte GitHub-Anfragen seitenweise über ``GET /broker/api/github/requests``. Nur lesen, geschützt
wie bisher (Zone, Login), nicht am Rollen-Socket; alte Aufrufe unverändert."""
import os
import socket
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import HOST, LOGIN
from pocket_broker import peer, roleapi, web

BAU = "rolle:bauen"
H = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST}


@pytest.fixture
def ui(broker, clock):
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update(H)
    return c


def seed_audit(broker):
    for i in range(7):
        broker.store.audit(BAU, "github-anfrage", target=f"owner/repo-a op{i}")
    broker.store.audit("tailnet:nutzer", "freigabe-erteilt", secret="bilderrahmen", target=BAU)
    broker.store.audit(BAU, "mcp-aufruf", secret="dienst", target="werkzeug")
    broker.store.audit("broker", "start")
    broker.store.audit("rolle:wissen", "nutzung", secret="bilderrahmen")


def seed_requests(broker, n=5):
    for i in range(n):
        broker.store.x("INSERT INTO github_requests(identity, repo, op, display, canonical, hash, purpose, state, "
                       "created) VALUES(?, ?, 'pr.merge', '{}', '{}', ?, 'Zweck', ?, ?)",
                       (BAU if i % 2 == 0 else "rolle:wissen", "owner/repo-a", f"h{i}",
                        "offen" if i == n - 1 else "verbraucht", 1_800_000_000 + i))


def test_audit_pages_with_cursor(broker, ui):
    seed_audit(broker)
    all_ids = [e["id"] for e in ui.get("/broker/api/audit").json()["entries"]]
    assert all_ids == sorted(all_ids, reverse=True)
    first = ui.get("/broker/api/audit", params={"limit": 4}).json()
    assert [e["id"] for e in first["entries"]] == all_ids[:4] and first["next_before"] == all_ids[3]
    second = ui.get("/broker/api/audit", params={"limit": 4, "before": first["next_before"]}).json()
    assert [e["id"] for e in second["entries"]] == all_ids[4:8]
    seen, before = [], None
    while True:
        r = ui.get("/broker/api/audit", params={"limit": 4, **({"before": before} if before else {})}).json()
        seen += [e["id"] for e in r["entries"]]
        before = r["next_before"]
        if before is None:
            break
    assert seen == all_ids


def test_audit_old_calls_unchanged(broker, ui):
    seed_audit(broker)
    r = ui.get("/broker/api/audit", params={"event": "nutzung"}).json()
    assert [e["actor"] for e in r["entries"]] == ["rolle:wissen"] and r["chain_ok"] and r["next_before"] is None
    assert len(ui.get("/broker/api/audit", params={"actor": BAU}).json()["entries"]) == 8
    assert broker.store.audit_entries(event="start")[0]["actor"] == "broker"


def test_audit_area_and_identity(broker, ui):
    seed_audit(broker)
    events = lambda **p: [e["event"] for e in ui.get("/broker/api/audit", params=p).json()["entries"]]  # noqa: E731
    assert set(events(area="github")) == {"github-anfrage"} and len(events(area="github")) == 7
    assert events(area="mcp") == ["mcp-aufruf"]
    assert set(events(area="geheimnisse")) == {"freigabe-erteilt", "nutzung"}
    assert "start" in events(area="betrieb") and not {"github-anfrage", "nutzung"} & set(events(area="betrieb"))
    # Identität als Akteur oder Ziel
    assert set(events(identity=BAU)) == {"github-anfrage", "freigabe-erteilt", "mcp-aufruf"}
    assert set(events(identity=BAU, area="geheimnisse")) == {"freigabe-erteilt"}
    r = ui.get("/broker/api/audit", params={"area": "gibtsnicht"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"


def test_github_requests_paged_closed_only(broker, ui):
    seed_requests(broker, 5)
    r = ui.get("/broker/api/github/requests", params={"limit": 2}).json()
    assert [x["id"] for x in r["requests"]] == [4, 3] and r["next_before"] == 3
    assert all(x["state"] != "offen" for x in r["requests"]) and "canonical" not in r["requests"][0]
    r2 = ui.get("/broker/api/github/requests", params={"limit": 2, "before": 3}).json()
    assert [x["id"] for x in r2["requests"]] == [2, 1] and r2["next_before"] == 1
    assert ui.get("/broker/api/github/requests", params={"before": 1}).json() == {"ok": True, "requests": [],
                                                                                  "next_before": None}
    mine = ui.get("/broker/api/github/requests", params={"identity": BAU}).json()["requests"]
    assert [x["id"] for x in mine] == [3, 1]


@pytest.mark.parametrize("path", ["/broker/api/audit?limit=5&area=github", "/broker/api/github/requests"])
def test_read_endpoints_protected(broker, ui, path):
    seed_audit(broker)
    seed_requests(broker)
    assert ui.get(path).status_code == 200
    assert ui.get(path, headers={"X-PDC-Zone": ""}).status_code == 404                             # ohne Frontdoor
    assert ui.get(path, headers={"Tailscale-User-Login": "fremd@example.org"}).status_code == 403  # fremder Login
    assert ui.post(path, json={}).status_code in (403, 405)                                         # nur lesen


@pytest.mark.parametrize("target", ["/broker/api/audit", "/v1/audit", "/broker/api/github/requests"])
def test_role_socket_has_no_log(broker, target):
    seed_audit(broker)
    d = tempfile.mkdtemp(prefix="pkb-", dir="/tmp")

    class Handler(roleapi.RoleHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(BAU, uid, pid)

    path = Path(d) / "role.sock"
    srv = roleapi.make_server(broker, str(path), handler=Handler)
    roleapi.serve_in_thread(srv)
    try:
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(path))
        s.sendall(f"GET {target}?limit=5 HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n".encode())
        answer = b""
        while chunk := s.recv(65536):
            answer += chunk
        s.close()
        assert answer.split(b" ", 2)[1] in (b"403", b"404")
        assert b"github-anfrage" not in answer and b"entries" not in answer
    finally:
        srv.shutdown()
        srv.server_close()
        path.unlink(missing_ok=True)
        os.rmdir(d)



def test_page_has_views_and_no_inline_code(ui):
    """Spec 071: eine Seite mit Ansichten, Router als eigene Datei, CSP unverändert (keine Inline-Skripte/-Stile)."""
    import re
    page = ui.get("/broker/")
    assert page.status_code == 200 and "default-src 'self'" in page.headers["content-security-policy"]
    html = page.text
    assert 'data-routes="uebersicht"' in html and 'href="#/anfragen"' in html
    assert html.count('class="identity-pick"') == 2 and '<details id="gh-single"' in html   # Nachtrag: Auswahl „Für“
    assert not re.search(r"<script(?![^>]*\bsrc=)", html) and " style=" not in html and "<style" not in html
    assert "http://" not in html.replace("http://localhost", "") and "https://" not in html.replace("https://dienst.example", "")
    nav = ui.get("/broker/static/nav.js")
    assert nav.status_code == 200 and nav.headers["content-type"].startswith("text/javascript")
