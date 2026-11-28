# 7. Verteilungssicht

> Teil der [Architektur nach arc42](README.md).

| Variante | Läuft auf | Erreichbarkeit | Zweck |
| --- | --- | --- | --- |
| Bootstrap | Hetzner-Server (CX23/CAX11), Claude-Code-Rollen mit Remote Control | Nur ausgehend; SSH für Admin | Agent sofort nutzbar, baut den Rest |
| POC | Lokaler Rechner oder die VM | LAN bzw. HTTPS mit Token | Playdate-Ablauf und Latenz testen |
| V2 | Derselbe Server mit Gateway, Queue und Broker in Docker | HTTPS über Reverse Proxy oder Tunnel | Dauerbetrieb |

```mermaid
flowchart TB
    subgraph Geräte
        PD[Playdate]
        WEB[Browser / Handy]
        PH[Handy mit Mentra-App] --- G1[Even Realities G1]
        EI[E-Ink-Display]
    end

    subgraph Azure[Hetzner Cloud, per Pulumi provisioniert]
        subgraph VM[Linux-VM, z. B. B2s]
            RP[Reverse Proxy<br/>HTTPS, Port 443]
            subgraph Docker[Docker, je Instanz ein Satz]
                GW[Device-Gateway]
                IN[Intake-Agent]
                AR[Main-Agent<br/>Claude Code]
                BR[Tool-Broker]
                DB[(SQLite-Volume)]
            end
            SCH[Scheduler]
        end
        KV[Secret-Speicher<br/>Broker-Secrets]
    end

    ANT[Anthropic]
    EXT[Externe Dienste]

    PD & WEB & PH & EI -->|HTTPS| RP --> GW
    GW --- DB
    IN --- DB
    AR --- DB
    AR -->|MCP| BR --> EXT
    BR -.-> KV
    AR --> ANT
    SCH --> AR
```

Netzwerk: Der Agent-Container darf nur zum Broker und zu Anthropic. Nur der Reverse Proxy ist von außen erreichbar. Für den POC reicht ein Prozess.
