# Implementation Plan: Automatischer Upload der Karten auf den Bilderrahmen

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), Grundlagen [Spec 005](../005-rechte-broker/spec.md) (research.md Abschnitt 13), [Spec 014](../014-profil-picpak/spec.md).

## Summary

Neuer kleiner Dienst `server/framepush.py`, gestartet als `pocket-frame-push.service` (Type=simple, Pocket-Benutzer, Python der Server-Venv). Er liest alle 5 s die neueste gültige Karte aus `pdc.db` (nur lesend), rendert sie bei neuer `seq` mit `picpak.render_png`, vergleicht den SHA-256 je Rahmen mit dem letzten Erfolg und lädt über `pocket-secret http` hoch. Zustand als JSON im Zustandsordner. Der Broker erkennt den Dienst an seiner cgroup als `dienst:pocket-frame-push`; bei `no_grant` stellt der Dienst einmal selbst die Anfrage. `setup-host.sh` schaltet die Unit nur mit `POCKET_CONCIERGE_FRAME_PUSH` ein; `pocket-status` ruft `framepush.py status`.

## Technical Context

**Language/Version**: Python 3.11+ (nur Standardbibliothek plus Pillow über `picpak.py`), Bash

**Primary Dependencies**: keine neuen

**Storage**: `~/.local/state/pocket-concierge/frame-push.json` (Zustand), `pdc.db` nur lesend

**Testing**: `pytest -q server/tests/test_framepush.py` (Attrappe `pocket-secret` und `pocket-inbox` als Skripte, Uhr als Parameter), `bash host/tests/test-frame-push.sh` (Unit, Ein/Aus mit Attrappe `systemctl`, Statuszeile), shellcheck

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch | Zugangsname, Rahmen-ID und Dienst-Adresse nur auf dem Server bzw. im Broker; im Repo Platzhalter (`rahmen-beispiel`). ✅ |
| II. Dünner Client | Der Rahmen bekommt ein fertiges PNG. ✅ |
| III. Robust | Nur das neueste Bild ist ausstehend, Zustand überlebt Neustarts, Fehler ohne Absturz. ✅ |
| IV. Host idempotent | Unit wie die übrigen per `sed` installiert, Ein/Aus bei jedem Lauf von `setup-host.sh`. ✅ |
| V. Testbar | Attrappen per Umgebungsvariable, Uhr injizierbar, kein Netz. ✅ |
| VI. Sicher und sparsam | Token nur im Broker, eigene Identität mit eigener Freigabe, keine Modell-Aufrufe, Hinweise höchstens einmal. ✅ |
| VII. arc42 | 5, 6, 7, 8, 9 (ADR 53), 11, 12, 13 im selben Commit. ✅ |

## Entscheidungen

1. **Eigene Unit statt Rolle** (ADR 53): Der Broker kennt `dienst:<unit>` schon (Spec 005, `peer.py`). Eine eigene Unit `pocket-frame-push.service` bekommt damit ohne Änderung am Broker eine eigene Identität und eine eigene, einzeln entziehbare Freigabe. Alternativen: (a) im Kontext einer Rolle (Bau-Rolle) – verworfen, die Freigabe wäre an eine Rolle gebunden, die damit beliebige Bilder hochladen dürfte, und der Upload hinge an deren Sitzung; (b) eigener Rollen-Typ im Broker – unnötig.
2. **Dauerläufer mit 5-s-Abfrage statt Timer je Minute**: Sperrfristen (Retry-After, 60 s) lassen sich sekundengenau einhalten, kein Journal-Eintrag je Minute, Uhr testbar. Alternativen: Timer jede Minute (wie `pocket-remind`) – verworfen, weil ein Upload knapp unter 60 s nach dem letzten eine ganze Minute verlöre; Ereignis aus pocket-server – verworfen, Eingriff in den Server und Kopplung.
3. **05:30 im Code, nicht als systemd-Timer**: Die Zeitzone der Instanz (`POCKET_CONCIERGE_TZ`) kann von der Systemzeitzone abweichen; der Dienst rechnet mit `zoneinfo`.
4. **Rendern im Dienst** mit `picpak.render_png` statt über `GET /internal/render/picpak`: kein Card-Token im Dienst, keine Abhängigkeit vom laufenden Server; dieselbe Karte, derselbe Renderer. Gerendert wird nur bei neuer `seq` oder Wechsel des Rahmentags.
5. **Ergebnis über `pocket-secret -v`**: HTTP-Status und `retry-after` stehen auf stderr (`HTTP 429`, `< retry-after: 40`), Fehlerart des Brokers als `pocket-secret: <code>: …`.
6. **Zustand als JSON-Datei** im Zustandsordner (wie `pocket-remind`), atomar geschrieben, nur bei Änderung.

## arc42-Abgleich

- 5: Baustein `pocket-frame-push`; „Geplant: Upload-Dienst“ wird gebaut.
- 6: Szenario M als Ablauf mit Auswahlregel, Fehlerwegen und Sperrfristen.
- 7: Unit `pocket-frame-push.service`.
- 8: Identitäten am Broker (`dienst:pocket-frame-push`).
- 9: ADR 53.
- 11: Risiko „Rahmen zeigt veraltetes Bild“, Schuld „Upload-Dienst fehlt“ abgebaut.
- 12, 13: Meilenstein, offene Frage „Stand-Hinweis auf dem Bild“ bleibt.

## Project Structure

```text
server/framepush.py                 Dienst: Konfiguration, Auswahl, Rendern, Upload, Zustand, status
server/tests/test_framepush.py      pytest mit Attrappen
host/systemd/pocket-frame-push.service
host/lib/framepush.sh               frame_push_apply (Ein/Aus), frame_push_status (pocket-status)
host/setup-host.sh                  Abschnitt 6c
host/bin/pocket-status              Zeile Bilderrahmen
host/tests/test-frame-push.sh       Unit, Ein/Aus, Statuszeile
.github/workflows/host.yml          neuer Test
docs/anleitung-broker.md            Abschnitt „Automatischer Upload auf den Bilderrahmen“
docs/karten-dsl.md, docs/rollen.md  Verweise
docs/arc42/…                        siehe oben
docs/devlog/2026-11-30.md
```
