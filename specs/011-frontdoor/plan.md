# Implementation Plan: Frontdoor für mehrere Webseiten mit gemeinsamem Login

**Branch**: `main` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/011-frontdoor/spec.md`

## Summary

Vor pocket-server kommt eine eigene **nginx-Instanz** `pocket-frontdoor` (Ubuntu-Paket, eigener Dienst als Pocket-Benutzer, eigene Konfiguration unter `/etc/pocket-concierge/frontdoor/`). Sie lauscht an 127.0.0.1 auf zwei Ports: **8080** für das Tailnet (Ziel von `tailscale serve` 443) und **8081** für das Internet (Ziel von Funnel 8443). Jeder Listener hat eine feste Zone und spricht mit dem passenden Socket von pocket-server (8000 bzw. 8001), sodass die Zone wie in Spec 008 am Listener hängt.

Vor jeder Seite prüft nginx per **`auth_request`** die Sitzung bei pocket-server (`GET /auth/check`): 204 weiter, 401 → Navigation zu `/login?next=…` bzw. 401, 403 bleibt 403. Login, Sitzung, Bremse und CSRF bleiben in `webauth.py`; das Cookie hat schon `Path=/` und gilt damit für alle Seiten einer Zone (Single Sign-on). pocket-server bedient `/` (Startseite mit der Liste der Seiten), `/login`, `/auth/*` und die Web-UI unter `/concierge/` (API `/concierge/api/*`, Grafiken `/concierge/gfx/*`); alte Pfade leiten mit 308 weiter. Die Geräte-API bleibt an der Wurzel, nur im Tailnet.

Weitere Seiten beschreibt je eine Datei `/etc/pocket-concierge/sites.d/<name>.conf` (statisches Verzeichnis oder lokaler Dienst). Ein Generator `host/lib/frontdoor.py` prüft sie streng und erzeugt `nginx.conf` und `sites.json`; `host/lib/frontdoor.sh` wendet das an (`nginx -t`, atomar übernehmen, Reload, sonst alte Konfiguration behalten). `pocket-site` (add/list/remove/check, nur root) und `setup-host.sh` nutzen das. `tailscale serve` und Funnel zeigen auf die Frontdoor; läuft sie nicht, wie bisher direkt auf pocket-server.

## Technical Context

**Language/Version**: Python 3.11+ (Server, Generator mit Standardbibliothek), JavaScript ES2020 ohne Build, Bash 5, nginx 1.24 (Ubuntu noble)

**Primary Dependencies**: FastAPI, uvicorn, argon2-cffi (unverändert); neu auf dem Host: Paket `nginx` mit `auth_request`

**Storage**: Dateien: `sites.d/*.conf` (Eingabe), `frontdoor/nginx.conf` und `frontdoor/sites.json` (erzeugt); Sitzungen in SQLite wie Spec 008

**Testing**: pytest (`server/tests/test_frontdoor.py`, `host/tests/test_frontdoor_generator.py`), Shell-Test `host/tests/test-pocket-site.sh` mit Attrappen, in CI `nginx -t` und ein Integrationsdurchlauf `host/tests/frontdoor_integration.sh`

**Target Platform**: Ubuntu-Server mit systemd und Tailscale

**Project Type**: Web-Anwendung plus Host-Werkzeuge

**Performance Goals**: Prüfstelle unter 5 ms je Anfrage (ein SQLite-Lookup); statische Dateien direkt durch nginx

**Constraints**: alles nur an 127.0.0.1; Frontdoor ohne root und nur lesend; keine Rollennamen im Repo

**Scale/Scope**: ein Nutzer, eine Handvoll Seiten

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Seiten, Pfade und Ziele nur auf dem Host (`sites.d`); Beispiele mit Platzhaltern (`app`, `/home/<benutzer>/…`). Nur der Rollenname `concierge`. ✅ |
| II. Dünner Client | Playdate unverändert; Geräte-API an der Wurzel. ✅ |
| III. Robust und asynchron | Ingest und Queue unverändert; Frontdoor-Fehler fallen auf den direkten Weg zurück. ✅ |
| IV. Host idempotent | Paket nur wenn fehlend, Konfiguration erzeugt und nur bei Änderung neu geladen, `nginx -t` vor dem Übernehmen, alte Konfiguration bleibt bei Fehler; shellcheck. ✅ |
| V. Testbar | Generator ohne Host testbar; `pocket-site` mit Attrappen; nginx in CI echt geprüft. ✅ |
| VI. Sparsam und sicher | Neue Abhängigkeit nginx aus dem Hauptarchiv (Sicherheitsupdates); läuft ohne root, `ProtectSystem=strict`; fail-closed per `auth_request`; Cookies nicht an Dienste. ✅ |
| VII. arc42 aktuell | Kapitel 3, 5, 6, 7, 8, 9, 11, 12, 13 im Umsetzungs-Commit. ✅ |

Neue Abhängigkeit (nginx) ist vom Auftrag ausdrücklich vorgesehen; Begründung research.md 1.

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 3 Kontext | Webseiten von Rollen hinter der Frontdoor; Browser sieht nur die Frontdoor |
| 5 Bausteine | `pocket-frontdoor` (nginx), `frontdoor.py`/`frontdoor.sh`, `pocket-site`, Prüfstelle und Startseite in pocket-server, neue Pfade der Web-UI |
| 6 Laufzeit | Szenario „Seite über die Frontdoor“ (ohne Sitzung → Login → zurück → `auth_request` → Seite) |
| 7 Verteilung | Ports 8080/8081, Serve 443 → 8080, Funnel 8443 → 8081, pocket-server 8000/8001 dahinter |
| 8 Konzepte | Sicherheit: Single Sign-on, Zone am Listener, Zonen-Kopfzeile, Cookies nicht an Dienste, Kopfzeilen, Pfadregeln |
| 9 ADR | ADR 32 „Frontdoor mit gemeinsamem Login (nginx, auth_request)“ |
| 11 Risiken | gemeinsame Herkunft aller Seiten; Frontdoor liest im Home; Fehlkonfiguration; Rückfall |
| 12 Meilensteine | Meilenstein 2: Teilschritt Frontdoor |
| 13 Offene Fragen | Subdomains je Seite; Rechte je Seite |

## Project Structure

### Documentation (this feature)

```text
specs/011-frontdoor/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/http.md          # Pfade, Zonen, Prüfstelle
├── contracts/pocket-site.md   # Befehl und Dateiformat
└── checklists/requirements.md
```

### Source Code (repository root)

```text
server/
├── main.py                # Pfade /concierge/, /auth/*, /, /login; /auth/check; Weiterleitungen; X-PDC-Zone
├── web/index.html, app.js, render.js   # relative Pfade, /auth/session, /login
├── web/login.html, login.js            # /auth/login, next
├── web/home.js                         # neu: Abmelden auf der Startseite
└── tests/test_frontdoor.py             # neu; übrige Tests auf neue Pfade
host/
├── lib/frontdoor.py       # neu: Generator (Seiten prüfen, nginx.conf, sites.json)
├── lib/frontdoor.sh       # neu: Einstellungen, anwenden mit nginx -t, Status
├── lib/funnel.sh          # Ziel-Port der Frontdoor, beide privaten Ports prüfen
├── bin/pocket-site        # neu
├── bin/pocket-status      # Frontdoor und Seiten
├── setup-host.sh          # nginx, Frontdoor, Serve/Funnel auf die Frontdoor
├── systemd/pocket-frontdoor.service   # neu
├── templates/concierge/CLAUDE.md, templates/role/CLAUDE.md   # Seite anmelden lassen
└── tests/test_frontdoor_generator.py, test-pocket-site.sh, frontdoor_integration.sh   # neu
.github/workflows/host.yml, server.yml
docs/arc42/*, docs/poc-setup.md, docs/bootstrap.md, docs/rollen.md, docs/devlog/2026-11-29.md
specs/008-zugang-von-aussen/spec.md, contracts/http.md   # Nachtrag
```

**Structure Decision**: Prüfung und Sitzung bleiben in pocket-server (eine Stelle für Login-Logik). Der Generator ist Python, weil Pfadauflösung und strenge Prüfung in Bash fehleranfällig wären; er liegt unter `host/lib/`, weil er zum Host gehört und ohne Server-Abhängigkeiten läuft.

## Ablauf

- **Seite ohne Sitzung**: Browser → Tailscale → Frontdoor 8081 → `auth_request` → pocket-server 8001 `/auth/check` → 401 → Frontdoor 302 `/login?next=/app/` → Login (`POST /auth/login`, Cookie `__Host-pdc-pub`, `Path=/`) → `location.replace("/app/")` → `auth_request` 204 → Datei aus dem Build-Ordner.
- **Web-UI**: `/concierge/` → `auth_request` → pocket-server liefert `index.html`; `app.js` ruft `api/…` relativ und `/auth/session`.
- **Abmelden**: `POST /auth/logout` löscht die Sitzung; jede weitere Prüfung ergibt 401, für alle Seiten.
- **Seite anmelden**: `sudo pocket-site add app --static /home/<benutzer>/…/dist` → Datei in `sites.d` → `frontdoor_apply` → `nginx -t` → Reload.

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
