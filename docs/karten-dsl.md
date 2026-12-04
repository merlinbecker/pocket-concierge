# Karten-DSL (Version 1, Stand 1.10)

Der Agent beschreibt jede Antwort als kleine Szene in JSON. Er liefert Daten, keine Pixel: Der Server prüft die Karte und rendert sie je Kartenprofil. Seit 1.3 gibt es **Layout-Karten**: Für die Tageskarte „Heute“ (seit 1.9 am Abend mit Abschluss) schickt der Agent nur Daten, der Renderer setzt ein festes Layout (siehe [Layout-Karten](#layout-karten-ab-13)). Seit 1.4 gibt es mehrere **Kartenprofile**, darunter `picpak-400x300` für einen E-Ink-Bilderrahmen (siehe [Kartenprofile](#kartenprofile-ab-14)). Seit Spec 042 (ohne Formatänderung der DSL) rendert **ein Renderer im Server** (`server/tileraster/`) jede Karte je Profil zu einem **Tile-Raster** aus der Tilemap `pocket`; Geräte setzen nur noch Tiles, und das Bild des Bilderrahmens entsteht aus demselben Raster (siehe [Darstellung: Tile-Raster](#darstellung-tile-raster-ab-19)). `choices` sind dort Zeilen in einem Fenster, To-dos werden direkt abgehakt; ein Aktionen-Overlay gibt es nicht mehr. Unbekannte Elementtypen werden übersprungen, damit ältere Clients nicht abstürzen.

## Aufbau einer Karte

```json
{
  "v": 1,
  "title": "Build fertig",
  "kind": "result",
  "tileset": "std",
  "elements": [
    {"t": "icon", "tile": 3},
    {"t": "text", "s": "*Tests: 12/12*"},
    {"t": "bar", "value": 0.8, "label": "Coverage"},
    {"t": "list", "items": ["demo-seite online", "3 Dateien geändert"]}
  ],
  "choices": [
    {"label": "Deployen", "value": "deploy"},
    {"label": "Später", "value": "later"}
  ]
}
```

Der Server ergänzt `id`, `job` und `ts`.

## Felder

| Feld | Pflicht | Bedeutung |
| --- | --- | --- |
| `v` | ja | Version, aktuell `1` |
| `title` | ja | Max. 30 Zeichen |
| `kind` | nein | `status`, `result`, `question`, `error` – steuert das Icon im Kopf |
| `tileset` | nein | Name oder Hash eines Tilesets, Standard `std`; im Tile-Raster ohne Wirkung (immer Tilemap `pocket`) |
| `key` | nein | Kartenschlüssel, `[A-Za-z0-9_.:-]`, max. 64 Zeichen. Eine neue Karte mit demselben Schlüssel ersetzt die alte (z. B. `todos-2026-11-28`) |
| `topic` | nein | Thema, max. 24 Zeichen, z. B. `todos`, `kalender`, `projekt` |
| `elements` | ja | Liste von Elementen, von oben nach unten gesetzt (bei Layout-Karten erzeugt sie der Server) |
| `layout` | nein | Ab 1.3: `day` = festes Layout aus den Daten in `day`; andere Werte entfallen. `day-summary` (1.3 bis 1.8) wird ab 1.9 als `day` in Phase `abend` übernommen (Hinweis im Prüfbericht) |
| `day` | bei `layout` | Ab 1.3: Daten der Layout-Karte, siehe [Layout-Karten](#layout-karten-ab-13) |
| `choices` | nein | Max. 4 Auswahlmöglichkeiten, je `label` (max. 24 Zeichen) und `value`; die Antwort-Vorlagen der Karte. Im Tile-Raster Zeilen am Ende des Fensters (Fokusziele, A wählt); im Altformat Aktionen im Overlay (ab 1.2). Optional `action: "close"` (ab 1.10): Die Auswahl schließt nur das Fenster, wie „Zurück“, und geht an niemanden weiter (z. B. „Okay“ der Quittung, Spec 052); die Zeile „Zurück“ entfällt dann |

## Elementtypen

| `t` | Felder | Darstellung |
| --- | --- | --- |
| `text` | `s` | Textzeile, `*fett*` und `_kursiv_` wie im Playdate-Textsystem |
| `list` | `items` | Aufzählung, max. 6 Einträge |
| `icon` | `tile` | Ein 16×16-Tile aus dem Tileset |
| `bar` | `value` (0–1), `label` | Fortschrittsbalken |
| `kv` | `k`, `val` | Schlüssel links, Wert rechts |
| `sep` | – | Trennlinie |
| `checklist` | `items`: Liste aus `{"id", "s", "done"}` | Abhakbare Einträge, max. 6; ↑↓ fokussiert einen Eintrag, A hakt direkt ab, ein zweites A macht ihn wieder offen (Tile-Raster; im Altformat über die Aktionen, ab 1.2); Abhaken wird sofort „vorgemerkt“ angezeigt und als Interaktion gesendet (ab 1.1, ältere Clients überspringen es) |
| `image` | `hash`, `w`, `h` | 1-Bit-Bitmap aus dem Asset-Service (ab V2) |
| `anim` | `tiles`, `fps` | Tile-Folge als Animation (ab V2) |

Ohne `x`/`y` setzt der Renderer die Elemente untereinander. Mit `x`/`y` positioniert er absolut.

## Prüfung durch den Server

Jede Karte läuft durch den Adapter „Kartenprofil 400×240“ (`server/cards.py`), bevor ein Gerät sie sieht:

| Grenze | Wert | Bei Verstoß |
| --- | --- | --- |
| Version `v` | 1 | fehlt → 1; andere → Textkarte |
| Titel | 30 Zeichen | gekürzt mit „…“; fehlt → „Antwort“ |
| `kind` | `status`, `result`, `question`, `error` | sonst `result` |
| Text je Element | 120 Zeichen | gekürzt; Steuerzeichen, Emojis und unpaarige `*`/`_` entfernt |
| Listen, Checklisten | 6 Einträge à 40 Zeichen | Liste: „… und N weitere“ |
| Elemente je Karte | 12 | Rest entfällt |
| Auswahlen | 4 | Rest entfällt; fehlt `value` → `label`; keine Auswahl → „OK“ (außer `status`) |
| Karten je Antwort | 5 | Rest entfällt, letzte Karte bekommt „Mehr“ |

Was nicht als Karte taugt (kein JSON, abgeschnitten, leer), wird zur Textkarte; jede Reparatur steht im Protokoll.

## Darstellung: Tile-Raster (ab 1.9)

Ohne Formatänderung der DSL (Spec 042). Verbindlich ist der Vertrag [`specs/042-tilemap-raster/contracts/tile-raster.md`](../specs/042-tilemap-raster/contracts/tile-raster.md) (Format `tiles-1`); hier steht, was der Agent und wer Karten liest davon wissen muss.

- **Ein Renderer**: `server/tileraster/` macht aus Karte und Profil ein Raster aus Zellen zu 8×16. Jede Zelle ist eine Tile-ID: Zell-ID in der Tilemap `pocket` (12 Bit, `0` = leer) plus Stil (Bit 12 = invertiert, Bits 13–14 nur für vier Farben). Schrift, Icons, Kästchen, Linien, Fensterrahmen und große Ziffern sind Glyphs dieser einen Tilemap; kein Gerät zeichnet Schrift oder Formen daran vorbei.
- **Basis und Fenster**: Die Tageskarte ist die **Basis** (volles Raster des Profils). Jede andere Karte ist ein **Fenster** über der Basis, vom Server mit Rahmen, Titelzeile (invertiert, Icon der Art) und Fußzeile gerendert, höchstens 64 Zeilen. Ist ein Fenster höher als der Bildschirm, scrollt das Gerät zeilenweise; Titel und Fußzeile bleiben stehen. Der Bilderrahmen hat keine Fenster: Dort wird jede Karte ganzflächig gerendert.
- **Fokusziele**: Jedes To-do (Tageskarte, `checklist`) und jede `choices`-Zeile ist ein Fokusziel. Es trägt die fertige Interaktion (`check`, `uncheck` bzw. `choose` mit `value`) und die Zellen der Vormerkung. Das Gerät bewegt den Fokus selbst (invertiert die Zeile), schickt beim Aktivieren die Interaktion unverändert an `POST /interaction` und setzt die Vormerkung sofort, auch offline.
- **Kein Aktionen-Overlay**: A bzw. die Seitentaste hakt ein To-do direkt ab, ein zweiter Druck auf ein erledigtes oder vorgemerktes macht es wieder offen. `choices` stehen als Zeilen `‹ Label ›` am Ende des Fensters; eine Auswahl sendet `choose` und schließt das Fenster. B (R1: eigenes Fokusziel „Zurück“) schließt ein Fenster ohne Auswahl. Eine Auswahl mit `action: "close"` ist ein Fokusziel `close` wie „Zurück“ und ersetzt diese Zeile (Spec 052).
- **Text**: `*fett*` setzt die fette Schrift, `_kursiv_` wird normal gesetzt; Erledigtes zeigt das Kästchen „erledigt“ statt Durchstreichen. Zeichen außerhalb der Schrift erscheinen ohne Akzent oder als `U+FFFD`.
- **Formatweiche**: Ein Gerät, das Raster versteht, sendet `X-PDC-Format: tiles-1` und bekommt Hüllen (`id`, `key`, `job`, `ansicht`, Raster `r`) statt Karten. Ohne den Kopf liefert der Server weiter Karten-JSON mit Rückfall-`elements` (**Altformat**). Für den Agenten ändert sich nichts.

| Taste | Playdate (ab Version 0.5) | R1 | Web |
| --- | --- | --- | --- |
| Fokus | ▲ ▼, Kurbel; läuft um | Rad, läuft um | ↑ ↓ |
| Aktivieren (abhaken, wählen) | A kurz | Seitentaste | A oder Enter, Klick |
| Fenster schließen | B kurz | Fokusziel „Zurück“ bzw. lang drücken | B, Escape |
| Sprechen | B halten startet, B beendet (ab 0.6, Spec 047) | wie bisher | Leertaste halten |

### Altformat: Aktionen-Overlay (bis zur Umstellung aller Geräte)

Clients, die noch Karten-JSON zeichnen – Playdate-Builds vor 0.5 und Web oder R1 gegen einen Server ohne `tiles-1` –, zeigen `choices` und das Abhaken weiter in einem Overlay „Aktionen“ (Spec 012): A öffnet es, ein ausgewählter Checklisten-Eintrag ist vorgewählt (Abhaken = A, A), B schließt. Layout-Karten zeigen alte Playdate-Builds über ihre Rückfall-`elements`. Das Altformat mit Overlay, `server/web/render.js`, `server/picpak.py` und `playdate/source/renderer.lua` entfällt, wenn kein Gerät mehr ohne `tiles-1` abruft und der Nutzer zustimmt (Paket G).

Die Web-UI skaliert die Karte auf die größte freie 5:3-Fläche: ganzzahlige Gerätepixel je Kartenpixel, wenn das höchstens 15 % Größe kostet, sonst stufenlos ohne Glättung (Spec 012).

## Layout-Karten (ab 1.3)

Für Karten mit fester Gestalt liefert der Agent nur Daten, der Renderer gestaltet (Spec 013). `v` bleibt `1`. Der Server prüft und kürzt die Daten, ergänzt den Kalender `day.cal` und erzeugt gewöhnliche `elements` als Rückfall für Clients ohne Layout (z. B. den Playdate, bis er das Layout kann). Mitgeschickte `elements` werden dabei ersetzt.

### Tageskarte `day`

```json
{"v": 1, "layout": "day", "title": "Heute",
 "day": {"date": "2026-12-02", "phase": "mittag", "daytype": "arbeit", "theme": "Umzug planen",
         "week": [0, 2, 1, 0, 3, 0, 0],
         "events": [{"time": "09:30", "s": "Team-Runde"},
                    {"time": "13:00", "s": "Mittagessen mit dem Team"},
                    {"time": "Fr 18:00", "s": "Konzert"}],
         "todos": [{"id": "t1", "s": "Kartons besorgen", "done": false},
                   {"id": "t2", "s": "Zählerstand ablesen", "done": true},
                   {"id": "t3", "s": "Nachsendeauftrag stellen", "done": false}],
         "now": ["Umzugskartons zählen", "Urlaub besprechen"],
         "more": 4}}
```

Aufbau (Profil 400×240): oben links ein schräger schwarzer Datumsblock mit großer Tageszahl, Wochentag und Monat (beide hell auf der Fläche, Nachtrag 02.12.); daneben die Woche (Montag bis Sonntag) mit Punkten für Termine, heute invertiert; rechts Stempel (URLAUB, ARBEIT, FREI), Tagesphase als Tile und das Thema des Tages; darunter ein Schraffurband, drei Termine (der erste = der nächste, invertiert), drei To-dos mit Kästchen und die Fußzeile mit Statusfeld und „+n weitere“. Die To-dos sind abhakbar wie eine `checklist` (Fokus invertiert, A hakt direkt ab). Darunter steht auf allen Profilen der Abschnitt „GERADE DRAN“ (Icon `now`, Überschrift und Linie wie TERMINE und TO-DO) und darunter `day.now` als **ein Satz** ohne Aufzählungszeichen (mehrere Einträge werden zu „A, B und C“ verbunden; Bilderrahmen bis zu 2 Zeilen, sonst eine; Umbruch und Kürzung mit „…“ an Wortgrenzen, Nachtrag 02.12.): was Nutzer und Concierge gerade tun oder besprechen, ohne Kästchen und nicht abhakbar (Spec 032, im Tile-Raster einheitlich nach Spec 042). Die Zeilenaufteilung je Profil steht in `specs/042-tilemap-raster/plan.md` (Entscheidung 3).

### Abschluss am Abend (ab 1.9)

Eine eigene Abendkarte gibt es nicht mehr (Spec 041). Den Abschluss des Tages liefert der Agent als dieselbe Tageskarte `heute-<date>` mit Phase `abend` und den Feldern `done` und `postponed`:

```json
{"v": 1, "layout": "day",
 "day": {"date": "2026-12-02", "phase": "abend", "theme": "Umzug planen",
         "events": [{"time": "20:00", "s": "Konzert"}],
         "done": ["Kartons besorgen", "Zählerstand ablesen", "Team-Runde"],
         "postponed": [{"s": "Nachsendeauftrag stellen", "to": "Do"}, "Keller aufräumen"],
         "now": ["Tag abschließen"],
         "more": 1}}
```

**Abschluss-Ansicht:** Phase `abend` **und** `done` oder `postponed` vorhanden (auch leer). Dann zeigen alle Profile statt der To-dos den nächsten Termin als eine Zeile mit Symbol (ohne Abschnittskopf; ohne kommende Termine entfällt sie), „ERLEDIGT“ mit gefüllten Kästchen, „VERSCHOBEN“ mit offenen Kästchen und Ziel rechts und wie gewohnt „GERADE DRAN“. Erledigt und Verschoben zeigen je 3 Einträge, mit Termin je 2; der Rest zählt in „+n weitere“ (die To-dos zählen dann nicht mit). Ohne `done`/`postponed` bleibt es auch abends bei der Tageskarte mit To-dos, ebenso tagsüber mit `done`. Der Playdate zeigt in seinen Rückfall-`elements` dieselbe Reihenfolge. Der Bilderrahmen zeigt zum Abschluss (letzte Zeit des Profils, Standard 19:00) die Tageskarte immer in Phase `abend`, auch wenn der Agent eine andere gesetzt hat.

**Rückwärtskompatibel:** `layout: "day-summary"` nimmt der Server weiter an, als `day` mit fester Phase `abend` (fehlen `done`/`postponed`, gelten sie als leer) und Schlüssel `heute-<date>` statt `abend-<date>`, mit dem Hinweis „layout day-summary veraltet …“ im Prüfbericht. Abheften führt der Agent selbst (Tagebuch); eine Aktion dafür gibt es nicht mehr.

### Felder und Grenzen

| Feld | Inhalt | Prüfung durch den Server |
| --- | --- | --- |
| `date` | `JJJJ-MM-TT` | fehlt oder ungültig → heute (Ortszeit des Servers) |
| `phase` | `morgen`, `mittag`, `abend`, `nacht` (auch `morning`, `noon`, `evening`, `night`) | fehlt → aus der Uhrzeit (5–10 morgen, 11–16 mittag, 17–21 abend, sonst nacht) und Vermerk `phase_auto: true` (ab 1.6: der Bilderrahmen nimmt dann die Phase seiner Uploadzeit); `day-summary` → `abend` (fest) |
| `daytype` | `urlaub`, `arbeit`, `frei` (auch `vacation`, `work`, `off`) | sonst kein Stempel |
| `theme` | Thema des Tages | höchstens 3 Wörter, 24 Zeichen; der Renderer bricht auf 2 Zeilen um |
| `week` | 7 Zahlen: Termine Montag bis Sonntag der Woche von `date` | aufgefüllt bzw. gekürzt, je 0–3; fehlt → keine Punkte |
| `events` | `day`: Termine `{"time", "s"}` oder Text, nur kommende, sortiert; `time` möglichst `HH:MM` oder `HH:MM-HH:MM` (ab 1.8, siehe unten) | höchstens 7 (ab 1.6; 1.4: 6, vorher 3), Rest in `more`; `time` 8 Zeichen, `s` 40 Zeichen |
| `todos` | `day`: `{"id", "s", "done"}` oder Text, wichtigste zuerst | höchstens 7, Rest in `more`; `id` wie bei `checklist` |
| `done` | ab 1.9 in `day` (vorher nur `day-summary`): Erledigtes für den Abschluss, Text oder `{"s"}` | höchstens 7, Rest in `more`; nur übernommen, wenn geliefert (auch leer) |
| `postponed` | ab 1.9 in `day`: Verschobenes für den Abschluss, Text oder `{"s", "to"}` | höchstens 7, Rest in `more`; `to` 8 Zeichen; nur übernommen, wenn geliefert |
| `more` | weitere Einträge, die nicht in `day` stehen | ganze Zahl ≥ 0, sonst 0; plus Überzähliges über 7 |
| `now` | `day` (ab 1.7): „Gerade dran“, was Nutzer und Concierge gerade tun oder besprechen; Text oder `{"s"}` (auch ein einzelner Text) | höchstens 2 Einträge, je 40 Zeichen (länger → gekürzt mit „…“, mehr → verworfen, Hinweis); leer → kein Abschnitt; ab 1.9 auch im Abschluss |
| `focus` | 1.6: Schwerpunkt der Listen auf dem Bilderrahmen (Spec 026) | ab 1.7 ohne Wirkung: angenommen und verworfen, ohne Hinweis |

**Auffrischung beim Abruf (ab 1.8, Spec 039):** Meldet sich ein Gerät beim Kartenverteiler (Abruf, Verbinden, Bild-Abruf des Rahmens), frischt er die Tageskarte des Tages ohne Modell auf und verteilt sie als abgeleitete Fassung (wie beim Abhaken): Bei `phase_auto` setzt er die Phase der Uhrzeit; vergangene Termine fallen weg, die übrigen rücken nach; `now` entfällt, wenn die letzte Lieferung der Karte 2 h oder älter ist. **Auslegung von `time`:** vergangen ist ein Termin nur mit `HH:MM` (vorbei 60 min nach Beginn, `PKK_TERMIN_DAUER_MIN`) oder `HH:MM-HH:MM` (auch mit `–`; vorbei am Ende). Zeiten vor 05:30 gehören zum Folgetag (nach Mitternacht). Jede andere Form (`Fr 18:00`, `ganztags`, leer) bleibt stehen, bis der Agent eine neue Karte liefert. Sind alle Termine vorbei und `more > 0`, bittet der Kartenverteiler den Agenten höchstens stündlich um eine Karte mit den nächsten Terminen. Kein neues Feld; ältere Karten bleiben gültig.

Jedes Profil zeigt je Liste die ersten 3 Einträge (ab 1.7, Spec 032). `now` zeigt im Tile-Raster jedes Profil als Abschnitt mit Überschrift und einem Satz darunter (Bilderrahmen 2 Zeilen, sonst 1); im Altformat zeigen es Bilderrahmen und R1 mit Abschnittskopf, Web 400×240 als eine Zeile ohne Kopf und alte Playdate-Builds als letzte Zeile ihrer Rückfall-`elements` („Gerade dran: a und b“). Die Fußzeile zeigt „+n weitere“ = `more` plus die Termine und To-dos (im Abschluss: Termine, Erledigt und Verschoben), die das Profil nicht zeigt.

Vom Server ergänzt: `day.cal = {"d": 2, "wd": "MI", "mon": "DEZ", "days": [30, 1, 2, 3, 4, 5, 6], "today": 2}` (Tageszahl, Wochentag, Monat, Tageszahlen der Woche ab Montag, Index von heute). Standardwerte: `title` „Heute“, `kind` `status` (keine erzwungene „OK“-Auswahl), `topic` `heute`, `key` `heute-<date>`; der Abschluss ersetzt also die Tageskarte des Tages (ab 1.9). Zu lange Texte kürzt der Renderer zusätzlich auf die Zeilenbreite mit „…“; `*` und `_` haben im Layout keine Wirkung.

## Kartenprofile (ab 1.4)

Ein Kartenprofil legt fest, wie groß eine Karte ist, welches Raster sie bekommt und ob sie bedienbar ist. Die Karte selbst ist für alle Profile dieselbe; Prüfung und Kürzung durch den Server (`server/cards.py`) gelten für alle. Seit Spec 042 ist ein Profil ein **Raster** mit fester Größe, Versatz und Farbvariante der Tilemap (Vertrag § 4 und § 5):

| Profil | Bildschirm | Raster (Zellen 8×16) | Versatz (px) | Fenster | Farbvariante | Bedienung | Wer zeichnet |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `playdate-400x240` (Standard) | 400×240, 1 Bit | 50×15 | 0, 0 | 46 breit ab Zelle (2, 1), bis 13 sichtbar | `mono`: Schwarz auf Weiß | Fokus, A hakt ab, Fenster, Statusfeld in der Fußzeile | Playdate setzt Tiles (ab 0.5); Web folgt (bis dahin `render.js`) |
| `r1-240x282` (kurz `r1`) | 240×282 hochkant | 30×17 | 0, 5 | 28 breit ab Zelle (1, 1), bis 15 sichtbar | `r1`: Schwarz auf Leuchtorange `#FF4F00`, invertiert Orange auf Schwarz | Rad = Fokus, Seitentaste = aktivieren, Fokusziel „Zurück“ | R1-Creation (`clients/r1/`); Tiles folgen (bis dahin `render.js`) |
| `picpak-400x300` (kurz `picpak`) | 400×300, vier Farben | 46×17 | 16, 14 | keine: jede Karte ganzflächig | `picpak-rot`, `picpak-gelb` | keine: kein Fokus, kein Fenster, keine `choices` | Server als PNG aus dem Raster (`to_png`) |

Den Rand außerhalb des Rasters füllt das Papier der Variante. Profile mit zwei Farben bekommen nur die Stile 0 (normal) und 1 (invertiert). Das Bild für den Rahmen nutzt zusätzlich die Stile 2 (Akzent), 3 (Akzentfläche), 5 (markiert) und 7 (heute):

| Stil | `picpak-rot` (Theme `rot`, Standard) | `picpak-gelb` (Theme `gelb`) |
| --- | --- | --- |
| 0 normal | Schwarz auf Weiß | Schwarz auf Weiß |
| 1 invertiert | Weiß auf Schwarz | Weiß auf Schwarz |
| 2 Akzent | Rot auf Weiß | Schwarz auf Weiß |
| 3 Akzentfläche (Datumsblock, Stempel) | Weiß auf Rot | Weiß auf Schwarz |
| 5 markiert (nächster Termin) | Schwarz auf Gelb | Schwarz auf Gelb |
| 7 heute (Wochentag) | Weiß auf Rot | Schwarz auf Gelb |

**Profil `picpak-400x300`** ist für einen E-Ink-Bilderrahmen (Gerätetyp PicPak bzw. open-picpak). Der Rahmen zeichnet nichts selbst; er bekommt ein fertiges PNG mit Palette aus genau den vier Ankerfarben (0,0,0), (255,255,255), (255,0,0), (255,255,0), ohne Glättung und Dithering. Seit Spec 042 entsteht es nur noch aus dem Raster: `to_png(render(karte, "picpak-400x300", stamp=…), "picpak-rot|gelb")`. Das Layout ist dasselbe Raster-Layout wie auf den anderen Profilen, eingerastet auf 8×16 (Datumsblock 3 Zeilen, Woche in Spalten zu 3 Zellen, 3 + 3 Einträge, GERADE DRAN als ein Satz über bis zu 2 Zeilen, Fußzeile mit „+n weitere“ und rechts „Stand HH:MM“, Spec 036). Andere Karten erscheinen ganzflächig mit Kopf und ohne `choices`. Standard-Theme über `PDC_PICPAK_THEME`, sonst `rot`. Das frühere Pixel-Layout aus Spec 021 (`server/picpak.py`) bleibt nur bis Paket G im Repo.

PNG oder Raster erzeugen (im Ordner `server/`):

```bash
.venv/bin/python -m tileraster --card karte.json --profile picpak-400x300 --variant picpak-gelb -o karte.png
.venv/bin/python -m tileraster --card karte.json --profile playdate-400x240 --dump     # Textansicht des Rasters
curl -fsS -H "X-Card-Token: $PDC_CARD_TOKEN" \
  "http://127.0.0.1:8000/internal/render/picpak?key=heute-2026-12-02&theme=rot" -o heute.png   # neueste Karte zum Schlüssel
```

Der Endpunkt ist nur lokal erreichbar (wie `/internal/cards`, mit Card-Token) und kennt alle drei Profile; ohne `key` liefert er die Tageskarte von heute, ohne `theme` das Standard-Theme (Kopfzeile `X-PDC-Theme`), `?variante=` (eine Farbvariante aus `pocket.json`) geht vor `theme`. Die Vorschau auf `/karten/` zeigt dieses PNG. Den Upload zum Bilderrahmen-Dienst übernimmt der Dienst `pocket-frame-push` über den Rechte-Broker (Spec 020, standardmäßig aus) bzw. der Bild-Abruf (Spec 039).

## Interaktionen

Auswahl und Abhaken schickt das Gerät an `POST /interaction`:

```json
{"id": "a1b2c3", "card": 17, "action": "check", "item": "t1"}
{"id": "d4e5f6", "card": 17, "action": "choose", "value": "later"}
```

`id` vergibt das Gerät (idempotent), `card` ist die `id` der Karte, `action` ist `choose`, `check` oder `uncheck`. Der Server ergänzt Titel, Schlüssel und Thema der Karte und gibt das als Eingabe an den Agenten.

**Vormerkung auf allen Geräten (ab 1.5, Kartenverteiler, Spec 023):** Geht eine Karte über den Kartenverteiler, merkt er ein Abhaken sofort für alle Geräte vor: Er verteilt eine neue Fassung derselben Karte (gleicher `key`, neue `id`), in der der Eintrag `"done": true, "pending": true` trägt (in `checklist`-Einträgen und in `day.todos`). Clients ohne Kenntnis von `pending` zeigen den Eintrag als erledigt; der Bilderrahmen zeichnet ihn erledigt. Die nächste Karte des Agenten mit gleichem `key` ersetzt die Vormerkung; der Agent hat das letzte Wort. Für den Agenten ändert sich nichts.

**Typ und Vertraulichkeit (ab 1.5, Kartenverteiler):** `pocket-card --typ <typ> [--vertraulich] [--thema …]` bzw. die Felder `typ` und `vertraulichkeit` an der Karte steuern, an welche Geräte sie geht: `heute` nach der Matrix auf `/karten/` (`abend` gibt es seit 1.9 nicht mehr; `--typ abend` wird zu `heute`), alle anderen Typen als Fenster über der Tageskarte an jedes interaktive Gerät (Web, Playdate, R1), nie an den Bilderrahmen (Spec 040). Ohne Typ leitet der Kartenverteiler ihn ab (`day` und `day-summary` → `heute`, `remind-*` → `erinnerung`, `quota*` → `quota`, sonst `antwort`). Neue Typen sind ebenfalls Fenster. Keine Zugangsdaten in Karten: Karten mit Token-Mustern lehnt der Kartenverteiler ab.

## Regeln für den Agenten

- Eine Kernaussage pro Karte.
- Max. sechs Zeilen à 40 Zeichen.
- Details als Folgekarte statt Textwand.
- Fragen immer mit `choices`, damit der Nutzer ohne Sprechen antworten kann. Die `choices` stehen als eigene Zeilen am Ende des Fensters (im Altformat nur im Overlay); der Text soll auch ohne sie verständlich sein.
- Antwort-Vorlagen passend zum Kontext, z. B. bei einem Vorhaben „Erinnere mich morgen“, „Erledigt“, „Später“.
- Karten mit dauerhaftem Inhalt (Tageskarte) mit festem `key`, damit neue Stände die alte Karte ersetzen.
- Für den Tag die Layout-Karte `day` nutzen, abends dieselbe Karte mit Phase `abend`, `done` und `postponed` als Abschluss (ab 1.9, kein `day-summary` mehr); nur Daten schicken, keine `elements`. Termine mit `time` als `HH:MM` oder `HH:MM-HH:MM`, damit der Server vergangene selbst entfernen kann (ab 1.8); Phase weglassen, wenn sie der Uhrzeit folgen soll. Die wichtigsten Termine bzw. To-dos zuerst (alle Profile zeigen je Liste die ersten drei), den Rest als `more` zählen. In `now` höchstens zwei kurze Zeilen dazu, was gerade läuft oder besprochen wird (kein To-do).

## Erinnerungskarten (Spec 009)

Eine Erinnerung trägt den Schlüssel `remind-<id>` (z. B. `remind-r3`) und das Thema `erinnerung`. Die Vorlagen „Erledigt“, „In 1 Stunde“, „Morgen“ haben die Werte `remind:<id>:<n>:done`, `remind:<id>:<n>:1h`, `remind:<id>:<n>:tomorrow` (`n` = Vorkommen). Der Server führt diese Werte selbst aus, ohne Modell, und ersetzt die Karte über den Schlüssel durch eine kurze Bestätigung. Die Rückfallkarte des Servers und die Karte des Concierge haben denselben Schlüssel, sichtbar ist immer nur die neueste.

## Quota-Karte (Spec 003)

`pocket-quota card` erzeugt sie ohne Modell; der Concierge schickt sie, wenn der Nutzer „Quota“ eingibt, und `pocket-quota.timer` hält eine feste Karte mit demselben Schlüssel aktuell (nur bei geändertem Inhalt). Prozent der Woche und der fünf Stunden stammen aus der Statuszeile von Claude Code, die Balken je Rolle sind geschätzte Anteile der letzten sieben Tage.

```json
{"v": 1, "title": "Quota", "kind": "status", "key": "quota", "topic": "quota",
 "elements": [
   {"t": "icon", "tile": 4},
   {"t": "kv", "k": "Pause bis", "val": "Do 03.12. 09:02"},
   {"t": "kv", "k": "Grund", "val": "Wochenlimit"},
   {"t": "bar", "value": 0.82, "label": "Woche 82 %"},
   {"t": "kv", "k": "Reset Woche", "val": "Do 03.12. 09:00"},
   {"t": "kv", "k": "5 Stunden", "val": "40 %, Reset 14:00"},
   {"t": "text", "s": "_Warnung: Woche über 80 %_"},
   {"t": "sep"},
   {"t": "bar", "value": 0.61, "label": "concierge 61 %"},
   {"t": "bar", "value": 0.39, "label": "bauen 39 %"},
   {"t": "text", "s": "Am meisten: concierge, Web-Job"},
   {"t": "text", "s": "_Anteile 7 Tage, geschätzt_"}]}
```

Ohne Daten steht dort „Stand: nicht verfügbar“ bzw. „Verbrauch: nicht verfügbar“ statt eines Balkens. Die Karte enthält nur Zahlen, Rollen, Auftragsarten und Zeiten.

## Tilemap `pocket` (ab 1.9)

Alle Glyphs des Tile-Rasters stammen aus der Tilemap `pocket` (Spec 042): [`assets/tilemap/pocket-table-8-16.png`](../assets/tilemap/pocket-table-8-16.png), Zellen 8×16, 50 je Zeile, 15 Zeilen. Sie ist Frame 1 des HansDither-Projekts „pocket-tilemap“, in halbe Tiles geschnitten; Namen → Zell-IDs, Zeichen und Farbvarianten stehen in [`pocket.json`](../assets/tilemap/pocket.json). Die Icons der DSL (`icon.tile` 1–8 und `kind`) sind dort die Glyphs `info`, `check`, `error`, `clock`, `file`, `git`, `web`, `question` (je 2×1 Zellen). Bearbeiten: [`assets/README.md`](../assets/README.md).

## Standard-Tileset `std` (Altformat, bis Paket G)

| Tile | Bedeutung |
| --- | --- |
| 1 | Info |
| 2 | Häkchen |
| 3 | Fehler |
| 4 | Uhr / läuft |
| 5 | Datei |
| 6 | Git |
| 7 | Globus / Web |
| 8 | Frage |

Das Tileset ist eine Datei im Playdate-Format (Spec 010): [`assets/tilemap/std-table-16-16.png`](../assets/tilemap/std-table-16-16.png), 1 Bit, Zellen 16×16, 8 pro Zeile. Zelle n (ab 1, links nach rechts, oben nach unten) ist Tile n; jedes Icon enthält seinen Rahmen. Ab Zelle 9 liegen Tiles nur für den Renderer (Rahmen-Vorlage, Kästchen offen, erledigt, vorgemerkt, Haken; ab 1.3 die Tiles der Layout-Karten), beschrieben in [`std.json`](../assets/tilemap/std.json).

Tiles der Layout-Karten (Spec 013, erzeugt mit `tools/tilemap/day_tiles.py`):

| Zelle | Inhalt |
| --- | --- |
| 14, 15, 16, 17 | Tagesphase morgen (Sonnenaufgang), mittag (Sonne), abend (Sonnenuntergang), nacht (Mond) |
| 18 | Schraffur (obere 4 Zeilen, nahtlos kachelbar) |
| 19–22 | Schrägkante des Datumsblocks (Meta-Tile 1×4, von oben nach unten) |
| 23 | Abschnitt GERADE DRAN: Sprechblase mit drei Punkten (ab 1.7, Spec 032) |
| 25, 27, 29, 31, 49, 51, 53, 55, 73, 75 | große Ziffern 0–9 (Meta-Tile 2×3 ab dieser Zelle: n, n+1, n+8, n+9, n+16, n+17; Glyph 24×48 aus der fetten Schrift) |

Invertierte Darstellung (heutiger Tag, nächster Termin, Datumsblock, Stempel, Fokus) entsteht immer durch Umfärben beim Zeichnen; eine invertierte Schrift oder invertierte Tiles gibt es nicht. Unbekannte Tile-Nummern zeigen das Info-Icon. Bearbeiten: [`assets/README.md`](../assets/README.md).

## Schrift und Zeilenmaße

Aller Text ist in der Bitmapschrift `pocket-8x16` gesetzt (Spec 010): Monospace, Zellen 8×16, abgeleitet aus Terminus Font (SIL OFL 1.1), normal und fett, als `.fnt` plus Bildtabelle unter [`assets/fonts/`](../assets/fonts/README.md). Im Tile-Raster liegen beide Schnitte in der Tilemap `pocket` (zwei Zeichen je HansDither-Tile); eine Zeile ist dort genau eine Zellzeile (16 px), `_kursiv_` wird normal gesetzt und Erledigtes nicht durchgestrichen. Die folgende Tabelle gilt für das Altformat.

| Maß | Wert |
| --- | --- |
| Zeichen | 8 px breit, 16 px hoch; 48 Zeichen pro Inhaltszeile (Regel für den Agenten: höchstens 40) |
| Zeilenhöhe | 18 px (Glyph 1 px unter der Zeilenoberkante) |
| Kopf / Inhalt / Fuß | 24 / 196 / 20 px; sechs Zeilen Text passen sicher |
| `*fett*` | fette Variante der Schrift |
| `_kursiv_` | unterstrichen (eine Monospace-Bitmapschrift hat kein Kursiv) |
| erledigt (`checklist`) | durchgestrichen |

Zeichenumfang: ASCII, ÄÖÜäöüß, €, °, „ “ ” ‚ ‘ ’, –, —, …, •, ·, ←↑→↓, ✓. Andere Zeichen erscheinen ohne Akzent (é → e) oder als Ersatzzeichen (◆), Emojis also als ◆.

## Änderungen

| Version | Datum | Änderung |
| --- | --- | --- |
| 1.0 | 2026-11-28 | Erste Fassung (`text`, `list`, `icon`, `bar`, `kv`, `sep`, `choices`) |
| 1.1 | 2026-11-28 | Abwärtskompatibel: Element `checklist`, Felder `key` und `topic`, Prüfregeln des Servers, Interaktionen mit `action` und `item` (Spec 007). Der Playdate-Client überspringt `checklist` noch |
| 1.1 | 2026-11-28 | Ohne Formatänderung: Tileset `std` und Schrift `pocket-8x16` als Dateien unter `assets/`, Zeilenmaße, `_kursiv_` als Unterstreichung (Spec 010) |
| 1.1 | 2026-11-29 | Ohne Formatänderung: Beispiel Quota-Karte mit `bar` und `kv`, Schlüssel `quota` (Spec 003) |
| 1.2 | 2026-11-29 | Ohne Formatänderung: `choices` erscheinen als Aktionen (Overlay per A), nicht mehr im Inhalt; Abhaken über die Aktionen; Bedienung für Web und Playdate (Spec 012) |
| 1.3 | 2026-11-30 | Abwärtskompatibel: Layout-Karten `layout: "day"` (Tageskarte) und `"day-summary"` (Ergebniskarte am Abend) mit Daten in `day`; Server kürzt, ergänzt `day.cal` und Rückfall-`elements`; Tileset `std` um Tagesphasen, Schraffur, Schrägkante und große Ziffern erweitert (Spec 013). Web zuerst, Playdate zeigt die Rückfall-Elemente |
| 1.4 | 2026-11-30 | Abwärtskompatibel: Kartenprofil `picpak-400x300` (E-Ink-Bilderrahmen, PNG vom Server, Vorschau im Web); Layout-Karten behalten je Liste bis zu 6 Einträge, `more` zählt nur den Rest, jedes Profil zählt seine nicht gezeigten Einträge dazu (Spec 014) |
| 1.4 | 2026-11-30 | Ohne Formatänderung: Profil `picpak-400x300` mit eigenem Layout, 16 px Rand, vier Farben und Themes `rot`/`gelb`, 7 Listenzeilen (Spec 021) |
| 1.5 | 2026-11-30 | Abwärtskompatibel: Feld `pending` an Checklisten-Einträgen und Tages-To-dos (Vormerkung auf allen Geräten), Kartentyp und Vertraulichkeit beim Einliefern (Kartenverteiler, Spec 023) |
| 1.6 | 2026-12-01 | Abwärtskompatibel: Feld `day.focus` (Schwerpunkt), Layout-Karten behalten je Liste bis zu 7 Einträge, Profil `picpak-400x300` mit 8 Listenzeilen (Spec 026); vom Server gesetztes `day.phase_auto` (Spec 027) |
| 1.6 | 2026-12-01 | Ohne Formatänderung: Playdate-Client mit Aktionen-Overlay, `checklist` und Abhaken, Kurbel schaltet den Fokus mit Rastung (Spec 028 A) |
| 1.6 | 2026-12-01 | Ohne Formatänderung: Kartenprofil `r1-240x282` für den Rabbit R1 (Spec 028 B) |
| 1.7 | 2026-12-01 | Abwärtskompatibel: Layout-Karten fest 3 + 3 in allen Profilen; neues Feld `day.now` („Gerade dran“, höchstens 2 × 40 Zeichen) mit Abschnitt GERADE DRAN auf Bilderrahmen (2) und R1 (1), im Playdate als letzte Zeile der Rückfall-`elements`; `day.focus` ohne Wirkung; Tile 23 (Spec 032) |
| 1.8 | 2026-12-01 | Abwärtskompatibel, nur Auslegung: `time` eines Termins als `HH:MM` oder `HH:MM-HH:MM` erkennt der Server; beim Abruf eines Geräts frischt der Kartenverteiler die Tageskarte auf (Phase bei `phase_auto`, vergangene Termine, `now` nach 2 h) und bittet bei fehlendem Inhalt einmal je Anlass um eine neue Karte (Spec 039) |
| 1.9 | 2026-12-02 | Ohne Formatänderung: Darstellung als Tile-Raster aus der Tilemap `pocket` (ein Renderer im Server, Format `tiles-1` über `X-PDC-Format`, Altformat ohne den Kopf); Profile als Raster mit Farbvarianten (`mono`, `r1`, `picpak-rot`, `picpak-gelb`); kein Aktionen-Overlay mehr, A hakt direkt ab, `choices` als Zeilen im Fenster; GERADE DRAN auf allen Profilen mit Überschrift und einer Zeile; Bild des Bilderrahmens aus dem Raster (Spec 042). Playdate ab Version 0.5, Web und R1 folgen |
| 1.9 | 2026-12-01 | Abwärtskompatibel: nur noch die Tageskarte `day`; `done` und `postponed` sind in `day` erlaubt und bilden in Phase `abend` den Abschluss (Termin, Erledigt, Verschoben, Gerade dran) auf allen Geräten; `day-summary` wird als `day` in Phase `abend` mit Schlüssel `heute-<date>` übernommen (Hinweis), Typ `abend` entfällt (Spec 041) |
| 1.9 | 2026-12-02 | Ohne Formatänderung: GERADE DRAN als ein Satz ohne Aufzählungszeichen (Einträge zu „A, B und C“ verbunden), Bilderrahmen bis zu 2 Zeilen, sonst eine, Kürzung an Wortgrenzen; Wochentag im Datumsblock wie der Monat hell auf der Fläche (Nachtrag Spec 042) |
| 1.10 | 2026-12-04 | Abwärtskompatibel: optionales Feld `action: "close"` an einer Auswahl (schließt nur das Fenster, im Tile-Raster Fokusziel `close`, ersetzt „Zurück“); die Quittung der Eingangs-Queue trägt so vorn „Okay“ (Spec 052) |
