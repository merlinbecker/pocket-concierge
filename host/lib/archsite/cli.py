"""pocket-architektur: Architektur-Seite bauen (Spec 019).

    pocket-architektur build [--force]   Repos prüfen, bei neuem HEAD neu bauen, status.json immer schreiben
    pocket-architektur status            eine Zeile für pocket-status
    pocket-architektur check             Repos und Diagramme prüfen, nichts schreiben
    pocket-architektur links <repo>      kaputte relative Links eines Repos ausgeben (Datei:Zeile → Ziel), nur lesen;
                                         <repo> ist ein Pfad zu einem Git-Checkout, Exit 1 bei kaputten Links

Umgebung (setzt die Unit): POCKET_ARCHITEKTUR_OUT (Ausgabe), POCKET_ARCHITEKTUR_CACHE (Cache),
POCKET_ARCHITEKTUR_ROLES_DIR (Standard ~/roles), POCKET_ARCHITEKTUR_CONF (Standard /etc/pocket-concierge/architektur.conf),
PLANTUML_JAR, dazu POCKET_CONCIERGE_ROLES und POCKET_CONCIERGE_ROLE_TYPES aus pocket-concierge.env.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from . import build as b
from .discover import Conf, Repo, discover, parse_conf
from .gitread import is_repo_dir
from .status import collect

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools", "plantuml")


def log(msg: str) -> None:
    print(f"[pocket-architektur] {msg}", flush=True)


def _pumldoc():
    sys.path.insert(0, os.path.abspath(TOOLS))
    try:
        import pumldoc  # noqa: PLC0415
        return pumldoc
    except ImportError:
        return None
    finally:
        sys.path.pop(0)


def settings(env: dict) -> dict:
    home = os.path.expanduser("~")
    return {
        "out": env.get("POCKET_ARCHITEKTUR_OUT") or os.path.join(home, "sites", "architektur"),
        "cache": env.get("POCKET_ARCHITEKTUR_CACHE") or os.path.join(home, ".cache", "pocket-architektur"),
        "roles": env.get("POCKET_ARCHITEKTUR_ROLES_DIR") or os.path.join(home, "roles"),
        "conf": env.get("POCKET_ARCHITEKTUR_CONF", "/etc/pocket-concierge/architektur.conf"),
        "jar": env.get("PLANTUML_JAR", ""),
        "broker_status": env.get("POCKET_ARCHITEKTUR_BROKER_STATUS", "/run/pocket-broker/status.json"),
    }


def load_conf(path: str) -> Conf:
    try:
        with open(path, encoding="utf-8") as f:
            return parse_conf(f.read())
    except FileNotFoundError:
        return Conf()
    except (OSError, UnicodeDecodeError) as e:
        c = Conf()
        c.warnings.append(f"architektur.conf nicht lesbar: {e}")
        return c


def renderer_for(jar: str, cache: str):
    pd = _pumldoc()
    if pd is None or not jar or not os.path.isfile(jar):
        return None, ""
    key = pd.toolchain_key(jar)
    return (lambda sources: pd.render_sources(sources, jar, os.path.join(cache, "diagramme"))), key


def write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = os.path.join(os.path.dirname(path), f".{os.path.basename(path)}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def cmd_build(s: dict, force: bool, env: dict) -> int:
    t0 = time.time()
    repos, warnings = discover(s["roles"], env, load_conf(s["conf"]))
    for w in warnings:
        log(f"Hinweis: {w}")
    render, key = renderer_for(s["jar"], s["cache"])
    fp = b.fingerprint(repos, key)
    state_path = os.path.join(s["cache"], "state.json")
    try:
        with open(state_path, encoding="utf-8") as f:
            old = json.load(f).get("fingerprint")
    except (OSError, ValueError, AttributeError):
        old = None
    changed = force or old != fp or not os.path.isfile(os.path.join(s["out"], "index.html"))
    if changed:
        git_warnings: list[str] = []
        data = [b.load_repo(r, git_warnings) for r in repos]
        for w in git_warnings:
            log(f"Hinweis: {w}")
        site = b.build_site(data, render)
        written, removed = b.sync_output(site.files, s["out"], keep={"status.json"})
        c = site.counters
        write_json(state_path, {"fingerprint": fp, "built": int(time.time()), "broken_links": c["broken"]})
        for d in data:
            if d.broken:
                log(f"{d.repo.key}: {len(d.broken)} kaputte Links")
        log(f"gebaut: {len(data)} Repos, {len(site.files)} Dateien ({written} neu, {removed} entfernt), "
            f"{c['diagrams']} Diagramme, {c['errors']} fehlerhaft, {c['mermaid']} nicht migriert, "
            f"{c['broken']} kaputte Links, "
            f"{time.time() - t0:.1f} s{'' if render else ', ohne PlantUML'}")
    write_json(os.path.join(s["out"], "status.json"), collect(broker_status=s["broker_status"]))
    return 0


def cmd_status(s: dict) -> int:
    try:
        with open(os.path.join(s["cache"], "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        built = int(state.get("built", 0))
        broken = state.get("broken_links")
    except (OSError, ValueError, TypeError, AttributeError):
        print("Architektur: noch nicht gebaut")
        return 0
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(built))
    jar = "mit PlantUML" if s["jar"] and os.path.isfile(s["jar"]) else "ohne PlantUML"
    links = f", {broken} kaputte Links" if isinstance(broken, int) and not isinstance(broken, bool) else ""
    print(f"Architektur: /architektur/ zuletzt gebaut {stamp} ({jar}{links})")
    return 0


def cmd_check(s: dict, env: dict) -> int:
    repos, warnings = discover(s["roles"], env, load_conf(s["conf"]))
    for r in repos:
        d = b.load_repo(r, warnings)
        b.build_site([d], None)
        print(f"{r.key}: {d.problem or 'ok'}, {len(d.specs)} Specs, {len(d.chapters)} Kapitel, "
              f"{len(d.broken)} kaputte Links")
    for w in warnings:
        print(f"Hinweis: {w}")
    return 0


def cmd_links(path: str) -> int:
    """Kaputte relative Links eines Repos (committeter Stand an HEAD), ohne Netz, ohne zu schreiben."""
    path = os.path.abspath(path)
    if not is_repo_dir(path) and not os.path.exists(os.path.join(path, ".git")):
        print(f"kein Git-Checkout: {path}", file=sys.stderr)
        return 2
    warnings: list[str] = []
    d = b.load_repo(Repo("repo", os.path.basename(path), path, ""), warnings)
    for w in warnings:
        print(f"Hinweis: {w}", file=sys.stderr)
    if d.problem:
        print(f"Fehler: {d.problem}", file=sys.stderr)
        return 2
    site = b.build_site([d], None)
    for x in d.broken:
        print(f"{x.file}:{x.line} → {x.target}")
    print(f"{len(d.broken)} kaputte Links ({len(site.displayed(d))} Dateien geprüft, Stand {d.head[:7]})",
          file=sys.stderr)
    return 1 if d.broken else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pocket-architektur", description="Architektur-Seite bauen (Spec 019)")
    sub = p.add_subparsers(dest="cmd", required=True)
    bp = sub.add_parser("build")
    bp.add_argument("--force", action="store_true")
    sub.add_parser("status")
    sub.add_parser("check")
    lp = sub.add_parser("links", help="kaputte relative Links eines Repos ausgeben")
    lp.add_argument("repo", help="Pfad zu einem Git-Checkout")
    a = p.parse_args(argv)
    if a.cmd == "links":
        return cmd_links(a.repo)
    env = dict(os.environ)
    s = settings(env)
    os.umask(0o022)
    if a.cmd == "build":
        return cmd_build(s, a.force, env)
    if a.cmd == "status":
        return cmd_status(s)
    return cmd_check(s, env)
