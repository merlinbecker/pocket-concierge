# Feature Specification: PicPak mit eigenem Layout, Innenabstand und vier Farben

> **Status:** umgesetzt, teils ersetzt durch Spec 032 und 042 · Stand 2026-12-01  
> Eigenes Layout, Innenabstand und vier Farben gelten. Die Zeilen folgen [Spec 032](../032-tageskarte-gerade-dran/spec.md); das Bild entsteht künftig nur aus der Tilemap (Spec 042).

**Feature Branch**: `main` (kein eigener Branch, wie Spec 007 bis 020)

**Created**: 2026-11-30

**Status**: Umgesetzt (2026-11-30)

**Input**: Rückmeldung des Nutzers zum ersten Bild auf dem echten E-Ink-Rahmen (Profil `picpak-400x300`, Spec 014): „Das Profil ist ab jetzt bewusst getrennt vom Playdate- bzw. Web-400×240-Layout. Nur Tilemap und Schrift bleiben für alle gleich. (1) Innenabstand rundum 1 Tile (16 px): Auf dem Gerät werden die Ränder angeschnitten (oben Wochentag-Buchstaben und Stempel, unten ‚+n weitere‘, rechts der Rand). Nutzfläche 368×268, Rand weiß. Layout neu verteilen, Zeilenregel an die neue Höhe anpassen. (2) Farbe: Der Rahmen kann Schwarz, Weiß, Rot, Gelb (Ankerfarben des Bilderrahmen-Dienstes), gerendert mit dither=none, also exakt diese Werte, ohne Antialiasing. Flächen dürfen farbig sein. Erlaubt: schwarz auf weiß bzw. gelb, weiß auf rot bzw. schwarz; nie gelber Text auf weiß, nie roter Text auf gelb; ein Test prüft das. Zwei Farbvarianten als Theme des Profils. Web-Vorschau mit denselben Farben und demselben Layout, Paritätstest weiter pixelgenau. `/internal/render/picpak` bekommt `theme`, Standard per Server-Konfiguration. (3) Vorschau beider Varianten für den Nutzer. (4) Tests und Doku.“

## Überblick

Das Profil `picpak-400x300` war bisher ein Ableger des Web-Layouts 400×240 mit 60 px mehr Höhe, schwarz-weiß und bis an den Bildrand gezeichnet. Auf dem echten Rahmen schneidet die Blende den Rand ab. Ab jetzt hat PicPak ein **eigenes Layout** mit 16 px weißem Rand und eine **Farbpalette aus vier Farben** in zwei Varianten. Gemeinsam mit Playdate und Web bleiben nur Tileset `std`, Schrift `pocket-8x16` und die Kartenlogik (DSL).

## Clarifications

### Session 2026-11-30 (Vorgaben des Nutzers, nicht neu zu fragen)

- Rand? → Rundum 16 px weiß, Nutzfläche 368×268 bei (16,16).
- Farben? → Genau (0,0,0), (255,255,255), (255,0,0), (255,255,0), keine Zwischentöne.
- Text? → Nur schwarz auf weiß oder gelb und weiß auf rot oder schwarz.
- Varianten? → Zwei Themes, Standard per Server-Konfiguration.
- Playdate und Web 400×240? → Unverändert.

### Annahmen dieser Spec

- **Themes** `rot` („kräftig“, Standard) und `gelb` („dezent“). `rot`: Datumsblock, heutiger Tag in der Wochenleiste, Stempel, Schraffur, Abschnitts-Icons und Kopf der Elementkarten rot mit weißer Schrift, nächster Termin gelb hinterlegt mit schwarzer Schrift. `gelb`: Grundton schwarz-weiß wie bisher (Datumsblock und Kopf schwarz), gelb hinterlegt nur der heutige Tag und der nächste Termin, rot nur der Stempel.
- **Konfiguration** `PDC_PICPAK_THEME` (Umgebung von pocket-server bzw. des Upload-Dienstes); unbekannte Werte → `rot`. Der Endpunkt nimmt `?theme=rot|gelb`, unbekannt → 400.
- **Web-Vorschau**: `/concierge/?profile=picpak&theme=gelb`; ohne `theme` `rot`. Die Web-UI kennt die Server-Konfiguration nicht.
- **Zeilenregel neu**: Die Listen der Tages- und Abendkarte haben zusammen **7 Zeilen** (statt 9): zuerst je bis zu 3, freie Zeilen zuerst an die obere Liste, dann an die untere, je höchstens 6; eine leere Liste belegt eine Zeile für ihren Hinweis. Beispiele: 5 Termine und 6 To-dos → 4 + 3; 1 und 8 → 1 + 6; 6 und 6 → 4 + 3; 0 und 6 → Hinweis + 6.
- **Fußzeile** „+n weitere“ innerhalb der Nutzfläche (Linie bei y 264), nur bei Layout-Karten.
- **PNG** als Palettenbild (Farbtyp 3) mit genau vier Paletteneinträgen, 2 Bit je Pixel. Der Bilderrahmen-Dienst nimmt jedes PNG.
- **Upload-Dienst** (Spec 020) rendert weiter mit `picpak.render_png(card)` und bekommt damit das Standard-Theme aus seiner Umgebung; an Spec 020 wird nichts geändert.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Karte passt in den sichtbaren Bereich (Priority: P1)

Der Rahmen zeigt die Tageskarte ohne abgeschnittene Inhalte.

**Independent Test**: `server/.venv/bin/python server/picpak.py --card server/tests/fixtures/picpak/heute.json -o heute.png`; der äußere 16-px-Rand ist weiß.

**Acceptance Scenarios**:

1. **Given** jede Karte der Fixtures in jedem Theme, **Then** sind alle Pixel außerhalb von (16,16)–(384,284) weiß.
2. **Given** 6 Termine und 6 To-dos, **Then** zeigt die Karte 4 + 3 Einträge, „+5 weitere“ und die letzte Zeile endet über der Fußzeile.

### User Story 2 – Farbe (Priority: P1)

**Acceptance Scenarios**:

1. **Given** jede Karte in jedem Theme, **Then** enthält das PNG nur die vier Ankerfarben, die Palette hat genau vier Einträge.
2. **Given** jede Textstelle, **Then** ist die Schrift schwarz auf weiß/gelb oder weiß auf rot/schwarz.
3. **Given** `?theme=gelb`, **Then** liefert der Endpunkt die gelbe Variante; ohne `theme` das konfigurierte Standard-Theme.

### User Story 3 – Web-Vorschau gleich (Priority: P2)

1. **Given** die Fixtures, **When** render.js sie im Profil picpak mit Theme rendert, **Then** gleicht das Ergebnis pixelgenau (RGB) den Referenzbildern des Servers.

### Edge Cases

- Unbekanntes Theme in CLI → Exit 2; im Endpunkt → 400; in der Konfiguration → `rot`.
- Kaputte Karten zeichnen weiterhin ein Bild ohne Absturz.

## Requirements *(mandatory)*

- **FR-001**: Rand 16 px weiß, alles Gezeichnete innerhalb 368×268.
- **FR-002**: Nur Schwarz, Weiß, Rot, Gelb; Palette-PNG mit vier Einträgen; ohne Glättung.
- **FR-003**: Textfarben nur in den erlaubten Kombinationen; ein Test prüft jede Textstelle am fertigen Bild.
- **FR-004**: Themes `rot` und `gelb`; Standard `PDC_PICPAK_THEME`, sonst `rot`; CLI `--theme`, Endpunkt `theme`.
- **FR-005**: Zeilenregel mit 7 Zeilen wie oben.
- **FR-006**: render.js zeichnet das Profil pixelgleich (Paritätstest mit Fixtures je Theme).
- **FR-007**: Profil `playdate-400x240` unverändert.

## Success Criteria

- **SC-001**: pytest und node-Test grün, Fixtures beider Themes pixelgleich.
- **SC-002**: Vorschau beider Varianten auf der Entwurfsseite des Concierge (außerhalb des Repos).
