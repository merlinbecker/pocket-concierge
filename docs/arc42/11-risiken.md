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
