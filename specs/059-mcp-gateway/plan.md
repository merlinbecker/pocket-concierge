# Implementation Plan: MCP-Gateway im Rechte-Broker

**Branch**: `059-mcp-gateway` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

## Summary

Neues Modul `broker/pocket_broker/mcp.py` (`Gateway`) mit OAuth-Client (Discovery nach RFC 9728/8414, dynamische Registrierung, PKCE S256, `state`, Code-Tausch, Erneuerung mit Rotation, Widerruf) und MCP-Weiterleitung (Streamable HTTP, JSON oder SSE, Sitzungen, Werkzeug-Filter, Grenzen, Protokoll). Der Broker bekommt den Freigabe-Modus `mcp` mit Werkzeugliste (`grants.tools`), die Rollen-Schnittstelle `GET /v1/mcp` und `POST /v1/mcp/<dienst>`, die Seite einen Bereich „MCP-Dienste“ mit offener Anfrage aus der Konfiguration. Auf dem Host kommen `pocket-mcp` (stdio-Brücke, `einrichten`, `liste`), ein `ExecStartPre` in der Rollen-Unit, ein Abgleich in `setup-host.sh`, der Neustart im Leerlauf (`pocket-maintenance restart-idle`, angestoßen über den Spool) und eine Zeile in `pocket-status` dazu.

## Constitution Check

- I. Generisch und öffentlich: Vorlage nur mit öffentlicher Server-URL; Rollennamen der Instanz nur in `pocket-concierge.env` (`POCKET_CONCIERGE_MCP_VORSCHLAG`), Doku mit Platzhaltern. ✔
- IV. Host idempotent: `pocket-mcp einrichten` schreibt nur bei Änderung, Broker legt Vorschläge idempotent an, `broker.env` ohne Zeile, wenn nichts gesetzt ist. `shellcheck` für neue/angepasste Skripte (CI). ✔
- V. Testbar ohne echte Abhängigkeiten: Dienst als httpx-MockTransport-Attrappe (OAuth + MCP), Tresor als Attrappe, echter Rollen-Socket und echte Brücke als Unterprozess; Host-Tests mit Attrappen für `systemd-run`, `systemctl`, `tmux`. Kein Netz, keine Verbindung zum echten Dienst. ✔
- VI. Externe Tools nur über den Broker: genau das ist der Zweck. ✔
- VII. arc42 im selben PR: Kapitel 5, 6, 7, 8, 9 (ADR 85), 11, 12, 13. ✔

## Entscheidungen

1. **Gateway im Broker, kein eigener Dienst.** Tresor, Rollenerkennung, Freigaben, Protokoll und Seite gibt es dort schon; ein eigener Dienst wäre ein zweiter Ort für Tokens. (ADR 85)
2. **stdio-Brücke statt HTTP auf localhost.** Am Unix-Socket erkennt der Broker die Rolle sicher (SO_PEERCRED + cgroup); jeder MCP-Client kann stdio; `.mcp.json` enthält kein Geheimnis. Die Brücke schickt je Nachricht eine Anfrage; `initialize` und alles vor der ersten Sitzung der Reihe nach, danach parallel (Threads).
3. **Je Nachricht ein POST, kein durchgereichter Strom.** Der Broker liest die Antwort (JSON oder SSE) bis zur passenden ID und gibt genau eine JSON-Zeile zurück. Das hält Filter, Größenlimit und Bereinigung einfach; Fortschrittsmeldungen gehen verloren (Annahme der Spec).
4. **Eigene Sitzungs-ID des Brokers** statt der des Dienstes an die Rolle: Die Sitzung hängt an Rolle und Dienst; geht sie beim Dienst verloren (404), baut der Broker sie mit den gespeicherten `initialize`-Angaben neu auf.
5. **Filter als Positivliste in der Freigabe**: neue Werkzeuge des Dienstes sind gesperrt, bis der Nutzer sie freigibt; `login`/`logout` sind fest gesperrt.
6. **Freigabe-Modus `mcp`** statt `use`: verhindert Verwechslung mit HTTP-Zugängen; Spalte `grants.tools` per `ALTER TABLE` für bestehende Datenbanken.
7. **Rückruf-Adresse aus dem Host der Anfrage** (oder `PKB_PUBLIC_URL`): Tailscale und Frontdoor reichen `Host` unverändert durch, eine eigene Einstellung ist nicht nötig. Der Rückruf ist ein GET hinter dem Tor; Schutz durch einmaligen `state` (Cookie `SameSite=Strict` kommt bei der Weiterleitung nicht mit).
8. **Offene Anfrage aus der Konfiguration** (Ergänzung des Nutzers): `PKB_MCP_VORSCHLAG` beim Start des Brokers; `pocket-update` startet den Broker ohnehin neu. Freigaben der Anfrage werden vor der Weiterleitung geprüft, im `pending` des `state` gehalten und erst nach erfolgreichem Code-Tausch angelegt, damit nichts halb entsteht.
9. **Neustart der Rollen über den Spool:** Der Broker hat keine Rechte an Units; root (Spool) startet `pocket-maintenance restart-idle` als eigene, kurzlebige Unit (`systemd-run`), die die bewährte Leerlauf-Erkennung der Nachtwartung nutzt und den Spool nicht blockiert.
10. **Keine neue Abhängigkeit:** httpx ist im Broker; die Brücke nutzt nur die Standardbibliothek.

## Betroffene Dateien

`broker/pocket_broker/{mcp.py (neu), core.py, store.py, config.py, web.py, roleapi.py, serve.py}`, `broker/pocket_broker/static/{index.html, app.js, mcp.js (neu), style.css}`, `broker/tests/{mcp_fakes.py, test_mcp.py, test_mcp_bridge.py}` (neu), `host/lib/pocket_mcp.py`, `host/bin/pocket-mcp` (neu), `host/bin/{pocket-broker, pocket-maintenance}`, `host/lib/broker.sh`, `host/setup-host.sh`, `host/systemd/pocket-role@.service`, `host/tests/{test-broker.sh, test-maintenance.sh}`, `.github/workflows/broker.yml`, Doku (`docs/anleitung-mcp.md` neu, `docs/anleitung-broker.md`, `docs/rollen.md`, arc42, Devlog), `specs/README.md`, `CLAUDE.md`.
