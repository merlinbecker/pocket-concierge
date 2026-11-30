# Tasks: Frontdoor-Anmeldung über GitHub und ein Eingang auf 443

**Input**: `specs/015-frontdoor-github-login/` (spec.md, research.md, plan.md, data-model.md, contracts/, quickstart.md)

**Umplanung 2026-11-30:** Nur Phase 3 (Teil A) ist umgesetzt. Phasen 1, 2 und 4 sind Teil B und zurückgestellt (nach Spec 005, 443 erst nach erfolgreicher Probe-Anmeldung); T014–T016 werden dann mit dem Broker als Quelle neu gefasst.

**Tests**: ja (Verfassung V): pytest mit GitHub-Attrappe, Generator- und Integrationstest mit nginx, Shell-Tests mit Attrappen.

## Phase 1: Frontdoor mit einem Eingang (US3) – zurückgestellt

- [ ] T001 [US3] `host/lib/frontdoor.py`: ein Listener, Zone aus Kopfzeilen (`map`), Backend je Zone, Identität nur im Tailnet, HSTS nur öffentlich, Sperre `$pdc_deny` für Geräte-API und Seiten „nur Tailnet“, `underscores_in_headers off`, Kennzeichen `pdc-entry: shared`; `--public-port` entfällt
- [ ] T002 [P] [US3] `host/tests/test_frontdoor_generator.py` an das neue Modell
- [ ] T003 [US3] `host/tests/frontdoor_integration.sh`: ein Port, gefälschte Kopfzeilen (Funnel + Login, ohne beide, `_`-Schreibweise, `X-PDC-Zone`), Geräte-API und tailnet-only öffentlich 404
- [ ] T004 [US3] `host/lib/frontdoor.sh`, `host/bin/pocket-site`, `pocket-frontdoor.service`: nur noch ein Port

## Phase 2: Funnel auf 443 (US3) – zurückgestellt

- [ ] T005 [US3] `host/lib/funnel.sh`: `funnel_wanted`, `serve_configured`, `funnel_stale_ports`, `frontdoor_shared_ok`, neues `setup_funnel`, `has_web_login`
- [ ] T006 [US3] `host/setup-host.sh`: Funnel-Port 443/8443/10000 (Standard 443), öffentlicher Socket immer, Sicherheitsprüfung nach neuem Modell, `serve_tailnet` ohne Flattern, alte Einträge abbauen
- [ ] T007 [P] [US3] `host/tests/test-funnel.sh`: Attrappe mit Zustand; Migration 8443 → 443, zweiter Lauf ohne Änderung, Abschalten, Rückfall ohne Frontdoor, unsichere Ziele
- [ ] T008 [US3] `host/bin/pocket-status`: Funnel-Adresse und -Ziel nach neuem Modell, Anmeldemodus

## Phase 3: GitHub-Anmeldung im Server (US1, US2, US6)

- [x] T009 [US1] `server/ghauth.py`: Konfiguration, PKCE, GitHub-Client (httpx, Transport austauschbar), Widerruf
- [x] T010 [US1] `server/webauth.py`: Modus, Herkunft der Sitzung, Dauer (GitHub 7 Tage), `web_oauth`, `web_github_logins` (Einmal-Links → Teil B)
- [x] T011 [US1] `server/main.py`: `/auth/methods`, `/auth/github/start`, `/auth/github/callback`, 410 im Modus `github`, `next` geprüft, `/health` (`/auth/emergency` → Teil B)
- [x] T012 [US1] `server/web/login.html`, `login.js`: Knopf „Mit GitHub anmelden“, Passwort nur wenn erlaubt, Fehlermeldungen
- [x] T013 [P] [US1] [US2] `server/tests/test_github_login.py`: Erfolg je Zone, Token widerrufen, falsche ID, 2FA aus/fehlt/abschaltbar, `state`/PKCE/Cookie/Ablauf/Wiederholung, Zonenwechsel, GitHub-Fehler, Widerruf scheitert, offene Weiterleitung, Bremse, keine Geheimnisse im Protokoll, Modi, Sitzungsdauer, Credential-Quelle, Kopfzeilen-Fälschung

## Phase 4: Übergang und Notzugang (US4, US5) – zurückgestellt

- [ ] T014 [US4] `host/lib/weblogin.sh`: Datei prüfen, Drop-in, Adresse
- [ ] T015 [US4] `host/bin/pocket-web-login`: `status`, `check`, `switch`, `emergency`, `logout-all`; `pocket-web-password` schaltet `github` → `both`
- [ ] T016 [US4] `host/setup-host.sh`: Drop-in bei gültiger Datei, sonst entfernen; Hinweise
- [ ] T017 [P] [US4] `host/tests/test-web-login.sh`, CI `host.yml`

## Phase 5: Doku

- [x] T018 arc42 (5, 6, 7, 8, 9, 11, 12, 13: Stand Teil A), `docs/anleitung-github-login.md` (ohne Eintragen per SSH), `CLAUDE.md`, Devlog, Backlog, Spec-Status
- [ ] T019 Teil B: `docs/poc-setup.md` Abschnitt 6, `docs/rollen.md`, `docs/bootstrap.md` beim Umstellen auf 443

## Phase 6: Teil B, neu gefasst (Convergence 2026-11-30)

Ersetzt T001–T008 und T014–T017 (Entwurf siehe [plan.md](plan.md), „Teil B: Umsetzung“). Standard bleibt der heutige Zustand.

- [x] T020 [US4] `server/webauth.py`, `server/main.py`: `web_emergency`, `GET /auth/emergency` (nur Tailnet/lokal, 12 h, einmal), Web-Zone am lokalen Eingang, `/health` mit `github.ready`, `github.problem`, `emergency`; Umleitung von `/auth/github/start` auf `PDC_WEB_ORIGIN` bei gleichem Knoten und anderem Port; `webauth.py emergency --db`
- [x] T021 [P] [US4] `server/tests/test_github_login.py` bzw. `test_emergency.py`: Notzugang je Zone, einmal, Ablauf, öffentlich 404, Modus github; Umleitung beim Start; `/health`
- [x] T022 [US4] `host/lib/weblogin.sh` (set_env, Modus, Credential-Datei prüfen, Adresse), `pocket-web-password` nutzt sie und schaltet `github` → `both`
- [x] T023 [US4] `host/bin/pocket-web-login`: `status`, `check`, `switch`, `emergency`, `logout-all`
- [x] T024 [US4] `pocket-server.service`: `PDC_GITHUB_CREDENTIAL_FILE`, `web-origin.env`; `setup-host.sh` schreibt `PDC_WEB_ORIGIN` aus dem DNS-Namen und dem eingerichteten Eingang
- [x] T025 [P] [US4] `host/tests/test-web-login.sh` mit Attrappen (systemctl, curl, runuser), CI `host.yml`
- [x] T026 [US3] `host/lib/frontdoor.py` `--entrance shared` (Verteiler, Zonen-Blöcke an Unix-Sockets, Kennzeichen), `frontdoor.sh` übernimmt den aktiven Modus
- [x] T027 [P] [US3] `host/tests/test_frontdoor_generator.py` und `frontdoor_integration.sh`: gemeinsamer Eingang mit gefälschten Kopfzeilen (Funnel + Login, ohne beide, `_`, `X-PDC-Zone`), Geräte-API, `/internal`, tailnet-only, `/broker/`, `/auth/emergency` öffentlich 404
- [x] T028 [US3] `host/lib/funnel.sh` (`funnel_risky`, `serve_configured`, Abbau alter Einträge, Ziel 443) und `setup-host.sh` (Schalter 443, Regel Modus `github`, Reihenfolge beim Rückweg); `pocket-status`
- [x] T029 [P] [US3] `host/tests/test-funnel.sh`: Attrappe mit Zustand; 8443 → 443, zweiter Lauf ohne Änderung, Rückweg, unsichere Ziele
- [ ] T030 Doku: `docs/anleitung-github-login.md`, `docs/poc-setup.md` Abschnitt 6, `docs/rollen.md`, arc42, Devlog, Backlog, Spec-Status
