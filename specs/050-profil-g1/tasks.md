# Tasks: Geräteprofil Even Realities G1

**Input**: `specs/050-profil-g1/` (spec.md, plan.md)

**Tests**: ja (Verfassung V).

## Phase 1: Renderer (US1, US2)

- [x] T001 [US1] `grid.py`: Profil `g1-576x136`, Alias `g1`
- [x] T002 [US1] `day.py`: `day_height`, `week_day`/`week_row` (R1 unverändert), `compact_head`, `compact_now`, `compact_day` (Tageskarte und Abschluss), `event_row` mit `mark = "time"`
- [x] T003 [US1] `__init__.py`: Basis in der Höhe aus `day_height`; `image.py`, `__main__.py`: `full`, `--full`
- [x] T004 [P] [US1, US2] Golden-Dateien (`python -m tileraster --update-golden`), Tests für Profil, Seitenaufbau, Überlauf, Abschluss, Fenster, PNG; allgemeine Tests für das kompakte Layout angepasst

## Phase 2: Kartenverteiler (US3)

- [x] T005 [US3] `core.py`: Art `g1`
- [x] T006 [US3] `vorschau.py`, `app.py`: G1 in der Vorschau mit beiden Seiten (`ganz=1`)
- [x] T007 [US3] `static/index.html`, `static/app.js`: Art „Even G1“
- [x] T008 [P] [US3] Tests: Kopplung, Inbox mit `tiles-1` (`r.w = 72`), Vorschau-Bild, Tageskarte je Profil

## Phase 3: Doku

- [x] T009 Vertrag `tile-raster.md` § 4 (Profil, Blättern, Polarität), `docs/anleitung-karten.md` Abschnitt 8 mit Gegenstück der App
- [ ] T010 arc42 Kapitel 8, `CLAUDE.md`, `specs/README.md`, Devlog (Koordination)
