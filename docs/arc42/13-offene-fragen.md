# 13. Offene Fragen

> Teil der [Architektur nach arc42](README.md).

- Queue-Technik: SQLite zum Start, später NATS JetStream oder Redis Streams?
- Broker selbst bauen oder auf ein bestehendes MCP-Gateway aufsetzen?
- Kann die MentraOS-Miniapp direkt mit dem Gateway sprechen, und nutzt sie besser die Transkription von MentraOS oder schickt sie Audio?
- Welches E-Ink-Display wird die Referenz?
- Erzeugt der Concierge Geräte-Ausgaben und Zusammenfassungen selbst oder über Subagenten (Lagebild, je Gerätetyp)? Im POC selbst (ADR 25); offen, ob das bei mehr Geräten trägt.
- Wie kommen Geräte ohne Tailscale (Playdate, E-Ink) an den Server, wenn der Zugang über Tailscale-Identität läuft? Kandidat: Device-Gateway mit Token je Gerät (Spec 004).
- Reicht die Antwortzeit über Watcher und Inbox, oder braucht der Concierge einen schnelleren Weckweg für Geräte-Eingaben?
- Passkey (WebAuthn mit Touch ID oder Face ID) als nächster Schritt für die Web-UI: Ersatz für das Passwort nach dem ersten Login oder zweiter Faktor? Die Sitzungslogik aus Spec 008 ist dafür vorbereitet.
- Ist die Absenderadresse bei Funnel verlässlich? Laut Tailscale-Quellcode ja (das Relay meldet die Adresse des Clients, `X-Forwarded-For`), aber nicht dokumentiert; Rückfall siehe Spec 008, research.md Punkt 4.
- Externer To-do- oder Kalenderdienst für Erinnerungen und Termine: später über den Broker (Spec 005)? Bis dahin nur `todos.md` und `pocket-remind`.
- Weitere Wiederholungsregeln (monatlich, Ausnahmen, Enddatum) für Erinnerungen, wenn der Bedarf entsteht.
- Playdate-Client auf `assets/` umstellen (Tileset als `imagetable`, Schrift `pocket-8x16`): eigene Spec; vorher prüfen, ob der Playdate-Compiler UTF-8 in der `.fnt` und 1-Bit-PNGs mit Transparenz so übernimmt (Spec 010).
- Braucht es weitere Schriftgrößen (z. B. 6×12 für dichte Listen, groß für Zahlen) und echte Proportionalschrift?
- Eigene Subdomains je Seite statt Unterpfaden, damit Seiten getrennte Herkünfte haben (Spec 011, Risiko „gemeinsame Herkunft“)? Bräuchte eigene Zertifikate und Namen außerhalb von Tailscale.
- Rechte je Seite oder weitere Nutzer (z. B. eine Seite für Gäste freigeben)? Bisher gilt ein Login für alle Seiten.
- Verlässliche Verbrauchsquelle: Bleibt der Limit-Eintrag im Verlauf (`quotaLimits.resetsAt`) stabil, und kommt eine dokumentierte Schnittstelle? Bis dahin Statuszeile plus Rückfälle (Spec 003). Wie sieht die Wochen-Meldung im Terminal genau aus (mit Datum)?
- Budgets je Rolle: geklärt, keine (Spec 003, FR-015); nur das Budget der Nachtwartung. Bei Bedarf aus der Statistik ableiten.
- Taugt die Gewichtung der Token (an Preisverhältnisse angelehnt) als Schätzung für die Abo-Quota, oder lässt sie sich mit den Statuszeilen-Werten kalibrieren?
- Playdate-Client auf die Aktionen umstellen (Spec 012, Karten-DSL 1.2): A kurz öffnet bzw. bestätigt das Overlay, B schließt, ▲▼ fokussiert Checklisten-Einträge; dazu `checklist` im Lua-Renderer. Offen: Soll die Kurbel im Overlay die Auswahl bewegen? Erst mit SDK und Hardware prüfen.
