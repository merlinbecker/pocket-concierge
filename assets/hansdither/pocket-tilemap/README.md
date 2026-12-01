# HansDither-Projekt „pocket-tilemap“ (Export)

Stand des gemeinsam in HansDither erarbeiteten Projekts (Spec 011 der Bau-Rolle, getestet am 29.11.2026), unverändert aus dem HansDither-Backend exportiert (`/sync/sheet`, `/sync/frames`). Quelle der Tilemap für Spec 042.

- `sheet.pdi`: 512 Tiles zu 16×16 (Playdate-Bildformat, 1 = weiß), 25 Tiles je Zeile
- `frames.json`: Format HansDither 1.1, Raster 25×15; Frame 1 = alle Tiles (Icons, Schrift normal, fett, fett invertiert; je zwei Zeichen pro Tile), Frames 2–7 = Vorschauen der Kartentypen
- `frame1-vorschau.png`: Frame 1 als PNG zum Ansehen

Befund 01.12.: Frame 1 entspricht den Assets von damals; Tiles, die seither in `assets/tilemap/std-table-16-16.png` dazukamen (Phasen, Schraffur, Schrägkante, „Gerade dran“, große Ziffern), fehlen hier noch.
