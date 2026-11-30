"""Spec-Stand aus Dateien ableiten (FR-010 bis FR-013). Kein gespeicherter Zustand."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_DIR = re.compile(r"^(\d{3,4})-([a-z0-9][a-z0-9._-]*)$")
_STATUS = re.compile(r"^\s*\*\*Status\*\*\s*:\s*(.+)$", re.M)
_CREATED = re.compile(r"^\s*\*\*Created\*\*\s*:\s*(\S+)", re.M)
_INPUT = re.compile(r"^\s*\*\*Input\*\*\s*:\s*(.+)$", re.M)
_DONE = re.compile(r"^\W*(?:mvp\s+)?(gebaut|umgesetzt|abgeschlossen|erledigt|fertig|done|implemented|complete[d]?)\b", re.I)
_TASK = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s", re.M)
_CLAR = re.compile(r"\[NEEDS CLARIFICATION:\s*([^\]]+)\]")
_QA = re.compile(r"^\s*[-*]\s+Q:\s*(.+?)\s*(?:(?:→|->)\s*A:\s*(.*))?$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_OPEN_HEAD = re.compile(r"(?i)\b(offene fragen|open questions)\b")
_ANSWERED = re.compile(r"(?i)\b(beantwortet|erledigt|geklärt|entschieden|answered|resolved)\b")
_ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
_PREFIX = re.compile(r"^(?:feature specification|spezifikation|spec)\s*:\s*", re.I)

PHASES = ("specify", "plan", "tasks", "implement", "done", "incomplete")


@dataclass
class Spec:
    dirname: str
    number: str
    slug: str
    title: str
    status_line: str = ""
    created: str = ""
    phase: str = "incomplete"
    done_tasks: int = 0
    total_tasks: int = 0
    open_questions: list[str] = field(default_factory=list)
    assumptions: list[tuple[str, str]] = field(default_factory=list)
    why: str = ""
    when: str = ""
    docs: list[str] = field(default_factory=list)      # Pfade relativ zum Spec-Ordner

    @property
    def is_done(self) -> bool:
        return self.phase == "done"

    @property
    def progress(self) -> str:
        return f"{self.done_tasks}/{self.total_tasks}" if self.total_tasks else ""


def plain(text: str) -> str:
    """Markdown-Auszeichnung grob entfernen (für Kurztexte)."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def first_sentence(text: str, limit: int = 200) -> str:
    text = plain(text)
    m = re.search(r"(?<=[.!?])\s", text)
    if m and m.start() >= 20:
        text = text[:m.start()]
    if len(text) > limit:
        text = text[:limit - 1].rstrip() + "…"
    return text


def find_date(text: str) -> str:
    m = _ISO.search(text)
    if m:
        return m.group(1)
    m = _DE.search(text)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return ""


def _title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m and len(m.group(1)) == 1:
            return _PREFIX.sub("", plain(m.group(2))) or fallback
    return fallback


def _first_paragraph(text: str) -> str:
    para: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            if para:
                break
            continue
        if s.startswith(("#", "**", "|", ">", "```", "---", "- ", "* ")) and not para:
            continue
        para.append(s)
    return " ".join(para)


def _open_question_items(text: str) -> list[str]:
    items: list[str] = []
    level = 0
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING.match(line)
        if m:
            lv = len(m.group(1))
            if level and lv <= level:
                level = 0
            if _OPEN_HEAD.search(m.group(2)) and not _ANSWERED.search(m.group(2)):
                level = lv
            continue
        if level:
            li = re.match(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+(.*)", line)
            if li and not re.search(r"(?i)\b(beantwortet|erledigt|entschieden)\b", li.group(1)):
                items.append(first_sentence(li.group(1), 240))
    return items


def analyze(dirname: str, files: dict[str, str], last_commit: str = "") -> Spec:
    """files: Pfad relativ zum Spec-Ordner → Text (nur Markdown)."""
    m = _DIR.match(dirname)
    number, slug = (m.group(1), m.group(2)) if m else ("", dirname)
    spec_text = files.get("spec.md", "")
    spec = Spec(dirname, number, slug, _title(spec_text, slug.replace("-", " ")) if spec_text else slug.replace("-", " "))
    spec.docs = sorted(files, key=_doc_order)
    if not spec_text:
        spec.phase = "incomplete"
        spec.when = last_commit[:10]
        return spec
    s = _STATUS.search(spec_text)
    spec.status_line = plain(s.group(1)) if s else ""
    c = _CREATED.search(spec_text)
    spec.created = c.group(1) if c else ""
    tasks = files.get("tasks.md")
    if tasks is not None:
        marks = _TASK.findall(tasks)
        spec.total_tasks = len(marks)
        spec.done_tasks = sum(1 for x in marks if x in "xX")
    if _DONE.match(spec.status_line) or (spec.total_tasks and spec.done_tasks == spec.total_tasks):
        spec.phase = "done"
    elif tasks is not None:
        spec.phase = "implement" if spec.done_tasks else "tasks"
    elif "plan.md" in files:
        spec.phase = "plan"
    else:
        spec.phase = "specify"
    inp = _INPUT.search(spec_text)
    spec.why = first_sentence(inp.group(1) if inp else _first_paragraph(spec_text))
    spec.when = find_date(spec.status_line) if spec.is_done else ""
    spec.when = spec.when or last_commit[:10] or spec.created
    for line in spec_text.splitlines():
        qa = _QA.match(line)
        if qa:
            if qa.group(2) is None or not qa.group(2).strip():
                spec.open_questions.append(first_sentence(qa.group(1), 240))
            else:
                spec.assumptions.append((first_sentence(qa.group(1), 240), first_sentence(qa.group(2), 300)))
    if not spec.is_done:
        for name in ("spec.md", "plan.md"):
            prose = re.sub(r"(?s)(`+).*?\1", "", re.sub(r"(?ms)^ {0,3}(```|~~~).*?^ {0,3}\1", "", files.get(name, "")))
            spec.open_questions += [first_sentence(x, 240) for x in _CLAR.findall(prose)]
        spec.open_questions += _open_question_items(spec_text)
        spec.open_questions = list(dict.fromkeys(spec.open_questions))
    else:
        spec.open_questions = []
    return spec


_ORDER = ["spec.md", "plan.md", "research.md", "data-model.md", "tasks.md", "quickstart.md"]


def _doc_order(path: str) -> tuple:
    return (_ORDER.index(path) if path in _ORDER else len(_ORDER), path.count("/"), path)


def doc_label(path: str) -> str:
    labels = {"spec.md": "Spec", "plan.md": "Plan", "research.md": "Recherche", "data-model.md": "Datenmodell",
              "tasks.md": "Aufgaben", "quickstart.md": "Quickstart"}
    if path in labels:
        return labels[path]
    name = path[:-3] if path.endswith(".md") else path
    return name.replace("contracts/", "Schnittstelle: ").replace("checklists/", "Checkliste: ")


PHASE_LABEL = {"specify": "specify", "plan": "plan", "tasks": "tasks", "implement": "implement",
               "done": "abgeschlossen", "incomplete": "unvollständig"}
