# Feature Specification: PicPak-Tageskarte mit 8 Listenzeilen und Schwerpunkt

> **Status:** ersetzt durch Spec 032 · Stand 2026-12-01  
> Fest 3 + 3 mit „Gerade dran“ ([Spec 032](../032-tageskarte-gerade-dran/spec.md)); `day.focus` hat keine Wirkung mehr.

**Feature Branch**: `026-picpak-acht-zeilen`

**Created**: 2026-12-01

**Status**: Umgesetzt (2026-12-01), **abgelöst durch [Spec 032](../032-tageskarte-gerade-dran/spec.md)** (fest 3 + 3 mit „Gerade dran“; `day.focus` ohne Wirkung)

**Input**: Wunsch des Nutzers (über den Concierge, 01.12.): „Auf dem Rahmen ist Platz für 2 Einträge mehr als 3 + 3. Ziel: zusammen 8 Zeilen, Verteilung 5 Termine + 3 To-dos oder 3 Termine + 5 To-dos, je nach Tag vom Concierge gewählt. Optionales Feld `day.focus`; ohne Feld die automatische Verteilung, nur mit 8 Zeilen. Gilt nur fürs Profil `picpak-400x300`, auch für die Abendkarte sinngemäß (erledigt/verschoben). Web und Playdate unverändert.“

## Überblick

Die Tages- und die Abendkarte im Profil `picpak-400x300` (Spec 021) zeigen bisher zusammen 7 Listenzeilen, darunter blieben 16 px frei. Ab jetzt sind es **8 Zeilen**. Der Concierge kann mit `day.focus` wählen, welche Liste den Vorrang bekommt (5 : 3 bzw. 3 : 5).

## Clarifications

### Vorgaben (nicht neu zu fragen)

- 8 Zeilen zusammen, Verteilung 5 + 3 oder 3 + 5 nach Wahl des Concierge.
- Ohne Feld: automatische Verteilung wie bisher, nur mit 8 Zeilen.
- Nur Profil `picpak-400x300`; Playdate, Web 400×240 und die Rückfall-`elements` (je 3) unverändert.

### Annahmen dieser Spec

- **Feld** `day.focus`, optional. Tageskarte: `termine` (obere Liste) oder `todos` (untere Liste). Abendkarte sinngemäß: `erledigt` (oben) oder `verschoben` (unten). Groß-/Kleinschreibung egal. Ein unbekannter oder zur Karte unpassender Wert wird mit Hinweis im Prüfbericht ignoriert (nie ein Fehler).
- **Regel**: Die bevorzugte Liste zeigt zuerst bis zu 5, die andere bis zu 3 Einträge (ohne `focus` je bis zu 3). Freie Zeilen gehen zuerst an die bevorzugte Liste (ohne `focus` an die obere), dann an die andere, je höchstens 7. Eine leere Liste belegt eine Zeile für ihren Hinweis. Ohne `focus` ergibt das dasselbe wie `termine` bzw. `erledigt`.
- Beispiele (Termine, To-dos): 5 und 6 → 5 + 3; mit `todos` → 3 + 5; 1 und 8 → 1 + 7; 6 und 6 → 5 + 3; 0 und 6 → Hinweis + 6; 7 und 1 mit `todos` → 7 + 1.
- **Platz**: Damit die 8. Zeile über die Fußzeile (Linie bei y 264) passt, beginnt der erste Abschnitt 1 px höher (y 81 statt 82, die Schraffur endet bei y 79) und der Abstand zwischen den Listen schrumpft von 4 auf 2 px. Die letzte Zeile endet damit bei y 261. Zeilenhöhe 18 px bleibt.
- **Server behält** je Liste bis zu 7 Einträge (statt 6), Überzählige zählen in „+n weitere“.
- Spec 020 (Upload) und der Kartenverteiler übernehmen das neue Bild ohne Änderung.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Mehr Einträge auf dem Rahmen (Priority: P1)

**Acceptance Scenarios**:

1. **Given** 6 Termine und 6 To-dos ohne `focus`, **Then** zeigt die Karte 5 + 3 und „+4 weitere“; die letzte Zeile endet über der Fußzeile.
2. **Given** dieselbe Karte mit `focus: "todos"`, **Then** 3 + 5.
3. **Given** eine Abendkarte mit 4 Erledigten, 6 Verschobenen und `focus: "verschoben"`, **Then** 3 + 5.

### User Story 2 – Andere Profile unverändert (Priority: P1)

1. **Given** jede Karte mit `focus`, **Then** sehen Profil 400×240 und die Rückfall-`elements` aus wie ohne Feld.

### Edge Cases

- `focus` unbekannt, kein Text oder zur Karte unpassend (z. B. `todos` auf der Abendkarte) → ignoriert, Hinweis im Bericht.
- Beide Listen leer → zwei Hinweiszeilen wie bisher.

## Requirements *(mandatory)*

- **FR-001**: Zeilenregel mit 8 Zeilen und optionalem Schwerpunkt wie oben, im Server (`server/picpak.py`) und in der Web-Vorschau (`render.js`, Profil picpak) gleich.
- **FR-002**: `day.focus` wird in `server/cards.py` geprüft und normalisiert.
- **FR-003**: Alles Gezeichnete bleibt in der Nutzfläche; die Listen enden über der Fußzeile.
- **FR-004**: Referenzbilder neu, Paritätstest pixelgleich; neue Fixture mit `focus`.
- **FR-005**: Profil `playdate-400x240` und Rückfall-`elements` unverändert.

## Success Criteria

- **SC-001**: pytest und node-Tests grün.
- **SC-002**: Karten-DSL (1.6, abwärtskompatibel) und arc42 (8, 9, 11) beschreiben die Regel.
