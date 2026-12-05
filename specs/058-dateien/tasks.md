# Tasks: Dateien in der Web-UI

- [x] T001 Bestand prüfen: Kennungen von Rollen und pocket-server bei H0/H1, Frontdoor-Locations, CSRF, `pocket-inbox` aus pocket-server, Range in Starlette
- [x] T002 `server/dateien.py`: Namen, Pfade, Liste, Upload mit temporärer Datei und Hardlink, Löschen, Ordner, Aufräumen, Hinweistext
- [x] T003 `server/main.py`: Konfiguration, `require_owner`, Endpunkte, Seite, Hinweis, Journal, Links
- [x] T004 `server/web/dateien.html`, `dateien.js`, `style.css`: Liste, Drag&Drop, Auswahl, Fortschritt, Löschen, Ordner, mobil
- [x] T005 `host/lib/frontdoor.py` und `frontdoor.sh`: Upload-Location, Grenze, gemeinsamer Eingang
- [x] T006 `host/lib/dateien.sh`, `setup-host.sh`, Units, Vorlagen
- [x] T007 Tests: `server/tests/test_dateien.py`, `host/tests/test_frontdoor_generator.py`, `host/tests/test-dateien.sh`, CI-Schritt
- [x] T008 Doku: `docs/anleitung-dateien.md`, `docs/rollen.md`, CLAUDE.md, specs/README.md, Backlog, arc42 5, 6, 7, 8, 9 (ADR 84), 11, 12, 13, Devlog 2026-12-05
- [ ] T009 Einspielen mit `sudo pocket-update` (nur nach Absprache), danach Test mit einer großen Datei vom Handy über den öffentlichen Eingang
