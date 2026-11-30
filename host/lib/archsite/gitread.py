"""Lesen aus Git, nur der committete Stand an HEAD (FR-003). Nie Arbeitskopie, nie ungetrackte Dateien."""
from __future__ import annotations

import os
import re
import subprocess

MAX_MARKDOWN = 1024 * 1024          # 1 MB je Markdown-Datei
MAX_IMAGE = 2 * 1024 * 1024         # 2 MB je Bild
_GITHUB = re.compile(r"^(?:https://(?:[^/@]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
                     r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


class GitError(Exception):
    pass


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TZ")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0",
               GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C")
    return env


class GitRepo:
    def __init__(self, path: str):
        self.path = path

    def _git(self, *args: str, input: bytes | None = None, check: bool = True) -> bytes:
        cmd = ["git", "-C", self.path, "-c", "core.fsmonitor=false", "-c", "core.quotePath=false", *args]
        try:
            p = subprocess.run(cmd, input=input, capture_output=True, env=_env(), timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise GitError(str(e)) from None
        if check and p.returncode != 0:
            raise GitError(p.stderr.decode(errors="replace").strip()[:200])
        return p.stdout

    def head(self) -> str | None:
        try:
            out = self._git("rev-parse", "--verify", "-q", "HEAD^{commit}").decode().strip()
        except GitError:
            return None
        return out if re.fullmatch(r"[0-9a-f]{40,64}", out) else None

    def branch(self) -> str:
        out = self._git("symbolic-ref", "--short", "-q", "HEAD", check=False).decode().strip()
        return out or "(ohne Zweig)"

    def commit_date(self, *paths: str) -> str:
        args = ["log", "-1", "--format=%cI", "HEAD"]
        if paths:
            args += ["--", *paths]
        try:
            return self._git(*args).decode().strip()
        except GitError:
            return ""

    def github(self) -> str:
        """owner/repo, falls origin auf GitHub zeigt, sonst leer. Die URL selbst wird nie ausgegeben."""
        url = self._git("config", "--get", "remote.origin.url", check=False).decode().strip()
        m = _GITHUB.match(url)
        return f"{m.group(1)}/{m.group(2)}" if m else ""

    def tree(self) -> dict[str, int]:
        """Pfad → Größe aller normalen Dateien an HEAD (keine Symlinks, keine Submodule)."""
        out = self._git("ls-tree", "-r", "-l", "-z", "--full-tree", "HEAD")
        files: dict[str, int] = {}
        for entry in out.split(b"\0"):
            if not entry:
                continue
            meta, _, name = entry.partition(b"\t")
            parts = meta.split()
            if len(parts) != 4 or parts[1] != b"blob" or parts[0] not in (b"100644", b"100755"):
                continue
            try:
                path = name.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if "\n" in path:
                continue
            files[path] = int(parts[3]) if parts[3].isdigit() else 0
        return files

    def read_many(self, paths: list[str]) -> dict[str, bytes]:
        """Inhalte an HEAD in einem Aufruf (git cat-file --batch)."""
        if not paths:
            return {}
        req = "".join(f"HEAD:{p}\n" for p in paths).encode("utf-8")
        out = self._git("cat-file", "--batch", input=req)
        result: dict[str, bytes] = {}
        pos = 0
        for p in paths:
            nl = out.find(b"\n", pos)
            if nl < 0:
                break
            header = out[pos:nl].split()
            pos = nl + 1
            if len(header) != 3 or header[1] != b"blob":
                continue
            size = int(header[2])
            result[p] = out[pos:pos + size]
            pos += size + 1
        return result


def is_repo_dir(path: str) -> bool:
    """Echter Checkout mit .git-Ordner (Worktrees mit .git-Datei zählen nicht, sie wären Doppelungen)."""
    git = os.path.join(path, ".git")
    return os.path.isdir(git) and not os.path.islink(git) and not os.path.islink(path)
