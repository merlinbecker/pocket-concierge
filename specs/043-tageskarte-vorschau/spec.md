# Feature Specification: Tageskarte als Vorschau auf /karten/

**Feature Branch**: `043-tageskarte-vorschau`

**Created**: 2026-12-02

**Status**: umgesetzt (02.12.)

**Input**: Wunsch des Nutzers (02.12., über den Concierge): Auf `/karten/` soll oben ein Abschnitt „Tageskarte“ die aktuelle Tageskarte (Typ `heute`, neueste Fassung) so zeigen, wie sie aus der Tilemap gerendert wird, je Profil ein Bild, damit Nutzer und Concierge gemeinsam über das Layout sprechen können. Ein Schalter „Raster“ blendet das Tile-Raster als Gitter ein; beim Zeigen auf eine Zelle erscheint die Tile-ID. Nur serverseitig aus der Tilemap rendern, nichts speichern, Zugriff wie die übrigen Endpunkte von `/karten/`.

Baut auf Spec 023 (Kartenverteiler, `contracts/ui-api.md`), 040 (keine Bilder in der Datenbank, Rechte des Eigentümers), 041 (nur `heute`) und 042 (Tile-Raster, `contracts/tile-raster.md`) auf. Betroffene arc42-Kapitel: 5 (Bausteinsicht, Web-API des Kartenverteilers), 8 (Konzept Tile-Raster: Vorschau).

## Überblick

Seit Spec 042 entsteht jede Karte als Raster aus Tile-IDs (Zellen 8×16) und erst daraus als Bild. Die Seite `/karten/` zeigt bisher nur im Verlauf eines Geräts eine Vorschau einer einzelnen Fassung im Profil dieses Geräts. Für Gespräche über das Layout fehlt der Blick auf die Tageskarte in allen drei Profilen nebeneinander, und es fehlt die Möglichkeit, eine Stelle im Bild eindeutig zu benennen („Zeile 4, Spalte 12, das Tile mit der Linie“).

Neu ist ein Abschnitt „Tageskarte“ ganz oben auf `/karten/`:

- je Profil ein Bild der aktuellen Tageskarte: Playdate und Web (`playdate-400x240`, 50×15, schwarz-weiß), Rabbit R1 (`r1-240x282`, 30×17, Variante `r1` in Leuchtorange wie am Gerät), PicPak (`picpak-400x300`, 46×17, Farbvariante des Rahmens),
- ganzzahlig vergrößert (scharfe Pixel, Faktor 1 bis 3 nach Breite des Fensters),
- Schalter „Raster“ legt das Zellgitter (8×16) über die Bilder; Zeigen (Maus) oder Tippen auf eine Zelle zeigt Spalte, Zeile, Tile-ID, Zellnummer, Stil mit Invertiert-Bit und, falls bekannt, das Zeichen bzw. den Glyph-Namen.

## Annahmen dieser Spec

- **Welche Fassung:** Die aktuelle Fassung (`karten.aktuell`) der Karte mit Schlüssel `heute-T` des laufenden Rahmentags (Tageswechsel 05:30, wie überall im Verteiler), gleich aus welcher Quelle und auch vorgerollt (Spec 039, Nachtrag 02.12.). Gibt es sie nicht, die jüngste Fassung irgendeiner Karte vom Typ `heute`, mit Hinweis „nicht von heute“. Begründung: Es geht um das Layout; eine ältere Karte ist dafür besser als gar keine, und der Hinweis verhindert Verwechslung. Die Seite löst dabei **keine** Prüfung (`Verteiler.check`) aus: Ansehen bestellt nichts beim Concierge und rollt nichts vor.
- **Gleiche Grundlage wie an den Geräten:** Gerendert wird die Fassung mit `tileraster.render(karte, profil)` ohne Stempel. Die Zusätze, die nur der Bilderrahmen beim Abruf ergänzt („Stand HH:MM“, erzwungene Phase `abend` im Abschluss-Fenster, Spec 036/041), fehlen in der Vorschau. Begründung: Sie hängen von Uhrzeit und Profil eines bestimmten Rahmens ab; das Layout ist dasselbe.
- **Farbe des PicPak:** Die Farbvariante kommt wie beim Rahmen aus `tileraster.variant_for("picpak-400x300")`, also `PDC_PICPAK_THEME` (`rot` oder `gelb`, Standard `rot`). Eine Einstellung je Gerät gibt es nicht; damit ist „die für das Gerät eingestellte Farbe“ bei jedem Rahmen dieselbe. Kommt später eine Farbe je Gerät, zeigt die Vorschau bei mehreren verschiedenen Farben den Standard.
- **Bild und Raster getrennt:** Die Raster (wie `to_wire`) kommen als JSON aus einem neuen Endpunkt, die Bilder aus dem bestehenden `GET /karten/api/vorschau/<seq>?profil=…` (Spec 042, C004). Beide rendern dieselbe Fassung mit derselben Funktion, darum passen Gitter und Bild Zelle für Zelle. Begründung: kein zweiter Bild-Endpunkt, der Browser lädt die Bilder parallel und kann sie bei unveränderter Fassung behalten.
- **Nichts speichern:** Raster und Bilder entstehen bei jedem Abruf neu (Spec 040, FR-020); kein Cache in Datenbank oder Datei. Die Seite lädt Bilder nur neu, wenn sich die Fassung ändert.
- **Benennung der Tiles:** Zu jeder im Raster vorkommenden Zellnummer liefert der Server das Zeichen (mit „fett“) oder den Glyph-Namen aus `pocket.json`. Begründung: „Zelle 301“ sagt im Gespräch wenig, „frame-tl“ oder „„T“ fett“ schon.

## User Scenarios & Testing

### US1 – Tageskarte in allen Profilen ansehen (P1)

Der Nutzer öffnet `/karten/` und sieht oben die Tageskarte dreimal: Playdate/Web schwarz-weiß, R1 orange, PicPak in der Farbe des Rahmens, scharf vergrößert.

**Abnahme:** (1) Mit Tageskarte liefert `GET /karten/api/tageskarte` die Fassung und je Profil ein Raster mit `w`, `h` und `len(t) == w·h` (50×15, 30×17, 46×17) sowie den Pfad des Bildes. (2) Das Bild ist ein PNG in Bildschirmgröße des Profils, für R1 mit der Palette `r1`, für PicPak mit der Palette aus `variant_for`. (3) Ohne Tageskarte: `karte: null`, freundlicher Hinweis, keine Bilder.

### US2 – Über eine Stelle sprechen (P1)

Der Nutzer schaltet „Raster“ ein, zeigt auf eine Zelle und liest „Spalte 12, Zeile 4 · ID 4397 (0x112D) · Zelle 301 · Stil 1 (invertiert) · Glyph rule-mid“.

**Abnahme:** (1) Das Gitter liegt genau auf den Zellen (Versatz des Profils berücksichtigt, z. B. PicPak 16/14 px). (2) Die Angaben stimmen mit dem Raster überein (Test der Rechenfunktionen in node). (3) Tippen auf dem Telefon zeigt dieselben Angaben.

### US3 – Zugriff (P1)

**Abnahme:** Ohne Zone der Frontdoor 404 (wie alle Endpunkte von `/karten/`); im Tailnet und für den Eigentümer von außen 200, auch mit H1 (nur lesen).

## Requirements

- **FR-001** Neuer Endpunkt `GET /karten/api/tageskarte` (Web-Socket, nur lesend, Rechte wie `/karten/api/uebersicht`) mit `{tag, zelle, karte, hinweis?, profile[]}`; je Profil `{profil, titel, variante, bildschirm, versatz, raster, bild, zeichen}`. `raster` wie `tileraster.to_wire`.
- **FR-002** Auswahl der Fassung nach den Annahmen; reiner Lesezugriff ohne Seiteneffekte.
- **FR-003** Bilder über `GET /karten/api/vorschau/<seq>?profil=<profil>`; Variante je Profil aus `variant_for` (R1 `r1`, PicPak nach `PDC_PICPAK_THEME`).
- **FR-004** Nichts wird gespeichert, weder in der Datenbank noch als Datei.
- **FR-005** Seite: Abschnitt „Tageskarte“ zuoberst, Bilder mit `image-rendering: pixelated` und ganzzahligem Faktor 1–3 nach Breite, Schalter „Raster“ (Gitter der Zellgröße der Tilemap), Angaben zur Zelle beim Zeigen und Tippen, Hinweis ohne Karte. Alle Texte vom Server über `textContent`.
- **FR-006** Die Seite lädt die Tageskarte mit der Übersicht (alle 30 s) und lädt Bilder nur bei geänderter Fassung neu.

## Success Criteria

- **SC-001** Nutzer und Concierge können eine Stelle der Tageskarte mit Spalte, Zeile und Tile benennen, ohne Code zu lesen.
- **SC-002** Kein neuer Speicher: Datenbankgröße und Dateien ändern sich durch Aufrufe der Vorschau nicht.
- **SC-003** Tests: Endpunkt (Zugang, leer, je Profil, Rasterdaten, Rückfall auf ältere Karte, keine Seiteneffekte), Rechenfunktionen der Seite in node.

## Nachtrag 02.12.: Tileset ansehen

**Input**: Wunsch des Nutzers (02.12., über den Concierge): Unter der Vorschau der Tageskarte soll ein Abschnitt „Tileset“ das ganze Tileset zeigen, also alle Zellen der Tilemap als Raster (Bild und Gitter). Zeigen oder Tippen auf ein Tile nennt ID (dezimal und hex), Zeichen bzw. Name und Stil. Umschaltbar zwischen den Farbvarianten `mono`, `r1` und den PicPak-Varianten. Nur serverseitig aus der Tilemap gerendert, nichts auf Platte oder in der Datenbank, Zugriff wie die übrigen lesenden Endpunkte; kein Auftrag, kein externer Dienst.

### Annahmen

- **Was „das Tileset“ ist:** die Bildtabelle der Tilemap (`pocket.json`: `columns` × `rows` Zellen zu `cell` Pixeln, heute 50×15 Zellen zu 8×16, 750 Zellen). Das Bild zeigt die Tabelle an ihrer Stelle: Zelle `n` liegt bei Spalte `(n − 1) mod columns`, Zeile `(n − 1) div columns`. Leere Felder der Tabelle bleiben sichtbar leer. Begründung: So sieht man auch, wo noch Platz für neue Tiles ist (Vertrag 042, § 1, Bereiche).
- **Stile:** Die Tilemap kennt die Stile aus `pocket.json` (`styles`: 0 normal, 1 invertiert, 2 Akzent, 3 Akzentfläche, 5 markiert, 7 heute). Die Seite hat einen Schalter „Stil“; das ganze Tileset wird in diesem Stil gerendert, und die Angabe zum Tile nennt die Tile-ID mit diesem Stil (`zelle | stil << 12`). Bei den Varianten mit zwei Farben (`mono`, `r1`) sehen die Stile 2–7 aus wie 0 bzw. 1, so wie die Farbtabelle der Variante es festlegt; die Seite rendert genau diese Tabelle und bildet nichts eigenmächtig ab.
- **Varianten:** `mono` und `r1` (Farbvarianten der Profile mit zwei Farben) und die PicPak-Varianten, wie `variant_for("picpak-400x300", theme)` sie für die bekannten Themes liefert (`picpak-rot`, `picpak-gelb`); nur Varianten, die in `pocket.json` stehen. Vorauswahl `mono`.
- **Namen:** Zu jeder belegten Zelle liefert der Server das Zeichen mit Schrift (normal, fett und, nur zum Ansehen, fett invertiert, Vertrag 042 § 1) oder den Glyph-Namen; dazu nennt die Seite das HansDither-Tile (`T = ⌈n / 2⌉`, links oder rechts), weil Tiles dort bearbeitet werden.
- **Speicher:** Das PNG je (Variante, Stil) entsteht beim ersten Abruf und bleibt im Speicher des Dienstes (LRU, höchstens 32 Bilder, je wenige KB); kein Cache auf Platte oder in der Datenbank. Die Tilemap ändert sich nur mit einem Update, das den Dienst neu startet.

### US4 – Tileset ansehen (P2)

Der Nutzer scrollt unter die Tageskarte, wählt „r1“ und „invertiert“ und tippt auf ein Tile: „Spalte 2, Zeile 0 (ab 0, Index 2) · ID 4099 (0x1003) · Zelle 3 · Stil 1 (invertiert) · Glyph check · HansDither-Tile 2 links“.

**Abnahme:** (1) `GET /karten/api/tileset` liefert Zellgröße, Spalten, Zeilen, Varianten mit Farben je Stil, Stilnamen und Namen der Zellen. (2) `GET /karten/api/tileset/bild?variante=…&stil=…` liefert ein PNG in Tabellengröße (400×240) mit der Palette der Variante; unbekannte Variante oder Stil → 400. (3) Zugang wie `/karten/api/tageskarte` (ohne Zone 404, Tailnet und Eigentümer von außen 200, auch mit H1). (4) Keine neuen Zeilen in der Datenbank, keine Dateien. (5) Am Telefon scrollt nur der Kasten des Tilesets, nicht die Seite.

### Requirements (Nachtrag)

- **FR-007** `GET /karten/api/tileset` (nur lesen, `who()`): `{name, version, zelle, spalten, zeilen, stile: {"<s>": name}, varianten: [{name, farben: {"<s>": [Tinte, Papier]}}], standard: "mono", zeichen: {"<zelle>": {zeichen, fett, schrift} | {glyph}}, bild: "tileset/bild"}`.
- **FR-008** `GET /karten/api/tileset/bild?variante=<v>&stil=<s>`: PNG der ganzen Tabelle, jede Zelle `n` als Tile-ID `n | s << 12` über `to_png`; 400 bei unbekannter Variante oder unbekanntem Stil, 503 ohne Pillow. Cache nur im Speicher.
- **FR-009** Seite: Abschnitt „Tileset“ unter der Tageskarte mit Auswahl „Variante“ und „Stil“, Schalter „Gitter“ (an), Bild ganzzahlig vergrößert (mindestens 2, damit Tiles am Telefon antippbar sind, höchstens 3) mit `image-rendering: pixelated` in einem eigenen scrollbaren Kasten; Angaben beim Zeigen und Tippen über dieselben Funktionen wie bei der Tageskarte (`scaleFor`, `cellAt`, `describe`). Geladen einmal beim Öffnen der Seite, nicht alle 30 s.
