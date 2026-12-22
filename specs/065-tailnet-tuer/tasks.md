# Tasks: Tailnet-Tür nicht fälschbar

- [x] T001 Recherche: Unix-Ziele in tailscale 1.104 (Hilfe, Quelltext), Kopfzeilen bei Unix-Zielen und Funnel, Aufrufer der lokalen Ports
- [x] T002 Spec, Research, Plan, Tasks mit Annahmen und Grenzen ohne H1
- [x] T003 `frontdoor.py`: `--tailnet-socket`, `--server-socket`, Host aus `X-Forwarded-Host`, Funnel am Tailnet-Block 404, `Tailscale-App-Capabilities` öffentlich leeren; Generator-Tests mit `nginx -t`
- [x] T004 pocket-server: Socket für die Frontdoor mit Wächter (`serve.py`, `peer.py`), Tailnet nur von dort (`main.py`); Tests
- [x] T005 Broker: `PKB_WEB_PEER` ohne H1; Test
- [x] T006 Host: Schalter, `tailnet-tuer.env`, Units, `pocket-site` stellt nie um, `tailscale serve`/Funnel mit `unix:`-Zielen, Neustarts nur bei Änderung, `pocket-status`; Tests `test-funnel.sh`, `test-pocket-site.sh`
- [x] T007 H1: Vorbedingung prüft Schalter und nur Unix-Ziele; `server/web/` aus der Positivliste; `test-hardening.sh`
- [x] T008 Integrationstest mit echtem nginx und pocket-server (getrennt und gemeinsam, gefälschte Kopfzeilen über TCP)
- [x] T009 Doku: Anleitung mit Umschalten, Prüfliste und Rückweg; arc42 7, 8, 11, 13; Spec 016 Nachtrag; specs/README; CLAUDE.md; Devlog
- [ ] T010 Einspielen mit `sudo pocket-update` (Schalter bleibt 0), dann Umschalten durch den Nutzer mit Prüfliste
- [ ] T011 Danach H1 nach `docs/anleitung-haertung.md`
