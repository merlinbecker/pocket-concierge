# Tasks: PicPak mit eigenem Layout, Innenabstand und vier Farben

**Input**: `specs/021-picpak-farbe/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): pytest, node-Paritätstest.

## Phase 1: Server-Renderer (US1, US2)

- [x] T001 [US1] [US2] `server/picpak.py`: Palette, Themes, Canvas im Modus P mit Textprotokoll, eigenes Layout mit Rand 16 px, Zeilenregel 7, `--theme`, Fixtures je Theme
- [x] T002 [US2] `server/main.py`: Parameter `theme`, Standard aus `PDC_PICPAK_THEME`
- [x] T003 [P] `server/tests/test_picpak.py`: Palette 4, Rand weiß, Textkombinationen, Theme-Tabelle, Zeilenregel, Layout in 368×268, Endpunkt mit `theme`

## Phase 2: Web (US3)

- [x] T004 [US3] `server/web/render.js`: `drawPicpak` mit denselben Maßen und Themes, Quantisierung; `server/web/app.js`: `?theme=`
- [x] T005 [P] `server/web/test/render.test.js`: PNG-Dekoder Farbtyp 3, Raster-Canvas mit Farben, Parität je Theme, Zeilenregel

## Phase 3: Doku und Vorschau

- [x] T006 `docs/karten-dsl.md`, arc42 8, 9 (ADR 54), 11, Devlog, Spec 014 Verweis
- [x] T007 Vorschau beider Themes in der Entwurfsseite des Concierge (außerhalb des Repos)
