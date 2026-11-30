# Implementation Plan: Eingangs-Queue mit Triage und Ausgang

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md) mit Klärung vom 2026-11-30; [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md). Aufgaben: [tasks.md](tasks.md).

## Summary

Ein neuer Dienst `pocket-eingang` (Paket `eingang/pocket_eingang/`) hält Eingangs-Queue und Ausgang in einer eigenen SQLite. pocket-server legt Geräte-Eingaben im Modus `queue` über einen Unix-Socket dort ab und quittiert sofort; er transkribiert Sprache wie bisher und meldet das Transkript nach. Ein Hintergrund-Takt im Dienst triagiert (Haiku über `claude -p`, geprüftes JSON, Rückfall ohne Modell), schickt die Triage-Karte per `pocket-card`, benachrichtigt den Concierge per `pocket-inbox` und räumt nach 90 Tagen auf. Der Concierge steuert über `pocket-queue` (Batches nach Thema, nur mit Quota), Rollen schreiben mit `pocket-ausgang`. Die Seite `/eingang/` (Frontdoor, Zone `public`) zeigt alles und erlaubt Eingriffe. Umgeleitet wird erst mit `sudo pocket-eingang-mode queue`.

## Technical Context

**Language/Version**: Python 3.11+ (Dienst, CLI nur Standardbibliothek), JavaScript ohne Build und Bibliotheken (UI), Bash (Host)

**Primary Dependencies**: vorhanden: FastAPI, uvicorn (Venv von pocket-server). Keine neuen.

**Storage**: SQLite (WAL) `~/.local/share/pocket-concierge/eingang/eingang.db`; Triage-Verbrauch `~/.local/state/pocket-concierge/eingang-triage.jsonl` (für `pocket-quota`)

**Testing**: pytest `eingang/tests/` (Attrappen für `claude`, `pocket-card`, `pocket-inbox`, `pocket-quota`, Peer-Identität, Uhr), `server/tests/test_eingang_weiche.py` (Weiche mit Attrappe der Queue), `host/tests/test-eingang.sh` (Unit, Schalter, Wrapper), Frontdoor-Generator in `host/tests`, shellcheck

**Target Platform**: Linux-Server der Instanz (systemd)

**Project Type**: Dienst mit Web-UI neben pocket-server, Broker und Kartenverteiler

**Performance Goals**: Quittung ≤ 1 s (Ablegen < 50 ms im Dienst); Triage-Karte im Mittel ≤ 15 s; Übersicht < 200 ms bei 1000 Einträgen

**Constraints**: kein Wechsel des Alltags ohne Schalter; Rohwerte von Geheimnissen nie gespeichert; Daten nur auf dem Server; Diagramme A4 hochkant

**Scale/Scope**: 1 Person, ≤ 100 Eingaben am Tag, ≤ 10 000 Einträge in 90 Tagen

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Nur Platzhalter; Rollen aus `POCKET_CONCIERGE_ROLES`; „Meldungsdatei“ generisch, Import statt Pfad. ✅ |
| II. Dünner Client | Quittung und Triage als Karte (DSL v1), keine Client-Änderung. ✅ |
| III. Robust und asynchron | Ablegen vor jedem Modell, idempotent, Triage-Ausgabe geprüft mit Rückfall, Rückfall auf den heutigen Weg, wenn die Queue fehlt. ✅ |
| IV. Host idempotent | Unit, Sockets, Seite, Schalter-Datei bleibt; `pocket-update` stellt nichts um; shellcheck. ✅ |
| V. Testbar | alle Außenaufrufe als Kommandos aus der Umgebung, Attrappen in Tests. ✅ |
| VI. Sparsam und sicher | Triage nur mit Quota, Haiku, getrennt gezählt; keine Benachrichtigung bei Pause; Geheimnisse maskiert; Steuern nur mit Identität. ✅ |
| VII. arc42 aktuell | Kapitel 5, 6, 7, 8, 9, 11, 12, 13 in Phase 5. ✅ |
| VIII. Diagramme | nur PlantUML im Markdown, mit `pumldoc.py check` geprüft. ✅ |

## Architektur

### Container

Das Bild zeigt, warum die Queue zwischen Geräten und Concierge steht: Ablegen hängt an keinem Modell, die Triage ist klein und getrennt gezählt, und der Concierge holt sich Arbeit nur, wenn Quota da ist.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(nutzer, "Nutzer")
System_Boundary(srv, "Server der Instanz") {
  Container(ps, "pocket-server", "FastAPI", "Ingest, Transkription, Karten")
  Container(eq, "Eingangs-Queue", "pocket-eingang", "Ablage, Triage, Ordnung, Ausgang")
  ContainerDb(db, "eingang.db", "SQLite", "Einträge, Verlauf, Ausgang")
  Container(con, "Concierge", "Claude Code", "zieht Batches")
  Container(rollen, "Rollen", "Claude Code", "melden in den Ausgang")
  Container(fd, "Frontdoor", "nginx", "/eingang/")
}
System_Ext(haiku, "Claude (Haiku)", "Triage")
Rel_D(nutzer, ps, "Text, Sprache, Abhaken")
Rel_D(ps, eq, "ablegen", "rolle.sock")
Rel_R(eq, db, "")
Rel_D(eq, haiku, "einordnen", "claude -p")
Rel_U(eq, ps, "Karte", "pocket-card")
Rel_D(eq, con, "Hinweis", "pocket-inbox")
Rel_U(con, eq, "claim, done", "pocket-queue")
Rel_U(rollen, eq, "Meldung, Frage", "pocket-ausgang")
Rel_D(nutzer, fd, "/eingang/")
Rel_R(fd, eq, "UI", "web.sock")
@enduml
```

### Komponenten

| Komponente | Modul | Aufgabe |
| --- | --- | --- |
| Konfiguration | `config.py` | Umgebung `PQE_*`, Rollen, Befehle (`claude`, `pocket-card`, `pocket-inbox`, `pocket-quota`) |
| Identität | `peer.py` | SO_PEERCRED + cgroup (Kopie aus dem Kartenverteiler; Zusammenführen später) |
| Speicher | `store.py` | Schema, WAL, Lock, Migration über `meta.version` |
| Maskierung | `secrets_scan.py` | Token-Muster finden und ersetzen |
| Queue | `core.py` | Ablegen, Übergänge, Verlauf, Ordnung, Platz, Claim, Eingriffe, Zeitgrenze, Aufbewahrung, Übersicht |
| Triage | `triage.py` | Prompt, Aufruf, Prüfung, Rückfall, Regeln für Interaktionen, Verbrauch |
| Takt | `worker.py` | Triage, Karte, Benachrichtigung, Zeitgrenze, Aufräumen; Quota-Modus mit Zwischenspeicher |
| Ausgang | `ausgang.py` | Meldungen, Fragen, Status, Zeile für den Concierge, Import |
| HTTP | `app.py`, `serve.py` | Rollen-Socket (Rechte nach Identität), Web-Socket (Zone, CSRF) |
| CLI | `client.py` | `pocket-queue`, `pocket-ausgang` (Standardbibliothek, HTTP über Unix-Socket) |
| UI | `static/` | `/eingang/`: Themen, Einträge, Ziehen, Knöpfe, Quota, Ausgang |
| Weiche | `server/eingang_client.py`, `server/main.py` | `PDC_EINGANG_MODE`, `submit_input`, Transkript nachmelden, Wiederaufnahme, Rückfall |
| Host | `host/lib/eingang.sh`, `host/bin/pocket-eingang-mode`, Unit | Ein/Aus, Status, Schalter mit Probe, Frontdoor-Ort |

### Übergänge

Siehe [data-model.md](data-model.md). Kern: Ablegen schreibt in einer Transaktion Eintrag und Verlauf; jede Änderung prüft den erlaubten Übergang; `claim` setzt Batch und Zustand in einer Transaktion (`BEGIN IMMEDIATE`).

### Triage-Aufruf

```text
claude -p --model claude-haiku-5-5 --output-format json --tools "" --strict-mcp-config \
       --no-session-persistence --system-prompt <prompt> --json-schema <schema>   < eingabe.json
```

Arbeitsordner leer (`<state>/eingang-triage/`), Zeitgrenze 60 s, höchstens ein Aufruf zugleich. Gelesen wird `structured_output`, sonst `result` (JSON, auch in Code-Fences). Verbrauch aus `usage`, `total_cost_usd`, `modelUsage`. Einzelheiten: [research.md](research.md), [contracts/triage.md](contracts/triage.md).

## Phasen

1. **Kern** (`store`, `core`, `secrets_scan`, `triage`, `ausgang`, Tests)
2. **Dienst und CLI** (`app`, `serve`, `worker`, `client`, Tests; `pocket-quota` liest den Triage-Verbrauch)
3. **Weiche in pocket-server** (`eingang_client.py`, `submit_input`, Tests)
4. **UI und Host** (`static/`, Frontdoor `--eingang-socket`, Unit, `eingang.sh`, `pocket-eingang-mode`, `pocket-status`, CI)
5. **Doku** (Anleitung, arc42, ADR, Vorlage Concierge, `docs/rollen.md`, Devlog, Backlog, `CLAUDE.md`)

## Was `pocket-update` danach ändert

- startet `pocket-eingang.service` (Standard an, `POCKET_CONCIERGE_EINGANG=0` schaltet ab), legt `/eingang/` in der Frontdoor an, installiert `pocket-queue`, `pocket-ausgang`, `pocket-eingang-mode`;
- pocket-server bekommt `EnvironmentFile=-/etc/pocket-concierge/eingang-mode.env`; ohne Datei gilt `inbox`: **keine Änderung am Weg der Geräte-Eingaben**;
- `pocket-quota stats` zeigt eine Zeile „triage“, solange Triage-Verbrauch anfällt (ohne Umleiten nur bei `pocket-queue add`).

## Risiken im Plan

| Risiko | Gegenmaßnahme |
| --- | --- |
| Optionen von `claude -p` ändern sich | Befehl vollständig über `PQE_TRIAGE_CMD` überschreibbar; Rückfall bei Fehlern; Test mit Attrappe |
| Prompt-Injektion über Eingaben | Triage ohne Werkzeuge, Ausgabe nur als geprüftes Schema; schlimmstenfalls falsche Einordnung |
| Weiche von 023 (T013) parallel | gemeinsame Funktion `submit_input`; Wunsch W2 in der Spec |
| Konflikte in `frontdoor.py` mit 023 | eigener Funktionsblock `eingang_locations`, nur zwei Aufrufstellen |

## Complexity Tracking

Keine Verstöße.
