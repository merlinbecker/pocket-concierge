# Implementation Plan: Sicherheitsprüfung

**Branch**: `066-sicherheitspruefung` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

Prüfung ohne Code: Doku, Specs, Vorlagen und Code von Frontdoor, pocket-server, Broker, Eingangs-Queue, Kartenverteiler, Host-Werkzeugen und CI lesen; ruff (`S`, `BLE`) und pip-audit lokal laufen lassen; Ergebnis als `docs/sicherheitspruefung-2026-12.md`, dazu arc42 Kapitel 8 und 11, Devlog und Verweise.

## Constitution Check

- I. Generisch und öffentlich: keine Hostnamen, Adressen, Personen oder privaten Rollennamen; Detailbefunde nur im Bericht an den Eigentümer. ✔
- VII. arc42 im selben PR: Kapitel 8 und 11. ✔
- VIII. Diagramme als PlantUML mit C4, A4 hochkant, wenige Elemente. ✔
- Kein Code ohne Spec: Es entsteht kein Code; Maßnahmen werden eigene Specs.

## Vorgehen

1. Bekannte Lage aufnehmen: Architektur-Review vom 21.12., Kapitel 11, Specs 016, 022, 064, 065.
2. Je OWASP-Punkt die zuständigen Stellen lesen (Zugang, Sitzungen, CSRF, Abfragen, Ausgaben, Abhängigkeiten, CI, Update-Weg, Vorlagen der Rollen, Inbox, Triage, MCP-Gateway, Quota).
3. Werkzeuge lokal: ruff mit `S` und `BLE` (Treffer stichprobenartig gesichtet), pip-audit gegen die Anforderungsdateien.
4. Bewertung je Punkt mit Risiko und Sicherheitsgrad, dann Reihenfolge der Maßnahmen.

## Entscheidungen

1. **Bewertung im Standardbetrieb.** Was mit H1 anders wird, steht dabei; H1 ist gebaut, aber aus.
2. **Öffentlich nur Warum.** Das Repo ist öffentlich; Wege zu offenen Lücken würden Angreifern mehr helfen als Lesern.
3. **Maßnahmen als Verweise.** Was Spec 064 und 065 abdecken, wird dort gebaut.
