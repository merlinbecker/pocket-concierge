# Tasks: Kartenprofil „picpak-400x300“

**Input**: `specs/014-profil-picpak/` (spec.md, plan.md, research.md, contracts/render.md, quickstart.md)

**Tests**: ja, `pytest -q server/tests`, `node --test server/web/test/render.test.js` (Verfassung V).

## Phase 1: Server-Prüfung (US1)

- [x] T001 [US1] `server/cards.py`: je Liste bis zu 6 Einträge behalten, Rückfall-`elements` mit 3 und Rest in „+n weitere“
- [x] T002 [P] [US1] `server/tests/test_day_card.py` an die neue Grenze anpassen

## Phase 2: Web-Renderer (US2, US3)

- [x] T003 [US2] `server/web/render.js`: Profile, Zeilenregel, reine Darstellung, `Render.size`, `fitScale` je Profil
- [x] T004 [US2] `server/web/app.js`, `index.html`: `?profile=picpak`

## Phase 3: Server-Renderer (US1, US3)

- [x] T005 [US1] `server/picpak.py`: Nachbau des Profils, PNG Modus `1`, CLI mit `--update-fixtures`
- [x] T006 [US1] `server/requirements.txt`: `pillow>=11.0`
- [x] T007 [US1] `server/main.py`: `GET /internal/render/picpak[-400x300]`, lokal, Token, 404/503
- [x] T008 [US1] Referenzkarten `server/tests/fixtures/picpak/` (heute, abend, elemente) erzeugen

## Phase 4: Tests und Parität (US1, US2)

- [x] T009 [P] `server/tests/test_picpak.py`: Größe, Modus, Farben, keine Fußzeile „A Aktionen“, Zeilenregel, Referenzbilder, CLI, Endpunkt (Token, lokal, 404)
- [x] T010 [P] `server/web/test/render.test.js`: Canvas-Nachbildung mit Pixeln, PNG-Leser, Parität mit den Referenzbildern, Profil ohne Aktionen

## Phase 5: Doku (Verfassung VII)

- [x] T011 `docs/karten-dsl.md` 1.4 (Profile, Grenzen, Regel für 60 px)
- [x] T012 arc42: Kapitel 5, 6, 7, 8, 9 (ADR 36), 11, 12, 13 (Upload über den Broker als offener Punkt; Spec 005 bleibt unberührt, weil sie parallel auf einem eigenen Branch bearbeitet wird)
- [x] T013 `host/templates/concierge/CLAUDE.md`, `docs/devlog/2026-11-30.md`, `docs/backlog/README.md`

## Phase 6: Abschluss

- [x] T014 Tests, grep auf verbotene Begriffe, Commits, Push, CI prüfen

## Abhängigkeiten

T001 vor T003 und T005 (Datenform); T003 und T005 vor T008; T008 vor T009 und T010.
