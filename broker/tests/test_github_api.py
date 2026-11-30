"""GitHub über den Broker (Spec 022), Phase 2: API-Eingang gh.sock (REST, GraphQL, Weiterleitungen, Bereinigung)."""
import http.client
import json
import os
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import pytest

from conftest import files_text
from github_fakes import GH_TOKEN, OTHER, REPO, add
from pocket_broker import peer
from pocket_broker.github import api, graphql

BAU = "rolle:bauen"


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=20)
        self.path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(self.path)
        self.sock = s


@pytest.fixture
def gh_sock(broker, github):
    d = tempfile.mkdtemp(prefix="pkb-", dir="/tmp")
    who = {"identity": BAU}

    class Handler(api.GhHandler):
        @staticmethod
        def identify(conn):
            pid, uid, _ = peer.peercred(conn)
            return peer.Peer(who["identity"], uid, pid)

    path = Path(d) / "gh.sock"
    srv = api.make_server(broker, str(path), handler=Handler)
    api.serve_in_thread(srv)
    yield path, who
    srv.shutdown()
    srv.server_close()
    shutil.rmtree(d, ignore_errors=True)


def req(path, method, url, body=None, host="api.github.com", headers=None):
    c = UnixConnection(str(path))
    h = {"Host": host, "Authorization": "token pocket-broker", "Content-Type": "application/json"}
    h.update(headers or {})
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    c.request(method, url, body=data, headers=h)
    r = c.getresponse()
    raw = r.read()
    c.close()
    try:
        out = json.loads(raw)
    except ValueError:
        out = raw
    return r.status, out, {k.lower(): v for k, v in r.getheaders()}


def calls(fake, method=None, path=None):
    return [c for c in fake.calls if (not method or c.method == method) and (not path or c.url.path == path)]


def test_token_replaced_and_response_cleaned(broker, github, gh_sock):
    path, _ = gh_sock
    add(broker)
    github.reflect_token = True
    st, data, h = req(path, "GET", "/user")
    assert st == 200 and data["login"] == "nutzer"
    assert GH_TOKEN not in json.dumps(data) and "[entfernt]" in data["echo"]
    assert "github-authentication-token-expiration" not in h          # Rechteumfang bleibt im Broker
    assert calls(github, "GET", "/user")[0].headers["authorization"] == f"token {GH_TOKEN}"
    assert GH_TOKEN.encode() not in files_text(broker.cfg.data_dir, broker.cfg.run_dir)


def test_foreign_repo_and_no_list(broker, github, gh_sock):
    path, who = gh_sock
    st, data, _ = req(path, "GET", f"/repos/{REPO}/pulls")
    assert st == 403 and "Keine Repo-Liste" in data["message"]
    add(broker)
    st, data, _ = req(path, "GET", f"/repos/{OTHER}/pulls")
    assert st == 403 and f"pocket-github repo anfragen {OTHER}" in data["message"]
    assert not calls(github, path=f"/repos/{OTHER}/pulls")
    who["identity"] = "nutzer:1000"
    assert req(path, "GET", f"/repos/{REPO}/pulls")[0] == 403


def test_merge_needs_approval_and_head_binding(broker, github, gh_sock):
    path, _ = gh_sock
    add(broker)
    st, data, _ = req(path, "PUT", f"/repos/{REPO}/pulls/12/merge", {"merge_method": "squash"})
    assert st == 403 and "Freigabe nötig (#" in data["message"]
    assert not calls(github, "PUT")
    rid = broker.github.requests(BAU, open_only=True)[0]["id"]
    assert broker.github.requests(BAU)[0]["display"]["head"] == "a" * 40
    broker.github.decide("tailnet:nutzer", rid, True)
    github.heads[12] = "c" * 40                   # neuer Kopf-Commit: Freigabe passt nicht mehr
    st, data, _ = req(path, "PUT", f"/repos/{REPO}/pulls/12/merge", {"merge_method": "squash"})
    assert st == 403 and not calls(github, "PUT")
    github.heads[12] = "a" * 40
    st, data, _ = req(path, "PUT", f"/repos/{REPO}/pulls/12/merge", {"merge_method": "squash"})
    assert st == 200 and len(calls(github, "PUT")) == 1
    st, _, _ = req(path, "PUT", f"/repos/{REPO}/pulls/12/merge", {"merge_method": "squash"})
    assert st == 403 and len(calls(github, "PUT")) == 1   # einmalig


def test_work_is_free_unknown_write_needs_approval(broker, github, gh_sock):
    path, _ = gh_sock
    add(broker)
    assert req(path, "POST", f"/repos/{REPO}/issues/3/comments", {"body": "x"})[0] == 201
    assert req(path, "POST", f"/repos/{REPO}/actions/runs/7/rerun")[0] == 201
    st, data, _ = req(path, "POST", f"/repos/{REPO}/actions/workflows/ci.yml/dispatches", {"ref": "main"})
    assert st == 403 and "Freigabe nötig" in data["message"]
    st, data, _ = req(path, "POST", f"/repos/{REPO}/irgendwas-neues", {})
    assert st == 403 and "Freigabe nötig" in data["message"]
    st, data, _ = req(path, "POST", f"/repos/{REPO}/actions/runs/7/pending_deployments", {})
    assert st == 403 and "Freigabe nötig" in data["message"]


def test_graphql_rules(broker, github, gh_sock):
    path, _ = gh_sock
    add(broker)
    q = {"query": "query($o:String!,$n:String!){repository(owner:$o,name:$n){pullRequests{totalCount}}}",
         "variables": {"o": "owner", "n": "repo-b"}}
    st, data, _ = req(path, "POST", "/graphql", q)
    assert st == 200 and "repo anfragen owner/repo-b" in data["errors"][0]["message"]
    q["variables"]["n"] = "repo-a"
    st, data, _ = req(path, "POST", "/graphql", q)
    assert st == 200 and data["data"]["ok"]
    create = {"query": "mutation($i:CreatePullRequestInput!){createPullRequest(input:$i){pullRequest{number}}}",
              "variables": {"i": {"repositoryId": "R_repoa", "baseRefName": "main", "headRefName": "f", "title": "t"}}}
    assert "errors" not in req(path, "POST", "/graphql", create)[1]
    create["variables"]["i"]["repositoryId"] = "R_repob"
    assert "nicht in der Liste" in req(path, "POST", "/graphql", create)[1]["errors"][0]["message"]
    merge = {"query": 'mutation{ x: mergePullRequest(input:{pullRequestId:"PR_12"}){clientMutationId} }'}
    st, data, _ = req(path, "POST", "/graphql", merge)
    assert "Freigabe nötig" in data["errors"][0]["message"]
    r = broker.github.requests(BAU, open_only=True)[0]
    assert r["op"] == "pr.merge" and r["display"]["head"] == "a" * 40
    broker.github.decide("tailnet:nutzer", r["id"], True)
    assert "errors" not in req(path, "POST", "/graphql", merge)[1]
    hidden = {"query": "mutation{ ...F } fragment F on Mutation { deleteRef(input:{refId:\"x\"}){clientMutationId} }"}
    assert "Freigabe nötig" in req(path, "POST", "/graphql", hidden)[1]["errors"][0]["message"]
    assert "Freigabe nötig" in req(path, "POST", "/graphql", b"{kaputt")[1]["errors"][0]["message"]


def test_graphql_parser_details():
    def nodes(ids):
        return {i: REPO for i in ids}
    a = graphql.action(json.dumps({"query": "mutation{addPullRequestReview(input:{pullRequestId:\"P\", event: APPROVE}){clientMutationId}}"}).encode(), nodes, lambda n: None)
    assert a.op == "pr.review"
    a = graphql.action(json.dumps({"query": "mutation{addPullRequestReview(input:{pullRequestId:\"P\", event: COMMENT}){clientMutationId}}"}).encode(), nodes, lambda n: None)
    assert a.op == "pr.comment" and a.repo == REPO
    a = graphql.action(json.dumps({"query": "query A{viewer{login}} mutation B{mergePullRequest(input:{pullRequestId:\"P\"}){clientMutationId}}",
                                   "operationName": "A"}).encode(), nodes, lambda n: None)
    assert a.op == "graphql.read"
    a = graphql.action(json.dumps({"query": "query A{viewer{login}} mutation B{mergePullRequest(input:{pullRequestId:\"P\"}){clientMutationId}}"}).encode(), nodes, lambda n: None)
    assert a.op == "pr.merge"     # ohne operationName: das Kritischste zählt
    a = graphql.action(json.dumps({"query": "subscription{x}"}).encode(), nodes, lambda n: None)
    assert a.klass == "freigabe"
    a = graphql.action(json.dumps({"query": "mutation{addComment(input:{body:\"x\"}){clientMutationId}}"}).encode(), nodes, lambda n: None)
    assert a.display.get("repo_unklar")


def test_read_only_service_and_other_hosts(broker, github, gh_sock):
    path, who = gh_sock
    who["identity"] = "dienst:pocket-architektur"
    add(broker, "dienst:pocket-architektur", profile="nur-lesen")
    assert req(path, "GET", f"/repos/{REPO}/pulls")[0] == 200
    st, data, _ = req(path, "POST", f"/repos/{REPO}/issues/1/comments", {"body": "x"})
    assert st == 403 and "nur lesen" in data["message"]
    assert not broker.github.requests("dienst:pocket-architektur")
    assert req(path, "GET", "/x", host="example.org")[0] == 403
    assert req(path, "GET", "/x", host="github.com")[0] == 403


def test_content_host_without_token(broker, github, gh_sock):
    path, _ = gh_sock
    add(broker)
    st, _, _ = req(path, "GET", "/logs/1.txt?sig=abc", host="productionresultssa0.blob.core.windows.net")
    assert st == 200
    c = github.calls[-1]
    assert c.url.host == "productionresultssa0.blob.core.windows.net" and "authorization" not in c.headers
    assert req(path, "POST", "/x", host="codeload.github.com")[0] == 403


def test_sealed_and_locked(broker, github, gh_sock, vault):
    path, _ = gh_sock
    add(broker)
    broker.github.token.forget()
    vault.seal()
    st, data, _ = req(path, "GET", "/user")
    assert st == 503 and "versiegelt" in data["message"]
    vault.sealed = False
    broker.set_lock("nutzer", True)
    assert req(path, "GET", "/user")[0] == 423


# ---------- Ende-zu-Ende mit echtem gh ----------

def gh_env(tmp_path, sock):
    cfgdir = tmp_path / "gh"
    cfgdir.mkdir()
    (cfgdir / "config.yml").write_text(f"http_unix_socket: {sock}\n")
    (cfgdir / "hosts.yml").write_text("github.com:\n    oauth_token: pocket-broker\n    user: rolle\n"
                                      "    git_protocol: https\n")
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GH_CONFIG_DIR": str(cfgdir), "HOME": str(tmp_path),
            "GH_NO_UPDATE_NOTIFIER": "1", "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1", "LANG": "C.UTF-8"}


@pytest.mark.skipif(not shutil.which("gh"), reason="gh nicht installiert")
def test_real_gh_over_socket(broker, github, gh_sock, tmp_path):
    path, _ = gh_sock
    add(broker)
    env = gh_env(tmp_path, path)

    def gh(*args):
        return subprocess.run(["gh", *args], capture_output=True, text=True, env=env, timeout=30)

    r = gh("api", "user")
    assert r.returncode == 0 and '"login":"nutzer"' in r.stdout.replace(" ", "")
    assert gh("auth", "token").stdout.strip() == "pocket-broker"
    r = gh("api", f"repos/{REPO}/pulls")
    assert r.returncode == 0
    r = gh("api", "-X", "PUT", f"repos/{REPO}/pulls/12/merge")
    assert r.returncode != 0 and "Freigabe nötig" in r.stderr
    r = gh("api", "graphql", "-f", 'query=mutation{mergePullRequest(input:{pullRequestId:"PR_12"}){clientMutationId}}')
    assert r.returncode != 0 and "Freigabe nötig" in r.stderr
    r = gh("api", f"repos/{OTHER}")
    assert r.returncode != 0 and "repo anfragen" in r.stderr
    out = files_text(tmp_path) + files_text(broker.cfg.data_dir)
    assert GH_TOKEN.encode() not in out
