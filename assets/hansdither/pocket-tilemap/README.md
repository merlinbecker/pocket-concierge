# HansDither-Projekt „pocket-tilemap“

Quelle der Tilemap `pocket` (Spec 042). Der Nutzer bearbeitet die Tiles in HansDither, `tools/tilemap/hansdither.py import` macht daraus `assets/tilemap/pocket-table-8-16.png` und `pocket.json`.

- `sheet.pdi`: Tiles zu 16×16 (Playdate-Bildformat, 1 = weiß), 25 Tiles je Zeile, Tile 1 weiß, Tile 2 schwarz
- `frames.json`: Format HansDither 1.1, Raster 25×15; **Frame 1 = alle Tiles der Tilemap**, Frames 2–7 = Vorschauen der Kartentypen
- `layout.json`: was wo in Frame 1 liegt (gehört zum Repo, nicht zu HansDither)
- `frame1-vorschau.png`: Frame 1 als PNG zum Ansehen

## Version 2 (01.12.2026)

Erzeugt mit `hansdither.py export` aus dem Export vom 29.11. (Version 1, siehe Git-Geschichte). **Noch nicht in HansDither hochgeladen**; das übernimmt der Nutzer. Ergänzt:

| Tile-Zeile | Inhalt |
| --- | --- |
| 0 | std 1–13 wie bisher, neu 14–23: Phasen, Schraffur, Schrägkante (4 Teile), Gerade dran |
| 1 | neu in 8×16: Linien oben/Mitte/unten, Punkte 1–3, Fensterrahmen (8), Balken (Enden und Füllung 0–8) |
| 2–4 | Schrift normal, zwei Zeichen je Tile (unverändert) |
| 6–8 | Schrift fett (unverändert) |
| 9–11 | Schrift fett invertiert (eine Zeile höher als in Version 1) |
| 12–14 | große Ziffern 0–9 aus std, je 3×3 halbe Tiles |

Nach dem nächsten Bearbeiten: Projekt aus HansDither exportieren (`/sync/sheet`, `/sync/frames`), `sheet.pdi` und `frames.json` hier ersetzen, `layout.json` behalten, dann `python3 tools/tilemap/hansdither.py import` und `python3 tools/tilemap/check.py`. Tiles nicht verschieben, neue nur in freie Felder (Vertrag § 1).
