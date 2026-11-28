# Tasks: Zugang von außen zur Web-UI

**Input**: `specs/008-zugang-von-aussen/` (plan.md, spec.md, research.md, data-model.md, contracts/http.md, contracts/pocket-web-password.md, quickstart.md)

**Tests**: ja, `server/tests/` (pytest), `host/tests/test-web-password.sh`, `host/tests/test-funnel.sh` (Verfassung V).

## Phase 1: Grundlagen

- [x] T001 `server/requirements.txt` um `argon2-cffi` ergänzen
- [x] T002 [P] `server/serve.py`: uvicorn mit Socket `PDC_HOST:PDC_PORT` und optional `PDC_PUBLIC_PORT`, `proxy_headers=False`, ohne Zugriffsprotokoll (research.md Punkt 1)
- [x] T003 `server/webauth.py`: Hash (argon2id, Prüfung nacheinander, fail-closed), Erzeugung, CLI `hash`/`generate`; Uhr über `now` (data-model.md Konfiguration.PDC_WEB_PASSWORD_HASH)

## Phase 2: Fundament – Eingänge und Zonen (blockiert alle Stories)

- [x] T004 `server/main.py`: Eingang bestimmen (Socket-Port, `Tailscale-Funnel-Request`, Identity-Kopfzeilen entfernen), Zonen nach contracts/http.md, 404 außerhalb der Web-UI-Zone im öffentlichen Eingang, Sicherheits-Kopfzeilen der Web-UI-Zone
- [x] T005 `server/main.py`: Handler in einen `APIRouter`, zweimal eingebunden (Geräte-API mit `X-Token`, `/web` mit Sitzung und CSRF); `/web/events` prüft die Sitzung alle 2 s
- [x] T006 `server/tests/conftest.py`: Hash mit schnellen Parametern, Clients je Eingang (`base_url`-Port), Login-Helfer

## Phase 3: User Story 1 – Vom Mac anmelden (P1)

- [x] T007 [US1] `server/webauth.py`: Sitzungen (data-model.md Sitzung: `id_hash`, `expires`, `entrance`, `pw_tag`, CSRF-Token), Startbereinigung (`PDC_WEB_SESSIONS_NOT_BEFORE`, Laufzeit kürzen)
- [x] T008 [US1] `server/main.py`: `POST /web/login`, `GET /web/session`, Cookie `__Host-pdc-*`, CSRF-Prüfung (Sec-Fetch-Site, Origin, `X-PDC-CSRF`), HTTPS-Prüfung im Tailnet
- [x] T009 [P] [US1] `server/web/login.html`, `server/web/login.js`: Anmeldeseite im Stil der UI, Hinweise „HTTPS nötig“, „Zugang nicht eingerichtet“, „Zu viele Versuche“
- [x] T010 [US1] `server/web/app.js`, `server/web/index.html`: Sitzung statt Token (`/web/*`, `X-PDC-CSRF`), alten Token löschen, bei 401 Entwurf in `sessionStorage` sichern und zur Anmeldeseite
- [x] T011 [US1] Tests `server/tests/test_webauth.py`: Login ok/falsch, Cookie-Attribute, neue Kennung je Login, abgelaufene Sitzung, Web-UI-Endpunkte mit Sitzung, Anmeldeseite ohne Sitzung, fehlender Hash (fail-closed), CSRF abgelehnt

## Phase 4: User Story 2 – Nur die Web-UI ist öffentlich (P1)

- [x] T012 [US2] Tests `server/tests/test_webauth.py`: öffentlicher Eingang erreicht weder Geräte-API noch `/health` noch `/internal/*` (mit und ohne Sitzung, Token, Kopfzeilen); gefälschte `Tailscale-User-Login` wirkungslos; `Tailscale-Funnel-Request` auf dem privaten Port wirkt wie öffentlich; Geräte-API im Tailnet unverändert
- [x] T013 [US2] `server/tests/test_access.py` an Spec 008 anpassen (Web-UI braucht Sitzung)

## Phase 5: User Story 3 – Bremse (P1)

- [x] T014 [US3] `server/webauth.py`: Fehlversuche, Sperren (data-model.md Quelle und Sperre: `level`, `until`), Gesamtbremse, Quelle aus `X-Forwarded-For` (IPv6 /64, Rückfall `pub:unbekannt`), Protokoll ohne Geheimnisse, Aufheben über `PDC_WEB_UNLOCK_AT`
- [x] T015 [US3] Tests: 5 Fehlversuche → Sperre, Verdopplung bis 24 h, andere Quelle unberührt, Gesamtbremse nur öffentlich und nur bis Minutenende, Sitzungen und Tailnet unberührt, Protokoll ohne Passwort, Sperren überstehen Neustart, Aufheben

## Phase 6: User Story 4 – Passwort und Sitzungen auf dem Server (P2)

- [x] T016 [US4] `host/bin/pocket-web-password` nach contracts/pocket-web-password.md
- [x] T017 [US4] Tests: Widerruf über `PDC_WEB_SESSIONS_NOT_BEFORE`, neues Passwort macht Sitzungen ungültig, `/web/events` endet nach Abmelden (`server/tests/test_webauth.py`); `host/tests/test-web-password.sh` mit Attrappen (Hash statt Klartext, Länge, ohne root, Zeilen ersetzt, Neustart)

## Phase 7: User Story 5 – Abmelden (P2)

- [x] T018 [US5] `POST /web/logout` in `server/main.py`, Knopf „Abmelden“ in `server/web/index.html`/`app.js` (Karten-Cache löschen)
- [x] T019 [US5] Tests: Abmelden, altes Cookie abgelehnt, zweite Sitzung bleibt

## Phase 8: User Story 6 – Tailnet (P2)

- [x] T020 [US6] Tests: Tailnet mit Allowlist und Sitzung ok, ohne Sitzung Anmeldeseite, fremder Login mit Sitzung 403, öffentliche Sitzung gilt nicht im Tailnet, Bremse je Login getrennt

## Phase 9: User Story 7 – Funnel einrichten und Status (P3)

- [x] T021 [P] [US7] `host/lib/funnel.sh`: jq-Prüfungen (gefährlicher Funnel auf den privaten Port, eingerichteter öffentlicher Eingang, Fähigkeit `funnel`/`https`, öffentliche Adresse)
- [x] T022 [US7] `host/setup-host.sh`: Schalter und Ports, Unit-Platzhalter `@PUBLIC_PORT@`, angepasste Schutzprüfung, Funnel einrichten/entfernen, robuste `$(…)`; `host/systemd/pocket-server.service` mit `serve.py`
- [x] T023 [US7] `host/bin/pocket-status`: Funnel an/aus mit Adresse, Passwort, Sitzungen, Sperren, Gesamtbremse; `/health` um `web` ergänzen
- [x] T024 [US7] `host/tests/test-funnel.sh` mit Beispiel-JSON; `.github/workflows/host.yml` (neue Tests, `host/lib`, argon2-cffi)

## Phase 10: Feinschliff

- [x] T025 Doku: arc42 Kapitel 3, 5, 6, 7, 8, 9 (ADR 29), 11, 12, 13; `docs/poc-setup.md`, `docs/bootstrap.md`, `server/.env.example`, `CLAUDE.md` (Server), `README.md` falls betroffen
- [x] T026 Devlog `docs/devlog/2026-11-28.md`, `docs/backlog/README.md`, Spec-Status; grep auf persönliche Daten; shellcheck, pytest, `node --check`

## Abhängigkeiten

T001–T003 vor allem. T004–T006 vor allen Stories. T007 vor T008. T014 nach T008. T016 nach T003. T021 vor T022–T024. T025–T026 zuletzt.

## Parallel

T002, T009, T021 berühren eigene Dateien.

## Strategie

MVP ist US1 + US2 + US3 (öffentlicher Login mit Zonentrennung und Bremse), danach Befehl und Abmelden (US4, US5), Tailnet-Tests (US6), Host-Einrichtung (US7).
