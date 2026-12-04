# Vertrag: Tile-Raster (Format `tiles-1`)

**Spec**: [../spec.md](../spec.md) · **Plan**: [../plan.md](../plan.md)

Gemeinsame Schnittstelle aller Pakete von Spec 042. Der Server rendert eine Karte je Kartenprofil zu einem Raster aus Tile-IDs. Geräte mit Tilemap (Web, R1, Playdate) zeichnen nur diese Tiles. Der Bilderrahmen bekommt ein PNG, das der Server aus demselben Raster erzeugt. Wer etwas an diesem Vertrag ändert, erhöht die Formatversion (`tiles-2`).

## 1. Tilemap `pocket`

**Quelle der Wahrheit** ist das HansDither-Projekt „pocket-tilemap“: 16×16-Tiles, Raster 25×15, **Frame 1 enthält alle Tiles**. Der Nutzer bearbeitet Tiles in HansDither. Das Importwerkzeug `tools/tilemap/hansdither.py import` bringt sie ins Repo:

- Bild: `assets/tilemap/pocket-table-8-16.png` = Frame 1 als Bild 400×240, gelesen als Tabelle aus **8×16-Zellen, 50 je Zeile, 15 Zeilen** (750 Zellen). 1 Bit (Schwarz gesetzt, Weiß oder durchsichtig leer).
- Beschreibung: `assets/tilemap/pocket.json` (Namen → Zell-IDs, Zeichen, Farbvarianten). Sie ist für alle Pakete verbindlich. Kein Paket schreibt Zahlen aus der Tilemap fest in den Code, alle lesen `pocket.json`.
- Welche Stelle in Frame 1 was bedeutet, steht in `layout.json` neben dem Export (`assets/hansdither/<projekt>/layout.json`).

### Zell-ID

Eine Zelle ist ein **halbes Tile** (8×16) von Frame 1:

```
Zell-ID n = 2·p + h + 1        p = Zeile·25 + Spalte des Tiles in Frame 1 (ab 0), h = 0 links, 1 rechts
          = cy·50 + cx + 1     (cx, cy) = Zelle im 50×15-Raster
```

- `n` ist zugleich der Index in der Bildtabelle (`imagetable:getImage(n)` auf dem Playdate). Ein HansDither-Tile mit der Nummer `T` (ab 1) hat die Zellen `2T − 1` (links) und `2T` (rechts).
- **`0` ist die leere Zelle** (nur Papier). Es gibt keine Zelle 0 in der Tabelle.
- Icons (16×16) belegen zwei Zellen nebeneinander, große Ziffern (24×48) 3×3 Zellen.
- **Stabilität**: Ab Version 2 der Tilemap behalten vorhandene Tiles ihre Stelle in Frame 1. Neue Tiles kommen nur in freie Felder. So bleiben Zell-IDs gültig, und ein Gerät mit älterer Tilemap zeigt höchstens leere Zellen für neue Glyphs. Wer ein Tile verschiebt, erhöht die Formatversion.

### Tile-ID (16 Bit, im Raster)

```
Bit 15     14 13 12   11 … 0
 0 (frei)  Stil      Zell-ID (0–4095)
```

- `id & 0x0FFF`: Zell-ID. `id >> 12 & 7`: Stil. Bit 15 ist immer 0.
- **Bit 12 = invertiert** auf allen Geräten mit zwei Farben: Papier und Tinte tauschen. `0` ist eine leere Zelle, `0x1000` eine volle Zelle in Tinte.
- Bits 13–14 nutzt nur das Bild mit vier Farben (§ 5). Clients mit zwei Farben werten nur Bit 12 aus. Für Profile mit zwei Farben setzt der Server nur die Stile 0 und 1.

Invertierte Schrift entsteht damit immer über Bit 12, nie über eigene Glyphs. Den Block „fett invertiert“ aus HansDither nutzt der Renderer nicht (§ 1, Bereiche).

### Inhalt von `pocket.json`

```json
{
  "name": "pocket", "version": 2, "image": "pocket-table-8-16.png",
  "cell": [8, 16], "columns": 50, "rows": 15,
  "chars": " !\"#$%&'()*+,-./0123…ÄÖÜäöüß€°„“”‚‘’–—…•·←↑→↓✓�",
  "fonts": {"regular": 101, "bold": 301},
  "glyphs": {"info": [[1, 2]], "rule-mid": [[52]], "digit-0": [[601, 602, 603], [651, 652, 653], [701, 702, 703]], "…": []},
  "icons": ["info", "check", "error", "clock", "file", "git", "web", "question"],
  "styles": {"0": "normal", "1": "invertiert", "…": ""},
  "variants": {"mono": {"0": ["#000000", "#FFFFFF"], "1": ["#FFFFFF", "#000000"]}, "…": {}}
}
```

- `chars`: Zeichen in der Reihenfolge der `.fnt` (`assets/fonts/pocket-8x16.fnt`). Zeichen `chars[i]` hat in Schrift `s` die Zell-ID `fonts[s] + i` (zwei Zeichen je Tile, wie in HansDither). Zeichen außerhalb der Schrift: Grundbuchstabe ohne Akzent (NFD), sonst `U+FFFD`.
- `glyphs`: Name → Zeilen von Zell-IDs (immer eine Liste von Zeilen, auch bei einer Zelle). Die Zahlen oben sind Beispiele, verbindlich ist die Datei.
- `icons`: Icons der Karten-DSL 1–8 (Icon `n` = `icons[n − 1]`).
- `variants`: je Variante und Stil `[Tinte, Papier]` (§ 5).

### Pflicht-Glyphs (Namen, fest für `tiles-1`)

| Name | Zellen | Inhalt |
| --- | --- | --- |
| `info`, `check`, `error`, `clock`, `file`, `git`, `web`, `question` | 2×1 | Icons der DSL 1–8 |
| `box-open`, `box-done`, `box-pending`, `checkmark` | 2×1 | Kästchen offen, erledigt, vorgemerkt; Haken |
| `phase-morning`, `phase-noon`, `phase-evening`, `phase-night` | 2×1 | Tagesphasen |
| `now` | 2×1 | Gerade dran (Sprechblase, Spec 032) |
| `hatch` | 2×1 | Schraffur-Band (linke und rechte Hälfte gleich) |
| `slant` | 2×4 | Schrägkante des Datumsblocks; das Raster nutzt die oberen 3 Zeilen |
| `digit-0` … `digit-9` | 3×3 | große Ziffern aus der fetten Schrift ×3 |
| `rule-top`, `rule-mid`, `rule-bottom` | 1×1 | waagrechte Linie bei y 0, 8 bzw. 15 |
| `dots-1`, `dots-2`, `dots-3` | 1×1 | Termine je Wochentag |
| `frame-tl`, `frame-t`, `frame-tr`, `frame-l`, `frame-r`, `frame-bl`, `frame-b`, `frame-br` | 1×1 | Fensterrahmen, Ecken gerundet |
| `bar-left`, `bar-right`, `bar-0` … `bar-8` | 1×1 | Fortschrittsbalken: Enden und Füllung in Achteln |

Weitere Glyphs (z. B. `frame` als Icon-Vorlage) dürfen in `pocket.json` stehen. Der Renderer nutzt nur die Pflicht-Glyphs und die Schriften `regular` und `bold`.

### Bereiche in Frame 1 (Version 2)

| Tile-Zeile | Inhalt |
| --- | --- |
| 0 | Tiles aus `std` (1–23: Icons, Kästchen, Haken, Phasen, Schraffur, Schrägkante, Gerade dran) an Spalte `n − 1` |
| 1 | neue Glyphs in 8×16: Linien, Punkte, Fensterrahmen, Balken |
| 2–4 | Schrift normal, zwei Zeichen je Tile |
| 6–8 | Schrift fett |
| 9–11 | Schrift fett invertiert (nur zum Ansehen in HansDither, der Renderer nutzt Bit 12) |
| 12–14 | große Ziffern 0–9, je 3×3 Zellen nebeneinander |

Frei sind Zeile 0 ab Spalte 23, der Rest von Zeile 1, die Enden der Zeilen 4, 8 und 11, Zeile 5 und Zeile 12–14 ab Spalte 15. Version 1 (Export vom 29.11.) hatte nur `std` 1–13 und die drei Schriften (fett invertiert in Zeile 10–12). Die eine Verschiebung von Version 1 auf 2 betrifft nur diesen Block, den der Renderer nicht nutzt.

Unterstreichen (`_kursiv_`) und Durchstreichen (erledigt) gibt es in `tiles-1` nicht: `_kursiv_` wird normal gesetzt, Erledigtes zeigt `box-done`. Eigene Schriftblöcke dafür kosten je 61 Tiles und kämen als neue Tilemap-Version (siehe spec.md, offene Punkte).

## 2. Raster (Wire-Format)

JSON, ein Raster je Karte, Fassung und Profil:

```json
{
  "v": 1, "w": 50, "h": 15,
  "t": [4096, 4096, 4096, "… (gekürzt; genau w·h Zahlen) …"],
  "f": [
    {"y": 9, "x": 0, "w": 50, "a": {"action": "check", "item": "t1"},
     "p": [[0, 9, 25], [1, 9, 26], [48, 9, 7], [49, 9, 8]]}
  ],
  "st": [14, 0, 36],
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

**Fokusziel**: `y`, `x`, `w` = Zeile und Spannweite. Dazu genau eins von:

- `a`: Interaktion, die der Client unverändert an `POST /interaction` schickt (`action` `check`, `uncheck` oder `choose`, dazu `item` bzw. `value`). `p` (optional) = Vormerkung: Zellen `[x, y, id]` im Raster des Fokusziels (Basis bzw. Fenster), die der Client nach dem Senden sofort setzt, bis eine neue Fassung kommt (Spec 006, FR-016).
- `close: true`: Fenster schließen („Zurück“ auf Geräten ohne Zurück-Taste, R1). Seit Spec 052 auch für eine Auswahl der Karte mit `action: "close"` (z. B. „Okay“ der Quittung); dann entfällt die Zeile „Zurück“. Das Format bleibt gleich.

Ein Aktionen-Overlay gibt es nicht mehr (Entscheidung des Nutzers vom 01.12.): A bzw. die Seitentaste auf einem To-do schickt `check`, auf einem erledigten bzw. vorgemerkten `uncheck`.

**Client-Regeln** (Web, R1, Playdate):

1. Zeichnen: jede Zelle als Zelle `id & 0x0FFF` der Tabelle an `(x·8, y·16)` plus Rasterversatz (§ 4), Tinte und Papier aus der Farbvariante; bei Bit 12 vertauscht. Zell-ID 0 = nur Papier (bei Bit 12 nur Tinte).
2. Fokus ist **lokal**: Der fokussierte Bereich wird mit `id ^ 0x1000` gezeichnet. Kommt eine neue Fassung, bleibt der Fokus auf dem Ziel mit gleichem `a.item` bzw. `a.value`, sonst auf derselben Stelle (begrenzt).
3. Aktivieren (A, Taste, Klick) auf einem Fokusziel: bei `a` Interaktion senden mit `{"id": <neu>, "card": <id der Karte>, …a}`, dann `p` anwenden; `choose` schließt ein Fenster. Bei `close` das Fenster schließen und `{"id": <neu>, "card": <id>, "action": "close"}` senden (Spec 045; nach `choose` nicht nötig, der Server schließt mit).
4. Fenster liegen über dem Basisraster, zentriert in der Fläche aus § 4. Scrollen nur zeilenweise und nur, wenn `h` größer ist als die sichtbaren Zeilen. Die Zeilen aus `fix` bleiben stehen.
5. Eigener Text des Clients (Status im Feld `st`, Leerlauf, Kopplung, „Server zu alt“) entsteht nur über die Schrift-Glyphs aus `pocket.json` (`fonts.regular` bzw. `fonts.bold` + Stelle in `chars`), nie mit einer Systemschrift. Einzige Ausnahme: der Hinweis „Lade …“, solange die Tilemap noch nicht geladen ist (Web, R1).

## 3. Auslieferung

**Formatweiche**: Ein neuer Client sendet `X-PDC-Format: tiles-1` (bei `/events` auch als `?format=tiles-1`). Der Server antwortet dann mit Hüllen statt Karten und setzt `X-PDC-Format: tiles-1`. Ohne den Kopf bleibt alles wie bisher (Karten-JSON mit Rückfall-`elements`), damit alte Playdate-Builds weiterlaufen. Fehlt der Antwortkopf, zeigt ein neuer Client „Server zu alt“.

**Profil**: im Kartenverteiler aus `geraete.profil`; ohne Kartenverteiler `playdate-400x240`, abweichend nur über `X-PDC-Profil` (Web-Vorschau, Profilname aus § 4). Ein Client mit vier Farben (Web-Vorschau PicPak) wertet die Stile nach § 5 aus.

`GET /inbox?since=…&limit=…` mit `X-PDC-Format: tiles-1`:

```json
{
  "cards": [
    {"id": 812, "key": "heute-2026-12-01", "ansicht": "basis", "r": {"v": 1, "w": 50, "h": 15, "t": ["…"]}},
    {"id": 815, "key": "eingang-ab12", "job": "ab12", "ansicht": "fenster", "r": {"v": 1, "w": 46, "h": 9, "t": ["…"], "fix": [2, 2]}}
  ],
  "next": 815,
  "bestand": [812, 815]
}
```

- Hülle: `id` (Fassung, `seq`), `key`, `job` (falls vorhanden), `ansicht`, `r` (Raster). Sonst nichts.
- `ansicht`: `basis` = Tageskarte, `fenster` = alles andere. Ein Fenster ist eine zweite Ansicht über der Basis (Spec 033); `choices` stehen darin als Zeilen.
- `bestand` (Spec 044): gültige `id`s des Geräts; Hüllen mit anderer `id` verwirft der Client (Vertrag in `specs/023-kartenverteiler/contracts/geraete-api.md`).
- `/events` (SSE): je Ereignis `card` eine Hülle wie oben, Ereignis `bestand` mit `{"ids": […]}` (Spec 044). Entfernen-Ereignisse und Cursor bleiben, wie sie sind.
- `POST /interaction`: unverändert; 410 = Karte gelöscht, verwerfen (Spec 044).
- Caching: Der Server rendert je `(seq, profil, format)` einmal und hält das Ergebnis im Speicher (LRU). Es gibt keinen neuen Endpunkt und kein ETag. Die Auslieferung läuft über den Cursor; ETag bleibt nur beim Bild des Rahmens (Spec 039).

## 4. Profile

| Profil | Bildschirm | Raster | Versatz (px) | Fenster (Zellen, Lage) | Farbvariante |
| --- | --- | --- | --- | --- | --- |
| `playdate-400x240` (Playdate, Web) | 400×240 | 50×15 | 0, 0 | 46×13 ab (2, 1) | `mono` |
| `r1-240x282` | 240×282 | 30×17 | 0, 5 | 28×15 ab (1, 1) | `r1` |
| `picpak-400x300` | 400×300 | 46×17 | 16, 14 | keine | `picpak-rot`, `picpak-gelb` |
| `g1-576x136` (Even Realities G1, Spec 050) | 576×136 | 72×8 sichtbar, Tageskarte 72×16 | 0, 4 | 72×8 ab (0, 0) | `mono` |

Den Rand außerhalb des Rasters füllt das Papier der Variante. Ein Fenster hat die volle Breite aus der Tabelle und so viele Zeilen, wie sein Inhalt braucht; ist es niedriger, steht es mittig in der Fläche, ist es höher, scrollt es. Im Profil ohne Fenster (PicPak) wird jede Karte ganzflächig als Basis gerendert.

**G1 (Spec 050):** Die Brille zeigt 8 Zeilen zu 72 Zellen (128 px, oben und unten je 4 px Rand). Ein Raster darf höher sein als 8 Zeilen: Die **Tageskarte ist immer 16 Zeilen hoch** (zwei Seiten zu 8), Fenster so hoch wie ihr Inhalt. Der Client zeigt 8 Zeilen auf einmal und **blättert seitenweise** (Wischen auf dem Bügel bzw. links/rechts); bei Fenstern bleiben die Zeilen aus `fix` stehen, der Rest blättert. Seite 1 der Tageskarte ist zum Draufschauen gebaut (Kopfzeile mit Datum, Stempel, Thema und Phase; „Gerade dran“ als ein Satz; drei Termine, beim nächsten ist nur die Uhrzeit markiert; drei To-dos), Seite 2 bringt die Woche, weitere drei Termine und To-dos und die Fußzeile mit `st` (Zeile 15). Die Zeilen sind fest, nichts rückt nach. **Polarität:** Die Brille hat nur leuchtende und dunkle Pixel; leuchtend ist die **Tinte** der Variante `mono` (im PNG schwarz), dunkel das Papier. Ein Client, der aus dem PNG der Vorschau oder aus `to_png` ein Bild für die Brille macht, invertiert es also; wer selbst aus der Tilemap setzt, setzt gesetzte Pixel der Zelle als leuchtend und tauscht bei Bit 12. `to_png(r, full=True)` bzw. `?ganz=1` an der Vorschau liefert das Bild mit allen Zeilen (576×264 für die Tageskarte).

## 5. Farbvarianten und Stile

`pocket.json`, Feld `variants`: je Variante und Stil `[Tinte, Papier]`.

| Stil | Bits 14–12 | Bedeutung | `mono` | `r1` | `picpak-rot` | `picpak-gelb` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `000` | normal | Schwarz auf Weiß | Schwarz auf `#FF4F00` | Schwarz auf Weiß | Schwarz auf Weiß |
| 1 | `001` | invertiert | Weiß auf Schwarz | `#FF4F00` auf Schwarz | Weiß auf Schwarz | Weiß auf Schwarz |
| 2 | `010` | Akzent | wie 0 | wie 0 | Rot auf Weiß | Schwarz auf Weiß |
| 3 | `011` | Akzentfläche | wie 1 | wie 1 | Weiß auf Rot | Weiß auf Schwarz |
| 5 | `101` | markiert | wie 1 | wie 1 | Schwarz auf Gelb | Schwarz auf Gelb |
| 7 | `111` | heute | wie 1 | wie 1 | Weiß auf Rot | Schwarz auf Gelb |

Stile 4 und 6 sind reserviert. Mit zwei Farben gilt immer „Bit 12 = invertiert“, darum stimmen die Spalten `mono` und `r1` mit der Regel aus § 1 überein. Der Server bildet für Profile mit zwei Farben jeden Stil `s` auf `s & 1` ab.

## 6. Python-Schnittstelle (Server, Paket B ↔ C)

Modul `server/tileraster/` (importierbar wie heute `picpak`, auch aus `karten/`; nur Standardbibliothek, Pillow nur in `to_png`):

```python
from tileraster import render, to_wire, to_png, ansicht, variant_for, PROFILES

r = render(card, "playdate-400x240", stamp="", window=None)  # Raster; card None → Leerlauf
to_wire(r)                       # dict nach § 2
to_png(r, "picpak-rot")          # PNG in Bildschirmgröße inkl. Rand, Palette der Variante
ansicht(card)                    # "basis" | "fenster"
variant_for("picpak-400x300", "gelb")  # Farbvariante zu Profil und Theme → "picpak-gelb"
```

- `render` ist rein: gleiche Karte, gleiches Profil, gleicher `stamp` → gleiches Raster. Eine geprüfte Karte (`cards.validate_card`) wirft nie einen Fehler, auch ungeprüfte Karten werfen nicht.
- `window=None`: Fenster, wenn `ansicht(card) == "fenster"` und das Profil Fenster hat. `window=False` erzwingt ganzflächig.
- `to_png` ersetzt `picpak.render_png`: `to_png(render(card, "picpak-400x300", stamp=…), variant_for("picpak-400x300", theme))`.
