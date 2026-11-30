---
description: "Aufgaben für den Rechte-Broker (MVP)"
---

# Tasks: Rechte-Broker (MVP)

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/)

**Tests**: ausdrücklich verlangt (Vorgabe des Nutzers): pytest für Broker, Ende-zu-Ende gegen eine Attrappe des Bilderrahmen-Dienstes, echtes OpenBao in der CI, Host-Tests, shellcheck.

## Format: `[ID] [P?] [Story] Beschreibung`

## Phase 1: Setup

- [X] T001 Ordner `broker/` mit Paket `pocket_broker`, `requirements.txt` (FastAPI, uvicorn, httpx, webauthn), `requirements-dev.txt`, `.gitignore` für `broker/.venv/`
- [X] T002 [P] CI-Workflow `.github/workflows/broker.yml` (pytest, OpenBao laden und wie der Host prüfen); `host.yml` um `test-broker.sh` und Broker-Pakete erweitern

## Phase 2: Grundlagen (blockiert alle Stories)

- [X] T003 `broker/pocket_broker/config.py`: Einstellungen aus `broker.env`, Pfade, Grenzen
- [X] T004 `broker/pocket_broker/store.py`: SQLite-Schema (secrets, requests, grants, passkeys, state, audit), Hash-Kette, Prüfung, Kürzen mit Anker
- [X] T005 `broker/pocket_broker/vault.py`: OpenBao über Unix-Socket (Siegel, Init mit Einrichtung und Widerruf des Root-Tokens, AppRole, KV v2), Fehlerarten ohne Werte
- [X] T006 [P] `broker/pocket_broker/peer.py`: `SO_PEERCRED`, cgroup → Identität, PID-Wiederverwendung
- [X] T007 [P] `broker/pocket_broker/proxy.py`: Ziel-Bindung, Muster, verbotene Kopfzeilen, Ausführung ohne Weiterleitungen, Grenzen, Bereinigung
- [X] T008 `broker/tests/conftest.py`: `FakeVault`, Uhr, Konfiguration, Hilfen; `test_store.py`, `test_proxy.py`, `test_peer.py`

## Phase 3: User Story 1 – Geheimnis hinterlegen (P1)

- [X] T009 [US1] `core.Broker.put_secret/delete_secret` (HTTP-Zugang, Werte nur nach OpenBao, Hinweis auf letzte vier Zeichen)
- [X] T010 [US1] Seite: Formular HTTP-Zugang, Liste ohne Werte (`static/index.html`, `app.js`)
- [X] T011 [US1] Tests: Wert nie in Antworten, DB, Protokoll (`test_core.py`, `test_web.py`)

## Phase 4: User Story 2 – Anfrage und Freigabe (P1)

- [X] T012 [US2] `core`: Anfragen (≤ 10 offen, Aktualisieren, 7 Tage), Freigaben mit Dauer, Ablauf, Entziehen, Verlängern, „Alles sperren“, Hinweis an den Concierge über den Spool
- [X] T013 [US2] `roleapi.py`: `/v1/status`, `/v1/list`, `/v1/request`; `host/lib/pocket_secret.py` und `host/bin/pocket-secret` (`request`, `list`, `status`)
- [X] T014 [US2] Seite: Anfragen, Freigaben, Sperre; Tests (Freigabe, Ablauf, Entziehen, andere Rolle, Limits)

## Phase 5: User Story 3 – Bild hochladen ohne Token (MVP, P1)

- [X] T015 [US3] `core.use_http` und `/v1/http`, `pocket-secret http` mit `--data-file`, `--header`, `-o`, `--wait`, Exit-Codes
- [X] T016 [US3] Ende-zu-Ende-Test `broker/tests/test_e2e.py` gegen eine Attrappe des Bilderrahmen-Dienstes (`PUT /api/push/v1/frames/{id}/image` mit Bearer, spiegelt das Token); Suche nach dem Token in allem, was die Rolle sieht

## Phase 6: User Story 4 – Protokoll (P1)

- [X] T017 [US4] Protokoll für alle Ereignisse, Ansicht mit Filter und Prüfung der Kette auf der Seite, `pocket-status`

## Phase 7: User Story 5 – Entsperren nach Neustart (P1)

- [X] T018 [US5] `core.unseal` (durchreichen, Bremse 5/15 min), Siegel-Episoden je Boot mit Hinweis „Broker entsperren“, „entsperrt“; `vault_state` mit AppRole aus `$CREDENTIALS_DIRECTORY`
- [X] T019 [US5] `core.initialize` + `/broker/api/init` (Schlüssel einmal), Auslieferung der AppRole an den Spool
- [X] T020 [US5] Integrationstest mit echtem OpenBao `broker/tests/test_openbao.py` (Init, KV, Neustart, falscher Schlüssel, Entsperren, kein Klartext auf Platte)

## Phase 8: User Story 6 – Passkey-Step-up und Einrichtungsmodus (P2)

- [X] T021 [US6] `passkey.py` (py_webauthn, Nutzerprüfung), `web.py` Gate (Zone, Allowlist, Cookie, CSRF), Step-up 15 min, Einrichtungsmodus, RP-ID festhalten, letzter Passkey bleibt
- [X] T022 [US6] Tests mit gemocktem WebAuthn (`test_web.py`): Step-up nötig für Eintragen, Freigeben, Verlängern, Entsperren, Aufheben; nicht für Entziehen, Sperren, Ablehnen

## Phase 9: Systemdienst-Freigaben (FR-044 bis FR-046)

- [X] T023 Dienst-Zugang (`kind: service`), Freigabe `deliver` an `dienst:<service>`, Auslieferung, Neu-Auslieferung beim Ersetzen, Entfernen beim Entziehen; Test im Format der `CredentialSource`

## Phase 10: Host

- [ ] T024 `host/lib/broker.sh`: Einstellungen, Download und Prüfung von OpenBao (GPG + SHA-256), Konfiguration, `broker.env`, Nutzer, Venv, `setup_broker`, Statuszeile; öffentlicher Schlüssel im Repo
- [ ] T025 [P] Units `openbao.service`, `pocket-broker.service`, `pocket-broker-spool.path`, `pocket-broker-spool.service` mit Härtung
- [ ] T026 [P] `host/bin/pocket-broker` (status, spool, lock, seal, passkey-reset, reset-vault)
- [ ] T027 Frontdoor: `--broker-socket`, `/broker/` nur im Tailnet, 404 öffentlich, Eintrag in `sites.json`; Generator- und nginx-Integrationstest
- [ ] T028 `setup-host.sh` Abschnitt 7, `pocket-status`; `host/tests/test-broker.sh` (Prüfung, Installation, Konfiguration, Units, Spool)

## Phase 11: Doku und Abschluss

- [ ] T029 [P] `docs/anleitung-broker.md` (nur Platzhalter): Einrichtung, Initialisieren, Unseal-Schlüssel sichern, Passkey, Geheimnis eintragen, Freigeben, Entsperren nach Reboot, Notfall
- [ ] T030 [P] `docs/anleitung-github-login.md`: GitHub-Werte im Broker eintragen statt per SSH
- [ ] T031 [P] `docs/poc-setup.md`, `docs/rollen.md`, Vorlage des Concierge (Hinweis „Broker entsperren“), Vorlagen der Rollen (`pocket-secret`)
- [ ] T032 arc42 (3, 5, 6, 7, 8, 9, 10, 11, 12, 13) von „geplant“ auf „gebaut“ für das MVP, Devlog, Backlog, Spec-Status
- [ ] T033 shellcheck, alle Tests, Prüfung auf private Daten vor jedem Commit, Push, CI grün

## Abhängigkeiten

Phase 2 vor allen Stories; US1 vor US2 vor US3; US5 und US6 parallel zu US3 möglich; Host (Phase 10) nach Phase 2; Doku zuletzt.
