# Implementation Plan: Tilemap und Bitmap-Schrift als Dateien

**Branch**: `main` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/010-tilemap-und-schrift/spec.md`

## Summary

Tiles und Schrift werden Dateien im Playdate-Format unter `assets/`: `assets/tilemap/std-table-16-16.png` (16×16, 8 Spalten, Zelle n = DSL-Tile n, interne Tiles ab 9) mit `std.json`, und die Schriften `assets/fonts/pocket-8x16{,-bold}.fnt` mit `…-table-8-16.png`, erzeugt aus Terminus (OFL) durch `tools/tilemap/psf2fnt.py`. `tools/tilemap/build_std.py` schreibt die Tiles einmal aus den bisherigen ASCII-Bitmaps; danach ist die PNG die Quelle. `preview.py` und `check.py` helfen dem Nutzer beim Zeichnen. Der Server liefert die Dateien unter `/web/gfx/{tilemap|fonts}/{datei}` mit Sitzung, ETag und `no-cache`. `render.js` lädt sie beim Start und zeichnet Icons, Kästchen und allen Text aus den Bitmaps.

## Technical Context

**Language/Version**: Python 3.11 (Werkzeuge, Server), JavaScript ohne Build (Web-UI)

**Primary Dependencies**: nur Standardbibliothek (`zlib`, `struct`, `gzip`, `json`) für die Werkzeuge; Server: FastAPI wie bisher; Browser: Canvas, `fetch`, `createImageBitmap`

**Storage**: Dateien im Repo unter `assets/`; Server-Ordner über `PDC_ASSETS_DIR`

**Testing**: pytest `tools/tilemap/tests/` (PNG-Leser, psf2fnt mit synthetischen PSF1/PSF2, build_std, check, preview) und `server/tests/test_gfx.py` (Auslieferung, Zugang, ETag); CI `server.yml` (plus `check.py` gegen die echten Assets, `node --check`)

**Target Platform**: Browser (Web-UI), später Playdate (gleiche Dateien)

**Project Type**: Assets + Werkzeuge + Änderung an Web-Client und Server

**Performance Goals**: Laden der Assets < 10 kB gesamt, einmal beim Start; Zeichnen einer Karte ohne spürbare Verzögerung (Atlas + `drawImage`)

**Constraints**: 1 Bit; Layout unverändert (Zeile 18, Kopf 24, Fuß 20); nur Sitzungs-Nutzer; keine neuen Abhängigkeiten

**Scale/Scope**: 16 Tile-Zellen, je Schrift 120 Glyphen

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Nur Grafiken, Lizenztext, Werkzeuge; keine Instanzdaten. ✅ |
| II. Dünner Client | Grafik als Daten statt Code; neue Icons ohne Client-Update (nur Datei tauschen). ✅ |
| III. Robust | Fehlende/kaputte Assets → Meldung statt Absturz; unbekannte Zeichen → Ersatz-Glyph. ✅ |
| IV. Host | Keine Host-Änderung; Assets kommen mit dem Repo-Checkout. ✅ |
| V. Testbar | Synthetische PSF- und PNG-Dateien in Tests, kein Netz. ✅ |
| VI. Sparsam und sicher | Endpunkt nur mit Sitzung, feste Ordner und Namensmuster. ✅ |
| VII. Architektur aktuell | arc42 5, 8, 9 (ADR), 11, 12, 13 im Umsetzungs-Commit. ✅ |

Ergebnis nach dem Entwurf unverändert: keine Verstöße.

## Project Structure

### Documentation (this feature)

```text
specs/010-tilemap-und-schrift/
├── plan.md              # dieser Plan
├── research.md          # Entscheidungen
├── data-model.md        # Zellen, .fnt, std.json
├── quickstart.md        # Zeichnen, prüfen, ansehen
├── contracts/http.md    # GET /web/gfx/…
├── contracts/tools.md   # Aufrufe der Werkzeuge
└── tasks.md
```

### Source Code (repository root)

```text
assets/
├── README.md                     # Anleitung Pixel-Editor
├── tilemap/std-table-16-16.png, std.json
└── fonts/pocket-8x16{,-bold}.fnt, …-table-8-16.png, README.md, LICENSE-OFL.txt
tools/tilemap/
├── pngio.py                      # PNG lesen/schreiben, .fnt, Zellmaße
├── psf2fnt.py, build_std.py, preview.py, check.py
└── tests/
server/
├── main.py                       # /web/gfx/…, Cache-Kopfzeilen
├── web/render.js                 # Assets laden, Bitmap-Text und -Tiles
├── web/app.js                    # Render.load() beim Start
└── tests/test_gfx.py
.github/workflows/server.yml      # Pfade, Werkzeug-Tests, check.py
```

**Structure Decision**: `assets/` liegt auf oberster Ebene, weil Web, Playdate und spätere Clients dieselben Dateien nutzen; der Server findet sie relativ zum Repo.

## Ablauf

1. `pngio.py` → `psf2fnt.py` → Schriften erzeugen; `build_std.py` → Tiles erzeugen.
2. `check.py`, `preview.py`; Übersichten ins Scratchpad.
3. Server-Endpunkt und Middleware-Ausnahme für den Cache.
4. `render.js`: Lader, Atlas, `drawText`, `drawRich`, Icons/Kästchen aus Zellen; ASCII-Bitmaps entfernen; `app.js` wartet auf das Laden.
5. Tests, CI, Doku.

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
