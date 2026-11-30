# Tasks: Eingangs-Queue mit Triage und Ausgang

**Input**: [spec.md](spec.md), [plan.md](plan.md), [data-model.md](data-model.md), [contracts/](contracts/)

**Tests**: ja (Prinzip V). Umleiten nur als Schalter, Standard `inbox`.

Format: `[ID] [P?] [Story] Beschreibung`

## Phase 1: Kern (US1, US2, US3, US4, US5)

- [x] T001 [US1] Paket `eingang/pocket_eingang/`: `config.py` (`PQE_*`, Rollen, Befehle), `peer.py` (Kopie aus dem Kartenverteiler), `secrets_scan.py` (Maskieren)
- [x] T002 [US1] `store.py`: Schema aus data-model.md, WAL, Lock, Transaktionen
- [x] T003 [US1] `core.py`: Ablegen (Idempotenz, Maskierung), Übergänge mit Verlauf, Transkript, Themen, Ordnung, Platz
- [x] T004 [US3] `core.py`: Claim mit Quota-Modus, Aktionen, Zeitgrenze, Übersicht
- [x] T005 [US4] `core.py`: Umordnen (vor/nach/Platz/Thema), Themen ordnen, Zusammenlegen, Notiz, Priorität
- [x] T006 [US2] `triage.py`: Prompt, Aufruf, Prüfung, Rückfall, Regeln, Verbrauch
- [x] T007 [US5] `ausgang.py`: ablegen, Status, Zeile, Import
- [x] T008 Aufbewahrung (90 Tage, Aufnahmen)
- [x] T009 [P] Tests `eingang/tests/` für T001–T008

## Phase 2: Dienst und CLI (US2, US3, US5)

- [x] T010 `app.py`: Rollen-Socket mit Rechten nach Identität, Web-API mit Zone und CSRF
- [x] T011 `worker.py`: Takt (Triage, Karte, Benachrichtigung, Zeitgrenze, Aufräumen), Quota-Modus mit Zwischenspeicher; `serve.py`
- [x] T012 `client.py`: `pocket-queue`, `pocket-ausgang` (Standardbibliothek)
- [x] T013 `host/lib/quota.py`: Triage-Verbrauch als Rolle `triage`, Auftragsart `eingang`
- [x] T014 [P] Tests: Rechte, CLI gegen echten Socket mit Attrappen, Worker, Quota-Statistik

## Phase 3: Weiche in pocket-server (US1, US6)

- [x] T015 `server/eingang_client.py` und `submit_input` in `main.py`: `/task-text`, `/rec/*/done`, `/interaction`, Erinnerungs-Nachtrag, Rückfall, Wiederaufnahme der Transkription
- [x] T016 [P] Tests `server/tests/test_eingang_weiche.py`

## Phase 4: UI und Host (US4, US6)

- [x] T017 UI `static/`: Themen, Einträge, Ziehen, Knöpfe, Quota, Ausgang
- [x] T018 Frontdoor `--eingang-socket` (Ort `/eingang/`, Zone `public`, Name reserviert, `sites.json`); Tests
- [x] T019 Unit `pocket-eingang.service`, `host/lib/eingang.sh`, `host/bin/pocket-queue`, `pocket-ausgang`, `pocket-eingang-mode`, `setup-host.sh`, `pocket-status`, pocket-server-Unit; `host/tests/test-eingang.sh`; CI `eingang.yml`, `host.yml`

## Phase 5: Doku

- [x] T020 `docs/anleitung-eingang.md`, `docs/rollen.md`, Vorlage der Concierge-Rolle, `CLAUDE.md`
- [x] T021 arc42 5, 6 (zwei Sequenzen), 7, 8, 9 (ADR), 11, 12, 13; Spec 002 Status
- [x] T022 Devlog, Backlog

## Später

- [ ] T023 Step-up von außen (offene Frage 2)
- [x] T024 Knöpfe auf Quittungskarten (Wunsch W4 an 023, umgesetzt mit [Spec 025](../025-quittung-am-geraet/tasks.md))
- [ ] T025 Rollen-Inboxen in die Queue (Spec 002, FR-023)
