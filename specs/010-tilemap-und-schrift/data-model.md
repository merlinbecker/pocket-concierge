# Data Model: Tilemap und Bitmap-Schrift

## Bildtabelle (`<name>-table-<w>-<h>.png`)

| Feld | Regel |
| --- | --- |
| Zellgröße | aus dem Dateinamen, `w`×`h` Pixel |
| Spalten | Bildbreite / `w` (ganzzahlig) |
| Zeilen | Bildhöhe / `h` (ganzzahlig) |
| Zelle n | 1-basiert, links nach rechts, oben nach unten (Playdate `getImage(n)`); intern 0-basiert = n − 1 |
| Pixel | gesetzt = deckend und dunkel; leer = weiß oder durchsichtig; andere Werte sind ungültig |

## Tileset `std`

`assets/tilemap/std-table-16-16.png`, 16×16, 8 Spalten, 2 Zeilen.

| Zelle | Name | Bedeutung | Art |
| --- | --- | --- | --- |
| 1 | info | Info | DSL |
| 2 | check | Häkchen | DSL |
| 3 | error | Fehler | DSL |
| 4 | clock | Uhr / läuft | DSL |
| 5 | file | Datei | DSL |
| 6 | git | Git | DSL |
| 7 | web | Globus / Web | DSL |
| 8 | question | Frage | DSL |
| 9 | frame | leerer Icon-Rahmen (Vorlage) | intern |
| 10 | box-open | Kästchen offen | intern |
| 11 | box-done | Kästchen erledigt (gefüllt, Haken ausgespart) | intern |
| 12 | box-pending | Kästchen vorgemerkt (offen mit Haken) | intern |
| 13 | checkmark | Haken allein | intern |
| 14–16 | – | frei | – |

`std.json`:

```json
{"name": "std", "cell": [16, 16], "columns": 8, "image": "std-table-16-16.png",
 "tiles": [{"cell": 1, "name": "info", "meaning": "Info", "dsl": true}, …]}
```

## Schrift (`.fnt`)

```text
-- Kommentar
tracking=0
space	8
!	8
…
U+FFFD	8
```

| Regel | |
| --- | --- |
| Zeile | Glyph, Leerraum, Breite; Reihenfolge = Zellreihenfolge der Bildtabelle |
| Glyph | ein Zeichen (UTF-8), `space` oder `U+xxxx` |
| `tracking` | Pixel zwischen Zeichen (hier 0) |
| Kerning | Zeile mit zwei Zeichen + Versatz; wird gelesen und ignoriert |
| andere `key=value` | ignoriert |

Dateien: `pocket-8x16.fnt` + `pocket-8x16-table-8-16.png`, `pocket-8x16-bold.fnt` + `pocket-8x16-bold-table-8-16.png`, 16 Spalten.

Zeichenumfang in dieser Reihenfolge: ASCII 32–126, `ÄÖÜäöüß€°„“”‚‘’–—…•·←↑→↓✓`, U+FFFD.
