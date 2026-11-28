# Contract: Werkzeuge unter `tools/tilemap/`

Alle nur mit der Python-Standardbibliothek (3.11+). Rückgabe 0 = gut, 1 = Fehler in den Daten, 2 = falscher Aufruf.

## `psf2fnt.py`

```text
python3 tools/tilemap/psf2fnt.py QUELLE.psf[.gz] --name NAME [--out DIR] [--columns 16] [--chars TEXT] [--ascii-names]
```

Liest PSF1 oder PSF2 (auch gzip), schreibt `DIR/NAME.fnt` und `DIR/NAME-table-<w>-<h>.png`. Zeichen ohne Glyph in der Quelle: eingebaute Glyphe (✓) oder Warnung und weglassen. `--ascii-names` schreibt Nicht-ASCII als `U+xxxx`.

## `build_std.py`

```text
python3 tools/tilemap/build_std.py [--out assets/tilemap] [--force]
```

Schreibt `std-table-16-16.png` und `std.json` aus den eingebauten ASCII-Bitmaps. Ohne `--force` bricht es ab, wenn die PNG schon existiert.

## `preview.py`

```text
python3 tools/tilemap/preview.py BILD-table-W-H.png [-o AUSGABE.png] [--scale 4] [--fnt DATEI.fnt]
```

Vergrößerte Übersicht mit Raster und Zellnummern; bei Schriften (`.fnt` neben der PNG oder per `--fnt`) auch das Zeichen. Ohne `-o`: `BILD-preview.png` im aktuellen Ordner.

## `check.py`

```text
python3 tools/tilemap/check.py [DATEI ...]
```

Ohne Argumente: alle `*-table-*.png` unter `assets/`. Prüft je PNG: lesbar, kein Interlace, Größe Vielfaches der Zelle, nur Schwarz/Weiß/Transparenz; bei `.fnt` daneben: lesbar, Zahl der Zellen ≥ Zahl der Glyphen, Breiten ≤ Zellbreite, keine doppelten Zeichen; bei `std.json`: Zellen passen. Meldet je Fehler eine verständliche Zeile.
