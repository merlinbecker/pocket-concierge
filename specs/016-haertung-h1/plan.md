# Implementation Plan: Härtung H1

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), Recherche [research.md](research.md) (Entscheidungen), Grundlage [research.md 005, Abschnitte 2 und 14](../005-rechte-broker/research.md)

## Summary

Ein neuer Host-Baustein `host/lib/hardening.sh` prüft Vorbedingungen, schreibt die sudoers-Allowlist, nimmt der Agenten-Kennung das allgemeine sudo (mit Sicherung) und gibt es auf dem Rückweg zurück. `pocket-hardening` (root) legt die Admin-Kennung an, bestätigt ihren Login und schaltet zurück. `pocket-restart` ersetzt `systemctl restart pocket-*`. `pocket-update` unterscheidet mit H1 zwischen Positivliste (ohne Rückfrage) und Freigabe über den Broker, gebunden an den Commit.

Privilegierte Aktionen: `pocket-priv` (Rolle) → Rollen-Socket des Brokers → Broker lässt `pocket-privd` (root, Socket-Aktivierung, nur Standardbibliothek) die Anfrage rendern (argv, kanonische Form, SHA-256) → Nutzer gibt auf `/broker/` mit frischer Passkey-Bestätigung frei → Broker schickt Aktion, Parameter und Hash an `pocket-privd`, das neu rendert, vergleicht und per `systemd-run` ausführt → Ergebnis im Broker, Rolle holt es mit `--wait`.

Mit H1 zusätzlich: Frontdoor unter eigener Kennung, Web-Socket des Brokers nur aus der cgroup der Frontdoor, Einrichtungsmodus nur mit Einmal-Code vom Terminal.

## Technical Context

**Language/Version**: Bash 5 (Host), Python 3.11+ (Broker, FastAPI), Python 3 der Distribution nur mit Standardbibliothek (`pocket-privd`, `pocket-priv`), JavaScript ohne Build (Broker-Seite)

**Primary Dependencies**: keine neuen (sudo, visudo, systemd-run, git sind auf dem Host)

**Storage**: SQLite des Brokers (neue Tabellen `priv_requests`, `priv_grants`), `/etc/pocket-concierge/hardening/` (root, 0700: Marker, Bestätigung, Sicherungen)

**Testing**: pytest (`host/tests/test_privd.py` für Katalog, Validierung, Hash, Ausführung mit Attrappe; `broker/tests/test_priv.py` für Anfragen, Freigaben, Passkey-Bindung, Rollen-API, Web-Socket-Wächter), Bash (`host/tests/test-hardening.sh`: sudoers mit `visudo -c`, Wrapper, Positivliste, Abbruch ohne Admin-Kennung, Schalter 0 byte-gleich), shellcheck

**Target Platform**: Ubuntu 24.04, systemd ≥ 255, sudo 1.9

**Constraints**: Mit Schalter 0 kein geändertes Verhalten; keine Aktivierung ohne Admin-Kennung; keine persönlichen Werte im Repo

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Admin-Name nur in `pocket-concierge.env` auf dem Server; Doku mit Platzhaltern `<admin>`, `<agent>`. ✅ |
| II. Dünner Client | nicht berührt. ✅ |
| III. Robust | Broker-Neustart während einer Aktion: Anfrage wird „abgebrochen“; Update läuft als eigene Unit. ✅ |
| IV. Host idempotent | Aktivieren und Rückweg idempotent, Sicherungen nur beim ersten Mal; shellcheck. ✅ |
| V. Testbar | `SUDOERS_DIR`, `visudo`, `systemctl`, `usermod`, Runner von `pocket-privd` austauschbar; Tests ohne root. ✅ |
| VI. Sicher | Kern dieses Vorhabens. ✅ |
| VII. arc42 aktuell | Kapitel 5, 6, 7, 8, 9, 11, 12, 13 im selben Zug. ✅ |

## arc42-Abgleich

- 5: neue Bausteine `pocket-privd`, `pocket-priv`, `pocket-restart`, `pocket-hardening`, `host/lib/hardening.sh`; Broker um privilegierte Aktionen erweitert.
- 6: Szenario Q (privilegierte Aktion) und Q2 (`pocket-update` mit Freigabe) von Skizze auf gebaut.
- 7: Kennungen (Agent, Admin, pocket-frontdoor, pocket-broker, openbao, root-Helfer), sudoers-Dateien, Sockets mit Rechten.
- 8: Härtungsstufen, H1 „gebaut, standardmäßig aus“.
- 9: ADR 41 (H1: Mensch bekommt neue Kennung, Rollen bleiben) und ADR 42 (privilegierte Aktionen: Katalog im Helfer, Hash-Bindung, Passkey je Freigabe).
- 11: Restrisiken mit H1.
- 12, 13: Meilenstein, offene Fragen (H1b: pocket-server unter eigener Kennung, H2).

## Project Structure

```text
host/lib/hardening.sh          Vorbedingungen, sudoers, Aktivieren, Rückweg, Positivliste für pocket-update
host/lib/pocket_privd.py       root-Helfer: Katalog, Validierung, kanonische Form, Ausführung, Bereinigung
host/lib/pocket_priv.py        Rollen-Werkzeug (Standardbibliothek)
host/bin/pocket-priv           Aufruf von pocket_priv.py
host/bin/pocket-restart        Wrapper für Neustarts
host/bin/pocket-hardening      Admin-Kennung, Bestätigung, Status, Rückweg
host/bin/pocket-update         Positivliste, Freigabe, --apply
host/systemd/pocket-privd.socket, pocket-privd@.service
host/systemd/pocket-frontdoor.service   User=@FRONTDOOR_USER@
broker/pocket_broker/priv.py   Anfragen, Freigaben, Ausführung über den Helfer
broker/pocket_broker/{config,store,roleapi,web,serve,peer,core}.py, static/*
host/tests/test-hardening.sh, host/tests/test_privd.py, broker/tests/test_priv.py
docs/anleitung-haertung.md, arc42, rollen.md, poc-setup.md, Vorlagen
```

## Ablauf in setup-host.sh

1. Nach Abschnitt 4 (Hilfsprogramme): `hardening_settings`, `hardening_preflight` → `HARDENING_ACTIVE=0|1`, `FRONTDOOR_RUN_USER`.
2. Abschnitt 5: Units mit `@FRONTDOOR_USER@`.
3. Abschnitt 6b: Frontdoor neu starten, wenn die Kennung wechselt.
4. Abschnitt 7: `broker_env` schreibt mit H1 `PKB_HARDENING=1` (Priv-Aktionen an, Einrichtungsmodus nur mit Code, Web-Socket nur Frontdoor).
5. Neuer Abschnitt 8: `hardening_apply` (sudoers, Gruppen, Helfer an) bzw. `hardening_revert`, wenn ein Marker existiert und der Schalter 0 ist.

## Phasen

Siehe [tasks.md](tasks.md). Commits: (1) Spec/Plan/Tasks, (2) Helfer + Tests, (3) Broker + Tests, (4) Host (hardening.sh, Werkzeuge, setup-host, Units) + Tests + CI, (5) Doku.
