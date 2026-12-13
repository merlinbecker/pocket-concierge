# Feature Specification: MCP-Gateway im Rechte-Broker

**Feature Branch**: `059-mcp-gateway`

**Created**: 2026-12-13

**Status**: gebaut (Einspielen mit `pocket-update` und erste Verbindung stehen aus)

**Input**: Auftrag des Nutzers (13.12.): Der Server soll MCP-Dienste Dritter selbst verbinden, statt sich auf Konnektoren eines Chat-Kontos zu verlassen, die beim Wechsel des Abos neu verbunden werden müssen. Erster Dienst ist ein Diktiergerät-Dienst mit offiziellem MCP-Server (Vorlage „Plaud“), gebaut wird generisch als „MCP-Dienst Dritter“. Tokens liegen nur im Broker (OpenBao); Rollen sprechen das Gateway lokal an; der Broker prüft bei jedem Aufruf Rolle und Rechte und protokolliert.

Betroffene arc42-Kapitel: 5 (Baustein MCP-Gateway), 6 (Abläufe „Rolle ruft Werkzeug“, „Dienst verbinden“), 7 (Rollen-Unit), 8 (Geheimnisse), 9 (ADR 85), 11 (Risiken), 12, 13.

## Befunde (13.12.)

- Endpunkt `https://mcp.plaud.ai/mcp`, Bearer im Header. OAuth-Metadaten unter `/.well-known/oauth-authorization-server` (Issuer mit Schrägstrich am Ende; `/authorize`, `/token`, `/register`, `/revoke`; nur Code-Flow mit PKCE S256; Grants `authorization_code`, `refresh_token`; Client-Authentisierung `client_secret_basic`, `client_secret_post`, `none`; keine Scopes) und `/.well-known/oauth-protected-resource`.
- Dynamische Registrierung als öffentlicher Client mit einer https-Rückruf-Adresse auf dem eigenen Tailnet-Host unter `/broker/…` wurde angenommen; `/authorize` leitet damit zur Anmeldung weiter. Die `client_id` ist ein signiertes, zustandsloses Token.
- Werkzeuge: `list_files`, `get_file`, `get_note`, `get_transcript`, `get_current_user` (lesend), `login`, `logout` (`logout` widerruft die Freigabe beim Dienst).

## User Scenarios & Testing

### User Story 0 – Offene Anfrage „verbinden“ aus der Konfiguration (P1, Ergänzung des Nutzers vom 13.12.)

Nach dem Einspielen liegt auf `/broker/` eine offene Anfrage „Plaud verbinden“ mit vorbereiteten Freigaben (zwei Rollen, nur lesende Werkzeuge). Der Nutzer klickt „Verbinden“, meldet sich beim Dienst an und bestätigt; das Token landet direkt im Broker, und die vorbereiteten Freigaben (abwählbar) gelten im selben Schritt. Er kopiert nichts, trägt nichts in Dateien ein und fasst keine Rolle an: `.mcp.json` entsteht beim Start der Rolle, und die betroffenen Rollen werden neu gestartet, sobald sie frei sind.

Die Rollennamen stehen nicht im Repo: Die Vorgabe kommt aus der Konfiguration des Servers, `POCKET_CONCIERGE_MCP_VORSCHLAG="<dienst>:<rolle>[,<rolle>…][:lesen]"` in `pocket-concierge.env` (mehrere Einträge durch `;`), `setup-host.sh` schreibt sie als `PKB_MCP_VORSCHLAG` in `broker.env`, der Broker legt beim Start daraus die Anfrage an.

**Acceptance**:
1. **Given** der Vorschlag in der Konfiguration, **When** der Broker (mehrmals) startet, **Then** gibt es genau einen MCP-Dienst und eine offene Anfrage, und der Concierge bekommt genau einen Hinweis.
2. **Given** der Dienst ist schon verbunden, **When** der Broker startet, **Then** entsteht keine Anfrage.
3. **Given** die offene Anfrage, **When** der Nutzer eine Rolle abwählt und verbindet, **Then** entstehen nach dem Rückruf nur die gewählten Freigaben (Dauer wie gewählt, Vorgabe bis Widerruf), die Anfrage ist erledigt, und für die freigegebene Rolle liegt ein Neustart-Auftrag im Spool.
4. **Given** der Nutzer lehnt die Anfrage ab, **When** der Broker mit derselben Konfiguration neu startet, **Then** kommt sie nicht wieder; eine geänderte Konfiguration erzeugt eine neue.

### User Story 1 – Dienst verbinden (P1)

Der Eigentümer öffnet `/broker/`, Bereich „MCP-Dienste“, wählt die Vorlage „Plaud“ (Name und Server-URL vorbelegt) und klickt „Anlegen und beim Dienst anmelden“. Der Broker liest die Metadaten, registriert sich, leitet zur Anmeldung beim Dienst weiter; nach der Zustimmung kommt der Browser über `/broker/oauth/rueckruf` zurück, und die Seite zeigt „verbunden als …“, den Ablauf des Tokens und die Werkzeuge des Dienstes.

**Acceptance**:
1. **Given** ein Dienst mit Metadaten nach RFC 9728/8414 und dynamischer Registrierung, **When** verbunden wird, **Then** stehen Client-ID, Access- und Refresh-Token nur im Tresor; Seite, SQLite, Protokoll und Hinweise enthalten sie nicht.
2. **Given** ein falscher, abgelaufener oder schon benutzter `state`, **When** der Rückruf kommt, **Then** wird abgewiesen und nichts gespeichert.
3. **Given** der Dienst lehnt die Rückruf-Adresse der Seite ab, **When** der Eigentümer den Rückfall wählt, **Then** registriert sich der Broker mit einer localhost-Adresse; der Eigentümer meldet sich an und fügt die Adresse aus der Adresszeile ein; danach ist der Dienst verbunden.

### User Story 2 – Rolle ruft ein Werkzeug (P1)

Die Wissens-Rolle hat eine Freigabe „nur lesen“ für den Dienst. Beim Start der Rolle trägt `pocket-mcp einrichten` den Dienst in `.mcp.json` ein und schaltet ihn für Claude Code frei. Claude Code startet `pocket-mcp <dienst>`; die Brücke reicht jede JSON-RPC-Nachricht über den Broker-Socket weiter. `tools/list` zeigt nur die freigegebenen Werkzeuge, `tools/call` auf ein anderes Werkzeug ergibt einen JSON-RPC-Fehler.

**Acceptance**:
1. **Given** eine Freigabe mit `list_files`, **When** die Rolle `logout`, `login`, ein nicht freigegebenes oder ein unbekanntes Werkzeug ruft, **Then** kommt ein JSON-RPC-Fehler, und der Dienst sieht den Aufruf nie.
2. **Given** keine Freigabe, „Alles sperren“ oder ein getrennter Dienst, **When** die Rolle ruft, **Then** kommt ein JSON-RPC-Fehler mit klarer Meldung.
3. **Given** eine Antwort über 20 MB, **When** sie kommt, **Then** bricht der Broker ab und meldet einen Fehler (kein abgeschnittenes JSON).
4. **Given** der Dienst antwortet per SSE, **When** die Rolle ruft, **Then** kommt die passende Antwort zurück, Fortschrittsmeldungen werden verworfen.
5. Jeder Werkzeugaufruf steht im Protokoll mit Rolle, Dienst, Werkzeug, gekürzten Argumenten, Bytes, Dauer und Ergebnis, ohne Antwortinhalt und ohne Token.

### User Story 3 – Token-Pflege (P1)

Das Access-Token läuft ab oder wird abgewiesen. Der Broker erneuert es vor Ablauf bzw. nach 401 einmal und wiederholt den Aufruf; ein rotierter Refresh-Token steht sofort im Tresor. Lehnt der Dienst die Erneuerung ab (`invalid_grant`), zeigt die Seite „neu verbinden nötig“, `pocket-status` meldet es, und der Concierge bekommt genau einen Hinweis.

### User Story 4 – Trennen (P2)

„Trennen“ widerruft beim Dienst (falls er `/revoke` anbietet), löscht die Tokens im Tresor und beendet die Sitzungen. Löschen des Dienstes entzieht zusätzlich alle Freigaben.

### Edge Cases

- Sitzung beim Dienst abgelaufen (404 mit `Mcp-Session-Id`): neu initialisieren mit den Angaben des Clients und einmal wiederholen.
- Nachricht ohne vorheriges `initialize` (Brücke neu gestartet): der Broker baut die Sitzung selbst auf.
- Batches (JSON-Array), kaputtes JSON: JSON-RPC-Fehler. Antworten der Rolle auf Anfragen des Dienstes: verworfen (202).
- `.mcp.json` mit fremden Einträgen, mit fremdem Eintrag gleichen Namens oder kaputt; Broker nicht erreichbar; Freigabe entzogen.

## Requirements

- **FR-001** Typ „MCP-Dienst“ (Tabelle `secrets`, Art `mcp`, plus `mcp_services` für Endpunkte, Zustand, Konto, Ablauf, letzter Fehler, Werkzeugnamen). Anlegen nur auf `/broker/` (`POST /broker/api/mcp`), Name nach den Regeln für Geheimnisse, nicht `einrichten`, `liste`, `status`, `hilfe`; Server-URL nur https.
- **FR-002** Verbinden: Metadaten der geschützten Ressource (`/.well-known/oauth-protected-resource<pfad>`, dann ohne Pfad), Autorisierungsserver (RFC 8414, Rückfall OpenID-Konfiguration), PKCE S256 Pflicht, dynamische Registrierung (öffentlicher Client, sonst `client_secret_post`/`basic`), `state` zufällig, einmalig, 15 Minuten gültig, `resource`-Parameter (RFC 8707) bei Anmeldung und Token-Anfragen. Registrierung wird wiederverwendet, solange Issuer und Rückruf-Adresse gleich bleiben.
- **FR-003** Rückruf-Adresse: `PKB_PUBLIC_URL` + `/broker/oauth/rueckruf`, sonst `https://<Host der Anfrage>/broker/oauth/rueckruf` (der Host kommt über Tailscale und die Frontdoor unverändert an). Rückfall: `PKB_MCP_MANUAL_REDIRECT` (Vorgabe `http://localhost:8199/callback`) und Einfügen der Rückruf-URL (`POST /broker/api/mcp/{name}/code`).
- **FR-004** Tresor: Client-ID, ggf. Client-Secret, Rückruf-Adresse, Access-Token, Refresh-Token, Ablauf unter dem Namen des Dienstes. Nie in SQLite, Dateien, Logs, Antworten an Seite oder Rolle; Antworten des Dienstes werden zusätzlich von Token-Werten bereinigt.
- **FR-005** Erneuerung 120 s vor Ablauf und nach 401 (einmal, nur wenn das abgewiesene Token noch aktuell ist); rotierter Refresh-Token sofort speichern; `invalid_grant` → Tokens löschen (Registrierung bleibt), Zustand `neu-verbinden`, ein Hinweis an den Concierge je Episode.
- **FR-006** Gateway: `POST /v1/mcp/<dienst>` am Rollen-Socket, Identität per SO_PEERCRED/cgroup. Je Nachricht ein POST an den Dienst (Streamable HTTP, `Accept: application/json, text/event-stream`, `Mcp-Session-Id`, `MCP-Protocol-Version`), Bearer eingesetzt. Eigene Sitzungs-ID des Brokers (`X-PKB-MCP-Session`) je Rolle und Dienst, 24 h Leerlauf.
- **FR-007** Filter: Freigabe (Modus `mcp`) nennt erlaubte Werkzeuge; `tools/list` nur diese, `tools/call` nur diese; `login`/`logout` nie (auch nicht freigebbar); erlaubt sind sonst nur `initialize`, `ping`, `notifications/*`; `resources/*`, `prompts/*`, `completion/*` u. a. gesperrt, die Fähigkeiten `resources`, `prompts`, `completions` werden aus der `initialize`-Antwort entfernt.
- **FR-008** Grenzen: Antwort höchstens `PKB_MCP_MAX_MB` (Vorgabe 20), Zeit `PKB_MCP_TIMEOUT` (Vorgabe 120 s), Anfrage der Rolle höchstens 1 MB, 120 Aufrufe je Minute, Rolle und Dienst.
- **FR-009** Freigaben nur durch den Eigentümer auf `/broker/` (Tor wie bisher), Dauer wie bisher, ins Protokoll mit Werkzeugliste. Vorbelegung „nur lesen“ aus der Vorlage. Eine Anfrage einer Rolle (`pocket-secret request <dienst>`) wird beim Freigeben mit dieser Vorbelegung angelegt. Bei neuer Freigabe ein Hinweis an den Concierge (wirkt nach Neustart der Rolle).
- **FR-010** Protokoll: Ereignis `mcp-aufruf` je `tools/call` und je Ablehnung (Rolle, Dienst, `tools/call <werkzeug>`, Ergebnis, Bytes der Antwort an die Rolle, Dauer in ms und Argumente gekürzt auf 120 Zeichen), dazu `mcp-sitzung`, `mcp-dienst-angelegt`, `mcp-registriert`, `mcp-verbinden`, `mcp-verbunden`, `mcp-erneuert`, `mcp-neu-verbinden`, `mcp-geprüft`, `mcp-getrennt`. Keine Antwortinhalte, keine Tokens. Aufbewahrung `PKB_AUDIT_DAYS` (Vorgabe 90).
- **FR-011** `pocket-mcp <dienst>` (Python, Standardbibliothek, `python3 -I`): stdio-Brücke, Fehler als JSON-RPC-Fehler (Broker nicht erreichbar: -32000). `pocket-mcp liste`. `pocket-mcp einrichten [--dir D] [--warte s]` bzw. als root `--rolle R --dir D` (schreibt als Eigentümer des Verzeichnisses).
- **FR-012** `.mcp.json`: nur eigene Einträge (`{"command": "pocket-mcp", "args": ["<dienst>"]}`, erkannt am Befehl), veraltete eigene entfernen, fremde nie anfassen, fremder Eintrag gleichen Namens bleibt; `.claude/settings.local.json`: eigene Namen in `enabledMcpjsonServers`, entfernte heraus, sonst nichts ändern. Idempotent (keine Schreibzugriffe ohne Änderung). Broker nicht erreichbar oder Datei kaputt: nichts ändern.
- **FR-013** Aufruf beim Start jeder Rolle (`ExecStartPre=-…pocket-mcp einrichten --warte 5` in `pocket-role@.service`, Fehler verhindern den Start nicht) und bei `pocket-update` (`setup-host.sh`, je Rolle).
- **FR-014** `pocket-status`: Zeile „MCP: n von m Dienst(en) verbunden[, NEU VERBINDEN nötig: k]“, nur Anzahlen.
- **FR-015** Keine neue Python-Abhängigkeit (httpx ist im Broker vorhanden).
- **FR-016** Offene Anfrage aus der Konfiguration: `POCKET_CONCIERGE_MCP_VORSCHLAG` → `PKB_MCP_VORSCHLAG` (nur Zeichen `a–z A–Z 0–9 , : ; + _ . -` und Leerzeichen). Format je Eintrag `<dienst>:<rolle>[,<rolle>…][:lesen|<werkzeug>+<werkzeug>…]`, `lesen` = Lese-Werkzeuge der Vorlage (Vorgabe). Der Dienst muss eine Vorlage oder schon angelegt sein. Beim Start legt der Broker fehlende Dienste aus der Vorlage an und die Anfrage idempotent (Spalte `mcp_services.proposal`); nicht, wenn verbunden oder genau dieser Vorschlag abgelehnt wurde (`dismissed`); Vorschläge, die nicht mehr konfiguriert sind, verschwinden. Neuer oder geänderter Vorschlag: Protokoll `mcp-vorschlag` und ein Hinweis an den Concierge.
- **FR-017** Bestätigen in einem Schritt: `POST /broker/api/mcp/{name}/connect` mit `grants` (`[{identity, tools}]`) und `duration`; geprüft vor der Weiterleitung, angelegt erst nach erfolgreichem Rückruf. Ablehnen: `POST /broker/api/mcp/{name}/dismiss`. Die Anfrage erscheint in „Offene Anfragen“ und als Karte im Bereich „MCP-Dienste“; `pocket-status` nennt sie.
- **FR-018** Neustart der Rollen ohne Handarbeit: Jede MCP-Freigabe für eine Rolle legt eine Marke `rolle-neustart--<rolle>` in den Spool; `pocket-broker spool` (root) startet dafür `systemd-run --unit=pocket-role-neustart-<rolle> pocket-maintenance restart-idle <rolle>`, das die Rolle wie die Nachtwartung nur im Leerlauf neu startet (höchstens 6 × 10 min Warten; sonst übernimmt sie den neuen Stand beim nächsten Start). Nur Rollen aus `PKB_ROLES`.

## Annahmen

- **Ressourcen und Prompts gesperrt:** Der erste Dienst bietet keine an; wer sie braucht, bekommt sie später mit eigener Freigabe. Fortschritts- und Log-Meldungen des Dienstes sowie Anfragen des Dienstes an den Client (Sampling, Elicitation) reicht das Gateway nicht weiter; der GET-Strom für Server-Meldungen wird nicht geöffnet.
- **Protokoll-Aufbewahrung:** Der Broker kürzte das Protokoll schon nach 90 Tagen (`audit_days`); neu ist nur, dass sich das mit `PKB_AUDIT_DAYS` einstellen lässt (7 bis 3650, Vorgabe 90). Es gilt für alle Einträge, weil das Protokoll eine Hash-Kette ist und nur am Stück vorne gekürzt werden kann.
- **Freigabe-Modus:** eigener Modus `mcp` (statt `use` mit Liste), damit HTTP-Zugänge und MCP-Dienste nie verwechselt werden. Die Werkzeugliste steht in der neuen Spalte `grants.tools`.
- **Claude Code und Projekt-Server:** Server aus `.mcp.json` brauchen eine Zustimmung; `enabledMcpjsonServers` in `.claude/settings.local.json` der Rolle gibt genau die eigenen frei, ohne `enableAllProjectMcpServers` (das würde fremde Einträge mit freischalten). Neue Einträge wirken erst nach einem Neustart der Rolle; `pocket-update` startet Rollen nicht neu.
- **Rolle erkennen:** wie beim HTTP-Proxy über SO_PEERCRED und cgroup; `pocket-mcp` läuft als Kindprozess von Claude Code in der cgroup der Rolle. Unter H0 (Rollen mit sudo) ist die Trennung organisatorisch, wie bei allen Broker-Geheimnissen.
- **Abfrage für fremde Rollen** (`GET /v1/mcp?rolle=`) nur für root (uid 0), weil `pocket-update` aus der cgroup einer Rolle heraus laufen kann und die Identität dann nicht `admin` ist.
- **Rückruf über den Browser:** Der Rückruf kommt im Browser des Nutzers an, nicht beim Dienst; der Tailnet-Host reicht, nach außen muss nichts offen sein. Weil das Cookie der Seite `SameSite=Strict` ist, kommt der Rückruf ohne Sitzung an; geschützt ist er durch das Tor (Zone, Login) und den einmaligen `state`. Mit H1 von außen wird er abgewiesen (dort nur ansehen).
- **Konto-Anzeige:** Nennt die Vorlage ein Werkzeug dafür (`get_current_user`), ruft der Broker es nach dem Verbinden und bei „Prüfen“ selbst auf und zeigt E-Mail oder Namen. Das steht nur in der Datenbank des Brokers.
- **Neustart statt Nachladen:** Claude Code liest `.mcp.json` nur beim Start. Ein Neustart im Leerlauf (wie bei Updates in der Nachtwartung) ist der einzige Weg ohne Handarbeit; laufende Arbeit wird nicht unterbrochen, der Verlauf geht mit `--continue` weiter.
- **Kein Befehl `pocket-broker mcp-vorschlag`:** Die Konfiguration plus `sudo pocket-update` (startet den Broker neu) reicht und hält die Vorgabe an einer Stelle; ein zweiter Weg wäre eine zweite Wahrheit.
- **Kein Test gegen den echten Dienst:** Tests und Code-Läufe nutzen eine Attrappe im Prozess; die erste echte Verbindung macht der Nutzer nach dem Einspielen.

## Success Criteria

- Alle Szenarien oben laufen als Tests (`broker/tests/test_mcp.py`, `broker/tests/test_mcp_bridge.py`, `host/tests/test-broker.sh`), alle bestehenden Tests bleiben grün.
- Nach dem Einspielen: Dienst auf `/broker/` verbunden, Freigabe für eine Rolle, nach deren Neustart liefert `list_files` Ergebnisse, und der Aufruf steht im Protokoll.
