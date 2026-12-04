# Tasks: Web zeigt beim Öffnen nur die Tageskarte

**Tests**: ja (Verfassung V).

## Phase 1: Web-UI (US1, US2)

- [x] T001 [US1] `app.js`: Laden und Formatwechsel nur mit Tageskarte, `localStorage` nur Tageskarte
- [x] T002 [US2] `app.js`: Kennungen der Sitzung, Zuordnung über `job` und `eingang-<id>`, Zurückhalten bis zur Zuordnung
- [x] T003 Tests `server/web/test/app.test.js`: Laden zeigt nur die Tageskarte, Fenster einer eigenen Eingabe erscheint, Rückstau nicht

## Phase 2: Server (US2, US3)

- [x] T004 [US2] `karten/pocket_karten/core.py`: Quittung ohne Zielgerät nur an Bestandsgeräte; Test `karten/tests/test_nur_tageskarte.py`
- [x] T005 [US2] `server/main.py`: Herkunft je Auftrag, Filter im Bestandsweg; Test `server/tests/test_web_nur_tageskarte.py`
- [x] T006 [US3] Test: `close` aus der Web-UI über pocket-server schließt das Fenster im Kartenverteiler

## Phase 3: Doku

- [ ] T007 arc42 Kapitel 6, 8, `CLAUDE.md`, `specs/README.md`, Devlog 2026-12-04 (Koordinator)
