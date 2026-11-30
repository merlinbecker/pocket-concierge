# Tasks: Weitere GitHub-Konten für die Webseite

**Input**: `specs/017-web-konten/` (spec.md, plan.md, data-model.md, contracts/, quickstart.md)

**Tests**: ja (Verfassung V): pytest mit Attrappen, nginx-Integrationstest, shellcheck.

## Phase 1: Server (US1, US2, US3, US4, US5)

- [x] T001 [US1] [US5] `server/ghauth.py`: `Account`, `AccountsFile` (JSON, strenge Rechte, Neu-Einlesen bei Änderung), Verknüpfung mit `github-oauth`, Rückfall auf `PDC_GITHUB_ALLOWED_ID`, Pfad `PDC_GITHUB_ACCOUNTS_FILE`
- [x] T002 [US2] [US5] `server/webauth.py`: `github_tags` (Tag → Konto), Bindung je Konto, `drop_github_sessions`
- [x] T003 [US1] [US3] [US4] `server/main.py`: Rückruf prüft gegen die Liste, `/auth/check` mit `X-PDC-Site` und `X-Original-URI`, `/broker` nur Eigentümer, `/concierge/` in der Middleware, Startseite gefiltert
- [x] T004 [P] `server/tests/test_web_accounts.py`: Anmeldung mehrerer Konten, Neu-Einlesen ohne Neustart, Sitzungsende, Seitenrechte, kodierte Pfade, kein `/broker/`, 2FA, Übernahme, kaputte Liste

## Phase 2: Broker (US1, US2, US5)

- [x] T005 [US1] `broker/pocket_broker/store.py` (Tabelle), `config.py` (`PKB_SITES_FILE`), `webaccounts.py`, `core.py`
- [x] T006 [US1] [US2] `web.py`: Endpunkte (Tailnet, Akteur im Audit), Zustand
- [x] T007 [US1] `static/`: Abschnitt „Webseite: GitHub-Konten“
- [x] T008 [P] `broker/tests/test_webaccounts.py`: Tailnet-Akteur, Audit, Auslieferung, letztes Konto, Eigentümer, Seiten, Auflösen mit Attrappe, Übernahme

## Phase 3: Frontdoor und Host (US3, US4)

- [x] T009 [US3] [US4] `host/lib/frontdoor.py`: `$pdc_site` je `location`, `X-PDC-Site` an `/_pdc_auth`; Generator-Tests
- [x] T010 [US4] `host/tests/frontdoor_integration.sh`: Gast-Konto mit Seitenauswahl, Eigentümer, `/broker/`, kodierte Pfade
- [x] T011 [US5] `host/lib/weblogin.sh`: Prüfung akzeptiert Kontenliste statt `PDC_GITHUB_ALLOWED_ID`; `test-web-login.sh`

## Phase 4: Doku

- [x] T012 `docs/anleitung-broker.md`, `docs/anleitung-github-login.md` (Abschnitt „Weitere Konten“), `docs/rollen.md`
- [x] T013 arc42 5, 6, 8, 9, 11, 12; Devlog 2026-11-30; Backlog; `CLAUDE.md`
