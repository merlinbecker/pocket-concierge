# Tasks: Nächtliches Wartungsfenster

**Input**: `specs/001-wartungsfenster/` (plan.md, spec.md, research.md, data-model.md, contracts/cli.md)

**Tests**: ja, `host/tests/test-maintenance.sh` (Verfassung V).

## Phase 1: Grundlagen

- [x] T001 `host/bin/pocket-run`: laufende Version nach `~/.local/state/pocket-concierge/version-<rolle>` schreiben (US1)
- [x] T002 `host/bin/pocket-maintenance`: Gerüst mit Konfiguration, `as_user`, Versionsermittlung, Beschäftigt-Prüfung, Sperre

## Phase 2: User Story 2 – Verschiebung (P1)

- [x] T003 [US2] `--postpone`, `--resume`, `--status` in `host/bin/pocket-maintenance`
- [x] T004 [US2] Tests: setzen, aufheben, Ablauf, ungültige und vergangene Zeitpunkte, reine Uhrzeit

## Phase 3: User Story 1 – Update und Neustarts (P1)

- [x] T005 [US1] `run`: Update, Vergleich, Neustart freier Rollen, Wiederholungen, Journal-Einträge
- [x] T006 [US1] Tests: neue Version, gleiche Version, unbekannte Version, beschäftigte Rolle, Verschiebung aktiv

## Phase 4: User Story 3 – Reboot (P2)

- [x] T007 [US3] `reboot`: Markierung, Verschiebung, Beschäftigt-Prüfung, `systemctl reboot`
- [x] T008 [US3] Tests: mit/ohne Markierung, beschäftigt, verschoben

## Phase 5: User Story 4 – Nachtwartung (P2)

- [x] T009 [US4] `nightly` und Test

## Phase 6: systemd und Einrichtung

- [x] T010 Units `pocket-{nightly,maintenance,reboot}.{service,timer}` in `host/systemd/`
- [x] T011 `host/setup-host.sh`: Zeiten lesen und prüfen, Platzhalter ersetzen, Timer aktivieren, apt-Schnipsel gegen automatischen Reboot

## Phase 7: User Story 5 – Status (P3)

- [x] T012 [US5] `host/bin/pocket-status`: Versionen je Rolle, Ausgabe von `pocket-maintenance --status`
- [x] T013 [US5] Test für die Statuszeilen

## Phase 8: Feinschliff

- [ ] T014 `.github/workflows/host.yml`: shellcheck und Test — offen: Das Token der Bau-Rolle darf keine Workflows pushen; Datei liegt bereit, braucht die Freigabe „Workflows“ im PAT
- [x] T015 Doku: `docs/rollen.md`, `docs/bootstrap.md`, `docs/arc42.md` (Laufzeitsicht, ADR), Concierge-Vorlage, Devlog
- [x] T016 Backlog: Datei nach `docs/backlog/erledigt/`, Status in `docs/backlog/README.md`

## Abhängigkeiten

T001–T002 vor allem anderen; T010 vor T011; T014 nach allen Skripten.
