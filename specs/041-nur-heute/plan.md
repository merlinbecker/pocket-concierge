# Implementation Plan: Nur noch die Tageskarte

**Branch**: `041-nur-heute` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

Die Abendkarte wird zur Ansicht der Tageskarte. Eine Regel („Abschluss = Phase `abend` und `done`/`postponed` vorhanden“) steht an genau drei Stellen: `server/cards.py` (`is_closing`, Rückfall-Elemente), `server/picpak.py` und `server/web/render.js` (Spiegel). Der Kartenverteiler verliert den Typ `abend` mit einer einmaligen Migration; Altlieferungen werden auf `heute` umgebogen.

## Technical Context

Python 3.11, JavaScript ohne Build, SQLite. Keine neuen Abhängigkeiten. Tests getrennt je Bereich, Node 22 für die JS-Tests.

## Constitution Check

- Generisch und öffentlich: nur Beispieldaten. ✔
- Dünner Client: Der Playdate bekommt die Abschluss-Ansicht über die Rückfall-`elements`, kein Client-Update. ✔
- Robust: `day-summary` und `--typ abend` bleiben gültig (Hinweis statt Fehler). ✔
- Sparsam: Auftrag an den Concierge weiter einmal je Tag. ✔
- Architektur aktuell: arc42 5, 6, 8, 9 (ADR 77), 14 im selben PR. ✔
- Diagramme: keine neuen.

## Entscheidungen

1. **Abschluss-Regel** `is_closing(day)`: `phase == "abend"` und `"done" in day or "postponed" in day`. In JS `isClosing(day)` gleich, in `picpak.py` über `cardlib.is_closing`.
2. **Zeilen im Abschluss**: Termine höchstens 1 (Abschnitt fehlt ohne Termine), Erledigt/Verschoben je 3, mit Termin je 2. Alle Profile stapeln die Abschnitte direkt untereinander; der Playdate-Webprofil `fixed` gilt nur für die Tagesansicht. Zeilenhöhe eng (16 px), wenn `now` vorhanden oder drei Abschnitte.
3. **`render.js`**: nur `drawLayout`/`ppLayout`, `nowRows`, `LAYOUTS` und Kommentare; R1-Farben und Scrollen unberührt (paralleler Branch).
4. **Verteiler**: `typen.py` `MATRIX_TYPES=("heute",)`, `RETIRED_TYPES=("abend",)`, `migrate_only_today(v)` (Meta `nur_heute`: Matrix-Zeilen `abend` löschen, Typ aus `typen`, Profile `abschluss` → `heute`, `_withdraw` je Gerät); `is_on` falsch für stillgelegte Typen; `ingest`: Typ `abend` → `heute`, Schlüssel `abend-T` → `heute-T`; `derive_type` ohne `abend`; `PICPAK_TYPES=("heute",)`; `choose` ohne Abschluss-Typ (filtert alte `abend`); `image`/`stamped` mit `force` in der Ansicht `abend`; `_requests` Regel `abschluss`; `config.parse_rules` liest `abend=` als `abschluss=`.
5. **framepush**: `select_card` nur `heute-T`; `phase_at(..., force=view == "abend")`.
6. **Fixtures**: `abend.json` als `day` in Phase `abend` (ohne Termine), neu `abend-gerade.json` (ein Termin, `now`); PNGs neu mit `python3 server/picpak.py --update-fixtures`.

## Betroffene Dateien

`server/cards.py`, `server/picpak.py`, `server/framepush.py`, `server/web/render.js`, `server/web/app.js`, `karten/pocket_karten/{typen,core,config,picpak_adapter,aufbewahrung,cli}.py`, `karten/pocket_karten/static/{app.js,index.html}`, Tests in `server/tests`, `karten/tests`, `server/web/test`, Doku (`docs/karten-dsl.md`, `docs/anleitung-*.md`, arc42, `CLAUDE.md`, `host/templates/concierge/CLAUDE.md`, Devlog).
