# Implementation Plan: Erinnerungen

**Branch**: `main` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/009-erinnerungen/spec.md`

## Summary

Ein neues Host-Skript `pocket-remind` (Bash, wie `pocket-maintenance`) legt Erinnerungen als JSON-Dateien im Zustandsordner des Pocket-Benutzers an, listet, verschiebt, löscht und quittiert sie. Ein systemd-Timer ruft jede Minute `pocket-remind tick` auf: Fällige Erinnerungen gehen gebündelt als dringender Auftrag per `pocket-inbox` an den Concierge, mit fertiger Karte zum Abschicken. Ist eine Quota-Pause aktiv (`paused-until` des Watchers) oder hat der Concierge nach der Frist (Standard 10 Minuten) nicht übernommen, schickt der Timer selbst eine Rückfallkarte per `pocket-card`, mit demselben Kartenschlüssel `remind-<id>`. Die Antwort-Vorlagen tragen Werte `remind:<id>:<n>:<aktion>`; der Server erkennt sie in `POST /interaction`, ruft `pocket-remind answer` auf (ohne Modell), ersetzt die Karte durch eine kurze Bestätigung und gibt die Interaktion trotzdem an den Concierge weiter, damit er `todos.md` nachzieht. Schickt der Concierge eine Karte mit Schlüssel `remind-<id>`, quittiert der Server die Erinnerung automatisch. Einfache Wiederholungen (täglich, werktags, wöchentlich) sind enthalten, weil der Aufwand klein bleibt.

## Technical Context

**Language/Version**: Bash 5 (Host), Python 3.11 (Server, FastAPI)

**Primary Dependencies**: GNU coreutils (`date -d`, `TZ=`), `jq` (schon Teil der Host-Pakete), `flock` (util-linux), systemd-Timer, vorhandene `pocket-inbox`, `pocket-card`, `pocket-status`; Server: bestehender `server/main.py`

**Storage**: `~/.local/state/pocket-concierge/reminders/<id>.json` (je Erinnerung eine Datei, atomar per `mv`), `.seq` (Zähler), `.lock` (Sperre); Quota-Pause aus `~/.local/state/pocket-concierge/paused-until`

**Testing**: `host/tests/test-remind.sh` mit Attrappen für `pocket-inbox`, `pocket-card`, Uhr (`POCKET_REMIND_NOW`) und Pausendatei; `server/tests/test_remind.py` (pytest) mit Attrappe für `pocket-remind` (`PDC_REMIND_CMD`); CI `host.yml` und `server.yml`

**Target Platform**: Ubuntu-Server mit systemd, Serverzeit UTC

**Project Type**: Host-Werkzeug (CLI, Timer) plus kleiner Handler im POC-Server

**Performance Goals**: Zustellung höchstens 2 Minuten nach Fälligkeit (Timer im Minutentakt); Antworten binnen 2 s (ein lokaler Prozessaufruf)

**Constraints**: kein Modellaufruf, keine Quota; Texte nicht ins Systemjournal; ohne sudo nutzbar; Zeiten in `POCKET_CONCIERGE_TZ` (Standard `Europe/Berlin`); Einrichtung idempotent

**Scale/Scope**: ein Nutzer, einige Dutzend Erinnerungen

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Zeitzone, Frist und Takt über `/etc/pocket-concierge/remind.env`; Texte nur im Zustandsordner, in der Inbox und auf Karten. ✅ |
| II. Dünner Client | Erinnerungskarten sind normale DSL-Karten mit `key` und `choices`; keine Client-Änderung. ✅ |
| III. Robust und asynchron | Auftrag über die Inbox; Zustand erst nach geschriebenem Auftrag; Rückfallkarte wird bei jedem Lauf erneut versucht; doppelte Antworten wirken einmal (Interaktions-ID und Vorkommen `n`). ✅ |
| IV. Host idempotent | Units und Platzhalter über `setup-host.sh`, robust gelesene `remind.env`; `shellcheck`-sauber. ✅ |
| V. Testbar ohne echte Abhängigkeiten | Uhr, Inbox, Karten-Endpunkt, Pause und `pocket-remind` als Attrappen. ✅ |
| VI. Sparsam und sicher | Timer weckt nur über die Inbox, nur bei Fälligkeit; Rückfall ohne Modell. Werte der Vorlagen streng geprüft, Aufruf ohne Shell. ✅ |
| VII. Architektur aktuell | arc42 5, 6 (neues Szenario J), 7, 8, 9 (ADR 30), 10, 11, 12, 13 im Umsetzungs-Commit. ✅ |

Ergebnis nach dem Entwurf unverändert: keine Verstöße.

## Project Structure

### Documentation (this feature)

```text
specs/009-erinnerungen/
├── plan.md              # dieser Plan
├── research.md          # Entscheidungen und Annahmen
├── data-model.md        # Erinnerungsdatei, Zustände, Kartenwerte
├── quickstart.md        # Ausprobieren und Testen
├── contracts/cli.md     # Befehlsschnittstelle von pocket-remind
├── contracts/server.md  # Verhalten von /interaction und /internal/cards
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
host/
├── bin/
│   ├── pocket-remind              # neu
│   ├── pocket-status              # Zeile „Erinnerungen“
│   └── pocket-maintenance         # Nachtwartung: Erinnerungen mit todos.md abgleichen
├── systemd/pocket-remind.service / .timer   # neu
├── templates/concierge/CLAUDE.md  # Abschnitt „Erinnerungen“
├── tests/test-remind.sh           # neu
└── setup-host.sh                  # remind.env lesen, Takt einsetzen, Timer aktivieren
server/
├── main.py                        # Antworten remind:…, Quittung bei Karten mit Schlüssel remind-<id>
└── tests/test_remind.py           # neu
.github/workflows/host.yml         # Test Erinnerungen
```

**Structure Decision**: Die Logik liegt in einem Skript auf dem Host, weil Timer, Concierge und Server es gleichermaßen aufrufen und es ohne laufenden Server funktionieren muss. Der Server bleibt dünn: Er erkennt nur die Werte und ruft das Skript auf.

## Ablauf

- **Anlegen** (`pocket-remind add [--repeat R] [--ref T] <wann> <text>`): Zeitangabe in der Zeitzone lesen, nächstes Vorkommen bei reiner Uhrzeit, Vergangenheit ablehnen, Datei schreiben, Kennung und Ortszeit ausgeben.
- **`tick`** (Timer, als Benutzer, unter Sperre): (1) wiederkehrende, schon zugestellte Erinnerungen mit erreichtem nächsten Vorkommen neu planen; (2) alle fälligen geplanten Erinnerungen sammeln, Vorkommen `n` erhöhen, einen Auftrag `--priority dringend` an den Concierge legen; erst danach Zustand `due` schreiben; (3) für `due` bei Pause oder abgelaufener Frist bis zu fünf Rückfallkarten per `pocket-card --job remind-<id>`, bei Erfolg Zustand `fallback`. Protokoll nur mit Kennungen und Zeiten.
- **Antwort** (Server → `pocket-remind answer remind:<id>:<n>:<aktion>`): nur wenn die Erinnerung zugestellt ist und `n` passt; sonst Exit 3 „gibt es nicht mehr“. `done` löscht (einmalig) bzw. plant das nächste Vorkommen, `1h` = jetzt + 1 Stunde, `tomorrow` = Folgetag zur geplanten Ortszeit.
- **Übernahme**: Karte des Concierge mit Schlüssel `remind-<id>` → Server ruft `pocket-remind ack <id>`; oder der Concierge ruft es selbst.

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
