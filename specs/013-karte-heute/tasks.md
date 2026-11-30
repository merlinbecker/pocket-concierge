# Tasks: Karte „Heute“ als festes Layout (Karten-DSL 1.3)

**Input**: `specs/013-karte-heute/` (spec.md, plan.md, quickstart.md)

**Tests**: ja, `pytest -q server/tests` und `pytest -q tools/tilemap/tests` (getrennt), `python3 tools/tilemap/check.py`, `node --test server/web/test/render.test.js` (Verfassung V).

## Phase 1: Tileset (US5)

- [x] T001 [US5] `tools/tilemap/day_tiles.py`: Tagesphasen, Schraffur, Schrägkante, Ziffern 0–9 (fett ×3) als Zellen 14–22 und Meta-Tiles; PNG 8×12 und `std.json` mit `meta`; Schutz gegen Überschreiben
- [x] T002 [P] [US5] `tools/tilemap/check.py`: Meta-Tiles in `std.json` prüfen
- [x] T003 [US5] `tools/tilemap/tests/test_day_tiles.py`; Werkzeug laufen lassen, `assets/tilemap/` aktualisieren

## Phase 2: Server (US1, US3, US4)

- [x] T004 [US1] `server/cards.py`: `layout`, Normalisierung `day`, Kalender, Standardwerte, Rückfall-Elemente, unbekanntes Layout entfernen
- [x] T005 [US2] `server/main.py`: `echo_agent` hakt `day.todos` mit ab
- [x] T006 [P] [US1] [US3] [US4] `server/tests/test_day_card.py`: Tests für Grenzen, Kürzungen, `more`, Datum, Phase, Rückfall, kaputte Eingaben; Interaktion mit Echo

## Phase 3: Renderer (US1, US2, US3)

- [x] T007 [US1] [US3] `server/web/render.js`: festes Layout `day` und `day-summary` (Datumsblock, Woche, Stempel, Phase, Thema, Schraffur, Termine, To-dos bzw. Erledigt/Verschoben, Fußzeile)
- [x] T008 [US2] `server/web/render.js`: To-dos als Fokusziele, Rahmen statt Invertieren, vorgemerkt, Treffer, Aktionen
- [x] T009 [P] `server/web/test/render.test.js`: Layout-Tests (Ziffern-Tiles, Treffer in der Karte, Aktionen, ohne `cal`), Zellnummern gegen `std.json`

## Phase 4: Doku (Verfassung VII)

- [x] T010 `docs/karten-dsl.md` 1.3 (Layout-Karten, Beispiele, Tileset-Tabelle), `assets/README.md`
- [x] T011 `host/templates/concierge/CLAUDE.md`: Abschnitt „Karten für Geräte“ (Tageskarte und Ergebniskarte)
- [x] T012 arc42: Kapitel 5, 6, 8, 9 (ADR 35), 12, 13
- [x] T013 `docs/devlog/2026-11-30.md`, `docs/devlog/README.md`, `docs/backlog/README.md`

## Phase 5: Abschluss

- [x] T014 Tests, grep auf persönliche Daten und verbotene Begriffe, Commits, Push, CI prüfen

## Abhängigkeiten

T001 vor T003 und T007 (Zellnummern); T004 vor T006 und T007 (Form von `day.cal`); Doku nach der Umsetzung im selben Commit wie der Code bzw. direkt danach.
