# Tasks: Kartenverteiler aufräumen

**Input**: `specs/040-karten-aufraeumen/` (spec.md, plan.md)

**Tests**: ja (Verfassung): pytest je Bereich getrennt, nur mit Testordnern.

## Phase 1: Matrix (US1)

- [x] T001 [US1] `karten/pocket_karten/typen.py`: Matrix-Typen, Overlay-Regel, Migration `matrix_nur_tageskarten`
- [x] T002 [US1] `core.py`: `is_on`, `set_matrix` (400 `typ_fest`), `create_device`, `_setup`, `overview`
- [x] T003 [US1] Seite: Matrix nur zwei Zeilen, Overlays eingeklappt (`app.js`, `index.html`)
- [x] T004 [P] [US1] Tests: Overlay an/aus nach Art, Migration einmalig, `typ_fest`, Testkarte am PicPak; bestehende Tests anpassen

## Phase 2: Rechte von außen (US2)

- [x] T005 [US2] `config.py` (`hardening`), `app.py` (RAISING nur mit H1, `erweitern` in der Übersicht)
- [x] T006 [US2] `app.js`: Knöpfe nur mit H1 von außen gesperrt; Kommentar in `host/lib/frontdoor.py`
- [x] T007 [P] [US2] Tests: von außen alles, mit H1 403 `tailnet_only`, CSRF bleibt

## Phase 3: Aufbewahrung (US3)

- [x] T008 [US3] `aufbewahrung.py`: `cleanup` (7 Tage, Schutzmenge), `drop_images` mit `VACUUM`; `store.py` ohne `bilder`
- [x] T009 [US3] `picpak_adapter.record` ohne PNG in der DB, Cache `v.last_image`; `/karten/api/bild/<sha>` aus dem Cache; Vorschau fällt zurück
- [x] T010 [P] [US3] Tests: Löschen nach 7 Tagen, Schutz der gezeigten Tageskarte und des Rahmenbilds, Kette unverändert, keine PNGs

## Phase 4: Doku

- [x] T011 `CLAUDE.md`, `docs/anleitung-karten.md`
- [x] T012 arc42 5, 6, 8, 9 (ADR 74–76, ADR 61 abgelöst), 11, 13; Devlog 2026-12-01

## Phase 5: Nachtrag 02.12. – Aufbewahrung minimal (US3)

- [x] T013 [US3] `aufbewahrung.py`: `prune_card` beim Anlegen, `cleanup` mit Regeln 1–4 (aktuelle Fassung, letzte Tageskarte, fertige Overlays, letzte Zustellung), Schutz nur für das Rahmenbild
- [x] T014 [US3] `store.py`: `abgeloest`, `karten.geliefert`; `core.py`: `_new_version`, `refresh_today`, `_distribute` → `prune_card`, `interaction` mit `_superseded` (409 `veraltet`), `LEGACY_WINDOW`; `serve.py` 15 min
- [x] T015 [P] [US3] Tests `karten/tests/test_aufbewahrung.py`; bestehende Tests angepasst (`test_core`, `test_raster_weiche`, `test_aufraeumen`)
- [x] T016 Doku: Spec (Nachtrag), arc42 5, 6, 8, 9 (ADR 79), 11, 13, 15, `CLAUDE.md`, Anleitung, Devlog 2026-12-02
