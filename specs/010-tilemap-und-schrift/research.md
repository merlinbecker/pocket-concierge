# Research: Tilemap und Bitmap-Schrift als Dateien

Entscheidungen und Annahmen für `specs/010-tilemap-und-schrift`. Quellen: Playdate-SDK-Doku „Inside Playdate“ (Abschnitte *Fonts* und *Image table*), `/usr/share/doc/console-setup/copyright.fonts.gz`, die PSF-Dateien unter `/usr/share/consolefonts`.

## 1. Bildtabelle (imagetable) im Playdate-Format

- **Entscheidung**: Eine PNG mit dem Suffix `-table-<w>-<h>`, also `std-table-16-16.png`. Der Playdate-Compiler teilt sie in Zellen w×h. `imagetable:getImage(n)` ist 1-basiert und zählt links nach rechts, oben nach unten.
- **Folge**: Zelle n = Tile n der DSL, ohne leere Zelle 0. Die DSL-Tiles 1–8 liegen in der ersten Zeile, interne Tiles ab Zelle 9.
- **Spalten**: 8 Zellen pro Zeile (128 px breit), damit die Datei im Editor übersichtlich bleibt; 2 Zeilen = 16 Zellen, freie Zellen 14–16 für neue Tiles.
- **Alternative verworfen**: Einzeldateien `std-table-1.png`, `std-table-2.png` … (auch Playdate-Format), aber für den Nutzer unpraktischer zu bearbeiten und mehr Anfragen im Web.

## 2. Schrift im Playdate-Format (`.fnt`)

- Laut Doku: Eine „abhängige“ `.fnt` enthält je Glyph eine Zeile „Zeichen, Leerraum, Breite“ in der Reihenfolge der Zellen der Bildtabelle `<name>-table-<w>-<h>.png`. Das Leerzeichen heißt `space`, Unicode als `U+xxxx` ist erlaubt, Kommentare beginnen mit `--`, `tracking = n` gibt den Abstand zwischen Zeichen an, Zeilen mit zwei Zeichen sind Kerning-Paare. Fehlt ein Zeichen, nutzt der Playdate ein Ersatzzeichen, falls vorhanden.
- **Entscheidung**: `pocket-8x16.fnt` + `pocket-8x16-table-8-16.png`, fett `pocket-8x16-bold.fnt` + `pocket-8x16-bold-table-8-16.png`. Zeichen als UTF-8 im Klartext (lesbar im Editor), nur das Leerzeichen als `space` und das Ersatzzeichen als `U+FFFD`. `tracking=0`, Breite 8 für alle Glyphen: Terminus hat den Zeichenabstand schon in der 8-px-Zelle. Keine Kerning-Paare.
- **Zellen pro Zeile**: 16 (128 px breit). Die Leser (Web, Werkzeuge) nehmen die Spaltenzahl aus der Bildbreite, nicht aus einer Konstante.
- **Annahme**: Der Playdate-Lader akzeptiert UTF-8 in der `.fnt` (die Doku sagt das nicht ausdrücklich, Caps schreibt so). Risiko in arc42 Kap. 11; Rückfall wäre, alle Nicht-ASCII-Zeichen als `U+xxxx` zu schreiben (eine Option im Konverter).

## 3. Farben und Transparenz

- Der Playdate wendet bei durchsichtigen PNGs automatisch eine Maske an. Glyphen und Tiles sollen über beliebigem Grund (schwarzer Kopf, markierte Zeile) zeichnen.
- **Entscheidung**: Die erzeugten PNGs sind 1-Bit-Graustufen mit `tRNS`-Chunk: Schwarz = gesetzt, Weiß = durchsichtig. Pixel-Editoren dürfen als 8-Bit, RGB, RGBA oder Palette speichern. Gültig ist jedes Pixel, das deckend schwarz, deckend weiß oder ganz durchsichtig ist. „Gesetzt“ heißt: deckend (Alpha ≥ 128) und dunkel (Helligkeit < 128); Weiß und Durchsichtig gelten beide als leer.

## 4. Startschrift Terminus

- Vorhanden: `Uni2-Terminus16.psf.gz` und `Uni2-TerminusBold16.psf.gz` (PSF1, Modus 512 Glyphen mit Unicode-Tabelle, 8×16). Alle gewünschten Zeichen sind enthalten (ÄÖÜäöüß € ° „ “ ” ‚ ‘ ’ – — … • · ←↑→↓ und U+FFFD), nur ✓ fehlt.
- **Entscheidung**: ✓ zeichnet der Konverter selbst (8×16, an den Haken des Tilesets angelehnt), in normal und fett. Das ist die einzige eigene Glyphe und in `assets/fonts/README.md` vermerkt.
- **Lizenz**: SIL Open Font License 1.1, „Copyright (c) 2010 Dimitar Toshkov Zhekov, with Reserved Font Name "Terminus Font"“. Abgeleitete Schriften dürfen den reservierten Namen nicht tragen → `pocket-8x16`. Die OFL verlangt, Copyright und Lizenz mitzugeben: `assets/fonts/LICENSE-OFL.txt` (wörtlich aus `copyright.fonts.gz`) und Herkunft in `assets/fonts/README.md`. Die abgeleitete Schrift steht wieder unter OFL 1.1.
- Der Konverter liest PSF1 (Magie `36 04`) und PSF2 (Magie `72 b5 4a 86`), jeweils mit Unicode-Tabelle (PSF1: 16-Bit-Werte, `FFFF` Ende, `FFFE` Folge; PSF2: UTF-8, `FF` Ende, `FE` Folge). Ohne Tabelle gilt Glyph i = Codepunkt i. Gzip wird erkannt.

## 5. Tiles aus dem Code

- `tools/tilemap/build_std.py` enthält die ASCII-Bitmaps, die bisher in `render.js` standen (wörtlich übernommen), und schreibt die PNG. Die Zellen 1–8 enthalten das fertige Icon **mit** Rahmen, so wie es bisher gezeichnet wurde (Rahmen + Motiv). Was der Nutzer in der Zelle sieht, ist das Icon. Zelle 9 ist der leere Rahmen als Vorlage für neue Icons.
- Kästchen: Zelle 10 offen, 11 erledigt (gefüllt, Haken ausgespart), 12 vorgemerkt (offen mit Haken), 13 der Haken allein. Bisher wurde „erledigt“ aus Kasten, Füllung und Haken in Hintergrundfarbe zusammengesetzt; die fertige Zelle ergibt dasselbe Bild, weil die ausgesparten Pixel den Zeilenhintergrund zeigen.
- Das Skript überschreibt eine vorhandene PNG nur mit `--force`, damit Zeichnungen des Nutzers nicht verloren gehen.

## 6. Auslieferung durch den Server

- `/web/assets/{name}` ist schon belegt (Karten-Assets aus `PDC_DATA/assets`, über den Geräte-Router mit Präfix `/web`). **Entscheidung**: eigener Pfad `/web/gfx/{ordner}/{datei}` mit `ordner` ∈ {`tilemap`, `fonts`}, Dateiname `[a-z0-9][a-z0-9-]*\.(png|fnt|json)`. Damit gibt es weder Pfad-Ausbruch noch Zugriff auf andere Dateien (README, Lizenz nur im Repo).
- Zugang: Der Pfad liegt in der Web-Zone (`/web/…`), die Middleware aus Spec 008 lässt ihn am öffentlichen Eingang zu; der Endpunkt verlangt eine gültige Sitzung (`require_session`), sonst 401. Tailnet wie bisher mit Allowlist.
- Cache: Die Middleware setzt für die Web-Zone `Cache-Control: no-store`. Für `/web/gfx/` setzt sie stattdessen `private, no-cache` und der Endpunkt ein `ETag` (SHA-256 des Inhalts). Der Browser fragt jedes Mal nach, bekommt bei Gleichstand 304 und sieht neue Versionen sofort.
- Ordner: `PDC_ASSETS_DIR`, Standard `<repo>/assets` (relativ zu `server/main.py`). Auf dem Host läuft der Server aus dem Repo-Checkout, `pocket-update` bringt die Dateien mit.
- Content-Types: `image/png`, `text/plain; charset=utf-8` (`.fnt`), `application/json`.

## 7. Web-Renderer

- Laden mit `fetch` (Cookies derselben Herkunft) und `createImageBitmap`, dann über ein Canvas in eine Bitmaske (1 Byte je Pixel). Für jede Farbe (Schwarz, Weiß) entsteht einmal ein Atlas-Canvas mit genau diesen Pixeln, gezeichnet wird per `drawImage` aus dem Atlas an ganzzahlige Koordinaten, ohne Glättung.
- Text: Glyph laut `.fnt`, Breite + `tracking`. Unbekannte Zeichen: erst Grundbuchstabe ohne Akzent (NFD), dann U+FFFD aus der Schrift, sonst `?`. Tab und geschütztes Leerzeichen als Leerzeichen, Steuerzeichen entfallen.
- Maße (aus den Terminus-Glyphen): Großbuchstaben Zeilen 2–11, Grundlinie unter Zeile 11, Unterlängen bis 14. Glyphen stehen wie bisher 1 px unter der Zeilenoberkante; Durchstreichen in Zeile 9 (Mitte der x-Höhe, wie bisher), Unterstreichen für _kursiv_ in Zeile 14 (Position des `_`).
- Zeilenhöhe 18 (16 + 2) wie bisher. Inhalt: 240 − 24 − 20 = 196 px; sechs Zeilen Text (108 px) oder sechs Checklisten-Zeilen (132 px) passen. 384 px Breite = 48 Zeichen pro Zeile, mehr als die 40 der DSL-Regel.
- Während des Ladens und bei Fehlern zeigt das Display eine kurze Meldung mit der Systemschrift (einzige Ausnahme von FR-012, weil die Bitmapschrift dann fehlt).
- Der Schwellwert nach dem Zeichnen bleibt als Sicherung (Rahmen und Balken nutzen noch Canvas-Linien).

## 8. Werkzeuge

- Gemeinsames Modul `tools/tilemap/pngio.py`: PNG lesen (Farbtypen 0, 2, 3, 4, 6; Bittiefen 1–16; alle fünf Filter; Interlace → klare Fehlermeldung), 1-Bit-PNG mit Transparenz und RGB-PNG schreiben, `.fnt` lesen und schreiben, Zellgröße aus dem Dateinamen.
- `preview.py`: vergrößert (Standard 4×), Raster, Zellnummer über jeder Zelle in der eigenen Schrift; bei Schriften zusätzlich das Zeichen. Ausgabe als RGB-PNG (Übersicht, keine Asset-Datei).
- `check.py`: ohne Argumente alle Dateien unter `assets/`; Rückgabe 0 = gut, 1 = Fehler. Die CI ruft es auf, damit kaputte Uploads auffallen.
- Nur Standardbibliothek; Tests in `tools/tilemap/tests/`, die CI (`server.yml`) führt sie aus.

## 9. Grenzen und Abweichungen

- Der Playdate-Client wird nicht umgestellt (Spec-Annahme); ob er die Dateien wirklich lädt, ist erst mit dem SDK bzw. auf Hardware bestätigt (Verfassung V).
- Kursiv gibt es in der Monospace-Schrift nicht; die Unterstreichung ist eine bewusste Abweichung vom Playdate-Textsystem, in `docs/karten-dsl.md` dokumentiert.
- Rahmen von Auswahlknöpfen, Balken und Aufzählungspunkt bleiben Canvas-Grafik (Formen, keine Tiles).
