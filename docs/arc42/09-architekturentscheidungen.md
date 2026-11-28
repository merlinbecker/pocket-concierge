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
