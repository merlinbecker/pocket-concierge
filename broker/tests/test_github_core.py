"""GitHub über den Broker (Spec 022), Phase 1: Token, Regeln, Entscheidung, Freigaben, Protokoll, Rollen-API, Seite."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import HOST, LOGIN, files_text
from github_fakes import GH_TOKEN, OTHER, REPO, add, put_token
from pocket_broker import peer, roleapi, web
from pocket_broker.core import BrokerError
from pocket_broker.github import rules
from pocket_broker.github.rules import Action

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-I", str(ROOT / "host" / "lib" / "pocket_github.py")]
BAU = "rolle:bauen"


# ---------- Token ----------

def test_token_only_github_pat_with_prefix(broker):
    with pytest.raises(BrokerError):
        broker.put_secret("nutzer", {"kind": "github", "name": "anders", "value": GH_TOKEN})
    with pytest.raises(BrokerError):
        broker.put_secret("nutzer", {"kind": "github", "name": "github-pat", "value": "kein-token-1234567890abc"})
    s = put_token(broker)
    assert s["kind"] == "github" and s["hint"] == "fine-grained …" + GH_TOKEN[-4:]
    assert GH_TOKEN not in json.dumps(broker.secrets())


def test_rotation_states(broker, github):
    assert broker.github.status()["rotation"] == "alt"
    with pytest.raises(BrokerError):
        broker.github.confirm_rotation("nutzer")
    put_token(broker, "ghp_" + "N" * 36)
    assert broker.github.status()["rotation"] == "ersetzt"
    assert broker.github.confirm_rotation("nutzer")["rotation"] == "erledigt"


def test_check_token_records_login_without_value(broker, github, cfg):
    r = broker.github.check_token("nutzer")
    assert r == {"status": 200, "login": "nutzer", "expires": "2027-01-01"}
    assert GH_TOKEN.encode() not in files_text(cfg.data_dir, cfg.run_dir)


# ---------- Regeltabelle ----------

@pytest.mark.parametrize("method,path,body,op,klass", [
    ("GET", f"/repos/{REPO}/pulls", b"", "rest.read", "lesen"),
    ("GET", "/user", b"", "rest.read", "lesen"),
    ("POST", f"/repos/{REPO}/pulls", b"{}", "pr.create", "arbeiten"),
    ("PATCH", f"/repos/{REPO}/pulls/3", b'{"title": "x"}', "pr.edit", "arbeiten"),
    ("PATCH", f"/repos/{REPO}/pulls/3", b'{"base": "main"}', "pr.edit.base", "freigabe"),
    ("POST", f"/repos/{REPO}/pulls/3/reviews", b'{"event": "COMMENT"}', "pr.comment", "arbeiten"),
    ("POST", f"/repos/{REPO}/pulls/3/reviews", b'{"event": "APPROVE"}', "pr.review", "freigabe"),
    ("PUT", f"/repos/{REPO}/pulls/3/merge", b"{}", "pr.merge", "freigabe"),
    ("POST", f"/repos/{REPO}/issues/3/comments", b"{}", "issue.write", "arbeiten"),
    ("POST", f"/repos/{REPO}/actions/runs/9/rerun", b"", "workflow.rerun", "arbeiten"),
    ("POST", f"/repos/{REPO}/actions/runs/9/cancel", b"", "workflow.cancel", "arbeiten"),
    ("POST", f"/repos/{REPO}/actions/workflows/ci.yml/dispatches", b"{}", "workflow.dispatch", "freigabe"),
    ("POST", f"/repos/{REPO}/actions/runs/9/pending_deployments", b"{}", "env.approve", "freigabe"),
    ("POST", f"/repos/{REPO}/releases", b"{}", "release.write", "freigabe"),
    ("PUT", f"/repos/{REPO}/actions/secrets/X", b"{}", "secret.write", "freigabe"),
    ("PUT", f"/repos/{REPO}/environments/prod", b"{}", "env.write", "freigabe"),
    ("PATCH", f"/repos/{REPO}", b"{}", "repo.settings", "freigabe"),
    ("DELETE", f"/repos/{REPO}", b"", "repo.settings", "freigabe"),
    ("PUT", f"/repos/{REPO}/collaborators/x", b"{}", "repo.admin", "freigabe"),
    ("PUT", f"/repos/{REPO}/branches/main/protection", b"{}", "repo.admin", "freigabe"),
    ("DELETE", f"/repos/{REPO}/git/refs/heads/x", b"", "ref.api", "freigabe"),
    ("PUT", f"/repos/{REPO}/contents/.github/workflows/x.yml", b"{}", "contents.write", "freigabe"),
    ("POST", f"/repos/{REPO}/gibt-es-nicht", b"{}", "unknown.write", "freigabe"),
    ("POST", "/user/repos", b"{}", "repo.create", "freigabe"),
    ("POST", "/gists", b"{}", "unknown.write", "freigabe"),
    ("POST", f"/repos/{REPO}/../x", b"{}", "unknown.write", "freigabe"),
])
def test_rest_table(method, path, body, op, klass):
    a = rules.rest_action(method, path, body)
    assert (a.op, a.klass) == (op, klass)


def test_binding_ignores_client_mutation_id_and_key_order():
    a = rules.rest_action("PUT", f"/repos/{REPO}/pulls/3/merge", b'{"a": 1, "clientMutationId": "x", "b": 2}')
    b = rules.rest_action("PUT", f"/repos/{REPO}/pulls/3/merge", b'{"b": 2, "a": 1}')
    c = rules.rest_action("PUT", f"/repos/{REPO}/pulls/3/merge", b'{"b": 3, "a": 1}')
    assert a.hash(BAU) == b.hash(BAU) != c.hash(BAU)
    assert a.hash(BAU) != a.hash("rolle:andere")


# ---------- Entscheidung ----------

def test_no_list_unknown_identity_and_foreign_repo(broker, github):
    gh = broker.github
    d = gh.check(BAU, Action("rest.read", repo=REPO))
    assert d.kind == "abgelehnt" and "repo anfragen" in d.message
    add(broker)
    assert gh.check("nutzer:1000", Action("rest.read", repo=REPO)).kind == "abgelehnt"
    d = gh.check(BAU, Action("rest.read", repo=OTHER))
    assert d.kind == "abgelehnt" and f"pocket-github repo anfragen {OTHER}" in d.message
    assert gh.check(BAU, Action("rest.read", repo=REPO)).kind == "frei"
    assert gh.check(BAU, Action("rest.read")).kind == "frei"          # nicht repo-bezogen (A2)
    assert gh.check("rolle:wissen", Action("rest.read", repo=REPO)).kind == "abgelehnt"


def test_work_free_critical_needs_approval_once(broker, github, clock):
    gh = broker.github
    add(broker)
    assert gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/pulls", b"{}")).kind == "frei"
    merge = rules.rest_action("PUT", f"/repos/{REPO}/pulls/12/merge", b"{}")
    d1 = gh.check(BAU, merge)
    assert d1.kind == "freigabe" and d1.request_id and "pocket-github warte" in d1.message
    assert gh.check(BAU, merge).request_id == d1.request_id                # keine doppelte Anfrage
    assert len(gh.requests(BAU, open_only=True)) == 1
    gh.decide("tailnet:nutzer", d1.request_id, True)
    d2 = gh.check(BAU, merge)
    assert d2.kind == "frei" and d2.via == d1.request_id
    d3 = gh.check(BAU, merge)                                              # verbraucht: neue Anfrage
    assert d3.kind == "freigabe" and d3.request_id != d1.request_id
    # andere Rolle kann die Freigabe nicht nutzen
    gh.decide("tailnet:nutzer", d3.request_id, True)
    add(broker, "rolle:wissen")
    assert gh.check("rolle:wissen", merge).kind == "freigabe"
    # Freigabe verfällt nach 60 Minuten
    clock.advance(3601)
    assert gh.check(BAU, merge).kind == "freigabe"
    assert gh.request(BAU, d3.request_id)["state"] == "verfallen"


def test_binding_change_needs_new_approval(broker, github):
    gh = broker.github
    add(broker)
    a = rules.rest_action("POST", f"/repos/{REPO}/releases", b'{"tag_name": "v1"}')
    d = gh.check(BAU, a)
    gh.decide("tailnet:nutzer", d.request_id, True)
    b = rules.rest_action("POST", f"/repos/{REPO}/releases", b'{"tag_name": "v2"}')
    assert gh.check(BAU, b).kind == "freigabe"
    assert gh.check(BAU, a).kind == "frei"


def test_denied_and_max_open(broker, github):
    gh = broker.github
    add(broker)
    d = gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", b"{}"))
    gh.decide("tailnet:nutzer", d.request_id, False, "nein")
    assert gh.request(BAU, d.request_id)["state"] == "abgelehnt"
    for i in range(9):
        gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", json.dumps({"n": i}).encode()))
    gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", b'{"n": 99}'))
    d = gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", b'{"n": 100}'))
    assert d.kind == "abgelehnt" and d.code == "too_many"


def test_read_only_profile_rejects_writes(broker, github):
    gh = broker.github
    add(broker, "dienst:pocket-architektur", profile="nur-lesen")
    assert gh.check("dienst:pocket-architektur", Action("rest.read", repo=REPO)).kind == "frei"
    for a in (rules.rest_action("POST", f"/repos/{REPO}/pulls", b"{}"),
              rules.rest_action("PUT", f"/repos/{REPO}/pulls/1/merge", b"{}")):
        d = gh.check("dienst:pocket-architektur", a)
        assert d.kind == "abgelehnt" and "nur lesen" in d.message
    assert not gh.requests("dienst:pocket-architektur")


def test_lock_stops_github(broker, github):
    add(broker)
    broker.set_lock("nutzer", True)
    d = broker.github.check(BAU, Action("rest.read", repo=REPO))
    assert d.kind == "abgelehnt" and d.http_status == 423


def test_overrides_without_code(broker, github):
    gh = broker.github
    add(broker)
    dispatch = rules.rest_action("POST", f"/repos/{REPO}/actions/workflows/x/dispatches", b"{}")
    assert gh.check(BAU, dispatch).kind == "freigabe"
    gh.set_override("tailnet:nutzer", "workflow.dispatch", "arbeiten")
    assert gh.check(BAU, dispatch).kind == "frei"
    gh.set_override("tailnet:nutzer", "workflow.rerun", "freigabe")
    assert gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/actions/runs/1/rerun", b"")).kind == "freigabe"
    gh.set_override("tailnet:nutzer", "workflow.dispatch", "standard")
    assert gh.check(BAU, dispatch).kind == "freigabe"
    for op in ("ref.force", "ref.delete", "unknown.write"):
        with pytest.raises(BrokerError):
            gh.set_override("tailnet:nutzer", op, "arbeiten")
    with pytest.raises(BrokerError):
        gh.set_override("tailnet:nutzer", "ref.push.default", "arbeiten")   # je Repo geregelt


def test_repo_requests_flow(broker, github, clock):
    gh = broker.github
    r = gh.request_repo(BAU, "https://github.com/Owner/Repo-A.git", "für Spec 022")
    assert r["state"] == "angefragt" and r["repo"] == REPO
    assert gh.check(BAU, Action("rest.read", repo=REPO)).kind == "abgelehnt"     # erst nach Bestätigung
    assert any("fragt GitHub-Repo" in p.read_text() for p in broker.cfg.notify_dir.iterdir())
    gh.decide_repo("tailnet:nutzer", r["id"], True, {"default_rule": "frei"})
    e = gh.entry(BAU, REPO)
    assert e["default_rule"] == "frei" and e["workflow_rule"] == "freigabe" and e["origin"] == "anfrage"
    with pytest.raises(BrokerError):
        gh.request_repo(BAU, "../x", "zweck")
    r2 = gh.request_repo(BAU, OTHER, "zweck")
    clock.advance(8 * 86400)
    gh.expire()
    assert gh.store.one("SELECT state FROM github_repos WHERE id=?", (r2["id"],))["state"] == "verfallen"


def test_audit_records_and_aggregates_reads(broker, github):
    gh = broker.github
    add(broker)
    gh.set_context(BAU, "Spec 022 bauen", REPO)
    a = Action("rest.read", repo=REPO, target="GET /repos/x")
    for _ in range(5):
        gh.record(BAU, a, gh.check(BAU, a), "HTTP 200")
    w = rules.rest_action("POST", f"/repos/{REPO}/pulls", b"{}")
    for _ in range(2):
        gh.record(BAU, w, gh.check(BAU, w), "HTTP 201")
    rows = broker.store.audit_entries(event="github")
    assert len([r for r in rows if "rest.read" in r["target"]]) == 1
    assert len([r for r in rows if "pr.create" in r["target"]]) == 2
    assert all("Spec 022 bauen" in r["detail"] for r in rows)
    assert broker.store.verify_audit()[0]
    assert GH_TOKEN.encode() not in files_text(broker.cfg.data_dir)


def test_purpose_in_request(broker, github):
    gh = broker.github
    add(broker)
    d = gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", b"{}"))
    assert gh.request(BAU, d.request_id)["purpose"] == ""
    gh.set_purpose(BAU, d.request_id, "Release 1.0")
    assert gh.request(BAU, d.request_id)["purpose"] == "Release 1.0"
    gh.set_context(BAU, "Kontext X")
    d2 = gh.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", b'{"x": 1}'))
    assert gh.request(BAU, d2.request_id)["purpose"] == "Kontext X"
    with pytest.raises(BrokerError):
        gh.request("rolle:wissen", d.request_id)


# ---------- Rollen-API und CLI ----------

@pytest.fixture
def role_socket(broker):
    d = tempfile.mkdtemp(prefix="pkb-", dir="/tmp")
    who = {"identity": BAU}

    class Handler(roleapi.RoleHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(who["identity"], uid, pid)

    path = Path(d) / "role.sock"
    srv = roleapi.make_server(broker, str(path), handler=Handler)
    roleapi.serve_in_thread(srv)
    yield path, who
    srv.shutdown()
    srv.server_close()
    path.unlink(missing_ok=True)
    os.rmdir(d)


def cli(path, *args):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PKB_ROLE_SOCKET": str(path), "LANG": "C.UTF-8"}
    return subprocess.run(CLI + list(args), capture_output=True, env=env, timeout=30, text=True)


def test_cli_flow(broker, github, role_socket):
    path, _who = role_socket
    r = cli(path, "status")
    assert r.returncode == 0 and "rolle:bauen" in r.stdout and GH_TOKEN not in r.stdout + r.stderr
    r = cli(path, "repo", "anfragen", REPO, "--zweck", "Spec 022")
    assert r.returncode == 0 and "Repo-Anfrage" in r.stdout
    rid = broker.github.entries(BAU)[0]["id"]
    broker.github.decide_repo("tailnet:nutzer", rid, True)
    r = cli(path, "repos")
    assert REPO in r.stdout and "bestätigt" in r.stdout
    assert cli(path, "zweck", "PR für Spec 022", "--repo", REPO).returncode == 0
    d = broker.github.check(BAU, rules.rest_action("PUT", f"/repos/{REPO}/pulls/12/merge", b"{}"))
    r = cli(path, "anfragen")
    assert f"#{d.request_id}" in r.stdout and "pr.merge" in r.stdout
    assert cli(path, "zweck", "--anfrage", str(d.request_id), "mergen nach grüner CI").returncode == 0
    broker.github.decide("tailnet:nutzer", d.request_id, True)
    r = cli(path, "warte", str(d.request_id), "--max", "5s")
    assert r.returncode == 0 and "freigegeben" in r.stdout
    d2 = broker.github.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", b"{}"))
    broker.github.decide("tailnet:nutzer", d2.request_id, False)
    assert cli(path, "warte", str(d2.request_id), "--max", "2s").returncode == 1
    r = cli(path, "repo", "anfragen", "kaputt", "--zweck", "x y z")
    assert r.returncode == 2


def test_cli_broker_down():
    r = cli("/tmp/gibt-es-nicht.sock", "status")
    assert r.returncode == 69


# ---------- Seite ----------

@pytest.fixture
def ui(broker, clock):
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update({"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST})
    c.token = c.get("/broker/api/state").json()["csrf"]
    return c


def post(c, path, body=None):
    return c.post("/broker/api/" + path, json=body or {}, headers={"X-PKB-CSRF": c.token})


def test_page_token_repos_requests_rules(broker, github, ui, cfg):
    r = post(ui, "github/token", {"value": GH_TOKEN})
    assert r.status_code == 200 and r.json()["check"]["login"] == "nutzer"
    assert GH_TOKEN not in r.text
    st = ui.get("/broker/api/state").json()
    assert st["github"]["status"]["token"] and GH_TOKEN not in json.dumps(st)
    assert ui.get("/broker/api/github/suggestions").json()["repos"] == [REPO, OTHER]
    e = post(ui, "github/repos", {"identity": BAU, "repo": REPO, "default_rule": "frei"}).json()["entry"]
    assert e["default_rule"] == "frei" and e["actor"] == f"tailnet:{LOGIN}"
    assert post(ui, f"github/repos/{e['id']}/update", {"workflow_rule": "frei"}).json()["entry"]["workflow_rule"] == "frei"
    assert post(ui, f"github/repos/{e['id']}/update", {"workflow_rule": "egal"}).status_code == 400
    d = broker.github.check(BAU, rules.rest_action("POST", f"/repos/{REPO}/releases", b"{}"))
    assert post(ui, f"github/requests/{d.request_id}/approve").status_code == 200
    assert broker.github.request(BAU, d.request_id)["actor"] == f"tailnet:{LOGIN}"
    assert post(ui, "github/rules", {"op": "ref.force", "klass": "arbeiten"}).status_code == 403
    assert post(ui, "github/rules", {"op": "pr.create", "klass": "freigabe"}).status_code == 200
    assert post(ui, f"github/repos/{e['id']}/remove").status_code == 200
    assert GH_TOKEN.encode() not in files_text(cfg.data_dir, cfg.run_dir)
    assert ui.get("/broker/static/github.js").status_code == 200


def test_page_public_without_stepup(broker, github, clock):
    """Spec 034: von außen (Eigentümer laut Frontdoor) ändern ohne Step-up, Akteur github:…"""
    c = TestClient(web.create_app(broker, now=clock), base_url=f"https://{HOST}")
    c.headers.update({"X-PDC-Zone": "public", "Host": HOST})
    token = c.get("/broker/api/state").json()["csrf"]
    r = c.post("/broker/api/github/repos", json={"identity": BAU, "repo": REPO}, headers={"X-PKB-CSRF": token})
    assert r.status_code == 200 and r.json()["entry"]["actor"] == "github:eigentuemer"


# ---------- Probe (Spec 072) ----------

def test_probe_updates_status_file_at_once(broker, cfg):
    """pocket-github-mode liest die Statusdatei: Eine rote Probe muss dort sofort stehen, ohne auf den Takt zu warten."""
    put_token(broker)
    broker.github.record_probe("rolle:wissen", True, "owner/projekt: alles grün")
    assert json.loads(cfg.status_file.read_text())["github"]["probe"]["ok"] is True
    broker.github.record_probe(BAU, False, "owner/projekt: fehlgeschlagen: git clone")
    probe = json.loads(cfg.status_file.read_text())["github"]["probe"]
    assert probe["ok"] is False and probe["identity"] == BAU


def test_leaks_ignore_checkout_but_not_its_git_config(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("pocket_github", ROOT / "host" / "lib" / "pocket_github.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    fake = "ghp_" + "B" * 36
    clone = tmp_path / "klon"
    (clone / ".git").mkdir(parents=True)
    (clone / "test_x.py").write_text(fake)
    assert cli.leaks("sauber", root=tmp_path, checkout=clone) == []
    (clone / ".git" / "config").write_text(f"url = https://x:{fake}@github.com/owner/projekt")
    (tmp_path / "gitconfig").write_text(fake)
    assert sorted(cli.leaks(fake, root=tmp_path, checkout=clone)) == ["Ausgabe 1", "gitconfig", "klon/.git/config"]
