# 11. Risiken und technische Schulden

> Teil der [Architektur nach arc42](README.md).

| Risiko | Auswirkung | Gegenmaßnahme |
| --- | --- | --- |
| Abo-Bedingungen ändern sich | Headless-Betrieb wird anders abgerechnet | Bedingungen beobachten; Agent-Anbindung austauschbar halten |
| Quota reicht nicht | Lange Wartezeiten, Wochenlimit legt alle Rollen für Tage still | Pause bis zum echten Reset statt Fehlversuchen, geordnetes Wecken, Warnung ab 80 %, Sparbetrieb ab 95 %, Budget der Nachtwartung, Statistik zum Optimieren (Spec 003) |
| Format des Limit-Eintrags im Verlauf oder Wortlaut der Meldung ändert sich (nicht dokumentiert) | Limit unerkannt, wiederholte Weckversuche | Drei Stufen (Verlauf, Terminal, pauschal); Muster einstellbar; Verdacht „geweckt, aber keine Reaktion“ geht an den Concierge; Tests mit mehreren Wortlauten |
| Keine Statuszeilen-Daten (eigene Statuszeile, kein Abo-Konto, Format geändert) | Keine Stufen, keine Warnung vor dem Wochenlimit | „nicht verfügbar“ statt geschätzter Prozente; Pause und Weitermachen funktionieren allein mit der Limit-Meldung |
| Schätzung aus Token-Zahlen weicht von der Abo-Rechnung ab | Falsche Schlüsse beim Optimieren | Nur Anteile, überall als Schätzung gekennzeichnet; Gewichte einstellbar |
| Agent mit Shell-Zugriff | Schaden im Container | Keine Tokens im Container, Netzwerkregeln, `settings.json` |
| MentraOS-SDK ist Beta | Brillen-Anbindung bricht | Miniapp dünn halten, nur Text und Auswahl |
| Downsampling in Lua zu langsam | Hänger nach der Aufnahme | Schrittweise pro Frame oder in C |
| HTTP-Body-Limits auf dem Playdate | Upload scheitert | Kleine Chunks, Größe empirisch ermitteln |
| Netzwerk nur bei offener App | Kein Hintergrund-Upload | Outbox beim App-Start, Hinweis in der UI |
| Antwort des Concierge dauert (Watcher sammelt ca. 20 s, Quota-Pause) | Web-UI wartet auf der Statuskarte | Statuskarte „An Concierge übergeben“; nichts geht verloren; später Eingangs-Queue (Spec 002) |
| Prompt-Injection über Transkripte und Texte | Concierge führt fremde Anweisungen aus | Zugang nur für freigegebene Logins; Concierge bestätigt Unumkehrbares; Broker (Spec 005) |
| HTTPS-Zertifikate im Tailnet nicht aktiviert | Kein Mikrofon im Browser | Warnung in `setup-host.sh`; Texteingabe geht per HTTP im Tailnet |
| Fehlkonfiguration öffnet mehr als die Web-UI (Funnel auf den privaten Port, offener Port, Allowlist zu weit) | Fremde steuern den Concierge | Bindung an 127.0.0.1, eigener öffentlicher Socket nur mit Web-UI, Funnel-Prüfung in `setup-host.sh` (hält den Dienst an), fail-closed bei leerer Allowlist und fehlendem Passwort |
| Öffentliche Adresse der Web-UI (Funnel) | Scans, Login-Versuche, Last | Nur Web-UI, 404 für alles andere; Bremse je Quelle und gesamt; Prüfungen nacheinander; standardmäßig aus |
| DNS-Name des Servers in den Certificate-Transparency-Logs | Name und Tailnet-Domain öffentlich auffindbar | Gerätename ohne Persönliches wählen; Adresse nie ins Repo |
| Durchprobieren des Passworts | Zugriff auf den Concierge | 24 Zufallszeichen (rund 143 Bit), argon2id, 5 Versuche pro Minute je Quelle mit wachsender Sperre, 30 pro Minute insgesamt; Neusetzen und „alle Sitzungen beenden“ per `pocket-web-password` |
| Sperre trifft den Nutzer im geteilten Netz (gleiche Absenderadresse wie ein Angreifer) | Kein Login vom Rechner für eine Weile | Bestehende Sitzung, Login im Tailnet am Handy, `pocket-web-password --unlock` über den Concierge |
| Absenderadresse und `Tailscale-Funnel-Request` sind nicht in der Tailscale-KB dokumentiert (nur im Quellcode) | Bremse je Quelle wirkungslos, wenn Tailscale das ändert | Rückfall: eine gemeinsame Quelle plus Gesamtbremse; Zonentrennung hängt am Socket-Port, nicht an Kopfzeilen |
| Gestohlenes Sitzungs-Cookie | Zugriff bis zum Ablauf | HttpOnly, Secure, SameSite=Strict, feste Laufzeit, Abmelden und „alle beenden“ |
| Playdate ohne Tailscale erreicht den Server nicht mehr | Playdate-POC im WLAN gesperrt | Zugang für Geräte ohne Tailscale über das Device-Gateway (Spec 004) |
| Mistral ändert Modellnamen oder Formate (Voxtral 2 → 3) | Transkription scheitert | Modell und URL einstellbar (`PDC_VOXTRAL_MODEL`, `PDC_VOXTRAL_URL`), Fehlerkarte statt Absturz |
| Erinnerung doppelt oder gar nicht (Absturz zwischen Auftrag und Zustand, Server nicht erreichbar) | Nutzer wird zweimal oder zu spät erinnert | Zustand erst nach geschriebenem Auftrag (lieber doppelt, Concierge erkennt Kennung und Vorkommen); gleicher Kartenschlüssel zeigt nur eine Karte; Rückfallkarte wird jede Minute erneut versucht; Tests mit Attrappen |
| Zeitzone oder Sommerzeit falsch (Server UTC) | Erinnerung zur falschen Stunde | Alle Umrechnungen mit `POCKET_CONCIERGE_TZ`, Wiederholung über Datum und Ortszeit statt „+24 Stunden“; Tests über die Umstellung; ungültige Zeitzone fällt laut auf `Europe/Berlin` zurück |
| `pocket-inbox` schlägt dauerhaft fehl (Inbox des Concierge fehlt) | Erinnerung bleibt geplant, auch keine Rückfallkarte | Protokolleintrag jede Minute; `pocket-status` zeigt die offene Erinnerung; Inbox legt `setup-host.sh` an |
| Playdate-Lader weicht vom Web-Leser ab (UTF-8 in der `.fnt`, Transparenz, Zellreihenfolge) | Schrift oder Tiles erscheinen auf dem Playdate falsch | Format nach SDK-Doku (Spec 010, research.md); Konverter kann Nicht-ASCII als `U+xxxx` schreiben; vor dem Playdate-Client mit SDK und Hardware prüfen |
| Lizenz der Schrift (OFL, reservierter Name „Terminus Font“) | Verstoß bei Weitergabe | Eigener Name `pocket-8x16`, OFL-Text und Herkunft in `assets/fonts/` |
| Kaputte oder graue PNG nach dem Zeichnen | Web-UI zeigt Lücken oder Ersatzzeichen | `check.py` mit klaren Meldungen, auch in der CI; Schwellwert im Renderer als Sicherung; Meldung auf dem Display, wenn Assets fehlen |
| Zeichen außerhalb der Schrift (Emojis, seltene Sprachen) | Text teilweise als Ersatzzeichen | Akzente fallen auf den Grundbuchstaben zurück; Regel für den Agenten in der Karten-DSL; Schrift erweiterbar |
| Alle Seiten der Frontdoor teilen sich eine Herkunft (Spec 011) | Eine fehlerhafte oder bösartige Seite kann im Browser des Nutzers die Web-UI des Concierge bedienen (gleiche Herkunft, Cookie wird mitgeschickt) | Nur Seiten der eigenen Rollen anmelden, nur root darf anmelden; lokale Dienste sehen das Cookie nicht; später eigene Subdomains je Seite (Kapitel 13) |
| Frontdoor liest als Pocket-Benutzer im Home (Zugangsdaten von Claude Code, Schlüssel) | Fehlkonfiguration könnte Dateien ausliefern | Ziel nur unterhalb des Homes, nie in versteckten Ordnern, Symlinks unterhalb nicht verfolgt, keine Dotfiles, kein Directory-Listing, Prüfung beim Anmelden und beim Erzeugen; nur mit Login; Tests in CI |
| Kaputte Seitendatei oder Konfiguration | Frontdoor startet nicht, alle Seiten weg | Ungültige Seiten werden übersprungen, `nginx -t` vor dem Übernehmen, alte Konfiguration bleibt; ohne Frontdoor zeigen Serve und Funnel direkt auf pocket-server |
| Neues Paket nginx | Weitere Angriffsfläche, Standardseite auf Port 80 | Systemdienst vor der Installation maskiert, eigene Instanz nur an 127.0.0.1, ohne root, `ProtectSystem=strict`; Updates über das Ubuntu-Archiv |
| Zwei Renderer für das Profil `picpak-400x300` (Web-Vorschau und Server-PNG, Spec 014) laufen auseinander | Vorschau zeigt etwas anderes als der Rahmen | Referenzbilder in `server/tests/fixtures/picpak/`, die pytest und der node-Test pixelgenau prüfen (CI); Hinweis in beiden Dateien; neue Zeichenmittel (z. B. Bögen) im Profil vermeiden oder in beiden Renderern und der Canvas-Nachbildung ergänzen |
| Concierge schickt weiter nur 3 Einträge je Liste (bestehende Anweisung der Rolle) | Bilderrahmen zeigt 3 + 3 statt bis zu 9 Zeilen | Vorlage und Karten-DSL empfehlen bis zu 6; bestehende `CLAUDE.md` der Rolle passt der Nutzer bzw. der Concierge selbst an |
