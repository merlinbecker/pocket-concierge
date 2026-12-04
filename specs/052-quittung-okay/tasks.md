# Tasks: Quittung mit „Okay“

**Tests**: ja (Verfassung V).

## Phase 1: Server (US1, US2)

- [x] T001 [US1] `worker.py`: Knöpfe Okay, Dringend/Normal, Zurückziehen bzw. Okay, Einreihen, Zurückziehen; Test `eingang/tests/test_antwort.py` (Parken alter Karten wirkt weiter)
- [x] T002 [US1] `server/cards.py`: `action: close` behalten; Test in `server/tests`
- [x] T003 [US1] `tileraster/window.py`: Fokusziel `close`, keine Zeile „Zurück“; Golden `quittung` für alle Profile
- [x] T004 [US1] `karten/pocket_karten/core.py`: `choose` auf „Okay“ = `close`; Test `karten/tests/test_ziel.py`

## Phase 2: Altformat

- [x] T005 `render.js`, `server/web/app.js`, `clients/r1/app.js`: Auswahl mit `close` schließt; Test `server/web/test/render.test.js`

## Phase 3: Doku

- [x] T006 `docs/karten-dsl.md`, `docs/anleitung-eingang.md`, Vertrag `tile-raster.md`
