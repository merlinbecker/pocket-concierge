# Specification Quality Checklist: Kartenlogik

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-28
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Offen sind zwei [NEEDS CLARIFICATION] (Grenze von drei eingehalten):
  - **FR-016 Abhaken optimistisch?** A: Gerät zeigt sofort lokal „erledigt“ (auch offline), Server-Stand überschreibt später. B: Erst die aktualisierte Karte vom Server zeigt „erledigt“, bis dahin „wartet“ (dünnster Client). C: Lokal als „vorgemerkt“ markiert (eigene Darstellung), endgültig erst mit Server-Stand. Empfehlung: C, weil der Client dabei nur einen Anzeigezustand hält und keine Logik.
  - **FR-018 Ausgabeformat des Agenten?** A: Agent gibt eine generische Ansicht aus, Adapter erzeugen daraus Playdate-DSL, Kurztext, HTML (entspricht arc42 Kap. 5/8, ADR 11). B: Karten-DSL bleibt das Agent-Format, andere Adapter leiten daraus ab (weniger Umbau, Playdate-lastig). C: Agent gibt je Gerätetyp eigene Ausgaben (mehr Quota, siehe arc42 Kap. 13). Empfehlung: A, mit Abstimmung zu Spec 004.
- DSL-Begriffe (Version, Elementtyp, Kartenart) und Grenzwerte gelten als Fachsprache des Vorhabens, nicht als Umsetzungsdetail. Dateinamen und Code-Bezüge stehen nur im Abschnitt „Befunde“ und in „Betroffene arc42-Kapitel“, wie von der Aufgabe verlangt.
- Spec 004 (Device-Gateway) war beim Schreiben noch nicht vorhanden; Bezüge auf Registry, Geräteprofil und Adapter sind beim Plan gegen sie abzugleichen.
- Validierung: 1 Durchlauf; einzig offener Punkt sind die Rückfragen. Nächster Schritt: `/speckit-clarify`, danach `/speckit-plan`.
- 2026-11-28: Alle Rückfragen mit dem Nutzer geklärt, siehe Abschnitt „Clarifications“ in der Spec.
