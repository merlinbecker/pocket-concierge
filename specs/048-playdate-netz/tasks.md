# Tasks: Playdate-Netz (Lesezeit, Netztest, Upload über TCP)

**Input**: `specs/048-playdate-netz/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): Lua headless mit lupa, pytest für Server und Frontdoor.

## Phase 1: Upload robust (US1)

- [x] T001 [US1] `playdate/source/net.lua`: `setReadTimeout(30)`, Antwort während des Empfangs sammeln, `Net.wake`
- [x] T002 [US1] `playdate/source/outbox.lua`: Pause bis 20 s, WLAN wecken, Rest alter Einträge als ein Chunk (`plan`), neueste Aufnahme zuerst, Interaktionen vorn
- [x] T003 [US1] `playdate/source/outbox.lua`: Messung je Anfrage, `client` im `done` (≤ 8 Schlüssel), Fehler-Diagnose je Minute
- [x] T004 [US1] `playdate/source/inbox.lua`: 25 s statt 30 s, kein Abruf, solange eine Aufnahme senden will

## Phase 2: Netztest und TCP (US2)

- [x] T005 [US2] `server/main.py`: `PUT`/`GET /rec/probe`, `client_diag` mit Ziffern, „Netz-Diagnose“; Tests `server/tests/test_rec_netz.py` (Grenzen, Schlüssel, alter Eintrag byte-gleich)
- [x] T006 [P] [US2] `host/lib/frontdoor.py`: `/rec/probe` über die Location `/rec`; Test `host/tests/test_frontdoor_generator.py`
- [x] T007 [US2] `playdate/source/nettcp.lua`: HTTP/1.1 über die TCP-API, Fortschritt, Antwort lesen, Zeiten
- [x] T008 [US2] `playdate/source/netztest.lua`, `main.lua`, `view.lua`: Systemmenü, Fenster mit Zeilen, zwei Diagnose-Zeilen, A schaltet TCP (`settings.lua`)
- [x] T009 [US2] `playdate/source/outbox.lua`, `main.lua`: Chunk über TCP mit Rückfall auf HTTP, Fenster „Senden“ mit echtem Balken

## Phase 3: Nachtrag (gehaltene Verbindung, Vorwärmen)

- [x] T010 `playdate/source/net.lua`: `Net.hold` (60 s nach dem Leeren), aktives Schließen, `Net.keepWarm`
- [x] T011 `playdate/source/main.lua`, `recorder.lua`, `outbox.lua`: Vorwärmen während Aufnahme und Herunterrechnen, `post_ms`
- [x] T012 `host/lib/frontdoor.py`: `keepalive_timeout 90s` für `/rec`; Test

## Phase 4: Tests und Doku

- [x] T013 `playdate/tests/test_netz.py` (neu), `test_aufnahme.py` und `test_tiles.py` angepasst (Fakes für `setReadTimeout`, `setRequestCallback`, TCP, Systemmenü)
- [x] T014 `playdate/source/pdxinfo` 0.6.1, buildNumber 9; `playdate/README.md`; Spec, Plan, Tasks

## Offen

- [ ] T015 Hand-Probe auf echtem Gerät nach dem Messplan der Spec (Netztest, Aufnahme über HTTP und TCP, alter Eintrag)
- [ ] T016 Entscheidung Codec nach der Regel in der Spec (Nutzer, nach T015)
- [ ] T017 arc42 6, 8, 11; `specs/README.md`; Devlog (Koordinator)
