# Tasks: Kartendarstellung – bildschirmfüllend, dezenter Rahmen, Aktionen statt Knöpfen

**Input**: `specs/012-kartendarstellung/` (spec.md, plan.md, research.md, quickstart.md)

**Tests**: ja, `node --test server/web/test/render.test.js` (Canvas-Nachbildung) und `pytest -q server/tests` (Verfassung V).

## Phase 1: Renderer (US3, US4, US1)

- [ ] T001 [US3] `server/web/render.js`: `choices` nicht mehr im Inhalt zeichnen; Aktionen berechnen (Abhaken/Wieder offen für den fokussierten Punkt, dann `choices`); Fußzeile mit Hinweis „A Aktionen“ rechts
- [ ] T002 [US3] `server/web/render.js`: Overlay bei `view.actions` (Kasten, Rand, Schatten, Titel, invertierter Fokus, gekürzte Zeilen), Fußzeile „↑↓ wählen · A ok · B zurück“, Treffer nur für Einträge; Rückgabe `actions`
- [ ] T003 [US1] `server/web/render.js`: `fitScale(w, h, dpr)` mit 15-%-Regel (plan.md, Entscheidung 2)
- [ ] T004 [P] [US1] `server/web/test/render.test.js`: Canvas-Nachbildung, Tests für Inhalt ohne Knöpfe, Aktionen mit und ohne Checkliste, Overlay-Treffer innerhalb der Karte, Fußzeile, `fitScale`

## Phase 2: Web-UI (US1, US2, US3, US4)

- [ ] T005 [US1] `server/web/index.html`: Kopfzeile entfernen, Leiste (Steuerkreuz, Aktionen, B, Sprechen, Text, ⌨, ☰), Menü-Panel (Status, Profil, Abmelden, letzte Karten, Tastenhilfe)
- [ ] T006 [US1] [US2] `server/web/style.css`: Hoch- und Querformat, Leistenbreite per `clamp`, kompakte Leiste per Container Query, Panel, Texteingabe als Leiste, dezenter Rahmen hell/dunkel
- [ ] T007 [US3] [US4] `server/web/app.js`: Overlay-Zustand, A/Enter/B/Escape/Rücktaste, ↑↓ im Overlay, Klick und Touch, Aktionen-Knopf an/aus, Overlay schließt bei Blättern und neuer Karte
- [ ] T008 [US1] `server/web/app.js`: `fitScreen` mit `Render.fitScale`, Ring statt Rand berücksichtigen; Menü und Texteingabe ein-/ausblenden
- [ ] T009 `.github/workflows/server.yml`: Schritt „Renderer-Tests“

## Phase 3: Doku (Verfassung VII)

- [ ] T010 `docs/karten-dsl.md`: Version 1.2, Abschnitt „Darstellung und Bedienung“ (Aktionen, Abhaken, Web- und Playdate-Tasten)
- [ ] T011 arc42: Kapitel 5, 6, 8, 9 (ADR 34), 12, 13
- [ ] T012 Nachträge in `specs/006-kartenlogik/spec.md` (Clarifications, offener Punkt Playdate) und `specs/007-web-poc/spec.md` (FR-031, FR-032)
- [ ] T013 `docs/devlog/2026-11-29.md` ergänzen, `docs/backlog/README.md` (Spec 012)

## Phase 4: Abschluss

- [ ] T014 Tests (`node --test`, `node --check`, `pytest`), grep auf persönliche Daten, Commit, Push, CI prüfen

## Abhängigkeiten

T001–T003 vor T004 und T007; T005 vor T006 und T008; Doku (T010–T013) nach der Umsetzung im selben Commit.
