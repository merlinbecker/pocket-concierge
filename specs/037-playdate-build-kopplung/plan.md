# Implementation Plan: Playdate-App aus der CI, Kopplung am Gerät

**Branch**: `037-playdate-build-kopplung` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

Drei Teile: (1) neuer Workflow `pdx-build.yml` nach dem Muster eines bewährten Playdate-Workflows (SDK je Lauf, SHA-256, kein Cache, Fork-Sperre, Prüfjob, Release-Anhang bei `playdate-v*`), (2) Playdate-Client mit Einstellungen im Datastore, Adresseingabe per Tastatur und Gerätecode-Kopplung statt `config.lua`, (3) die zwei Kopplungs-Pfade öffentlich hinter dem bestehenden Schalter für Geräte von außen, in pocket-server und Frontdoor, mit eigener Bremse. Dazu Anleitung, `playdate/README.md`, arc42 und Devlog.

## Technical Context

Lua (Playdate SDK 3.1.2, Lua 5.4 mit `<const>`), Python 3.11 (FastAPI, nginx-Generator), GitHub Actions. Tests: `pytest -q server/tests`, `pytest -q host/tests`; Lua ohne Interpreter in der CI: `pdc` in der Action ist die Prüfung, lokal nur eine Syntaxprüfung mit Lua 5.4 (falls verfügbar). Kein neuer Laufzeit-Code außerhalb von Playdate, Server-Zugang und Frontdoor.

## Constitution Check

- I Generisch: Adresse und Schlüssel nur am Gerät; Beispiele mit `192.168.1.20` bzw. `example.invalid`; Artefakt ohne `config.pdz`. ✔
- II Dünner Client: Die App kann nur Adresse, Kopplung und die bestehenden Karten; keine neue Darstellungslogik. ✔
- III Robust: Kopplung ist zustandslos neu startbar; Puffer (`outbox`) bleibt beim Neu-Koppeln erhalten. ✔
- IV Host: nur Generator `frontdoor.py` (idempotent), kein neues Skript; `shellcheck` unverändert. ✔
- V Testbar: Server- und Frontdoor-Tests mit Attrappen; Gerät erst nach Hardwaretest bestätigt (SC-003 offen). ✔
- VI Sicher: Öffnung nur mit vorhandenem Schalter (Standard aus), eigene Bremse, Bestätigung nur durch den Eigentümer; SDK-Lizenz: keine Weitergabe des SDK. ✔
- VII/VIII arc42 5, 6 (PlantUML-Sequenz), 7, 8, 9 (ADR 72), 11, 13 im selben Zug; Diagramm als `plantuml`-Block. ✔

## Entscheidungen

1. **Workflow** als Kopie der Sicherheitsregeln (SDK-URL, Hash, `--proto '=https'`, `persist-credentials: false`, Fork-Bedingung, `permissions: contents: read`, Release-Job mit `contents: write`, gleiche Action-SHAs). Abweichungen: `paths`-Filter, Tag-Muster `playdate-v*`, Quellordner `playdate/source`, Prüfungen auf `config.pdz` und ein Overlay-Wegwerfbuild im Build-Job (in `$RUNNER_TEMP`, nie hochgeladen).
2. **`import "config"` entfällt**: `pdc` bricht bei fehlenden Imports ab. Stattdessen `settings.lua` mit Vorgaben im Code; `config.pdz` (falls vorhanden) per `playdate.file.run("config.pdz", env)` in einer eigenen Umgebung, damit sie das globale `Config` nicht überschreibt, eingepackt in `pcall`.
3. **Neue Module** `settings.lua` (laden, speichern, Adresse prüfen, Overlay) und `pairing.lua` (Zustände `address` → `start` → `code` → fertig bzw. `error`, Zeichnen des Kopplungsbildschirms). `net.lua` nimmt Host, Port, TLS und Schlüssel aus `Config`, schickt `X-Token` nur mit Schlüssel und merkt sich `401`.
4. **Code groß** über ein Bild mit Systemschrift, dreifach skaliert (`image:drawScaled`), damit keine eigene Schrift nötig ist.
5. **Server**: `PUBLIC_DEVICE_PATHS` um die zwei Kopplungs-Pfade erweitern (nur `POST`-Routen existieren); `/geraet/`-Präfix bleibt sonst zu, `/assets/` auch.
6. **Frontdoor**: im öffentlichen Block bei `devices_public` zwei exakte Locations (`location = /geraet/v1/kopplung` mit `pdc_kopplung`, `location = /geraet/v1/kopplung/abholen` mit `pdc_geraete`) vor der Regex-Sperre für `assets|geraet`; nginx wertet exakte Treffer vor Regex aus. Neue `limit_req_zone … zone=pdc_kopplung:1m rate=6r/m` nur, wenn der Schalter an ist.
7. **Doku**: Anleitung Karten Abschnitt 6 neu, Anleitung R1 und CLAUDE.md (Kopplung von außen jetzt mit Schalter), `playdate/README.md` neu (Bauen in der CI, Entwickler-Overlay).

## Betroffene Dateien

- `.github/workflows/pdx-build.yml` (neu)
- `playdate/source/main.lua`, `net.lua`, `inbox.lua`, `outbox.lua`, `recorder.lua` (Zugriff auf `Config` bleibt), `settings.lua` (neu), `pairing.lua` (neu), `pdxinfo` (Version 0.3); `config.example.lua` verschoben nach `playdate/config.example.lua`, weil `pdc` jede `.lua` im Quellordner kompiliert und sie sonst als `config.example.pdz` im Artefakt läge
- `playdate/README.md` (neu)
- `server/main.py`, `server/tests/test_r1.py`
- `host/lib/frontdoor.py`, `host/tests/test_frontdoor_generator.py`
- `docs/anleitung-karten.md`, `docs/anleitung-r1.md`, `CLAUDE.md`, arc42 5, 6, 7, 8, 9, 11, 13, Devlog
