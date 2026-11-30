"""Spiegel je Repo und Quarantäne für die Push-Prüfung (FR-041, research.md Abschnitt 4, Variante V1).

Der Broker hält je Repo einen Bare-Spiegel unter ``/var/lib/pocket-broker/git/<owner>/<repo>.git`` (Abruf mit
Token). Ein Pack aus einem Push wird mit ``git index-pack --stdin --fix-thin`` in ein eigenes Objektverzeichnis
entpackt, der Spiegel dient als Alternate. Darin prüft der Broker, ob ``alt`` Vorfahr von ``neu`` ist
(Fast-Forward) und ob sich Dateien unter ``.github/workflows/`` oder ``.github/actions/`` ändern. Erst danach
erreicht der Push GitHub; die Quarantäne wird immer gelöscht.

Das Token steht nur in der Umgebung des ``git``-Prozesses des Brokers (``http.extraHeader`` über
``GIT_CONFIG_*``), nie auf der Kommandozeile (``ps``) und nie in einer Datei.
"""
import os
import re
import shutil
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from .rules import WORKFLOW_PATHS, ZERO

SHA = re.compile(r"[0-9a-f]{40}")


class Mirror:
    def __init__(self, root: Path, timeout: float = 600.0, git: str = "git"):
        self.root = Path(root)
        self.timeout = timeout
        self.git = git
        self.locks: dict[str, threading.Lock] = {}
        self.lock = threading.Lock()

    def _repo_lock(self, repo: str) -> threading.Lock:
        with self.lock:
            return self.locks.setdefault(repo, threading.Lock())

    def path(self, repo: str) -> Path:
        owner, name = repo.split("/", 1)
        return self.root / owner / f"{name}.git"

    def base_env(self) -> dict:
        home = str(self.root)
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0",
                "GIT_ASKPASS": "/bin/false", "SSH_ASKPASS": "/bin/false"}

    def _run(self, args, env, stdin=None, timeout=None) -> subprocess.CompletedProcess:
        return subprocess.run([self.git, *args], env=env, stdin=stdin, capture_output=True,
                              timeout=timeout or self.timeout, check=False)

    def update(self, repo: str, url: str, auth_header: str) -> bool:
        """Spiegel anlegen bzw. aktualisieren (Branches und Tags). False bei Fehlern (Prüfung dann Freigabe)."""
        p = self.path(repo)
        with self._repo_lock(repo):
            if not (p / "HEAD").exists():
                p.mkdir(parents=True, exist_ok=True)
                os.chmod(self.root, 0o700)
                r = self._run(["init", "--bare", "-q", str(p)], self.base_env())
                if r.returncode != 0:
                    return False
            env = self.base_env()
            env.update(GIT_DIR=str(p), GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.extraHeader",
                       GIT_CONFIG_VALUE_0=f"Authorization: {auth_header}")
            try:
                r = self._run(["fetch", "--prune", "--quiet", "--no-write-fetch-head", url,
                               "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*"], env)
            except subprocess.TimeoutExpired:
                return False
            finally:
                env.clear()
            return r.returncode == 0

    def remove(self, repo: str) -> None:
        shutil.rmtree(self.path(repo), ignore_errors=True)

    @contextmanager
    def quarantine(self, repo: str, pack: Path | None):
        qroot = self.root / ".quarantaene"
        qroot.mkdir(parents=True, exist_ok=True)
        qdir = Path(tempfile.mkdtemp(dir=qroot))
        try:
            objects = qdir / "objects"
            (objects / "pack").mkdir(parents=True)
            env = self.base_env()
            env.update(GIT_DIR=str(self.path(repo)), GIT_OBJECT_DIRECTORY=str(objects),
                       GIT_ALTERNATE_OBJECT_DIRECTORIES=str(self.path(repo) / "objects"))
            ok = (self.path(repo) / "HEAD").exists()
            if ok and pack is not None and pack.stat().st_size > 0:
                with open(pack, "rb") as f:
                    try:
                        r = self._run(["index-pack", "--stdin", "--fix-thin"], env, stdin=f)
                        ok = r.returncode == 0
                    except subprocess.TimeoutExpired:
                        ok = False
            yield Quarantine(self, env, ok)
        finally:
            shutil.rmtree(qdir, ignore_errors=True)


class Quarantine:
    def __init__(self, mirror: Mirror, env: dict, ok: bool):
        self.m = mirror
        self.env = env
        self.ok = ok

    def _git(self, *args) -> subprocess.CompletedProcess:
        return self.m._run(list(args), self.env, timeout=120)

    def has(self, sha: str) -> bool:
        return bool(SHA.fullmatch(sha)) and self._git("cat-file", "-e", f"{sha}^{{commit}}").returncode == 0

    def ref(self, name: str) -> str | None:
        r = self._git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}^{{commit}}")
        out = r.stdout.decode().strip()
        return out if r.returncode == 0 and SHA.fullmatch(out) else None

    def is_ancestor(self, old: str, new: str) -> bool | None:
        """True: Fast-Forward. False: nicht. None: Prüfung nicht möglich (Objekte fehlen)."""
        if not self.ok or not self.has(old) or not self.has(new):
            return None
        r = self._git("merge-base", "--is-ancestor", old, new)
        return {0: True, 1: False}.get(r.returncode)

    def workflow_changed(self, new: str, bases: list[str]) -> bool | None:
        """Ändert ``neu`` Workflow-Dateien gegenüber **allen** vertrauten Ständen (alter Stand, Default-Branch)?

        Gleicht der Inhalt unter ``.github/workflows`` und ``.github/actions`` einem vertrauten Stand, ist nichts
        Neues dabei (z. B. Default-Branch hineingemergt). None: Prüfung nicht möglich.
        """
        if not self.ok or not self.has(new):
            return None
        paths = [p.rstrip("/") for p in WORKFLOW_PATHS]
        bases = [b for b in bases if b and b != ZERO]
        if not bases:
            r = self._git("ls-tree", "-r", "--name-only", new, "--", *paths)
            return None if r.returncode else bool(r.stdout.strip())
        for b in bases:
            if not self.has(b):
                continue
            r = self._git("diff", "--name-only", b, new, "--", *paths)
            if r.returncode:
                return None
            if not r.stdout.strip():
                return False
        return True
