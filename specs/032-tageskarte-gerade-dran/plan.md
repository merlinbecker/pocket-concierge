# Implementation Plan: Tageskarte fest 3 + 3 mit „Gerade dran“

**Branch**: `032-tageskarte-gerade-dran` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

Neues Feld `day.now` in der Karten-DSL, neuer Abschnitt GERADE DRAN in den Profilen picpak und R1, neue Tile-Zelle 23. Die Zeilenregel mit Schwerpunkt (Spec 026) wird durch fest 3 + 3 ersetzt. Server (`picpak.py`) und Web-Vorschau (`render.js`) ändern sich gemeinsam, weil der Paritätstest Pixelgleichheit verlangt.

## Technical Context

Python 3.11 (Pillow), JavaScript ohne Build, Tileset-Skript nur mit Standardbibliothek. Tests pytest und `node --test`. Keine neuen Abhängigkeiten.

## Constitution Check

- Dünner Client: neues Feld in der DSL, Playdate bekommt es über die Rückfall-`elements`, kein Client-Update. ✔
- Agent-Ausgaben validieren: zu lang/zu viele → gekürzt mit Hinweis, nie ein Absturz. ✔
- Generisch: Beispiele ohne persönliche Daten. ✔
- Architektur aktuell: arc42 8, 9, 12 im selben Commit. ✔
- Diagramme: keine neuen.

## Entscheidungen

1. **Geometrie.** Drei Köpfe + 8 Zeilen à 18 px = 198 px + Abstände; frei sind im picpak 183 px (y 81–264), im R1 174 px (y 88–262). Gewählt: Zeilenhöhe 16 px für die ganze Liste, aber nur wenn GERADE DRAN gezeigt wird (`ROW_TIGHT`). Die Schrift ist 8×16, Kästchen und Icons sind 16 px, sie stoßen dann aneinander, bleiben aber lesbar (Abstände in den Bitmaps). Verworfen: Fußzeile weglassen (der Hinweis „+n weitere“ ist bei fest 3 + 3 häufig); immer 16 px (die übliche Karte würde ohne Grund gedrängter); Kopfbereich verkleinern (Datumsblock, große Ziffern).
2. **Markierung des nächsten Termins** in gedrängten Zeilen ab y statt y − 1, sonst überschreibt sie die unterste Zeile des Abschnitts-Icons.
3. **Zeilenregel** `day_rows(a, b)` = (min(a, 3), min(b, 3)) in allen Profilen; Profilfelder `rows`, `max`, `focus` entfallen, neu `now` (Zahl der GERADE-DRAN-Zeilen: picpak 2, R1 1, Playdate 0).
4. **`focus`** wird in `cards.py` stillschweigend verworfen (nicht mehr in `day`), damit alte Karten des Concierge keinen Hinweis erzeugen.
5. **Speicherung** `day.now = [{"s": …}]` wie die anderen Listen; nur in `day`, nur wenn nicht leer.
6. **Icon** Sprechblase mit drei Punkten (16×16, 1 Bit, Umriss mit runden Ecken wie Uhr und Häkchen, Zellen 2 und 4); Bitmap im Skript, Zelle 23 war leer. Das Skript prüft weiter, dass bemalte Zellen gleich bleiben.

## Betroffene Dateien

`server/cards.py`, `server/picpak.py`, `server/web/render.js`, `tools/tilemap/day_tiles.py`, `assets/tilemap/std-table-16-16.png`, `assets/tilemap/std.json`, `assets/README.md`, Tests `server/tests/test_picpak.py`, `server/tests/test_day_card.py`, `server/web/test/render.test.js`, ggf. `clients/r1/test/`, Fixtures `server/tests/fixtures/picpak/`, `docs/karten-dsl.md`, `host/templates/concierge/CLAUDE.md`, `docs/arc42/08`, `09`, `12`, `specs/026-picpak-acht-zeilen/spec.md`, Devlog.
