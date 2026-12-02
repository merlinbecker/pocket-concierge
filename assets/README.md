# Grafik-Assets: Tiles und Schrift

Hier liegen alle Bitmaps, mit denen Karten gezeichnet werden (Spec 010, Spec 042). Seit Spec 042 gibt es **eine** Tilemap `pocket` mit Schrift, Icons, Linien und großen Ziffern; der Server rendert jede Karte zu einem Raster aus ihren Zellen, Geräte setzen nur Tiles, und das Bild des Bilderrahmens entsteht aus demselben Raster. **Quelle der Wahrheit ist das HansDither-Projekt** „pocket-tilemap“, nicht die PNG: Wer ein Icon oder einen Buchstaben ändern will, ändert es in HansDither und importiert (Abschnitt unten). Das Format ist das des Playdate-SDK, damit Server, Web und Playdate dieselben Dateien nutzen. Tileset `std` und die Schrift-PNGs sind Altbestand für die alten Renderer und entfallen mit Paket G.

| Datei | Inhalt | Zelle |
| --- | --- | --- |
| [`tilemap/pocket-table-8-16.png`](tilemap/pocket-table-8-16.png) | Tilemap `pocket` (Spec 042): Frame 1 des HansDither-Projekts in halben Tiles, mit Schrift, Icons, Linien, großen Ziffern | 8×16, 50 pro Zeile |
| [`tilemap/pocket.json`](tilemap/pocket.json) | Namen → Zell-IDs, Zeichen, Farbvarianten (erzeugt, nicht von Hand ändern) | – |
| [`hansdither/pocket-tilemap/`](hansdither/pocket-tilemap/README.md) | HansDither-Projekt, **Quelle** der Tilemap `pocket` | 16×16, 25 pro Zeile |
| [`tilemap/std-table-16-16.png`](tilemap/std-table-16-16.png) | Tileset `std` (Altbestand bis Paket G): Icons der Karten-DSL und Kästchen | 16×16, 8 pro Zeile |
| [`tilemap/std.json`](tilemap/std.json) | Name und Bedeutung jeder Zelle | – |
| [`fonts/pocket-8x16-table-8-16.png`](fonts/pocket-8x16-table-8-16.png) + [`fonts/pocket-8x16.fnt`](fonts/pocket-8x16.fnt) | Schrift normal | 8×16, 16 pro Zeile |
| [`fonts/pocket-8x16-bold-table-8-16.png`](fonts/pocket-8x16-bold-table-8-16.png) + [`fonts/pocket-8x16-bold.fnt`](fonts/pocket-8x16-bold.fnt) | Schrift fett | 8×16, 16 pro Zeile |

Herkunft und Lizenz der Schrift: [`fonts/README.md`](fonts/README.md).

## Tilemap `pocket` (Spec 042)

Bearbeitet wird in **HansDither**, nicht in der PNG. Das Projekt „pocket-tilemap“ hat Tiles zu 16×16 in einem Raster 25×15; **Frame 1 enthält alle Tiles**, die Frames 2–7 sind Vorschauen der Kartentypen. Eine Zelle der Tilemap ist ein **halbes Tile** (8×16): So ist jedes Zeichen der Schrift (zwei je Tile) genau eine Zelle, ein Icon zwei Zellen nebeneinander und eine große Ziffer 3×3 Zellen.

```
Zell-ID n = 2·p + h + 1     p = Zeile·25 + Spalte des Tiles in Frame 1 (ab 0), h = 0 links, 1 rechts
          = Zeile·50 + Spalte + 1   im 50×15-Raster der Zellen;   0 = leere Zelle
```

Ein HansDither-Tile mit der Nummer `T` (ab 1) hat also die Zellen `2T − 1` (links) und `2T` (rechts). Invertiert wird beim Zeichnen (Bit 12 der Tile-ID), nie über eigene Glyphs; der Block „fett invertiert“ in Frame 1 ist nur zum Ansehen in HansDither.

**Bereiche in Frame 1** (Version 2, Details in [`hansdither/pocket-tilemap/layout.json`](hansdither/pocket-tilemap/README.md)):

| Tile-Zeile | Inhalt |
| --- | --- |
| 0 | Icons, Kästchen, Haken, Tagesphasen, Schraffur, Schrägkante, Gerade dran (aus `std` 1–23) |
| 1 | Glyphs in 8×16: Linien oben/Mitte/unten, Punkte 1–3, Fensterrahmen, Fortschrittsbalken |
| 2–4 | Schrift normal, zwei Zeichen je Tile |
| 6–8 | Schrift fett |
| 9–11 | Schrift fett invertiert (nur Ansicht, der Renderer nutzt Bit 12) |
| 12–14 | große Ziffern 0–9, je 3×3 Zellen |

Frei sind Zeile 0 ab Spalte 23, der Rest von Zeile 1, die Enden der Zeilen 4, 8 und 11, Zeile 5 und die Zeilen 12–14 ab Spalte 15.

**Farbvarianten** stehen in `pocket.json` unter `variants`: `mono` (Playdate, Web), `r1` (Schwarz auf Leuchtorange `#FF4F00`), `picpak-rot` und `picpak-gelb` (Bilderrahmen, vier Farben über die Stilbits). Die Tilemap selbst bleibt 1 Bit.

### Arbeitsablauf

1. **Bearbeiten** in HansDither, im Projekt „pocket-tilemap“, Frame 1. **Tiles nicht verschieben**: Die Zell-ID hängt nur an der Stelle, ein verschobenes Tile ändert die Nummern im Raster aller Geräte (das wäre eine neue Formatversion `tiles-2`). Neue Tiles nur in freie Felder.
2. **Exportieren** aus HansDither (`sheet.pdi`, `frames.json`) nach [`hansdither/pocket-tilemap/`](hansdither/pocket-tilemap/README.md) und dort die beiden Dateien ersetzen. `layout.json` gehört zum Repo und bleibt; für ein neues benanntes Glyph dort den Namen und die Stelle ergänzen.
3. **Importieren**: `python3 tools/tilemap/hansdither.py import` setzt Frame 1 aus den Tiles zusammen und schreibt `tilemap/pocket-table-8-16.png` (400×240) und `tilemap/pocket.json` (`chars`, `fonts`, `glyphs`, `icons`, `styles`, `variants`). Weicht „fett invertiert“ von „fett“ ab, warnt das Werkzeug.
4. **Prüfen**: `python3 tools/tilemap/check.py` prüft `pocket.json` gegen die Pflicht-Glyphs des Vertrags (vorhanden, im Bild, nicht leer), `chars` gegen die `.fnt` und die Varianten. Ansehen: `cd server && .venv/bin/python -m tileraster --card karte.json -o karte.png` bzw. `--dump`.
5. **Tests und Commit**: `pytest -q tools/tilemap/tests server/tileraster/tests`. Ändert sich das Aussehen gewollt, die Golden-Raster mit `python -m tileraster --update-golden` (im Ordner `server/`) neu schreiben und mitcommitten.
6. **Auf die Geräte**: Der Server (und damit das Bild des Rahmens, nach ihrer Umstellung auch Web und R1) hat die neue Tilemap nach `sudo pocket-update`. Der Playdate hat sie im Build (CI `pdx-build.yml` kopiert PNG und `pocket.json`), braucht also ein neues ZIP; ein Playdate mit älterer Tilemap zeigt neue Glyphs als leere Zellen.

**Export in die andere Richtung**: `python3 tools/tilemap/hansdither.py export <alt> <neu>` baut aus einem HansDither-Projekt eine neue Version mit den Tiles, die der Renderer braucht (so ist Version 2 aus dem Export vom 29.11. entstanden). Das Hochladen nach HansDither übernimmt der Nutzer; bis dahin ist der Stand im Repo neuer als der im Editor.

Vertrag: [`specs/042-tilemap-raster/contracts/tile-raster.md`](../specs/042-tilemap-raster/contracts/tile-raster.md). `pocket.json` nie von Hand ändern, kein Code schreibt Zell-IDs fest.

## Altbestand: Tileset `std` und Schrift-PNGs (bis Paket G)

Die folgenden Abschnitte gelten nur noch für die alten Renderer (`server/web/render.js`, `server/picpak.py`, `playdate/source/renderer.lua`), die Geräte ohne Tile-Format bedienen. Neue Tiles gehören in die Tilemap `pocket`.

### Zellen zählen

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

### Bearbeiten im Pixel-Editor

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

#### Schrift ändern

- Jede Zelle ist ein Zeichen in 8×16. Grundlinie ist unter Zeile 12 (von oben ab 1 gezählt), Großbuchstaben reichen von Zeile 3 bis 12, Kleinbuchstaben ab Zeile 6, Unterlängen bis Zeile 15. Die rechte Spalte bleibt meist leer, sie ist der Abstand zum nächsten Zeichen.
- Neues Zeichen: am Ende eine Zelle bemalen und in der `.fnt` eine Zeile `Zeichen<Tab>8` an derselben Position ergänzen (vor `U+FFFD` oder danach, Hauptsache Reihenfolge = Zellen). Für Fett dasselbe in der fetten Datei.
- `tracking=0` heißt: kein zusätzlicher Abstand zwischen Zeichen.

#### Neu erzeugen (nur bei Bedarf)

- Schrift aus einer PSF-Konsolenschrift: `python3 tools/tilemap/psf2fnt.py /usr/share/consolefonts/Uni2-Terminus16.psf.gz --name pocket-8x16 --out assets/fonts` (überschreibt eigene Zeichnungen!).
- Tileset aus den ursprünglichen Bitmaps: `python3 tools/tilemap/build_std.py --force` (überschreibt eigene Zeichnungen und erzeugt nur die Zellen 1–13!), danach `python3 tools/tilemap/day_tiles.py`.
- Tiles der Tageskarte (Zellen 14–23 und Ziffern) eintragen: `python3 tools/tilemap/day_tiles.py`; Zellen 1–13 bleiben, schon anders bemalte Zielzellen nur mit `--force`. Die Ziffern entstehen aus `fonts/pocket-8x16-bold`, nach einer Änderung der fetten Ziffern also mit `--force` neu erzeugen.

## Teilen

Die PNGs und `.fnt`-Dateien sind normale Dateien im Repo. Zum Teilen genügt die PNG (plus `.fnt` bei Schriften). Die Schrift steht unter der SIL Open Font License 1.1: Lizenztext und Herkunft gehören beim Weitergeben dazu, der Name „Terminus“ darf für die geänderte Schrift nicht verwendet werden.
