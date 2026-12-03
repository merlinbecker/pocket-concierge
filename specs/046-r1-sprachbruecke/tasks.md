# Tasks: Diktat am R1 über die Sprachbrücke von rabbitOS

**Input**: `specs/046-r1-sprachbruecke/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): node ohne Browser mit Attrappe der Brücke, pytest mit Testordner.

## Phase 1: Server (US2)

- [x] T001 [US2] `server/main.py`: `PDC_R1_STT` (`rabbit`|`aus`), `GET /r1/config.json`
- [x] T002 [P] [US2] Test `server/tests/test_r1.py::test_r1_config_schalter`

## Phase 2: Creation (US1, US2, US3)

- [x] T003 [US1] `server/web/tiles.js`: `Tiles.panel`; Test `server/web/test/tiles.test.js`
- [x] T004 [US1] `clients/r1/app.js`: Brücke, `onPluginMessage`, Text an `/task-text`, Fenster, Wächter mit Diagnose `stt_timeout`
- [x] T005 [US2] `clients/r1/app.js`: Schalter aus `config.json`, „Diktat am R1 aus“
- [x] T006 [US3] `clients/r1/app.js`: Rückfall `getUserMedia` nur ohne Brücke
- [x] T007 [P] Tests `clients/r1/test/app.test.js`: Attrappe `CreationVoiceHandler`, start/stop, Text, doppeltes Ende, Wächter, Schalter, Rückfall

## Phase 3: Doku

- [x] T008 `docs/anleitung-r1.md` (Abschnitt Diktat), Annahme in `specs/028-tageskarte-playdate-r1/spec.md`
- [x] T009 arc42 6, 9, 11; `specs/README.md`; Devlog 2026-12-03 (Koordination)
- [ ] T010 Test am Gerät: Diktat am R1 mit Brücke, Schalter `aus`
