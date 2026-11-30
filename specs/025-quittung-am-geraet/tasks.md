# Tasks: Quittung am Herkunftsgerät

**Input**: [spec.md](spec.md), [plan.md](plan.md)

**Tests**: ja (Prinzip V). Ohne Außenwirkung im heutigen Betrieb.

Format: `[ID] [P?] [Story] Beschreibung`; [P] = parallel möglich.

## Phase 1: Kartenverteiler (US1, US3)

- [x] T001 [US1] `store.py`: Spalte `karten.ziel`, bei älteren Datenbanken beim Start nachziehen
- [x] T002 [US1] `config.py`: `PKK_ZIEL_QUELLEN` (Standard `dienst:pocket-eingang dienst:pocket-server`), `PKK_ANTWORT_ZIELE` (Standard `dienst:pocket-eingang=/run/pocket-eingang/rolle.sock`), nur Dienste
- [x] T003 [US1] `core.py`: `ingest(…, ziel)` mit Rechteprüfung (403 `ziel`), Ziel an der Karte, `_distribute` mit Grund `anderes-geraet`, unbekanntes Ziel → heutiger Weg (`ziel-unbekannt`)
- [x] T004 [US1] Typ `eingang`: Standardtyp, Ableitung aus `eingang-*`, AN bei neuen interaktiven Geräten (Vorlage hat Vorrang) und einmalig bei vorhandenen ohne Einstellung (`meta.typ_eingang_an`)
- [x] T005 [US3] Interaktion: „einmal beantwortet“ je Fassung für Quellen mit Rückkanal, `geraet_id` in der Nutzlast, Weitergabe an den Socket der Quelle (`POST /v1/karten/antwort`)
- [x] T006 [US1] `app.py`: Query-Parameter `an_geraet`
- [x] T007 [P] Tests `karten/tests/test_ziel.py`

## Phase 2: pocket-server und `pocket-card` (US1, US2, US3)

- [x] T008 [US2] `karten_key_info` (Ergebnis von `/v1/intern/pruefen`, 5 s Zwischenspeicher), `require_token` legt `pdc_geraet` und `pdc_geraet_id` ab; `device_id_of` für Browser mit Gerätecookie
- [x] T009 [US1] `submit_input(…, geraet_id)` gibt `geraet_id` an die Queue; `emit(…, ziel)` und `karten_mirror` mit `an_geraet` für die Sofort-Quittung (Text und Sprache)
- [x] T010 [US3] `handle_interaction`: Knöpfe `eingang:*` auf Karten `eingang-*` an `eingang_client.answer`, Rückfall auf den heutigen Weg
- [x] T011 [US1] `pocket-card --an-geraet <id>` (nur an den Kartenverteiler), Test in `host/tests/test-karten.sh`
- [x] T012 [P] Tests `server/tests/test_quittung_geraet.py`

## Phase 3: Eingangs-Queue (US1, US3)

- [x] T013 [US2] `core.submit`: `geraet_id` geprüft nach `meta.geraet_id`
- [x] T014 [US1] `worker.send_card`: `--typ eingang`, `--an-geraet` bei bekanntem Gerät
- [x] T015 [US3] `worker.card`: Titel und Knöpfe je Zustand; `Service.answer` (Eingriff, Akteur `geraet:<name>`, Karte neu, veraltete Knöpfe ohne Änderung)
- [x] T016 [US3] `app.py`: `POST /v1/karten/antwort` nur für `dienst:pocket-karten` und `dienst:pocket-server` (`PQE_KARTEN_IDENTITY`)
- [x] T017 [P] Tests `eingang/tests/test_antwort.py`

## Phase 4: Doku

- [x] T018 Spec 023 (offene Frage 5) und Spec 024 (W1, W3, W4, offene Frage 1, T024) auf erledigt
- [x] T019 Anleitungen `docs/anleitung-karten.md`, `docs/anleitung-eingang.md`
- [x] T020 arc42 Kapitel 5, 6, 8, 11, 13; Devlog; Backlog
