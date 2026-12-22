"""GitHub über den Broker (Spec 022), Phase 3: Git-Gateway mit echtem git gegen git http-backend als Attrappe.

Kette im Test: git (Rolle, insteadOf) → Gateway (127.0.0.1) → FakeGitServer (git http-backend, prüft Basic-Auth
mit dem Token wie github.com) → Bare-Repo. Das API-Ende (Default-Branch, Checks) ist die httpx-Attrappe.
"""
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from conftest import files_text
from github_fakes import GH_TOKEN, OTHER, REPO, add
from pocket_broker import peer
from pocket_broker.github import gateway, upstream
from pocket_broker.github.mirror import Mirror

BAU = "rolle:bauen"
BACKEND = next((p for p in ("/usr/lib/git-core/git-http-backend", "/usr/libexec/git-core/git-http-backend")
                if os.path.exists(p)), None)
pytestmark = pytest.mark.skipif(not shutil.which("git") or not BACKEND, reason="git oder git-http-backend fehlt")


class FakeGitServer(BaseHTTPRequestHandler):
    """github.com als git http-backend (CGI); verlangt Basic-Auth mit dem Token."""
    root: Path = None
    seen: list = []
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _body(self) -> bytes:
        if "chunked" in (self.headers.get("Transfer-Encoding") or ""):
            out = b""
            while True:
                n = int(self.rfile.readline().split(b";")[0], 16)
                if n == 0:
                    self.rfile.readline()
                    return out
                out += self.rfile.read(n)
                self.rfile.readline()
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def _cgi(self):
        body = self._body() if self.command == "POST" else b""
        auth = self.headers.get("Authorization", "")
        type(self).seen.append((self.command, self.path, auth))
        if auth != upstream.git_auth(GH_TOKEN):
            self.send_response(401)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        path, _, query = self.path.partition("?")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_PROJECT_ROOT": str(self.root),
               "GIT_HTTP_EXPORT_ALL": "1", "REQUEST_METHOD": self.command, "PATH_INFO": path,
               "QUERY_STRING": query, "CONTENT_TYPE": self.headers.get("Content-Type", ""),
               "CONTENT_LENGTH": str(len(body)), "REMOTE_USER": "x-access-token", "REMOTE_ADDR": "127.0.0.1",
               "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(self.root)}
        for h in ("Git-Protocol", "Content-Encoding"):
            if self.headers.get(h):
                env["HTTP_" + h.upper().replace("-", "_")] = self.headers[h]
        r = subprocess.run([BACKEND], input=body, capture_output=True, env=env, timeout=60)
        head, _, out = r.stdout.partition(b"\r\n\r\n")
        status, headers = 200, []
        for line in head.decode().split("\r\n"):
            k, _, v = line.partition(":")
            if k.lower() == "status":
                status = int(v.strip().split()[0])
            elif k:
                headers.append((k, v.strip()))
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = _cgi


def git(cwd, *args, env=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env, timeout=60)
    if check and r.returncode:
        raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
    return r


@pytest.fixture
def world(broker, github, cfg, tmp_path):
    """Upstream-Repo, FakeGitServer, Gateway, Rollen-Umgebung mit insteadOf."""
    up = tmp_path / "upstream"
    for repo in (REPO, OTHER):
        bare = up / f"{repo}.git"
        bare.mkdir(parents=True)
        git(bare, "init", "--bare", "-q", "-b", "main")
    seed = tmp_path / "seed"
    seed.mkdir()
    base_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path / "home"),
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "LANG": "C"}
    (tmp_path / "home").mkdir()
    git(seed, "init", "-q", "-b", "main", env=base_env)
    (seed / "README").write_text("a\n")
    (seed / ".github" / "workflows").mkdir(parents=True)
    (seed / ".github" / "workflows" / "ci.yml").write_text("on: push\n")
    git(seed, "add", ".", env=base_env)
    git(seed, "commit", "-qm", "start", env=base_env)
    git(seed, "push", "-q", str(up / f"{REPO}.git"), "main", env=base_env)

    FakeGitServer.root = up
    FakeGitServer.seen = []
    fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitServer)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    cfg.github_upstream = {"github.com": f"http://127.0.0.1:{fake.server_address[1]}"}

    who = {"identity": BAU}

    class Handler(gateway.GitHandler):
        @staticmethod
        def identify(conn):
            return peer.Peer(who["identity"], os.getuid(), 0)

    gw = gateway.make_server(broker, "127.0.0.1", 0, handler=Handler, mirror=Mirror(cfg.git_dir))
    gateway.serve_in_thread(gw)
    gitconfig = tmp_path / "home" / ".gitconfig"
    gitconfig.write_text(f'[url "http://127.0.0.1:{gw.server_address[1]}/"]\n'
                         "\tinsteadOf = https://github.com/\n\tinsteadOf = git@github.com:\n"
                         "[user]\n\tname = rolle\n\temail = rolle@example.invalid\n")
    env = dict(base_env, GIT_CONFIG_GLOBAL=str(gitconfig), GIT_TERMINAL_PROMPT="0")
    yield {"env": env, "tmp": tmp_path, "who": who, "up": up, "fake": FakeGitServer, "broker": broker}
    gw.shutdown()
    gw.server_close()
    fake.shutdown()


def clone(world, name="work", repo=REPO):
    d = world["tmp"] / name
    git(world["tmp"], "clone", "-q", f"https://github.com/{repo}", str(d), env=world["env"])
    return d


def commit(d, env, path="file.txt", text="x\n", msg="änderung"):
    p = d / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    git(d, "add", "-A", env=env)
    git(d, "commit", "-qm", msg, env=env)


def upstream_ref(world, ref, repo=REPO):
    r = git(world["up"] / f"{repo}.git", "rev-parse", "--verify", "-q", ref, check=False)
    return r.stdout.strip() or None


def test_clone_feature_branch_and_token_passes(world):
    b, env = world["broker"], world["env"]
    add(b)
    d = clone(world)
    assert (d / "README").exists()
    git(d, "switch", "-qc", "feature/x", env=env)
    commit(d, env)
    r = git(d, "push", "-u", "origin", "feature/x", env=env)
    assert upstream_ref(world, "refs/heads/feature/x") == git(d, "rev-parse", "HEAD").stdout.strip()
    commit(d, env, "file2.txt")
    git(d, "push", env=env)                                     # Fast-Forward
    assert upstream_ref(world, "refs/heads/feature/x") == git(d, "rev-parse", "HEAD").stdout.strip()
    auths = {a for _, _, a in world["fake"].seen}
    assert auths == {upstream.git_auth(GH_TOKEN)}                # Basic-Auth mit Token kommt oben an
    rows = b.store.audit_entries(event="github")
    assert any("ref.create" in r["target"] and "refs/heads/feature/x" in r["target"] for r in rows)
    assert any("ref.push" in r["target"] for r in rows)
    out = files_text(world["tmp"] / "work", world["tmp"] / "home") + r.stdout.encode() + r.stderr.encode()
    assert GH_TOKEN.encode() not in out and upstream.git_auth(GH_TOKEN).encode() not in out


def test_foreign_repo_and_unknown_identity(world):
    b, env = world["broker"], world["env"]
    add(b)
    r = git(world["tmp"], "clone", "-q", f"https://github.com/{OTHER}", "x", env=env, check=False)
    assert r.returncode != 0 and "repo anfragen" in r.stderr
    world["who"]["identity"] = "nutzer:1000"
    r = git(world["tmp"], "clone", "-q", f"https://github.com/{REPO}", "y", env=env, check=False)
    assert r.returncode != 0 and "unbekannte Identität" in r.stderr


def test_default_branch_needs_approval_then_same_push_works(world):
    b, env = world["broker"], world["env"]
    add(b)
    d = clone(world)
    commit(d, env)
    before = upstream_ref(world, "refs/heads/main")
    r = git(d, "push", "origin", "main", env=env, check=False)
    assert r.returncode != 0 and "[remote rejected]" in r.stderr and "Freigabe nötig: #" in r.stderr
    assert "Pocket-Broker" in r.stderr
    assert upstream_ref(world, "refs/heads/main") == before
    rid = b.github.requests(BAU, open_only=True)[0]["id"]
    b.github.decide("tailnet:nutzer", rid, True)
    git(d, "push", "origin", "main", env=env)
    assert upstream_ref(world, "refs/heads/main") == git(d, "rev-parse", "HEAD").stdout.strip()


def test_default_branch_rule_free_fast_forward_only(world):
    b, env = world["broker"], world["env"]
    add(b, default_rule="frei")
    d = clone(world)
    commit(d, env)
    git(d, "push", "origin", "main", env=env)                    # frei, Fast-Forward
    git(d, "commit", "-q", "--amend", "-m", "umgeschrieben", env=env)
    r = git(d, "push", "-f", "origin", "main", env=env, check=False)
    assert r.returncode != 0 and "Freigabe nötig" in r.stderr     # Force immer Freigabe
    assert b.github.requests(BAU, open_only=True)[0]["op"] == "ref.force"


def test_force_delete_tag_and_workflow(world):
    b, env = world["broker"], world["env"]
    add(b)
    d = clone(world)
    git(d, "switch", "-qc", "feature/y", env=env)
    commit(d, env)
    git(d, "push", "-q", "origin", "feature/y", env=env)
    git(d, "commit", "-q", "--amend", "-m", "neu", env=env)
    r = git(d, "push", "-f", "origin", "feature/y", env=env, check=False)
    assert "Freigabe nötig" in r.stderr
    r = git(d, "push", "origin", ":feature/y", env=env, check=False)
    assert "Freigabe nötig" in r.stderr and upstream_ref(world, "refs/heads/feature/y")
    git(d, "tag", "v1", env=env)
    r = git(d, "push", "origin", "v1", env=env, check=False)
    assert "Freigabe nötig" in r.stderr and not upstream_ref(world, "refs/tags/v1")
    git(d, "switch", "-qc", "feature/wf", "origin/main", env=env)
    commit(d, env, ".github/workflows/ci.yml", "on: push\njobs: {}\n")
    r = git(d, "push", "origin", "feature/wf", env=env, check=False)
    assert "Freigabe nötig" in r.stderr and not upstream_ref(world, "refs/heads/feature/wf")
    ops = {r["op"] for r in b.github.requests(BAU, open_only=True)}
    assert ops == {"ref.force", "ref.delete", "tag.push", "workflow.paths"}
    # Workflow-Regel je Repo abschaltbar
    b.github.update_repo("tailnet:nutzer", b.github.entry(BAU, REPO)["id"], {"workflow_rule": "frei"})
    git(d, "push", "-q", "origin", "feature/wf", env=env)
    # Branch mit unveränderten Workflow-Dateien (gleich wie Default-Branch) ist frei
    b.github.update_repo("tailnet:nutzer", b.github.entry(BAU, REPO)["id"], {"workflow_rule": "freigabe"})
    git(d, "switch", "-qc", "feature/plain", "origin/main", env=env)
    commit(d, env, "plain.txt")
    git(d, "push", "-q", "origin", "feature/plain", env=env)


def test_multi_ref_push_is_atomic(world):
    b, env = world["broker"], world["env"]
    add(b)
    d = clone(world)
    git(d, "switch", "-qc", "feature/a", env=env)
    commit(d, env, "a.txt")
    git(d, "tag", "v2", env=env)
    r = git(d, "push", "origin", "feature/a", "v2", env=env, check=False)
    assert r.returncode != 0 and not upstream_ref(world, "refs/heads/feature/a")
    req = b.github.requests(BAU, open_only=True)[0]
    assert {x["ref"] for x in req["display"]["refs"]} == {"refs/heads/feature/a", "refs/tags/v2"}
    rows = [x for x in b.store.audit_entries(event="github") if "offen" in x["result"]]
    assert len(rows) == 2


def test_read_only_profile_cannot_push(world):
    b, env = world["broker"], world["env"]
    add(b, profile="nur-lesen")
    d = clone(world)
    git(d, "switch", "-qc", "feature/z", env=env)
    commit(d, env)
    r = git(d, "push", "origin", "feature/z", env=env, check=False)
    assert r.returncode != 0 and "nur lesen" in r.stderr
    assert not b.github.requests(BAU)


def test_sealed_gives_clear_message(world, vault):
    b, env = world["broker"], world["env"]
    add(b)
    b.github.token.forget()
    vault.seal()
    r = git(world["tmp"], "clone", "-q", f"https://github.com/{REPO}", "z", env=env, check=False)
    assert r.returncode != 0 and "versiegelt" in r.stderr


def test_report_status_format():
    from pocket_broker.github.rules import RefCommand
    cmds = [RefCommand("0" * 40, "1" * 40, "refs/heads/main")]
    plain = gateway.report(cmds, {"report-status"}, {"refs/heads/main": "Freigabe nötig: #3"}, "x")
    assert plain == b"000eunpack ok\n" + gateway.pkt(b"ng refs/heads/main Freigabe n\xc3\xb6tig: #3\n") + b"0000"
    band = gateway.report(cmds, {"report-status", "side-band-64k"}, {}, "Hinweis")
    assert band.startswith(gateway.pkt(b"\x02Pocket-Broker: Hinweis\n")) and band.endswith(b"0000")


def test_gateway_only_loopback(broker):
    with pytest.raises(ValueError):
        gateway.make_server(broker, "0.0.0.0", 0)


# ---------- Probe von pocket-github (Phase 4): alle drei Eingänge, isolierte Konfiguration ----------

@pytest.mark.skipif(not shutil.which("gh"), reason="gh nicht installiert")
def test_probe_end_to_end(world, broker):
    import sys
    import tempfile

    from pocket_broker import roleapi
    from pocket_broker.github import api
    add(broker)
    # Spec 072: ein erfundenes Token in einer Testdatei des Repos darf die Probe nicht rot machen
    seed = world["tmp"] / "seed"
    (seed / "test_beispiel.py").write_text("TOKEN = 'ghp_" + "A" * 36 + "'\n")
    git(seed, "add", ".", env=world["env"])
    git(seed, "commit", "-qm", "Test-Token", env=world["env"])
    git(seed, "push", "-q", str(world["up"] / f"{REPO}.git"), "main", env=world["env"])
    d = Path(tempfile.mkdtemp(prefix="pkb-", dir="/tmp"))

    def fixed(base):
        class H(base):
            @staticmethod
            def identify(conn):
                pid, uid, _ = peer.peercred(conn)
                return peer.Peer(BAU, uid, pid)
        return H

    role = roleapi.make_server(broker, str(d / "role.sock"), handler=fixed(roleapi.RoleHandler))
    ghs = api.make_server(broker, str(d / "gh.sock"), handler=fixed(api.GhHandler))
    roleapi.serve_in_thread(role)
    api.serve_in_thread(ghs)
    try:
        gw = world["env"]["GIT_CONFIG_GLOBAL"]
        gateway_url = Path(gw).read_text().split('"')[1]
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "HOME": str(world["tmp"] / "home"),
               "PKB_ROLE_SOCKET": str(d / "role.sock"), "PKB_GH_SOCKET": str(d / "gh.sock"),
               "PKB_GIT_GATEWAY": gateway_url, "GH_TOKEN": "darf-nicht-zaehlen"}
        cli = Path(__file__).resolve().parents[2] / "host" / "lib" / "pocket_github.py"
        r = subprocess.run([sys.executable, "-I", str(cli), "probe", "--push"], capture_output=True, text=True,
                           env=env, timeout=180)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Branch löschen braucht Freigabe" in r.stdout and "Probe grün" in r.stdout
        assert broker.github.probe()["ok"] is True
        assert broker.github.status()["probe"]["identity"] == BAU
        assert any(x.startswith("refs/heads/pocket-probe/") for x in
                   git(world["up"] / f"{REPO}.git", "for-each-ref", "--format=%(refname)").stdout.split())
        assert GH_TOKEN not in r.stdout + r.stderr
    finally:
        role.shutdown()
        ghs.shutdown()
        shutil.rmtree(d, ignore_errors=True)
