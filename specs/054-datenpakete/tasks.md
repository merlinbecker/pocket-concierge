# Tasks: Datenpakete für gekoppelte Geräte

**Input**: `specs/054-datenpakete/` (spec.md, plan.md)

**Tests**: ja (Verfassung V).

## Phase 1: Kartenverteiler (US2)

- [x] T001 [US2] `core.py`: Art `app`, `NO_CARD_ARTS`, Matrix beim Anlegen aus (auch mit Vorlage); `cli.py` Hilfe
- [x] T002 [US2] `static/index.html`, `static/app.js`: Art „Weitere App (nur Datenpakete)“ in beiden Formularen, Name in der Tabelle, Hinweis beim Schlüssel
- [x] T003 [P] [US2] Tests `karten/tests/test_core.py`: Kopplung mit Art `app`, keine Karten, keine Fenster, Vorlage überträgt nichts

## Phase 2: pocket-server (US1, US3)

- [x] T004 [US1] `server/pakete.py`: Konfiguration, Pfadprüfung, ETag-Cache
- [x] T005 [US1] `server/main.py`: `GET|HEAD /geraet/v1/paket/{name}/{pfad}`, Präfix für den öffentlichen Eingang
- [x] T006 [P] [US1, US3] Tests `server/tests/test_pakete.py`: aus → 404, ETag/304, HEAD, Traversal und Symlinks, 401, 403, Kopplung von außen bis zum Abruf

## Phase 3: Host

- [x] T007 `host/lib/frontdoor.py`: `location ^~ /geraet/v1/paket/` hinter `POCKET_FRONTDOOR_GERAETE_PUBLIC=1`; Test in `host/tests/test_frontdoor_generator.py` (mit nginx `-t`)
- [x] T008 `host/setup-host.sh`: auskommentierte Vorlage `PDC_PAKETE` in neuen `server.env`; shellcheck

## Phase 4: Doku

- [x] T009 Vertrag `contracts/datenpakete.md`, `docs/anleitung-karten.md` Abschnitt 9
- [ ] T010 arc42 Kapitel 5 und 8, `CLAUDE.md`, `specs/README.md`, Devlog (Koordination)
