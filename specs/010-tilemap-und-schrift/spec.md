# Feature Specification: Tilemap und Bitmap-Schrift als Dateien

> **Status:** umgesetzt, erweitert durch Spec 042 · Stand 2026-12-01  
> Tilemap und Bitmap-Schrift gelten. Mit Spec 042 wird die Tilemap das einzige Medium: Geräte bekommen ein Raster aus Tile-IDs.

**Feature Branch**: `main` (kleines Vorhaben, kein eigener Branch, wie Spec 001)

**Created**: 2026-11-28

**Status**: Umgesetzt (2026-11-28); im Betrieb zu prüfen: Darstellung in der Web-UI auf Handy und Laptop, Laden über den öffentlichen Eingang

**Input**: Wunsch des Nutzers: „Ja, wir machen auch eine Bitmap-Schrift, die auch in der Tilemap ist. Lege es initial an, dann kann ich beim Zeichnen unterstützen.“ Der Nutzer will die Tiles und die Schrift später selbst in einem Pixel-Editor bearbeiten und teilen. Deshalb sind Tilemap und Schrift Dateien, nicht Code. Offener Punkt aus Spec 006 (Clarifications) und Spec 007 (FR-032).

## Überblick

Heute stehen die Icons des Tilesets `std` als ASCII-Bitmaps im Code der Web-UI, und Text wird mit einer Systemschrift gezeichnet und per Schwellwert auf 1 Bit gebracht. Das wirkt unruhig und sieht auf jedem Gerät anders aus. Künftig liegen Tiles und Schrift als Bilddateien im Repo, im Format, das auch der Playdate von Haus aus lädt. Die Web-UI lädt sie beim Start und zeichnet Icons, Kästchen und allen Text Pixel für Pixel daraus. Wer ein Icon oder einen Buchstaben ändern will, öffnet die PNG in einem beliebigen Pixel-Editor, malt, speichert und lädt die Seite neu. Kleine Werkzeuge erzeugen eine vergrößerte Übersicht und prüfen geänderte Dateien.

## Clarifications

### Session 2026-11-28

- Format? → Playdate-SDK-Stil, damit der Playdate-Client dieselben Dateien später nativ laden kann: Tiles als Bildtabelle `std-table-16-16.png` (Zellen 16×16), Schrift als `.fnt`-Textdatei plus Bildtabelle `…-table-8-16.png` (Vorgabe, FR-001, FR-005).
- Startschrift? → Abgeleitet aus Terminus (SIL Open Font License 1.1) per Konverter; Name `pocket-8x16`, weil „Terminus Font“ ein reservierter Name ist (FR-007, FR-008).
- Wo ist die Quelle der Wahrheit für Tiles? → Die PNG. Ein Skript erzeugt sie einmal aus den heutigen ASCII-Bitmaps, danach verschwinden diese aus dem Code (FR-003).
- _kursiv_ in einer Monospace-Bitmapschrift? → Als Unterstreichung dargestellt; *fett* mit der fetten Variante (FR-012).
- Zeilenhöhe? → 18 Pixel (16 Glyphe + 2), wie das bisherige Layout; Kopf (24) und Fuß (20) bleiben (FR-013).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Karten sehen scharf und gleichmäßig aus (Priority: P1)

Der Nutzer öffnet die Web-UI. Titel, Text, Listen, Checklisten und Auswahl erscheinen in einer klaren Pixelschrift ohne Treppchen oder ausgefranste Kanten. Fett ist fett, abgehakte Punkte sind durchgestrichen, Icons sehen aus wie bisher.

**Why this priority**: Das ist der sichtbare Zweck des Features und schließt den offenen Punkt aus Spec 006 und 007.

**Independent Test**: Web-UI lokal starten, Beispielkarten mit Text, `*fett*`, `_kursiv_`, Umlauten, Checkliste und Auswahl zeigen; jedes Zeichen ist ein Glyph der Schrift (keine Graustufen, kein Systemfont).

**Acceptance Scenarios**:

1. **Given** eine Karte mit Text in sechs Zeilen, **When** sie angezeigt wird, **Then** passt sie wie bisher zwischen Kopf- und Fußzeile, umgebrochen wird nach Wörtern.
2. **Given** `*fett*` und `_kursiv_` im Text, **When** die Karte erscheint, **Then** ist fetter Text mit der fetten Variante gezeichnet und kursiver unterstrichen.
3. **Given** ein Zeichen, das die Schrift nicht kennt (z. B. ein Emoji), **When** die Karte erscheint, **Then** steht dort ein Ersatz-Glyph, die Karte bleibt lesbar.
4. **Given** die Schrift lädt noch, **When** die Seite startet, **Then** steht auf dem Display eine einfache Meldung, danach erscheint die Karte.

---

### User Story 2 - Der Nutzer zeichnet Tiles und Schrift selbst (Priority: P1)

Der Nutzer öffnet `std-table-16-16.png` oder die Schrift-PNG in einem Pixel-Editor (z. B. Aseprite, Piskel, Pixaki), ändert ein Icon oder einen Buchstaben und speichert. Ein Prüfwerkzeug sagt ihm, ob die Datei passt. Nach dem Neuladen der Web-UI ist die Änderung zu sehen.

**Why this priority**: Ausdrücklicher Wunsch des Nutzers; ohne das bleibt die Grafik Code.

**Independent Test**: PNG verändern, Prüfwerkzeug aufrufen (meldet OK), Server liefert die neue Datei mit neuem Versionsmerkmal aus; Übersichtsbild zeigt die Änderung mit Raster und Nummern.

**Acceptance Scenarios**:

1. **Given** eine geänderte, gültige PNG, **When** das Prüfwerkzeug läuft, **Then** meldet es OK und nennt Zellgröße und Zellenzahl.
2. **Given** eine PNG mit Graustufen, falscher Größe oder Interlace, **When** das Prüfwerkzeug läuft, **Then** nennt es den Fehler verständlich (welche Pixel, welche Größe erwartet) und endet mit Fehlercode.
3. **Given** eine Schrift-PNG mit weniger Zellen als Zeichen in der `.fnt`, **When** das Prüfwerkzeug läuft, **Then** meldet es die Abweichung.
4. **Given** eine neue Version einer Datei auf dem Server, **When** der Nutzer die Web-UI neu lädt, **Then** sieht er sofort die neue Version (kein veralteter Cache).
5. **Given** die Dateien, **When** der Nutzer die Übersicht erzeugt, **Then** entsteht ein vergrößertes Bild mit Raster und Zellnummern.

---

### User Story 3 - Dieselben Dateien für den Playdate (Priority: P2)

Ein späterer Playdate-Client lädt dieselben Dateien mit seinen eingebauten Mitteln (Bildtabelle, Schrift), ohne Umwandlung.

**Why this priority**: Gemeinsames Profil 400×240, 1 Bit, tilemap-basiert (Spec 006, FR-018); der Umbau des Playdate-Clients selbst ist nicht Teil dieses Features.

**Independent Test**: Dateinamen, Zellgrößen, Reihenfolge und `.fnt`-Syntax entsprechen der Playdate-SDK-Doku (research.md).

**Acceptance Scenarios**:

1. **Given** die Tiles-Datei, **When** Zelle n (ab 1, links nach rechts, oben nach unten) gelesen wird, **Then** ist sie Tile n der DSL für n = 1–8.
2. **Given** die `.fnt`-Datei, **When** sie gelesen wird, **Then** enthält sie je Glyph eine Zeile „Zeichen Breite“ in der Reihenfolge der Zellen, `space` für das Leerzeichen und `tracking`.

### Edge Cases

- Assets fehlen oder sind kaputt: Die Web-UI zeigt eine verständliche Meldung statt einer leeren Fläche.
- Aufruf ohne Sitzung (öffentlicher Eingang oder Tailnet): 401, wie für die übrige Web-UI; keine anderen Dateien des Repos sind erreichbar (kein Pfad-Ausbruch).
- Pixel-Editor speichert RGBA mit Transparenz statt 1 Bit: wird akzeptiert, solange jedes Pixel schwarz, weiß oder durchsichtig ist.
- Sehr lange Wörter: werden hart umgebrochen bzw. am Rand abgeschnitten wie bisher.
- Tab, Steuerzeichen: werden wie Leerzeichen bzw. Ersatz-Glyph behandelt.

## Requirements *(mandatory)*

### Tiles

- **FR-001**: Das Tileset `std` MUSS als 1-Bit-Bildtabelle mit 16×16-Zellen und 8 Zellen pro Zeile in `assets/tilemap/std-table-16-16.png` vorliegen. Zelle n (1-basiert, links nach rechts, oben nach unten) ist Tile n der DSL.
- **FR-002**: Interne Tiles für Icon-Rahmen und Kästchen (offen, erledigt, vorgemerkt, Haken) MÜSSEN in festen, dokumentierten Zellen liegen; `assets/tilemap/std.json` nennt Name und Bedeutung jeder Zelle.
- **FR-003**: Ein Skript MUSS die PNG einmalig aus den bisherigen Bitmaps erzeugen können, pixelgleich zum bisherigen Aussehen. Danach ist die PNG die Quelle der Wahrheit; der Code enthält keine Tile-Bitmaps mehr.

### Schrift

- **FR-004**: Eine Monospace-Bitmapschrift mit Zellen 8×16 MUSS in normal und fett vorliegen.
- **FR-005**: Jede Schrift MUSS als `.fnt`-Datei im Playdate-Format und Bildtabelle `<name>-table-8-16.png` vorliegen.
- **FR-006**: Zeichenumfang: ASCII 32–126, ÄÖÜäöüß, €, °, „ “ ” ‚ ‘ ’, –, —, …, •, ·, ←↑→↓, ✓ und ein Ersatz-Glyph. Fehlt ein Zeichen in der Quelle, wird es selbst gezeichnet oder weggelassen und dokumentiert.
- **FR-007**: Ein Konverter MUSS die Schrift aus PSF-Konsolenschriften (PSF1 und PSF2 mit Unicode-Tabelle) erzeugen, nur mit der Standardbibliothek.
- **FR-008**: Lizenz und Herkunft der Startschrift MÜSSEN neben den Dateien liegen (OFL-Text, Copyright, Hinweis auf den reservierten Namen); die abgeleitete Schrift trägt einen eigenen Namen.

### Werkzeuge

- **FR-009**: Ein Werkzeug MUSS eine vergrößerte Übersicht (Raster, Zellnummern in der eigenen Pixelschrift) von Tiles und Schrift als PNG erzeugen.
- **FR-010**: Ein Werkzeug MUSS Dateien prüfen: nur Schwarz, Weiß oder Transparenz; Größe ein Vielfaches der Zelle; Zahl der Zellen passend zur `.fnt` bzw. `std.json`; Interlace wird mit klarer Meldung abgelehnt. Es liest 1-Bit- und 8-Bit-Graustufen-, RGB- und RGBA-PNGs (auch Palette), nur mit der Standardbibliothek.
- **FR-011**: Eine Anleitung MUSS beschreiben, wie Tiles und Schrift in einem beliebigen Pixel-Editor bearbeitet werden (Raster, Zellgrößen, Farben, Dateinamen, Prüfen, Übersicht).

### Web-Renderer

- **FR-012**: Die Web-UI MUSS beim Start Tiles und beide Schriften laden und ALLEN Karten-Text mit der Bitmapschrift zeichnen: *fett* mit der fetten Variante, _kursiv_ als Unterstreichung, durchgestrichen als Linie, Umbruch nach Wörtern bei fester Zeichenbreite, unbekannte Zeichen als Ersatz-Glyph. Nur die Lade- bzw. Fehlermeldung vor dem Laden darf ohne Bitmapschrift gezeichnet werden.
- **FR-013**: Das Layout MUSS erhalten bleiben: Zeilenhöhe 18, Kopf 24, Fuß 20, sechs Zeilen Inhalt passen weiterhin.
- **FR-014**: Der Schwellwert auf 1 Bit nach dem Zeichnen MUSS als Sicherung bleiben.

### Server

- **FR-015**: Der Server MUSS die Dateien unter einem eigenen Pfad der Web-Zone ausliefern, nur für Nutzer mit gültiger Sitzung (Tailnet und öffentlicher Eingang wie die übrige Web-UI), nur Dateien aus den Ordnern für Tiles und Schriften und nur mit den Endungen `.png`, `.fnt`, `.json`.
- **FR-016**: Die Auslieferung MUSS passende Content-Types und ein Versionsmerkmal (ETag) mit Pflicht zur Nachfrage senden, damit neue Versionen sofort sichtbar sind; unveränderte Dateien werden mit 304 bestätigt.
- **FR-017**: Der Ordner der Assets MUSS relativ zum Repo gefunden werden und per Umgebungsvariable einstellbar sein.

### Key Entities

- **Bildtabelle**: PNG, deren Fläche in gleich große Zellen geteilt ist; Zelle n ab 1.
- **Tileset-Beschreibung** (`std.json`): Zellgröße, Spalten, je Zelle Nummer, Name, Bedeutung, ob DSL-Tile oder intern.
- **Schrift** (`.fnt`): Liste der Zeichen mit Breite in Zellreihenfolge, `tracking`; dazu die Bildtabelle.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100 % des Kartentexts (Kopf, Inhalt, Auswahl, Fuß) bestehen aus Glyphen der Bitmapschrift; die Web-UI ruft für Karten kein `fillText` mehr auf.
- **SC-002**: Die erzeugte Tiles-PNG stimmt Pixel für Pixel mit den bisherigen Bitmaps überein (Test).
- **SC-003**: Eine geänderte Datei ist nach einem Neuladen der Seite sichtbar, ohne Neustart des Servers.
- **SC-004**: Das Prüfwerkzeug erkennt jede der Fehlerklassen (Graustufen, Größe, Zellenzahl, Interlace) in Tests.
- **SC-005**: Ohne Sitzung liefert der Server keine Asset-Datei aus, und kein Pfad außerhalb der Asset-Ordner ist erreichbar (Tests).

## Assumptions

- Startschrift ist `Uni2-Terminus16` bzw. `Uni2-TerminusBold16` aus dem Paket der Konsolenschriften (PSF1, 512 Glyphen, Unicode-Tabelle). ✓ fehlt dort und wird im Konverter selbst gezeichnet.
- Hintergrund der PNGs ist transparent (weiß + Transparenzmarke), damit der Playdate die Glyphen ohne weißen Kasten über beliebigen Grund zeichnet; Editoren dürfen weiß oder transparent speichern.
- Der Pfad `/web/assets/{name}` ist bereits durch Karten-Assets des Servers belegt; die neuen Dateien bekommen einen eigenen Pfad (Plan).
- Die Web-UI bleibt ohne Build und Bibliotheken.
- Der Playdate-Client wird hier nicht umgebaut; er nutzt weiter seine Systemschrift, bis eine eigene Spec das ändert.

## Betroffene arc42-Kapitel

| Kapitel | Änderung bei Umsetzung |
| --- | --- |
| [5 Bausteinsicht](../../docs/arc42/05-bausteinsicht.md) | Neue Bausteine `assets/` (Tilemap, Schriften) und `tools/tilemap/`; Web-Renderer lädt Assets |
| [8 Querschnittliche Konzepte](../../docs/arc42/08-querschnittliche-konzepte.md) | Neues Konzept „Tilemap und Schrift als Assets“ |
| [9 Architekturentscheidungen](../../docs/arc42/09-architekturentscheidungen.md) | ADR: Playdate-imagetable- und `.fnt`-Format, Terminus (OFL) als Startschrift |
| [11 Risiken](../../docs/arc42/11-risiken.md) | Lizenz (reservierter Name), Abweichung Playdate-Lader, Zeichenumfang |
| [12 Meilensteine](../../docs/arc42/12-meilensteine.md) | Bitmapschrift und Tilemap als Datei erledigt |
| [13 Offene Fragen](../../docs/arc42/13-offene-fragen.md) | Playdate-Client auf eigene Schrift umstellen; weitere Schriftgrößen |

Außerdem `docs/karten-dsl.md` (Tileset als Datei, Schrift, Zeilenmaße), Spec 006 (Clarification erledigt), Devlog und Backlog.
