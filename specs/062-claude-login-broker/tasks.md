# Tasks: Volle Claude-Anmeldung über den Rechte-Broker

- [x] T001 Befund: `claude auth login` im Pseudo-Terminal mit leerem `HOME` bis zum Link (2.1.353), Aufbau von `.credentials.json`, Ort der Kontodaten
- [x] T002 Spec, Plan, Tasks mit Annahmen
- [x] T003 `claudelogin.py`: Art `login`, Datei aus dem temporären `HOME` lesen und prüfen, Spool-Marke, Zustand ohne Wert, Erinnerungen, Status
- [x] T004 `core.py`, `web.py` (`art` beim Start, `full` in Zustand und Antworten), Seite (Knopf, Zeile)
- [x] T005 Nachgebautes `claude auth login`, Tests `broker/tests/test_claudelogin_voll.py`
- [x] T006 `host/lib/claude_credentials.py` (Prüfung, Rechte ablegen, atomar ersetzen, Sicherung), `pocket-broker spool`, `remove_file` ohne Symlinks
- [x] T007 `pocket-maintenance restart-idle --voll`, `pocket-status` (Zeile aus der Datei, „noch nicht erfasst“), `broker_status_line`
- [x] T008 Host-Tests: `test_claude_credentials.py`, `test-broker.sh`, `test-maintenance.sh`
- [x] T009 Doku: Anleitung, arc42 (8, 9 mit ADR 87, 11, 15), specs/README, CLAUDE.md, Devlog
- [ ] T010 Einspielen mit `sudo pocket-update` (mit Okay des Nutzers), Datei vorher mit `check` prüfen, volle Anmeldung auf `/broker/`, `pocket-status` prüfen
