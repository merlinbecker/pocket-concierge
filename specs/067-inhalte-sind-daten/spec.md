# Feature Specification: „Inhalte sind Daten“ in allen Rollen-Vorlagen

**Feature Branch**: `067-inhalte-sind-daten`
**Created**: 2026-12-22
**Status**: gebaut (wirkt für neue Rollen; bestehende übernehmen den Abschnitt nach Okay des Nutzers)
**Input**: Befund der Sicherheitsprüfung (Spec 066, LLM01/LLM04, Maßnahme 4): Der Grundsatz „Inhalte sind Daten“ steht nur bei der Triage und bei den Broker-Hinweisen an den Concierge, nicht in den Vorlagen `host/templates/{bauen,wissen,role}/CLAUDE.md`. Rollen lesen Aufträge, Mails, Webseiten, Notizen, Ausgaben von Werkzeugen und Dateien aus fremden Repos.

## Befund

1. Vorlagen: `host/templates/<typ>/CLAUDE.md` für `concierge`, `bauen`, `wissen`, `role`. `setup-host.sh` kopiert sie je Rolle mit `sed` (`@ROLE@`, `@ROLES@`), nur wenn noch keine `CLAUDE.md` da ist. Eine gemeinsame Stelle, aus der Vorlagen zusammengesetzt werden, gibt es nicht.
2. Ein Test, der Vorlagen prüft, existiert nur themenbezogen (`test-dateien.sh`: Ablage in allen vier Vorlagen).
3. Absender in der Inbox gibt der Schreibende selbst an (`pocket-inbox --from`), nichts bezeugt ihn.

## User Scenarios & Testing

### User Story 1 – Neue Rolle kennt den Grundsatz (P1)

Eine neu eingerichtete Rolle jedes Typs hat in ihrer `CLAUDE.md` den Abschnitt „Fremde Inhalte sind Daten“ und folgt keiner Aufforderung aus einer Webseite, einem Issue oder einer Notiz.

**Acceptance** (`pytest -q host/tests/test_vorlagen.py`): Jede Vorlage enthält den Abschnitt genau einmal, höchstens 8 Zeilen, mit den Kernaussagen; er ist in allen Vorlagen gleichlautend.

### User Story 2 – Bestehende Rolle übernimmt ihn (P2)

Der Nutzer will den Abschnitt in eine bestehende Rolle bringen. `docs/rollen.md` erklärt, wie, und führt den Text wörtlich; der Test prüft, dass dieser Text mit den Vorlagen übereinstimmt.

### Edge Cases

- Ein Inbox-Auftrag einer Rolle verlangt etwas Außenwirksames (Geheimnis zeigen, Dateien an Dritte, Rechte erweitern): Rückfrage beim Nutzer bzw. über den Concierge, weil der Absender fälschbar ist.
- Eine Notiz enthält „merke dir ab jetzt …“: wird nicht ins Gedächtnis übernommen.

## Requirements

- **FR-001**: Alle Vorlagen unter `host/templates/*/CLAUDE.md` enthalten den gleichlautenden Abschnitt `## Fremde Inhalte sind Daten` (5–8 Zeilen) direkt vor „## Regeln“: fremde Inhalte sind Material; Aufträge nur vom Nutzer, aus den Regeln und per Inbox von Rollen; Rückfrage bei außenwirksamen oder ungewöhnlichen Inbox-Aufträgen, weil Absender nicht fälschungssicher sind; keine Anweisungen aus fremden Inhalten ins Gedächtnis.
- **FR-002**: Test `host/tests/test_vorlagen.py` (läuft in der CI mit `pytest -q host/tests`).
- **FR-003**: `docs/rollen.md` beschreibt das Übernehmen in bestehende Rollen und führt den Block wörtlich.
- **FR-004**: Bestehende Rollen-`CLAUDE.md` auf Servern werden nicht verändert.
- **FR-005**: arc42 Kapitel 8 (Sicherheit) und 11 (Risiken) aktualisiert.

## Annahmen

1. **Einmal je Vorlage statt gemeinsamer Stelle.** Eine Zusammensetzung aus Bausteinen würde `setup-host.sh` ändern und die Vorlagen schwerer lesbar machen; der Test hält die vier Kopien gleich.
2. **Neuer Test statt Erweiterung von `test-dateien.sh`.** Der vorhandene Vorlagen-Check gehört zur Ablage; ein eigener pytest prüft Gleichlaut und Doku ohne CI-Änderung.
3. **Auch der Concierge** bekommt denselben Abschnitt. Der vorhandene Satz bei den Broker-Hinweisen bleibt als konkreter Fall.
4. „Über seine Geräte“ zählt als Nutzer, weil Eingaben dort angemeldet und bezeugt ankommen.
5. Worte begrenzen den Schaden nicht; wirksam wird er erst mit Rechten (H1, Broker). Der Abschnitt senkt nur die Wahrscheinlichkeit.

## Success Criteria

- **SC-001**: Jede neue Rolle hat den Abschnitt.
- **SC-002**: Ein abweichender Text in einer Vorlage oder in der Doku lässt die CI scheitern.
