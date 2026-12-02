# Implementation Plan: Tageskarte als Vorschau auf /karten/

**Branch**: `043-tageskarte-vorschau` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## Summary

Ein lesender Endpunkt im Web-Teil des Kartenverteilers liefert die aktuelle Tageskarte als Tile-Raster je Profil (JSON), die Bilder kommen aus dem vorhandenen Vorschau-Endpunkt. Die Seite `/karten/` zeigt sie oben, mit Gitter und Angaben zur Zelle.

## Technical Context

Python 3.11, FastAPI, SQLite (nur lesen), `server/tileraster/` (Spec 042, unverändert), Pillow nur im vorhandenen Vorschau-Endpunkt. JavaScript ohne Build und ohne Bibliotheken. Tests: `pytest -q karten/tests`, `node --test karten/tests/js/*.test.js`.

## Constitution Check

- I Generisch: keine Namen oder Hosts; Testdaten fiktiv. ✔
- II Dünner Client: Der Browser zeichnet nichts aus der Karte, er zeigt Bilder des Servers und legt nur ein Gitter darüber. ✔
- III Robust: `render` wirft nie; ohne Karte ein Hinweis, ohne Pillow bleibt das Raster (Bild 503 wie bisher). ✔
- IV Host: kein neuer Dienst, keine neue Variable, keine Änderung an Frontdoor oder `host/`. `pocket-update` spielt die neue Seite mit dem Code ein. ✔
- V Testbar: Endpunkt-Tests mit Testordner und Attrappen (conftest-Isolation, `livesperre`), Rechenfunktionen der Seite als reines Modul in node. ✔
- VI Sparsam: Rendern nur beim Abruf, Bilder nur bei geänderter Fassung neu laden. ✔
- VII/VIII: arc42 5 (Web-API) und 8 (Tile-Raster: Vorschau), Diagramme keine nötig. ✔

## Entscheidungen

1. **Modul `karten/pocket_karten/vorschau.py`** mit `today_version(v)` (Auswahl nach Spec, nur `SELECT`) und `day_preview(v)` (Antwort von FR-001). Bewusst nicht in `core.py`, damit der Verteiler schlank bleibt und parallele Arbeit an `core.py`, `aufbewahrung.py` und `server/tileraster/day.py` nicht kollidiert.
2. **Endpunkt** `GET /karten/api/tageskarte` in `app.py` neben `vorschau`, Zugang über `who()` (wie alle lesenden Endpunkte).
3. **Profile** in fester Reihenfolge `playdate-400x240`, `r1-240x282`, `picpak-400x300` mit Titeln „Playdate und Web“, „Rabbit R1“, „PicPak“. Variante je Profil aus `variant_for(profil)`.
4. **Zeichen je Zelle**: aus `Tilemap.char_of` (Zeichen, fett) und `Tilemap.name_of` (Glyph-Name), nur für Zellnummern, die im Raster vorkommen.
5. **Seite**: neues Skript `static/tageskarte.js` (UMD wie `r1qr.js`) mit reinen Funktionen `scaleFor`, `cellAt`, `describe` und der Darstellung; Gitter als Ebene mit `repeating-linear-gradient` in Zellgröße × Faktor über dem Bereich des Rasters (Versatz × Faktor). Markierte Zelle als Rahmen. Angaben in einer Zeile unter dem Bild (`aria-live`).
6. **Faktor**: gemeinsam für alle Bilder, `floor(Breite des Abschnitts / 400)`, begrenzt auf 1–3; bei Größenänderung neu.

## Dateien

| Datei | Änderung |
| --- | --- |
| `karten/pocket_karten/vorschau.py` | neu |
| `karten/pocket_karten/app.py` | Endpunkt, `tageskarte.js` in `UI_FILES` |
| `karten/pocket_karten/static/index.html`, `style.css`, `tageskarte.js`, `app.js` | Abschnitt, Gitter, Laden mit der Übersicht |
| `karten/tests/test_tageskarte.py`, `karten/tests/js/tageskarte.test.js` | neu |
| `.github/workflows/karten.yml` | node-Test ergänzen |
| `specs/023-kartenverteiler/contracts/ui-api.md`, `docs/anleitung-karten.md`, arc42 5 und 8, `CLAUDE.md`, `specs/README.md`, Devlog | Doku |

## Nachtrag 02.12.: Tileset

1. **Server** in `vorschau.py` (nicht `core.py`): `tileset_info()` (Metadaten und Namen aus `Tilemap`, Varianten aus `variant_for`) und `tileset_png(variant, style)` mit `functools.lru_cache(32)`, Schlüssel inklusive Pfad der Tilemap. Das Bild entsteht mit `to_png` aus einem `Raster` mit einem eigenen `Profile` in Tabellengröße (Bildschirm = `columns·cw × rows·ch`, Versatz 0), Tile-IDs `n | s << 12`. Keine Änderung an `server/tileraster/`.
2. **Routen** in `app.py`: `GET /karten/api/tileset` und `GET /karten/api/tileset/bild`, je `who()`, sonst nichts (parallele Arbeit an `app.py`).
3. **Seite**: `tageskarte.js` bekommt `tilesetRaster(cols, rows, style)` und `hansTile(cell)` (rein) und `mountTileset(doc, box, controls)`, das `scaleFor`, `cellAt` und `describe` nutzt. `describe` nennt zusätzlich die Schrift, wenn sie nicht normal oder fett ist. Gitter und Markierung mit denselben Klassen wie die Tageskarte (`tk-gitter`, `tk-zelle`).
4. **Größe**: Faktor `max(2, scaleFor(Breite))`; der Kasten `.ts-kasten` scrollt in beide Richtungen (höchstens 70 % der Fensterhöhe), die Angabe steht unter dem Kasten.

| Datei | Änderung |
| --- | --- |
| `karten/pocket_karten/vorschau.py` | `tileset_info`, `tileset_png` |
| `karten/pocket_karten/app.py` | zwei Routen |
| `static/index.html`, `style.css`, `tageskarte.js`, `app.js` | Abschnitt „Tileset“ |
| `karten/tests/test_tileset.py`, `karten/tests/js/tageskarte.test.js` | Tests |
| `contracts/ui-api.md` (023), `docs/anleitung-karten.md`, arc42 5 und 8, Devlog | Doku |
