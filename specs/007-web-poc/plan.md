# Implementation Plan: Web-UI als erster Geräte-POC

**Branch**: `main` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-web-poc/spec.md`

## Summary

Der bestehende FastAPI-Server (`server/main.py`) wird zum Gateway des POC: Er liefert eine statische Web-UI aus (`server/web/`), bekommt den Transkriptions-Provider `voxtral`, den Agent-Modus `concierge` (Auftrag per `pocket-inbox`, Antwort per `pocket-card` an `POST /internal/cards`), einen Push-Kanal `GET /events` (Server-Sent Events, fortsetzbar über den since-Cursor) und eine strengere Kartenprüfung für das Kartenprofil 400×240. Die Web-UI rendert Karten auf einem 400×240-Canvas in echtem 1 Bit und nimmt Sprache per MediaRecorder auf, wandelt sie im Browser in 16-kHz-PCM und lädt sie über den bestehenden Chunk-Upload hoch. Eine Zugangs-Middleware lässt nur Tailscale-Konten aus `PDC_ALLOWED_LOGINS` durch (Header `Tailscale-User-Login` von `tailscale serve`), fail-closed bei leerer Allowlist. Auf dem Host richtet `setup-host.sh` den Dienst `pocket-server`, die Python-Umgebung, die Konfiguration und `tailscale serve` ein.

## Technical Context

**Language/Version**: Python 3.11+ (Server), JavaScript ES2020 ohne Build (Web-UI), Bash 5 (Host)

**Primary Dependencies**: FastAPI, uvicorn, httpx (Voxtral-Aufruf); optional faster-whisper (`requirements-whisper.txt`); Tests mit pytest (`requirements-dev.txt`); Host: systemd, tailscale, curl, jq, python3-venv

**Storage**: SQLite unter `PDC_DATA` (Tabellen `jobs`, `cards`, `state`), Aufnahmen als Chunk-Dateien; Browser: `localStorage` für Token und Karten-Cache

**Testing**: `server/tests/` mit pytest und FastAPI-TestClient; Attrappen: `httpx.MockTransport` für Mistral, Shell-Attrappe für `pocket-inbox`, `pocket-card`-Aufruf über den TestClient; `host/tests/test-pocket-card.sh` mit curl-Attrappe; CI `server.yml` (pytest, `node --check`), `host.yml` (shellcheck, Tests)

**Target Platform**: Ubuntu-Server mit systemd und Tailscale; aktuelle Desktop- und Mobil-Browser

**Project Type**: Web-Anwendung (Server + statische UI) plus Host-Werkzeuge

**Performance Goals**: Karte in der UI ≤ 2 s nach `pocket-card`; Push-Abfrage der Datenbank alle 0,5 s

**Constraints**: Server nur an 127.0.0.1; Key und Tokens nur in Umgebung bzw. `/etc/pocket-concierge/`; Audio nur bei `PDC_STT=voxtral` zu Mistral; keine externen JS-Bibliotheken

**Scale/Scope**: ein Nutzer, ein bis drei offene Browser

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Allowlist nur in `server.env` auf dem Host. Keine Hostnamen, Keys oder Tokens im Repo; Tokens erzeugt `setup-host.sh` auf dem Host; einziger Rollenname `concierge`. ✅ |
| II. Dünner Client | Die UI rendert nur die DSL und schickt Eingaben; Thema, Inhalt und Vorlagen kommen vom Concierge. Einzige Logik im Client: Umwandeln der Aufnahme in PCM (Gerätefähigkeit, wie das Downsampling auf dem Playdate). ✅ |
| III. Robust und asynchron | Chunk-Upload wiederverwendet; Concierge-Antwort entkoppelt über Inbox und Karten-Endpunkt; jede Sendung validiert, Fallback Textkarte. ✅ |
| IV. Host idempotent | Units neu geschrieben, Tokens und `server.env` nur einmal erzeugt, Pakete nur bei geänderter Anforderungsdatei; shellcheck in CI. ✅ |
| V. Testbar | Attrappen für Mistral, `pocket-inbox`, curl; `PDC_AGENT=echo`; Worker in Tests abschaltbar (`PDC_WORKER=0`). ✅ |
| VI. Sparsam und sicher | Audio zu Mistral nur mit `PDC_STT=voxtral`; Host-Standard `none`. Der Concierge wird über den bestehenden Watcher geweckt und respektiert die Quota-Pause. ✅ |
| VII. arc42 aktuell | Kapitel 5, 6, 7, 8, 9, 11, 12, 13 im Umsetzungs-Commit. ✅ |

Ergebnis nach dem Entwurf: keine Verstöße. Zugang in drei Schichten (127.0.0.1 + `tailscale serve` ohne Funnel, Allowlist auf `Tailscale-User-Login`, Geräte-Token), siehe research.md Punkt 10. Die Prüfung der Weiterleitungs-Kopfzeilen am Karten-Endpunkt ist eine zusätzliche Absicherung, weil `tailscale serve` Anfragen aus dem Tailnet ebenfalls von 127.0.0.1 an den Server weitergibt (research.md, Punkt 4).

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 5 Bausteine | POC-Server: Web-UI, Push, Concierge-Bridge, Karten-Endpunkt, Voxtral-Provider; Host: `pocket-card` |
| 6 Laufzeit | Neues Szenario H „Web-POC: Sprache → Voxtral → Concierge → Karte“ |
| 7 Verteilung | POC auf dem Host: `pocket-server` an 127.0.0.1, `tailscale serve` davor |
| 8 Konzepte | Kartenprofil 400×240 als erster Adapter; Sicherheit: Zugang in drei Schichten, Karten-Token, Key nur in `server.env` |
| 9 ADR | 25 Concierge statt eigenem `claude -p`; 26 Voxtral über Mistral-API, Browser liefert PCM; 27 SSE mit since-Cursor; 28 Zugang über `tailscale serve` mit Login-Allowlist statt OAuth |
| 11 Risiken | Wartezeit durch Watcher und Quota; Prompt-Injection über Transkripte; HTTPS im Tailnet |
| 12 Meilensteine | Meilenstein 2: umgesetzte Punkte abhaken |
| 13 Offene Fragen | Concierge erzeugt Geräte-Ausgaben vorerst selbst (beantwortet für den POC) |

## Project Structure

### Documentation (this feature)

```text
specs/007-web-poc/
├── spec.md
├── plan.md               # dieser Plan
├── research.md           # Entscheidungen
├── data-model.md         # Jobs, Karten, DSL-Ergänzungen, Konfiguration
├── quickstart.md         # Ausprobieren und Testen
├── contracts/
│   ├── http.md           # Server-Endpunkte
│   └── pocket-card.md    # Befehlsschnittstelle
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
server/
├── main.py                  # Endpunkte, Worker, Agent-Modi, Push
├── cards.py                 # neu: Prüfung und Fallback (Adapter „Kartenprofil 400×240“)
├── stt.py                   # neu: Transkriptions-Provider inkl. voxtral
├── requirements.txt         # fastapi, uvicorn, httpx
├── requirements-whisper.txt # neu: faster-whisper (optional)
├── requirements-dev.txt     # neu: pytest
├── .env.example
├── web/                     # neu: index.html, app.js, render.js, style.css
└── tests/                   # neu: pytest
host/
├── bin/pocket-card          # neu
├── systemd/pocket-server.service   # neu
├── setup-host.sh            # venv, Konfiguration, Unit, tailscale serve
├── templates/concierge/CLAUDE.md   # Abschnitt „Karten für Geräte“
└── tests/test-pocket-card.sh       # neu
.github/workflows/server.yml # neu
```

**Structure Decision**: Die UI liegt unter `server/web/`, weil der Server sie ausliefert und beide zusammen versioniert werden. Prüfung und Transkription wandern in eigene Module, damit sie ohne laufenden Server testbar sind; `main.py` bleibt der Einstieg (`uvicorn main:app`).

## Ablauf

- **Text**: UI → `POST /task-text` → Job `queued` → Worker → Modus `concierge`: `pocket-inbox --to concierge --from web -` mit Auftragstext → Job `waiting`, Statuskarte „An Concierge übergeben“.
- **Sprache**: UI nimmt auf, dekodiert, rechnet auf 16 kHz mono 16 Bit → `PUT /rec/{id}/chunk/{n}` (32 KB) → `POST /rec/{id}/done` mit `{"rate":16000,"chunks":n,"format":"s16le"}` → WAV → Provider → Karte „Verstanden“ → Job wie bei Text.
- **Antwort**: Concierge → `pocket-card --job <id>` → `POST /internal/cards?job=<id>` (Karten-Token) → Prüfung → Karten in `cards`, Job `done` → `GET /events` liefert sie an alle offenen UIs.
- **Interaktion**: UI → `POST /interaction` mit `id`, `card`, `item`, `action`, `value` → Job mit Kartenbezug → wie Text.

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
