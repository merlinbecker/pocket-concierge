# Tasks: Gemeinsamer Kern der Playdate-App

**Input**: `specs/053-playdate-kern/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): Lua headless mit lupa, Linux-Prüfstand und pdc in der CI.

## Phase 1: C-Teil (US1, US3)

- [x] T001 [US3] `git mv playdate/c playdate/kern/c`, `main.c` → `opusrec_pd.c` mit `kern_opusrec_event` und abschaltbarem `eventHandler`
- [x] T002 [US3] `playdate/kern/c/Makefile`, `test/quality.py`: Pfade im Kern, `APP_SRC`, `OPUSDEC_DIR`
- [x] T003 [US1] `.github/workflows/pdx-build.yml`, `.gitignore`: neue Pfade, `cp -RL`

## Phase 2: Lua (US1, US2)

- [x] T004 [US2] `playdate/kern/lua/kern.lua`: `Kern.setup`, Vorgaben
- [x] T005 [US1] `git mv` der Module nach `playdate/kern/lua/`; Konstanten → `Kern.config`
- [x] T006 [US1] `playdate/source/kernsetup.lua`, `main.lua` (Imports `kern/…`), Link `source/kern`

## Phase 3: Tests und Doku

- [x] T007 [US1] `playdate/tests/*`: Ladepfade, `kern` und `kernsetup` in den Fixtures
- [x] T008 [US2] `playdate/tests/test_kern.py`: zweite Konfiguration (Pfade, Datastore, Art)
- [x] T009 `playdate/kern/README.md`, `playdate/README.md`, `docs/third-party/libopus.md`
- [x] T010 CI grün, Dateiliste des `.pdx` mit `main` verglichen (gleich bis auf den leeren Ordner `kern/`; `main.pdz` +2,4 KB, `pdex.bin` +17 Byte)

## Phase 4: Eigenes Repo (US3, Spec-Entscheidung 6)

- [x] T011 [US3] Repo playdate-kern: Geschichte mit `git filter-repo`, eigene CI, Spec Kit, arc42, Tests, Beispiel-App
- [x] T012 [US3] `playdate/kern` als Submodul, `.github/workflows/pdx-build.yml` und `docs.yml` mit `submodules: true`
- [x] T013 Doku: `playdate/README.md`, `CLAUDE.md`, arc42 7, Devlog
- [x] T014 CI grün, Dateiliste des `.pdx` mit dem Stand vor dem Submodul verglichen
