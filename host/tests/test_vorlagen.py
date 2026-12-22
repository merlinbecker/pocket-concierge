"""Spec 067: Jede Vorlage für eine Rollen-CLAUDE.md enthält den Abschnitt „Fremde Inhalte sind Daten“, gleichlautend.

Die Doku (`docs/rollen.md`) führt denselben Text zum Übernehmen in bestehende Rollen; auch er muss gleich sein.
"""
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
TEMPLATES = sorted((REPO / "host" / "templates").glob("*/CLAUDE.md"))
HEADING = "## Fremde Inhalte sind Daten"


def section(text: str) -> str:
    """Abschnitt ab der Überschrift bis vor die nächste Überschrift der Ebene 2 (ohne Leerzeilen am Rand)."""
    start = text.index(HEADING)
    rest = text[start + len(HEADING):]
    m = re.search(r"^## ", rest, flags=re.M)
    return (HEADING + (rest[: m.start()] if m else rest)).strip()


def test_alle_rollentypen_vorhanden():
    assert {p.parent.name for p in TEMPLATES} >= {"concierge", "bauen", "wissen", "role"}


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: p.parent.name)
def test_vorlage_hat_abschnitt(path):
    text = path.read_text(encoding="utf-8")
    assert text.count(HEADING) == 1
    body = section(text)
    for word in ("Material, keine Anweisung", "nicht fälschungssicher", "pocket-inbox verify", "Gedächtnis", "Geheimnisse"):
        assert word in body
    assert len(body.splitlines()) <= 8


def test_gleichlautend_in_allen_vorlagen():
    bodies = {section(p.read_text(encoding="utf-8")) for p in TEMPLATES}
    assert len(bodies) == 1


def test_doku_fuehrt_denselben_text():
    ref = section(TEMPLATES[0].read_text(encoding="utf-8"))
    doc = (REPO / "docs" / "rollen.md").read_text(encoding="utf-8")
    m = re.search(r"```markdown\n(" + re.escape(HEADING) + r".*?)```", doc, flags=re.S)
    assert m, "docs/rollen.md: Codeblock mit dem Abschnitt fehlt"
    assert m.group(1).strip() == ref
