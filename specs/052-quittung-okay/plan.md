# Implementation Plan: Quittung mit „Okay“

**Branch**: `052-quittung-okay` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

## Summary

Neue optionale Eigenschaft `action: "close"` an `choices`. Die Quittung trägt damit vorn „Okay“, „Parken“ entfällt. Der Tile-Renderer gibt dafür ein Fokusziel `close: true` aus und lässt die Zeile „Zurück“ weg; die Clients brauchen dafür nichts Neues. Altformat und alte Geräte über `render.js` und eine Umleitung im Kartenverteiler.

## Technical Context

Python 3.11 (Queue, Kartenverteiler, Validator, Tile-Raster), JavaScript ohne Build (`render.js`, Web, R1). Tests: `pytest -q eingang/tests`, `karten/tests`, `server/tests`, `server/tileraster/tests`, `playdate/tests` (je getrennt), `node --test server/web/test/*.test.js clients/r1/test/*.test.js`.

## Constitution Check

Client bleibt dumm (Darstellung über DSL und Raster, kein Client-Update für Tiles), keine persönlichen Daten, Tests ohne Live-Daten: erfüllt.

## Änderungen

- `eingang/pocket_eingang/worker.py`: `choices` mit „Okay“ vorn, ohne „Parken“; `ANSWERS` unverändert.
- `server/cards.py`: `action: close` an einer Auswahl behalten.
- `server/tileraster/window.py`: Auswahl mit `action: close` → Fokusziel `close: true`; Zeile „Zurück“ nur ohne eine solche Auswahl.
- `server/web/render.js`: `actionsFor` liefert `type: "close"`, dann kein zusätzliches „Zurück“; `server/web/app.js`, `clients/r1/app.js`: `confirm` schließt bei `type: "close"`.
- `karten/pocket_karten/core.py`: `choose` auf eine Auswahl mit `action: close` wird zu `close`.
- Doku: `docs/karten-dsl.md`, `docs/anleitung-eingang.md`, Vertrag `specs/042-tilemap-raster/contracts/tile-raster.md` (nur Hinweis, Format unverändert).
