# Vertrag: Tile-Raster (Format `tiles-1`)

**Spec**: [../spec.md](../spec.md) · **Plan**: [../plan.md](../plan.md)

Gemeinsame Schnittstelle aller Pakete von Spec 042. Der Server rendert eine Karte je Kartenprofil zu einem Raster aus Tile-IDs. Geräte mit Tilemap (Web, R1, Playdate) zeichnen nur diese Tiles. Der Bilderrahmen bekommt ein PNG, das der Server aus demselben Raster erzeugt. Wer etwas an diesem Vertrag ändert, erhöht die Formatversion (`tiles-2`).

## 1. Tilemap `pocket`

- Bild: `assets/tilemap/pocket-table-8-16.png`, Zellen **8×16**, 32 Zellen je Zeile, 1 Bit (Schwarz gesetzt, Weiß oder durchsichtig leer). Zelle `n` (ab 1, Playdate-Zählung) zeigt das Glyph `g = n − 1`.
- Beschreibung: `assets/tilemap/pocket.json` (Namen → Glyph, Zeichentabelle, Farbvarianten). Die Werte unten sind verbindlich, `pocket.json` muss sie wiedergeben.

### Tile-ID (16 Bit)

```
Bit 15     14 13 12   11 … 0
 0 (frei)  Stil      Glyph (0–4095)
```

- `id & 0x0FFF`: Glyph. `id >> 12 & 7`: Stil. Bit 15 ist immer 0.
- **Bit 12 = invertiert** auf allen Geräten mit zwei Farben: Papier und Tinte tauschen. `0` ist eine leere Zelle, `0x1000` eine volle Zelle in Tinte.
- Bits 13–14 nutzt nur das Bild mit vier Farben (§ 5). Clients mit zwei Farben werten nur Bit 12 aus und ignorieren 13–14. Für Profile mit zwei Farben setzt der Server nur die Stile 0 und 1.

### Glyph-Bereiche

| Glyph | Inhalt |
| --- | --- |
| `0x000` | leer |
| `0x001–0x0FF` | Grafik (Tabelle unten), frei Gebliebenes ist reserviert |
| `0x100 + i` | Schrift normal, `i` = Stelle in `pocket-8x16.fnt` (0 = Leerzeichen) |
| `0x180 + i` | normal, unterstrichen (Linie bei y 14) |
| `0x200 + i` | normal, durchgestrichen (Linie bei y 9) |
| `0x280 + i` | fett |
| `0x300 + i` | fett, unterstrichen |
| `0x380 + i` | fett, durchgestrichen |

Zeichen außerhalb der Schrift: Grundbuchstabe ohne Akzent (NFD), sonst `U+FFFD`. Für ASCII 32–126 gilt `i = Zeichencode − 32`. Die übrigen Zeichen folgen in der Reihenfolge der `.fnt` (`pocket.json`, Feld `chars`).

### Grafik-Glyphs (fest für `tiles-1`)

Grafiken mit 16×16 Pixeln sind **zwei Glyphs** nebeneinander (links, rechts).

| Glyph | Name |
| --- | --- |
| `0x01`–`0x10` | Icons der DSL 1–8 (info, check, error, clock, file, git, web, question): Icon `n` → `2n−1` links, `2n` rechts |
| `0x11`/`0x12` | box-open |
| `0x13`/`0x14` | box-done |
| `0x15`/`0x16` | box-pending |
| `0x17`/`0x18` | checkmark |
| `0x19`/`0x1A`, `0x1B`/`0x1C`, `0x1D`/`0x1E`, `0x1F`/`0x20` | phase-morgen, -mittag, -abend, -nacht |
| `0x21`/`0x22` | now (Sprechblase, Spec 032) |
| `0x23` | hatch (Schraffur-Band) |
| `0x24`–`0x29` | slant: Schrägkante des Datumsblocks, 2×3, zeilenweise (`24 25 / 26 27 / 28 29`) |
| `0x2A`, `0x2B`, `0x2C` | rule-top (y 0), rule-mid (y 8), rule-bottom (y 15) |
| `0x2D`, `0x2E` | vrule-right (x 7), vrule-left (x 0) |
| `0x2F` | bullet (Listenpunkt) |
| `0x30`–`0x32` | dots-1, dots-2, dots-3 (Termine je Wochentag) |
| `0x33`–`0x3A` | frame-tl, -t, -tr, -l, -r, -bl, -b, -br (Fensterrahmen, Ecken gerundet) |
| `0x3B`, `0x3C`, `0x3D` | bar-left, bar-right, bar-empty |
| `0x3E`–`0x45` | bar-1 … bar-8 (Füllung in Achteln, bar-8 voll) |
| `0x50 + 9·d + k` | große Ziffer `d` (0–9), 24×48 aus der fetten Schrift, `k` = 0–8 zeilenweise 3×3 |

## 2. Raster (Wire-Format)

JSON, ein Raster je Karte, Fassung und Profil:

```json
{
  "v": 1, "w": 50, "h": 15,
  "t": [4096, 4176, 4177, 4178, 4096, "… (gekürzt; genau w·h Zahlen) …"],
  "f": [
    {"y": 9, "x": 0, "w": 50, "a": {"action": "check", "item": "t1"},
     "p": [[1, 9, 21], [2, 9, 22], [47, 9, 7], [48, 9, 8]]}
  ],
  "st": [14, 1, 32],
  "fix": [0, 0]
}
```

| Feld | Pflicht | Bedeutung |
| --- | --- | --- |
| `v` | ja | `1` |
| `w`, `h` | ja | Breite und Höhe in Zellen |
| `t` | ja | `w·h` Tile-IDs, zeilenweise von links oben |
| `f` | nein | Fokusziele (nur interaktive Profile), Reihenfolge = Fokusreihenfolge |
| `st` | nein | `[y, x, n]`: Feld für den Gerätestatus, n Zellen ab (x, y) |
| `fix` | nein | `[oben, unten]`: Zeilen, die beim Scrollen stehen bleiben; Standard `[0, 0]` |

**Fokusziel**: `y`, `x`, `w` = Zeile und Spannweite. `a` = Interaktion, die der Client unverändert an `POST /interaction` schickt (`action` `check`, `uncheck` oder `choose`, dazu `item` bzw. `value`). `p` (optional) = Vormerkung: Zellen `[x, y, id]`, die der Client nach dem Senden sofort setzt, bis eine neue Fassung kommt (Spec 006, FR-016).

**Client-Regeln** (Web, R1, Playdate):

1. Zeichnen: jede Zelle als Glyph `id & 0x0FFF` an `(x·8, y·16)` plus Rasterversatz (§ 4), Tinte und Papier aus der Farbvariante; bei Bit 12 vertauscht.
2. Fokus ist **lokal**: Der fokussierte Bereich wird mit `id ^ 0x1000` gezeichnet. Kommt eine neue Fassung, bleibt der Fokus auf dem Ziel mit gleichem `a.item` bzw. `a.value`, sonst auf derselben Stelle (begrenzt).
3. Aktivieren (A, Taste, Klick) auf einem Fokusziel: Interaktion senden mit `{"id": <neu>, "card": <id der Karte>, …a}`, dann `p` anwenden. `choose` schließt ein Fenster.
4. Scrollen nur zeilenweise und nur, wenn `h` größer ist als die sichtbaren Zeilen. Die Zeilen aus `fix` bleiben stehen.
5. Eigener Text des Clients (Status im Feld `st`, Leerlauf, Kopplung, „Server zu alt“) entsteht nur über die Schrift-Glyphs `0x100 + i` bzw. `0x280 + i`, nie mit einer Systemschrift. Einzige Ausnahme: der Hinweis „Lade …“, solange die Tilemap noch nicht geladen ist (Web, R1).

## 3. Auslieferung

**Formatweiche**: Ein neuer Client sendet `X-PDC-Format: tiles-1` (bei `/events` auch als `?format=tiles-1`). Der Server antwortet dann mit Hüllen statt Karten und setzt `X-PDC-Format: tiles-1`. Ohne den Kopf bleibt alles wie bisher (Karten-JSON mit Rückfall-`elements`), damit alte Playdate-Builds weiterlaufen. Fehlt der Antwortkopf, zeigt ein neuer Client „Server zu alt“.

**Profil**: im Kartenverteiler aus `geraete.profil`; ohne Kartenverteiler `playdate-400x240`, abweichend nur über `X-PDC-Profil` (Web-Vorschau, Profilname aus § 4). Ein Client mit vier Farben (Web-Vorschau PicPak) wertet die Stile nach § 5 aus.

`GET /inbox?since=…&limit=…` mit `X-PDC-Format: tiles-1`:

```json
{
  "cards": [
    {"id": 812, "key": "heute-2026-12-01", "ansicht": "basis", "r": {"v": 1, "w": 50, "h": 15, "t": ["…"]}},
    {"id": 815, "key": "eingang-ab12", "job": "ab12", "ansicht": "fenster", "r": {"v": 1, "w": 46, "h": 13, "t": ["…"], "fix": [2, 2]}}
  ],
  "next": 815
}
```

- Hülle: `id` (Fassung, `seq`), `key`, `job` (falls vorhanden), `ansicht` (`basis` = Tageskarte, `fenster` = alles andere, Spec 033), `r` (Raster). Sonst nichts.
- `/events` (SSE): je Ereignis `card` eine Hülle wie oben. Entfernen-Ereignisse und Cursor bleiben, wie sie sind.
- `POST /interaction`: unverändert.
- Caching: Der Server rendert je `(seq, profil, format)` einmal und hält das Ergebnis im Speicher (LRU). Es gibt keinen neuen Endpunkt und kein ETag. Die Auslieferung läuft über den Cursor; ETag bleibt nur beim Bild des Rahmens (Spec 039).

## 4. Profile

| Profil | Bildschirm | Raster | Versatz (px) | Fenster (Zellen, Lage) | Farbvariante |
| --- | --- | --- | --- | --- | --- |
| `playdate-400x240` (Playdate, Web) | 400×240 | 50×15 | 0, 0 | 46×13 ab (2, 1) | `mono` |
| `r1-240x282` | 240×282 | 30×17 | 0, 5 | 28×15 ab (1, 1) | `r1` |
| `picpak-400x300` | 400×300 | 46×17 | 16, 14 | keine | `picpak-rot`, `picpak-gelb` |

Den Rand außerhalb des Rasters füllt das Papier der Variante. Ein Fenster liegt über dem Basisraster; es ist höchstens so groß wie in der Tabelle und wird darin zentriert. Ist es höher, scrollt es.

## 5. Farbvarianten und Stile

`pocket.json`, Feld `variants`: je Variante `ink`, `paper` und für vier Farben die Paare der Stile.

| Stil | Bits 14–12 | Bedeutung | `mono` | `r1` | `picpak-rot` | `picpak-gelb` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `000` | normal | Schwarz auf Weiß | Schwarz auf `#FF4F00` | Schwarz auf Weiß | Schwarz auf Weiß |
| 1 | `001` | invertiert | Weiß auf Schwarz | `#FF4F00` auf Schwarz | Weiß auf Schwarz | Weiß auf Schwarz |
| 2 | `010` | Akzent | wie 0 | wie 0 | Rot auf Weiß | Schwarz auf Weiß |
| 3 | `011` | Akzentfläche | wie 1 | wie 1 | Weiß auf Rot | Weiß auf Schwarz |
| 5 | `101` | markiert | wie 1 | wie 1 | Schwarz auf Gelb | Schwarz auf Gelb |
| 7 | `111` | heute | wie 1 | wie 1 | Weiß auf Rot | Schwarz auf Gelb |

Stile 4 und 6 sind reserviert. Mit zwei Farben gilt immer „Bit 12 = invertiert“, darum stimmen die Spalten `mono` und `r1` mit der Regel aus § 1 überein.

## 6. Python-Schnittstelle (Server, Paket B ↔ C)

Modul `server/tileraster/` (importierbar wie heute `picpak`, auch aus `karten/`):

```python
from tileraster import render, to_wire, to_png, ansicht, PROFILES

r = render(card, "playdate-400x240", stamp="", window=None)  # Raster; card None → Leerlauf
to_wire(r)                       # dict nach § 2
to_png(r, "picpak-rot")          # PNG in Bildschirmgröße inkl. Rand, Palette der Variante
ansicht(card)                    # "basis" | "fenster"
```

- `render` ist rein: gleiche Karte, gleiches Profil, gleicher `stamp` → gleiches Raster. Eine geprüfte Karte (`cards.validate_card`) wirft nie einen Fehler.
- `window=None`: `fenster` aus `ansicht(card)`. Ein Fenster rendert in Fenstergröße mit Rahmen, Titelzeile und Auswahl-Zeilen als Fokusziele.
- `to_png` ersetzt `picpak.render_png`: `to_png(render(card, "picpak-400x300", stamp=…), "picpak-" + theme)`.
