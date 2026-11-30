"""Tests für den Generator der Architektur-Seite (Spec 019) mit Attrappen-Repos aus `git init`.

    python -m pytest -q host/tests/test_archsite.py
Braucht git und markdown-it-py; PlantUML über eine Attrappe (kein Java nötig).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))

from archsite import build as b  # noqa: E402
from archsite import cli, specs, status  # noqa: E402
from archsite import markdown as mdr  # noqa: E402
from archsite.discover import discover, parse_conf  # noqa: E402

ENV = {"POCKET_CONCIERGE_ROLES": "chef bau1 notiz", "POCKET_CONCIERGE_ROLE_TYPES": "bau1=bauen notiz=wissen"}
SECRET = "ghp_ATTRAPPEgeheim1234567890"


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"})


def make_repo(path: Path, files: dict, origin: str = "", commit: bool = True):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    for rel, content in files.items():
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
    if origin:
        git(path, "remote", "add", "origin", origin)
    if commit:
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "init")
    return path


SPEC_OPEN = """# Feature Specification: Beispiel offen

**Created**: 2026-11-01

**Status**: Entwurf

**Input**: Der Nutzer will Beispiele sehen. Zweiter Satz.

## Clarifications

- Q: Welche Farbe? → A: Blau.
- Q: Wie groß?

## Offene Fragen

1. Wer zahlt? [NEEDS CLARIFICATION: Budget unklar]
"""

ARC42_BAUSTEIN = """# 5. Bausteinsicht

Text mit <script>alert(1)</script> und [böse](javascript:alert(1)) und [gut](https://example.org).

Link auf [Kapitel 6](06-laufzeit.md#ablauf-a), auf [Spec](../../specs/001-beispiel-offen/spec.md),
auf [Code](../../src/app.py) und [draußen](../../../geheim.md), Bild ![Logo](bild.png) und ![weg](http://x/y.png).

## Bausteine

| A | B |
| --- | --- |
| <b>x</b> | 2 |

```plantuml
@startuml
!include stil.puml
A -> B : hallo
@enduml
```

```plantuml
@startuml
KAPUTT
@enduml
```

```mermaid
graph TD
```

- [x] erledigt
- [ ] offen
"""


@pytest.fixture
def world(tmp_path):
    roles = tmp_path / "roles"
    make_repo(roles / "bau1" / "beispiel-app", {
        "docs/arc42/05-bausteinsicht.md": ARC42_BAUSTEIN,
        "docs/arc42/06-laufzeit.md": "# 6. Laufzeit\n\n## Ablauf A\n\nText\n",
        "docs/arc42/README.md": "# arc42\n\nIndex\n",
        "docs/arc42/bild.png": b"\x89PNG\r\n\x1a\nattrappe",
        "specs/001-beispiel-offen/spec.md": SPEC_OPEN,
        "specs/001-beispiel-offen/plan.md": "# Plan\n",
        "specs/001-beispiel-offen/tasks.md": "- [x] T1\n- [ ] T2\n- [x] T3\n",
        "specs/002-fertig/spec.md": "# Feature Specification: Fertig\n\n**Status**: Gebaut (2026-11-30)\n\n**Input**: Weil es nötig war. Mehr.\n",
        "src/app.py": f"TOKEN = '{SECRET}'\n",
        "README.md": f"geheim {SECRET}\n",
    }, origin="git@github.com:beispiel/beispiel-app.git")
    (roles / "bau1" / "beispiel-app" / "docs" / "arc42" / "07-ungetrackt.md").write_text("# ungetrackt\n")
    (roles / "bau1" / "beispiel-app" / "specs" / "001-beispiel-offen" / "spec.md").write_text("# Arbeitskopie\n")
    make_repo(roles / "bau1" / "zweites", {"README.md": "x\n"}, origin="https://example.org/x.git")
    make_repo(roles / "bau1" / "leer", {}, commit=False)
    (roles / "bau1" / "inbox").mkdir()
    (roles / "bau1" / "inbox" / "auftrag.md").write_text(f"Inbox {SECRET}\n")
    (roles / "bau1" / "stand.md").write_text(f"stand {SECRET}\n")
    make_repo(roles / "notiz" / "wissen-repo", {"README.md": "x\n"})
    make_repo(roles / "chef" / "privat", {"README.md": "x\n"})
    return tmp_path


class FakeResult:
    def __init__(self, svg=None, error=None):
        self.svg, self.error = svg, error


def fake_renderer(sources):
    out = {}
    for s in sources:
        if "KAPUTT" in s:
            out[s] = FakeResult(error="Syntaxfehler in Zeile 2")
        else:
            out[s] = FakeResult(svg='<svg width="100px" height="200px"><script>alert(1)</script>'
                                    '<a href="javascript:alert(2)" onclick="x()"><text>ok</text></a></svg>')
    return out


def build(world, renderer=fake_renderer):
    repos, warnings = discover(str(world / "roles"), ENV)
    data = [b.load_repo(r, warnings) for r in repos]
    return b.build_site(data, renderer, now=1796000000), data, warnings


# ---------- Entdeckung ----------

def test_discover_only_build_roles_and_git_dirs(world):
    repos, warnings = discover(str(world / "roles"), ENV)
    assert [r.key for r in repos] == ["beispiel-app", "leer", "zweites"]
    assert all(r.role == "bau1" for r in repos)


def test_discover_duplicates_and_conf(world, tmp_path):
    env = {"POCKET_CONCIERGE_ROLES": "bau1 bau2", "POCKET_CONCIERGE_ROLE_TYPES": "bau1=bauen bau2=bauen"}
    make_repo(world / "roles" / "bau2" / "zweites", {"a.md": "x"})
    extern = make_repo(tmp_path / "extern" / "repo", {"a.md": "x"})
    conf = parse_conf(f"order zweites beispiel-app\ntitle beispiel-app Beispiel App # Kommentar\nexclude leer\n"
                      f"repo extern {extern}\nunsinn x\nrepo BAD /x\n")
    repos, warnings = discover(str(world / "roles"), env, conf)
    keys = [r.key for r in repos]
    assert keys == ["beispiel-app", "extern", "bau1--zweites", "bau2--zweites"]
    assert repos[0].title == "Beispiel App"
    assert len([w for w in warnings if "nicht verstanden" in w]) == 2


def test_worktree_and_symlink_are_skipped(world):
    base = world / "roles" / "bau1"
    git(base / "beispiel-app", "worktree", "add", "-q", str(base / "wt"), "-b", "wt")
    os.symlink(base / "zweites", base / "link")
    repos, _ = discover(str(world / "roles"), ENV)
    assert "wt" not in [r.key for r in repos] and "link" not in [r.key for r in repos]


# ---------- Specs ----------

def test_spec_phases():
    a = specs.analyze
    assert a("001-x", {"spec.md": "# Feature Specification: X\n"}).phase == "specify"
    assert a("001-x", {"spec.md": "# X\n", "plan.md": ""}).phase == "plan"
    assert a("001-x", {"spec.md": "# X\n", "plan.md": "", "tasks.md": "- [ ] a\n- [ ] b\n"}).phase == "tasks"
    s = a("001-x", {"spec.md": "# X\n", "tasks.md": "- [x] a\n- [ ] b\n- [X] c\n"})
    assert (s.phase, s.progress) == ("implement", "2/3")
    assert a("001-x", {"spec.md": "# X\n", "tasks.md": "- [x] a\n"}).phase == "done"
    assert a("001-x", {"spec.md": "# X\n\n**Status**: **MVP gebaut (2026-11-30)**\n"}).phase == "done"
    assert a("001-x", {"spec.md": "# X\n\n**Status**: Umgesetzt (28.11.2026)\n"}).when == "2026-11-28"
    assert a("001-x", {"plan.md": "# P\n"}).phase == "incomplete"


def test_spec_questions_why_when():
    s = specs.analyze("001-beispiel-offen", {"spec.md": SPEC_OPEN}, "2026-11-20T10:00:00+01:00")
    assert s.title == "Beispiel offen" and s.number == "001"
    assert s.why == "Der Nutzer will Beispiele sehen."
    assert "Wie groß?" in s.open_questions and "Budget unklar" in s.open_questions
    assert any("Wer zahlt?" in q for q in s.open_questions)
    assert s.assumptions == [("Welche Farbe?", "Blau.")]
    assert s.when == "2026-11-20"


# ---------- Seite ----------

def test_build_reads_only_committed_repo_files(world):
    site, data, _ = build(world)
    d = data[0]
    assert "docs/arc42/07-ungetrackt.md" not in d.texts
    assert d.texts["specs/001-beispiel-offen/spec.md"] == SPEC_OPEN   # nicht die Arbeitskopie
    assert set(p.split("/")[0] for p in d.texts) <= {"docs", "specs"}
    blob = b"".join(site.files.values())
    assert SECRET.encode() not in blob, "nur arc42 und Specs, nie Code, README, Inbox oder stand.md"
    assert str(world).encode() not in blob, "keine Serverpfade"
    assert b"Arbeitskopie" not in blob and b"ungetrackt" not in blob
    assert b"bau1" not in blob, "keine Rollennamen"


def test_pages_and_links(world):
    site, data, _ = build(world)
    f = site.files
    for p in ["index.html", "suche.html", "suche.json", "static/site.css", "static/site.js",
              "r/beispiel-app/index.html", "r/beispiel-app/specs.html", "r/beispiel-app/arc42/index.html",
              "r/beispiel-app/arc42/05-bausteinsicht.html", "r/beispiel-app/spec/001-beispiel-offen/index.html",
              "r/beispiel-app/spec/001-beispiel-offen/plan.html", "r/beispiel-app/spec/001-beispiel-offen/tasks.html",
              "r/zweites/arc42/index.html", "r/leer/index.html", "r/beispiel-app/files/docs/arc42/bild.png"]:
        assert p in f, p
    page = f["r/beispiel-app/arc42/05-bausteinsicht.html"].decode()
    assert 'href="06-laufzeit.html#ablauf-a"' in page
    assert 'href="../spec/001-beispiel-offen/index.html"' in page
    assert f'https://github.com/beispiel/beispiel-app/blob/{data[0].head}/src/app.py' in page
    assert 'src="../files/docs/arc42/bild.png"' in page
    assert "[Bild: weg]" in page and "http://x/y.png" not in page
    assert 'id="bausteine"' in page and 'class="task done"' in page
    pager = page.split('class="pager"')[1].split("</nav>")[0]
    assert "06-laufzeit.html" in pager and "←" not in pager
    assert "Kein arc42" in f["r/zweites/arc42/index.html"].decode()
    assert "Kein Spec Kit" in f["r/zweites/specs.html"].decode()
    assert "kein lesbarer Stand" in f["index.html"].decode()


def test_no_html_injection_and_dangerous_links(world):
    site, _, _ = build(world)
    page = site.files["r/beispiel-app/arc42/05-bausteinsicht.html"].decode()
    body = page.split('<main class="content">')[1]
    assert "<script>" not in body and "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "<b>x</b>" not in body and "&lt;b&gt;x&lt;/b&gt;" in body
    assert not re.search(r'(?:href|src)="\s*javascript:', body)
    assert '<a href="https://example.org" rel="noopener noreferrer">gut</a>' in body
    assert '<span class="nolink"' in body           # Link aus dem Repo heraus wird Text


def test_csp_and_no_external_resources(world):
    site, _, _ = build(world)
    for path, data in site.files.items():
        if not path.endswith(".html"):
            continue
        text = data.decode()
        assert "Content-Security-Policy" in text and "script-src 'self'" in text and "object-src 'none'" in text
        assert "unsafe-inline" not in text
        assert not re.search(r"<script(?![^>]*\bsrc=)", text), f"Inline-Skript in {path}"
        assert " style=" not in text, f"Inline-Stil in {path}"
        for url in re.findall(r'(?:src|href)="([^"]+)"', text):
            if url.startswith(("http://", "https://")):
                assert 'rel="noopener noreferrer"' in text  # nur Links, keine Ressourcen
            assert not url.startswith("//")
        for url in re.findall(r'(?:src)="([^"]+)"', text):
            assert not url.startswith(("http:", "https:", "data:")), f"externe Ressource {url} in {path}"


def test_diagrams_rendered_sanitized_and_badges(world):
    site, _, _ = build(world)
    page = site.files["r/beispiel-app/arc42/05-bausteinsicht.html"].decode()
    svgs = [p for p in site.files if p.startswith("d/") and p.endswith(".svg")]
    assert len(svgs) == 1
    svg = site.files[svgs[0]].decode()
    assert "<script" not in svg and "javascript:" not in svg and "onclick" not in svg
    assert f'<img src="../../../{svgs[0]}"' in page
    assert "Diagramm fehlerhaft" in page and "Syntaxfehler in Zeile 2" in page
    assert "Diagramm nicht migriert" in page and "graph TD" in page
    assert site.counters["mermaid"] == 1 and site.counters["errors"] == 1


def test_without_plantuml_shows_source(world):
    site, _, _ = build(world, renderer=None)
    page = site.files["r/beispiel-app/arc42/05-bausteinsicht.html"].decode()
    assert "Diagramm nicht gerendert" in page and "A -&gt; B : hallo" in page
    assert not any(p.startswith("d/") for p in site.files)


def test_specs_page(world):
    site, _, _ = build(world)
    page = site.files["r/beispiel-app/specs.html"].decode()
    open_part, done_part = page.split('id="abgeschlossen"')
    assert "Beispiel offen" in open_part and "implement 2/3" in open_part and "offene Frage" in open_part
    assert "Budget unklar" in open_part and "Annahmen" in open_part
    assert "Fertig" in done_part and "Weil es nötig war." in done_part and "2026-11-30" in done_part


def test_search_index(world):
    site, _, _ = build(world)
    index = json.loads(site.files["suche.json"])
    hit = [e for e in index if "Ablauf A" in e["x"] or "Laufzeit" in e["t"]]
    assert hit and all(not e["u"].startswith("/") for e in index)
    assert any(e["t"].startswith("001 Beispiel offen") for e in index)
    js = site.files["static/site.js"].decode()
    assert "innerHTML" not in js


def test_sync_output(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "alt.html").write_text("alt")
    (out / "status.json").write_text("{}")
    (tmp_path / "fremd").mkdir()
    os.symlink(tmp_path / "fremd", out / "r")
    w, r = b.sync_output({"index.html": b"a", "r/x/index.html": b"b"}, str(out), keep={"status.json"})
    assert (out / "index.html").read_bytes() == b"a"
    assert not (out / "r").is_symlink() and (out / "r" / "x" / "index.html").read_bytes() == b"b"
    assert not (out / "alt.html").exists() and (out / "status.json").exists()
    assert list((tmp_path / "fremd").iterdir()) == [], "nie durch Symlinks schreiben"
    assert b.sync_output({"index.html": b"a", "r/x/index.html": b"b"}, str(out), keep={"status.json"}) == (0, 0)
    with pytest.raises(ValueError):
        b.sync_output({"../x": b""}, str(out))


def test_cli_build_skips_unchanged(world, tmp_path, monkeypatch, capsys):
    out, cache = tmp_path / "site", tmp_path / "cache"
    monkeypatch.setenv("POCKET_ARCHITEKTUR_OUT", str(out))
    monkeypatch.setenv("POCKET_ARCHITEKTUR_CACHE", str(cache))
    monkeypatch.setenv("POCKET_ARCHITEKTUR_ROLES_DIR", str(world / "roles"))
    monkeypatch.setenv("POCKET_ARCHITEKTUR_CONF", str(tmp_path / "fehlt.conf"))
    monkeypatch.setenv("POCKET_ARCHITEKTUR_BROKER_STATUS", str(tmp_path / "fehlt.json"))
    monkeypatch.delenv("PLANTUML_JAR", raising=False)
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    assert cli.main(["build"]) == 0
    assert "gebaut: 3 Repos" in capsys.readouterr().out
    assert (out / "index.html").exists() and (out / "status.json").exists()
    assert cli.main(["build"]) == 0
    assert "gebaut" not in capsys.readouterr().out
    repo = world / "roles" / "bau1" / "zweites"
    (repo / "neu.md").write_text("x")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "neu")
    assert cli.main(["build"]) == 0
    assert "gebaut" in capsys.readouterr().out
    st = json.loads((out / "status.json").read_text())
    assert st["sources"]["broker"]["ok"] is False and "folgt" in st["sources"]["github"]["problem"]
    assert cli.main(["status"]) == 0
    assert "zuletzt gebaut" in capsys.readouterr().out


# ---------- lokaler Status ----------

def test_status_local_sources(tmp_path):
    proc = tmp_path / "proc"
    (proc / "42").mkdir(parents=True)
    (proc / "42" / "cmdline").write_bytes(b"bash\0/usr/local/bin/pocket-update\0")
    broker = tmp_path / "status.json"
    broker.write_text(json.dumps({"vault": "sealed", "locked": False, "open_requests": 2, "priv_open": 1,
                                  "updated": 1000, "purpose": "GEHEIMER ZWECK"}))
    s = status.collect(now=1100, broker_status=str(broker), proc=str(proc), maint_lock=str(tmp_path / "x.lock"))
    kinds = [x["kind"] for x in s["approvals"]]
    assert kinds == ["broker-request", "priv-request", "vault-sealed"]
    assert s["running"][0]["kind"] == "pocket-update"
    assert all(x["link"] in ("", "/broker/") for x in s["approvals"] + s["running"])
    assert "GEHEIMER" not in json.dumps(s)
    s = status.collect(now=5000, broker_status=str(broker), proc=str(tmp_path / "leer"), maint_lock=str(tmp_path / "x"))
    assert s["running"] == [] and s["sources"]["broker"]["ok"] is False
    broker.write_text("kaputt")
    assert status.collect(broker_status=str(broker), proc=str(tmp_path))["sources"]["broker"]["problem"]


def test_slugify_and_first_heading():
    assert mdr.slugify("Ablauf A: Grüße!") == "ablauf-a-grüße"
    assert mdr.first_heading("```\n# kein Titel\n```\n# 5. Bausteine #\n") == "5. Bausteine"


# ---------- Unterordner in arc42 und kaputte Links (Nachtrag 2026-11-30) ----------

KAP1 = """# 1. Einführung

Siehe [ADR 1](adr/0001-erste.md#kontext) und [alle ADRs](adr/).

Kaputt: [fehlt](fehlt.md) und [raus](../../../etc/passwd).
Extern [web](https://example.org/nicht-da.md), Anker [oben](#einführung), Spec [ok](../../specs/001-a/spec.md).

![fehlendes Bild](bilder/weg.png)
"""

ADR1 = """# ADR 1: Erste Entscheidung

## Kontext

Zurück zu [Kapitel 1](../01-einfuehrung.md) und [ADR 2](0002-zweite.md).
Alt: [ADR 3](alt/0003-dritte.md).
"""


@pytest.fixture
def adr_world(tmp_path):
    roles = tmp_path / "roles"
    repo = make_repo(roles / "bau1" / "adr-app", {
        "docs/arc42/01-einfuehrung.md": KAP1,
        "docs/arc42/02-zwei.md": "# 2. Zwei\n",
        "docs/arc42/adr/0002-zweite.md": "# ADR 2: Zweite\n\n[kaputt](../nicht-da.md)\n",
        "docs/arc42/adr/0001-erste.md": ADR1,
        "docs/arc42/adr/README.md": "# Entscheidungen\n",
        "docs/arc42/adr/alt/0003-dritte.md": "# ADR 3: Dritte\n",
        "docs/arc42/adr/alt/tief/0004-zu-tief.md": "# Zu tief\n",
        "docs/arc42/adr/gross.md": "# Groß\n" + "x" * (1024 * 1024 + 10),
        "docs/arc42/glossar/a.md": "# A\n",
        "specs/001-a/spec.md": "# Feature Specification: A\n\nPlan [hier](plan.md), [weg](tasks.md).\n",
        "specs/001-a/plan.md": "# Plan\n",
    }, origin="git@github.com:beispiel/adr-app.git")
    os.symlink("0001-erste.md", repo / "docs" / "arc42" / "adr" / "0009-link.md")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "symlink")
    (repo / "docs" / "arc42" / "adr" / "0010-ungetrackt.md").write_text("# ungetrackt\n")
    return tmp_path


def adr_build(world):
    repos, warnings = discover(str(world / "roles"), ENV)
    data = [b.load_repo(r, warnings) for r in repos]
    return b.build_site(data, None, now=1796000000), data[0], warnings


def test_arc42_subfolders_pages_nav_and_limits(adr_world):
    site, d, warnings = adr_build(adr_world)
    f = site.files
    base = "r/adr-app/arc42/"
    for p in ["01-einfuehrung.html", "adr/0001-erste.html", "adr/0002-zweite.html", "adr/README.html",
              "adr/alt/0003-dritte.html", "glossar/a.html"]:
        assert base + p in f, p
    assert base + "adr/alt/tief/0004-zu-tief.html" not in f, "höchstens zwei Ebenen"
    assert base + "adr/gross.html" not in f and any("1 MB" in w for w in warnings)
    assert base + "adr/0009-link.html" not in f, "keine Symlinks"
    assert base + "adr/0010-ungetrackt.html" not in f, "nur committeter Stand"
    assert [c.path.rsplit("/", 1)[1] for c in d.groups["adr"]] == ["0001-erste.md", "0002-zweite.md", "README.md"]
    assert list(d.groups) == ["adr", "adr/alt", "glossar"]
    nav = f[base + "adr/0002-zweite.html"].decode().split('<nav id="nav"')[1].split("</nav>")[0]
    assert '<li class="group"><details open><summary>adr/</summary>' in nav
    assert '<summary>glossar/</summary>' in nav and "<details open><summary>glossar/" not in nav
    assert nav.index("0001-erste.html") < nav.index("0002-zweite.html") < nav.index("README.html")
    index = f[base + "index.html"].decode()
    assert "Ordner <code>adr/</code>" in index and "adr/0001-erste.html" in index
    page = f[base + "adr/0001-erste.html"].decode()
    pager = page.split('class="pager"')[1].split("</nav>")[0]
    assert "0002-zweite.html" in pager and "01-einfuehrung" not in pager, "Blättern nur im Ordner"
    assert 'href="../index.html">adr/</a>' not in page and 'href="README.html">adr/</a>' in page


def test_arc42_links_rewritten_between_chapters_and_adrs(adr_world):
    site, d, _ = adr_build(adr_world)
    f = site.files
    kap = f["r/adr-app/arc42/01-einfuehrung.html"].decode()
    assert 'href="adr/0001-erste.html#kontext"' in kap
    assert 'href="adr/README.html"' in kap, "Ordner-Link zeigt auf die README des Ordners"
    assert 'href="../spec/001-a/index.html"' in kap
    adr = f["r/adr-app/arc42/adr/0001-erste.html"].decode()
    assert 'href="../01-einfuehrung.html"' in adr and 'href="0002-zweite.html"' in adr
    assert 'href="alt/0003-dritte.html"' in adr
    alt = f["r/adr-app/arc42/adr/alt/0003-dritte.html"].decode()
    assert 'href="../../../../../static/site.css"' in alt and 'href="../../../../../index.html"' in alt


def test_broken_links_detected_listed_and_counted(adr_world):
    site, d, _ = adr_build(adr_world)
    got = [(x.file, x.line, x.target) for x in d.broken]
    assert got == [
        ("docs/arc42/01-einfuehrung.md", 5, "fehlt.md"),
        ("docs/arc42/01-einfuehrung.md", 5, "../../../etc/passwd"),
        ("docs/arc42/01-einfuehrung.md", 8, "bilder/weg.png"),
        ("docs/arc42/adr/0002-zweite.md", 3, "../nicht-da.md"),
        ("specs/001-a/spec.md", 3, "tasks.md"),
    ]
    assert site.counters["broken"] == 5
    links = site.files["r/adr-app/links.html"].decode()
    assert "5 kaputte Links" in links and "<code>../../../etc/passwd</code>" in links
    assert 'href="arc42/01-einfuehrung.html">docs/arc42/01-einfuehrung.md</a>' in links
    assert "example.org/nicht-da" not in links, "externe Links werden nicht geprüft"
    assert '<span class="count err">5</span>' in site.files["r/adr-app/index.html"].decode()
    assert "5 kaputte Links</span>" in site.files["index.html"].decode()
    assert "3 kaputte Links" in site.files["r/adr-app/arc42/01-einfuehrung.html"].decode()
    assert "1 kaputter Link" in site.files["r/adr-app/arc42/adr/0002-zweite.html"].decode()
    blob = b"".join(site.files.values())
    assert str(adr_world).encode() not in blob, "keine Serverpfade"
    assert b"root:" not in blob


def test_no_broken_links_page(world):
    site, data, _ = build(world)
    z = site.files["r/zweites/links.html"].decode()
    assert "Keine kaputten Links" in z
    nav = site.files["r/zweites/index.html"].decode().split("<summary>zweites</summary>")[1].split("</details>")[0]
    assert "Kaputte Links" not in nav, "Menüeintrag nur bei kaputten Links"
    assert "keine kaputten Links" in site.files["r/zweites/index.html"].decode()


def test_cli_links_and_status(adr_world, tmp_path, capsys, monkeypatch):
    repo = adr_world / "roles" / "bau1" / "adr-app"
    assert cli.main(["links", str(repo)]) == 1
    out, err = capsys.readouterr()
    assert "docs/arc42/01-einfuehrung.md:5 → fehlt.md" in out and "specs/001-a/spec.md:3 → tasks.md" in out
    assert "5 kaputte Links" in err
    ok = make_repo(tmp_path / "ok", {"docs/arc42/01-a.md": "# A\n\n[B](02-b.md)\n", "docs/arc42/02-b.md": "# B\n"})
    assert cli.main(["links", str(ok)]) == 0
    assert cli.main(["links", str(tmp_path / "gibtsnicht")]) == 2
    capsys.readouterr()
    out_dir, cache = tmp_path / "site", tmp_path / "cache"
    for k, v in {"POCKET_ARCHITEKTUR_OUT": out_dir, "POCKET_ARCHITEKTUR_CACHE": cache,
                 "POCKET_ARCHITEKTUR_ROLES_DIR": adr_world / "roles", "POCKET_ARCHITEKTUR_CONF": tmp_path / "x.conf",
                 "POCKET_ARCHITEKTUR_BROKER_STATUS": tmp_path / "x.json", **ENV}.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.delenv("PLANTUML_JAR", raising=False)
    assert cli.main(["build"]) == 0
    log = capsys.readouterr().out
    assert "adr-app: 5 kaputte Links" in log and ", 5 kaputte Links," in log
    assert cli.main(["status"]) == 0
    assert "5 kaputte Links" in capsys.readouterr().out
