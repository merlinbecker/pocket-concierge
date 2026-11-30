# Specification Quality Checklist: GitHub über den Broker

**Purpose**: Vollständigkeit und Qualität der Spec vor `tasks` prüfen
**Created**: 2026-11-30
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] Nutzen und Ziel klar (Token raus aus den Agenten, Kontrolle über den Kontext)
- [x] Vorgaben des Nutzers vollständig übernommen (Clarifications)
- [x] Annahmen statt Rückfragen festgehalten (A1–A11)
- [x] Keine persönlichen Daten, Repo-Namen oder Hostnamen (nur Platzhalter)

## Requirement Completeness

- [x] Anforderungen testbar (Attrappen für GitHub, echtes `git`/`gh` gegen Attrappe)
- [x] Erfolgskriterien messbar (SC-001 bis SC-005)
- [x] Edge Cases benannt (versiegelt, gesperrt, 401, Weiterleitungen, SSH-Remotes, Umgehung)
- [x] Grenze bis H1 ehrlich beschrieben
- [x] Betroffene arc42-Kapitel genannt
- [x] Offene Fragen 1–4 (plan.md) vom Nutzer entschieden (2026-11-30)

## Feature Readiness

- [x] Migration mit Rückweg und Rotation beschrieben
- [x] Alternativen bewertet (research.md 2, 5, 9, 10)
- [x] Spike (Phase 0) bestätigt die Annahmen zu GraphQL-Formen und Fehlertexten von `git` (research.md, Abschnitt 12); Weiterleitungs-Hosts gegen das echte GitHub prüft die Probe vor der Umstellung
