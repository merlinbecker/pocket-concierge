# 2. Randbedingungen

> Teil der [Architektur nach arc42](README.md).

- **Agent:** Claude Code CLI, angemeldet mit dem Claude-Abo des Nutzers über den offiziellen Login. Gearbeitet wird innerhalb der Abo-Quota (Fünf-Stunden-Fenster, Wochenlimit).
- **Betrieb:** Kleiner Linux-Server, Standard Hetzner Cloud, provisioniert mit Pulumi über einen GitHub-Workflow. Persönliche Werte nur als GitHub-Secrets und -Variablen, weil das Repo öffentlich ist. Der Host-Teil läuft auf jedem Ubuntu-Server, auch auf einem Raspberry Pi.
- **Playdate:** 400×240 Pixel, 1 Bit, WLAN 2,4 GHz, Mikrofon, Lua- und C-API (SDK 2.x). Netzwerk nur bei geöffneter App, kein Push.
- **Even Realities G1:** Monochromes Display in der Brille, Anbindung über das Handy. Apps laufen über MentraOS als Miniapp in der Mentra-App auf dem Handy.
- **Generisch:** Keine persönlichen Daten, Prompts, Hostnamen oder Tokens im Repo. Konfiguration über Umgebungsvariablen und einen privaten Agent-Workspace.
