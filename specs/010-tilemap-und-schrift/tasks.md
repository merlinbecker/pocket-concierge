# Tasks: Tilemap und Bitmap-Schrift als Dateien

**Input**: `specs/010-tilemap-und-schrift/` (plan.md, spec.md, research.md, data-model.md, contracts/http.md, contracts/tools.md, quickstart.md)

**Tests**: ja, pytest unter `tools/tilemap/tests/` und `server/tests/test_gfx.py` (Verfassung V).

## Phase 1: Grundlagen

- [ ] T001 `tools/tilemap/pngio.py`: PNG lesen (Farbtypen 0/2/3/4/6, Bittiefen 1–16, Filter 0–4, `tRNS`, Interlace → Fehler), 1-Bit-PNG mit Transparenz und RGB-PNG schreiben, Bildtabelle (Zellen, Maske), `.fnt` lesen/schreiben, Zellgröße aus Dateinamen (research.md 3, 8; data-model.md)
- [ ] T002 [P] `tools/tilemap/tests/test_pngio.py`: Rundreise 1 Bit, Lesen von 8-Bit-Grau, RGB, RGBA, Palette, alle Filter, Interlace abgelehnt, `.fnt`-Parser (space, U+xxxx, tracking, Kommentare, Kerning)

## Phase 2: User Story 1 – Dateien anlegen (P1)

- [ ] T003 [US1] `tools/tilemap/psf2fnt.py`: PSF1/PSF2 mit Unicode-Tabelle, gzip, eingebaute Glyphe ✓, Zeichenliste, `.fnt` + Tabelle (contracts/tools.md)
- [ ] T004 [P] [US1] `tools/tilemap/tests/test_psf2fnt.py`: synthetische PSF1- und PSF2-Datei, Zuordnung über die Unicode-Tabelle, fehlende Zeichen, ✓
- [ ] T005 [US1] Schriften erzeugen: `assets/fonts/pocket-8x16{,-bold}.fnt` und `…-table-8-16.png` aus `Uni2-Terminus16` bzw. `Uni2-TerminusBold16`; `assets/fonts/LICENSE-OFL.txt`, `assets/fonts/README.md` (research.md 4)
- [ ] T006 [US1] `tools/tilemap/build_std.py` mit den ASCII-Bitmaps aus `server/web/render.js`; `assets/tilemap/std-table-16-16.png` und `std.json` erzeugen (data-model.md)
- [ ] T007 [P] [US1] `tools/tilemap/tests/test_build_std.py`: pixelgleich zu den Bitmaps (Rahmen + Motiv, Kästchen), `--force`-Schutz, `std.json` passt

## Phase 3: User Story 1 – Web-Renderer und Server (P1)

- [ ] T008 [US1] `server/main.py`: `GET /web/gfx/{folder}/{file}` mit Sitzung, Namensmuster, `PDC_ASSETS_DIR`, ETag/304; Middleware lässt dort `private, no-cache` (contracts/http.md)
- [ ] T009 [P] [US1] `server/tests/test_gfx.py`: ohne Sitzung 401 (Tailnet, öffentlich), mit Sitzung 200 und Content-Type, 304, ungültige Namen/Ordner/Pfad-Ausbruch 404, fremder Login 403, `PDC_ASSETS_DIR`
- [ ] T010 [US1] `server/web/render.js`: `load()` (fetch, `createImageBitmap`, Maske, Atlas je Farbe), `drawText`/`measure`, `drawRich` mit fett/kursiv/durchgestrichen, Ersatz-Glyph, Icons/Kästchen aus Zellen, Ladefenster; ASCII-Bitmaps und `fillText` für Karten entfernen (research.md 7)
- [ ] T011 [US1] `server/web/app.js`: `Render.load()` beim Start, danach neu zeichnen

## Phase 4: User Story 2 – Werkzeuge zum Zeichnen (P1)

- [ ] T012 [US2] `tools/tilemap/check.py` (contracts/tools.md)
- [ ] T013 [US2] `tools/tilemap/preview.py` (contracts/tools.md)
- [ ] T014 [P] [US2] `tools/tilemap/tests/test_check.py` und `test_preview.py`: gute Dateien, Graustufen, falsche Größe, zu wenig Zellen, Interlace, echte Assets bestehen
- [ ] T015 [US2] `assets/README.md`: Bearbeiten im Pixel-Editor (Aseprite, Piskel, Pixaki), Raster, Zellgrößen, Farben, Dateinamen, Prüfen, Übersicht
- [ ] T016 [US2] Übersichten (4×) ins Scratchpad der koordinierenden Rolle

## Phase 5: User Story 3 – Playdate-Kompatibilität (P2)

- [ ] T017 [US3] Dateinamen, 1-basierte Zellen und `.fnt`-Syntax gegen research.md 1–2 prüfen (Test in `test_pngio.py`/`test_check.py`), Risiko in arc42 Kap. 11

## Phase 6: CI und Doku

- [ ] T018 `.github/workflows/server.yml`: Pfade `assets/**`, `tools/tilemap/**`; Schritte Werkzeug-Tests und `check.py`
- [ ] T019 `docs/karten-dsl.md` (Tileset als Datei, Schrift, Zeilenmaße, kursiv = unterstrichen); `specs/006-kartenlogik/spec.md` (Clarification erledigt); `specs/007-web-poc/spec.md` FR-032 Verweis
- [ ] T020 arc42 5, 8, 9 (ADR), 11, 12, 13; `docs/devlog/2026-11-28.md`; `docs/backlog/README.md`; Spec-Status

## Abhängigkeiten

T001 → T003, T006, T012, T013; T005, T006 → T010, T014, T016; T008 → T009; T010 → T011. Doku (T019, T020) im Umsetzungs-Commit.
