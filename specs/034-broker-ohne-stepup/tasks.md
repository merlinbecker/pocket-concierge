# Tasks: Rechte-Broker von außen ohne Step-up

**Input**: `specs/034-broker-ohne-stepup/` (spec.md, plan.md)

**Tests**: ja (Verfassung): pytest, Host-Tests, Frontdoor mit nginx.

## Phase 1: Broker (US1, US2, US4)

- [x] T001 [US1] `broker/pocket_broker/web.py`: Step-up-Gate, -Endpunkte und Rückruf entfernen; Akteur von außen aus der Kontenliste (`github:<login>`, sonst `github:eigentuemer`)
- [x] T002 [US4] `web.py`: mit H1 in der Zone `public` nur ansehen (403 `tailnet_only`), Feld `read_only`
- [x] T003 `stepup.py` entfernen; `core.py` (Auslieferungs-Haken, Fehlercode), `config.py` (`stepup_seconds`, `web_origin`)
- [x] T004 [US1] Seite: `app.js`, `github.js`, `index.html`, `style.css` ohne Step-up; `draft.js` und dessen Test entfernen, CI-Schritt raus
- [x] T005 [P] Tests: `test_stepup.py` raus; `test_web.py` (Ändern von außen, Akteur, gefälschte Kopfzeilen, CSRF, H1), `test_github_core.py`

## Phase 2: Frontdoor und Host (US2, US3)

- [x] T006 [US2] `host/lib/frontdoor.py`: Weiche `brk.` und interne location entfernen; `/auth/github/callback` allein pocket-server
- [x] T007 `host/systemd/pocket-broker.service` ohne OAuth-Kopie und `web-origin.env`; Spool und `setup_broker` räumen die Kopie weg
- [x] T008 [P] Tests: `test_frontdoor_generator.py`, `frontdoor_integration.sh` (Ändern von außen ohne Step-up, gefälschter Akteur, Gast 403, Rückruf an pocket-server), `test-broker.sh`

## Phase 3: Doku

- [x] T009 `CLAUDE.md`, `docs/anleitung-broker.md`, `docs/anleitung-github-login.md`, Hinweis in Spec 018
- [x] T010 arc42 5, 6, 8, 9 (ADR 70), 11; Devlog 2026-12-01
