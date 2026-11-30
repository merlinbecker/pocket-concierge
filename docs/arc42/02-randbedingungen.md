# 2. Randbedingungen

> Teil der [Architektur nach arc42](README.md).

- **Agent:** Claude Code CLI, angemeldet mit dem Claude-Abo des Nutzers über den offiziellen Login. Gearbeitet wird innerhalb der Abo-Quota (Fünf-Stunden-Fenster, Wochenlimit). Eine dokumentierte Schnittstelle für den Verbrauch gibt es nicht; sicher sind nur die Limit-Meldung (im Terminal und als Eintrag im Gesprächsverlauf mit Reset-Zeit) und die Prozentwerte, die Claude Code einem Statuszeilen-Befehl übergibt. Token-Zahlen aus den Verläufen taugen nur für relative Schätzungen (Spec 003).
- **Betrieb:** Kleiner Linux-Server, Standard Hetzner Cloud, provisioniert mit Pulumi über einen GitHub-Workflow. Persönliche Werte nur als GitHub-Secrets und -Variablen, weil das Repo öffentlich ist. Der Host-Teil läuft auf jedem Ubuntu-Server, auch auf einem Raspberry Pi.
- **Playdate:** 400×240 Pixel, 1 Bit, WLAN 2,4 GHz, Mikrofon, Lua- und C-API (SDK 2.x). Netzwerk nur bei geöffneter App, kein Push.
- **Even Realities G1:** Monochromes Display in der Brille, Anbindung über das Handy. Apps laufen über MentraOS als Miniapp in der Mentra-App auf dem Handy.
- **Generisch:** Keine persönlichen Daten, Prompts, Hostnamen oder Tokens im Repo. Konfiguration über Umgebungsvariablen und einen privaten Agent-Workspace.
- **Zugang:** Tailscale ist der einzige Weg ins Tailnet (`tailscale serve`) und, auf Wunsch, aus dem Internet (`tailscale funnel`). Funnel kann nur die Ports 443, 8443 und 10000, und ein Port hat nur einen Handler; die Identitäts-Kopfzeilen setzt nur `tailscaled`. Öffentliche Anmeldung über eine GitHub OAuth App (`read:user`), weil nur dort die Angabe zur Zwei-Faktor-Anmeldung dokumentiert ist (Spec 015).
- **Geheimnisse:** Werte nur in OpenBao auf demselben Server (Binärdatei mit geprüfter Signatur und Prüfsumme), kein externer Secret Manager (ADR 37).
