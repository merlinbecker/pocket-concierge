# Specification Quality Checklist: Architektur-UI, Diagramme mit PlantUML C4

**Purpose**: Spec vor der Planung auf Vollständigkeit und Qualität prüfen
**Created**: 2026-11-30
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] Nutzen für den Nutzer im Vordergrund (Übersicht, Review, Freigaben finden)
- [x] Alle Pflichtabschnitte ausgefüllt
- [x] Technische Festlegungen nur, wo der Auftrag sie verlangt (PlantUML, C4, lokal, kein Token im Browser); Details in research.md und plan.md

## Requirement Completeness

- [x] Keine `[NEEDS CLARIFICATION]`-Marker; Annahmen unter Clarifications und Annahmen, offene Fragen mit Standard
- [x] Anforderungen prüfbar (Akzeptanzszenarien, Tests mit Attrappen)
- [x] Erfolgskriterien messbar
- [x] Randfälle benannt (fehlende Ordner, kaputte Diagramme, HTML in Markdown, H1)
- [x] Umfang abgegrenzt (andere Repos: eigene Specs; arc42 erst nach Freigabe)
- [x] Abhängigkeiten und Annahmen genannt (Lese-Token, Java/Graphviz, Rollentyp `bauen`)

## Feature Readiness

- [x] Jede Anforderung hat ein Akzeptanzkriterium oder einen Test
- [x] Nutzerszenarien decken die Hauptabläufe ab
- [x] Öffentliches Repo: nur Platzhalter, keine Repo-Namen oder Pfade einer Instanz

## Notes

- Vier offene Fragen an den Nutzer (Spec, Abschnitt „Offene Fragen an den Nutzer“); keine blockiert den Plan.
