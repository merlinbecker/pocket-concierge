# Tasks: Tageskarte als Vorschau auf /karten/

**Input**: `specs/043-tageskarte-vorschau/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): pytest mit Testordner, node ohne Browser.

## Phase 1: Server (US1, US3)

- [x] T001 [US1] `karten/pocket_karten/vorschau.py`: `today_version` (heute-T des Rahmentags, sonst jüngste `heute`, nur lesen) und `day_preview` (Raster je Profil, Variante, Bildpfad, Zeichen)
- [x] T002 [US1] `app.py`: `GET /karten/api/tageskarte` mit `who()`; `tageskarte.js` in `UI_FILES`
- [x] T003 [P] [US1, US3] `karten/tests/test_tageskarte.py`: Zugang (ohne Zone 404, Tailnet, außen, mit H1), leer, je Profil (Größe, `len(t)`, Variante, PNG-Palette und Größe), Rasterdaten gleich `render`, Rückfall auf ältere Karte, heute-T vor jüngerer anderer Karte, keine Seiteneffekte (keine neue Fassung, kein Auftrag)

## Phase 2: Seite (US1, US2)

- [x] T004 [US2] `static/tageskarte.js`: `scaleFor`, `cellAt`, `describe` (rein), Darstellung mit Gitter, Markierung und Angaben
- [x] T005 [US1] `index.html` (Abschnitt zuoberst, Schalter „Raster“), `style.css` (pixelated, Gitter), `app.js` (mit der Übersicht laden)
- [x] T006 [P] [US2] `karten/tests/js/tageskarte.test.js`; CI-Schritt in `.github/workflows/karten.yml`

## Phase 3: Doku

- [x] T007 `contracts/ui-api.md` (Spec 023), `docs/anleitung-karten.md`, arc42 Kapitel 5 und 8, `CLAUDE.md`, `specs/README.md`
- [x] T008 Devlog 2026-12-02 ergänzen
