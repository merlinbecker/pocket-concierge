"""Sammel-Eintrag für Repos je Rolle (Spec 070): Zugang nur über die Seite, Bestand unangetastet, Teilfehler je Repo,
Regeln vorab geprüft, Protokoll je Repo, Ausnahmen aus der Konfiguration, Vorschläge mit Seiten."""
import json
import os
import socket
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import HOST, LOGIN
from github_fakes import OTHER, REPO, add
from pocket_broker import peer, roleapi, web
from pocket_broker.config import Config

BAU = "rolle:bauen"
THIRD = "owner/repo-c"


@pytest.fixture
def ui(broker, clock):
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update({"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST})
    c.token = c.get("/broker/api/state").json()["csrf"]
    return c


def bulk(c, body, token=None):
    return c.post("/broker/api/github/repos/bulk", json=body,
                  headers={"X-PKB-CSRF": c.token if token is None else token})


def rows(broker, identity=BAU):
    return {r["repo"]: r for r in broker.github.entries(identity, states=("angefragt", "bestätigt"))}


def confirmed_audit(broker):
    return [a for a in broker.store.audit_entries(event="github-repo-bestätigt")]


def test_bulk_enters_each_repo_with_one_audit_entry(broker, github, ui):
    r = bulk(ui, {"identity": BAU, "repos": [REPO, OTHER], "profile": "nur-lesen", "default_rule": "frei-nach-ci",
                  "workflow_rule": "frei"})
    assert r.status_code == 200
    assert [(x["repo"], x["result"]) for x in r.json()["results"]] == [(REPO, "eingetragen"), (OTHER, "eingetragen")]
    have = rows(broker)
    assert set(have) == {REPO, OTHER}
    for e in have.values():
        assert (e["state"], e["profile"], e["default_rule"], e["workflow_rule"]) == \
            ("bestätigt", "nur-lesen", "frei-nach-ci", "frei")
        assert e["actor"] == f"tailnet:{LOGIN}"
    targets = sorted(a["target"] for a in confirmed_audit(broker))
    assert targets == [f"{BAU} {REPO}", f"{BAU} {OTHER}"]
    assert broker.store.verify_audit()[0]


def test_confirmed_repos_stay_untouched(broker, github, ui):
    before = add(broker, BAU, REPO, default_rule="frei", workflow_rule="frei")
    n_audit = len(confirmed_audit(broker))
    r = bulk(ui, {"identity": BAU, "repos": [REPO, OTHER], "profile": "nur-lesen", "default_rule": "freigabe",
                  "workflow_rule": "freigabe"}).json()["results"]
    assert {x["repo"]: x["result"] for x in r} == {REPO: "vorhanden", OTHER: "eingetragen"}
    after = rows(broker)[REPO]
    assert after == before   # Regeln, Akteur und Zeit unverändert
    assert len(confirmed_audit(broker)) == n_audit + 1


def test_open_request_gets_confirmed(broker, github, ui):
    rid = broker.github.request_repo(BAU, REPO, "für Spec 070")["id"]
    r = bulk(ui, {"identity": BAU, "repos": [REPO], "profile": "arbeiten", "default_rule": "freigabe",
                  "workflow_rule": "freigabe"}).json()["results"]
    assert r[0]["result"] == "eingetragen" and r[0]["id"] == rid
    assert rows(broker)[REPO]["state"] == "bestätigt"


def test_invalid_names_reported_per_repo(broker, github, ui):
    r = bulk(ui, {"identity": BAU, "repos": ["kaputt", REPO, "owner/../x", 42, OTHER.upper(), REPO],
                  "profile": "arbeiten", "default_rule": "freigabe", "workflow_rule": "freigabe"})
    assert r.status_code == 200
    res = [(x["repo"], x["result"]) for x in r.json()["results"]]
    assert res == [("kaputt", "fehler"), (REPO, "eingetragen"), ("owner/../x", "fehler"), ("", "fehler"),
                   (OTHER, "eingetragen"), (REPO, "vorhanden")]
    assert all(x.get("message") for x in r.json()["results"] if x["result"] == "fehler")
    assert set(rows(broker)) == {REPO, OTHER}


@pytest.mark.parametrize("bad", [{"profile": "alles"}, {"default_rule": "immer"}, {"workflow_rule": "egal"},
                                 {"identity": "irgendwer"}, {"repos": []}, {"repos": "owner/repo-a"},
                                 {"repos": [f"owner/r{i}" for i in range(201)]}])
def test_invalid_request_writes_nothing(broker, github, ui, bad):
    body = {"identity": BAU, "repos": [REPO, OTHER], "profile": "arbeiten", "default_rule": "freigabe",
            "workflow_rule": "freigabe"}
    body.update(bad)
    r = bulk(ui, body)
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    assert rows(broker) == {} and confirmed_audit(broker) == []


def test_bulk_needs_owner_web_login(broker, github, ui, cfg, clock):
    body = {"identity": BAU, "repos": [REPO], "profile": "arbeiten", "default_rule": "freigabe",
            "workflow_rule": "freigabe"}
    assert bulk(ui, body, token="").status_code == 403                                   # ohne CSRF
    stranger = ui.post("/broker/api/github/repos/bulk", json=body,
                       headers={"X-PKB-CSRF": ui.token, "Tailscale-User-Login": "fremd@example.org"})
    assert stranger.status_code == 403                                                    # fremder Login
    assert ui.post("/broker/api/github/repos/bulk", json=body,
                   headers={"X-PKB-CSRF": ui.token, "X-PDC-Zone": ""}).status_code == 404   # ohne Zone
    cfg.hardening = True                                                                  # H1: von außen nur ansehen
    pub = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    pub.headers.update({"X-PDC-Zone": "public", "Host": HOST})
    token = pub.get("/broker/api/state").json()["csrf"]
    assert pub.post("/broker/api/github/repos/bulk", json=body, headers={"X-PKB-CSRF": token}).status_code == 403
    assert rows(broker) == {}


def test_role_socket_has_no_bulk_entry(broker, github):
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
        body = json.dumps({"identity": BAU, "repos": [REPO]}).encode()
        for target in ("/v1/github/repos/bulk", "/broker/api/github/repos/bulk"):
            s = socket.socket(socket.AF_UNIX)
            s.connect(str(path))
            s.sendall(f"POST {target} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                      f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
            answer = b""
            while chunk := s.recv(65536):
                answer += chunk
            s.close()
            assert answer.split(b" ", 2)[1] in (b"403", b"404")
    finally:
        srv.shutdown()
        srv.server_close()
        path.unlink(missing_ok=True)
        os.rmdir(d)
    assert rows(broker) == {}


def test_exclude_config_parsing():
    env = {"PKB_GITHUB_BULK_EXCLUDE": " Owner/Privat, owner/privat.git owner/zweites,kaputt,a/../b,,https://x/y/z "}
    assert Config.from_env(env).github_bulk_exclude == ["owner/privat", "owner/zweites"]
    assert Config.from_env({}).github_bulk_exclude == []


def test_suggestions_follow_pages_and_name_exclusions(broker, github, ui, cfg):
    github.user_repos = [f"owner/r{i:03d}" for i in range(250)]
    cfg.github_bulk_exclude = ["owner/r007"]
    r = ui.get("/broker/api/github/suggestions").json()
    assert len(r["repos"]) == 250 and r["repos"][0] == "owner/r000" and r["excluded"] == ["owner/r007"]
    pages = [c.url.params.get("page") for c in github.calls if c.url.path == "/user/repos"]
    assert pages == ["1", "2", "3"]


def test_suggestions_stop_after_ten_pages(broker, github):
    github.user_repos = [f"owner/r{i:04d}" for i in range(1500)]
    assert len(broker.github.suggestions()) == 1000
    assert len([c for c in github.calls if c.url.path == "/user/repos"]) == 10


def test_suggestions_exactly_one_full_page(broker, github):
    github.user_repos = [f"owner/r{i:03d}" for i in range(100)]
    assert len(broker.github.suggestions()) == 100
    assert len([c for c in github.calls if c.url.path == "/user/repos"]) == 2


def test_other_identity_unaffected(broker, github, ui):
    add(broker, "rolle:wissen", REPO)
    r = bulk(ui, {"identity": BAU, "repos": [REPO, THIRD], "profile": "arbeiten", "default_rule": "freigabe",
                  "workflow_rule": "freigabe"}).json()["results"]
    assert {x["repo"]: x["result"] for x in r} == {REPO: "eingetragen", THIRD: "eingetragen"}
    assert set(rows(broker, "rolle:wissen")) == {REPO}
