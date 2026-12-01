# Tasks: PicPak-Tageskarte mit 8 Listenzeilen und Schwerpunkt

**Input**: `specs/026-picpak-acht-zeilen/` (spec.md, plan.md)

**Tests**: ja (Verfassung): pytest, node-Paritätstest.

## Phase 1: Server (US1, US2)

- [x] T001 [US1] `server/cards.py`: `day.focus` prüfen und normalisieren, `MAX_DAY_KEEP` 7
- [x] T002 [US1] `server/picpak.py`: `ROWS` 8, `ROWS_MAX` 7, `day_rows(a, b, focus)`, `SEC1` 81, `GAP` 2
- [x] T003 [P] `server/tests/test_picpak.py`, `server/tests/test_day_card.py`: Regel, Schwerpunkt, Geometrie, Validierung

## Phase 2: Web-Vorschau (US1)

- [x] T004 [US1] `server/web/render.js`: Profil picpak `rows: 8, max: 7`, `dayRows` mit Schwerpunkt, Maße wie Server
- [x] T005 [P] `server/web/test/render.test.js`: Regel; Referenzbilder neu erzeugen, neue Fixture `heute-fokus`, Parität

## Phase 3: Doku

- [x] T006 `docs/karten-dsl.md` (1.6), Vorlage der Concierge-Rolle, arc42 8, 9, 11, Devlog
