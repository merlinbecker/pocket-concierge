# 9. Architekturentscheidungen

> Teil der [Architektur nach arc42](README.md).

| ADR | Entscheidung | Begründung |
| --- | --- | --- |
| 1 | Transkription lokal mit Whisper als Standard | Datenschutz |
| 2 | Chunked Upload statt Streaming | Playdate-Netz unzuverlässig, Wiederaufnahme nötig |
| 3 | Polling für Geräte ohne Push-Kanal | Playdate und E-Ink können keinen Push; Web und Brille bekommen Push |
| 4 | Deklarative Karten-DSL | Neue Darstellungen ohne Client-Update |
| 5 | Zuerst Bootstrap in der Cloud mit Remote Control (ersetzt „erst lokaler POC“) | Der laufende Agent baut den Rest selbst; Remote Control braucht keine eingehenden Ports |
| 6 | Downsampling in Lua im POC | Schnell umsetzbar; C nur, wenn zu langsam |
| 7 | Transkription als austauschbarer Provider | Voxtral ist günstig und gut; lokal bleibt Standard |
| 8 | Eigener Linux-Server, Standard Hetzner Cloud, IaC mit Pulumi (ersetzt „Azure-VM“) | Rund ein Viertel der Azure-Kosten; einfache Bedienung; Anbieter in `infra/` austauschbar |
| 9 | Externe Tools nur über einen Rechte- und Tool-Broker | Tokens außerhalb des Agenten; granulare Rechte und Protokoll |
| 10 | Eingangs-Queue vor dem Agenten, asynchrone Batches | Ablegen geht immer; Quota wird geschont |
| 11 | Generische Ansicht plus Geräte-Adapter | Sehr unterschiedliche Geräte ohne Logik im Client |
| 12 | Claude Code mit Abo, keine Überlauf-Abrechnung | Kosten planbar; Quota leer heißt warten bis zum Reset |
| 13 | Remote Control bleibt als Admin-Zugang | Funktioniert unabhängig vom eigenen Gateway; Notfallzugang, wenn eigene Teile kaputt sind |
| 14 | Rollen als getrennte Sitzungen mit Inbox statt Rollenwechsel in einer Sitzung | Saubere Trennung von Kontext, Skills und Regeln; Rollen bleiben einzeln ansprechbar |
| 15 | Concierge als einziger Gesprächspartner | Eine Stelle für Sprache, Ordnen und Verteilen; entspricht dem Intake-Agenten |
| 16 | Wiederanlauf über systemd, Sitzungen mit `--continue` | Alle Rollen kommen nach einem Neustart zurück; Herdr nur als optionale Admin-Ansicht |
| 17 | Persönliche Werte nur in GitHub-Secrets und -Variablen, in Pulumi als Secrets markiert | Repo und Workflow-Logs sind öffentlich |
| 18 | Server wird nach dem Anlegen nicht neu gebaut; Updates per `pocket-update` | Anmeldungen, Sitzungen und Inboxen bleiben erhalten |
| 19 | Web-Kartensimulator vor dem Playdate | Karten und Ablauf schneller iterieren; Server und Karten-DSL werden für den Playdate weiterverwendet |
| 20 | Zugang nur über Tailscale, kein SSH von außen, keine SSH-Schlüssel | Keine IP-Pflege bei wechselnden Anschlüssen; Zugriff von allen eigenen Geräten; Notfall über die Hetzner-Konsole |
| 21 | Rollentypen (Bauen, Wissen, Allgemein) mit Vorlagen; Namen nur auf dem Server | Wiederverwendbare Rollen im öffentlichen Repo, persönliche Namen und Inhalte bleiben privat |
| 22 | Bau-Rolle mit fine-grained PAT und `gh` statt GitHub-MCP | Lokaler Klon für Tests und Commits; PAT auf ausgewählte Repos beschränkt; MCP erst mit dem Broker |
| 23 | Gedächtnis des Concierge als eigenes privates Repo, vom Concierge selbst gepflegt | Häufige kleine Änderungen ohne Umweg über die Bau-Rolle; Verlauf und Sicherung außerhalb des Servers |
| 24 | Nächtliches Wartungsfenster über systemd-Timer; Neustart nur bei neuer Claude-Code-Version und freier Rolle; Reboot durch die Wartung statt durch `unattended-upgrades`; verschiebbar durch den Concierge | Updates wirken ohne Unterbrechung am Tag; eine Verschiebung gilt so für Update, Neustarts und Reboot gleichermaßen |
| 25 | Geräte-Eingaben bearbeitet der laufende Concierge über seine Inbox (`PDC_AGENT=concierge`), Antwort mit `pocket-card` an einen lokalen Endpunkt; kein eigenes `claude -p` im Server | Ein Gesprächspartner mit Gedächtnis und Lagebild; Watcher und Quota-Pause gelten auch für Geräte; Inbox-Protokoll bleibt das einzige Protokoll zwischen Komponenten ([Spec 007](../../specs/007-web-poc/research.md)) |
| 26 | Voxtral über die Mistral-API als Provider `voxtral`; der Browser liefert 16-kHz-PCM über den Chunk-Upload | Günstig und gut; WAV ist das sicherste Format für Mistral und Whisper ohne `ffmpeg`; ein Ingest-Weg für alle Geräte; Audio nur bei ausdrücklicher Konfiguration |
| 27 | Push an die Web-UI per Server-Sent Events mit since-Cursor, gelesen per `fetch` | Eine Richtung reicht, kein Zusatzpaket, Token bleibt im Header, Fortsetzen ist trivial; Rückfall auf Abfrage |
| 28 | Zugang zur Web-UI nur über `tailscale serve` mit Login-Allowlist (`Tailscale-User-Login`), fail-closed, plus Gerätetoken; kein OAuth | Tailscale liefert die Identität schon; OAuth erst, wenn eine UI je öffentlich wird. Präzisiert durch ADR 29 |
| 29 | Passwort-Login und Funnel nur für die Web-UI; OAuth und Passkey später. Eigener lokaler Socket für Funnel (8443 → 8001), Eingang am Socket-Port erkannt; argon2id-Hash, Sitzung im SQLite, CSRF, Bremse je Quelle und gesamt | Der Nutzer hat am Rechner kein Tailscale. Ein Passwort für einen Nutzer ist ohne Fremddienst einfach und mit 143 Bit Zufall sicher genug; die Zonentrennung hängt nicht an Kopfzeilen. Passkey (WebAuthn) als nächster Schritt; OAuth erst bei mehreren Nutzern ([Spec 008](../../specs/008-zugang-von-aussen/research.md)) |
| 30 | Erinnerungen ohne To-do-Dienst: `todos.md` bleibt die Quelle, `pocket-remind` ist nur der Wecker. Zeitgeber als systemd-Timer außerhalb des Modells, Zustellung als dringender Inbox-Auftrag; Rückfallkarte ohne Modell bei Quota-Pause sofort, sonst nach 10 Minuten ohne Übernahme, mit demselben Kartenschlüssel; Antworten (`remind:<id>:<n>:<aktion>`) führt der Server ohne Modell aus | Das Modell kann nicht von selbst aufwachen und soll nicht pollen; eine Erinnerung, die erst nach dem Quota-Reset kommt, ist wertlos. Zustand in Dateien funktioniert ohne Server und übersteht Neustarts ([Spec 009](../../specs/009-erinnerungen/research.md)) |
| 31 | Tiles und Schrift als Dateien im Playdate-Format: Bildtabelle `std-table-16-16.png` (Zelle n = DSL-Tile n) und `.fnt` + `…-table-8-16.png`; Startschrift aus Terminus Font (SIL OFL 1.1) per eigenem Konverter, abgeleiteter Name `pocket-8x16`; Auslieferung an die Web-UI unter `/web/gfx/` mit Sitzung und ETag | Der Nutzer will Icons und Schrift selbst im Pixel-Editor zeichnen und teilen; der Playdate lädt das Format ohne Umwandlung; Terminus deckt Deutsch und typografische Zeichen in 8×16 ab und ist frei lizenziert; `/web/assets/` ist durch Karten-Assets belegt ([Spec 010](../../specs/010-tilemap-und-schrift/research.md)) |
| 32 | Frontdoor mit gemeinsamem Login: eigene nginx-Instanz (Ubuntu-Paket) vor pocket-server, Seiten unter Unterpfaden (`/concierge/`, `/<name>/`), `auth_request` an `/auth/check` in pocket-server, ein Cookie mit `Path=/` je Zone; zwei Listener (8080 Tailnet → 8000, 8081 öffentlich → 8001), Zone am Listener; Seiten per `sites.d` und `pocket-site`, Konfiguration erzeugt und mit `nginx -t` geprüft. Verworfen: Caddy (nicht im Hauptarchiv), Reverse-Proxy in Python (viel eigener Sicherheitscode), systemweites nginx (`www-data`, Standardseite auf Port 80) ([Spec 011](../../specs/011-frontdoor/research.md)) | Rollen bekommen eigene Webseiten, alle sollen mit einem Passwort auch aus dem Internet erreichbar sein. nginx ist erprobt für statische Dateien, SSE und WebSocket, bekommt Sicherheitsupdates, und die Anmelde-Logik bleibt an einer Stelle (`webauth.py`) |
