# Schrift `pocket-8x16`

Monospace-Bitmapschrift, Zellen 8×16, normal (`pocket-8x16`) und fett (`pocket-8x16-bold`), im Playdate-Format (`.fnt` + Bildtabelle `…-table-8-16.png`). Bearbeiten: [`../README.md`](../README.md).

## Herkunft

Abgeleitet aus **Terminus Font** von Dimitar Toshkov Zhekov, Copyright (c) 2010, mit dem reservierten Schriftnamen „Terminus Font“. Quelle sind die Konsolenschriften `Uni2-Terminus16.psf.gz` und `Uni2-TerminusBold16.psf.gz` aus dem Ubuntu-Paket `console-setup` (Version 1.226), umgewandelt mit [`tools/tilemap/psf2fnt.py`](../../tools/tilemap/psf2fnt.py).

Änderungen gegenüber dem Original:

- Auswahl von 121 Zeichen: ASCII 32–126, `ÄÖÜäöüß€°„“”‚‘’–—…•·←↑→↓`, das Ersatzzeichen U+FFFD.
- Das Häkchen ✓ (U+2713) fehlt in der Quelle und ist selbst gezeichnet (normal und fett).
- Format: Bildtabelle (1 Bit, Weiß durchsichtig) und `.fnt` statt PSF.

## Lizenz

Die Schrift steht wie das Original unter der **SIL Open Font License, Version 1.1**, Text in [`LICENSE-OFL.txt`](LICENSE-OFL.txt). Sie gilt nur für die Schriftdateien in diesem Ordner, nicht für den übrigen Code des Repos.

Weil „Terminus Font“ ein reservierter Name ist, heißt die geänderte Fassung `pocket-8x16`. Wer sie weitergibt oder ändert, gibt Lizenztext und diese Herkunftsangabe mit und verwendet für eigene Änderungen ebenfalls keinen reservierten Namen.
