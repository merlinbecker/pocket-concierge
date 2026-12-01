# Feature Specification: Tageskarte fest 3 + 3 mit „Gerade dran“

> **Status:** umgesetzt · Stand 2026-12-01  
> Fest 3 + 3 mit „Gerade dran“ gilt auf allen Geräten.

**Feature Branch**: `032-tageskarte-gerade-dran`

**Created**: 2026-12-01

**Status**: Umgesetzt (2026-12-01)

**Input**: Nachtrag des Nutzers zur Tageskarte (über den Concierge, 01.12., Annahmen vom Concierge bestätigt): „Wieder fest 3 Termine und 3 To-dos. Die freien Zeilen zeigen, was wir gerade tun bzw. besprechen, kein To-do. Überschrift GERADE DRAN mit eigenem Icon.“

## Überblick

Seit Spec 026 verteilte die Tageskarte auf dem Bilderrahmen 8 Listenzeilen nach Anzahl und Schwerpunkt (`day.focus`). Das Bild wechselte dadurch oft seine Aufteilung. Ab jetzt zeigt die Tageskarte in allen Profilen fest bis zu **3 Termine und 3 To-dos**. Die frei gewordenen Zeilen bekommen einen neuen Abschnitt **GERADE DRAN**: ein bis zwei kurze Zeilen dazu, was der Nutzer und der Concierge gerade tun oder besprechen. Das ist eine Lage, kein To-do: ohne Kästchen, ohne Abhaken.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Tageskarte fest 3 Termine + 3 To-dos.
- Optionales Feld `day.now`: Liste von Text oder `{"s": …}` wie die anderen Listen, höchstens 2 Einträge, je höchstens 40 Zeichen. Der Server kürzt zu lange Einträge und verwirft überzählige mit Hinweis im Prüfbericht.
- Überschrift „GERADE DRAN“ im Stil von TERMINE und TO-DO, mit eigenem Icon (neue Zelle 23 im Tileset `std`, erzeugt mit `tools/tilemap/day_tiles.py`).
- Profile: `picpak-400x300` 3 + 3 + bis zu 2; `r1-240x282` 3 + 3 + 1 (erster Eintrag); `playdate-400x240` (Web) fest 3 + 3 ohne `now`; Rückfall-`elements` (Playdate) am Ende eine Textzeile „Gerade dran: …“ (Einträge mit „ · “ verbunden).
- Reihenfolge TERMINE, TO-DO, GERADE DRAN. Leere Termine bzw. To-dos zeigen wie bisher eine Hinweiszeile. GERADE DRAN erscheint nur, wenn `now` nicht leer ist; sonst bleiben die Zeilen frei.
- `day.focus` (Spec 026) entfällt: Der Server nimmt das Feld weiter an (rückwärtskompatibel), wertet es aber nicht aus; kein Fehler im Prüfbericht.

### Annahmen dieser Spec

- **Abendkarte** (`day-summary`, ERLEDIGT/VERSCHOBEN): ebenfalls fest 3 + 3, ohne `now`. Begründung: Gleiche Regel für beide Layout-Karten ist für den Concierge leichter, die Abendkarte ist ein Rückblick ohne „gerade“, und der Schwerpunkt fällt ohnehin weg. `now` auf der Abendkarte wird mit Hinweis ignoriert.
- **Platz**: Drei Abschnittsköpfe und 8 Zeilen à 18 px passen nicht über die Fußzeile (picpak: 202 px nötig, 183 px frei; R1: 18 px zu viel). Deshalb rücken die Zeilen **nur, wenn GERADE DRAN gezeigt wird,** auf 16 px zusammen (Kopf und Einträge, die Glyphen der Schrift sind 16 px hoch). picpak: Abschnitte bei y 81, 147, 213, letzte Zeile endet bei y 261, Fußzeile bei 264. R1: Abschnitte bei y 88, 156, 224, letzte Zeile endet bei 256, Fußzeile bei 262. Ohne `now` bleibt die Karte wie bisher mit 18 px Zeilen.
- Der hervorgehobene nächste Termin beginnt in gedrängten Zeilen 1 px tiefer (auf der Zeile statt 1 px darüber), damit er das Icon des Abschnittskopfs nicht anschneidet.
- Einträge von GERADE DRAN haben links einen kleinen Punkt (4×4 px in der Icon-Farbe des Themes) statt eines Kästchens; sie sind nicht fokussierbar.
- „+n weitere“ zählt nur Termine und To-dos (bzw. Erledigt/Verschoben), nicht verworfene `now`-Einträge.
- Der Server behält je Liste weiter bis zu 7 Einträge (Spec 026); gezeigt werden 3, der Rest zählt in „+n weitere“. So bleiben IDs für den Abgleich der To-dos erhalten und das Format ändert sich nicht.
- Ein einzelner Text statt einer Liste in `day.now` gilt als Liste mit einem Eintrag.
- Der Playdate zeichnet keine Tiles aus `assets/` (Icons und Kästchen zeichnet `playdate/source/renderer.lua` selbst); die neue Zelle betrifft ihn nicht.
- Karten-DSL 1.7, abwärtskompatibel.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Fester Überblick mit „Gerade dran“ auf dem Rahmen (Priority: P1)

**Acceptance Scenarios**:

1. **Given** 6 Termine und 6 To-dos ohne `now`, **Then** zeigt der Rahmen 3 + 3 und „+6 weitere“; darunter bleibt es frei.
2. **Given** dieselbe Karte mit `now: ["Spec 032 bauen", "Urlaub planen"]`, **Then** folgt unter TO-DO der Abschnitt GERADE DRAN mit beiden Zeilen; alles endet über der Fußzeile.
3. **Given** `focus: "todos"`, **Then** sieht die Karte aus wie ohne Feld, der Prüfbericht ist leer.

### User Story 2 – Andere Geräte (Priority: P1)

1. **Given** eine Karte mit `now`, **Then** zeigt der R1 3 + 3 + den ersten Eintrag, Web 400×240 3 + 3 ohne GERADE DRAN, der Playdate am Ende der Rückfall-`elements` „Gerade dran: a · b“.

### Edge Cases

- Mehr als 2 Einträge → die ersten 2, Hinweis „day.now gekürzt“. Einträge über 40 Zeichen → gekürzt mit „…“.
- `now` auf der Abendkarte → ignoriert mit Hinweis.
- `now` leer oder nur leere Texte → kein Abschnitt.
- Keine Termine, keine To-dos, aber `now` → zwei Hinweiszeilen und GERADE DRAN.

## Requirements *(mandatory)*

- **FR-001**: `server/cards.py` prüft `day.now` (höchstens 2 × 40 Zeichen) und nimmt `day.focus` ohne Wirkung und ohne Hinweis an.
- **FR-002**: Zeilenregel fest 3 + 3 für beide Layout-Karten in allen Profilen; `day_rows`/`dayRows` ohne Schwerpunkt.
- **FR-003**: Abschnitt GERADE DRAN mit Icon (Zelle 23) in `picpak-400x300` (bis zu 2) und `r1-240x282` (1), im Server (`server/picpak.py`) und in der Web-Vorschau (`render.js`) pixelgleich.
- **FR-004**: Alles Gezeichnete bleibt in der Nutzfläche; die Listen enden über der Fußzeile.
- **FR-005**: Rückfall-`elements` mit Zeile „Gerade dran: …“ am Ende.
- **FR-006**: Tileset bekommt Zelle 23, bestehende Zellen bleiben bitgleich.

## Success Criteria

- **SC-001**: pytest (server, karten) und node-Tests grün, Paritätstest mit neuer Fixture `heute-gerade`.
- **SC-002**: Karten-DSL 1.7, Vorlage der Concierge-Rolle und arc42 (5, 8, 9 mit ADR 69, 12) beschreiben die Regel; Spec 026 verweist auf diese Spec.

## Betroffene arc42-Kapitel

8 (Kartenprofile), 9 (ADR 69, löst ADR 64 ab), 12 (Meilensteine).
