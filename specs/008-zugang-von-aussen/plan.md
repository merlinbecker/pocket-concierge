# Implementation Plan: Zugang von außen zur Web-UI

**Branch**: `main` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/008-zugang-von-aussen/spec.md`

## Summary

Der Server-Prozess lauscht künftig auf **zwei Sockets an 127.0.0.1**: dem bisherigen privaten Port (Standard 8000, dahinter `tailscale serve` auf 443 im Tailnet) und einem **eigenen öffentlichen Port** (Standard 8001, dahinter `tailscale funnel` auf 8443). Welcher Eingang eine Anfrage gebracht hat, erkennt der Server am lokalen Port des Sockets (`scope["server"]`), den kein Client setzen kann; die Kopfzeile `Tailscale-Funnel-Request` ist nur eine zweite Kennzeichnung, die im Zweifel ebenfalls „öffentlich“ bedeutet. Über den öffentlichen Eingang gibt es nur die Web-UI-Zone (statische Seiten und `/web/*`), alles andere ist 404, Identity-Kopfzeilen werden dort entfernt.

Die Web-UI meldet sich künftig mit einem **Passwort** an (argon2id-Hash `PDC_WEB_PASSWORD_HASH` in `server.env`) statt mit dem Geräte-Token. Nach dem Login gibt es eine serverseitige **Sitzung** (SQLite, nur der SHA-256 des Geheimnisses gespeichert, 30 Tage fest), ein Cookie `__Host-…` mit HttpOnly, Secure und SameSite=Strict je Eingang, einen **CSRF-Schutz** (Sec-Fetch-Site, Origin, Pflicht-Kopfzeile mit aus der Sitzung abgeleitetem Token) und eine **Bremse** (5 Fehlversuche je Quelle und Minute, wachsende Sperre 1 min bis 24 h, Gesamtbremse 30 je Minute für den öffentlichen Eingang). Die Web-UI ruft ihre Endpunkte unter `/web/…` auf; die Geräte-API (`/rec`, `/task-text`, `/interaction`, `/inbox`, `/events`, `/assets`) bleibt unverändert mit `X-Token` und nur im Tailnet.

Auf dem Host kommen `host/bin/pocket-web-password` (Passwort erzeugen oder setzen, alle Sitzungen beenden, Sperren aufheben, Status), ein Launcher `server/serve.py` für die zwei Sockets, der Schalter `POCKET_CONCIERGE_SERVER_FUNNEL=1` in `pocket-concierge.env` und die Funnel-Einrichtung in `setup-host.sh` hinzu. Die Funnel-Schutzprüfung aus Spec 007 bleibt für den privaten Port bestehen.

## Technical Context

**Language/Version**: Python 3.11+ (Server), JavaScript ES2020 ohne Build (Web-UI), Bash 5 (Host)

**Primary Dependencies**: FastAPI, uvicorn, httpx; neu **argon2-cffi** (argon2id); Host: systemd, tailscale, jq

**Storage**: SQLite unter `PDC_DATA` (neue Tabellen `web_sessions`, `web_failures`, `web_locks`); `server.env` für Hash, Laufzeit und Widerrufs-Zeitpunkte

**Testing**: pytest mit FastAPI-TestClient (Eingang über `base_url`-Port, Quelle über `X-Forwarded-For`, simulierte Uhr über `main.WEB.now`); Shell-Test `host/tests/test-web-password.sh` mit Attrappen für `systemctl` und `curl`; `host/tests/test-funnel.sh` für die jq-Prüfungen der Funnel-Konfiguration; CI `server.yml` und `host.yml`

**Target Platform**: Ubuntu-Server mit systemd und Tailscale (Funnel); aktuelle Browser auf Mac und Handy

**Project Type**: Web-Anwendung (Server + statische UI) plus Host-Werkzeuge

**Performance Goals**: Login unter 1 s (argon2id mit Standardparametern von argon2-cffi: t=3, m=64 MiB, p=4); Prüfungen nacheinander, damit parallele Versuche den Speicher nicht vervielfachen

**Constraints**: Server weiter nur an 127.0.0.1; kein Klartext-Passwort in Dateien, Argumenten, Umgebung oder Protokoll; keine Fremdbibliotheken im Browser; Funnel nur auf ausdrücklichen Wunsch

**Scale/Scope**: ein Nutzer, wenige Sitzungen; ein öffentlicher Eingang

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Hash, Sitzungen, Adressen nur auf dem Host (`server.env`, SQLite). Öffentliche Adresse gibt nur `pocket-status` lokal aus. Beispiele mit Platzhaltern. ✅ |
| II. Dünner Client | Die UI zeigt nur Login und Abmelden; Prüfung, Sperren und Sitzungen liegen auf dem Server. ✅ |
| III. Robust und asynchron | Ingest, Queue und Karten unverändert; die Web-UI nutzt dieselben Handler unter `/web/…`. Eine abgelaufene Sitzung verliert keine Texteingabe (Entwurf in `sessionStorage`). ✅ |
| IV. Host idempotent | Funnel nur, wenn eingeschaltet, Voraussetzungen erfüllt und Hash gesetzt; ein zweiter Lauf erkennt den bestehenden Eintrag und ändert nichts. `pocket-web-password` ändert nur seine Zeilen in `server.env`. shellcheck in CI. ✅ |
| V. Testbar | Eingang, Quelle und Uhr in Tests steuerbar; Attrappen für `tailscale`, `systemctl`, `curl`; der Passwort-Befehl lässt sich mit einer Kopie von `server.env` testen. ✅ |
| VI. Sparsam und sicher | Öffentlich nur die Web-UI, fail-closed ohne Hash, Bremse gegen Durchprobieren und gegen Last (nacheinander prüfen). Keine neuen Drittanbieter außer Tailscale Funnel. ✅ |
| VII. arc42 aktuell | Kapitel 3, 5, 6, 7, 8, 9, 11, 12, 13 im Umsetzungs-Commit. ✅ |

Ergebnis nach dem Entwurf: keine Verstöße. Die Abweichungen von Spec 007 (Funnel erlaubt, Login statt Geräte-Token in der Web-UI) stehen in der Spec und in research.md Punkt 1 und 6; ADR 28 wird durch die neue ADR 29 präzisiert.

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 3 Kontext | Tailscale Funnel als öffentlicher Eingang; Browser ohne Tailscale |
| 5 Bausteine | Server: Eingänge (privat/öffentlich), Zonen (Web-UI, Geräte-API, Intern), `webauth.py` (Login, Sitzungen, Bremse), `serve.py`; Host: `pocket-web-password` |
| 6 Laufzeit | Neues Szenario I „Login über Funnel mit Sperre und Gesamtbremse“; Szenario H mit Sitzung statt Geräte-Token |
| 7 Verteilung | Zwei lokale Sockets (8000 privat, 8001 öffentlich), Serve 443 und Funnel 8443 |
| 8 Konzepte | Sicherheit: drei Zonen, Eingang am Socket, Passwort-Hash, Sitzung, CSRF, Bremse, fail-closed, Identity-Kopfzeilen |
| 9 ADR | 29 „Passwort-Login und Funnel nur für die Web-UI; OAuth und Passkey später“ (präzisiert 28) |
| 11 Risiken | Öffentliche Adresse, Name in CT-Logs, Durchprobieren, Sperre im geteilten Netz, nicht dokumentiertes Header-Verhalten |
| 12 Meilensteine | Meilenstein 2: Teilschritt „Zugang von außen“ |
| 13 Offene Fragen | Passkey als nächster Schritt; Absenderadresse bei Funnel (beantwortet, research.md Punkt 4) |

## Project Structure

### Documentation (this feature)

```text
specs/008-zugang-von-aussen/
├── spec.md
├── plan.md                     # dieser Plan
├── research.md                 # Entscheidungen und Annahmen
├── data-model.md               # Sitzung, Fehlversuch, Sperre, Konfiguration
├── quickstart.md               # Ausprobieren und Testen
├── contracts/
│   ├── http.md                 # Eingänge, Zonen, Endpunkte /web/*
│   └── pocket-web-password.md  # Befehlsschnittstelle
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
server/
├── main.py                 # Eingänge und Zonen in AccessMiddleware, Router doppelt (Geräte-API / /web), Login-Endpunkte
├── webauth.py              # neu: Hash, Sitzungen, CSRF-Token, Bremse; CLI „hash“ für pocket-web-password
├── serve.py                # neu: uvicorn mit privatem und optional öffentlichem Socket
├── requirements.txt        # + argon2-cffi
├── .env.example            # neue Variablen
├── web/
│   ├── login.html, login.js  # neu: Anmeldeseite
│   ├── index.html, app.js    # Sitzung statt Token, Abmelden, CSRF-Kopfzeile, Entwurf sichern
│   └── style.css
└── tests/
    ├── conftest.py         # Eingänge, Hash, Login-Helfer
    ├── test_access.py      # angepasst
    └── test_webauth.py     # neu
host/
├── bin/pocket-web-password # neu
├── bin/pocket-status       # Funnel, Passwort, Sitzungen, Sperren
├── setup-host.sh           # Funnel-Schalter, Einrichtung, angepasste Schutzprüfung
├── systemd/pocket-server.service  # serve.py, PDC_PUBLIC_PORT
└── tests/test-web-password.sh, test-funnel.sh   # neu
.github/workflows/host.yml  # neue Tests
```

**Structure Decision**: Die Logik für Login, Sitzungen und Bremse liegt in `server/webauth.py`, damit sie ohne App testbar ist und `pocket-web-password` denselben Hash-Code nutzt (`python webauth.py hash`, Passwort über stdin). Die Endpunkte bleiben in `main.py`; ein `APIRouter` wird zweimal eingebunden (Geräte-API mit `X-Token`, `/web` mit Sitzung und CSRF), damit es keine doppelten Handler gibt.

## Ablauf

- **Erster Besuch über Funnel**: Browser → `https://<knoten>.<tailnet>.ts.net:8443/` → Funnel-Relay → `tailscaled` (TLS endet hier, setzt `X-Forwarded-For`, `Tailscale-Funnel-Request`) → `127.0.0.1:8001` → Middleware: Eingang öffentlich → ohne Sitzung liefert `/` die Anmeldeseite.
- **Login**: `login.js` → `POST /web/login` (`X-PDC-CSRF: login`, JSON mit Passwort) → Sperre/Gesamtbremse prüfen → argon2id prüfen (nacheinander) → Sitzung anlegen → `Set-Cookie: __Host-pdc-pub=…; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=…` → Seite lädt `/` neu → Web-UI.
- **Nutzung**: `app.js` holt `GET /web/session` (CSRF-Token, Ablauf), dann `/web/events`, `/web/task-text` usw. mit Cookie und `X-PDC-CSRF`. Bei 401 sichert die UI die Texteingabe und zeigt die Anmeldeseite.
- **Tailnet**: wie oben über `127.0.0.1:8000` mit `Tailscale-User-Login` aus der Allowlist und eigenem Cookie `__Host-pdc-ts`.
- **Widerruf**: `pocket-web-password --logout-all` schreibt `PDC_WEB_SESSIONS_NOT_BEFORE=<jetzt>` in `server.env` und startet `pocket-server` neu; alle älteren Sitzungen sind ungültig, offene Push-Verbindungen enden mit dem Neustart.

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
