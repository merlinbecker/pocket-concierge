# Implementation Plan: PicPak-Tageskarte mit 8 Listenzeilen und Schwerpunkt

**Branch**: `026-picpak-acht-zeilen` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

Zeilenregel `day_rows`/`dayRows` bekommt einen Schwerpunkt-Parameter und 8 Zeilen; zwei Layoutmaße rücken um zusammen 3 px zusammen; `cards.py` prüft `day.focus`. Änderungen an beiden Zeichenwegen (Server und Web-Vorschau), weil der Paritätstest Pixelgleichheit verlangt.

## Technical Context

Python 3.11 (Pillow), JavaScript ohne Build, Tests pytest und `node --test`. Keine neuen Abhängigkeiten.

## Constitution Check

- Client so dumm wie möglich: Feld in der DSL, kein Client-Update; Playdate ignoriert es. ✔
- Agent-Ausgaben validieren: unbekannte Werte werden ignoriert, nie ein Absturz. ✔
- Generisch: keine persönlichen Werte. ✔
- Diagramme: keine neuen.

## Entscheidungen

1. **Geometrie.** 8 × 18 px Listen plus zwei Abschnittsköpfe passen nur, wenn 2 px gespart werden (bisher endete die 7. Zeile bei y 248, eine 8. bei 266 > 264). Gewählt: `SEC1` 82 → 81 und `GAP` 4 → 2 (letzte Zeile bis 261). Verworfen: Zeilenhöhe 17 (alle Zeilen gedrängter, Häkchen-Tiles 16 px stoßen aneinander) und `GAP` 0 (Listen kleben am nächsten Kopf).
2. **Regel als Quoten.** `day_rows(a, b, focus)` mit Quoten (5, 3), (3, 5) oder (3, 3) und Reihenfolge der freien Zeilen. Ohne `focus` gleich wie bisher, nur mit 8 Zeilen und Höchstwert 7 je Liste (= 8 − 1 Hinweiszeile).
3. **Feldwerte** je Layout: `termine|todos` bzw. `erledigt|verschoben`; der Renderer kennt nur „unten bevorzugt“ (`todos`, `verschoben`).
4. **`MAX_DAY_KEEP`** 6 → 7, damit eine Liste die 7 Zeilen auch füllen kann.

## Betroffene Dateien

`server/picpak.py`, `server/cards.py`, `server/web/render.js`, Tests `server/tests/test_picpak.py`, `server/tests/test_day_card.py`, `server/web/test/render.test.js`, Fixtures `server/tests/fixtures/picpak/`, `docs/karten-dsl.md`, `host/templates/concierge/CLAUDE.md`, `docs/arc42/08`, `09`, `11`, Devlog.
