# 8. Querschnittliche Konzepte

> Teil der [Architektur nach arc42](README.md).

## Generische Ansicht

Der Agent beschreibt Ausgaben geräteunabhängig: Titel, eine Kernaussage, optionale Details, auswählbare nächste Schritte, Tagesthemen. Jedes Gerät meldet bei der Registrierung seine Fähigkeiten (Eingabe: Sprache, Text, Auswahl; Ausgabe: HTML, 1-Bit-Karte, Kurztext, Bild). Der passende Adapter kürzt und rendert. Der Playdate nutzt dafür die [Karten-DSL](../karten-dsl.md).

## Anpassbarkeit

| Erweiterungspunkt | Wo | Beispiel |
| --- | --- | --- |
| Neues Gerät | Ausgabe-Adapter im Gateway, Eintrag in der Registry | E-Ink-Display, andere Brille |
| Neues Tool | Im Broker anmelden, Regel setzen | Kalender, To-do-Dienst |
| Neuer Anwendungsfall | Subagent oder Skill im privaten Agent-Workspace | Haushaltsbuch, Lernplan |
| Andere Transkription | Provider-Konfiguration | Whisper lokal, Voxtral |
| Weitere Instanz | Pulumi-Stack mit eigenen Parametern | getrennte Instanzen |

## Rollen und Sitzungen

Der Agent läuft als mehrere Rollen in getrennten Claude-Code-Sitzungen, jede mit eigenem Arbeitsverzeichnis, eigener `CLAUDE.md` und eigener Inbox. Rollen kommunizieren nur über Inboxen. systemd und tmux halten die Sitzungen am Laufen und setzen sie nach einem Neustart fort. Details: [`rollen.md`](../rollen.md).

| Rollentyp | Aufgabe | Zugänge |
| --- | --- | --- |
| Concierge | Annehmen, ordnen, verteilen, Lagebild, Ausgaben für Geräte | keine externen |
| Bauen | Software-Projekte in Git-Repos, mehrere gleichzeitig; baut auch Pocket Concierge weiter | `git`/`gh` mit fine-grained PAT für freigegebene Repos |
| Wissen | Notizen aufnehmen, verknüpfen, verdichten, wiederfinden | Git-Zugang zum Notiz-Repo |
| Allgemein | frei beschreibbar | nach Bedarf |

Rollennamen wählt jede Instanz selbst (`POCKET_CONCIERGE_ROLES`), den Typ legt `POCKET_CONCIERGE_ROLE_TYPES` fest. Der Nutzer spricht unterwegs mit dem Concierge und für gezielte Arbeit direkt mit einer Rolle.

```mermaid
flowchart LR
    N[Nutzer] -->|unterwegs| C[Concierge]
    N -.->|gezielte Arbeit| B
    C -->|inbox| B[Bau-Rolle]
    C -->|inbox| W[Wissens-Rolle]
    B & W -->|inbox| C
    B -.->|Frage| W
    B --> GH[(GitHub-Repos)]
    W --> NR[(Notiz-Repo)]
```

## Gedächtnis

Jede Rolle hält ihr Wissen in Dateien in ihrem Arbeitsverzeichnis, nicht nur im Gesprächsverlauf. Der Concierge führt `ich.md` (über den Nutzer), `todos.md`, `lagebild.md` und ein Tagebuch. Sein Verzeichnis ist ein **eigenes privates Git-Repo**, das er selbst committet und pusht – nach größeren Änderungen und spätestens in der Nachtwartung. So gibt es Verlauf und eine Sicherung außerhalb des Servers. Was nur lokal bleiben soll, liegt in `lokal/` und wird nie committet. Persönliche Inhalte liegen nie im öffentlichen Pocket-Concierge-Repo.

## Audioformat (Playdate)

- Aufnahme: 44,1 kHz, 8 Bit mono im Playdate-Sample.
- Upload: jedes 5. Sample, also ca. 8,8 kHz, 8 Bit unsigned, roh (ca. 8,8 KB/s).
- Chunkgröße: 8 KB.
- Server: wandelt zu 16-Bit-WAV, Whisper rechnet auf 16 kHz um.
- Später optional: Tiefpass vor dem Downsampling und IMA-ADPCM in C.

## Agent-Anweisung

Der System-Prompt liegt nicht im Repo, sondern in einer Datei, auf die `PDC_AGENT_PROMPT` zeigt. Eine Beispielanweisung liegt in `server/agent_prompt.example.md`.

## Sicherheit

- Gerätetoken im Header `X-Token`, pro Gerät widerrufbar.
- POC nur im LAN. V2 nur über HTTPS, Port 443, Rate-Limit am Reverse Proxy.
- Externe Tokens nur im Broker (Key Vault). Der Agent-Container enthält keine Zugangsdaten.
- Eingebaute Werkzeuge von Claude Code (Shell, Dateien) laufen nicht über den Broker; sie werden über `settings.json` und Netzwerkregeln eingeschränkt.
- Instanzen strikt trennen. Keine dienstlichen Daten in einer privaten Instanz.
