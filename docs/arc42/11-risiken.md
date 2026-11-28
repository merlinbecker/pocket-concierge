# 11. Risiken und technische Schulden

> Teil der [Architektur nach arc42](README.md).

| Risiko | Auswirkung | Gegenmaßnahme |
| --- | --- | --- |
| Abo-Bedingungen ändern sich | Headless-Betrieb wird anders abgerechnet | Bedingungen beobachten; Agent-Anbindung austauschbar halten |
| Quota reicht nicht | Lange Wartezeiten | Batches, Leerlauf, Wartung mit Budget |
| Agent mit Shell-Zugriff | Schaden im Container | Keine Tokens im Container, Netzwerkregeln, `settings.json` |
| MentraOS-SDK ist Beta | Brillen-Anbindung bricht | Miniapp dünn halten, nur Text und Auswahl |
| Downsampling in Lua zu langsam | Hänger nach der Aufnahme | Schrittweise pro Frame oder in C |
| HTTP-Body-Limits auf dem Playdate | Upload scheitert | Kleine Chunks, Größe empirisch ermitteln |
| Netzwerk nur bei offener App | Kein Hintergrund-Upload | Outbox beim App-Start, Hinweis in der UI |
| Antwort des Concierge dauert (Watcher sammelt ca. 20 s, Quota-Pause) | Web-UI wartet auf der Statuskarte | Statuskarte „An Concierge übergeben“; nichts geht verloren; später Eingangs-Queue (Spec 002) |
| Prompt-Injection über Transkripte und Texte | Concierge führt fremde Anweisungen aus | Zugang nur für freigegebene Logins; Concierge bestätigt Unumkehrbares; Broker (Spec 005) |
| HTTPS-Zertifikate im Tailnet nicht aktiviert | Kein Mikrofon im Browser | Warnung in `setup-host.sh`; Texteingabe geht per HTTP im Tailnet |
| Fehlkonfiguration öffnet die Web-UI (Funnel, offener Port, Allowlist zu weit) | Fremde steuern den Concierge | Bindung an 127.0.0.1, Funnel-Prüfung in `setup-host.sh`, fail-closed bei leerer Allowlist, Gerätetoken |
| Playdate ohne Tailscale erreicht den Server nicht mehr | Playdate-POC im WLAN gesperrt | Zugang für Geräte ohne Tailscale über das Device-Gateway (Spec 004) |
| Mistral ändert Modellnamen oder Formate (Voxtral 2 → 3) | Transkription scheitert | Modell und URL einstellbar (`PDC_VOXTRAL_MODEL`, `PDC_VOXTRAL_URL`), Fehlerkarte statt Absturz |
