# Tasks: Karten als Tile-Raster

**Input**: `specs/042-tilemap-raster/` (spec.md, plan.md, contracts/tile-raster.md)

**Tests**: ja (Verfassung V). Sechs Pakete für parallele Builder, gemeinsame Grundlage ist der Vertrag. Jedes Paket fasst nur seine Dateien an (plan.md, Tabelle „Pakete“), arbeitet auf einem eigenen Branch `042-<buchstabe>-…` von `042-tilemap-raster` und führt seine arc42-Notizen dem Paket F zu (Abschnitt „Für F“ im Commit-Text).

## Phase 0: Vertrag (erledigt)

- [x] T000 Spec, Plan, Tasks und `contracts/tile-raster.md`

## Paket A – Import und Ergänzung der HansDither-Tilemap

- [x] A000 Vertrag, Spec und Plan auf die HansDither-Tilemap umgestellt (Zell-ID = halbes Tile, Pflicht-Glyphs über Namen, ohne Overlay).
- [x] A001 `tools/tilemap/hansdither.py`: PDI lesen und schreiben, `frames.json` lesen und schreiben, Frame 1 zusammensetzen.
- [x] A002 `hansdither.py export`: Version 2 des Projekts nach `assets/hansdither/pocket-tilemap/` (Std-Tiles 14–23, große Ziffern 3×3, neue Glyphs in Zeile 1, „fett invertiert“ in Zeile 9–11, Frames 2–7 unverändert, Sheet neu ohne Doppel) plus `layout.json`.
- [x] A003 `hansdither.py import`: `assets/tilemap/pocket-table-8-16.png` und `pocket.json` (`chars`, `fonts`, `glyphs`, `icons`, `styles`, `variants`), Warnung, wenn „fett invertiert“ von „fett“ abweicht.
- [x] A004 `check.py`: prüft `pocket.json` (Pflicht-Glyphs vorhanden, IDs im Bild, nicht leer, `chars` passt zur `.fnt`, Varianten vollständig).
- [x] A005 Tests `tools/tilemap/tests/test_hansdither.py` (PDI hin und zurück, Import des Exports, Ziffer = Ausschnitt aus `std`, Schrift-IDs = Basis + Stelle, Determinismus) und `assets/README.md`.

## Paket B – Renderer `server/tileraster/` (parallel)

- [x] B001 `tilemap.py`: `pocket.json` laden (Pfad wie `picpak.ASSETS_DIR`), `glyph(ch, bold)`, NFD- und `U+FFFD`-Rückfall, `runs` für `*fett*` (`_kursiv_` normal), `fit` und `wrap` mit „…“.
- [x] B002 `grid.py` (`Raster`: `put`, `pair`, `fill`, `invert`, `style`, `text`, `focus`, `to_wire`) und `profiles.py` (Vertrag § 4).
- [x] B003 `window.py`: Elementkarten (`text`, `list`, `icon`, `bar`, `kv`, `sep`, `checklist`) im Fenster mit Rahmen, Titelzeile und Icon der Art. `choices` als Fokusziele `choose`, Checklisten als Fokusziele mit `p`. `fix = [2, 2]`, höchstens 64 Zeilen. PicPak ohne Fenster: Elementkarte ganzflächig mit Kopf wie heute (Spec 021).
- [x] B004 `day.py`: Tageskarte je Profil nach plan.md (Entscheidung 3): Kopf (Datum zweistellig), Woche, Schraffur, Abschnitte, 3 + 3, „Gerade dran“ mit Überschrift und einer Zeile, `+n weitere`, Statusfeld `st`, To-dos als Fokusziele mit `p` (Kästchen vorgemerkt, Uhr rechts). Stile 2/3/5/7 nur für PicPak. Abschluss-Ansicht für `day-summary` und für `day` in der Phase `abend` mit `done`/`postponed` (Spec 041).
- [x] B005 Leerlauf `render(None, profil)` und `ansicht(card)`.
- [x] B006 `image.py`: `to_png(raster, variant)` mit Versatz und Rand nach § 4, Palette der Variante, PNG mit Palette (4 bzw. 2 Farben). CLI `python -m tileraster --card karte.json --profile … --variant … -o x.png` und `--dump` (Textansicht des Rasters).
- [x] B007 Tests `server/tileraster/tests/`: Golden-Rasters (`golden/*.json` und `*.txt`) für Tageskarte, Abschluss, Antwort, Frage mit Auswahl, lange Antwort (Scrollen), Leerlauf je Profil. Eigenschaften: `len(t) == w·h`, keine IDs außerhalb des Vertrags, Profile mit zwei Farben nur Stil 0/1, kaputte Karte wirft nicht. `--update-golden`.
- [ ] B008 PNG-Referenzen `server/tileraster/tests/fixtures/picpak/<karte>-<theme>.png` (nach A).

## Paket C – Auslieferung und Formatweiche (nach B-API, mit Attrappe früher)

- [x] C001 `karten/pocket_karten/store.py`: Spalte `geraete.format` (Migration idempotent). `core.py`: `card_out(row, dev, fmt)` mit Hülle (Vertrag § 3), LRU über `(seq, profil)`, `inbox(…, fmt)`; `device_view` mit `format`.
- [x] C002 `app.py`: `X-PDC-Format` bzw. `?format=` bei `/v1/geraet/inbox` und `/v1/geraet/events`, Antwortkopf, `geraete.format` setzen. Tests `karten/tests/test_raster_weiche.py` (mit und ohne Kopf, Profil r1, Entfernen-Ereignisse unverändert).
- [x] C003 `server/main.py`: `/inbox` und `/events` ohne Verteiler mit Weiche und `X-PDC-Profil`; beim Durchreichen an den Verteiler Kopf und Query weitergeben; Antwortkopf durchreichen. Tests `server/tests/test_raster_weiche.py`; alle bestehenden Tests ohne Kopf bleiben grün (SC-004).
- [x] C004 PicPak nur noch aus dem Raster: `picpak_adapter.image/stamped`, `server/framepush.py`, `/internal/render/{profile}` (alle Profile, `?variante=`), `karten/pocket_karten/app.py` Vorschau → `to_png(render(…))`. ETag des Abrufs (Spec 039) über das neue PNG. Tests anpassen (`test_picpak_pull.py`, `test_framepush.py`).
- [x] C005 `/karten/` (`static/app.js`, `index.html`): Spalte „Format“ (alt bzw. `tiles-1`), Vorschau als `<img>` von der Vorschau-API statt `render.js`.
- Umsetzungsnotizen C: `geraete.format` ist `''` (nie abgerufen), `alt` oder `tiles-1`. `X-PDC-Profil` wirkt im Kartenverteiler nur bei Geräten der Art `web` (Web-Vorschau), sonst gilt `geraete.profil`; ohne Kartenverteiler bei jedem Client. LRU je `(seq, profil)` mit 512 Einträgen, in `core.py` und in `server/main.py` getrennt. `/internal/render/{profil}` kennt alle drei Profile, `?variante=` geht vor `?theme=`; Antwortkopf `X-PDC-Variante`, bei PicPak weiter `X-PDC-Theme`. Kein Rückfall-Schalter auf `picpak.render_png` (Vertrag § 6: `to_png` ersetzt es); `server/picpak.py` und seine Paritätstests bleiben bis G.

## Paket D – Web und R1 als Tile-Zeichner (parallel)

- [x] D001 `server/web/tiles.js`: `load`, Atlas je Variante und Stil, `draw` (Versatz, Rand, Fokus-XOR, Scrollen mit `fix`), `compose` (Basis + Fenster), `text(str, bold)` über `chars`. Tests `server/web/test/tiles.test.js` mit Fixture-Rastern (zuerst von Hand, später Golden aus B).
- [x] D002 `server/web/app.js` und `index.html`: Kopf `X-PDC-Format`, Hüllen, Basis plus Fensterstapel (Spec 033), Fokus lokal, A/Enter = `f[i].a` senden + `p`, B/Esc = Fenster schließen, Status ins Feld `st`, Hinweis „Server zu alt“. Kein Aktionen-Overlay. `?profile=` schickt `X-PDC-Profil` und zeichnet das Raster mit der Variante des Profils (PicPak mit allen Stilen aus § 5).
- [x] D003 `clients/r1/app.js`, `index.html`, `style.css`: dasselbe mit Variante `r1`, Rad = Fokus (läuft um, wie PR #24), Seitentaste = aktivieren, Fenster schließen über eigenes Fokusziel des Fensters bzw. langes Drücken (wie heute „Zurück“). Tests `clients/r1/test/app.test.js`.
- [x] D004 Grep-Test (SC-002): keine `fillText`, `fillRect`, `strokeRect`, `arcTo` in `tiles.js`, `app.js` und `clients/r1/app.js` außer dem Ladehinweis.
- Umsetzungsnotizen D: Format je Antwortkopf; fehlt `X-PDC-Format: tiles-1`, zeichnen Web und R1 weiter mit `render.js` (eigener Speicher je Format, `pdc.mode` bzw. `pdc.r1.mode`) statt „Server zu alt“, bis G. R1 schickt `X-PDC-Profil: r1-240x282` (wirkt nur ohne Kartenverteiler). Fenster liegt im selben Canvas wie die Basis (das zweite Canvas der Web-UI nur noch im Altformat). Schließen am R1: Fokusziel `close`, Escape bzw. Backspace; langes Drücken bleibt Diktat. Ohne Tageskarte zeichnet der Client einen eigenen Leerlauf aus Schrift-Glyphs. `server/main.py` liefert `tiles.js` unter `/concierge/` und `/r1/` aus (einzige Zeile außerhalb von D).

## Paket E – Playdate als Tile-Zeichner (parallel)

- [x] E001 `playdate/source/tiles.lua`: `imagetable` laden, invertierte zweite Hälfte, `Tiles.draw(raster, ox, oy, focus, scroll)` mit `gfx.tilemap`, `Tiles.text(str, bold) → ids`.
- [x] E002 `inbox.lua` (Hüllen speichern, `key`/`job`-Regeln wie bisher, Datastore-Version hochzählen und alten Stapel verwerfen), `net.lua` (Kopf `X-PDC-Format`, Antwortkopf prüfen → „Server zu alt“).
- [x] E003 `main.lua`: Basis plus Fenster (Spec 033), Fokus mit ▲▼/Kurbel, A tippen = aktivieren (`Outbox.addCheck`/`addChoice` aus `a`) und `p` anwenden, A halten = Aufnahme, B = Fenster schließen bzw. Diktat beenden, Scrollen bei hohen Fenstern. Zeichnen nur bei Änderung.
- [x] E004 `pairing.lua`, Statuszeile und Leerlauf über `Tiles.text`. Abweichung: `renderer.lua` bleibt bis G im Build, als Rückfall für Server ohne `tiles-1` (statt „Server zu alt“) und für die Kopplung, falls die Tilemap nicht lädt.
- [x] E005 CI `pdx-build.yml`: `assets/tilemap/pocket-table-8-16.png` nach `images/pocket-table-8-16.png` kopieren. `tools/fake_playdate.py --format tiles-1` (prüft Hülle und Raster).
- [ ] E006 Grep-Prüfung (SC-002) für `playdate/source/*.lua` ohne `renderer.lua`: keine `drawText*`, `fillRect`, `drawLine`, `drawRect`, `fillRoundRect` (erledigt in `playdate/tests/test_tiles.py`). Offen: Hand-Probe auf echtem Gerät (SC-005).

## Paket F – Doku (Beginn parallel, Abschluss zuletzt)

- [x] F001 `docs/karten-dsl.md`: Stand 1.9, Abschnitt „Darstellung: Tile-Raster“ (Verweis auf den Vertrag), Aktionen-Overlay entfällt, Profile mit Rastermaßen, Änderungstabelle.
- [x] F002 `assets/README.md`: Tilemap `pocket`, Bereiche, Varianten, Werkzeuge; `std` als Altbestand bis G.
- [x] F003 arc42: 4, 5, 6 (PlantUML-Sequenz „Abhaken mit Vormerkung“), 8, 9 (ADR), 11, 12, 13, 14; `pumldoc.py check`.
- [x] F004 Devlog des Tages, `CLAUDE.md` (R1, Kartenverteiler, Playdate).
- Umsetzungsnotizen F: arc42 1, 4, 5 (Baustein Tilemap), 6 (Formatweiche als Sequenz in Ablauf 2, Ablauf 5 ohne Aktionsmenü), 8, 9 (ADR 78 „gebaut“), 11–15 auf Stand 02.12.; Web und R1 stehen überall als „folgt“ und werden mit D nachgezogen (Kapitel 5, 8 Anhang, 12, DSL-Profiltabelle, `CLAUDE.md`). Zusätzlich `docs/anleitung-karten.md` (Spalte „Format“, Vorschau als Bild, Playdate 0.5 mit Rückfall), `playdate/README.md` (Rückfall bei fehlender Tilemap, offene Hand-Probe), `specs/README.md`.

## Integration

- [ ] I001 Pakete in der Reihenfolge A → B → C → D/E → F in `042-tilemap-raster` zusammenführen, nach jedem Schritt alle Tests.
- [ ] I002 Ende-zu-Ende lokal: Server mit `PDC_AGENT=echo`, Web und `fake_playdate.py --format tiles-1`, Tageskarte, Abhaken, Frage mit Auswahl.
- [ ] I003 PR nach `main`, nach dem Merge `sudo pocket-update`, Playdate-Release `playdate-v*`.

## Nachtrag 02.12. – „Gerade dran“ als ein Satz, Wochentag wie der Monat (E11)

- [x] N001 `server/tileraster/day.py`: `now_sentence`, `clip_words`, `LAYOUT[…]["now"]` (PicPak 2, sonst 1), kein „•“; Wochentag in `ACCENT_AREA` ohne Kasten; Golden-Dateien neu.
- [x] N002 Tests `server/tileraster/tests/test_tileraster.py`: ein Satz, PicPak 2 Zeilen mit Umbruch, R1 und Playdate 1 Zeile, Kürzung an Wortgrenzen, Wochentag wie Monat in allen Profilen.
- [x] N003 Altwege gleichgezogen: `server/web/render.js` (`nowSentence`, Umbruch an Wortgrenzen, kein Punkt) mit Tests, `server/picpak.py` (Referenzbilder neu), `server/cards.py` (`now_sentence` für die Rückfall-`elements`), `docs/karten-dsl.md`.
- [x] N004 Vorschaubilder je Profil als Anhang am PR.

## Paket G – Aufräumen (später, Freigabe des Nutzers)

- [ ] G001 Wenn auf `/karten/` kein Gerät mehr „Format: alt“ zeigt: Altformat abschalten, `_fallback_elements`, `server/web/render.js` (+ Tests), `server/picpak.py` (+ Paritäts-Fixtures), `playdate/source/renderer.lua` und das Tileset `std` entfernen. arc42 und DSL nachziehen.
