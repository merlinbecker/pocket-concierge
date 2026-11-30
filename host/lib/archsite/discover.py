"""Repos finden (FR-001, FR-002): Rollen vom Typ `bauen`, Unterordner mit .git, eine Ebene tief,
plus optionale /etc/pocket-concierge/architektur.conf (contracts/architektur-conf.md)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from .gitread import is_repo_dir

KEY = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")
ROLE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
BUILD_TYPE = "bauen"


@dataclass
class Repo:
    key: str
    title: str
    path: str              # nur serverseitig, nie in der Ausgabe
    role: str              # nur serverseitig


@dataclass
class Conf:
    order: list[str] = field(default_factory=list)
    titles: dict[str, str] = field(default_factory=dict)
    exclude: set[str] = field(default_factory=set)
    repos: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_conf(text: str) -> Conf:
    conf = Conf()
    for n, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*$", "", raw).strip()
        if not line:
            continue
        parts = line.split(None, 2)
        cmd, args = parts[0], parts[1:]
        if cmd == "order" and args:
            keys = line.split()[1:]
            bad = [k for k in keys if not KEY.match(k)]
            if bad:
                conf.warnings.append(f"architektur.conf Zeile {n}: ungültiger Schlüssel {bad[0]}")
            conf.order += [k for k in keys if KEY.match(k)]
        elif cmd == "title" and len(args) == 2 and KEY.match(args[0]):
            conf.titles[args[0]] = args[1].strip()[:80]
        elif cmd == "exclude" and len(args) == 1 and KEY.match(args[0]):
            conf.exclude.add(args[0])
        elif cmd == "repo" and len(args) == 2 and KEY.match(args[0]) and os.path.isabs(args[1].strip()):
            conf.repos.append((args[0], args[1].strip()))
        else:
            conf.warnings.append(f"architektur.conf Zeile {n}: nicht verstanden, ignoriert")
    return conf


def build_roles(env: dict) -> list[str]:
    """Rollen vom Typ `bauen` aus POCKET_CONCIERGE_ROLES und POCKET_CONCIERGE_ROLE_TYPES."""
    types = {}
    for pair in env.get("POCKET_CONCIERGE_ROLE_TYPES", "").split():
        name, _, typ = pair.partition("=")
        types[name] = typ
    return [r for r in env.get("POCKET_CONCIERGE_ROLES", "").split() if ROLE.match(r) and types.get(r) == BUILD_TYPE]


def key_for(name: str) -> str | None:
    key = re.sub(r"[._]+", "-", name.lower())
    return key if KEY.match(key) else None


def discover(roles_dir: str, env: dict, conf: Conf | None = None) -> tuple[list[Repo], list[str]]:
    conf = conf or Conf()
    warnings = list(conf.warnings)
    found: list[tuple[str, str, str]] = []          # (name, role, path)
    for role in build_roles(env):
        base = os.path.join(roles_dir, role)
        try:
            names = sorted(os.listdir(base))
        except OSError as e:
            warnings.append(f"Rolle {role}: Arbeitsverzeichnis nicht lesbar ({e.strerror})")
            continue
        for name in names:
            path = os.path.join(base, name)
            if name.startswith(".") or not is_repo_dir(path):
                continue
            found.append((name, role, path))
    counts: dict[str, int] = {}
    for name, _, _ in found:
        k = key_for(name)
        if k:
            counts[k] = counts.get(k, 0) + 1
    repos: dict[str, Repo] = {}
    for name, role, path in found:
        k = key_for(name)
        if not k:
            warnings.append(f"Repo-Ordner mit ungültigem Namen übersprungen (Rolle {role})")
            continue
        if counts[k] > 1:
            k = key_for(f"{role}--{name}") or k
        if k in repos:
            continue
        repos[k] = Repo(k, name, path, role)
    for k, path in conf.repos:
        if k in repos:
            warnings.append(f"architektur.conf: Schlüssel {k} gibt es schon, Zeile ignoriert")
        elif is_repo_dir(path):
            repos[k] = Repo(k, k, path, "")
        else:
            warnings.append(f"architektur.conf: {k} ist kein lesbarer Git-Checkout")
    for k in list(repos):
        if k in conf.exclude:
            del repos[k]
        elif k in conf.titles:
            repos[k].title = conf.titles[k]
    rank = {k: i for i, k in enumerate(conf.order)}
    ordered = sorted(repos.values(), key=lambda r: (rank.get(r.key, len(rank)), r.title.lower(), r.key))
    return ordered, warnings
