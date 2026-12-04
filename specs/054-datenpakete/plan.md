# Implementation Plan: Datenpakete für gekoppelte Geräte

**Branch**: `054-datenpakete` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

## Summary

Neues Modul `server/pakete.py` (Konfiguration, Pfadprüfung, ETag) und ein Endpunkt in `server/main.py`, der den Geräteschlüssel wie die übrige Geräte-API beim Kartenverteiler prüft. Im Kartenverteiler die Art `app` ohne Karten; in der Frontdoor ein eigener Präfix-Block für den öffentlichen Eingang.

## Technical Context

Python 3.11, FastAPI (pocket-server, Kartenverteiler), `pakete.py` ohne Fremdpakete; JavaScript ohne Build auf `/karten/`; nginx-Konfiguration aus `host/lib/frontdoor.py`. Tests: `pytest -q karten/tests`, `pytest -q server/tests`, `pytest -q host/tests` (mit `FRONTDOOR_NGINX` auch `nginx -t`), `node --test karten/tests/js/*.test.js`, `shellcheck`.

## Constitution Check

- I Generisch: Paketnamen und Pfade nur in `server.env`; im Repo nur Platzhalter; Testdaten fiktiv. ✔
- II Dünner Client: Die App holt fertige Dateien; keine Logik im Server für eine bestimmte App. ✔
- III Robust: ungültige Konfiguration wird verworfen, nie ein Absturz; jede Abweichung im Pfad ist 404. ✔
- IV Host: neue Variablen nur in `server.env`, Standard aus; keine neue Unit; `pocket-update` spielt Code und Frontdoor ein. ✔
- V Testbar: Tests für Konfiguration, Pfade, Symlinks, Schlüssel, Arten, ETag/304, HEAD, Kopplung und Frontdoor. ✔
- VI Sparsam: ETag im Speicher je Datei (mtime, Größe, Inode); 304 ohne Lesen. ✔
- VII/VIII: Vertrag und Anleitung; keine Diagramme nötig. ✔

## Entscheidungen

1. **Endpunkt in pocket-server**, nicht im Kartenverteiler: pocket-server liest `server.env`, hat die Zonenprüfung (`check_access`) und den Schlüssel-Cache (`karten_key_info`); der Kartenverteiler bleibt ohne Dateizugriff außerhalb seiner Daten.
2. **Pfadprüfung zweistufig:** erst der Text (`safe_relative`: keine leeren, `.`- oder `..`-Teile, nichts Verstecktes, kein `/` vorn, kein Backslash, keine Steuerzeichen, höchstens 16 Ebenen und 512 Zeichen), dann das aufgelöste Ziel (`resolve(strict=True)`, `is_relative_to` des aufgelösten Wurzelverzeichnisses, keine versteckten Teile nach dem Auflösen, Endung des Ziels gleich der angefragten, `S_ISREG`, Größe).
3. **ETag:** `load` liest höchstens 2 MB + 1 Byte und hasht genau den gelieferten Inhalt (ETag passt immer zum Körper); `cached_etag` beantwortet `If-None-Match` ohne Lesen, solange `(mtime_ns, size, ino)` gleich ist. Vergleich schwach nach RFC 9110 (`W/` zählt nicht), `*` passt immer.
4. **Art `app`:** `ARTS["app"] = ("playdate-400x240", 0, "pull", {"art": "live"})`, `NO_CARD_ARTS = ("app",)`: `create_device` setzt die Matrix auf aus und ignoriert eine Vorlage. Kopplung nimmt die Art von selbst an (`pairing_start` erlaubt alle Arten außer `picpak`).
5. **Frontdoor:** `location ^~ /geraet/v1/paket/` vor der Regex-Sperre für den Rest von `/geraet/`, `limit_except GET` (schließt HEAD ein), Bremse `pdc_geraete`, Körper 1 KB. Tailnet unverändert.

## Dateien

| Datei | Änderung |
| --- | --- |
| `server/pakete.py` | neu: `parse_packages`, `parse_arts`, `safe_relative`, `Packages`, `etag_matches` |
| `server/main.py` | `PAKET_PREFIX` in `PUBLIC_DEVICE_PREFIXES`, Endpunkt `geraet_paket` |
| `karten/pocket_karten/core.py`, `cli.py`, `static/index.html`, `static/app.js` | Art `app`, Matrix aus, Auswahl |
| `host/lib/frontdoor.py`, `host/setup-host.sh` | Block für den öffentlichen Eingang; auskommentierte Vorlage in `server.env` |
| `server/tests/test_pakete.py`, `karten/tests/test_core.py`, `host/tests/test_frontdoor_generator.py` | Tests |
| `specs/054-datenpakete/contracts/datenpakete.md`, `docs/anleitung-karten.md` | Vertrag, Anleitung |
