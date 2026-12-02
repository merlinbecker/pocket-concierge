# Tasks: Nur noch die Tageskarte

**Input**: `specs/041-nur-heute/` (spec.md, plan.md)

**Tests**: ja (Verfassung): pytest je Bereich getrennt, JS mit Node.

## Phase 1: Karte und Renderer (US1, US3)

- [x] T001 [US3] `server/cards.py`: nur `day`, `day-summary` als `day`+`abend` mit Hinweis, `done`/`postponed` in `day`, `is_closing`, `phase_at(force)`, Rückfall-Elemente im Abschluss
- [x] T002 [US1] `server/picpak.py`: Abschluss-Ansicht (Termin, Erledigt, Verschoben, Gerade dran)
- [x] T003 [US1] `server/web/render.js`: Spiegel in `ppLayout`, Abschluss in `drawLayout` (Web 400×240 und R1); `server/web/app.js` Kommentar
- [x] T004 [P] [US1] Fixtures `abend.json`, `abend-gerade.json`, PNGs neu; Tests in `server/tests` und `server/web/test`

## Phase 2: Kartenverteiler (US2)

- [x] T005 [US2] `typen.py`: `MATRIX_TYPES`, `RETIRED_TYPES`, Migration `nur_heute`
- [x] T006 [US2] `core.py`: `is_on`, `derive_type`, Altlieferungen, `PICPAK_*`, `_requests` Regel `abschluss`, `_rule_start`
- [x] T007 [US2] `config.py` (Standard und Altwert), `picpak_adapter.py` (Auswahl, Phase erzwingen), `server/framepush.py`
- [x] T008 [US2] Seite `/karten/` und CLI: nur `heute`
- [x] T009 [P] [US2] Tests in `karten/tests` und `server/tests` anpassen und ergänzen

## Phase 3: Doku

- [x] T010 DSL 1.9, Vorlage des Concierge, Anleitungen, `CLAUDE.md`
- [x] T011 arc42 5, 6, 8, 9 (ADR 77), 14; Devlog 2026-12-01
