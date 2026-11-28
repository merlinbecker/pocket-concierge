# Tasks: Erinnerungen

**Input**: `specs/009-erinnerungen/` (plan.md, spec.md, research.md, data-model.md, contracts/cli.md, contracts/server.md, quickstart.md)

**Tests**: ja, `host/tests/test-remind.sh` (Attrappen) und `server/tests/test_remind.py` (pytest) (Verfassung V).

## Phase 1: Grundlagen

- [ ] T001 `host/bin/pocket-remind`: Gerüst mit Konfiguration (`pocket-concierge.env`, `remind.env`), Zeitzone mit Prüfung und Standard, Uhr `POCKET_REMIND_NOW`, Sperre, atomares Schreiben, Wechsel zum Pocket-Benutzer bei root (research.md 1, 2, 10)
- [ ] T002 `host/bin/pocket-remind`: Zeitfunktionen: Zeitangabe lesen (reine Uhrzeit → nächstes Vorkommen, Sommerzeit-Lücke), Ortszeit `hm` + Datum → Epoch, Anzeige in Ortszeit

## Phase 2: User Story 1 – Anlegen und Verwalten (P1)

- [ ] T003 [US1] `pocket-remind add`, `list`, `move`, `delete` nach contracts/cli.md
- [ ] T004 [US1] Tests in `host/tests/test-remind.sh`: verschiedene Zeitangaben, reine Uhrzeit in der Vergangenheit, unlesbar und vergangen abgelehnt (Exit 2, nichts geändert), verschieben, löschen, unbekannte Kennung (Exit 3), ungültige Zeitzone

## Phase 3: User Story 2 – Zustellung über den Concierge (P1)

- [ ] T005 [US2] `pocket-remind tick`: fällige sammeln, ein dringender Auftrag mit fertiger Karte, Zustand erst nach dem Auftrag, verspätet; `ack`; `answer` (done, 1h, tomorrow, Vorkommen prüfen)
- [ ] T006 [US2] `server/main.py`: Antworten `remind:…` in `/interaction` (Prüfung, Aufruf, Bestätigungskarte, Weitergabe an den Concierge ohne Statuskarte), automatische Quittung in `/internal/cards` (contracts/server.md)
- [ ] T007 [US2] Tests: Auftrag genau einmal, mehrere zusammengefasst, Inbox-Fehler → erneut, `ack`, Antworten und doppelte Antworten (`host/tests/test-remind.sh`); Server-Handler, Idempotenz, alte Antwort, fehlender Befehl, Quittung (`server/tests/test_remind.py`)

## Phase 4: User Story 3 – Rückfallkarte ohne Modell (P1)

- [ ] T008 [US3] `pocket-remind tick`: Rückfallkarte bei Pause sofort, sonst nach Frist, höchstens fünf je Lauf, erneuter Versuch bei Fehler, keine nach Übernahme
- [ ] T009 [US3] Tests: Pause, Frist, übernommen, Server nicht erreichbar, mehr als fünf, Journal ohne Text

## Phase 5: User Story 4 – Wiederholungen (P3)

- [ ] T010 [US4] `--repeat daily|weekdays|weekly`: nächstes Vorkommen nach Zustellung, „Erledigt“ plant es, Verschieben nur aktuell
- [ ] T011 [US4] Tests: täglich über die Sommerzeit-Umstellung, werktags Freitag → Montag, wöchentlich, Erledigt bei Wiederholung, Löschen beendet

## Phase 6: User Story 5 – Überblick (P3)

- [ ] T012 [US5] `pocket-remind summary`; `host/bin/pocket-status` zeigt die Zeile; Nachtwartung in `host/bin/pocket-maintenance` nennt den Abgleich mit `todos.md`
- [ ] T013 [US5] Tests: Status mit und ohne Erinnerungen, ohne Texte

## Phase 7: Einrichtung, Vorlage, Doku

- [ ] T014 `host/systemd/pocket-remind.service` und `.timer`; `host/setup-host.sh`: `remind.env` robust lesen, Takt prüfen und einsetzen, Timer aktivieren
- [ ] T015 [P] `host/templates/concierge/CLAUDE.md`: Abschnitt „Erinnerungen“ (FR-020)
- [ ] T016 [P] `.github/workflows/host.yml`: Test Erinnerungen
- [ ] T017 arc42 5, 6 (Szenario J), 7, 8, 9 (ADR 30), 10, 11, 12, 13; `docs/rollen.md`, `docs/bootstrap.md`, `docs/poc-setup.md`, `docs/karten-dsl.md` (Schlüssel und Werte), Devlog `docs/devlog/2026-11-28.md`, Backlog-Status
- [ ] T018 shellcheck, alle Host-Tests, pytest; grep auf persönliche Daten; Commit, Push, CI prüfen

## Abhängigkeiten

T001 → T002 → T003 → T005 → T008 → T010; T006 unabhängig vom Host-Skript (Attrappe). Doku (T015, T017) nach dem Code.
