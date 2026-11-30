"""Seiten bauen (FR-020 bis FR-023, FR-040 bis FR-044) und die Ausgabe abgleichen."""
from __future__ import annotations

import hashlib
import html
import json
import os
import posixpath
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import quote, unquote, urlsplit

from . import GENERATOR_VERSION
from . import markdown as mdr
from .discover import Repo
from .gitread import MAX_IMAGE, MAX_MARKDOWN, GitError, GitRepo
from .specs import PHASE_LABEL, Spec, analyze, doc_label

ARC42_DIR = "docs/arc42/"
ARC42_MAX_DEPTH = 2          # Unterordner unter docs/arc42/, höchstens zwei Ebenen (z. B. adr/ oder adr/alt/)
ARC42_MAX_FILES = 500        # Markdown-Dateien je Repo unter docs/arc42/
SPECS_DIR = "specs/"
IMAGE_EXT = {".png": "png", ".svg": "svg", ".jpg": "jpg", ".jpeg": "jpg", ".gif": "gif", ".webp": "webp"}
SEARCH_TEXT_LIMIT = 4000
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'")

# render(sources) → {source: Result(svg, error)} (pumldoc.render_sources mit Jar und Cache) oder None ohne Renderer
DiagramRenderer = Callable[[list[str]], "dict | None"]


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


@dataclass
class Chapter:
    path: str          # Pfad im Repo
    page: str          # Seite in der Ausgabe
    title: str = ""
    number: str = ""
    text: str = ""
    group: str = ""    # Unterordner relativ zu docs/arc42/ ("" = Kapitel direkt im Ordner)


@dataclass
class BrokenLink:
    file: str          # Pfad im Repo
    line: int
    target: str        # Ziel so, wie es im Markdown steht
    page: str = ""     # Seite in der Ausgabe, auf der die Datei erscheint


@dataclass
class RepoData:
    repo: Repo
    head: str | None = None
    branch: str = ""
    committed_at: str = ""
    github: str = ""
    problem: str = ""
    chapters: list[Chapter] = field(default_factory=list)
    arc42_readme: str | None = None
    specs: list[Spec] = field(default_factory=list)
    has_specs: bool = False
    texts: dict[str, str] = field(default_factory=dict)       # Pfad im Repo → Markdown
    tree: dict[str, int] = field(default_factory=dict)
    git: GitRepo | None = None
    broken: list[BrokenLink] = field(default_factory=list)

    @property
    def has_arc42(self) -> bool:
        return bool(self.chapters) or self.arc42_readme is not None

    @property
    def top_chapters(self) -> list[Chapter]:
        return [c for c in self.chapters if not c.group]

    @property
    def groups(self) -> dict[str, list[Chapter]]:
        """Unterordner → Seiten, Ordner und Dateien nach Namen sortiert."""
        out: dict[str, list[Chapter]] = {}
        for c in sorted((c for c in self.chapters if c.group), key=lambda c: (c.group, posixpath.basename(c.path))):
            out.setdefault(c.group, []).append(c)
        return out


def _decode(data: bytes) -> str | None:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def load_repo(repo: Repo, warnings: list[str]) -> RepoData:
    git = GitRepo(repo.path)
    d = RepoData(repo, git=git)
    d.head = git.head()
    if not d.head:
        d.problem = "kein lesbarer Stand (kein Commit oder Git-Fehler)"
        return d
    try:
        d.branch = git.branch()
        d.committed_at = git.commit_date()
        d.github = git.github()
        d.tree = git.tree()
    except GitError as e:
        d.problem = "Git-Fehler beim Lesen"
        warnings.append(f"{repo.key}: {e}")
        return d
    wanted = []
    arc42_count = 0
    for path, size in sorted(d.tree.items()):
        if not path.endswith(".md"):
            continue
        in_arc42 = path.startswith(ARC42_DIR) and path[len(ARC42_DIR):].count("/") <= ARC42_MAX_DEPTH
        parts = path.split("/")
        in_specs = parts[0] == "specs" and 3 <= len(parts) <= 4
        if not (in_arc42 or in_specs):
            continue
        if size > MAX_MARKDOWN:
            warnings.append(f"{repo.key}: Datei über 1 MB übersprungen")
            continue
        if in_arc42:
            arc42_count += 1
            if arc42_count > ARC42_MAX_FILES:
                if arc42_count == ARC42_MAX_FILES + 1:
                    warnings.append(f"{repo.key}: mehr als {ARC42_MAX_FILES} arc42-Dateien, Rest übersprungen")
                continue
        wanted.append(path)
    try:
        blobs = git.read_many(sorted(wanted))
    except GitError as e:
        d.problem = "Git-Fehler beim Lesen"
        warnings.append(f"{repo.key}: {e}")
        return d
    for path, data in blobs.items():
        text = _decode(data)
        if text is not None:
            d.texts[path] = text
    key = repo.key
    for path in sorted(p for p in d.texts if p.startswith(ARC42_DIR)):
        rel = path[len(ARC42_DIR):]
        group, name = posixpath.split(rel)
        if not group and name.lower() == "readme.md":
            d.arc42_readme = path
            continue
        stem = name[:-3]
        safe = _safe(stem)
        if group:
            folder = "/".join(_safe(x) for x in group.split("/"))
            d.chapters.append(Chapter(path, f"r/{key}/arc42/{folder}/{safe}.html", group=group))
            continue
        if safe == "index":
            safe = "index-kapitel"
        m = re.match(r"^(\d+)", stem)
        d.chapters.append(Chapter(path, f"r/{key}/arc42/{safe}.html", number=str(int(m.group(1))) if m else ""))
    d.has_specs = any(p.startswith(SPECS_DIR) for p in d.tree)
    by_dir: dict[str, dict[str, str]] = {}
    for path, text in d.texts.items():
        if path.startswith(SPECS_DIR):
            parts = path.split("/", 2)
            by_dir.setdefault(parts[1], {})[parts[2]] = text
    for dirname in sorted(by_dir):
        if not re.fullmatch(r"[A-Za-z0-9._-]+", dirname):
            continue
        last = git.commit_date(f"{SPECS_DIR}{dirname}")
        d.specs.append(analyze(dirname, by_dir[dirname], last))
    return d


def _safe(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]", "-", name).strip(".") or "seite"
    return safe


def sanitize_svg(svg: str) -> str:
    """Skripte, Ereignis-Attribute und javascript:-Links aus SVG entfernen (Bilder laufen zusätzlich nur per <img>)."""
    svg = re.sub(r"(?is)<script\b.*?</script\s*>", "", svg)
    svg = re.sub(r"(?is)<script\b[^>]*/?>", "", svg)
    svg = re.sub(r"(?is)<foreignObject\b.*?</foreignObject\s*>", "", svg)
    svg = re.sub(r"(?i)\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", svg)
    svg = re.sub(r"(?i)((?:xlink:)?href\s*=\s*[\"'])\s*(?:javascript|data|vbscript):[^\"']*", r"\1#", svg)
    return svg


class Site:
    def __init__(self, repos: list[RepoData], diagrams: dict | None, renderer_available: bool, now: float):
        self.repos = repos
        self.files: dict[str, bytes] = {}
        self.search: list[dict] = []
        self.diagrams = diagrams or {}
        self.renderer_available = renderer_available
        self.now = now
        self.stamp = datetime.fromtimestamp(now, timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
        self.page_of: dict[tuple[str, str], str] = {}      # (repo key, Pfad im Repo) → Seite
        self.counters = {"diagrams": 0, "errors": 0, "mermaid": 0, "broken": 0}
        self._dirs: dict[str, set[str]] = {}

    # ---------- Hilfen ----------

    @staticmethod
    def rel(page: str, target: str) -> str:
        base = posixpath.dirname(page) or "."
        return posixpath.relpath(target, base)

    def add(self, path: str, content: str | bytes) -> None:
        self.files[path] = content.encode("utf-8") if isinstance(content, str) else content

    def diagram_html(self, page: str, source: str, stats: dict) -> str:
        stats["diagrams"] += 1
        res = self.diagrams.get(source)
        code = f'<details class="src"><summary>PlantUML-Quelltext</summary><pre class="code"><code>{esc(source)}</code></pre></details>'
        if res is None:
            return (f'<div class="note"><span class="badge muted">Diagramm nicht gerendert</span> '
                    f'Auf diesem Server ist PlantUML nicht verfügbar.</div>{code}\n')
        parts = []
        if res.svg:
            svg = sanitize_svg(res.svg)
            name = f"d/{hashlib.sha256(svg.encode()).hexdigest()[:20]}.svg"
            self.add(name, svg)
            url = esc(self.rel(page, name))
            parts.append(f'<figure class="diagram"><a href="{url}"><img src="{url}" alt="Diagramm" loading="lazy"></a></figure>')
        if res.error:
            stats["errors"] += 1
            parts.insert(0, f'<div class="note err"><span class="badge err">Diagramm fehlerhaft</span> {esc(res.error)}</div>')
            parts.append(code)
        return "".join(parts) + "\n"

    def resolver(self, d: RepoData, src: str, page: str):
        key = d.repo.key

        def broken(href: str, line: int) -> None:
            item = BrokenLink(src, line, unquote(href), page)
            if all((x.file, x.line, x.target) != (item.file, item.line, item.target) for x in d.broken):
                d.broken.append(item)

        def resolve(href: str, kind: str, line: int = 0) -> str | None:
            href = href.strip()
            if not href:
                return None
            if href.startswith("#"):
                return href if kind == "link" else None
            if href.startswith("//") or "\\" in href:
                return None
            if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", href):
                scheme = href.split(":", 1)[0].lower()
                if kind == "link" and scheme in ("http", "https", "mailto"):
                    return href
                return None
            parts = urlsplit(href)
            path = unquote(parts.path)
            frag = f"#{quote(unquote(parts.fragment), safe='-_.~')}" if parts.fragment else ""
            if path.startswith("/"):
                target = posixpath.normpath(path.lstrip("/"))
            else:
                target = posixpath.normpath(posixpath.join(posixpath.dirname(src), path)) if path else src
            if target == "." or target.startswith("../") or target == "..":
                broken(href, line)          # zeigt aus dem Repo heraus
                return None
            exists = target in d.tree or target in self.dirs_of(d)
            if not exists:
                broken(href, line)          # nur gegen den committeten Stand, nie Netz
            if kind == "image":
                ext = posixpath.splitext(target)[1].lower()
                if ext not in IMAGE_EXT or self_size(d, target) is None or self_size(d, target) > MAX_IMAGE:
                    return None
                out = f"r/{key}/files/{target}"
                if out not in self.files:
                    data = d.git.read_many([target]).get(target) if d.git else None
                    if data is None:
                        return None
                    if ext == ".svg":
                        text = _decode(data)
                        if text is None:
                            return None
                        data = sanitize_svg(text).encode()
                    self.add(out, data)
                return quote(self.rel(page, out))
            page_target = self.page_of.get((key, target)) or self.page_of.get((key, target.rstrip("/")))
            if page_target:
                return quote(self.rel(page, page_target)) + frag
            if d.github and exists:
                kind_url = "blob" if target in d.tree else "tree"
                return f"https://github.com/{d.github}/{kind_url}/{d.head}/{quote(target)}{frag}"
            return None

        return resolve

    def dirs_of(self, d: RepoData) -> set[str]:
        key = d.repo.key
        if key not in self._dirs:
            dirs: set[str] = set()
            for p in d.tree:
                while "/" in p:
                    p = p.rsplit("/", 1)[0]
                    if p in dirs:
                        break
                    dirs.add(p)
            self._dirs[key] = dirs
        return self._dirs[key]

    def render_md(self, d: RepoData, src: str, page: str):
        stats = {"diagrams": 0, "errors": 0}
        r = mdr.render(d.texts[src], self.resolver(d, src, page), lambda s: self.diagram_html(page, s, stats))
        self.counters["diagrams"] += stats["diagrams"]
        self.counters["errors"] += stats["errors"]
        self.counters["mermaid"] += r.mermaid
        return r, stats

    # ---------- Gerüst ----------

    def layout(self, page: str, title: str, body: str, current: str = "", toc: list | None = None) -> str:
        root = self.rel(page, "index.html")[: -len("index.html")]
        nav = self.nav(page, current)
        aside = ""
        if toc:
            items = "".join(f'<li class="l{lv}"><a href="#{esc(a)}">{esc(t)}</a></li>' for lv, t, a in toc if lv in (2, 3))
            if items:
                aside = f'<aside class="toc" aria-label="Inhalt der Seite"><p class="toc-title">Auf dieser Seite</p><ul>{items}</ul></aside>'
        return f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="same-origin">
<title>{esc(title)} · Architektur</title>
<link rel="stylesheet" href="{root}static/site.css">
<script src="{root}static/site.js" defer></script>
</head>
<body data-root="{root}">
<header class="top">
<button type="button" class="menu" id="menu-btn" aria-controls="nav" aria-expanded="false">Menü</button>
<a class="brand" href="{root}index.html">Architektur</a>
<form class="search" action="{root}suche.html" method="get" role="search">
<input type="search" name="q" placeholder="Suchen …" aria-label="Suchen" autocomplete="off">
</form>
</header>
<div class="layout{' with-toc' if aside else ''}">
<nav id="nav" class="side" aria-label="Repos">{nav}</nav>
<main class="content">
{body}
</main>
{aside}
</div>
<footer class="foot">Gebaut {esc(self.stamp)} aus dem committeten Stand der Repos · nur lesend</footer>
</body>
</html>
"""

    def nav(self, page: str, current: str) -> str:
        out = ['<ul class="repos">']
        for d in self.repos:
            key = d.repo.key
            is_cur = current == key

            def link(target: str, label: str, extra: str = "") -> str:
                cur = ' aria-current="page"' if target == page else ""
                return f'<a href="{esc(self.rel(page, target))}"{cur}>{esc(label)}</a>{extra}'

            open_specs = sum(1 for s in d.specs if not s.is_done)
            chapters = "".join(
                f'<li>{link(c.page, (c.number + " " if c.number else "") + (c.title or posixpath.basename(c.path)))}</li>'
                for c in d.top_chapters)
            for group, pages in d.groups.items():
                is_open = any(c.page == page for c in pages)
                items = "".join(f"<li>{link(c.page, c.title or posixpath.basename(c.path))}</li>" for c in pages)
                chapters += (f'<li class="group"><details{" open" if is_open else ""}><summary>{esc(group)}/</summary>'
                             f'<ul>{items}</ul></details></li>')
            badge = f' <span class="count">{open_specs}</span>' if open_specs else ""
            links_li = ""
            if d.broken:
                count = f' <span class="count err">{len(d.broken)}</span>'
                links_li = f'<li>{link(f"r/{key}/links.html", "Kaputte Links", count)}</li>'
            out.append(
                f'<li class="repo"><details{" open" if is_cur else ""}><summary>{esc(d.repo.title)}</summary><ul>'
                f'<li>{link(f"r/{key}/index.html", "Übersicht")}</li>'
                f'<li>{link(f"r/{key}/specs.html", "Specs", badge)}</li>'
                f'<li>{link(f"r/{key}/arc42/index.html", "Architektur")}'
                f'{"<ul class=chapters>" + chapters + "</ul>" if chapters else ""}</li>'
                f'{links_li}</ul></details></li>')
        out.append("</ul>")
        return "".join(out)

    # ---------- Bausteine ----------

    @staticmethod
    def phase_badge(s: Spec) -> str:
        label = PHASE_LABEL.get(s.phase, s.phase)
        if s.phase == "implement":
            label += f" {s.progress}"
        return f'<span class="badge phase-{esc(s.phase)}">{esc(label)}</span>'

    def repo_meta(self, d: RepoData, page: str) -> str:
        if d.problem:
            return f'<p class="meta"><span class="badge err">{esc(d.problem)}</span></p>'
        bits = [f'<span class="badge muted" title="Zweig">{esc(d.branch)}</span>',
                f'<code title="Commit">{esc((d.head or "")[:7])}</code>',
                f'<span>{esc(d.committed_at[:16].replace("T", " "))}</span>']
        if d.github:
            bits.append(f'<a href="https://github.com/{esc(d.github)}" rel="noopener noreferrer">GitHub</a>')
        return '<p class="meta">' + " · ".join(bits) + "</p>"

    def spec_card(self, d: RepoData, s: Spec, page: str) -> str:
        url = esc(self.rel(page, self.spec_page(d, s, "spec.md")))
        num = f"{esc(s.number)} " if s.number else ""
        q = f' <span class="badge warn">{len(s.open_questions)} offene Frage{"n" if len(s.open_questions) != 1 else ""}</span>' \
            if s.open_questions else ""
        bar = ""
        if s.total_tasks:
            pct = int(100 * s.done_tasks / s.total_tasks)
            bar = f'<span class="bar" title="{s.done_tasks} von {s.total_tasks} Aufgaben"><span class="w{pct // 5 * 5}"></span></span>'
        body = [f'<div class="spec"><p class="spec-head"><a href="{url}">{num}{esc(s.title)}</a> {self.phase_badge(s)}{q}{bar}</p>']
        if s.status_line:
            body.append(f'<p class="status">{esc(s.status_line[:240])}</p>')
        if s.open_questions:
            body.append("<ul class=\"questions\">" + "".join(f"<li>{esc(x)}</li>" for x in s.open_questions[:12]) + "</ul>")
        if s.assumptions:
            items = "".join(f"<li><b>{esc(qq)}</b> → {esc(a)}</li>" for qq, a in s.assumptions[:20])
            body.append(f'<details class="assumptions"><summary>{len(s.assumptions)} Annahmen bzw. Antworten</summary><ul>{items}</ul></details>')
        body.append("</div>")
        return "".join(body)

    @staticmethod
    def spec_page(d: RepoData, s: Spec, doc: str) -> str:
        if doc not in s.docs and s.docs:
            doc = s.docs[0]
        base = f"r/{d.repo.key}/spec/{s.dirname}/"
        if doc == "spec.md" or not s.docs:
            return base + "index.html"
        stem = re.sub(r"[^A-Za-z0-9._/-]", "-", doc[:-3])
        if stem == "index":
            stem = "index-doc"
        return f"{base}{stem}.html"

    def index_entry(self, page: str, title: str, repo: str, text: str) -> None:
        self.search.append({"t": title, "r": repo, "u": page, "x": re.sub(r"\s+", " ", text)[:SEARCH_TEXT_LIMIT]})

    # ---------- Seiten ----------

    def build(self) -> None:
        for d in self.repos:
            key = d.repo.key
            for c in d.chapters:
                self.page_of[(key, c.path)] = c.page
            self.page_of[(key, "docs/arc42")] = f"r/{key}/arc42/index.html"
            if d.arc42_readme:
                self.page_of[(key, d.arc42_readme)] = f"r/{key}/arc42/index.html"
            self.page_of[(key, "specs")] = f"r/{key}/specs.html"
            for s in d.specs:
                self.page_of[(key, f"specs/{s.dirname}")] = self.spec_page(d, s, "spec.md")
                for doc in s.docs:
                    self.page_of[(key, f"specs/{s.dirname}/{doc}")] = self.spec_page(d, s, doc)
            for c in d.chapters:          # Titel vorab, damit das Menü sie kennt
                heading = mdr.first_heading(d.texts[c.path])
                c.title = re.sub(r"^\d+[.:]?\s*", "", heading) if c.number else heading
                c.title = c.title or posixpath.basename(c.path)
            for group, pages in d.groups.items():
                readme = [c for c in pages if posixpath.basename(c.path).lower() == "readme.md"]
                self.page_of[(key, ARC42_DIR + group)] = (readme or pages)[0].page
        for d in self.repos:              # Links vorab prüfen, damit Menü und Plaketten die Zahl kennen
            for src, page in self.displayed(d):
                mdr.render(d.texts[src], self.resolver(d, src, page), lambda _s: "")
            d.broken.sort(key=lambda x: (x.file, x.line))
            self.counters["broken"] += len(d.broken)
        for d in self.repos:
            self.build_repo(d)
        self.build_start()
        self.build_search_page()
        self.add("suche.json", json.dumps(self.search, ensure_ascii=False, separators=(",", ":")))
        for name in sorted(os.listdir(STATIC_DIR)):
            with open(os.path.join(STATIC_DIR, name), "rb") as f:
                self.add(f"static/{name}", f.read())

    def displayed(self, d: RepoData) -> list[tuple[str, str]]:
        """(Pfad im Repo, Seite) aller Markdown-Dateien, die die Seite anzeigt."""
        out = [(c.path, c.page) for c in d.chapters]
        if d.arc42_readme:
            out.append((d.arc42_readme, f"r/{d.repo.key}/arc42/index.html"))
        for s in d.specs:
            out += [(f"specs/{s.dirname}/{doc}", self.spec_page(d, s, doc)) for doc in s.docs]
        return out

    def build_repo(self, d: RepoData) -> None:
        key, title = d.repo.key, d.repo.title
        # arc42
        chapter_stats = {}
        sequences = [d.top_chapters] + list(d.groups.values())
        for seq in sequences:
            for i, c in enumerate(seq):
                r, stats = self.render_md(d, c.path, c.page)
                chapter_stats[c.path] = (stats, r.mermaid)
                c.text = r.text
                nav = ['<nav class="pager">']
                if i > 0:
                    p = seq[i - 1]
                    nav.append(f'<a class="prev" href="{esc(self.rel(c.page, p.page))}">← {esc(p.title)}</a>')
                if i + 1 < len(seq):
                    n = seq[i + 1]
                    nav.append(f'<a class="next" href="{esc(self.rel(c.page, n.page))}">{esc(n.title)} →</a>')
                nav.append("</nav>")
                badges = self.page_badges(stats, r.mermaid, broken=self.broken_on(d, c.path))
                trail = [("Architektur", f"r/{key}/arc42/index.html")]
                if c.group:
                    trail.append((f"{c.group}/", self.page_of[(key, ARC42_DIR + c.group)]))
                crumb = self.crumb(c.page, d, trail)
                self.add(c.page, self.layout(c.page, f"{c.title} – {title}", crumb + badges + r.html + "".join(nav), key, r.headings))
                label = (c.number + " " if c.number else "") + c.title
                self.index_entry(c.page, f"{c.group}/{label}" if c.group else label, title, r.text)
        page = f"r/{key}/arc42/index.html"
        crumb = self.crumb(page, d, [])
        if d.arc42_readme:
            r, stats = self.render_md(d, d.arc42_readme, page)
            body = crumb + self.page_badges(stats, r.mermaid, broken=self.broken_on(d, d.arc42_readme)) + r.html
            self.index_entry(page, f"arc42 – {title}", title, r.text)
            toc = r.headings
        else:
            body = crumb + f"<h1>Architektur – {esc(title)}</h1>"
            toc = None
            if not d.has_arc42:
                body += '<p class="note">Kein arc42 in diesem Repo (<code>docs/arc42/</code> fehlt im committeten Stand).</p>'
        if d.top_chapters:
            body += "<h2 id=\"kapitel\">Kapitel</h2><ol class=\"chapters-list\">" + "".join(
                f'<li><a href="{esc(self.rel(page, c.page))}">{esc((c.number + " ") if c.number else "")}{esc(c.title)}</a>'
                f'{self.page_badges(*chapter_stats[c.path], inline=True)}</li>' for c in d.top_chapters) + "</ol>"
        for group, pages in d.groups.items():
            body += f'<h2 id="ordner-{esc(mdr.slugify(group))}">Ordner <code>{esc(group)}/</code></h2><ul class="chapters-list">' + "".join(
                f'<li><a href="{esc(self.rel(page, c.page))}">{esc(c.title)}</a>'
                f'{self.page_badges(*chapter_stats[c.path], inline=True)}</li>' for c in pages) + "</ul>"
        self.add(page, self.layout(page, f"Architektur – {title}", body, key, toc))
        self.build_links_page(d)
        # Specs
        for s in d.specs:
            self.build_spec(d, s)
        page = f"r/{key}/specs.html"
        body = self.crumb(page, d, []) + f"<h1>Specs – {esc(title)}</h1>"
        if not d.has_specs:
            body += '<p class="note">Kein Spec Kit in diesem Repo (<code>specs/</code> fehlt im committeten Stand).</p>'
        else:
            open_ = sorted((s for s in d.specs if not s.is_done), key=lambda s: s.dirname, reverse=True)
            done = sorted((s for s in d.specs if s.is_done), key=lambda s: s.dirname, reverse=True)
            body += f'<h2 id="offen">Offen ({len(open_)})</h2>'
            body += "".join(self.spec_card(d, s, page) for s in open_) or "<p>Keine offenen Specs.</p>"
            body += f'<h2 id="abgeschlossen">Abgeschlossen ({len(done)})</h2>'
            if done:
                rows = "".join(
                    f'<tr><td><a href="{esc(self.rel(page, self.spec_page(d, s, "spec.md")))}">{esc(s.number)} {esc(s.title)}</a></td>'
                    f"<td>{esc(s.why)}</td><td class=\"nowrap\">{esc(s.when)}</td></tr>" for s in done)
                body += f'<div class="table-wrap"><table class="done"><thead><tr><th>Was</th><th>Warum</th><th>Wann</th></tr></thead><tbody>{rows}</tbody></table></div>'
            else:
                body += "<p>Noch keine.</p>"
        self.add(page, self.layout(page, f"Specs – {title}", body, key))
        # Übersicht
        page = f"r/{key}/index.html"
        open_ = sorted((s for s in d.specs if not s.is_done), key=lambda s: s.dirname, reverse=True)
        body = self.crumb(page, d, [], last=False) + f"<h1>{esc(title)}</h1>" + self.repo_meta(d, page)
        body += f'<ul class="facts"><li><a href="specs.html">{len(d.specs)} Specs</a>, davon {len(open_)} offen</li>'
        body += f'<li><a href="arc42/index.html">{len(d.top_chapters)} arc42-Kapitel</a>'
        if d.groups:
            body += f', {len(d.chapters) - len(d.top_chapters)} Seiten in Unterordnern'
        body += '</li>'
        body += (f'<li><a href="links.html">{len(d.broken)} kaputte Link{"s" if len(d.broken) != 1 else ""}</a></li>'
                 if d.broken else '<li><a href="links.html">keine kaputten Links</a></li>')
        body += '</ul>'
        if open_:
            body += '<h2 id="offene-specs">Offene Specs</h2>' + "".join(self.spec_card(d, s, page) for s in open_[:10])
        self.add(page, self.layout(page, title, body, key))
        self.index_entry(page, title, title, " ".join(s.title for s in d.specs))

    def build_spec(self, d: RepoData, s: Spec) -> None:
        key, title = d.repo.key, d.repo.title
        for doc in s.docs:
            page = self.spec_page(d, s, doc)
            src = f"specs/{s.dirname}/{doc}"
            r, stats = self.render_md(d, src, page)
            tabs = "".join(
                f'<a href="{esc(self.rel(page, self.spec_page(d, s, x)))}"{" aria-current=page" if x == doc else ""}>{esc(doc_label(x))}</a>'
                for x in s.docs)
            questions = f' <span class="badge warn">{len(s.open_questions)} offene Fragen</span>' if s.open_questions else ""
            head = (self.crumb(page, d, [("Specs", f"r/{key}/specs.html")]) +
                    f'<p class="spec-meta">{self.phase_badge(s)}{questions}</p>'
                    f'<nav class="tabs" aria-label="Dokumente der Spec">{tabs}</nav>')
            label = f"{s.number} {s.title}".strip()
            self.add(page, self.layout(page, f"{label} ({doc_label(doc)}) – {title}",
                                       head + self.page_badges(stats, r.mermaid, broken=self.broken_on(d, src)) + r.html,
                                       key, r.headings))
            self.index_entry(page, f"{label} · {doc_label(doc)}", title, r.text)

    def crumb(self, page: str, d: RepoData, trail: list[tuple[str, str]], last: bool = True) -> str:
        items = [f'<a href="{esc(self.rel(page, f"r/{d.repo.key}/index.html"))}">{esc(d.repo.title)}</a>']
        items += [f'<a href="{esc(self.rel(page, t))}">{esc(lbl)}</a>' for lbl, t in trail]
        return '<p class="crumb">' + " / ".join(items) + "</p>" if last or trail else ""

    @staticmethod
    def broken_on(d: RepoData, src: str) -> int:
        return sum(1 for x in d.broken if x.file == src)

    def build_links_page(self, d: RepoData) -> None:
        """Liste der kaputten relativen Links (Datei, Zeile, Ziel), geprüft gegen den committeten Stand."""
        key, title = d.repo.key, d.repo.title
        page = f"r/{key}/links.html"
        body = self.crumb(page, d, []) + f"<h1>Kaputte Links – {esc(title)}</h1>"
        body += ('<p class="lead">Relative Links in den angezeigten Markdown-Dateien (arc42 und Specs), deren Ziel es im '
                 'committeten Stand nicht gibt. Externe Links werden nicht geprüft. Lokal: '
                 '<code>pocket-architektur links &lt;repo&gt;</code>.</p>')
        if not d.broken:
            body += '<p class="note">Keine kaputten Links.</p>'
        else:
            rows = "".join(
                f'<tr><td><a href="{esc(self.rel(page, x.page))}">{esc(x.file)}</a></td><td class="nowrap">{x.line or ""}</td>'
                f'<td><code>{esc(x.target)}</code></td></tr>' for x in d.broken)
            body += (f'<p><span class="badge err">{len(d.broken)} kaputte Link{"s" if len(d.broken) != 1 else ""}</span></p>'
                     f'<div class="table-wrap"><table class="links"><thead><tr><th>Datei</th><th>Zeile</th><th>Ziel</th></tr></thead>'
                     f'<tbody>{rows}</tbody></table></div>')
        self.add(page, self.layout(page, f"Kaputte Links – {title}", body, key))

    @staticmethod
    def page_badges(stats: dict, mermaid: int, inline: bool = False, broken: int = 0) -> str:
        out = []
        if broken:
            out.append(f'<span class="badge err">{broken} kaputte{"r" if broken == 1 else ""} Link{"s" if broken != 1 else ""}</span>')
        if stats.get("errors"):
            out.append(f'<span class="badge err">{stats["errors"]} Diagramm{"e" if stats["errors"] != 1 else ""} fehlerhaft</span>')
        if mermaid:
            out.append(f'<span class="badge warn">{mermaid} Diagramm{"e" if mermaid != 1 else ""} nicht migriert</span>')
        if not out:
            return ""
        return (" " if inline else '<p class="badges">') + " ".join(out) + ("" if inline else "</p>")

    def build_start(self) -> None:
        page = "index.html"
        cards = []
        for d in self.repos:
            key = d.repo.key
            open_ = [s for s in d.specs if not s.is_done]
            questions = sum(len(s.open_questions) for s in open_)
            badges = []
            if d.problem:
                badges.append(f'<span class="badge err">{esc(d.problem)}</span>')
            if open_:
                badges.append(f'<span class="badge info">{len(open_)} offene Spec{"s" if len(open_) != 1 else ""}</span>')
            if questions:
                badges.append(f'<span class="badge warn">{questions} offene Frage{"n" if questions != 1 else ""}</span>')
            if not d.has_arc42 and not d.problem:
                badges.append('<span class="badge muted">kein arc42</span>')
            if not d.has_specs and not d.problem:
                badges.append('<span class="badge muted">kein Spec Kit</span>')
            if d.broken:
                badges.append(f'<span class="badge err">{len(d.broken)} kaputte Link{"s" if len(d.broken) != 1 else ""}</span>')
            mer = sum(1 for p, t in d.texts.items() if "```mermaid" in t)
            if mer:
                badges.append(f'<span class="badge warn">Mermaid in {mer} Datei{"en" if mer != 1 else ""}</span>')
            cards.append(f'<li class="card"><h3><a href="r/{esc(key)}/index.html">{esc(d.repo.title)}</a></h3>'
                         f'{self.repo_meta(d, page)}<p>{" ".join(badges)}</p>'
                         f'<p class="links"><a href="r/{esc(key)}/specs.html">Specs</a> · <a href="r/{esc(key)}/arc42/index.html">Architektur</a></p></li>')
        status = """<section class="status" aria-live="polite">
<div class="box" id="box-running"><h2>Laufend</h2><ul class="items"><li class="muted">Status folgt</li></ul><p class="src"></p></div>
<div class="box" id="box-approvals"><h2>Freigaben nötig</h2><ul class="items"><li class="muted">Status folgt</li></ul><p class="src"></p></div>
</section>"""
        body = ("<h1>Architektur</h1><p class=\"lead\">Specs und arc42 der Repos der Bau-Rolle, aus dem committeten Stand.</p>"
                + status + "<h2 id=\"repos\">Repos</h2>"
                + ("<ul class=\"cards\">" + "".join(cards) + "</ul>" if cards else
                   "<p class=\"note\">Noch keine Repos gefunden (Rollen vom Typ <code>bauen</code>, Unterordner mit Git).</p>"))
        if not self.renderer_available:
            body += '<p class="note">PlantUML ist auf diesem Server nicht verfügbar; Diagramme erscheinen als Quelltext.</p>'
        self.add(page, self.layout(page, "Übersicht", body))

    def build_search_page(self) -> None:
        page = "suche.html"
        body = ('<h1>Suche</h1><div id="search-results"><noscript><p class="note">Die Suche braucht JavaScript.</p></noscript></div>')
        self.add(page, self.layout(page, "Suche", body))


def self_size(d: RepoData, path: str) -> int | None:
    return d.tree.get(path)


# ---------- Ausgabe abgleichen ----------

def sync_output(files: dict[str, bytes], out_dir: str, keep: set[str] = frozenset()) -> tuple[int, int]:
    """Schreibt geänderte Dateien (tmp + rename), löscht Veraltetes. Folgt nie Symlinks. (geschrieben, gelöscht)"""
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    written = removed = 0
    for rel, data in sorted(files.items()):
        if rel.startswith("/") or ".." in rel.split("/"):
            raise ValueError(f"unsicherer Pfad {rel!r}")
        target = os.path.join(out_dir, rel)
        parent = os.path.dirname(target)
        _mkdirs_nofollow(out_dir, parent)
        try:
            st = os.lstat(target)
            if os.path.islink(target) or not os.path.isfile(target):
                _remove(target)
            elif st.st_size == len(data):
                with open(target, "rb") as f:
                    if f.read() == data:
                        continue
        except FileNotFoundError:
            pass
        tmp = os.path.join(parent, f".{os.path.basename(target)}.tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, target)
        written += 1
    for root, dirs, names in os.walk(out_dir, topdown=False, followlinks=False):
        for n in names + [x for x in dirs if os.path.islink(os.path.join(root, x))]:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, out_dir).replace(os.sep, "/")
            if rel not in files and rel not in keep:
                os.unlink(p)
                removed += 1
        if root != out_dir:
            try:
                os.rmdir(root)
            except OSError:
                pass
    return written, removed


def _mkdirs_nofollow(base: str, path: str) -> None:
    rel = os.path.relpath(path, base)
    cur = base
    if rel == ".":
        return
    for part in rel.split(os.sep):
        cur = os.path.join(cur, part)
        if os.path.islink(cur) or (os.path.exists(cur) and not os.path.isdir(cur)):
            _remove(cur)
        if not os.path.isdir(cur):
            os.mkdir(cur, 0o755)


def _remove(path: str) -> None:
    if os.path.isdir(path) and not os.path.islink(path):
        for root, dirs, names in os.walk(path, topdown=False):
            for n in names:
                os.unlink(os.path.join(root, n))
            for n in dirs:
                p = os.path.join(root, n)
                os.unlink(p) if os.path.islink(p) else os.rmdir(p)
        os.rmdir(path)
    else:
        os.unlink(path)


def fingerprint(repos: list[Repo], toolchain: str) -> str:
    """Billig (nur rev-parse je Repo): ändert sich, sobald HEAD, Zweig, Repo-Liste, Generator oder Werkzeugkette sich ändern."""
    h = hashlib.sha256(f"{GENERATOR_VERSION}\0{toolchain}".encode())
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in (here, STATIC_DIR):
        for name in sorted(os.listdir(folder)):
            p = os.path.join(folder, name)
            if os.path.isfile(p) and name.endswith((".py", ".css", ".js")):
                with open(p, "rb") as f:
                    h.update(f.read())
    for r in repos:
        git = GitRepo(r.path)
        h.update(f"\0{r.key}\0{r.title}\0{git.head()}\0{git.branch()}".encode())
    return h.hexdigest()


def build_site(repos: list[RepoData], renderer: DiagramRenderer | None, now: float | None = None) -> Site:
    now = time.time() if now is None else now
    sources: list[str] = []
    for d in repos:
        for text in d.texts.values():
            sources += mdr.diagram_sources(text)
    diagrams = renderer(sources) if renderer and sources else ({} if renderer else None)
    site = Site(repos, diagrams, renderer is not None, now)
    site.build()
    return site
