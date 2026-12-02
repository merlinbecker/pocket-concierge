# Implementation Plan: Karten als Tile-Raster

**Branch**: `042-tilemap-raster` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md) | **Vertrag**: [contracts/tile-raster.md](contracts/tile-raster.md)

## Summary

Ein Renderer im Server (`server/tileraster/`, Python) macht aus Karte und Profil ein Raster aus Tile-IDs (Zellen 8×16, Tilemap `pocket` mit Grafik und Schrift). Clients zeichnen nur Tiles, der Bilderrahmen bekommt ein PNG aus demselben Raster. Sechs Pakete bauen parallel gegen den Vertrag. Eine Formatweiche hält alte Playdate-Builds am Leben, bis das Altformat in einer Folgephase entfällt.

## Technical Context

Python 3.11 (FastAPI, SQLite, Pillow nur für PNG-Ein- und Ausgabe), JavaScript ohne Build (Web, R1, `node --test`), Lua mit Playdate SDK 3.x (`playdate.graphics.tilemap`, `imagetable`). Tests: `pytest -q server/tests karten/tests tools/tilemap/tests`, `node --test server/web/test clients/r1/test`, CI `pdx-build.yml`.

## Constitution Check

- I Generisch: keine Namen oder Hosts, Beispiele mit Platzhaltern. ✔
- II Dünner Client: Der Client wird dümmer und zeichnet nur noch Tiles. Neue Darstellungen brauchen kein Client-Update, solange die Tilemap reicht. ✔
- III Robust: `render` wirft nie, kaputte Karten werden vorher zur Textkarte. Das Altformat bleibt, bis alle Geräte umgestellt sind. ✔
- IV Host: kein neuer Dienst, keine neue Variable. `pocket-update` spielt Server und Assets ein. ✔
- V Testbar: Golden-Rasters als Text, PNG-Referenzen, Vertragstests der Hülle, Client-Tests mit Fixture-Rastern ohne Server. `tools/fake_playdate.py` mit Kopf. ✔
- VI Sparsam: Cache je `(seq, profil)`, Rendern nur bei Abruf. ✔
- VII/VIII: arc42 4, 5 (Baustein `tileraster`, Wegfall `render.js`/`picpak.py`), 6 (Sequenz „Abhaken mit Vormerkung“ als PlantUML), 8 (Konzept Tile-Raster), 9 (neues ADR, nächste freie Nummer nach 041), 11, 12, 13, 14 (Glossar: Raster, Glyph, Stil, Variante). ✔

## Entscheidungen

1. **Import und Ergänzung der HansDither-Tilemap** (Paket A): `tools/tilemap/hansdither.py` mit zwei Richtungen.
   - `import <projekt>`: liest `sheet.pdi` (Playdate-Bildformat: `"Playdate IMG"`, Flags, Länge und Größe, zlib mit Kopf `<8H w,h,stride,…>` und Bitebene, 1 = weiß), `frames.json` und `layout.json`, setzt Frame 1 aus den Tiles zusammen und schreibt `assets/tilemap/pocket-table-8-16.png` (400×240 = 50×15 Zellen) und `pocket.json` (`chars`, `fonts`, `glyphs` Name → Zeilen von IDs, `icons`, `styles`, `variants`).
   - `export <alt> <neu>`: baut aus dem heutigen Projekt Version 2: Frame 1 behält Icons 1–13 und die Schriften normal und fett an ihrer Stelle, ergänzt aus `std-table-16-16.png` die Tiles 14–23 (Zeile 0) und die großen Ziffern (Zeile 12–14, je 3×3 Zellen), zeichnet in Zeile 1 die neuen Glyphs (Linien, Punkte, Rahmen, Balken) und rückt „fett invertiert“ eine Zeile hoch (9–11), damit die Ziffern drei freie Zeilen haben. Die Frames 2–7 (Vorschauen) bleiben. Das Sheet entsteht neu wie in HansDither: Tile 1 weiß, Tile 2 schwarz, dann ohne Doppel. Dazu `layout.json`.
   - Der Ablauf: Nutzer bearbeitet in HansDither → Export nach `assets/hansdither/pocket-tilemap/` → `hansdither.py import` → Commit. `check.py` prüft `pocket.json` gegen die Pflicht-Glyphs des Vertrags.
2. **Renderer** (Paket B) `server/tileraster/`: `tilemap.py` (lädt `pocket.json`, `glyph(ch, bold, deco)`, `text(s, …) → [ids]`, `fit`, `wrap`), `grid.py` (Klasse `Raster` mit `put`, `fill`, `invert`, `text`, `pair` für 2er-Glyphs, `focus`), `profiles.py` (Tabelle aus Vertrag § 4), `day.py` (Tageskarte und Abschluss-Ansicht je Profil), `window.py` (Elementkarten als Fenster: Rahmen, Titel mit Icon, Elemente, `choices` als Zeilen), `image.py` (`to_png`), `__init__.py` (API aus Vertrag § 6). Logik aus `render.js` und `picpak.py` übernehmen (Kürzen, Umbruch, `*fett*`, 3 + 3 Zeilen, `+n weitere`). `_kursiv_` wird normal gesetzt.
3. **Layouts** auf Zellzeilen (Zeile = 16 px), Spalten frei in 8 px. Skizze, die genauen Spalten legt B mit Golden-Tests fest:

   | Zeile | `playdate-400x240` (50×15) | `r1-240x282` (30×17) | `picpak-400x300` (46×17) |
   | --- | --- | --- | --- |
   | 0–2 | Datumsblock (12 Sp., invertiert, Ziffern 3×3, Wochentag und Monat hell auf der Fläche), Schräge 2×3, Woche 7×3 Sp. (Buchstabe, Tag, Punkte), rechts Stempel, Phase, Thema | Datumsblock, Schräge, rechts Stempel, Phase, Thema 2 Zeilen | wie Playdate, Stile 3/7 für Rot bzw. Gelb |
   | 3 | Schraffur | Woche in einer Zeile (7×4 Sp.) | Schraffur |
   | 4 | TERMINE (Icon, Titel, Linie) | Schraffur | TERMINE |
   | 5–7 | 3 Termine, erster invertiert | 5: TERMINE, 6–8: 3 Termine | 3 Termine, erster Stil 5 |
   | 8 | TO-DO | 9: TO-DO | TO-DO |
   | 9–11 | 3 To-dos (Fokusziele) | 10–12: 3 To-dos | 3 To-dos |
   | 12 | GERADE DRAN (Icon, Titel, Linie) | 13: GERADE DRAN | 12: GERADE DRAN |
   | 13 | eine Zeile „Gerade dran“ (ein Satz, Nachtrag 02.12.), unten `rule-bottom` | 14: eine Zeile; 15: `rule-bottom` | 13–14: ein Satz über bis zu 2 Zeilen; 15: `rule-bottom` |
   | 14 | Fußzeile: `st` links, `+n weitere` rechts | 16: Fußzeile | 16: `+n weitere`, Stempel rechts |

   Die Abschluss-Ansicht (Spec 041) ersetzt TERMINE/TO-DO durch ERLEDIGT/VERSCHOBEN, ohne Fokusziele.
4. **Fenster**: Rahmen `frame-*`, Zeile 1 Titel (invertiert, Icon der Art), Inhalt ab Zeile 2, `choices` am Ende als Zeilen `‹ Label ›` (Fokusziele `choose`), Fußzeile „B schließen“ (R1: „Taste: schließen“) im Rahmen unten. `fix = [2, 2]`. Höchstens 64 Zeilen, danach „…“. Checklisten im Fenster sind Fokusziele wie in der Tageskarte.
5. **Leerlauf**: `render(None, profil)` liefert den Leerlauf-Text des Profils („Halte A gedrückt und sprich“ bzw. R1-Text) als Basisraster. Der Client zeigt ihn, solange keine Tageskarte da ist.
6. **Auslieferung** (Paket C): `karten/pocket_karten/core.py`: `card_out(row, dev, fmt)` → bei `tiles-1` Hülle mit `tileraster.render(card, dev["profil"])`, LRU (`functools.lru_cache` über `(seq, profil)`, 512 Einträge). Neue Spalte `geraete.format` (Migration in `store.py`, gesetzt bei `/v1/geraet/inbox|events`). `app.py`: Kopf bzw. Query `format` durchreichen, Antwortkopf `X-PDC-Format`. `server/main.py`: `/inbox` und `/events` ohne Verteiler mit Weiche und `X-PDC-Profil`, beim Durchreichen an den Verteiler Kopf und Query weitergeben. PicPak: `picpak_adapter.image/stamped`, `framepush.py`, `/internal/render/{profile}` (jetzt jedes Profil, `?variante=`) und `/karten/api/vorschau` nutzen `to_png`. `/karten/`: Spalte „Format“, Vorschau als PNG statt `render.js`.
7. **Web und R1** (Paket D): `server/web/tiles.js` (≈ 200 Zeilen): `load(base)` lädt PNG und `pocket.json`, Atlas je Variante und Stil (2 bzw. 8 Farbpaare), `draw(canvas, raster, {variant, offset, focus, scroll, window})`, `text(str, bold) → ids` für den Status, `compose(base, win)`. `server/web/app.js` und `clients/r1/app.js`: Hüllen statt Karten, Basis plus Fensterstapel (Spec 033), Fokus und Scrollen lokal, Senden aus `f[i].a`, Vormerkung aus `p`, kein Aktionen-Overlay. R1: Variante `r1`, Rad läuft um (PR #24). `render.js` wird nicht mehr geladen und entfällt in Paket G. Web-Vorschau anderer Profile (`?profile=`) über `X-PDC-Profil` und die Variante des Profils.
8. **Playdate** (Paket E): `playdate/source/tiles.lua`: `imagetable` aus `images/pocket` (Build kopiert die PNG), zweite Hälfte invertiert (`getImage(i):invertedImage()`), `gfx.tilemap` je Raster, `setTiles` mit Index `g + 1` bzw. `g + 1 + N` bei Bit 12. Zeichnen nur bei Änderung. `inbox.lua` speichert Hüllen (Datastore), `net.lua` sendet `X-PDC-Format`. `main.lua`: Basis plus Fenster, Kurbel/▲▼ für den Fokus, A tippen = aktivieren, A halten = Aufnahme, B = Fenster schließen bzw. Diktat beenden. `pairing.lua` und die Statuszeile schreiben Text über `Tiles.text`. `renderer.lua` entfällt im Build. `tools/fake_playdate.py` mit `--format tiles-1`.
9. **Doku** (Paket F): `docs/karten-dsl.md` (Abschnitt „Darstellung: Tile-Raster“, Stand 1.9, Aktionen-Overlay entfällt), `assets/README.md` (Tilemap `pocket`, Varianten), arc42-Kapitel aus dem Constitution Check, ADR „Ein Renderer, Raster statt Karten an Geräte“, Devlog, `CLAUDE.md` (Zeilen zu R1 und Kartenverteiler).

## Pakete, Schnittstellen, Reihenfolge

| Paket | Inhalt | Dateien (nur diese) | Hängt ab von |
| --- | --- | --- | --- |
| **A** Import und Ergänzung der HansDither-Tilemap | `hansdither.py` (Import, Export), Tilemap `pocket`, neue Version des HansDither-Projekts | `assets/tilemap/pocket*`, `assets/hansdither/**`, `tools/tilemap/*`, `assets/README.md` | Vertrag |
| **B** Renderer | `server/tileraster/` + Tests, `to_png` | `server/tileraster/**` | Vertrag; für `to_png`-Referenzen und Golden-Tests mit echten Glyphs: A. Tageskarte: Spec 041 in `main` |
| **C** Auslieferung | Weiche, Hüllen, Cache, `geraete.format`, PicPak über `to_png`, `/karten/` | `karten/pocket_karten/**`, `server/main.py`, `server/framepush.py`, `karten/tests`, `server/tests` | Vertrag § 3, § 6; bis B fertig ist, mit Attrappe `tileraster` (Fixture-Raster) |
| **D** Web + R1 | `tiles.js`, beide Apps | `server/web/tiles.js`, `server/web/app.js`, `server/web/index.html`, `clients/r1/**`, `server/web/test/*` | Vertrag § 1–5; Fixture-Raster aus B oder von Hand; zum Laden das Bild aus A |
| **E** Playdate | `tiles.lua`, Inbox, Bedienung, Build | `playdate/**`, `.github/workflows/pdx-build.yml`, `tools/fake_playdate.py` | Vertrag; Bild aus A für den Build |
| **F** Doku | DSL, arc42, Assets-README, Devlog | `docs/**`, `assets/README.md`, `CLAUDE.md` | A–E (Inhalt), kann früh mit dem Vertrag beginnen |
| **G** Aufräumen (später) | Altformat aus, `render.js`, `picpak.py`, `renderer.lua`, `std`, `_fallback_elements`, Paritäts-Fixtures | wie genannt | alle Geräte auf `tiles-1`, Freigabe des Nutzers |

**Reihenfolge**: Phase 0 (dieser Commit) → **A, B, D, E parallel** (jeweils gegen den Vertrag, mit Fixtures) → **C**, sobald die API von B steht (C kann mit Attrappe früher beginnen) → Integration: D und E gegen den echten Server → **F** abschließen → Release Playdate (`playdate-v*`) → nach Umstellung aller Geräte **G**.

Die Pakete überschneiden sich in keiner Datei. Jedes baut auf einem eigenen Branch `042-a-tilemap`, `042-b-renderer` … von `042-tilemap-raster` aus und wird nach grüner CI per Fast-Forward oder Merge in `042-tilemap-raster` zurückgeführt. Am Ende geht ein PR nach `main`.

**Gemeinsame Fixtures**: B legt `server/tileraster/tests/golden/*.json` (Wire-Format) an. D und E kopieren sich anfangs zwei Rasters von Hand nach dem Vertrag und tauschen sie gegen die Golden-Dateien, sobald B sie hat.

## Verworfen

- **Zelle 16×16 mit Schrift auf 16 px**: halbiert die Zeichen je Zeile (25 auf dem Playdate).
- **Zwei Raster (Schrift 8×16 und Icons 16×16) übereinander**: zwei Koordinatensysteme, Überlappungen, der Client müsste mischen.
- **Inversion als eigene Glyphs**: verdoppelt die Tilemap ohne Nutzen. Bit 12 kostet auf jedem Gerät nur eine zweite Tabelle.
- **Fokus serverseitig**: ein Rundweg je Kurbelrast, offline tot.
- **Overlay als zweites Raster je Fokusziel**: nur eine Aktion je To-do, Auswahl gehört ins Fenster (Nutzer, 01.12.).
- **Tilemap neu zeichnen** (Entwurf vom Mittag): Die HansDither-Tilemap gibt es schon, der Nutzer bearbeitet dort. Eine zweite Quelle liefe auseinander.
- **Zelle = ganzes 16×16-Tile mit zwei Zeichen**: Text bräuchte Zeichenpaare als IDs (über 14 000 Paare) oder 16 px je Zeichen.
- **Eigene Blöcke für invertiert, unterstrichen, durchgestrichen**: passen nicht in Frame 1 (375 Tiles); Inversion geht über Bit 12.
- **Base64-Uint16**: auf dem Playdate langsamer als JSON (Dekodieren in Lua). Spart nur bei vollen Rastern.
- **Bild auch für R1**: größer, Fokus nur per Rundweg.
- **`render.js` als zweiter Renderer behalten** (z. B. für die Vorschau): wieder zwei Wahrheiten. Die Vorschau nutzt PNG vom Server.

## Risiken

- Das neue Layout auf 8×16 wirkt auf dem PicPak gröber als heute (Datumsblock 48 statt 60 px). Prüfen per Hand-Probe am Rahmen, Feinschliff in A/B.
- Playdate-Speicher: 30 Hüllen à ≈ 3 KB im Datastore sind unkritisch. `gfx.tilemap` je Raster nur für sichtbare Hüllen anlegen.
- Golden-Tests sind empfindlich gegenüber jeder Layoutänderung. Dafür gibt es ein Update-Kommando (`python -m tileraster --update-golden`).
