# Tasks: Opus-Aufnahme im C-Teil der Playdate-App

**Input**: `specs/049-playdate-opus/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): Linux-Prüfstand in der CI, Lua headless mit lupa, pytest mit libopus.

## Phase 1: C-Teil (US1)

- [x] T001 [US1] `playdate/c/opusrec_core.{h,c}`, `fir_taps.h`, `opusrec_alloc.h`: Ring, Tiefpass, 16 kHz, Opus SILK, PDOP, PCM-Pakete bei Encoder-Fehler, Pseudo-Stack-Messung
- [x] T002 [US1] `playdate/c/main.c`: Lua-Tabelle `opusrec`, Mikrofon-Callback, Datei, Messung je Rahmen
- [x] T003 [US1] `playdate/c/Makefile`, `opus.mk`: Gerät mit `common.mk`, `-Os`, Stack je Funktion
- [x] T004 [P] [US1] `playdate/c/test/`: Linux-Prüfstand, `quality.py`, `stats_report.py`, `ci-check.sh`

## Phase 2: Lua (US1, US2)

- [x] T005 [US1] `playdate/source/recorder.lua`: Opus als Standard, 2 Minuten, Töne, `Recorder.maxSeconds`, Pegel aus `opusrec.level`
- [x] T006 [US2] `playdate/source/opus.lua`: Absturzmarke, Abschalten bis neue Version, Berichte an `/rec/diag` mit Puffer
- [x] T007 [US2] `playdate/source/recorder.lua`, `outbox.lua`, `main.lua`: Rückfall mit `codec`/`grund`, „ohne Opus gesendet“, `recover` erkennt PDOP, `gameWillTerminate`
- [x] T008 `playdate/source/settings.lua`, `pdxinfo` (0.7.0/10)

## Phase 3: Server und Host (US3)

- [x] T009 [US3] `server/opusdec.py`, `server/main.py`: Dekodieren per ctypes, `format: "opus"`, 415 ohne libopus, `/health`
- [x] T010 [US3] `host/setup-host.sh`: `libopus0`

## Phase 4: CI, Tests, Doku

- [x] T011 `.github/workflows/pdx-build.yml` (ARM-Build, pdex.bin, Größen, Job „Opus unter Linux“), `server.yml` (libopus0)
- [x] T012 Tests `playdate/tests/test_opus.py`, `server/tests/test_opus.py`; Anpassungen `test_aufnahme.py`, `test_tiles.py`; Doku `playdate/README.md`, `docs/anleitung-transkription.md`, `docs/third-party/libopus.md`

## Phase 5: Nachtrag Pegel und Töne

- [x] T016 `playdate/c/opusrec_core.c`: AGC (Ziel −20 dBFS, +24 dB, Rauschsperre, weicher Limiter), Pegel nach der AGC; Prüfstand mit Abgriff, `agc_check.py`, CI leise/laut/Stille
- [x] T017 `playdate/source/recorder.lua`: Normalisierung im PCM-Rückfall (−3 dBFS, höchstens ×8), Töne Start/Minute/Ende mit B/Schluss unterscheidbar; Tests

## Offen

- [ ] T013 Hand-Probe auf echtem Gerät: Opus-Aufnahme 2 Minuten mit Tönen, `opusrec.status()` (µs je Rahmen, verworfene Samples, Pseudo-Stack), Komplexität 0/1/2 vergleichen, Transkript gegen PCM, Erlaubnisdialog beim ersten Mal, Headset-Mikrofon (Rate)
- [x] T014 Nach dem Rebase auf 048: C-Netztest als Schritt 9 (`c128`, 128 KB) in `playdate/source/netztest.lua` verdrahtet (048 hat kein `Nettest.extra`); `Opus.pollNetTest` läuft aus `Netztest.update`, Fensterzeile „C ↑ 128 KB“ („ohne C“ ohne C-Teil), Diagnose `netztest_c`; Test in `playdate/tests/test_netz.py`
- [x] T015 arc42 5, 6, 7, 8, 11; `specs/README.md`; Devlog; CLAUDE.md (Koordinator)
