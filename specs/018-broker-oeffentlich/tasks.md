# Tasks: Rechte-Broker öffentlich für den Eigentümer, Zonen der Seiten

**Input**: `specs/018-broker-oeffentlich/` (spec.md, plan.md, contracts/)

**Tests**: ja (Verfassung V): pytest mit Attrappen, nginx-Integrationstest, shellcheck.

## Phase 1: Frontdoor (US1, US2, US5)

- [x] T001 [US5] `host/lib/frontdoor.py`: Zone `owner-only`, `$pdc_site_zone`/`X-PDC-Site-Zone`, Broker öffentlich (`--broker-public`), Rückruf-`location`, `sites.json` mit Broker `owner-only`
- [x] T002 [US5] `host/bin/pocket-site`, `host/lib/frontdoor.sh` (`POCKET_FRONTDOOR_BROKER_PUBLIC`)
- [x] T003 [P] `host/tests/test_frontdoor_generator.py`: Zonen, Broker öffentlich, Rückruf, abschaltbar

## Phase 2: pocket-server (US1, US2)

- [x] T004 [US1] [US2] `server/main.py`: `may_open` mit owner-only, `/auth/check` mit `X-PDC-Site-Zone`, Startseite mit allen Zonen (grau)
- [x] T005 [P] `server/tests/test_zones.py`: Startseite Eigentümer/Gast/Tailnet, owner-only, Gast nie Broker

## Phase 3: Broker (US3, US4)

- [x] T006 [US3] `broker/pocket_broker/stepup.py`, `config.py`: OAuth-Ablauf mit PKCE, Prüfung Konto-ID und 2FA, Zugangsdaten (Speicher, Credential, Tresor)
- [x] T007 [US3] `core.py`: Kopie `pocket-broker--github-oauth` beim Ausliefern und Löschen
- [x] T008 [US3] [US4] `web.py`: Tor öffentlich (Lesen frei, Ändern nur mit Step-up), Endpunkte `stepup/github`, `stepup/callback`, Akteur `github:<login>`
- [x] T009 [US3] `static/`: Knopf „Mit GitHub bestätigen“, Restzeit, Hinweis bei `stepup`
- [x] T010 [P] `broker/tests/test_stepup.py`: öffentlich ansehen, ändern ohne Step-up 403, mit Step-up ok, nach 5 min abgelaufen, falsche ID, ohne 2FA, state/Cookie falsch, einmalig, Tailnet unverändert

## Phase 4: Host (US3)

- [x] T011 `host/bin/pocket-broker` (Spool), `host/systemd/pocket-broker.service`; `host/tests/test-broker.sh`
- [x] T012 `host/tests/frontdoor_integration.sh`: Broker öffentlich (Eigentümer, Gast, ohne Step-up), Rückruf-Pfad, Startseite grau, gefälschte Kopfzeilen

## Phase 5: Doku

- [x] T013 `docs/anleitung-broker.md`, `docs/anleitung-github-login.md`, `docs/rollen.md`, `CLAUDE.md`
- [x] T014 arc42 5, 6, 7, 8, 9 (ADR 52), 11, 12, 13; Devlog 2026-11-30; Backlog

## Phase 6: Nachtrag 2026-11-30 (Bugfix: Speichern von außen scheiterte still)

- [x] T015 [US3] `broker/pocket_broker/web.py`: 403 ohne Step-up maschinenlesbar (`stepup.required/ready/problem/start/seconds`), `draft.js` ausliefern
- [x] T016 [US3] `broker/pocket_broker/static/draft.js`: Entwurf ohne `password`/`hidden`/`file`/`data-secret`, 15 Minuten, einmal lesbar
- [x] T017 [US3] `broker/pocket_broker/static/app.js`, `index.html`, `style.css`: Hinweis mit Knopf vor dem Absenden (Leiste oben mitlaufend, je Formular), Fehler sichtbar am Formular, Wiederherstellen nach der Rückkehr
- [x] T018 [US3] `broker/pocket_broker/stepup.py`: `redirect_uri` = `<origin>/auth/github/callback`, `state` = `brk.<Zufall>`
- [x] T019 [US3] `host/lib/frontdoor.py`: Weiche `state=brk.…` → `/_pdc_broker_stepup` (internal) → Broker; alter Unterpfad 404
- [x] T020 [P] Tests: `broker/tests/test_stepup.py`, `broker/tests/js/draft.test.js` (CI `broker.yml`), `host/tests/test_frontdoor_generator.py`, `host/tests/frontdoor_integration.sh`
- [x] T021 Doku: `docs/anleitung-broker.md` (Von außen ändern), `docs/anleitung-github-login.md` (genau eine Callback-URL), `CLAUDE.md`, arc42 6 und 8, Vertrag `contracts/stepup.md`, Devlog

