# Implementation Plan: Kartenverteiler aufräumen

**Branch**: `040-karten-aufraeumen` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

Drei kleine Umbauten im Kartenverteiler: Matrix nur für `heute` und `abend`, Overlays folgen der Art des Geräts; keine Zonen-Sperre mehr auf `/karten/` (außer mit H1); keine PNGs mehr in der Datenbank, Fassungen und Zustellungen 7 Tage. Die neue Logik liegt in zwei neuen Modulen, damit `core.py` nur an wenigen, klar abgegrenzten Stellen wächst (paralleler Branch 039 ändert dort `check`, `_requests` und `device_view`).

## Technical Context

Python 3.11 (FastAPI, SQLite), JavaScript ohne Build. Tests: pytest in `karten/tests`, dazu `server/tests`, `eingang/tests`, `host/tests` getrennt. Keine neuen Abhängigkeiten.

## Constitution Check

- Generisch und öffentlich: keine Hostnamen, Logins nur `example.org`. ✔
- Sicher im Betrieb: CSRF, Herkunft, `owner-only` bleiben; H1-Invariante (ADR 48) bleibt durch „mit H1 nur mindern“. ✔
- Testbar: alles mit Attrappen; Tests nur mit Testordnern. ✔
- Architektur aktuell: arc42 5, 6, 8, 9 (ADR 74–76), 11, 13 im selben PR. ADR 73 belegt Spec 039. ✔
- Diagramme: keine neuen.

## Entscheidungen

1. **Typen-Regel in `karten/pocket_karten/typen.py`**: `MATRIX_TYPES = ("heute", "abend")`, `is_overlay(typ)`, Migration `migrate_matrix(v)` (Meta `matrix_nur_tageskarten`). `core.py`: `is_on` fragt bei Overlays `geraete.interaktiv`; `set_matrix` lehnt andere Typen ab; `create_device` schaltet die Matrix-Typen ein und kopiert aus der Vorlage nur sie; `_setup` ruft die Migration; `overview` liefert `typen` (nur Matrix) und `overlays`.
2. **Zonen**: `app.py` prüft `RAISING` nur noch mit `cfg.hardening` (aus `POCKET_CONCIERGE_HARDENING`), Fehler 403 `tailnet_only`; Übersicht liefert `erweitern: bool`. `app.js` sperrt Knöpfe nur, wenn `erweitern` falsch ist. Frontdoor und Eingang: nur Kommentare bzw. Doku.
3. **Aufbewahrung in `karten/pocket_karten/aufbewahrung.py`**: `cleanup(v)` (7 Tage, Schutzmenge aus aktueller Tageskarte je Gerät und Typ und dem gezeigten Bild aus `upload_zustand`), `drop_images(store)` einmalig mit `VACUUM`. `core.cleanup` delegiert. `store.py`: Tabelle `bilder` aus dem Schema. `picpak_adapter.record` speichert das PNG nur in `v.last_image[gerät]`. `app.py`: `/karten/api/bild/<sha>` aus diesem Cache.
4. **Zeitpunkt**: unverändert in `serve.py` (Start und alle 6 Stunden); kein neuer Timer.

## Betroffene Dateien

- neu: `karten/pocket_karten/typen.py`, `karten/pocket_karten/aufbewahrung.py`, `karten/tests/test_aufraeumen.py`
- `karten/pocket_karten/core.py` (is_on, set_matrix, create_device, _setup, overview, cleanup, `last_image`), `store.py`, `config.py`, `app.py`, `picpak_adapter.py` (`record`), `static/app.js`, `static/index.html`
- Tests: `karten/tests/test_core.py`, `test_app.py`, `test_picpak.py`, `test_ziel.py`
- `host/lib/frontdoor.py` (Kommentar)
- Doku: `CLAUDE.md`, `docs/anleitung-karten.md`, arc42 5, 6, 8, 9, 11, 13, Devlog

## Konflikte mit Spec 039

Erwartet in `core.py` (Importzeile, `device_view` nicht berührt), `app.py` (`RAISING` bekommt dort `abrufschluessel`), `static/app.js` (Knopfzeile, `load`), Doku-Dateien (arc42, Devlog, Anleitung, CLAUDE.md). Alle klein und textuell; inhaltlich ergänzen sich die Änderungen. Der Abruf aus 039 ruft `record`, das hier kein PNG mehr speichert.

## Einspielen

`sudo pocket-update` startet den Kartenverteiler neu. Beim Start: Migration der Matrix, Entfernen der Tabelle `bilder` mit `VACUUM`, erstes Aufräumen (alles älter als 7 Tage außer dem Geschützten). Die Zahlen stehen danach im Protokoll auf `/karten/` (`aufgeraeumt`, `bilder-entfernt`, `matrix-vorgabe`).
