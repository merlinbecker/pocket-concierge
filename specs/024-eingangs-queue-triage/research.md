# Recherche: Eingangs-Queue mit Triage und Ausgang

## 1. Eigener Dienst statt Modul in pocket-server

**Entscheidung**: `pocket-eingang.service`, Paket `eingang/pocket_eingang/`, Unix-Sockets `rolle.sock` und `web.sock` (wie Kartenverteiler und Broker).

**Begründung**: Der Nutzer will eine eigene Komponente vor dem Concierge. Triage, Benachrichtigung und Aufräumen brauchen einen eigenen Takt; Steuerrechte hängen an der Identität am Socket (cgroup), die ein Modul in pocket-server über HTTP nicht hätte. Sockets statt TCP-Port: nichts zusätzlich an `127.0.0.1`, die Zone aus der Frontdoor ist nicht lokal fälschbar.

**Verworfen**: Tabelle in `pdc.db` (Spec 002 ursprünglich): keine Identität für CLI-Aufrufe, Triage im Webprozess. NATS/Redis: unnötig bei einem Verbraucher (Spec 002, Annahme Speicher).

## 2. Transkription bleibt in pocket-server

**Entscheidung**: pocket-server legt die Aufnahme sofort als `received` ab, transkribiert wie bisher und meldet nach; Wiederaufnahme über `GET /v1/intern/offen`.

**Begründung**: Der Schlüssel des STT-Providers liegt in `server.env` (nur root lesbar, per `EnvironmentFile` an pocket-server). Ein zweiter Dienst mit demselben Schlüssel wäre eine zweite Stelle für ein Geheimnis.

## 3. Triage mit `claude -p` und Haiku

**Entscheidung**: Aufruf wie in [plan.md](plan.md): `--model claude-haiku-5-5`, `--tools ""` (keine Werkzeuge), `--strict-mcp-config` (keine MCP-Server), `--no-session-persistence`, `--system-prompt` (fester Prompt aus `triage_prompt.md`), `--json-schema` (strukturierte Ausgabe), `--output-format json`, Eingabe per stdin. Die Optionen stehen in der Hilfe von Claude Code (Stand 2026-11). Der ganze Befehl ist über `PQE_TRIAGE_CMD` überschreibbar.

**Begründung**: Dasselbe Abo wie die Rollen, keine neue Abhängigkeit (kein API-Schlüssel, kein SDK). Ohne Werkzeuge und mit Schema bleibt die Wirkung auf eine Einordnung begrenzt; eine eingeschleuste Anweisung kann höchstens falsch einordnen.

**Verworfen**: Anthropic-API direkt (eigener Schlüssel, nicht im Abo); Concierge selbst einordnen lassen (teuer, wartet auf Quota); reine Regeln (schlechte Themen; bleiben als Rückfall).

## 4. Getrennte Erfassung des Verbrauchs

**Entscheidung**: Ohne gespeicherte Sitzung gibt es keinen Verlauf unter `~/.claude/projects`. Die JSON-Ausgabe von `claude -p` enthält `usage` und `total_cost_usd`; der Dienst schreibt sie als Zeile in `eingang-triage.jsonl`. `pocket-quota` zählt sie als Rolle `triage` mit Auftragsart `eingang` (gewichtet wie die übrigen, Faktor nach Modellname).

**Begründung**: Spec 003 schätzt aus Verläufen je Rolle; eine eigene Datei hält die Triage getrennt, ohne Verläufe zu erzeugen, die Inhalte enthielten.

## 5. Benachrichtigung statt Wecken

**Entscheidung**: Der Dienst schreibt eine kurze Nachricht per `pocket-inbox --to concierge --from eingang --kind web` (dringend mit `--priority dringend`). Den Rest (Wecken, Quota-Pause) erledigt der Watcher wie bei jeder Inbox (Spec 003). Nicht bei Pause, nicht solange ein Batch offen ist; Sammelfenster wie Spec 002.

**Begründung**: Ein Weg zum Concierge, keine neue Weck-Logik; Quota-Regeln gelten automatisch.

## 6. UI hinter der Frontdoor

**Entscheidung**: Eigener Ort `/eingang/` im Generator (`--eingang-socket`, wie `/broker/`), Zone `public`, Seitenrecht `eingang`, Name reserviert. Ändern von außen nach den Regeln der Frontdoor (Login, Seitenrecht, gleiche Herkunft) plus CSRF-Cookie der Seite.

**Begründung**: `pocket-site --upstream` braucht einen TCP-Port, an dem jeder lokale Prozess ohne Anmeldung läse. Ein Step-up (wie Broker) lohnt bei umkehrbaren Eingriffen nicht (offene Frage 2).

## 7. Geheimnisse

**Entscheidung**: Muster wie im Kartenverteiler (`secrets_scan.py`, Kopie), hier ersetzend statt ablehnend: Eine Eingabe abzulehnen hieße, sie zu verlieren.

## 8. Ausgang statt Meldungsdatei

**Entscheidung**: Tabelle `ausgang` im selben Dienst, CLI `pocket-ausgang`, Import einer Markdown-Datei mit tolerantem Parser. Der Concierge erwähnt nur die Zeile aus `pocket-ausgang kurz`.

**Begründung**: Eine Stelle für alles, was den Nutzer betrifft; die UI zeigt Eingang und Ausgang nebeneinander.
