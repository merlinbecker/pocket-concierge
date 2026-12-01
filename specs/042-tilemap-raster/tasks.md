# Tasks: Karten als Tile-Raster

**Input**: `specs/042-tilemap-raster/` (spec.md, plan.md, contracts/tile-raster.md)

**Tests**: ja (Verfassung V). Sechs Pakete für parallele Builder, gemeinsame Grundlage ist der Vertrag. Jedes Paket fasst nur seine Dateien an (plan.md, Tabelle „Pakete“), arbeitet auf einem eigenen Branch `042-<buchstabe>-…` von `042-tilemap-raster` und führt seine arc42-Notizen dem Paket F zu (Abschnitt „Für F“ im Commit-Text).

## Phase 0: Vertrag (erledigt)

- [x] T000 Spec, Plan, Tasks und `contracts/tile-raster.md`

## Paket A – Tilemap `pocket` (parallel)

- [ ] A001 `tools/tilemap/build_pocket.py`: erzeugt `assets/tilemap/pocket-table-8-16.png` (32 Spalten) und `pocket.json` aus `std-table-16-16.png` (Icons 1–8, Kästchen, Haken, Phasen und „now“ halbiert) und `fonts/pocket-8x16{,-bold}` (sechs Blöcke, unterstrichen bei y 14, durchgestrichen bei y 9), große Ziffern 3×3 aus der fetten Schrift ×3. IDs genau nach Vertrag § 1. Nur Standardbibliothek und `pngio.py`.
- [ ] A002 Neue Glyphs zeichnen bzw. erzeugen: rule-top/-mid/-bottom, vrule-left/-right, bullet, dots-1..3, frame-* (Ecken gerundet), bar-*, hatch, slant 2×3 (Schräge über 48 px).
- [ ] A003 `pocket.json`: `cell`, `columns`, `glyphs` (Name → ID), `chars` (Reihenfolge der `.fnt`), `blocks` (`regular`, `regular-underline`, … mit Basis), `styles` und `variants` (`mono`, `r1` mit `#FF4F00`, `picpak-rot`, `picpak-gelb`) nach Vertrag § 5.
- [ ] A004 `check.py`: prüft `pocket`: Größe, 1 Bit, feste IDs des Vertrags vorhanden und nicht leer, `chars` passt zur `.fnt`, Varianten vollständig. `preview.py`: 8×16 mit Namen bzw. Zeichen, optional `--variant`.
- [ ] A005 Tests `tools/tilemap/tests/test_build_pocket.py` (Bereiche, Ziffer 0 = Ausschnitt der fetten 0 ×3, unterstrichenes `a` = `a` plus Linie, Determinismus).

## Paket B – Renderer `server/tileraster/` (parallel)

- [ ] B001 `tilemap.py`: `pocket.json` laden (Pfad wie `picpak.ASSETS_DIR`), `glyph(ch, bold, deco)`, NFD- und `U+FFFD`-Rückfall, `runs` für `*fett*`/`_kursiv_`, `fit` und `wrap` mit „…“. Solange A fehlt: Tabelle aus dem Vertrag als Rückfall in `tilemap.py` (wird nach A entfernt).
- [ ] B002 `grid.py` (`Raster`: `put`, `pair`, `fill`, `invert`, `style`, `text`, `focus`, `to_wire`) und `profiles.py` (Vertrag § 4).
- [ ] B003 `window.py`: Elementkarten (`text`, `list`, `icon`, `bar`, `kv`, `sep`, `checklist`) im Fenster mit Rahmen, Titelzeile und Icon der Art. `choices` als Fokusziele `choose`, Checklisten als Fokusziele mit `p`. `fix = [2, 2]`, höchstens 64 Zeilen. PicPak ohne Fenster: Elementkarte ganzflächig mit Kopf wie heute (Spec 021).
- [ ] B004 `day.py`: Tageskarte je Profil nach plan.md (Entscheidung 3): Kopf, Woche, Schraffur, Abschnitte, 3 + 3, „Gerade dran“, `+n weitere`, Statusfeld `st`, To-dos als Fokusziele mit `p` (Kästchen vorgemerkt, Uhr rechts). Stile 2/3/5/7 nur für PicPak. **Erst nach Spec 041 in `main`**: Abschluss-Ansicht (Felder nach 041); `day-summary` rendert wie die Abschluss-Ansicht.
- [ ] B005 Leerlauf `render(None, profil)` und `ansicht(card)`.
- [ ] B006 `image.py`: `to_png(raster, variant)` mit Versatz und Rand nach § 4, Palette der Variante, PNG mit Palette (4 bzw. 2 Farben). CLI `python -m tileraster --card karte.json --profile … --variant … -o x.png` und `--dump` (Textansicht des Rasters).
- [ ] B007 Tests `server/tileraster/tests/`: Golden-Rasters (`golden/*.json` und `*.txt`) für Tageskarte, Abschluss, Antwort, Frage mit Auswahl, lange Antwort (Scrollen), Leerlauf je Profil. Eigenschaften: `len(t) == w·h`, keine IDs außerhalb des Vertrags, Profile mit zwei Farben nur Stil 0/1, kaputte Karte wirft nicht. `--update-golden`.
- [ ] B008 PNG-Referenzen `server/tileraster/tests/fixtures/picpak/<karte>-<theme>.png` (nach A).

## Paket C – Auslieferung und Formatweiche (nach B-API, mit Attrappe früher)

- [ ] C001 `karten/pocket_karten/store.py`: Spalte `geraete.format` (Migration idempotent). `core.py`: `card_out(row, dev, fmt)` mit Hülle (Vertrag § 3), LRU über `(seq, profil)`, `inbox(…, fmt)`; `device_view` mit `format`.
- [ ] C002 `app.py`: `X-PDC-Format` bzw. `?format=` bei `/v1/geraet/inbox` und `/v1/geraet/events`, Antwortkopf, `geraete.format` setzen. Tests `karten/tests/test_raster_weiche.py` (mit und ohne Kopf, Profil r1, Entfernen-Ereignisse unverändert).
- [ ] C003 `server/main.py`: `/inbox` und `/events` ohne Verteiler mit Weiche und `X-PDC-Profil`; beim Durchreichen an den Verteiler Kopf und Query weitergeben; Antwortkopf durchreichen. Tests `server/tests/test_raster_weiche.py`; alle bestehenden Tests ohne Kopf bleiben grün (SC-004).
- [ ] C004 PicPak nur noch aus dem Raster: `picpak_adapter.image/stamped`, `server/framepush.py`, `/internal/render/{profile}` (alle Profile, `?variante=`), `karten/pocket_karten/app.py` Vorschau → `to_png(render(…))`. ETag des Abrufs (Spec 039) über das neue PNG. Tests anpassen (`test_picpak_pull.py`, `test_framepush.py`).
- [ ] C005 `/karten/` (`static/app.js`, `index.html`): Spalte „Format“ (alt bzw. `tiles-1`), Vorschau als `<img>` von der Vorschau-API statt `render.js`.

## Paket D – Web und R1 als Tile-Zeichner (parallel)

- [ ] D001 `server/web/tiles.js`: `load`, Atlas je Variante und Stil, `draw` (Versatz, Rand, Fokus-XOR, Scrollen mit `fix`), `compose` (Basis + Fenster), `text(str, bold)` über `chars`. Tests `server/web/test/tiles.test.js` mit Fixture-Rastern (zuerst von Hand, später Golden aus B).
- [ ] D002 `server/web/app.js` und `index.html`: Kopf `X-PDC-Format`, Hüllen, Basis plus Fensterstapel (Spec 033), Fokus lokal, A/Enter = `f[i].a` senden + `p`, B/Esc = Fenster schließen, Status ins Feld `st`, Hinweis „Server zu alt“. Kein Aktionen-Overlay. `?profile=` schickt `X-PDC-Profil` und zeichnet das Raster mit der Variante des Profils (PicPak mit allen Stilen aus § 5).
- [ ] D003 `clients/r1/app.js`, `index.html`, `style.css`: dasselbe mit Variante `r1`, Rad = Fokus (läuft um, wie PR #24), Seitentaste = aktivieren, Fenster schließen über eigenes Fokusziel des Fensters bzw. langes Drücken (wie heute „Zurück“). Tests `clients/r1/test/app.test.js`.
- [ ] D004 Grep-Test (SC-002): keine `fillText`, `fillRect`, `strokeRect`, `arcTo` in `tiles.js`, `app.js` und `clients/r1/app.js` außer dem Ladehinweis.

## Paket E – Playdate als Tile-Zeichner (parallel)

- [ ] E001 `playdate/source/tiles.lua`: `imagetable` laden, invertierte zweite Hälfte, `Tiles.draw(raster, ox, oy, focus, scroll)` mit `gfx.tilemap`, `Tiles.text(str, bold) → ids`.
- [ ] E002 `inbox.lua` (Hüllen speichern, `key`/`job`-Regeln wie bisher, Datastore-Version hochzählen und alten Stapel verwerfen), `net.lua` (Kopf `X-PDC-Format`, Antwortkopf prüfen → „Server zu alt“).
- [ ] E003 `main.lua`: Basis plus Fenster (Spec 033), Fokus mit ▲▼/Kurbel, A tippen = aktivieren (`Outbox.addCheck`/`addChoice` aus `a`) und `p` anwenden, A halten = Aufnahme, B = Fenster schließen bzw. Diktat beenden, Scrollen bei hohen Fenstern. Zeichnen nur bei Änderung.
- [ ] E004 `pairing.lua`, Statuszeile und Leerlauf über `Tiles.text`; `renderer.lua` aus dem Build nehmen (Datei bleibt bis G).
- [ ] E005 CI `pdx-build.yml`: `assets/tilemap/pocket-table-8-16.png` nach `images/pocket-table-8-16.png` kopieren. `tools/fake_playdate.py --format tiles-1` (prüft Hülle und Raster).
- [ ] E006 Grep-Prüfung (SC-002) für `playdate/source/*.lua` ohne `renderer.lua`: keine `drawText*`, `fillRect`, `drawLine`, `drawRect`, `fillRoundRect`. Hand-Probe auf echtem Gerät (SC-005).

## Paket F – Doku (Beginn parallel, Abschluss zuletzt)

- [ ] F001 `docs/karten-dsl.md`: Stand 1.9, Abschnitt „Darstellung: Tile-Raster“ (Verweis auf den Vertrag), Aktionen-Overlay entfällt, Profile mit Rastermaßen, Änderungstabelle.
- [ ] F002 `assets/README.md`: Tilemap `pocket`, Bereiche, Varianten, Werkzeuge; `std` als Altbestand bis G.
- [ ] F003 arc42: 4, 5, 6 (PlantUML-Sequenz „Abhaken mit Vormerkung“), 8, 9 (ADR), 11, 12, 13, 14; `pumldoc.py check`.
- [ ] F004 Devlog des Tages, `CLAUDE.md` (R1, Kartenverteiler, Playdate).

## Integration

- [ ] I001 Pakete in der Reihenfolge A → B → C → D/E → F in `042-tilemap-raster` zusammenführen, nach jedem Schritt alle Tests.
- [ ] I002 Ende-zu-Ende lokal: Server mit `PDC_AGENT=echo`, Web und `fake_playdate.py --format tiles-1`, Tageskarte, Abhaken, Frage mit Auswahl.
- [ ] I003 PR nach `main`, nach dem Merge `sudo pocket-update`, Playdate-Release `playdate-v*`.

## Paket G – Aufräumen (später, Freigabe des Nutzers)

- [ ] G001 Wenn auf `/karten/` kein Gerät mehr „Format: alt“ zeigt: Altformat abschalten, `_fallback_elements`, `server/web/render.js` (+ Tests), `server/picpak.py` (+ Paritäts-Fixtures), `playdate/source/renderer.lua` und das Tileset `std` entfernen. arc42 und DSL nachziehen.
