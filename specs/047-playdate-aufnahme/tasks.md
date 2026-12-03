# Tasks: Playdate-Aufnahme mit B und schneller Upload

**Input**: `specs/047-playdate-aufnahme/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): Lua headless mit lupa, pytest für die Frontdoor.

## Phase 1: Upload (US1)

- [x] T001 [US1] `playdate/source/net.lua`: Verbindung mit Keep-alive wiederverwenden, verwerfen bei Fehler, Schließen, Adresswechsel, Leerlauf; Wächter `Net.update`
- [x] T002 [US1] `playdate/source/outbox.lua`: Chunks zu 32 KB, `size` je Eintrag (ohne: 8 KB), Diagnose `client` im `done`, `hasRecording`
- [x] T003 [US1] `playdate/source/inbox.lua`, `main.lua`: Abruf höchstens alle 30 s während des Uploads, Inbox vor Outbox, `Net.drop` beim Neu-Koppeln
- [x] T004 [US1] `playdate/source/recorder.lua`: Downsampling als Mittelwert, `Recorder.downsample` testbar; `tools/fake_playdate.py` gleichgezogen
- [x] T005 [P] [US1] `host/tests/test_frontdoor_generator.py`: Grenze 64 KB am Geräte-Eingang festgehalten

## Phase 2: Bedienung (US2)

- [x] T006 [US2] `playdate/source/main.lua`: B halten startet (aus `update`), eingerastet, B beendet, B kurz schließt, A nur aktivieren; auch im Altformat
- [x] T007 [US2] `playdate/source/view.lua`, `tiles.lua`: Fenster „Aufnahme“ aus Tiles mit Pegelbalken, `Tiles.glyph`, Leerlauftext
- [x] T008 [US2] `playdate/source/recorder.lua`: Pegel über `startListening`/`getLevel`

## Phase 3: Tests und Doku

- [x] T009 `playdate/tests/test_aufnahme.py` (Keep-alive, Fehler, Chunks, alter Eintrag, Inbox-Pause, Mittelwert, Bedienung, Fenster, Höchstdauer); `test_tiles.py` Version 0.6.0/8
- [x] T010 `playdate/pdxinfo` 0.6.0, buildNumber 8; `playdate/README.md`, `docs/poc-setup.md`, `docs/karten-dsl.md`, `docs/anleitung-karten.md`, `playdate/config.example.lua`
- [ ] T011 Hand-Probe auf echtem Gerät: `up_ms` im Journal, Pegelbalken bewegt sich, Mikrofon-Erlaubnis beim ersten Halten, Ton nach dem Mitteln verständlich
- [x] T012 arc42 6, 8, 11; `specs/README.md`; Devlog (Koordinator)
