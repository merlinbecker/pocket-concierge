# Tasks: Playdate-App aus der CI, Kopplung am Gerät

**Input**: `specs/037-playdate-build-kopplung/` (spec.md, plan.md)

**Tests**: ja (Verfassung): pytest für Server und Frontdoor, `pdc` in der CI, lokal Lua-Syntax.

## Phase 1: Build (US1)

- [x] T001 [US1] `.github/workflows/pdx-build.yml`: SDK 3.1.2 mit SHA-256, `pdc playdate/source`, ZIP, Prüfjob, Release bei `playdate-v*`, `paths`-Filter, Fork-Sperre
- [x] T002 [US1] Overlay-Prüfung im Build-Job: Wegwerf-Build mit `config.example.lua` als `config.lua` erzeugt `config.pdz`; Artefakt ohne `config.pdz`

## Phase 2: Client (US2, US3, US4)

- [x] T003 [US4] `playdate/source/settings.lua`: Vorgaben, Datastore `settings`, Adresse prüfen, Overlay `config.pdz` per `pcall`
- [x] T004 [US2] `playdate/source/pairing.lua`: Adresse per Tastatur, Code anzeigen, abholen im Intervall, 410 → neuer Code, Fehler mit Wiederholung
- [x] T005 [US2] `net.lua`: Adresse aus `Config`, `X-Token` nur mit Schlüssel, Berechtigung abgelehnt, `401` merken
- [x] T006 [US3] `main.lua`: ohne `import "config"`, Kopplungsmodus, Systemmenü „Neu koppeln“ und „Server ändern“, Fußzeile bei `401`
- [x] T007 `config.example.lua` als optionales Overlay, `pdxinfo` 0.3

## Phase 3: Server und Frontdoor (FR-007, FR-008)

- [x] T008 [P] `server/main.py`: Kopplungs-Pfade in `PUBLIC_DEVICE_PATHS`; Test in `server/tests/test_r1.py`
- [x] T009 [P] `host/lib/frontdoor.py`: zwei exakte Locations, Zone `pdc_kopplung`; Test in `host/tests/test_frontdoor_generator.py`

## Phase 4: Doku

- [x] T010 `docs/anleitung-karten.md` Abschnitt 6 neu (Sideload in 3 Schritten), Umzugsschritte gestrichen; `docs/anleitung-r1.md`, `CLAUDE.md`
- [x] T011 `playdate/README.md`
- [x] T012 arc42 5, 6 (Sequenz Kopplung), 7 (CI), 8, 9 (ADR 72), 11, 13; Devlog

## Offen

- [x] T013 CI „Playdate build“ grün nach dem Push (SC-001, PR #17)
- [ ] T014 Koppeln am echten Playdate über den öffentlichen Eingang (SC-003)
