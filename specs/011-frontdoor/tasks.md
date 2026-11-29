# Tasks: Frontdoor für mehrere Webseiten mit gemeinsamem Login

**Input**: `specs/011-frontdoor/` (plan.md, spec.md, research.md, data-model.md, contracts/http.md, contracts/pocket-site.md, quickstart.md)

**Tests**: ja, pytest unter `server/tests/` und `host/tests/`, Shell-Test für `pocket-site`, in CI `nginx -t` und Integrationsdurchlauf (Verfassung V).

## Phase 1: Server – neue Pfade und Prüfstelle (US1, US3, US4)

- [x] T001 [US4] `server/main.py`: Zonen und Pfade neu (`/`, `/login`, `/auth/*`, `/concierge/*`), Router unter `/concierge/api`, Grafiken unter `/concierge/gfx/`, Dateien der UI über eine feste Liste statt `StaticFiles`; 308 für alte Pfade (contracts/http.md)
- [x] T002 [US1] `server/main.py`: `/auth/login`, `/auth/logout`, `/auth/session` (bisher `/web/…`), `GET /auth/check` (204/401/403, `X-Original-Method`, `same_origin`), Startseite `/` aus `PDC_SITES_FILE` (Filter nach Zone, HTML maskiert), `X-PDC-Zone` bei der Eingangserkennung (research.md 2, 4)
- [x] T003 [US4] `server/web/index.html`, `app.js`, `render.js`: relative Pfade (`api/…`, `gfx/`), `/auth/session`, `/auth/logout`, Rückkehr über `/login?next=…`
- [x] T004 [US1] `server/web/login.html`, `login.js`: `/auth/login`, sichere `next`-Prüfung; `server/web/home.js` (Abmelden auf der Startseite)
- [x] T005 [P] [US4] Bestehende Tests (`test_access.py`, `test_webauth.py`, `test_gfx.py`, `test_remind.py`, `conftest.py`) auf die neuen Pfade; Weiterleitungen alter Pfade
- [x] T006 [P] [US1] `server/tests/test_frontdoor.py`: `/auth/check` je Zone, Sitzung, Allowlist, CSRF der Original-Methode, gefälschte Zonen-Kopfzeile, Startseite (Zonenfilter, Maskierung, ohne Ziele), `/login` mit Sitzung, `/concierge/` ohne Sitzung

## Phase 2: Generator und Anwenden (US2, US3, US5)

- [x] T007 [US2] `host/lib/frontdoor.py`: Seitendateien parsen und prüfen (Namen, reserviert, Dateiname, Ziele, Wurzel, Dotordner, Symlinks, Zeichen, Ports, Zonen), `nginx.conf` und `sites.json` erzeugen; Unterbefehle `render`, `validate`, `list`, `write` (research.md 5–8)
- [x] T008 [P] [US2] `host/tests/test_frontdoor_generator.py`: gültige und ungültige Seiten, Traversal, Namenskonflikte, `concierge` reserviert, Inhalt der Blöcke je Zone, Cookie-Filter, Kopfzeilen; `nginx -t`, wenn nginx vorhanden
- [x] T009 [US5] `host/lib/frontdoor.sh`: Einstellungen (Ports, Pfade, Wurzel), `frontdoor_apply` (Temp, `nginx -t`, atomar übernehmen, Reload/Start, sonst alte behalten), `frontdoor_install` (Paket mit Maske, Systemdienst nginx aus)
- [x] T010 [US2] `host/bin/pocket-site`: add/list/remove/check (contracts/pocket-site.md)
- [x] T011 [P] [US2] `host/tests/test-pocket-site.sh`: Attrappen `systemctl`, `nginx`; add/list/remove/check, ungültige Angaben ändern nichts, kaputte Konfiguration nimmt die Seite zurück, kein root

## Phase 3: Host (US5)

- [x] T012 [US5] `host/systemd/pocket-frontdoor.service`
- [x] T013 [US5] `host/setup-host.sh`: Frontdoor installieren und anwenden, `tailscale serve` auf 8080 (Rückfall 8000), Funnel auf 8081 (Rückfall 8001), Schutzprüfung für beide privaten Ports, `sites.d` anlegen, `PDC_SITES_FILE`
- [x] T014 [US5] `host/lib/funnel.sh`: Ziel-Port der Frontdoor; `host/tests/test-funnel.sh` angepasst
- [x] T015 [US5] `host/bin/pocket-status`: Frontdoor und Seiten mit Zonen
- [x] T016 [US5] `host/systemd/pocket-server.service`: `PDC_SITES_FILE`

## Phase 4: CI und Integration

- [x] T017 `host/tests/frontdoor_integration.sh`: nginx + pocket-server (echo) + Test-Dienst; Login, statische Seite, Dienst, SSE der Web-UI über die Frontdoor, Abmelden für alle, öffentliche Zone ohne `/internal`, `/health`, Geräte-API und `tailnet-only`, Dotfiles, Symlink
- [x] T018 `.github/workflows/host.yml`: nginx installieren, pytest `host/tests`, `test-pocket-site.sh`, Integration; `server.yml` Pfade

## Phase 5: Doku (Verfassung VII)

- [x] T019 `specs/008-zugang-von-aussen/spec.md` und `contracts/http.md`: Nachtrag „Frontdoor (Spec 011)“
- [x] T020 arc42 Kapitel 3, 5, 6 (Szenario „Seite über die Frontdoor“), 7, 8, 9 (ADR 32), 11, 12, 13
- [x] T021 `docs/poc-setup.md`, `docs/bootstrap.md` (Befehle, Seite anmelden, Vite `base`), `docs/rollen.md` (Abschnitt „Webseiten von Rollen“), `host/templates/concierge/CLAUDE.md`, `host/templates/role/CLAUDE.md`, `CLAUDE.md` (Server-Abschnitt)
- [x] T022 `docs/devlog/2026-11-29.md` (neu, Front Matter), `docs/devlog/README.md`, `docs/backlog/README.md`
- [x] T023 Prüfen: grep nach persönlichen Daten, shellcheck, alle Tests, Status der Spec auf „Umgesetzt“

## Abhängigkeiten

Phase 1 vor Phase 4; T007 vor T008–T011; T009 vor T010 und T013; Phase 5 im Umsetzungs-Commit.
