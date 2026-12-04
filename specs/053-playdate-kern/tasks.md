# Tasks: Gemeinsamer Kern der Playdate-App

**Input**: `specs/053-playdate-kern/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): Lua headless mit lupa, Linux-Prüfstand und pdc in der CI.

## Phase 1: C-Teil (US1, US3)

- [ ] T001 [US3] `git mv playdate/c playdate/kern/c`, `main.c` → `opusrec_pd.c` mit `kern_opusrec_event` und abschaltbarem `eventHandler`
- [ ] T002 [US3] `playdate/kern/c/Makefile`, `test/quality.py`: Pfade im Kern, `APP_SRC`, `OPUSDEC_DIR`
- [ ] T003 [US1] `.github/workflows/pdx-build.yml`, `.gitignore`: neue Pfade, `cp -RL`

## Phase 2: Lua (US1, US2)

- [ ] T004 [US2] `playdate/kern/lua/kern.lua`: `Kern.setup`, Vorgaben
- [ ] T005 [US1] `git mv` der Module nach `playdate/kern/lua/`; Konstanten → `Kern.config`
- [ ] T006 [US1] `playdate/source/kernsetup.lua`, `main.lua` (Imports `kern/…`), Link `source/kern`

## Phase 3: Tests und Doku

- [ ] T007 [US1] `playdate/tests/*`: Ladepfade, `kern` und `kernsetup` in den Fixtures
- [ ] T008 [US2] `playdate/tests/test_kern.py`: zweite Konfiguration (Pfade, Datastore, Art)
- [ ] T009 `playdate/kern/README.md`, `playdate/README.md`, `docs/third-party/libopus.md`
- [ ] T010 CI grün, Dateiliste des `.pdx` mit `main` verglichen
