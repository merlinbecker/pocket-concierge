# Tasks: Netzgrenze

- [x] T001 Befund auf dem Server (Ports, sshd, UFW, Tailscale) und Research mit Quellen (research.md)
- [x] T002 Spec, Plan, Tasks mit Annahmen
- [x] T003 `host/lib/netzgrenze.sh`: Einstellungen, Vorbedingungen, öffentliche SSH-Sitzungen, Sicherung, Einschalten mit `sshd -t`/`sshd -T`, Rückweg, Totmannschalter, Statuszeile
- [x] T004 `host/bin/pocket-netzgrenze`: `status`, `plan`, `an [--probe <s>] [--trotzdem]`, `bestaetigen`, `aus [--totmann]`
- [x] T005 `pocket-status`: Zeile „Netzgrenze“; `setup-host.sh`: Schalter `POCKET_CONCIERGE_NETZGRENZE` (Standard 0, nur einschalten), Hinweis am Ende
- [x] T006 Tests `host/tests/test-netzgrenze.sh` (Attrappen), Schritt in der CI, shellcheck
- [x] T007 Doku: `docs/anleitung-netzgrenze.md` (Rückweg, Test in zweiter Sitzung), arc42 7 und 15, specs/README, CLAUDE.md, Devlog
- [ ] T008 Auf dem Server: `sudo pocket-update`, `sudo pocket-netzgrenze an --probe 300`, Prüfung in zweiter Sitzung, `bestaetigen`
