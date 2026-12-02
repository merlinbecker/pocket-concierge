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
