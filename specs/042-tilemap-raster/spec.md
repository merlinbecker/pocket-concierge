# Feature Specification: Karten als Tile-Raster

**Feature Branch**: `042-tilemap-raster`

**Created**: 2026-12-01

**Status**: umgesetzt (02.12.): Pakete A–F gebaut; G (Altformat entfernen) später mit Freigabe des Nutzers

**Input**: Vorgaben des Nutzers (01.12., über den Concierge):
1. Fehler: Die Playdate-App zeichnet Schrift aus den Rückfall-`elements` mit der Systemschrift statt aus der gemeinsamen Tilemap. Künftig werden alle Karten auf allen Geräten aus der Tilemap gerendert, vor allem auf dem Playdate.
2. Übertragung radikal vereinfachen: Geräte mit Tilemap (Playdate, Web, R1) bekommen nur noch das Raster der Tile-IDs (Breite, Höhe, Liste der IDs). Der Server rendert Karte → Raster je Profil, die Clients zeichnen nur Tiles. Interaktion mit minimalem Zusatz.
3. PicPak bekommt weiter ein Bild, aber nur aus der Tilemap erzeugt. Nirgends Schrift-Rendering an der Tilemap vorbei.
4. Die R1-Farbe (Leuchtorange) wird eine Farbvariante der Tilemap.
5. Kurswechsel (01.12., abends): Die Tilemap wird nicht neu gezeichnet. Quelle ist das gemeinsam in HansDither erarbeitete Projekt „pocket-tilemap“ (16×16-Tiles, 25 je Zeile, Frame 1 = alle Tiles, Schriften mit zwei Zeichen je Tile). Der Nutzer bearbeitet Tiles in HansDither, ein Importwerkzeug bringt sie ins Repo.
6. Entscheidungen des Nutzers (01.12.): Aktionen-Overlay entfällt, A bzw. die Seitentaste hakt direkt ab (mit Vormerkung, zweiter Druck macht wieder offen), `choices` sind Zeilen im Fenster. PicPak rastet auf 8×16 ein. Der R1 bekommt ein Tile-Raster. „Gerade dran“ hat auf allen Geräten eine Abschnittsüberschrift wie „Termine“ und „To-dos“, der Inhalt steht eine Zeile darunter, eine Zeile lang. Die HansDither-Tilemap darf frei ergänzt und umgeordnet werden, das Hochladen übernimmt der Nutzer.

Vertrag: [contracts/tile-raster.md](contracts/tile-raster.md). Baut auf Spec 010 (Tilemap und Schrift), 012 (Aktionen), 013 (Tageskarte), 014 (Profile), 021 (PicPak-Layout), 023 (Kartenverteiler), 032 (Gerade dran), 033 (eine Ansicht mit Fenster), 039 (Bild-Abruf) und auf der laufenden Spec 041 (nur Kartenart heute) auf. Betroffene arc42-Kapitel: 4, 5, 6, 8, 9 (neues ADR), 11, 12, 13, 14.

## Überblick

Heute gibt es drei Renderer für dieselbe Karte: `server/web/render.js` (Web und R1, mit Canvas, Rechtecken und Linien), `server/picpak.py` (pixelgleicher Spiegel für den Bilderrahmen) und `playdate/source/renderer.lua` (Systemschrift, nur die Rückfall-`elements`). Sie laufen auseinander, und der Playdate zeigt die Tageskarte gar nicht im Layout.

Künftig gibt es **einen** Renderer im Server (Python): Karte + Profil → Raster aus Tile-IDs in Zellen zu 8×16. Schrift, Icons, Linien, Kästchen und große Ziffern sind Glyphs einer gemeinsamen Tilemap `pocket`. Sie ist Frame 1 des HansDither-Projekts „pocket-tilemap“, in halbe Tiles geschnitten. Clients setzen nur Tiles und invertieren für den Fokus. Das Bild für den Rahmen entsteht aus demselben Raster mit vier Farben.

## Entscheidungen und Begründung

### E1 – Raster aus 8×16-Zellen, eine Tilemap mit Schrift

Die Schrift ist monospace 8×16 und lässt sich nicht teilen. Icons (16×16) passen als Paar zweier 8×16-Glyphs, die großen Ziffern (24×48) genau in 3×3 Zellen. Ein Raster aus 16×16-Zellen bräuchte dagegen Schrift auf 16 px Breite (halb so viele Zeichen je Zeile) oder zwei Zeichen je Tile (65 000 Kombinationen). Darum: **Zelle 8×16, eine Tilemap `pocket` mit Grafik und Schrift**.

**Zell-ID = halbes HansDither-Tile** (Vertrag § 1): `n = 2·p + h + 1` mit `p` = Stelle des Tiles in Frame 1 (Zeile·25 + Spalte) und `h` = links/rechts. Das ist dasselbe wie die zeilenweise Nummer im 50×15-Raster der 8×16-Zellen, ab 1. Begründung:
- Die HansDither-Tilemap legt die Schrift schon mit zwei Zeichen je Tile ab. Mit halben Tiles wird jedes Zeichen genau eine Zelle, und ein Zeichen `i` einer Schrift hat die ID `Basis + i`, ohne Umrechnung.
- Frame 1 als Bild ist zugleich die Bildtabelle `pocket-table-8-16.png` (400×240). `n` ist direkt der Index für `imagetable:getImage(n)` auf dem Playdate und die Zelle im Web-Atlas. Kein Abbildungsschritt, keine zweite Nummerierung.
- 750 Zellen passen in 12 Bit, Bits 12–14 bleiben für die Stile frei. `0` ist die leere Zelle, weil es keine Zelle 0 gibt.
- Die Nummer hängt nur an der Stelle in Frame 1, nicht an der Reihenfolge im Sheet, die HansDither beim Speichern neu vergibt.
- Icons belegen zwei Zellen, große Ziffern 3×3 Zellen. Namen → IDs stehen in `pocket.json`, kein Paket schreibt Zahlen fest.

Ab Version 2 bleiben Tiles an ihrer Stelle, neue kommen in freie Felder (Vertrag § 1, Stabilität).

Maße je Profil: 400×240 → **50×15** ohne Rand. 240×282 → **30×17**, 5 px Rand oben und unten. 400×300 → **46×17** mit 16 px Rand links und rechts und 14 px oben und unten, was dem heutigen 16-px-Rand des Rahmens nahekommt. Den Rand füllt das Papier.

### E2 – Linien, Inversion, Kästchen

- **Inversion als Bit 12 der ID**: Sie verdoppelt die Tilemap nicht, auf dem Playdate entsteht die invertierte Tabelle einmal beim Laden. Die HansDither-Tilemap hat schon einen Block „fett invertiert“. Er ist genau die Umkehrung von „fett“ und bleibt zum Ansehen in HansDither, der Renderer nutzt ihn nicht (`hansdither.py import` meldet, wenn er abweicht). Ein Block „normal invertiert“ ist darum unnötig. Für Fokus und vier Farben braucht es die Stilbits ohnehin. Eine volle Fläche ist `0x1000` (leeres Glyph, invertiert). Damit werden der Datumsblock, der erste Termin, der heutige Wochentag und der Stempel zu invertierten Zellen.
- **Fokus = Inversion des Fokusziels**, lokal im Client (XOR auf Bit 12). Der Rahmen um die fokussierte Zeile entfällt.
- **Linien** sind Glyphs: Abschnittslinie (`rule-mid`), Trennlinie über der Fußzeile (`rule-bottom` in der Zeile davor), Fensterrahmen (`frame-*`), Fortschritt (`bar-*`), Punkte der Woche (`dots-*`). Sie kommen als neue 8×16-Glyphs in Zeile 1 von Frame 1 dazu. Senkrechte Trenner der Woche entfallen, die Spalten haben Abstand.
- **Unterstreichen und Durchstreichen** gibt es in `tiles-1` nicht. Je Schrift und Linie wäre das ein Block von 61 Tiles, Frame 1 hat dafür keinen Platz (375 Tiles, davon 183 für die drei Schriften). `_kursiv_` wird normal gesetzt, Erledigtes zeigt `box-done`. Wer es zurück will: neue Tilemap-Version mit einem Block, z. B. „normal durchgestrichen“ (offener Punkt 2).
- **Kästchen** offen, erledigt und vorgemerkt sind Glyph-Paare wie heute die Tiles 10–12.

### E3 – Wire-Format

JSON `{v, w, h, t}`, `t` als Zahlenliste, dazu optional `f` (Fokusziele), `st` (Statusfeld) und `fix` (feste Zeilen beim Scrollen). JSON statt Base64-Uint16, weil `json.decode` auf dem Playdate in C läuft und Lua Base64 erst mühsam dekodieren müsste. Eine Tageskarte (750 Zellen, meist `0`) ist etwa 3 KB groß. RLE ist eine spätere Option (`tiles-2`). Gerendert wird je **Fassung** (`seq`) und **Profil** (`geraete.profil`), das Ergebnis liegt in einem LRU im Speicher. Es gibt keinen eigenen Endpunkt und kein ETag, die Lieferung läuft wie heute über den Cursor von `/inbox` und `/events`.

### E4 – Interaktion minimal: Fokusziele mit Aktions-Werten, kein Aktionen-Overlay (entschieden 01.12.)

- Jedes Fokusziel trägt die fertige Interaktion (`a`), die der Client unverändert an `POST /interaction` schickt. Der Endpunkt bleibt gleich.
- **Fokus lokal**: Ein Server-Rundweg je Kurbelrast wäre zu langsam und würde offline nicht gehen.
- **Abhaken direkt**: A bzw. die Taste auf einem fokussierten To-do schickt `check` bzw. `uncheck`. Das **Aktionen-Overlay aus Spec 012 entfällt** (Entscheidung des Nutzers). Vertippt sich jemand, macht ein zweiter Druck `uncheck`. Auf dem R1 ohne Zurück-Taste schließt ein eigenes Fokusziel „Zurück“ (`close`) das Fenster.
- **Vormerkung (pending)**: `p` im Fokusziel sind die Zellen, die der Client nach dem Senden sofort setzt (Kästchen „vorgemerkt“, Uhr rechts). So gibt es auch offline eine Rückmeldung. Die abgeleitete Fassung des Kartenverteilers (`mark_item`, `pending`) ersetzt sie, sobald sie ankommt.
- **Fenster (Spec 033)**: Jede Karte außer der Tageskarte kommt als eigenes Raster mit `ansicht: "fenster"`, vom Server in Fenstergröße gerendert, mit Rahmen und Titel. `choices` sind Zeilen im Fenster und Fokusziele mit `choose`. Der Client legt das Fenster über das Basisraster. B schließt das Fenster lokal, eine Auswahl sendet und schließt.
- **Scrollen**: Ist ein Fenster höher als der sichtbare Bereich, scrollt der Client zeilenweise. Die Zeilen aus `fix` (Titel, Fußzeile) bleiben stehen.

### E5 – PicPak: Bild aus dem Raster (entschieden 01.12.)

`to_png(render(card, "picpak-400x300"), "picpak-rot|gelb")`. Die vier Farben kommen aus den Stilen (Bits 12–14) und der Farbvariante: Rot für Datumsblock, Stempel und Icons, Gelb für den nächsten Termin, genau wie die heutigen Themes `rot` und `gelb`. **Das Layout ändert sich** und rastet auf 8×16 ein: Datumsblock 3 statt 3,75 Zeilen hoch, Woche in Spalten zu 3 Zellen, Abschnitte und Zeilen auf festen Zellzeilen. Das ist gewollt, denn nur so gibt es keine Formen am Raster vorbei, und der Paritätstest JS ↔ Python entfällt. Stempel „Stand HH:MM“ (Spec 036) und die Ansicht (Phase, Abschluss, Spec 027/030/039) bleiben unverändert. Sie wirken auf die Karte bzw. den `stamp`, bevor gerendert wird.

### E6 – R1: Raster, Farbe als Variante (entschieden 01.12.)

Der R1 bekommt ein Raster wie der Playdate (interaktiv: Fokus mit dem Rad, Fenster, Abhaken). Ein Bild wäre größer und bräuchte für den Fokus einen Rundweg. Leuchtorange wird die Farbvariante `r1` (Papier `#FF4F00`, Tinte Schwarz, Kontrast ≈ 6,4:1). Sie ersetzt `prof.paper` aus PR #24.

### E7 – Migration ohne Ausfall

- **Formatweiche je Anfrage**: Neue Clients senden `X-PDC-Format: tiles-1`. Ohne den Kopf liefert der Server weiter Karten-JSON mit `elements`, damit alte Playdate-Builds laufen, bis das neue Release installiert ist. Der Kartenverteiler merkt sich das zuletzt genutzte Format je Gerät (`geraete.format`) und zeigt es auf `/karten/`.
- **Altes Format abschalten**: erst in einer Folgephase (Paket G), wenn kein Gerät mehr ohne `tiles-1` abruft und der Nutzer zustimmt. Dann fallen `_fallback_elements`, `server/web/render.js`, `server/picpak.py`, `playdate/source/renderer.lua` und das Tileset `std` weg.
- Ein Renderer: `server/tileraster/` (Python). `render.js` wird durch einen kleinen Tile-Zeichner `server/web/tiles.js` ersetzt (Web und R1), `renderer.lua` durch `tiles.lua`.

### E8 – Laufende Arbeit

- **Spec 041** (`041-nur-heute`, parallel): Danach gibt es nur die Kartenart `heute` mit dem Layout `day` und einer Abschluss-Ansicht in der Phase `abend`. Der Raster-Renderer baut genau das: `day` und dessen Abschluss-Ansicht (Felder nach Spec 041). `day-summary` rendert übergangsweise wie die Abschluss-Ansicht. Der Teil „Tageskarte“ von Paket B beginnt, wenn 041 in `main` ist, der Rest von 042 hängt nicht daran.
- **PR #24** (R1-Orange über `prof.paper`, Rad läuft um): wird vorher gemergt. 042 übernimmt die Farbe als Variante `r1` und das Umlaufen des Rads in den neuen R1-Client (Paket D) und entfernt `prof.paper` mit `render.js`.

### E9 – „Gerade dran“ einheitlich (entschieden 01.12.)

„Gerade dran“ ist auf allen Profilen ein eigener Abschnitt mit Überschrift (Icon `now`, „GERADE DRAN“, Linie) wie TERMINE und TO-DO. Darunter steht ~~eine Zeile: die Einträge aus `day.now`, mit „ · “ verbunden und gekürzt~~ seit dem Nachtrag 02.12. **ein Satz** (siehe E11). Ohne `day.now` bleiben beide Zeilen leer.

### E11 – Nachtrag 02.12.: „Gerade dran“ als ein Satz, Wochentag wie der Monat (Vorgabe des Nutzers)

- **Ein Satz statt Aufzählung**: `day.now` erscheint ohne Aufzählungszeichen (kein „•“, kein „ · “). Ist `day.now` eine Liste, verbindet der Renderer die Einträge zu einem Satz: „A, B und C“ (Komma, „und“ vor dem letzten; ein Satzzeichen am Ende eines vorderen Teils fällt weg). Ein Text bleibt, wie er ist. Den Inhalt formuliert weiter der Concierge.
- **Zeilen je Profil**: PicPak (46×17) bricht über bis zu **2 Zeilen** um (die Zeile 14 war frei); R1 (30×17), Playdate und Web (50×15) zeigen **1 Zeile**. Umbruch an Wortgrenzen, Rest mit „…“ hinter dem letzten ganzen Wort gekürzt; nur ein Wort, das allein zu lang ist, wird darin gekürzt. Der Text beginnt in Spalte 1 wie „Keine Termine mehr“.
- **Wochentag im Datumsblock** (z. B. `MI`) sieht aus wie der Monat (`DEZ`): hell auf der Fläche (Stil `ACCENT_AREA`), fett, ohne eigenen Kasten. Bisher stand er als heller Reiter mit dunkler Schrift. Gilt für alle Profile; R1 und PicPak bekommen über die Farbvariante dieselbe Wirkung wie beim Monat.
- **Gleich in den Altwegen**: `server/web/render.js` (Rückfall ohne `tiles-1`) und `server/picpak.py` (Referenzbilder bis Paket G) zeigen „Gerade dran“ ebenso als Satz ohne Punkt davor; die Rückfall-`elements` schreiben „Gerade dran: A, B und C“ (`cards.now_sentence`). Der Wochentag bleibt dort, wie er war (Altwege entfallen mit Paket G).
- **Vorschau**: PNG je Profil aus `to_png` mit Beispieldaten (`server/tileraster/tests/cards/heute.json`), als Anhang am PR, nicht im Repo (Verfassung: keine Bilder einchecken).

### E10 – Tageskarte und Abschluss-Ansicht

Kopf: Datum immer zweistellig (`01`) in großen Ziffern im Datumsblock, Wochentag, Monat, Woche mit Punkten, Stempel (Tagesart), Phase, Thema. Dann je 3 Termine und 3 To-dos, „Gerade dran“, Fußzeile mit Statusfeld und „+n weitere“. Die Abschluss-Ansicht zeigt ERLEDIGT (`day.done`) und VERSCHOBEN (`day.postponed`, mit Ziel `to` rechts) ohne Fokusziele. Sie gilt für `layout: "day-summary"` und, nach Spec 041, für `layout: "day"` in der Phase `abend`, sobald die Karte `done` oder `postponed` trägt.

## Offene Punkte

1. ~~Aktionen-Overlay abschaffen~~: entschieden, entfällt.
2. Unterstreichen und Durchstreichen als eigene Schriftblöcke in einer späteren Tilemap-Version (je 61 Tiles). Bis dahin ohne.
3. ~~PicPak-Layout 8×16~~: entschieden, rastet ein. ~~R1 als Raster~~: entschieden, Raster.
4. Hochladen der neuen HansDither-Version (`assets/hansdither/pocket-tilemap/`) durch den Nutzer. Bis dahin ist der Stand im Repo neuer als der in HansDither.

## Annahmen

- Die Schrift bleibt monospace (alle Zeichen 8 px). Text messen heißt Zeichen zählen.
- Profile mit zwei Farben (Playdate, Web, R1) bekommen nur die Stile 0 und 1.
- Neue Glyphs in freien Feldern erhöhen nur die Version der Tilemap (`pocket.json`, Feld `version`), nicht das Format. Ein verschobenes Tile erhöht das Format. Web und R1 laden die Tilemap vom Server, der Playdate hat sie im Build.
- Der Playdate-Build kopiert `assets/tilemap/pocket-table-8-16.png` in die App (CI `pdx-build.yml`).
- Status und Leerlauf zeichnet der Client selbst, aber nur mit Schrift-Glyphs der Tilemap (Vertrag § 2, Regel 5). Die Systemtastatur des Playdate bei der Kopplung ist Teil des Betriebssystems und keine Karte.
- Die Web-Vorschau anderer Profile (`?profile=`) holt das Raster über `X-PDC-Profil` und zeichnet es mit der Variante des Profils. Die Vorschau auf `/karten/` zeigt PNGs aus `to_png`.

## User Scenarios & Testing

### US1 – Playdate zeigt die Tageskarte im Layout (P1)

Der Playdate holt `/inbox` mit `X-PDC-Format: tiles-1` und zeigt die Tageskarte mit Datumsblock, Woche, Terminen, To-dos und „Gerade dran“ in der Schrift `pocket-8x16`, so wie Web und R1.

**Akzeptanz**: (1) Die Antwort enthält nur Hüllen mit Raster 50×15. (2) Der Playdate ruft keine Textfunktion von `gfx` auf (Test im Simulator bzw. Grep im Code). (3) Dieselbe Karte ergibt auf Web und Playdate dasselbe Raster.

### US2 – Abhaken mit Vormerkung (P1)

Auf dem Playdate (Kurbel) bzw. R1 (Rad) wählt der Nutzer ein To-do und drückt A bzw. die Taste. Das Kästchen zeigt sofort „vorgemerkt“, auch offline. Die nächste Fassung zeigt den vorgemerkten Stand vom Server.

**Akzeptanz**: `POST /interaction` mit `{"card": seq, "action": "check", "item": "t1"}`, Zellen aus `p` gesetzt, danach die abgeleitete Fassung (`pending`).

### US3 – Fenster und Auswahl (P1)

Eine Frage mit `choices` erscheint als Fenster über der Tageskarte. Der Nutzer wählt „Ja“, das Fenster schließt sich. B schließt ohne Auswahl.

### US4 – Bilderrahmen aus der Tilemap (P2)

Der Rahmen bekommt ein PNG 400×300 in vier Farben, das aus dem Raster 46×17 entsteht. Beide Themes funktionieren.

### US5 – R1 in Orange (P2)

Der R1 zeichnet das Raster 30×17 in der Variante `r1`. Fokus und Invertierung sind Orange auf Schwarz.

### US6 – Alter Playdate-Build läuft weiter (P1)

Ein Playdate ohne neues Release ruft `/inbox` ohne Kopf ab und bekommt Karten-JSON wie bisher. Auf `/karten/` steht bei diesem Gerät „Format: alt“.

## Requirements

- **FR-001**: Der Server rendert jede geprüfte Karte je Profil zu einem Raster nach dem Vertrag (§ 2, § 4). Kein Fehlerweg wirft.
- **FR-002**: Tilemap `pocket` (8×16) = Frame 1 des HansDither-Projekts „pocket-tilemap“, importiert mit `tools/tilemap/hansdither.py import`. `pocket.json` nennt alle Pflicht-Glyphs des Vertrags, `tools/tilemap/check.py` prüft das. `hansdither.py export` schreibt eine neue Version des Projekts (`sheet.pdi`, `frames.json`, `layout.json`) mit den fehlenden Tiles aus `std` und den neuen Glyphs.
- **FR-003**: Farbvarianten `mono`, `r1`, `picpak-rot` und `picpak-gelb` in `pocket.json`.
- **FR-004**: `/inbox` und `/events` liefern mit `X-PDC-Format: tiles-1` Hüllen, ohne den Kopf alles wie bisher, sowohl über den Kartenverteiler als auch ohne ihn.
- **FR-005**: Das Profil kommt aus `geraete.profil`. Der Kartenverteiler speichert das zuletzt genutzte Format je Gerät und zeigt es an.
- **FR-006**: Fokusziele mit Aktion und Vormerkung. Kein Aktionen-Overlay mehr in Clients mit Raster (entschieden).
- **FR-007**: Nicht-Tageskarten kommen als Fenster-Raster mit `choices` als Fokuszielen.
- **FR-008**: Das PicPak-Bild entsteht nur über `to_png(render(…))`. `picpak.render_png` wird an allen Aufrufstellen ersetzt (`picpak_adapter`, `framepush`, `/internal/render/…`, `/karten/`-Vorschau).
- **FR-009**: Web und R1 zeichnen nur Tiles (`server/web/tiles.js`), der Playdate nur Tiles (`tiles.lua`, `gfx.tilemap`). Eigener Text nur über Schrift-Glyphs.
- **FR-010**: Raster und Hüllen enthalten nichts außer den Feldern des Vertrags.
- **FR-011**: arc42, `docs/karten-dsl.md` (Abschnitt Darstellung), `assets/README.md` und das Devlog werden nachgezogen.

## Success Criteria

- **SC-001**: Golden-Tests: Tageskarte, Abschluss-Ansicht, Antwortkarte, Frage mit Auswahl und Leerlauf je Profil als Textdump des Rasters (`server/tileraster/tests/golden/`).
- **SC-002**: Im Code von Playdate, Web und R1 gibt es außer dem Ladehinweis keinen Aufruf einer Text- oder Formfunktion (`drawText`, `fillText`, `fillRect` und Ähnliches). Eine Grep-Prüfung läuft in den Tests.
- **SC-003**: Tageskarte über `/inbox` als Raster unter 4 KB (gzip nicht eingerechnet).
- **SC-004**: Ein alter Client ohne Kopf bekommt dieselbe Antwort wie vor 042 (bestehende Tests bleiben grün).
- **SC-005**: Hand-Probe auf echtem Playdate und R1: Tageskarte, Abhaken mit Vormerkung, Fenster mit Auswahl.
