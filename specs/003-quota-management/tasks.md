# Tasks: Quota-Management

**Input**: `specs/003-quota-management/` (plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md)

**Tests**: ja, `host/tests/test_quota.py` (pytest, synthetische Verläufe) und `host/tests/test-quota.sh` (Attrappen für tmux, pocket-inbox, pocket-card) (Verfassung V).

## Phase 1: Grundlagen

- [x] T001 `host/lib/quota.py`: Konfiguration (Umgebung, `quota.env`), Uhr `POCKET_QUOTA_NOW`, Pfade, Sperre, atomares Schreiben von `state.json` und `paused-until` (data-model.md)
- [x] T002 `host/bin/pocket-quota`: Hülle (Konfiguration lesen, root → Pocket-Benutzer für schreibende Befehle, Python finden)
- [x] T003 [P] `host/bin/pocket-inbox`: `--kind`, Kopfzeile `kind:`; `pocket-remind` (`--kind remind`)

## Phase 2: US 1 – Pause bis zum echten Reset (P1)

- [x] T004 [US1] `quota.py scan`: Verläufe inkrementell (auch `subagents/`), Limit-Einträge mit `resetsAt`/`rateLimitType`, Antworten als „letzte Antwort“; Terminaltext mit `--pane`/`--before`; Reset-Text lesen (research.md 1); Pause nur verlängern, Plausibilität, Rückfall
- [x] T005 [US1] `pause`, `resume`, `mode`
- [x] T006 [US1] Tests: Limit-Eintrag → Pause bis Reset + Abstand; Text „resets 8am (UTC)“, „6:20pm“, mit Datum, vorbei → morgen; unplausibel → pauschal; Verkürzen verboten; Pause von Hand; alte Terminal-Meldung zählt nicht

## Phase 3: US 2 und US 6 – Geordnet weitermachen, unterbrochene Rollen (P1)

- [x] T007 [US2] `wake-plan [--after-pause]`, `pending-resume`, `woke`, `is-interrupted`; quota-geparkte zurück
- [x] T008 [US6] Unterbrochen-Markierung aus `scan` (Limit ohne spätere Antwort), Aufheben bei Antwort und nach `woke`
- [x] T009 [US2] `host/bin/pocket-watch`: Pause aus `pocket-quota`, Warten bis Pausenende, Reihe mit Abbruch, Anstoß `CONTINUE_MESSAGE`, Takt weckt auch unterbrochene, Sparbetrieb nur dringend, `ack-paused`, einbindbar mit `POCKET_WATCH_LIB=1`
- [x] T010 [US2] Tests: Reihenfolge dringend → älteste → jüngere; Abbruch bei neuem Limit; keine Aufträge → niemand; Anstoß an unterbrochene genau einmal; Sparbetrieb; Rückfrage-geparkte bleiben geparkt (pytest und `test-quota.sh`)

## Phase 4: US 3, US 7 – Status und Statistik (P2)

- [x] T011 [US7] Verbrauch je Antwort (einmal je `message.id`, Gewicht, Modellfaktor), Zuordnung zu Auftragsfenstern, Arten; `stats [--json] [--days N]`
- [x] T012 [US3] `status [--json|--short]`; `host/bin/pocket-status` zeigt die Zeilen
- [x] T013 [US7] Tests: Dedupe, Anteile je Rolle/Art/Tag, `--days`, keine Daten, keine Inhalte in der Ausgabe

## Phase 5: US 4, US 8 – Warnung, Statuszeile, Karte (P2)

- [x] T014 [US4] `statusline` (speichert `rate_limits`, gibt Zeile aus); Stufen in `tick`; Warnung einmal je Stufe und Woche, Sparbetrieb dringend; ohne Daten keine
- [x] T015 [US8] `card [--send]`; feste Karte im `tick` nur bei Änderung; `ack-paused`
- [x] T016 [US8] Tests: Karte besteht `server/cards.py` ohne Reparatur, ohne Daten „nicht verfügbar“, gleicher Inhalt → kein Versand; Warnstufen; Statuszeile ohne `rate_limits`

## Phase 6: US 5 – Nachtwartung (P3)

- [x] T017 [US5] `nightly-allowed`, `nightly-start`, Budget-Prüfung in `tick`; `host/bin/pocket-maintenance nightly` angepasst
- [x] T018 [US5] Tests: Pause/Sparbetrieb → kein Auftrag; Budget überschritten → genau ein dringender Abschluss-Auftrag; `test-maintenance.sh` angepasst

## Phase 7: Einrichtung, Vorlage, Doku

- [x] T019 `host/systemd/pocket-quota.service` und `.timer`; `pocket-watch.service` liest `quota.env`; `host/setup-host.sh`: Timer aktivieren, Statuszeile eintragen (nur ohne eigene, robust gegen fehlende/kaputte Datei)
- [x] T020 `.github/workflows/host.yml`: Test Quota
- [x] T021 `host/templates/concierge/CLAUDE.md`: Abschnitt „Quota“ (Befehle, Warnung, Karte, Pause von Hand)
- [x] T022 Doku: `docs/rollen.md` (Quota), `docs/karten-dsl.md` (Quota-Karte), arc42 02, 04, 05, 06, 07, 08, 09 (ADR 33), 10, 11, 12, 13; Spec 001 (Nachtwartung entfällt bei Pause); Devlog 2026-11-29; Backlog-Status
- [x] T023 Prüfen: shellcheck, alle Host-Tests, grep auf persönliche Daten, CI grün

## Abhängigkeiten

T001–T002 vor allem; T004 vor T007/T008/T011; T009 nach T007; T014 vor T015/T017; Doku zuletzt.
