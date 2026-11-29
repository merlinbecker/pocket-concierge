# Karten-DSL (Version 1)

Der Agent beschreibt jede Antwort als kleine Szene in JSON. Playdate und Web-UI rendern sie mit einem generischen Renderer im Kartenprofil 400×240, 1 Bit. Referenz ist die Web-UI (`server/web/render.js`, Spec 007). Unbekannte Elementtypen werden übersprungen, damit ältere Clients nicht abstürzen. Seit 1.2 gehört die Karte ganz dem Inhalt: `choices` erscheinen als **Aktionen** in einem Overlay, nicht mehr als Knöpfe auf der Karte (siehe [Darstellung und Bedienung](#darstellung-und-bedienung-ab-12)).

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
| `tileset` | nein | Name oder Hash eines Tilesets, Standard `std` |
| `key` | nein | Kartenschlüssel, `[A-Za-z0-9_.:-]`, max. 64 Zeichen. Eine neue Karte mit demselben Schlüssel ersetzt die alte (z. B. `todos-2026-11-28`) |
| `topic` | nein | Thema, max. 24 Zeichen, z. B. `todos`, `kalender`, `projekt` |
| `elements` | ja | Liste von Elementen, von oben nach unten gesetzt |
| `choices` | nein | Max. 4 Auswahlmöglichkeiten, je `label` (max. 24 Zeichen) und `value`; die Antwort-Vorlagen der Karte. Ab 1.2 als Aktionen im Overlay, nicht im Inhalt |

## Elementtypen

| `t` | Felder | Darstellung |
| --- | --- | --- |
| `text` | `s` | Textzeile, `*fett*` und `_kursiv_` wie im Playdate-Textsystem |
| `list` | `items` | Aufzählung, max. 6 Einträge |
| `icon` | `tile` | Ein 16×16-Tile aus dem Tileset |
| `bar` | `value` (0–1), `label` | Fortschrittsbalken |
| `kv` | `k`, `val` | Schlüssel links, Wert rechts |
| `sep` | – | Trennlinie |
| `checklist` | `items`: Liste aus `{"id", "s", "done"}` | Abhakbare Einträge, max. 6; ↑↓ fokussiert einen Eintrag, abgehakt wird über die Aktionen (ab 1.2); Abhaken wird sofort „vorgemerkt“ angezeigt und als Interaktion gesendet (ab 1.1, ältere Clients überspringen es) |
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

## Darstellung und Bedienung (ab 1.2)

Die Karte zeigt nur Kopf, Inhalt und Fußzeile. Hat sie Aktionen, steht rechts in der Fußzeile „A Aktionen“. A öffnet ein Overlay „Aktionen“ über dem Inhalt (1 Bit, Kasten mit Rand und Schatten, unten bündig über der Fußzeile, fokussierter Eintrag invertiert; Fußzeile dann „↑↓ wählen · A ok · B zurück“). Gezeichnet wird es vom Renderer selbst, damit es auf allen Geräten des Profils gleich aussieht.

**Aktionen einer Karte**, in dieser Reihenfolge:

1. Ist ein Eintrag einer `checklist` fokussiert: „✓ Abhaken: …“ bzw. „Wieder offen: …“ (sendet `check` bzw. `uncheck`). Er ist vorgewählt; Abhaken ist also A, A.
2. Die `choices` der Karte (sendet `choose` mit `value`).

Hat eine Karte weder `choices` noch `checklist` (z. B. Statuskarte), gibt es keine Aktionen; der Knopf ist aus.

| Taste | Web (Tastatur bzw. Knöpfe) | Playdate | Overlay offen |
| --- | --- | --- | --- |
| Aktionen / bestätigen | A oder Enter, Knopf „Aktionen“, Tippen auf einen Checklisten-Eintrag | A kurz | gewählte Aktion senden, Overlay schließt |
| Zurück | B, Escape oder Rücktaste, Tippen neben das Overlay | B | Overlay schließen |
| Fokus bzw. Auswahl | ↑ ↓ | ▲ ▼ | Auswahl im Overlay |
| Blättern | ← → | ◀ ▶ | gesperrt |
| Scrollen | Bild ↑↓, Mausrad | Kurbel | – |
| Sprechen | Leertaste halten, Knopf „Halten und sprechen“ | A halten (ab 250 ms) | Overlay schließt |

Ohne fokussierbaren Eintrag scrollt ↑↓ den Inhalt. Eine neue Karte oder Blättern schließt das Overlay. Der Playdate-Client setzt das noch nicht um und zeigt `choices` bis dahin wie in 1.1 als Knöpfe im Inhalt (offener Punkt, arc42 Kapitel 13); das Format ist dasselbe.

Die Web-UI skaliert die Karte auf die größte freie 5:3-Fläche: ganzzahlige Gerätepixel je Kartenpixel, wenn das höchstens 15 % Größe kostet, sonst stufenlos ohne Glättung (Spec 012).

## Interaktionen

Auswahl und Abhaken schickt das Gerät an `POST /interaction`:

```json
{"id": "a1b2c3", "card": 17, "action": "check", "item": "t1"}
{"id": "d4e5f6", "card": 17, "action": "choose", "value": "later"}
```

`id` vergibt das Gerät (idempotent), `card` ist die `id` der Karte, `action` ist `choose`, `check` oder `uncheck`. Der Server ergänzt Titel, Schlüssel und Thema der Karte und gibt das als Eingabe an den Agenten.

## Regeln für den Agenten

- Eine Kernaussage pro Karte.
- Max. sechs Zeilen à 40 Zeichen.
- Details als Folgekarte statt Textwand.
- Fragen immer mit `choices`, damit der Nutzer ohne Sprechen antworten kann. Die `choices` stehen nicht auf der Karte (ab 1.2), der Text muss also ohne sie verständlich sein.
- Antwort-Vorlagen passend zum Kontext, z. B. bei einem Vorhaben „Erinnere mich morgen“, „Erledigt“, „Später“.
- Karten mit dauerhaftem Inhalt (Tageskarte) mit festem `key`, damit neue Stände die alte Karte ersetzen.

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

## Standard-Tileset `std`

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

Das Tileset ist eine Datei im Playdate-Format (Spec 010): [`assets/tilemap/std-table-16-16.png`](../assets/tilemap/std-table-16-16.png), 1 Bit, Zellen 16×16, 8 pro Zeile. Zelle n (ab 1, links nach rechts, oben nach unten) ist Tile n; jedes Icon enthält seinen Rahmen. Ab Zelle 9 liegen Tiles nur für den Renderer (Rahmen-Vorlage, Kästchen offen, erledigt, vorgemerkt, Haken), beschrieben in [`std.json`](../assets/tilemap/std.json). Unbekannte Tile-Nummern zeigen das Info-Icon. Bearbeiten: [`assets/README.md`](../assets/README.md).

## Schrift und Zeilenmaße

Aller Text ist in der Bitmapschrift `pocket-8x16` gesetzt (Spec 010): Monospace, Zellen 8×16, abgeleitet aus Terminus Font (SIL OFL 1.1), normal und fett, als `.fnt` plus Bildtabelle unter [`assets/fonts/`](../assets/fonts/README.md).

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
