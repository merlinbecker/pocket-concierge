# Feature Specification: Geräteprofil Even Realities G1

**Feature Branch**: `050-profil-g1`

**Created**: 2026-12-03

**Status**: umgesetzt (03.12.)

**Input**: Auftrag über den Concierge (03.12.): Neues Geräteprofil für die Datenbrille Even Realities G1, damit der Kartenverteiler Tile-Raster (Hüllen `tiles-1`) an eine G1-Begleit-App auf Android liefern kann. Die App (eigenes Repo) setzt aus der Tilemap ein Bild 576×136 in 1 Bit für die Brille zusammen.

Baut auf Spec 023 (Kartenverteiler, Geräte-API), 037 (Gerätecode-Kopplung), 042 (Tile-Raster, `contracts/tile-raster.md`) und 043 (Vorschau der Tageskarte) auf. Betroffene arc42-Kapitel: 8 (Konzept Tile-Raster: Profile).

## Überblick

Die G1 hat ein grünes Display mit 576×136 Pixeln und nur einer Farbe (Pixel leuchten oder nicht). In Zellen zu 8×16 sind das 72 Spalten und 8 Zeilen (128 px) mit 4 px Rand oben und unten. Acht Zeilen reichen nicht für die volle Tageskarte (Playdate 15, R1 17 Zeilen). Darum bekommt die G1 eine **kompakte Tageskarte über zwei Seiten**: Seite 1 zum Draufschauen, Seite 2 mit dem Rest. Die App blättert.

## Annahmen dieser Spec

- **Polarität:** Leuchtend = Tinte der Variante `mono`, dunkel = Papier. Normaler Text leuchtet auf dunklem Grund, Bit 12 (invertiert) ergibt eine leuchtende Fläche. Eine eigene Farbvariante ist nicht nötig; die App bildet `mono` ab. Begründung: `pocket.json` kommt aus HansDither, eine neue Variante bräuchte einen Import, und am Gerät gibt es ohnehin nur zwei Zustände.
- **Höhe:** Die Tageskarte der G1 ist immer 16 Zeilen hoch (zwei Seiten), unabhängig vom Inhalt. Feste Zeilen statt Nachrücken, damit eine Seite beim Blättern immer gleich aussieht. Leerlauf hat 8 Zeilen, Fenster so viele, wie ihr Inhalt braucht (wie bei den anderen Profilen).
- **Blättern macht der Client:** Der Vertrag erlaubt schon heute Raster, die höher sind als die sichtbaren Zeilen (Fenster scrollen). Für die G1 zeigt die App 8 Zeilen und blättert seitenweise; die Zeilen aus `fix` bleiben bei Fenstern stehen.
- **Wenig Leuchtfläche:** In der Brille blendet eine ganz leuchtende Zeile. Beim nächsten Termin ist darum nur die Uhrzeit markiert, nicht die ganze Zeile. Der Datumsblock ist eine Fläche von 12 Zellen in der Kopfzeile.
- **Bedienung:** Die G1 hat Touchflächen am Bügel, aber keine Zurück-Taste im Sinne des Vertrags. Das Profil hat `back`, Fenster bekommen also eine Zeile „Zurück“ (`close`). Hinweiszeile „Wischen blättern · Tippen ok“. Wie die App die Gesten genau belegt, entscheidet sie selbst.
- **Zustellweg:** `push-sse` wie Web und R1 (die App kann auch `/inbox` abfragen; der Weg ist im Verteiler nur eine Angabe).
- **Vorschau:** Auf `/karten/` zeigt der Abschnitt „Tageskarte“ die G1 mit beiden Seiten untereinander (Bild 576×264 über `?ganz=1`), in `mono` (schwarz auf weiß).

## User Scenarios & Testing

### US1 – Tageskarte auf der Brille (P1)

Die App holt mit `X-PDC-Format: tiles-1` die Tageskarte und zeigt Seite 1: Datum, Stempel, Thema, Phase, „Gerade dran“, drei Termine, drei To-dos. Wischen zeigt Seite 2 mit Woche und dem Rest.

**Abnahme:** (1) `render(karte, "g1-576x136")` ergibt für die Tageskarte 72×16: Zeile 0 Kopf, Zeile 1 Satz ohne Überschrift, Zeilen 2–4 Termine, 5–7 To-dos, 8 Woche, 9–11 und 12–14 weitere Termine und To-dos, 15 Fußzeile mit `st`. (2) Jedes To-do ist ein Fokusziel über 72 Zellen mit Vormerkung. (3) Golden-Dateien für alle Testkarten.

### US2 – Fragen als Fenster (P1)

**Abnahme:** Eine Karte mit `choices` wird ein Fenster, 72 Zellen breit, mit `fix = [2, 2]`, Zeilen `choose` und einer Zeile „Zurück“ (`close`).

### US3 – Koppeln und Zustellen (P1)

**Abnahme:** (1) Die Art `g1` legt ein interaktives Gerät mit Profil `g1-576x136` an, auch über die Gerätecode-Kopplung. (2) Die Inbox mit `tiles-1` liefert Hüllen mit `r.w = 72`. (3) `/karten/` bietet die Art „Even G1“ an und zeigt die Tageskarte auch im Profil G1.

## Requirements

- **FR-001** Profil `g1-576x136` (Alias `g1`) in `server/tileraster/grid.py`: Bildschirm 576×136, Raster 72×8, Versatz (0, 4), Fenster 72×8 ab (0, 0), Variante `mono`, zwei Farben, interaktiv, `back`.
- **FR-002** Kompakte Tageskarte und Abschluss-Ansicht über zwei Seiten zu 8 Zeilen (`compact_day` in `day.py`); die übrigen Profile bleiben Zelle für Zelle gleich.
- **FR-003** `to_png(r, variant, full=True)` und CLI `--full`: Bild so hoch wie das ganze Raster; Vorschau `?ganz=1`.
- **FR-004** Art `g1` im Kartenverteiler (Profil, interaktiv, `push-sse`, live), in der Auswahl auf `/karten/`.
- **FR-005** Vertrag § 4 und `docs/anleitung-karten.md` beschreiben Profil, Blättern, Polarität und das Gegenstück in der App.

## Success Criteria

- **SC-001** Alle bisherigen Golden-Dateien unverändert.
- **SC-002** Tageskarte G1 als Hülle unter 8 KB.
