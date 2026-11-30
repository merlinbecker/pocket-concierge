"""Markdown → HTML mit markdown-it-py (FR-021): CommonMark plus Tabellen, rohes HTML nur als Text,
Links nur http(s), mailto und relativ (umgeschrieben), Anker an Überschriften, Aufgabenlisten,
```plantuml als Bild, ```mermaid als Code mit Plakette."""
from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import unquote

from markdown_it import MarkdownIt
from markdown_it.token import Token

DIAGRAM_INFO = {"plantuml", "puml"}

# resolve(href, kind, line) → neue URL oder None (dann wird der Link zu Text); kind: "link" | "image",
# line: Zeile im Markdown (1-basiert, ungefähr: erste Zeile des Blocks, die das Ziel enthält)
Resolver = Callable[[str, str, int], "str | None"]
# diagram(source) → HTML-Schnipsel (vom Generator erzeugt, schon escaped)
DiagramHook = Callable[[str], str]


@dataclass
class Rendered:
    html: str
    title: str = ""
    headings: list[tuple[int, str, str]] = field(default_factory=list)   # (Ebene, Text, Anker)
    text: str = ""
    mermaid: int = 0


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower().strip()
    text = re.sub(r"[^\w\- ]", "", text)
    return re.sub(r"\s", "-", text) or "abschnitt"


def diagram_sources(text: str) -> list[str]:
    """Quelltexte aller ```plantuml-Blöcke, genau so, wie der Renderer sie sieht."""
    if "plantuml" not in text and "puml" not in text:
        return []
    return [t.content.rstrip("\n") for t in _md().parse(text)
            if t.type == "fence" and _info(t) in DIAGRAM_INFO]


def first_heading(text: str) -> str:
    """Text der ersten Überschrift der Ebene 1 (ohne Parser, für Menü und Titel)."""
    fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        elif not fence and re.match(r"^ {0,3}# ", line):
            return re.sub(r"[*_`]", "", re.sub(r"\s#+\s*$", "", line.strip()[2:])).strip()
    return ""


def _info(token: Token) -> str:
    return token.info.strip().split()[0].lower() if token.info.strip() else ""


def _md() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False}).enable(
        ["table", "strikethrough"])


def render(text: str, resolve: Resolver, diagram: DiagramHook) -> Rendered:
    md = _md()
    tokens = md.parse(text)
    out = Rendered("")
    seen: dict[str, int] = {}
    plain: list[str] = []
    lines = text.splitlines()

    for i, tok in enumerate(tokens):
        if tok.type == "heading_open":
            inline = tokens[i + 1]
            label = "".join(c.content for c in (inline.children or []) if c.type in ("text", "code_inline"))
            base = slugify(label)
            n = seen.get(base, 0)
            seen[base] = n + 1
            anchor = base if n == 0 else f"{base}-{n}"
            tok.attrSet("id", anchor)
            level = int(tok.tag[1])
            if level == 1 and not out.title:
                out.title = label
            out.headings.append((level, label, anchor))
        elif tok.type == "inline" and tok.children:
            _task_item(tokens, i)
            _rewrite_inline(tok.children, resolve, lines, tok.map)
            plain.append(" ".join(c.content for c in tok.children if c.type in ("text", "code_inline")))
        elif tok.type == "fence" and _info(tok) == "mermaid":
            out.mermaid += 1

    def fence(renderer, tokens, idx, options, env):
        t = tokens[idx]
        info = _info(t)
        if info in DIAGRAM_INFO:
            return diagram(t.content.rstrip("\n"))
        code = html.escape(t.content)
        if info == "mermaid":
            return ('<div class="note warn"><span class="badge warn">Diagramm nicht migriert</span> '
                    'Mermaid wird nicht gerendert; bitte auf PlantUML umstellen.</div>'
                    f'<pre class="code"><code>{code}</code></pre>\n')
        cls = f' class="language-{html.escape(info)}"' if info else ""
        return f'<pre class="code"><code{cls}>{code}</code></pre>\n'

    def table_open(renderer, tokens, idx, options, env):
        return '<div class="table-wrap"><table>\n'

    def table_close(renderer, tokens, idx, options, env):
        return "</table></div>\n"

    md.add_render_rule("fence", fence)
    md.add_render_rule("table_open", table_open)
    md.add_render_rule("table_close", table_close)
    out.html = md.renderer.render(tokens, md.options, {})
    out.text = " ".join(plain)
    return out


def _task_item(tokens: list[Token], i: int) -> None:
    """`- [x] Text` in einer Liste: Kästchen als Zeichen (kein Formular)."""
    if i < 2 or tokens[i - 1].type != "paragraph_open" or tokens[i - 2].type != "list_item_open":
        return
    children = tokens[i].children
    first = children[0] if children else None
    if not first or first.type != "text":
        return
    m = re.match(r"^\[([ xX])\]\s+", first.content)
    if not m:
        return
    done = m.group(1) in "xX"
    first.content = first.content[m.end():]
    mark = Token("html_inline", "", 0)
    mark.content = f'<span class="task{" done" if done else ""}" aria-label="{"erledigt" if done else "offen"}">' \
                   f'{"☑" if done else "☐"}</span> '
    children.insert(0, mark)


def _line_of(href: str, lines: list[str], span: list[int] | None) -> int:
    """Zeile (1-basiert) im Block, in der das Ziel steht; sonst die erste Zeile des Blocks."""
    if not span:
        return 0
    start, end = span
    needles = {href, unquote(href)}
    for n in range(start, min(end, len(lines))):
        if any(x and x in lines[n] for x in needles):
            return n + 1
    return start + 1


def _rewrite_inline(children: list[Token], resolve: Resolver, lines: list[str] | None = None,
                    span: list[int] | None = None) -> None:
    stack: list[Token] = []
    lines = lines or []
    for idx, t in enumerate(children):
        if t.type == "html_inline" and not t.content.startswith('<span class="task'):
            # kann bei html=False nicht entstehen; sicherheitshalber als Text
            t.type, t.tag = "text", ""
        elif t.type == "link_open":
            href = t.attrGet("href") or ""
            new = resolve(href, "link", _line_of(href, lines, span))
            if new is None:
                t.tag = "span"
                t.attrs = {"class": "nolink", "title": "Link nicht verfügbar"}
            else:
                t.attrs = {"href": new}
                if new.startswith(("http://", "https://")):
                    t.attrSet("rel", "noopener noreferrer")
            stack.append(t)
        elif t.type == "link_close":
            opener = stack.pop() if stack else None
            if opener is not None and opener.tag == "span":
                t.tag = "span"
        elif t.type == "image":
            src = t.attrGet("src") or ""
            alt = "".join(c.content for c in (t.children or []))
            new = resolve(src, "image", _line_of(src, lines, span))
            if new is None:
                children[idx] = _text(f"[Bild: {alt}]" if alt else "[Bild]")
            else:
                t.attrs = {"src": new, "alt": alt, "loading": "lazy"}


def _text(content: str) -> Token:
    t = Token("text", "", 0)
    t.content = content
    return t
