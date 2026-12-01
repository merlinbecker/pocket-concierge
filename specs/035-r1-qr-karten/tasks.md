# Tasks: QR-Code für den R1 direkt auf /karten/

**Input**: `specs/035-r1-qr-karten/` (spec.md, plan.md)

**Tests**: ja (Verfassung): node-Test mit Python-Gegenprobe, pytest.

## Phase 1: Bibliothek

- [x] T001 `qrcode-generator` 2.0.4 aus der npm-Registry holen, Integrität prüfen, mit GitHub-Tag vergleichen; `static/vendor/qrcode.js`, `LICENSE-qrcode-generator`, `README.md` (Version, Quelle, SHA-256)

## Phase 2: Seite (US1)

- [x] T002 [US1] `static/r1qr.js`: `payload`/`text` wie `tools/r1_qr.py`, `matrix` (L, Byte, UTF-8), `svg` über DOM
- [x] T003 [US1] `static/index.html`, `static/app.js`, `static/style.css`: Kasten mit QR-Code, Hinweis, Adressfeld, „ausblenden“, nur für `r1`
- [x] T004 [US1] `app.py`: `UI_FILES` um `r1qr.js` und `qrcode.js`

## Phase 3: Tests

- [x] T005 [P] `karten/tests/js/r1qr.test.js`: Gegenprobe mit `r1_qr.py`, eigener QR-Leser, Hash der Bibliothek, kein Browser-Speicher
- [x] T006 [P] `karten/tests/test_app.py`: Auslieferung mit CSP, `vendor/` sonst 404
- [x] T007 CI `karten.yml`: `node --check` auch für `vendor/`, node-Test, Pfad `tools/r1_qr.py`

## Phase 4: Doku

- [x] T008 `docs/anleitung-r1.md` (beide Wege), `docs/anleitung-karten.md`, arc42 5, 8, 9 (ADR 71), Devlog

## Offen

- [ ] T009 Scan am echten R1 (SC-003)
