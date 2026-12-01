# Feature Specification: Karte „Heute“ als festes Layout (Karten-DSL 1.3)

> **Status:** umgesetzt, teils ersetzt durch Spec 032 und 041 · Stand 2026-12-01  
> Das feste Layout `day` gilt, heute fest 3 + 3 mit „Gerade dran“ ([Spec 032](../032-tageskarte-gerade-dran/spec.md)). Die Abendkarte `day-summary` entfällt; der Abschluss ist Phase `abend` derselben Karte ([Spec 041](../041-nur-heute/spec.md)).

**Feature Branch**: `main` (kein eigener Branch, wie Spec 007 bis 012)

**Created**: 2026-11-30

**Status**: Umgesetzt (2026-11-30); im Browser zu prüfen (siehe [quickstart.md](quickstart.md))

**Input**: Auftrag der koordinierenden Bau-Rolle: „Die Karte ‚Heute‘ wird ein festes Layout im Web-Renderer. Entschieden ist Variante A des Entwurfs: schräger Datumsblock (große Tageszahl als Meta-Tile, Wochentag-Reiter, Monat), Wochenleiste mit Terminpunkten, Tagesphase-Tile (morgen, mittag, abend, nacht, vier neue 16×16-Tiles), Stempel URLAUB, ARBEIT oder FREI, oben rechts das ‚Thema des Tages‘ mit 1–3 Worten, Schraffurband, 3 Termine (der nächste invertiert), 3 To-dos mit Kästchen, Fußzeile mit ‚+n weitere‘ und ‚A Aktionen‘. Dazu eine Ergebniskarte für den Abend mit Thema, erledigt und verschoben. Neue DSL-Form, der Agent liefert nur Daten, der Renderer gestaltet. DSL-Version 1.3, abwärtskompatibel. Zuerst im Web, Playdate später. Invertierte Schrift entsteht durch Umfärben. Neue Tiles ins std-Tileset, Zellnummern dokumentiert.“ Grundlage ist ein Entwurf mit Canvas-Renderer und echten Tiles (nicht im Repo).

## Überblick

Die Tageskarte ist heute eine generische Karte (Titel „Heute: To-dos“ mit `checklist`). Der Agent muss Aufbau und Platz selbst planen, und jede Tageskarte sieht etwas anders aus. Künftig schickt der Agent für den Tag nur **Daten** (Datum, Tagesphase, Tagestyp, Thema, Termine, To-dos, Rest), und der Renderer zeichnet daraus immer dasselbe, dichte Layout im Profil 400×240, 1 Bit. Abends gibt es eine **Ergebniskarte** mit Thema, Erledigtem und Verschobenem im selben Kopf.

## Clarifications

### Session 2026-11-30 (Vorgaben der koordinierenden Bau-Rolle, nicht neu zu fragen)

- Welche Variante? → A (Standard „Heute“). Varianten B („Als Nächstes“ ohne Termine) und C (Abend als Variante der Tageskarte) sowie Ideen wie Lebensphase, Agentenzustand, Countdown, Quota fallen weg. Neu dazu: Thema des Tages oben rechts und die Ergebniskarte am Abend.
- Format? → Neue DSL-Form mit strukturierten Feldern statt Elementen, Version 1.3, abwärtskompatibel.
- Wo? → Zuerst Web-Renderer. Playdate nur als offener Punkt in arc42.
- Schrift? → Invertiert entsteht durch Umfärben beim Zeichnen; eine invertierte Schrift in Tilemap oder Schriftdatei entfällt, falls es sie gibt.
- Playdate-Idee des Nutzers: zwei Tilemaps „normal“ und „Overlay“ → nur in arc42 festhalten, nicht bauen.
- Neue Tiles (Tagesphase, große Ziffern, Schrägkante, Schraffur) → ins Tileset `std`, erzeugt mit einem Werkzeug unter `tools/tilemap/`, Zellnummern in `std.json` und Doku.

### Annahmen dieser Spec (vom Plan zu bestätigen)

- **Feldform**: `"layout": "day"` bzw. `"layout": "day-summary"` auf oberster Ebene, die Daten im Objekt `"day"`. `v` bleibt `1` (wie bei 1.1 und 1.2 zählt nur die Doku-Version hoch). Fehlt `day`, liest der Server die Felder von oberster Ebene.
- **Abwärtskompatibel** heißt: Der Server erzeugt aus den Daten zusätzlich gewöhnliche `elements` (Text, Liste, Checkliste). Clients ohne Layout (Playdate, ältere Web-UI) zeigen diese wie eine normale Karte. Vom Agenten mitgeschickte `elements` einer Layout-Karte werden ersetzt.
- **Datum**: `date` im Format `JJJJ-MM-TT`; fehlt es oder ist es ungültig, nimmt der Server das heutige Datum (Ortszeit des Servers). Wochentag, Monat und die Tage der Woche (Montag bis Sonntag) rechnet der Server aus und legt sie in `day.cal` ab, damit Clients nicht rechnen müssen.
- **Tagesphase** fehlt → aus der Uhrzeit des Servers (5–10 Uhr morgen, 11–16 mittag, 17–21 abend, sonst nacht); bei `day-summary` → abend. Englische Werte (`morning`, `noon`, `evening`, `night`) werden übersetzt.
- **Tagestyp** nur `urlaub`, `arbeit`, `frei` (auch `vacation`, `work`, `off`); sonst kein Stempel.
- **Thema**: höchstens 3 Wörter und 24 Zeichen; der Renderer bricht es auf höchstens zwei Zeilen um.
- **Termine**: der Agent schickt nur kommende Termine, sortiert; der **erste** gilt als „der nächste“ und wird invertiert. Uhrzeit bis 8 Zeichen (z. B. `14:30` oder `Sa 13:00`).
- **Wochenleiste**: `week` ist optional, sieben Zahlen (Termine Montag bis Sonntag), jede auf 0–3 begrenzt; fehlt sie, gibt es keine Punkte.
- **Mehr als 3** Termine, To-dos, Erledigte oder Verschobene: der Server behält die ersten 3 und zählt den Rest zu `more`; `more` vom Agenten (Einträge, die er gar nicht erst schickt) wird addiert. Die Fußzeile zeigt „+n weitere“.
- **To-dos sind abhakbar** wie eine `checklist` (Fokus mit ↑↓, A öffnet die Aktionen, „Abhaken“ vorgewählt). Der Fokus wird als Rahmen gezeichnet, nicht invertiert, weil die Invertierung den nächsten Termin markiert.
- **Schlüssel**: fehlt `key`, setzt der Server `heute-JJJJ-MM-TT` bzw. `abend-JJJJ-MM-TT` (neue Stände ersetzen die Karte des Tages; die Ergebniskarte bleibt daneben stehen). `topic` Standard `heute`, `kind` Standard `status` (keine erzwungene „OK“-Auswahl), Titel Standard „Heute“ bzw. „Abend“.
- **Seitenzahl** (z. B. 1/3) und Kartentitel erscheinen im festen Layout nicht; der Titel bleibt für Kartenliste und Interaktionen.
- **Ergebniskarte**: `done[]` und `postponed[]` als Texte oder `{"s": …}`; Verschobenes darf ein Ziel `to` (bis 8 Zeichen, z. B. „Mi“, „morgen“) haben. Sie hat keine abhakbaren Einträge; Aktionen nur über `choices`.
- **Große Ziffern** entstehen aus der fetten Schrift, dreifach vergrößert (24×48 px), als Meta-Tiles aus 2×3 Zellen; die Glyphe liegt links in der Meta-Zelle, der Renderer setzt Ziffern im Abstand von 24 px.
- **Invertierte Schrift**: Im Repo gibt es keine (nur `pocket-8x16` normal und fett); der Renderer färbt schon heute um. Es wird nichts entfernt, nur dokumentiert.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Tageskarte auf einen Blick (Priority: P1)

Der Concierge schickt morgens die Karte „Heute“. Der Nutzer sieht in der Web-UI Datum, Woche mit Terminpunkten, Tagesphase, Tagestyp, Thema des Tages, die nächsten drei Termine (den nächsten hervorgehoben) und drei To-dos, ohne zu scrollen.

**Why this priority**: Kern des Auftrags; die Tageskarte ist die meistgesehene Karte.

**Independent Test**: Karte mit `layout: "day"` per `pocket-card` bzw. `POST /internal/cards` schicken und in der Web-UI ansehen.

**Acceptance Scenarios**:

1. **Given** eine Karte `day` mit Datum, Phase `mittag`, Typ `urlaub`, Thema, drei Terminen und drei To-dos, **When** sie angezeigt wird, **Then** zeigt sie den schrägen Datumsblock mit großer Tageszahl, Wochentag-Reiter und Monat, die Wochenleiste mit heutigem Tag invertiert, das Tagesphase-Tile, den Stempel URLAUB, das Thema oben rechts, das Schraffurband, die Termine mit dem ersten invertiert, die To-dos mit Kästchen und die Fußzeile.
2. **Given** fünf Termine und sechs To-dos, **When** die Karte geprüft wird, **Then** bleiben je drei, und die Fußzeile zeigt „+5 weitere“.
3. **Given** ein Termin- oder To-do-Text, der nicht in die Zeile passt, **When** gezeichnet wird, **Then** wird er mit „…“ gekürzt, nichts ragt über den Rand.
4. **Given** keine Termine, **Then** steht im Terminbereich „Keine Termine mehr“; ohne To-dos „Nichts offen“.

---

### User Story 2 – To-do abhaken auf der Tageskarte (Priority: P1)

Der Nutzer hakt ein To-do direkt auf der Tageskarte ab, wie auf einer Checkliste.

**Independent Test**: ↑↓ wählt ein To-do (Rahmen), A öffnet die Aktionen mit „✓ Abhaken: …“, A sendet `check` mit der ID; mit `PDC_AGENT=echo` kommt die Karte mit abgehaktem Eintrag zurück.

**Acceptance Scenarios**:

1. **Given** die Tageskarte mit To-dos, **Then** zeigt die Fußzeile „A Aktionen“ und der erste Eintrag ist fokussiert (Rahmen).
2. **Given** ein fokussiertes offenes To-do, **When** A, A, **Then** wird `check` mit der ID gesendet und das Kästchen sofort „vorgemerkt“ gezeichnet.
3. **Given** ein erledigtes To-do, **Then** ist das Kästchen gefüllt und der Text durchgestrichen.

---

### User Story 3 – Ergebniskarte am Abend (Priority: P2)

Abends schickt der Concierge eine Ergebniskarte: Thema des Tages, was erledigt wurde, was verschoben wurde (mit Ziel).

**Independent Test**: Karte mit `layout: "day-summary"` schicken.

**Acceptance Scenarios**:

1. **Given** eine Karte `day-summary` mit Thema, vier Erledigten und zwei Verschobenen, **Then** zeigt sie denselben Kopf (Phase abend), drei Erledigte mit gefülltem Kästchen, zwei Verschobene mit offenem Kästchen und Ziel rechts, Fußzeile „+1 weitere“.
2. **Given** die Ergebniskarte ohne `key`, **Then** heißt der Schlüssel `abend-<Datum>` und ersetzt die Tageskarte nicht.

---

### User Story 4 – Ältere Clients bleiben lesbar (Priority: P2)

Ein Client ohne Layout-Unterstützung (Playdate, alte Web-UI) zeigt die Karte als normale Karte.

**Independent Test**: Geprüfte Karte enthält `elements` (Text mit Datum, Phase und Typ, Thema, Liste der Termine, Checkliste der To-dos, „+n weitere“).

**Acceptance Scenarios**:

1. **Given** eine Karte `day`, **When** der Server sie prüft, **Then** enthält sie gültige `elements` nach DSL 1.1, die Checkliste mit denselben IDs wie `day.todos`.
2. **Given** eine Karte mit unbekanntem `layout`, **Then** wird sie als normale Karte behandelt (Layout entfällt, Reparatur im Protokoll).

---

### User Story 5 – Tiles im Pixel-Editor pflegen (Priority: P3)

Der Nutzer kann die neuen Tiles (Tagesphasen, Ziffern, Schrägkante, Schraffur) wie die übrigen im Pixel-Editor ändern.

**Acceptance Scenarios**:

1. **Given** das Tileset `std`, **Then** stehen die neuen Zellen mit Nummer und Bedeutung in `std.json`, `assets/README.md` und `docs/karten-dsl.md`, und `tools/tilemap/check.py` prüft sie.
2. **Given** eine schon bemalte Zelle, **When** das Werkzeug erneut läuft, **Then** überschreibt es nichts ohne `--force`.

### Edge Cases

- `day` ist keine Struktur, `events`/`todos` sind keine Listen, Einträge sind Zahlen oder `null` → werden übersprungen, Karte bleibt gültig.
- Datum ungültig (`2026-02-30`) → heutiges Datum, Reparatur im Protokoll.
- `more` negativ, Kommazahl oder Text → 0.
- Thema mit Emojis oder mehr als 3 Wörtern → bereinigt, auf 3 Wörter gekürzt.
- Einstellige Tageszahl → zentriert im Block.
- `week` mit weniger oder mehr als 7 Zahlen → aufgefüllt bzw. gekürzt.
- Renderer bekommt eine Layout-Karte ohne `day.cal` (nicht über den Server) → zeichnet ohne Absturz mit Platzhaltern.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Die Karten-DSL MUSS ein optionales Feld `layout` mit den Werten `day` und `day-summary` und ein Datenobjekt `day` kennen (Version 1.3, `v` bleibt 1).
- **FR-002**: Der Server MUSS `day` prüfen und normalisieren: `date`, `phase`, `daytype`, `theme`, `week`, `events` (≤ 3, je `time`, `s`), `todos` (≤ 3, je `id`, `s`, `done`), `done` und `postponed` (≤ 3, je `s`, bei `postponed` optional `to`), `more`; Texte bereinigt und gekürzt, Überzähliges in `more`.
- **FR-003**: Der Server MUSS `day.cal` ergänzen (Tageszahl, Wochentag, Monat, sieben Tageszahlen der Woche ab Montag, Index von heute).
- **FR-004**: Der Server MUSS für Layout-Karten Rückfall-`elements` erzeugen, die ältere Clients darstellen können; To-dos als `checklist` mit denselben IDs.
- **FR-005**: Der Server MUSS Standardwerte setzen: Titel, `kind: status`, `topic: heute`, `key` aus Layout und Datum.
- **FR-006**: Der Web-Renderer MUSS `day` im festen Layout nach Variante A zeichnen (Maße im Plan), ohne Kopfzeile, mit eigener Fußzeile („+n weitere“ links, „A Aktionen“ rechts).
- **FR-007**: Der Web-Renderer MUSS `day-summary` im selben Kopf mit den Bereichen „Erledigt“ und „Verschoben“ zeichnen.
- **FR-008**: To-dos der Tageskarte MÜSSEN wie Checklistenpunkte fokussierbar und über die Aktionen abhakbar sein (Spec 012), inklusive „vorgemerkt“.
- **FR-009**: Invertierte Darstellung (heutiger Tag, nächster Termin, Zahl im Datumsblock, Stempel) MUSS durch Umfärben entstehen, ohne eigene invertierte Schrift oder Tiles.
- **FR-010**: Das Tileset `std` MUSS die Tiles für die Tagesphasen, die Schraffur, die Schrägkante und die großen Ziffern 0–9 enthalten; ein Werkzeug unter `tools/tilemap/` erzeugt sie, `std.json` beschreibt Zellen und Meta-Tiles, `check.py` prüft sie.
- **FR-011**: Doku MUSS nachgezogen werden: `docs/karten-dsl.md` (1.3, Beispiele), `assets/README.md`, Vorlage der Concierge-Rolle (Abschnitt „Karten für Geräte“), arc42 (inkl. offener Punkte Playdate und zwei Tilemaps).
- **FR-012**: Unbekannte `layout`-Werte MÜSSEN entfallen; die Karte wird als normale Karte geprüft.

### Key Entities

- **Tagesdaten (`day`)**: Datum, Phase, Typ, Thema, Woche, Termine, To-dos, Erledigtes, Verschobenes, Rest, berechneter Kalender.
- **Meta-Tile**: Gruppe benachbarter Zellen im Tileset, die zusammen gezeichnet werden (Ziffer 2×3, Schrägkante 1×4).

## Success Criteria *(mandatory)*

- **SC-001**: Eine Tageskarte mit 3 Terminen und 3 To-dos passt ohne Scrollen auf 400×240; kein Element ragt über den Rand (Renderer-Test prüft Trefferflächen und Positionen).
- **SC-002**: Jede Eingabe des Agenten führt zu einer gültigen Karte oder zur Textkarte, nie zu einem Fehler (pytest mit kaputten Eingaben).
- **SC-003**: Die Karte enthält für ältere Clients gültige `elements` (pytest).
- **SC-004**: `tools/tilemap/check.py` meldet für das erweiterte Tileset keine Fehler; Zellnummern in `std.json` und Renderer stimmen überein (node-Test).
- **SC-005**: CI (Server) ist grün.

## Betroffene arc42-Kapitel (Verfassung VII)

5 (Bausteine: Kartenprüfung, Renderer, Tileset, Werkzeug), 6 (Laufzeit: Tageskarte schicken), 8 (Konzepte: Layout-Karten, Meta-Tiles, Umfärben), 9 (ADR 35), 12 (Meilensteine), 13 (offene Fragen: Playdate-Layout, zwei Tilemaps „normal“ und „Overlay“).
