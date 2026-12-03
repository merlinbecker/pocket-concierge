# Tasks: Geräte zeigen nur die Tageskarte und die Quittung

**Tests**: ja (Verfassung V).

## Phase 1: Server (US1, US2)

- [x] T001 [US1] `config.py`, `core.py`: Filter `PKK_GERAETE_FENSTER`, Zurücknehmen beim Start
- [x] T002 [US2] `store.py`, `core.py`, `aufbewahrung.py`: `close`, Auswahl schließt mit, Tabelle `geschlossen`
- [x] T003 [US2] `server/main.py`: `close` auf dem Bestandsweg
- [x] T004 Tests: `karten/tests/test_nur_tageskarte.py` (neu), `test_ziel.py` angepasst (Quittung nach Antwort zu), Testvorgabe `*` in `karten/tests/conftest.py` und `server/tests/test_karten_weiche.py`, `server/tests/test_interaction.py`

## Phase 2: Clients (US2)

- [x] T005 Web, R1: `close` beim Wegklicken; Tests `server/web/test/app.test.js`, `clients/r1/test/app.test.js`
- [x] T006 Playdate `view.lua`, `pdxinfo` 0.5.2; Test `playdate/tests/test_tiles.py`

## Phase 3: Doku

- [x] T007 Verträge `specs/023-kartenverteiler/contracts/geraete-api.md`, `specs/042-tilemap-raster/contracts/tile-raster.md`
- [x] T008 arc42 Kapitel 6, 8, 15 (ADR 81); `docs/anleitung-karten.md`; `CLAUDE.md`; `specs/README.md`; Devlog 2026-12-03
