# Implementation Plan: Rechte-Broker von außen ohne Step-up

**Branch**: `034-broker-ohne-stepup` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

Rückbau des Step-ups aus Spec 018: Broker (`stepup.py`, Gate und Endpunkte in `web.py`, Einstellungen, Seite), Frontdoor (Weiche `brk.` auf `/auth/github/callback`), Host (Unit, Spool, Aufräumen der OAuth-Kopie). Akteur von außen aus der eigenen Kontenliste des Brokers. Mit H1 von außen nur ansehen.

## Technical Context

Python 3.11 (FastAPI), nginx-Generator `host/lib/frontdoor.py`, Bash (`host/bin/pocket-broker`, `host/lib/broker.sh`), JavaScript ohne Build. Tests pytest, `host/tests/test-broker.sh`, `host/tests/frontdoor_integration.sh`. Keine neuen Abhängigkeiten; eine weniger genutzte Datei (`draft.js`) und ein Modul (`stepup.py`) fallen weg.

## Constitution Check

- Externe Tools über den Broker: unverändert. ✔
- Generisch: keine Logins oder Hostnamen in Tests und Doku (Platzhalter). ✔
- Sicherheit: Owner-only an der Frontdoor, CSRF und Broker-Sitzung bleiben; H1-Invariante (ADR 48) bleibt durch „mit H1 nur ansehen“. ✔
- Architektur aktuell: arc42 5, 6, 8, 9 (ADR 70), 11 im selben PR. ✔
- Diagramme: nur PlantUML im Markdown; angepasst, nichts neu.

## Entscheidungen

1. **Akteur aus der eigenen Kontenliste statt Kopfzeile.** Vorgeschlagen war `X-PDC-Actor` aus der 204-Antwort von `/auth/check`, übernommen per `auth_request_set` und nur in der Broker-location gesetzt. Gleich sicher und einfacher: Die Frontdoor lässt für `/broker/` nur das Eigentümerkonto durch (`owner-only`), der Broker kennt dieses Konto aus seiner Liste (Spec 017), aus der pocket-server die Konten bezieht. Keine Änderung an pocket-server und Frontdoor, keine neue Kopfzeile, die geleert werden muss. Abweichung nur im Rückfall ohne Liste (`PDC_GITHUB_ALLOWED_ID`): Akteur `github:eigentuemer`.
2. **Mit H1 nur ansehen.** Die Sitzung stellt pocket-server aus; mit H1 ist das die Kennung, die Rollen teilen. Ohne Step-up wäre sie dort der einzige Faktor; ADR 48 schließt H1 mit fälschbarem Zugang aus. Antwort 403 `tailnet_only`, Feld `read_only` im Zustand für die Seite.
3. **Aufräumen**: `setup_broker` löscht `pocket-broker.github-oauth` (verschlüsselt und Klartext-Rückfall). Der Spool nimmt `pocket-broker--github-oauth` nicht mehr an (Warnung, Reste löschen), damit ein alter Broker während des Updates nichts zurücklegt.
4. **Rückruf**: `location = /auth/github/callback` entfällt in der öffentlichen Zone; der Pfad fällt wie vor Spec 018 in `location /` an pocket-server. Der frühere Unterpfad `/auth/github/callback/broker` bleibt öffentlich 404.
5. **Seite**: Step-up-Leiste, Knöpfe, Hinweise je Formular, `guard()` und `draft.js` entfallen; Fehler zeigt `failed()` am Formular. Statuszeile von außen: „Von außen angemeldet über GitHub (Eigentümer): <login>“, mit H1 zusätzlich „nur ansehen“.

## Betroffene Dateien

- `broker/pocket_broker/stepup.py` (entfernt), `web.py`, `core.py`, `config.py`, `serve.py`, `__init__.py`
- `broker/pocket_broker/static/app.js`, `github.js`, `index.html`, `style.css`, `draft.js` (entfernt)
- `broker/tests/test_stepup.py`, `broker/tests/js/draft.test.js` (entfernt), `test_web.py`, `test_github_core.py`
- `host/lib/frontdoor.py`, `host/lib/frontdoor.sh`, `host/lib/broker.sh`, `host/bin/pocket-broker`, `host/systemd/pocket-broker.service`
- `host/tests/test_frontdoor_generator.py`, `host/tests/frontdoor_integration.sh`, `host/tests/test-broker.sh`, CI `broker.yml`
- Doku: `CLAUDE.md`, `docs/anleitung-broker.md`, `docs/anleitung-github-login.md`, arc42 5, 6, 8, 9, 11, Devlog

## Einspielen

`sudo pocket-update`: erzeugt die Frontdoor-Konfiguration neu (ohne Weiche), installiert die Unit des Brokers neu, startet ihn neu und löscht die OAuth-Kopie. Die Callback-URL der OAuth-App bei GitHub bleibt unverändert.
