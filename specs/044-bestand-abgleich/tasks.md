# Tasks: Bestandsabgleich und 410 für gelöschte Karten

**Input**: `specs/044-bestand-abgleich/` (spec.md, plan.md)

**Tests**: ja (Verfassung V): pytest mit Testordner, node ohne Browser, Lua headless mit lupa.

## Phase 1: Server (US1, US2)

- [x] T001 [US1] `karten/pocket_karten/core.py`: `bestand`, `inbox` mit `bestand`
- [x] T002 [US1] `karten/pocket_karten/app.py`: SSE-Ereignis `bestand` nach dem Aufholen und bei Änderung
- [x] T003 [US2] `core.py`: 410 `geloescht` für unbekannte und gelöschte Fassungen, 404 und 409 wie Spec 040
- [x] T004 [US2] `server/main.py`, `server/eingang_client.py`: 410 auf dem Bestandsweg und bei Quittungen ohne Eintrag (`Gone`)
- [x] T005 [P] [US1, US2] Tests: `karten/tests/test_bestand.py`, `test_aufbewahrung.py` angepasst, `server/tests/test_karten_weiche.py`, `test_quittung_geraet.py`, `test_interaction.py`

## Phase 2: Clients (US3)

- [x] T006 [US3] Web `server/web/app.js`: Bestand aus Strom und Abfrage, 410 verwirft; Test `server/web/test/app.test.js`
- [x] T007 [US3] R1 `clients/r1/app.js`: dasselbe; Test `clients/r1/test/app.test.js`
- [x] T008 [US3] Playdate `inbox.lua`, `outbox.lua`, `main.lua`, `pdxinfo` 0.5.1; Test `playdate/tests/test_tiles.py`

## Phase 3: Doku

- [x] T009 Verträge `specs/023-kartenverteiler/contracts/geraete-api.md`, `specs/042-tilemap-raster/contracts/tile-raster.md` § 3
- [x] T010 arc42 Kapitel 6, 8, 9 (ADR 80), 15; `specs/README.md`; Devlog 2026-12-02
