# 13. Offene Fragen

> Teil der [Architektur nach arc42](README.md).

- Queue-Technik: SQLite zum Start, später NATS JetStream oder Redis Streams?
- Broker selbst bauen oder auf ein bestehendes MCP-Gateway aufsetzen?
- Kann die MentraOS-Miniapp direkt mit dem Gateway sprechen, und nutzt sie besser die Transkription von MentraOS oder schickt sie Audio?
- Welches E-Ink-Display wird die Referenz?
- Erzeugt der Concierge Geräte-Ausgaben und Zusammenfassungen selbst oder über Subagenten (Lagebild, je Gerätetyp)? Im POC selbst (ADR 25); offen, ob das bei mehr Geräten trägt.
- Wie kommen Geräte ohne Tailscale (Playdate, E-Ink) an den Server, wenn der Zugang über Tailscale-Identität läuft? Kandidat: Device-Gateway mit Token je Gerät (Spec 004).
- Reicht die Antwortzeit über Watcher und Inbox, oder braucht der Concierge einen schnelleren Weckweg für Geräte-Eingaben?
