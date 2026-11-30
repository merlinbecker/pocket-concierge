# 13. Offene Fragen

> Teil der [Architektur nach arc42](README.md).

- Queue-Technik: SQLite zum Start, später NATS JetStream oder Redis Streams?
- Broker (Spec 005, MVP gebaut): Offen: Nutzungsart „lesen“ (E4, Empfehlung: nicht anbieten); Shamir 2 von 3 statt 1 von 1 auf Wunsch (`bao operator rotate-keys`); Auto-Unseal bzw. Entsperren per Passkey-PRF (nur auf Wunsch); Online-Sicherung von OpenBao (`pebbledb` nur bei gestopptem Dienst oder Snapshot); Rotation der AppRole-`secret_id`; Upload-Dienst für den Bilderrahmen (Zeiten, Prüfsumme); Versiegeln über die Seite; eigene AppRole für Dienste nach H1.
- GitHub-Login (Spec 015): Liefert `GET /user` mit `read:user` im Betrieb wirklich `two_factor_authentication`? (Ohne das Feld wird abgelehnt.) Die Credential-Datei liefert der Broker (gebaut, `/etc/pocket-concierge/credentials/pocket-server/github-oauth`); angeschlossen mit Teil B (`PDC_GITHUB_CREDENTIAL_FILE`). Offen: die Probe-Anmeldung auf dem Server. Sitzungsdauer: entschieden, 7 Tage für GitHub-Sitzungen; Passwort-Sitzungen bleiben bis zum Umschalten bei 30.
- Härtung H1 (Spec 016): Name und Umzug der Dienst-Kennung, Folgen für Remote Control und die Claude-Anmeldung, Positivliste für `pocket-update` ohne Rückfrage, erster Katalog privilegierter Aktionen. Braucht pocket-server eine eigene Kennung?
- Kann die MentraOS-Miniapp direkt mit dem Gateway sprechen, und nutzt sie besser die Transkription von MentraOS oder schickt sie Audio?
- Welches E-Ink-Display wird die Referenz?
- Erzeugt der Concierge Geräte-Ausgaben und Zusammenfassungen selbst oder über Subagenten (Lagebild, je Gerätetyp)? Im POC selbst (ADR 25); offen, ob das bei mehr Geräten trägt.
- Wie kommen Geräte ohne Tailscale (Playdate, E-Ink) an den Server, wenn der Zugang über Tailscale-Identität läuft? Kandidat: Device-Gateway mit Token je Gerät (Spec 004).
- Reicht die Antwortzeit über Watcher und Inbox, oder braucht der Concierge einen schnelleren Weckweg für Geräte-Eingaben?
- Passkey (WebAuthn mit Touch ID oder Face ID) für die Web-UI: geklärt (2026-11-30) – Anmeldung über GitHub (Spec 015), Passkey nur als Step-up im Broker (Spec 005).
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
- Tageskarte und Ergebniskarte auf dem Playdate (Spec 013, Karten-DSL 1.3): festes Layout im Lua-Renderer nachbauen; bis dahin zeigt er die Rückfall-`elements`. Dabei prüfen, ob die Meta-Tiles (Ziffern 2×3, Schrägkante 1×4) als `imagetable` mit `drawImage(n)` reichen oder als eigene Bilder schneller sind.
- Idee des Nutzers für den Playdate: zwei Tilemaps, „normal“ (Inhalt: Icons, Kästchen, Ziffern) und „Overlay“ (Rahmen, Markierungen, Hervorhebungen, z. B. Fokus und „nächster Termin“), die übereinander gezeichnet werden, statt zur Laufzeit zu invertieren. Entwurfsentscheidung offen: Im Web bleibt es beim Umfärben (ADR 35); für den Playdate mit SDK und Hardware vergleichen (Zeichenzeit, Speicher, Pflege im Pixel-Editor).
- Tageskarte: Variante „Als Nächstes“ (keine Termine mehr heute → nächste Termine der Woche), Countdown zum nächsten Termin und Auswahlregel für To-dos (Frist, Menschen, geplant, älteste) sind bewusst nicht Teil von Spec 013; bisher wählt der Concierge die drei Einträge selbst.
- Bilderrahmen (Spec 014): Upload über den Rechte-Broker (Spec 005) bauen: PNG 400×300 von `GET /internal/render/picpak` holen und per `PUT` mit Bearer-Token an den Upload-Endpunkt des Bilderrahmen-Dienstes schicken. Offen: Wann (nach jeder neuen Tageskarte, zu festen Zeiten, nur bei geändertem Bild über eine Prüfsumme)? Wie oft holt der Rahmen ein neues Bild ab, und wie lange zeigt er ein altes? *Teilweise beantwortet (Spec 005, research.md 13): nach jeder neuen Tageskarte und zu festen Zeiten, nur bei geänderter Prüfsumme; bei versiegeltem Tresor nur das neueste Bild ausstehend.*
- Bilderrahmen in Farbe: Der Rahmen kann auch Rot und Gelb. Option: Palette-PNG mit vier festen Farben, eine Hervorhebungsfarbe statt Invertieren (z. B. nächster Termin oder heutiger Tag rot, Stempel gelb). Bräuchte eine Farbregel in der DSL bzw. im Profil und eigene Referenzbilder; bisher bewusst nur Schwarz und Weiß.
- Zeigt der Rahmen den Stand an (z. B. „Stand 07:30“ in der Fußzeile), damit ein altes Bild auffällt? Braucht eine Zeitzonen-Regel, die Web-Vorschau und Server gleich anwenden.
- Ersetzt das Profil `picpak-400x300` langfristig das Profil 400×240 im Web, oder bleiben beide? Bisher Standard 400×240, Vorschau per `?profile=picpak`.
