# Tasks: MCP-Gateway im Rechte-Broker

- [x] T001 Spec, Plan, Tasks mit Annahmen
- [x] T002 `mcp.py`: Vorlagen, Tabelle `mcp_services`, Anlegen, Discovery (RFC 9728/8414), DCR, PKCE, `state`, Code-Tausch, Tokens nur im Tresor
- [x] T003 Erneuerung vor Ablauf und nach 401 (nur wenn das abgewiesene Token aktuell ist), Rotation, `invalid_grant` → neu verbinden + ein Hinweis, Trennen mit Widerruf
- [x] T004 Weiterleitung: Streamable HTTP (JSON, SSE), Sitzungen, Neuaufbau nach 404, Filter `tools/list`/`tools/call`, Sperren (`login`/`logout`, Ressourcen, Prompts), Grenzen, Bereinigung, Protokoll
- [x] T005 `core.py`/`store.py`: Modus `mcp`, `grants.tools` (Migration), `_check_tools`, Anfragen von Rollen mit Vorbelegung, Löschen, Status; `config.py`: `PKB_AUDIT_DAYS`, `PKB_MCP_*`, `PKB_PUBLIC_URL`, `PKB_MCP_VORSCHLAG`
- [x] T006 `roleapi.py`: `GET /v1/mcp` (root: `?rolle=`), `POST /v1/mcp/<dienst>`; `web.py`: Endpunkte `mcp`, `connect`, `code`, `check`, `disconnect`, `dismiss`, Rückruf `/broker/oauth/rueckruf`, Freigaben mit Werkzeugen
- [x] T007 Seite: Bereich „MCP-Dienste“ (verbinden, Zustand, neu verbinden, prüfen, trennen, Freigaben mit Werkzeug-Auswahl, Rückfall versteckt)
- [x] T008 `pocket-mcp` (Brücke, `liste`, `einrichten` mit `.mcp.json` und `enabledMcpjsonServers`), `ExecStartPre` in der Rollen-Unit, Abgleich in `setup-host.sh`
- [x] T009 `pocket-status`: Zeile `MCP:`
- [x] T010 Ergänzung: offene Anfrage aus `POCKET_CONCIERGE_MCP_VORSCHLAG` (idempotent, nicht wenn verbunden, ablehnbar), Bestätigen mit Freigaben in einem Schritt
- [x] T011 Ergänzung: Neustart der Rollen ohne Handarbeit (Spool-Marke → `systemd-run pocket-maintenance restart-idle`)
- [x] T012 Tests: `broker/tests/test_mcp.py`, `test_mcp_bridge.py`, `host/tests/test-broker.sh`, `host/tests/test-maintenance.sh`
- [x] T013 Doku: Anleitung MCP, Anleitung Broker, Rollen, arc42 (5, 6, 7, 8, 9, 11, 12, 13), specs/README, CLAUDE.md, Devlog
- [ ] T014 Einspielen mit `sudo pocket-update` (mit Okay des Nutzers), `POCKET_CONCIERGE_MCP_VORSCHLAG` setzen, auf `/broker/` verbinden, `list_files` aus einer Rolle prüfen
