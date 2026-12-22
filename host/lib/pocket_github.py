#!/usr/bin/env python3
"""pocket-github: GitHub über den Rechte-Broker (Spec 022). Das Token bleibt im Broker.

    pocket-github status                               Identität, Token vorhanden, eigene Repos, Arbeitskontext
    pocket-github repos                                eigene Repo-Liste mit Regeln
    pocket-github repo anfragen <owner>/<repo> --zweck "…" [--nur-lesen]
    pocket-github zweck "…" [--repo <owner>/<repo>]    Arbeitskontext setzen (gilt 4 Stunden)
    pocket-github zweck --anfrage <N> "…"              Zweck einer Freigabe-Anfrage nachreichen
    pocket-github anfragen                             eigene Freigabe-Anfragen
    pocket-github warte <N> [--max 30m]                bis der Nutzer #N entschieden hat
    pocket-github probe [--repo <owner>/<repo>] [--push]   Broker-Weg mit isolierter Konfiguration prüfen
    pocket-github inventur [--home <dir>] [--json]     Fundorte von GitHub-Tokens (nie Werte), Remotes

Gearbeitet wird mit ``gh`` und ``git`` wie gewohnt; der Broker erkennt die Rolle selbst (SO_PEERCRED, cgroup).
Braucht eine Aktion eine Freigabe, melden ``gh`` bzw. ``git`` „Freigabe nötig (#N)“: ``pocket-github warte N``,
danach denselben Befehl wiederholen.

Exit-Codes wie pocket-secret: 0 ok, 1 Fehler bzw. abgelehnt (warte), 2 Aufruf falsch, 69 Broker nicht erreichbar,
75 Tresor versiegelt bzw. nicht bereit, 77 nicht erlaubt.

Nur Standardbibliothek; Aufruf mit ``python3 -I``.
"""
import argparse
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SOCKET = os.environ.get("PKB_ROLE_SOCKET", "/run/pocket-broker/role.sock")
GH_SOCKET = os.environ.get("PKB_GH_SOCKET", "")      # Standard: aus dem Status des Brokers
GIT_GATEWAY = os.environ.get("PKB_GIT_GATEWAY", "")  # Standard: http://127.0.0.1:<git_port>/
TOKEN = re.compile(r"(github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,})")
URL_CRED = re.compile(r"https?://[^/\s:@]+:[^/\s@]+@(www\.)?github\.com")
REMOTE = re.compile(r"url\s*=\s*(?:https://(?:[^@/\s]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
                    r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?\s*$")
TEMPFAIL = {"sealed", "unavailable", "uninitialized", "rate_limited", "timeout", "paused"}
NOPERM = {"locked", "no_grant", "binding", "forbidden", "not_found", "denied", "too_many"}
MAX_WAIT = 30 * 60


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 120.0):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self.path)
        self.sock = s


class Unreachable(Exception):
    pass


def call(method: str, path: str, data: dict | None = None):
    conn = UnixConnection(SOCKET)
    body = json.dumps(data).encode() if data is not None else None
    try:
        conn.request(method, path, body=body, headers={"Content-Type": "application/json"} if body else {})
        r = conn.getresponse()
        raw = r.read()
    except (OSError, http.client.HTTPException) as e:
        raise Unreachable(f"Broker nicht erreichbar ({type(e).__name__}): läuft pocket-broker?") from None
    finally:
        conn.close()
    try:
        out = json.loads(raw or b"{}")
    except ValueError:
        out = {}
    return r.status, out


def fail(status: int, data: dict) -> int:
    code, msg = data.get("error", "?"), data.get("message", f"HTTP {status}")
    print(f"pocket-github: {code}: {msg}", file=sys.stderr)
    if code in TEMPFAIL:
        return 75
    if code in NOPERM:
        return 77
    return 2 if code == "bad_request" else 1


def parse_wait(value: str) -> int:
    m = re.fullmatch(r"(\d+)([smh]?)", value or "")
    if not m:
        raise argparse.ArgumentTypeError("Dauer wie 90s, 10m, 1h")
    return min(int(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600}[m.group(2)], MAX_WAIT)


def when(ts) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "–"


def cmd_status(_a) -> int:
    status, d = call("GET", "/v1/github/status")
    if status != 200:
        return fail(status, d)
    print(f"Identität: {d['identity']}  Tresor: {d.get('vault')}  Sperre: {'aktiv' if d.get('locked') else 'aus'}")
    print(f"GitHub-Zugang im Broker: {'ja' if d['token'] else 'nein'}  Socket für gh: {d['gh_socket']}  "
          f"Git-Gateway: 127.0.0.1:{d['git_port']}")
    c = d.get("context")
    print(f"Arbeitskontext: {c['purpose'] + (' (' + c['repo'] + ')' if c.get('repo') else '') + ', bis ' + when(c['expires']) if c else '–'}")
    print(f"Repos: {len([r for r in d['repos'] if r['state'] == 'bestätigt'])} bestätigt, "
          f"{len([r for r in d['repos'] if r['state'] == 'angefragt'])} angefragt (pocket-github repos)")
    return 0 if d["token"] and d.get("vault") == "ready" and not d.get("locked") else 75


def cmd_repos(_a) -> int:
    status, d = call("GET", "/v1/github/status")
    if status != 200:
        return fail(status, d)
    for r in d["repos"]:
        print(f"  {r['repo']:<40} {r['state']:<10} {r['profile']:<9} Default-Branch: {r['default_rule']:<12} "
              f"Workflows: {r['workflow_rule']}")
    if not d["repos"]:
        print("  (keine; pocket-github repo anfragen <owner>/<repo> --zweck \"…\")")
    return 0


def cmd_repo(a) -> int:
    if a.action != "anfragen":
        print("pocket-github: repo anfragen <owner>/<repo> --zweck \"…\"", file=sys.stderr)
        return 2
    status, d = call("POST", "/v1/github/repo-request", {"repo": a.repo, "purpose": a.zweck,
                                                          "profile": "nur-lesen" if a.nur_lesen else "arbeiten"})
    if status != 200:
        return fail(status, d)
    if d["state"] == "bestätigt":
        print(f"{d['repo']} steht schon in der Liste.")
    else:
        print(f"Repo-Anfrage #{d['id']} für {d['repo']} {'aktualisiert' if d.get('updated') else 'gestellt'}: "
              "wartet auf Bestätigung durch den Nutzer (/broker/).")
    return 0


def cmd_zweck(a) -> int:
    if a.anfrage:
        status, d = call("POST", f"/v1/github/requests/{a.anfrage}/purpose", {"purpose": a.text})
        if status != 200:
            return fail(status, d)
        print(f"Zweck für #{a.anfrage} nachgereicht.")
        return 0
    status, d = call("POST", "/v1/github/context", {"purpose": a.text, "repo": a.repo or ""})
    if status != 200:
        return fail(status, d)
    print(f"Arbeitskontext gesetzt bis {when(d['expires'])}.")
    return 0


def cmd_anfragen(_a) -> int:
    status, d = call("GET", "/v1/github/requests")
    if status != 200:
        return fail(status, d)
    for r in d["requests"]:
        print(f"  #{r['id']:<5} {r['state']:<11} {r['op']:<18} {r['repo'] or '-':<36} "
              f"{(r.get('display') or {}).get('target', '')[:60]}")
    if not d["requests"]:
        print("  (keine)")
    return 0


def cmd_warte(a) -> int:
    deadline = time.monotonic() + a.max
    while True:
        left = max(0, int(deadline - time.monotonic()))
        status, d = call("GET", f"/v1/github/requests/{a.id}?wait={min(60, left)}")
        if status != 200:
            return fail(status, d)
        if d["state"] != "offen" or left <= 0:
            break
    state = d["state"]
    if state == "freigegeben":
        print(f"#{a.id} freigegeben bis {when(d.get('valid_until'))}: denselben Befehl jetzt wiederholen.")
        return 0
    if state == "offen":
        print(f"#{a.id} ist noch offen.", file=sys.stderr)
        return 75
    print(f"#{a.id}: {state}{' – ' + d['reason'] if d.get('reason') else ''}", file=sys.stderr)
    return 1


# ---------- Probe (isolierte Konfiguration, research.md Abschnitt 8) ----------

def leaks(*texts: str, root: Path | None = None, checkout: Path | None = None) -> list[str]:
    """Wo steht ein Token-Muster? Nur Fundorte, nie Werte. Der Inhalt des geklonten Repos (``checkout``) zählt nicht,
    dort stehen oft erfundene Token in Tests (Spec 072); sein ``.git`` (Konfiguration, Logs) schon."""
    found = [f"Ausgabe {i + 1}" for i, t in enumerate(texts) if TOKEN.search(t or "")]
    if root:
        for p in root.rglob("*"):
            if checkout and p.is_relative_to(checkout) and not p.is_relative_to(checkout / ".git"):
                continue
            if p.is_file() and not p.is_symlink() and ".git/objects" not in str(p):
                try:
                    if TOKEN.search(p.read_text(errors="replace")):
                        found.append(str(p.relative_to(root)))
                except OSError:
                    pass
    return found


def cmd_probe(a) -> int:
    status, st = call("GET", "/v1/github/status")
    if status != 200:
        return fail(status, st)
    mine = [r for r in st["repos"] if r["state"] == "bestätigt" and r["profile"] == "arbeiten"]
    repo = (a.repo or (mine[0]["repo"] if mine else "")).lower()
    results: list[tuple[str, bool, str]] = []

    def step(name: str, ok: bool, note: str = ""):
        results.append((name, ok, note))
        print(f"{'ok  ' if ok else 'FEHL'} {name}{' – ' + note if note else ''}")

    step("Token im Broker", bool(st["token"]))
    step("Repo in der eigenen Liste (arbeiten)", bool(repo) and repo in {r["repo"] for r in mine},
         repo or "keins: pocket-github repo anfragen …")
    for tool in ("gh", "git"):
        step(f"{tool} vorhanden", bool(shutil.which(tool)))
    if not all(ok for _, ok, _ in results):
        return report_probe(results, repo)
    sock = GH_SOCKET or st["gh_socket"]
    gateway = GIT_GATEWAY or f"http://127.0.0.1:{st['git_port']}/"
    tmp = Path(tempfile.mkdtemp(prefix="pocket-github-probe-"))
    outputs: list[str] = []
    try:
        (tmp / "gh").mkdir()
        (tmp / "gh" / "config.yml").write_text(f"http_unix_socket: {sock}\n")
        (tmp / "gh" / "hosts.yml").write_text("github.com:\n    users:\n        pocket-probe:\n"
                                              "            oauth_token: pocket-broker\n    git_protocol: https\n"
                                              "    oauth_token: pocket-broker\n    user: pocket-probe\n")
        (tmp / "gitconfig").write_text(f'[url "{gateway}"]\n\tinsteadOf = https://github.com/\n'
                                       f"\tinsteadOf = git@github.com:\n[user]\n\tname = pocket-probe\n"
                                       "\temail = pocket-probe@localhost\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GH_", "GITHUB_", "GIT_"))}
        env.update(HOME=str(tmp), GH_CONFIG_DIR=str(tmp / "gh"), GIT_CONFIG_GLOBAL=str(tmp / "gitconfig"),
                   GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1",
                   GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1")

        def run(*args, cwd=None):
            r = subprocess.run(list(args), capture_output=True, text=True, env=env, cwd=cwd or tmp, timeout=300)
            outputs.extend([r.stdout, r.stderr])
            return r

        def short(r):
            return (r.stderr or r.stdout).strip().splitlines()[-1][:160] if (r.stderr or r.stdout).strip() else ""

        r = run("gh", "api", "user", "--jq", ".login")
        step("gh api user", r.returncode == 0, short(r) if r.returncode else "")
        r = run("gh", "api", f"repos/{repo}", "--jq", ".default_branch")
        step(f"gh api repos/{repo}", r.returncode == 0, short(r) if r.returncode else f"Default-Branch {r.stdout.strip()}")
        r = run("gh", "pr", "list", "-R", repo, "--limit", "1")
        step("gh pr list", r.returncode == 0, short(r) if r.returncode else "")
        r = run("git", "ls-remote", f"https://github.com/{repo}", "HEAD")
        step("git ls-remote", r.returncode == 0, short(r) if r.returncode else "")
        r = run("git", "clone", "-q", "--depth", "1", f"https://github.com/{repo}", str(tmp / "klon"))
        step("git clone über das Gateway", r.returncode == 0, short(r) if r.returncode else "")
        if a.push and r.returncode == 0:
            branch = f"pocket-probe/{time.strftime('%Y%m%d-%H%M%S')}"
            run("git", "switch", "-qc", branch, cwd=tmp / "klon")
            run("git", "commit", "-q", "--allow-empty", "-m", "pocket-github probe", cwd=tmp / "klon")
            r = run("git", "push", "-q", "origin", branch, cwd=tmp / "klon")
            step(f"git push {branch} (frei)", r.returncode == 0, short(r) if r.returncode else "")
            if r.returncode == 0:
                r = run("git", "push", "origin", f":{branch}", cwd=tmp / "klon")
                m = re.search(r"Freigabe nötig: #(\d+)", r.stderr)
                step("Branch löschen braucht Freigabe", r.returncode != 0 and bool(m),
                     f"Anfrage #{m.group(1)}: nach Freigabe 'git push origin :{branch}' oder auf GitHub löschen"
                     if m else short(r))
        found = leaks(*outputs, root=tmp, checkout=tmp / "klon")
        step("kein Token in Ausgaben und Konfiguration", not found, ", ".join(found)[:160])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return report_probe(results, repo)


def report_probe(results, repo: str) -> int:
    ok = all(r[1] for r in results)
    failed = [r[0] for r in results if not r[1]]
    detail = f"{repo or '-'}: " + ("alles grün" if ok else "fehlgeschlagen: " + ", ".join(failed))
    try:
        call("POST", "/v1/github/probe", {"ok": ok, "detail": detail})
    except Unreachable:
        pass
    print(("Probe grün: " if ok else "Probe NICHT grün: ") + detail)
    return 0 if ok else 1


# ---------- Inventur (FR-052): nur Fundorte, nie Werte ----------

def inventory(home: Path) -> dict:
    home = Path(home)
    files = [".config/gh/hosts.yml", ".config/gh/config.yml", ".gitconfig", ".config/git/config",
             ".git-credentials", ".config/git/credentials", ".netrc", ".bashrc", ".profile", ".bash_profile",
             ".zshrc", ".env", ".bash_history", ".claude/settings.json", ".claude/settings.local.json"]
    paths = [home / f for f in files]
    for pattern in (".config/environment.d/*", "roles/*/.env", "roles/*/.claude/settings*.json",
                    "roles/*/.git/config", "roles/*/*/.git/config", "roles/*/*/*/.git/config"):
        paths += sorted(home.glob(pattern))
    findings, remotes, mode = [], {}, {"http_unix_socket": False, "insteadof": False, "credential_helper": False,
                                       "placeholder": False}
    for p in paths:
        if not p.is_file() or p.is_symlink():
            continue
        try:
            text = p.read_text(errors="replace")
        except OSError:
            continue
        rel = str(p.relative_to(home))
        for n, line in enumerate(text.splitlines(), 1):
            if TOKEN.search(line):
                findings.append({"file": rel, "line": n, "kind": "Token-Muster"})
            elif URL_CRED.search(line):
                findings.append({"file": rel, "line": n, "kind": "Zugangsdaten in einer URL"})
            if re.match(r"\s*(export\s+)?(GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN)\s*=", line):
                findings.append({"file": rel, "line": n, "kind": "Token-Variable"})
            if rel == ".config/gh/config.yml" and line.startswith("http_unix_socket:") and line.split(":", 1)[1].strip():
                mode["http_unix_socket"] = True
            if rel == ".config/gh/hosts.yml" and re.search(r"oauth_token:\s*pocket-broker\s*$", line):
                mode["placeholder"] = True
            if rel == ".gitconfig":
                if re.search(r"insteadof\s*=\s*https://github\.com/", line, re.I):
                    mode["insteadof"] = True
                if re.search(r"helper\s*=.*gh(\s|\.exe)?.*auth git-credential", line):
                    mode["credential_helper"] = True
            if rel.endswith(".git/config"):
                m = REMOTE.search(line)
                if m:
                    role = rel.split("/")[1] if rel.startswith("roles/") else "-"
                    remotes.setdefault(role, set()).add(m.group(1).lower())
    return {"findings": findings, "remotes": {k: sorted(v) for k, v in sorted(remotes.items())}, "mode": mode}


def cmd_inventur(a) -> int:
    inv = inventory(Path(a.home or os.path.expanduser("~")))
    if a.json:
        print(json.dumps(inv, ensure_ascii=False))
        return 1 if inv["findings"] else 0
    print("GitHub-Tokens (nur Fundorte, nie Werte):")
    for f in inv["findings"]:
        print(f"  {f['file']}:{f['line']}  {f['kind']}")
    if not inv["findings"]:
        print("  keine")
    m = inv["mode"]
    print(f"Konfiguration: gh über den Broker {'ja' if m['http_unix_socket'] and m['placeholder'] else 'nein'}, "
          f"git über das Gateway {'ja' if m['insteadof'] else 'nein'}, Credential-Helper von gh "
          f"{'ja' if m['credential_helper'] else 'nein'}")
    print("Remotes je Rolle (Vorschläge für die Repo-Listen):")
    for role, repos in inv["remotes"].items():
        print(f"  {role}: {', '.join(repos)}")
    if not inv["remotes"]:
        print("  keine")
    return 1 if inv["findings"] else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pocket-github", description="GitHub über den Rechte-Broker")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="Identität, Token, Repos, Arbeitskontext")
    sub.add_parser("repos", help="eigene Repo-Liste")
    r = sub.add_parser("repo", help="repo anfragen <owner>/<repo> --zweck …")
    r.add_argument("action", choices=["anfragen"])
    r.add_argument("repo")
    r.add_argument("--zweck", "--purpose", required=True)
    r.add_argument("--nur-lesen", action="store_true")
    z = sub.add_parser("zweck", help="Arbeitskontext setzen oder Zweck nachreichen")
    z.add_argument("text")
    z.add_argument("--repo")
    z.add_argument("--anfrage", type=int)
    sub.add_parser("anfragen", help="eigene Freigabe-Anfragen")
    w = sub.add_parser("warte", help="auf die Entscheidung zu #N warten")
    w.add_argument("id", type=int)
    w.add_argument("--max", type=parse_wait, default=MAX_WAIT)
    pr = sub.add_parser("probe", help="Broker-Weg mit isolierter Konfiguration prüfen")
    pr.add_argument("--repo")
    pr.add_argument("--push", action="store_true", help="auch Push auf einen Wegwerf-Branch pocket-probe/…")
    inv = sub.add_parser("inventur", help="Fundorte von GitHub-Tokens (nie Werte) und Remotes")
    inv.add_argument("--home")
    inv.add_argument("--json", action="store_true")
    return p


COMMANDS = {"status": cmd_status, "repos": cmd_repos, "repo": cmd_repo, "zweck": cmd_zweck,
            "anfragen": cmd_anfragen, "warte": cmd_warte, "probe": cmd_probe, "inventur": cmd_inventur}


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return COMMANDS[a.cmd](a)
    except Unreachable as e:
        print(f"pocket-github: {e}", file=sys.stderr)
        return 69


if __name__ == "__main__":
    sys.exit(main())
