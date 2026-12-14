# Tasks: Claude-Anmeldung über den Rechte-Broker

- [x] T001 Befund: Vorrang laut Doku, Grenze Remote Control, `claude auth status`, Verhalten von `setup-token` im Pseudo-Terminal (ohne Anmeldung)
- [x] T002 Spec, Plan, Tasks mit Annahmen
- [x] T003 `claudelogin.py`: Token setzen/ersetzen/Datum ändern/löschen, reservierter Name, Spool-Marke, Status, Erinnerungen
- [x] T004 `claudelogin.py`: Anmeldevorgang mit `claude setup-token` im Pseudo-Terminal (Start, Link, Code, Token, Fehler, Zeitgrenze, Abbrechen, Aufräumen); `config.py` `PKB_CLAUDE_BIN`
- [x] T005 `core.py` (Status, `tick`, reservierter Name), `web.py` (Endpunkte `claude/*`), Seite (Bereich, `claude.js`)
- [x] T006 Broker-Tests mit nachgebautem `claude`, Suche nach dem Token in allen Dateien und Antworten
- [x] T007 Host: `pocket-broker spool` (Datei, Löschen, Neustart, Eingangs-Queue), Status-Zeile in `broker.sh`
- [x] T008 Host: `pocket-run` (Auswahl), `pocket-maintenance` (`restart-idle --anmeldung`, Nachtwartung), `pocket-status` (Zeile je Rolle)
- [x] T009 Units und `setup-host.sh` (`EnvironmentFile=-`, `ProtectHome=tmpfs`, Bind, `PKB_CLAUDE_BIN`)
- [x] T010 Host-Tests: `test-broker.sh`, `test-maintenance.sh`, `test-pocket-run.sh` (neu, in CI)
- [x] T011 Doku: Anleitung, Anleitung Broker, Vision, arc42 (5, 8, 9 mit ADR 86, 11), Spec 005 (Hinweis bei FR-004), specs/README, CLAUDE.md, Devlog
- [ ] T012 Einspielen mit `sudo pocket-update` (mit Okay des Nutzers), „Claude neu anmelden“ auf `/broker/`, `pocket-status` prüfen
