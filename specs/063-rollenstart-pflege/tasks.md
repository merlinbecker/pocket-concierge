# Tasks: Rollenstart pflegen

- [x] T001 Befund: Schlüssel in `~/.claude.json` (nur Namen, 2.1.353), Format, Unit-Einstellungen, Weg der Rollen-Repos
- [x] T002 Spec, Plan, Tasks mit Annahmen
- [x] T003 `host/lib/claude_trust.py`: Schlüssel setzen, atomar, Sperre, Fingerabdruck, Warnungen ohne Werte
- [x] T004 `pocket-run`: Aufruf vor dem Start, nie blockierend
- [x] T005 Tests: `test-pocket-run.sh` (gesetzt, Rest gleich, Rechte, unberührt, kaputt, fehlt), `test_claude_trust.py` (Wettlauf, Aufgeben, Symlink, Aufbau, `CLAUDE_CONFIG_DIR`)
- [x] T006 `pocket-status`: Schleife erkennen und zeigen; Test in `test-maintenance.sh` (nachgebautes `systemctl show`)
- [x] T007 Doku: `docs/rollen.md` (Rolle mit eigenem Repo), `docs/bootstrap.md`, arc42 8 und 11, specs/README, CLAUDE.md, Devlog
- [ ] T008 Einspielen mit `sudo pocket-update`, `pocket-status` prüfen
