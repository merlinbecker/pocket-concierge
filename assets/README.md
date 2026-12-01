# Grafik-Assets: Tiles und Schrift

Hier liegen alle Bitmaps, mit denen Karten gezeichnet werden (Spec 010). Die Dateien sind die Quelle der Wahrheit: Wer ein Icon oder einen Buchstaben ändern will, malt in der PNG. Das Format ist das des Playdate-SDK, damit Web-UI und Playdate dieselben Dateien nutzen.

| Datei | Inhalt | Zelle |
| --- | --- | --- |
| [`tilemap/pocket-table-8-16.png`](tilemap/pocket-table-8-16.png) | Tilemap `pocket` (Spec 042): Frame 1 des HansDither-Projekts in halben Tiles, mit Schrift, Icons, Linien, großen Ziffern | 8×16, 50 pro Zeile |
| [`tilemap/pocket.json`](tilemap/pocket.json) | Namen → Zell-IDs, Zeichen, Farbvarianten (erzeugt, nicht von Hand ändern) | – |
| [`hansdither/pocket-tilemap/`](hansdither/pocket-tilemap/README.md) | HansDither-Projekt, **Quelle** der Tilemap `pocket` | 16×16, 25 pro Zeile |
| [`tilemap/std-table-16-16.png`](tilemap/std-table-16-16.png) | Tileset `std`: Icons der Karten-DSL und Kästchen | 16×16, 8 pro Zeile |
| [`tilemap/std.json`](tilemap/std.json) | Name und Bedeutung jeder Zelle | – |
| [`fonts/pocket-8x16-table-8-16.png`](fonts/pocket-8x16-table-8-16.png) + [`fonts/pocket-8x16.fnt`](fonts/pocket-8x16.fnt) | Schrift normal | 8×16, 16 pro Zeile |
| [`fonts/pocket-8x16-bold-table-8-16.png`](fonts/pocket-8x16-bold-table-8-16.png) + [`fonts/pocket-8x16-bold.fnt`](fonts/pocket-8x16-bold.fnt) | Schrift fett | 8×16, 16 pro Zeile |

Herkunft und Lizenz der Schrift: [`fonts/README.md`](fonts/README.md).

## Tilemap `pocket` (Spec 042)

Bearbeitet wird in **HansDither** (Projekt „pocket-tilemap“, Frame 1 enthält alle Tiles), nicht in der PNG. Ablauf: in HansDither ändern → Projekt exportieren nach `assets/hansdither/pocket-tilemap/` → `python3 tools/tilemap/hansdither.py import` → `python3 tools/tilemap/check.py`. Eine Zelle ist ein halbes Tile (8×16): Zell-ID = Zeile·50 + Spalte + 1, `0` = leer. Was wo liegt, steht in `pocket.json` (Namen) und `hansdither/pocket-tilemap/layout.json`. Invertiert wird beim Zeichnen (Bit 12 der Tile-ID), nicht über eigene Glyphs. Vertrag: `specs/042-tilemap-raster/contracts/tile-raster.md`.

`std` und die Schrift-PNGs bleiben bis Paket G für die alten Renderer.

## Zellen zählen

Eine Bildtabelle ist ein Raster gleich großer Zellen. Gezählt wird **ab 1**, von links nach rechts, dann die nächste Zeile (wie `imagetable:getImage(n)` auf dem Playdate). Die Zellgröße steht im Dateinamen: `-table-<breite>-<höhe>.png`.

Tileset `std` (Details in `std.json`):

| Zelle | Inhalt |
| --- | --- |
| 1–8 | Icons der Karten-DSL: Info, Häkchen, Fehler, Uhr, Datei, Git, Globus, Frage (jeweils mit Rahmen) |
| 9 | leerer Rahmen als Vorlage für neue Icons |
| 10 | Kästchen offen |
| 11 | Kästchen erledigt (gefüllt, Haken ausgespart) |
| 12 | Kästchen vorgemerkt (offen mit Haken) |
| 13 | Haken allein |
| 14–17 | Tagesphase morgen, mittag, abend, nacht (Tageskarte, Spec 013) |
| 18 | Schraffur (obere 4 Zeilen) |
| 19–22 | Schrägkante des Datumsblocks, von oben nach unten (Meta-Tile 1×4) |
| 23 | Abschnitt GERADE DRAN der Tageskarte: Sprechblase mit drei Punkten (Spec 032) |
| 24 | frei |
| 25–96 | große Ziffern 0–9, je 2×3 Zellen (Meta-Tile, Glyph 24×48 aus der fetten Schrift ×3); linke obere Zelle: 0 → 25, 1 → 27, 2 → 29, 3 → 31, 4 → 49, 5 → 51, 6 → 53, 7 → 55, 8 → 73, 9 → 75 |
| 77–80, 85–88, 93–96 | frei |

Meta-Tiles sind Gruppen von Zellen, die zusammen gezeichnet werden; `std.json` listet sie unter `meta` (Zellen zeilenweise). Eine invertierte Schrift oder invertierte Tiles gibt es nicht: Der Renderer färbt beim Zeichnen um.

Schrift: Die Reihenfolge der Zeichen steht in der `.fnt`, eine Zeile pro Zelle (`space` ist das Leerzeichen). Zelle 1 = erste Zeichenzeile, also das Leerzeichen, dann `!`, `"` … bis `~`, danach Umlaute, Sonderzeichen und zuletzt das Ersatzzeichen (`U+FFFD`).

## Bearbeiten im Pixel-Editor

Jeder Editor geht, der PNG ohne Kantenglättung speichert, z. B. [Aseprite](https://www.aseprite.org/), [Piskel](https://www.piskelapp.com/) (im Browser) oder Pixaki (iPad).

1. **Übersicht holen**: `python3 tools/tilemap/preview.py assets/tilemap/std-table-16-16.png -o tiles.png` zeigt das Bild vierfach vergrößert mit Raster und Nummern (bei Schriften auch das Zeichen).
2. **Öffnen** und ein Raster in Zellgröße einschalten:
   - Aseprite: *View → Grid Settings*, Breite/Höhe 16×16 (Tiles) bzw. 8×16 (Schrift), dann *View → Show → Grid*.
   - Piskel: Datei importieren, unter *Settings → Grid* Rastergröße einstellen (ist nur ein quadratisches Raster möglich, für die Schrift 8 nehmen und je zwei Kästchen übereinander als eine Zelle lesen).
   - Pixaki: neues Dokument aus der PNG, Raster in den Dokumenteinstellungen.
3. **Malen** nur mit reinem **Schwarz** (`#000000`) für gesetzte Pixel. Leer ist **Weiß** (`#FFFFFF`) oder **durchsichtig**, beides gilt gleich. Keine Graustufen, keine Halbtransparenz, Pinsel ohne Kantenglättung (1 px, „Pixel Perfect“).
4. **Größe** nur in ganzen Zellen ändern. Neue Tiles kommen in freie Zellen (23, 24, 77–80 …) oder in eine neue Zeile (Bild 16 px höher). Für eine neue DSL-Nummer zusätzlich `std.json` und `docs/karten-dsl.md` ergänzen.
5. **Speichern** unter demselben Namen als PNG, ohne Interlace. Ob 1 Bit, Graustufen, RGB oder RGBA ist egal.
6. **Prüfen**: `python3 tools/tilemap/check.py` (alles) oder `python3 tools/tilemap/check.py datei.png`. Fehler werden mit Pixel-Koordinaten und Zellnummer genannt.
7. **Ansehen**: Web-UI neu laden. Der Server liefert die neue Datei sofort aus (kein Neustart, kein alter Cache).

### Schrift ändern

- Jede Zelle ist ein Zeichen in 8×16. Grundlinie ist unter Zeile 12 (von oben ab 1 gezählt), Großbuchstaben reichen von Zeile 3 bis 12, Kleinbuchstaben ab Zeile 6, Unterlängen bis Zeile 15. Die rechte Spalte bleibt meist leer, sie ist der Abstand zum nächsten Zeichen.
- Neues Zeichen: am Ende eine Zelle bemalen und in der `.fnt` eine Zeile `Zeichen<Tab>8` an derselben Position ergänzen (vor `U+FFFD` oder danach, Hauptsache Reihenfolge = Zellen). Für Fett dasselbe in der fetten Datei.
- `tracking=0` heißt: kein zusätzlicher Abstand zwischen Zeichen.

### Neu erzeugen (nur bei Bedarf)

- Schrift aus einer PSF-Konsolenschrift: `python3 tools/tilemap/psf2fnt.py /usr/share/consolefonts/Uni2-Terminus16.psf.gz --name pocket-8x16 --out assets/fonts` (überschreibt eigene Zeichnungen!).
- Tileset aus den ursprünglichen Bitmaps: `python3 tools/tilemap/build_std.py --force` (überschreibt eigene Zeichnungen und erzeugt nur die Zellen 1–13!), danach `python3 tools/tilemap/day_tiles.py`.
- Tiles der Tageskarte (Zellen 14–23 und Ziffern) eintragen: `python3 tools/tilemap/day_tiles.py`; Zellen 1–13 bleiben, schon anders bemalte Zielzellen nur mit `--force`. Die Ziffern entstehen aus `fonts/pocket-8x16-bold`, nach einer Änderung der fetten Ziffern also mit `--force` neu erzeugen.

## Teilen

Die PNGs und `.fnt`-Dateien sind normale Dateien im Repo. Zum Teilen genügt die PNG (plus `.fnt` bei Schriften). Die Schrift steht unter der SIL Open Font License 1.1: Lizenztext und Herkunft gehören beim Weitergeben dazu, der Name „Terminus“ darf für die geänderte Schrift nicht verwendet werden.
