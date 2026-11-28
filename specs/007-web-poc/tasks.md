# Tasks: Web-UI als erster Geräte-POC

**Input**: `specs/007-web-poc/` (plan.md, spec.md, research.md, data-model.md, contracts/http.md, contracts/pocket-card.md)

**Tests**: ja, `server/tests/` (pytest) und `host/tests/test-pocket-card.sh` (Verfassung V).

## Phase 1: Grundlagen

- [x] T001 `server/requirements.txt` (fastapi, uvicorn, httpx), `server/requirements-whisper.txt`, `server/requirements-dev.txt`
- [x] T002 `server/main.py`: Konfiguration aus der Umgebung, Datenordner mit Eltern anlegen, Worker als `process_next()` mit Start beim App-Start und `PDC_WORKER=0` für Tests
- [x] T003 [P] `server/tests/conftest.py`: frischer Server je Test mit eigenem `PDC_DATA`, TestClient von 127.0.0.1

## Phase 2: User Story 6 – Zugang nur für den Nutzer (P1)

- [x] T004 [US6] Zugangs-Middleware in `server/main.py`: Allowlist `PDC_ALLOWED_LOGINS` auf `Tailscale-User-Login`, lokale Ausnahme nur für `/health` und `/internal/cards`, `PDC_ALLOW_LOCAL`, fail-closed mit Startwarnung, `access` in `/health` (data-model.md Host.server.env)
- [x] T005 [US6] Tests `server/tests/test_access.py`: erlaubt, fremder Login, fehlender Header, leere Allowlist, lokale Ausnahme, `/internal` über Serve gesperrt

## Phase 3: User Story 2 – Kartenprüfung (P1)

- [x] T006 [US2] `server/cards.py`: Adapter „Kartenprofil 400×240“ nach data-model.md Karte.* (Version, Titel, kind, key, topic, Elemente inkl. `checklist`, Grenzen, Standard-Auswahl, Steuerzeichen), `parse_payload()` für JSON/Liste/`{"cards"}`/Text, Fallback Textkarte, Protokoll der Reparaturen
- [x] T007 [US2] Tests `server/tests/test_cards.py`: Katalog kaputter Eingaben (kein JSON, abgeschnitten, falsche Typen, unbekannte Elemente, zu lang, zu viele Auswahlen und Karten, unbekannte Version, leer)

## Phase 4: User Story 1 – Text → Concierge → Karte (P1)

- [x] T008 [US1] Modus `PDC_AGENT=concierge` in `server/main.py`: Auftrag nach contracts/http.md per `PDC_INBOX_CMD` (Standard `pocket-inbox`), Job `waiting`, Statuskarte, Fehlerkarte bei Fehlschlag
- [x] T009 [US1] `POST /internal/cards` nach contracts/http.md (Karten-Token, localhost, Weiterleitungs-Kopfzeilen, 64 KB, Job `done`)
- [x] T010 [US1] `GET /events?since=` (SSE, `once` für Tests, Lebenszeichen)
- [x] T011 [P] [US1] `host/bin/pocket-card` nach contracts/pocket-card.md
- [x] T012 [US1] Tests `server/tests/test_concierge.py` (pocket-inbox-Attrappe, simuliertes pocket-card, unbekannter Job, Token, Kopfzeilen) und `server/tests/test_inbox.py` (since-Cursor, SSE)
- [x] T013 [P] [US1] `host/tests/test-pocket-card.sh` mit curl-Attrappe

## Phase 5: User Story 3 – Sprache mit Voxtral (P1)

- [x] T014 [US3] `server/stt.py`: Provider `none`, `faster-whisper`, `whisper-cli`, `voxtral` (httpx, Multipart, Zeitlimit, Fehler ohne Antworttext/Key)
- [x] T015 [US3] `POST /rec/{id}/done` mit `format: s16le`; Meldung „Spracherkennung nicht eingerichtet“
- [x] T016 [US3] Tests `server/tests/test_stt.py`: MockTransport prüft URL, Kopfzeile, Modell, Sprache, WAV; Fehler, fehlender Key, Key nicht in Karte/Protokoll, `none` schickt nichts

## Phase 6: User Story 4 – Vorlagen und Abhaken (P2)

- [x] T017 [US4] `POST /interaction` mit `action`, `item`, Kartenkontext (Titel, key, topic) für den Agenten; Echo-Agent liefert Checkliste mit Vorlagen und spiegelt Abhaken
- [x] T018 [US4] Tests `server/tests/test_interaction.py`: Idempotenz, Kontext im Auftrag, Echo-Abhaken

## Phase 7: Web-UI (US1, US3, US4)

- [x] T019 [P] `server/web/render.js`: Renderer 400×240, 1 Bit, Tileset `std`, Elemente inkl. `checklist` mit „vorgemerkt“, Trefferflächen für Klicks
- [x] T020 `server/web/app.js`: Token-Abfrage, Push mit Rückfall auf Polling, Kartenliste mit Ersetzen nach `key`/Job, Tasten wie Playdate, Interaktionen mit Wiederholung, Aufnahme (MediaRecorder → 16 kHz PCM → Chunks)
- [x] T021 [P] `server/web/index.html`, `server/web/style.css`; Auslieferung über `StaticFiles` in `server/main.py`

## Phase 8: User Story 5 – Betrieb auf dem Host (P2)

- [x] T022 [US5] `host/systemd/pocket-server.service`
- [x] T023 [US5] `host/setup-host.sh`: python3-venv, venv mit Prüfsumme, `server.env` einmal, `card.env` mit erhaltenem Token, Unit-Platzhalter, Dienst, Funnel-Prüfung, `tailscale serve` mit HTTPS-Prüfung und Warnung
- [x] T024 [US5] `host/bin/pocket-status`: Zeile für `pocket-server` mit Zugang
- [x] T025 [US5] `host/templates/concierge/CLAUDE.md`: Abschnitt „Karten für Geräte“

## Phase 9: Feinschliff

- [x] T026 `.github/workflows/server.yml` (pytest, `node --check`); `host.yml` um den neuen Test ergänzen
- [x] T027 Doku: `docs/karten-dsl.md` (checklist, key, topic, Änderungsliste), arc42 Kapitel 5, 6, 7, 8, 9, 11, 12, 13, `docs/rollen.md`, `docs/bootstrap.md`, `docs/poc-setup.md`, `server/.env.example`, `server/agent_prompt.example.md`, `README.md`, `CLAUDE.md` (Server)
- [x] T028 Devlog `docs/devlog/2026-11-28.md`, Backlog-Zeile in `docs/backlog/README.md`, Spec-Status

## Abhängigkeiten

T001–T003 vor allem anderen. T004 vor allen Endpunkt-Tests. T006 vor T009 und T017. T008–T010 vor T020. T022 vor T023. T026 nach allen Tests.

## Nachtrag

- [x] T900 FR-031: Seite passt ohne Scrollen in den Bildschirm; Canvas per `fitScreen()` in `server/web/app.js` skaliert, Layout in `server/web/style.css` (Hoch- und Querformat)
- [x] T901 FR-032: Tileset `std` als 16×16-Bitmaps in `server/web/render.js` (dazu Rahmen und Kästchen), Framebuffer plus `present()` in `server/web/app.js` ohne Glättung

## Parallel

T003, T011, T013, T019, T021 berühren eigene Dateien und können parallel laufen.

## Strategie

MVP ist User Story 6 + 2 + 1 (Text über den Concierge mit Zugangsschutz), danach Sprache (US3), Vorlagen (US4), Betrieb (US5).
