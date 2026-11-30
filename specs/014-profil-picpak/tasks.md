# Tasks: Kartenprofil „picpak-400x300“

**Input**: `specs/014-profil-picpak/` (spec.md, plan.md, research.md, contracts/render.md, quickstart.md)

**Tests**: ja, `pytest -q server/tests`, `node --test server/web/test/render.test.js` (Verfassung V).

## Phase 1: Server-Prüfung (US1)

- [ ] T001 [US1] `server/cards.py`: je Liste bis zu 6 Einträge behalten, Rückfall-`elements` mit 3 und Rest in „+n weitere“
- [ ] T002 [P] [US1] `server/tests/test_day_card.py` an die neue Grenze anpassen

## Phase 2: Web-Renderer (US2, US3)

- [ ] T003 [US2] `server/web/render.js`: Profile, Zeilenregel, reine Darstellung, `Render.size`, `fitScale` je Profil
- [ ] T004 [US2] `server/web/app.js`, `index.html`: `?profile=picpak`

## Phase 3: Server-Renderer (US1, US3)

- [ ] T005 [US1] `server/picpak.py`: Nachbau des Profils, PNG Modus `1`, CLI mit `--update-fixtures`
- [ ] T006 [US1] `server/requirements.txt`: `pillow>=11.0`
- [ ] T007 [US1] `server/main.py`: `GET /internal/render/picpak[-400x300]`, lokal, Token, 404/503
- [ ] T008 [US1] Referenzkarten `server/tests/fixtures/picpak/` (heute, abend, elemente) erzeugen

## Phase 4: Tests und Parität (US1, US2)

- [ ] T009 [P] `server/tests/test_picpak.py`: Größe, Modus, Farben, keine Fußzeile „A Aktionen“, Zeilenregel, Referenzbilder, CLI, Endpunkt (Token, lokal, 404)
- [ ] T010 [P] `server/web/test/render.test.js`: Canvas-Nachbildung mit Pixeln, PNG-Leser, Parität mit den Referenzbildern, Profil ohne Aktionen

## Phase 5: Doku (Verfassung VII)

- [ ] T011 `docs/karten-dsl.md` 1.4 (Profile, Grenzen, Regel für 60 px)
- [ ] T012 arc42: Kapitel 5, 6, 7, 8, 9 (ADR 36), 11, 12, 13; Spec 005: Upload als offener Punkt
- [ ] T013 `host/templates/concierge/CLAUDE.md`, `docs/devlog/2026-11-30.md`, `docs/backlog/README.md`

## Phase 6: Abschluss

- [ ] T014 Tests, grep auf verbotene Begriffe, Commits, Push, CI prüfen

## Abhängigkeiten

T001 vor T003 und T005 (Datenform); T003 und T005 vor T008; T008 vor T009 und T010.
