# Implementation Plan: Karte „Heute“ als festes Layout (Karten-DSL 1.3)

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/013-karte-heute/spec.md`

## Summary

Drei Teile, alle ohne neue Abhängigkeiten:

1. **Server** (`server/cards.py`): `validate_card` erkennt `layout` (`day`, `day-summary`), normalisiert `day` (Kürzen, Begrenzen auf 3, Rest in `more`, Standardwerte), ergänzt `day.cal` und erzeugt Rückfall-`elements`. `echo_agent` (`server/main.py`) hakt auch `day.todos` ab.
2. **Tileset** (`tools/tilemap/day_tiles.py`): erweitert `assets/tilemap/std-table-16-16.png` von 8×2 auf 8×12 Zellen (Tagesphasen aus dem Entwurf, Schraffur, Schrägkante, Ziffern 0–9 aus der fetten Schrift ×3) und schreibt `std.json` mit Tiles und Meta-Tiles. `check.py` prüft auch die Meta-Tiles.
3. **Renderer** (`server/web/render.js`): Bei `card.layout` zeichnet `draw` statt Kopf und Elementen das feste Layout; Aktionen, Overlay und Treffer laufen über dieselben Wege wie bei Spec 012.

## Technical Context

**Language/Version**: Python 3.11 (Server, Werkzeug, nur Standardbibliothek im Werkzeug), JavaScript ES2020 ohne Build

**Primary Dependencies**: keine neuen

**Storage**: keine Änderung

**Testing**: `pytest -q server/tests` (neue Tests in `test_day_card.py`), `pytest -q tools/tilemap/tests` (neues `test_day_tiles.py`), `python3 tools/tilemap/check.py`, `node --test server/web/test/render.test.js` (Layout, Zellnummern gegen `std.json`)

**Target Platform**: Web-UI (Referenz-Renderer); Playdate später

**Constraints**: 400×240, 1 Bit, Monospace 8×16; kein Scrollen der Tageskarte

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Beispiele erfunden und neutral; Namen und Inhalte aus dem Entwurf werden nicht übernommen. ✅ |
| II. Dünner Client | Agent liefert Daten, Server rechnet Kalender und Kürzungen, Renderer zeichnet nur. Der Playdate zeigt bis zur Umsetzung die Rückfall-Elemente. ✅ |
| III. Robust | Jede Eingabe ergibt eine gültige Karte; Layout-Fehler werden repariert, nie geworfen. ✅ |
| IV. Host | nicht berührt (nur Doku-Vorlage). ✅ |
| V. Testbar | pytest und node ohne Browser. ✅ |
| VI. Sparsam | keine neuen Abhängigkeiten. ✅ |
| VII. arc42 | Kapitel 5, 6, 8, 9 (ADR 35), 12, 13 im Umsetzungs-Commit. ✅ |

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 5 | Kartenprüfung: Layout-Karten, Rückfall-Elemente; Renderer: festes Layout; Tileset std 8×12 mit Meta-Tiles, Werkzeug `day_tiles.py` |
| 6 | Szenario: Concierge schickt morgens die Tageskarte, abends die Ergebniskarte |
| 8 | Layout-Karten (Daten statt Elemente), Meta-Tiles, Invertieren durch Umfärben |
| 9 | ADR 35 |
| 12 | Meilenstein 2: Tageskarte im Web; Meilenstein 3: Layout im Playdate-Renderer |
| 13 | Playdate-Layout; zwei Tilemaps „normal“ und „Overlay“ |

## Entscheidungen

### 1. Form der DSL

`layout` + `day` statt neuer Elementtypen: Ein festes Layout belegt die ganze Karte, Elemente werden untereinander gesetzt; beides zu mischen bringt nichts. `v` bleibt 1, weil ältere Clients unbekannte Felder ignorieren und die Rückfall-`elements` zeigen; eine neue `v` würde der Server heute zur Textkarte machen. Die Version der Doku zählt auf 1.3.

```json
{"v": 1, "layout": "day", "title": "Heute",
 "day": {"date": "2026-12-02", "phase": "mittag", "daytype": "arbeit", "theme": "Umzug planen",
         "week": [0, 2, 1, 0, 3, 0, 0],
         "events": [{"time": "09:30", "s": "Team-Runde"}],
         "todos": [{"id": "t1", "s": "Kartons besorgen", "done": false}],
         "more": 2}}
```

Normalisiert ergänzt der Server `key`, `topic`, `kind`, `day.cal` und `elements`.

### 2. Kalender auf dem Server

`day.cal = {"d": 2, "wd": "MI", "mon": "DEZ", "days": [30, 1, 2, 3, 4, 5, 6], "today": 2}`. Wochentag und Monat als deutsche Kürzel in Großbuchstaben (MO DI MI DO FR SA SO; JAN FEB MÄR APR MAI JUN JUL AUG SEP OKT NOV DEZ). In der Wochenleiste steht nur der erste Buchstabe des Wochentags. So muss kein Client Datum rechnen (Prinzip II).

### 3. Grenzen

| Feld | Grenze | Bei Verstoß |
| --- | --- | --- |
| `date` | `JJJJ-MM-TT` | heutiges Datum |
| `phase` | morgen, mittag, abend, nacht | aus der Uhrzeit (Summary: abend) |
| `daytype` | urlaub, arbeit, frei | entfällt |
| `theme` | 3 Wörter, 24 Zeichen | gekürzt |
| `week` | 7 Zahlen, je 0–3 | aufgefüllt mit 0, gekürzt, begrenzt; fehlt → keine Punkte |
| `events` | 3, `time` 8 Zeichen, `s` 40 Zeichen | Rest in `more` |
| `todos` | 3, `s` 40 Zeichen, `id` wie bei `checklist` | Rest in `more` |
| `done`, `postponed` | je 3, `s` 40 Zeichen, `to` 8 Zeichen | Rest in `more` |
| `more` | ganze Zahl 0–999 | 0 |

### 4. Layout (Pixel, 400×240)

| Bereich | Lage | Inhalt |
| --- | --- | --- |
| Datumsblock | x 0–111, y 0–59 | Schwarzes Rechteck x 0–95 plus Schrägkante (4 Tiles übereinander bei x 96); große Tageszahl weiß ab (6, 6), einstellig zentriert (18, 6); Reiter weiß 28×20 bei (60, 8) mit Wochentag fett schwarz; Monat fett weiß bei (60, 34) |
| Wochenleiste | x 116–283, y 2–53 | 7 Spalten à 24 px: Buchstabe fett, Tageszahl, bis 3 Punkte 4×4; heute schwarz hinterlegt, Schrift umgefärbt; Trennlinien |
| Rechts | x 290–397 | Stempel (schwarz, Text weiß fett) bei (290, 2), Tagesphase-Tile bei (382, 3), Thema fett in bis zu 2 Zeilen bei y 22 und 38 |
| Schraffur | y 60–63 | Tile „hatch“ 25-mal nebeneinander |
| Termine | y 66–139 | Kopf: Uhr-Tile, „TERMINE“ fett, Linie; 3 Zeilen bei y 84, 102, 120: Zeit fett, Text ab max(Zeitende + 12, 74); erste Zeile invertiert |
| To-dos | y 142–215 | Kopf: Kästchen-Tile, „TO-DO“ fett, Linie; 3 Zeilen bei y 160, 178, 196: Kästchen, Text ab x 28; Fokus als Rahmen |
| Fußzeile | y 220–239 | Linie, links „+n weitere“ (und Status), rechts „A Aktionen“ bzw. Hinweise des Overlays |

Ergebniskarte: gleicher Kopf; „ERLEDIGT“ (Häkchen-Tile) mit gefüllten Kästchen, „VERSCHOBEN“ (Uhr-Tile) mit offenen Kästchen und Ziel rechts fett.

### 5. Tileset

Zellen ab 1, 8 je Zeile; das Bild wächst von 8×2 auf 8×12 Zellen (128×192 px).

| Zelle | Name | Inhalt |
| --- | --- | --- |
| 14–17 | `phase-morning`, `phase-noon`, `phase-evening`, `phase-night` | Tagesphasen 16×16 aus dem Entwurf |
| 18 | `hatch` | Schraffur, oberste 4 Zeilen, nahtlos kachelbar |
| 19–22 | `slant-1` … `slant-4` | Schrägkante des Datumsblocks, von oben nach unten (Meta-Tile 1×4) |
| 23–24 | – | frei |
| 25 + 24·⌊d/4⌋ + 2·(d mod 4) | `digit-d` | linke obere Zelle der Ziffer d (Meta-Tile 2×3: Zellen n, n+1, n+8, n+9, n+16, n+17) |

Ziffern: 0 → 25, 1 → 27, 2 → 29, 3 → 31, 4 → 49, 5 → 51, 6 → 53, 7 → 55, 8 → 73, 9 → 75. Frei: 23, 24, 77–80, 85–88, 93–96.

`std.json` bekommt `rows: 12`, Einträge für 14–22 und eine Liste `meta` mit den Meta-Tiles (Name, Bedeutung, Zellen als Zeilen). `day_tiles.py` liest die vorhandene PNG (Zellen 1–13 bleiben unverändert), erzeugt die neuen Zellen und schreibt PNG und `std.json`. Ist eine Zielzelle schon bemalt und weicht ab, bricht es ohne `--force` ab (die PNG ist die Quelle der Wahrheit).

### 6. Schrift

Im Repo gibt es nur `pocket-8x16` normal und fett, keine invertierte Variante; der Renderer färbt über einen Atlas je Farbe um (seit Spec 010). Es entfällt also nichts; Doku hält fest, dass Invertieren immer Umfärben ist.

### 7. Rückfall-Elemente

`day`: Text „*MI 2. DEZ* · Mittag · ARBEIT“, Text „Thema: …“, Liste der Termine „09:30 Team-Runde“, `checklist` der To-dos, Text „_+n weitere_“. `day-summary`: Kopftext, Thema, „*Erledigt*“ + Liste, „*Verschoben*“ + Liste („… → Mi“), „+n weitere“.

### 8. Playdate

Nicht in dieser Spec. Er zeigt die Rückfall-Elemente. Offene Punkte in arc42 13: Layout im Lua-Renderer nachbauen; Idee des Nutzers, zwei Tilemaps zu führen („normal“ für Inhalte, „Overlay“ für Rahmen, Markierungen und Hervorhebungen), statt Invertieren zur Laufzeit.

## Project Structure

```text
server/cards.py                    # Layout-Prüfung, Kalender, Rückfall-Elemente
server/main.py                     # echo_agent: day.todos abhaken
server/tests/test_day_card.py      # Tests der Layout-Prüfung
server/web/render.js               # festes Layout day / day-summary
server/web/test/render.test.js     # Layout-Tests, Zellnummern gegen std.json
tools/tilemap/day_tiles.py         # neue Tiles erzeugen
tools/tilemap/check.py             # Meta-Tiles prüfen
tools/tilemap/tests/test_day_tiles.py
assets/tilemap/std-table-16-16.png, std.json, assets/README.md
docs/karten-dsl.md, host/templates/concierge/CLAUDE.md, docs/arc42/*, docs/devlog/2026-11-30.md
```
