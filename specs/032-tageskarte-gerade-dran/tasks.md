# Tasks: Tageskarte fest 3 + 3 mit „Gerade dran“

**Input**: `specs/032-tageskarte-gerade-dran/` (spec.md, plan.md)

**Tests**: ja (Verfassung): pytest, node-Paritätstest.

## Phase 1: Tileset

- [x] T001 `tools/tilemap/day_tiles.py`: Zelle 23 (Sprechblase), `std.json`, PNG neu; bestehende Zellen bitgleich prüfen
- [x] T002 [P] `assets/README.md`, Tile-Tabelle in `docs/karten-dsl.md`

## Phase 2: Server (US1, US2)

- [x] T003 [US1] `server/cards.py`: `day.now` prüfen, `focus` ohne Wirkung, Rückfall-`elements` mit „Gerade dran: …“
- [x] T004 [US1] `server/picpak.py`: fest 3 + 3, Abschnitt GERADE DRAN, gedrängte Zeilen mit `now`
- [x] T005 [P] `server/tests/test_picpak.py`, `server/tests/test_day_card.py`

## Phase 3: Web-Vorschau und R1 (US1, US2)

- [x] T006 [US1] `server/web/render.js`: Profile mit `now`, `dayRows` fest, picpak und R1 mit GERADE DRAN
- [x] T007 [P] `server/web/test/render.test.js`, `clients/r1/test`; Referenzbilder neu, neue Fixture `heute-gerade`, Parität

## Phase 4: Doku

- [x] T008 `docs/karten-dsl.md` (1.7), Vorlage der Concierge-Rolle, arc42 8, 9 (ADR 69), 12, Hinweis in Spec 026, Devlog
