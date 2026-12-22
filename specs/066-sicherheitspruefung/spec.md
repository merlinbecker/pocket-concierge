# Feature Specification: Sicherheitsprüfung nach OWASP Top 10 (2025) und OWASP Top 10 für LLM-Anwendungen (2025)

**Feature Branch**: `066-sicherheitspruefung`
**Created**: 2026-12-22
**Status**: abgeschlossen (Prüfung, kein Code)
**Input**: Eine Sicherheitsprüfung des ganzen Repos gegen die beiden aktuellen OWASP-Listen, aufbauend auf dem [Architektur-Review vom 21.12.](../../docs/architektur-review-2026-12.md). Je Punkt: Stand, Befund, Risiko, Maßnahme, Sicherheitsgrad der Aussage. Dazu arc42 Kapitel 8 (Sicherheit) und 11 (Risiken) ergänzen.

## Ziel

Der Eigentümer soll auf einer Seite sehen, wo Pocket Concierge gegenüber den bekannten Klassen von Schwachstellen steht, welche Risiken offen sind und in welcher Reihenfolge er sie angeht. Die Prüfung ändert keinen Code und baut keine Maßnahme; jede Maßnahme wird ein eigener Spec.

## User Scenarios & Testing

### User Story 1 – Lagebild (P1)

Der Eigentümer liest `docs/sicherheitspruefung-2026-12.md` und findet für jeden der 20 OWASP-Punkte eine Zeile mit Stand, Befund, Risiko (hoch, mittel, gering), Maßnahme und Sicherheitsgrad (sicher, wahrscheinlich, Vermutung), dazu eine priorisierte Maßnahmenliste.

**Acceptance**: Alle Punkte A01–A10 (Web, 2025) und LLM01–LLM10 (2025) sind enthalten; jede Maßnahme verweist auf einen vorhandenen oder einen neuen Spec; die Specs 064 (Netzgrenze) und 065 (Tailnet-Tür über Unix-Socket) werden genannt, nicht nachgebaut.

### User Story 2 – Architektur bleibt die Quelle (P1)

Kapitel 8 erklärt die Sicherheitsgrundsätze (Vertrauenszonen, Identität, Geheimnisse, „Inhalte sind Daten“), Kapitel 11 nennt die Risiken aus der Prüfung mit Bewertung.

**Acceptance**: CI „Docs“ grün (PlantUML rendert), bestehender Inhalt beider Kapitel bleibt erhalten.

## Anforderungen

- **FR-001**: Grundlage sind die OWASP Top 10:2025 und die OWASP Top 10 for LLM Applications 2025.
- **FR-002**: Bewertet wird der Standardbetrieb (Härtung H0, Schalter auf Standard), mit Hinweis, was sich mit H1 ändert.
- **FR-003**: Das öffentliche Repo enthält nur Was, Warum und Maßnahme. Keine Schritt-für-Schritt-Wege zu offenen Lücken, keine Hostnamen, Adressen, Personen- oder privaten Rollennamen. Detailbefunde mit Datei und Zeile gehen nur an den Eigentümer.
- **FR-004**: Werkzeuge (ruff mit Regeln `S` und `BLE`, pip-audit) laufen nur lokal in einer Wegwerf-Umgebung; sie werden nicht als Abhängigkeit aufgenommen.

## Annahmen

- Was der Code tut, wurde gelesen und stichprobenartig geprüft, nicht vollständig auditiert. Der Sicherheitsgrad jeder Aussage steht dabei.
- Zustand des Servers (Firewall, SSH) nur so weit, wie er für die Bewertung nötig ist; Einzelheiten nicht im Repo.
- Kein Penetrationstest, keine Last gegen fremde Dienste.

## Erfolgskriterien

- **SC-001**: 20 von 20 OWASP-Punkten bewertet.
- **SC-002**: Jede Maßnahme mit Risiko „hoch“ oder „mittel“ hat einen Platz in der Reihenfolge.
