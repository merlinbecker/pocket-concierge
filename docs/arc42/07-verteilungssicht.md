# 7. Verteilungssicht

> Teil der [Architektur nach arc42](README.md).

| Variante | Läuft auf | Erreichbarkeit | Zweck |
| --- | --- | --- | --- |
| Bootstrap | Hetzner-Server (CX23/CAX11), Claude-Code-Rollen mit Remote Control | Nur ausgehend; SSH für Admin | Agent sofort nutzbar, baut den Rest |
| POC | Lokaler Rechner (localhost) oder der Bootstrap-Server: `pocket-server` an 127.0.0.1, davor `tailscale serve`, auf Wunsch `tailscale funnel` nur für die Web-UI | Tailnet mit Login-Allowlist; Web-UI mit Passwort-Login, Geräte-API mit Geräte-Token; HTTPS sobald im Tailnet aktiviert | Web-UI, Ablauf und Latenz testen |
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

## POC auf dem Bootstrap-Server

```mermaid
flowchart LR
    subgraph Tailnet
        B[Browser auf eigenem Gerät]
    end
    subgraph Internet
        BX[Browser ohne Tailscale]
    end
    subgraph Server[Bootstrap-Server]
        TS[tailscale serve<br/>HTTPS :443, sonst HTTP :80<br/>setzt Tailscale-User-Login]
        TF[tailscale funnel<br/>HTTPS :8443, nur auf Wunsch<br/>ohne Identität]
        FD[Frontdoor nginx<br/>127.0.0.1:8080 Tailnet<br/>127.0.0.1:8081 öffentlich<br/>auth_request vor jeder Seite]
        SD[(Build-Ordner und lokale Dienste<br/>der Rollen, sites.d)]
        PS[pocket-server<br/>127.0.0.1:8000 privat<br/>127.0.0.1:8001 öffentlich, nur Web-UI<br/>Login, Sitzungen, Karten, SQLite]
        IN[(Inbox des Concierge)]
        W[pocket-watch]
        C[Concierge-Sitzung]
        PC[pocket-card]
        RT[pocket-remind.timer<br/>jede Minute]
        RS[(reminders/*.json<br/>Zustandsordner)]
        QT[pocket-quota.timer<br/>alle 5 Minuten]
        QS[(quota/*.json, paused-until<br/>Verläufe ~/.claude/projects)]
    end
    MI[Mistral API<br/>nur bei PDC_STT=voxtral]
    B -->|WireGuard| TS -->|:8080| FD -->|:8000, /auth/check| PS
    BX -->|HTTPS über Funnel-Relay| TF -->|:8081| FD -->|:8001, /auth/check| PS
    FD -->|nach Prüfung| SD
    PS -->|pocket-inbox| IN
    W -->|weckt| C
    IN -.-> C
    C --> PC -->|localhost, Karten-Token| PS
    PS -->|HTTPS| MI
    RT --> RS
    RT -->|dringend| IN
    RT -->|Rückfallkarte| PC
    PS -->|pocket-remind answer, ack| RS
    W -->|pocket-quota scan, wake-plan| QS
    QT --> QS
    QT -->|Warnung| IN
    QT -->|Quota-Karte| PC
```

Konfiguration: `/etc/pocket-concierge/server.env` (Geräte-Token, Allowlist, Passwort-Hash der Web-UI, Provider, Key; nur root) und `card.env` (Karten-Token; Pocket-Benutzer). Kein offener Port. `tailscale funnel` nur mit `POCKET_CONCIERGE_SERVER_FUNNEL=1` in `pocket-concierge.env`, gesetztem Passwort, HTTPS und dem Knotenattribut `funnel`; er zeigt nur auf den öffentlichen Socket (8443 → 8001, Port 10000 wählbar). Ein Port kann nicht zugleich Serve und Funnel bedienen, darum der eigene Port. Zeigt Funnel je auf den privaten Port, hält `setup-host.sh` den Dienst an.

Frontdoor (Spec 011): eigene nginx-Instanz `pocket-frontdoor.service` (Ubuntu-Paket, Systemdienst `nginx.service` maskiert bzw. aus), Konfiguration erzeugt aus `/etc/pocket-concierge/sites.d/*.conf` nach `/etc/pocket-concierge/frontdoor/` (`nginx.conf`, `sites.json`). `tailscale serve` 443 → 8080 und Funnel 8443 → 8081 zeigen nur auf die Frontdoor; läuft sie nicht, zeigen sie wie zuvor direkt auf 8000 bzw. 8001. Ports über `POCKET_CONCIERGE_FRONTDOOR_PORT` (öffentlich = Port + 1), ausschalten mit `POCKET_CONCIERGE_FRONTDOOR=0`. Die Schutzprüfung hält pocket-server und Frontdoor an, wenn Funnel auf 8000 oder 8080 zeigt.

Erinnerungen (Spec 009): `pocket-remind.timer` und `pocket-remind.service` laufen als Pocket-Benutzer im Minutentakt; Zustand unter `~/.local/state/pocket-concierge/reminders/`, Einstellungen optional in `/etc/pocket-concierge/remind.env` (Zeitzone, Frist, Takt).

Quota (Spec 003): `pocket-quota.timer` und `pocket-quota.service` laufen als Pocket-Benutzer alle 5 Minuten; `pocket-watch.service` liest zusätzlich `remind.env` und `quota.env`. Zustand unter `~/.local/state/pocket-concierge/quota/` (`state.json`, Lesestand der Verläufe, Statuszeilen-Werte je Rolle) und wie bisher `paused-until`. Einstellungen optional in `/etc/pocket-concierge/quota.env`. `setup-host.sh` trägt in `~/.claude/settings.json` die Statuszeile `/usr/local/bin/pocket-quota statusline` ein, wenn keine gesetzt ist.

Kartenprofil `picpak-400x300` (Spec 014): Das PNG zeichnet `pocket-server` selbst mit Pillow aus `server/requirements.txt` im venv des Servers; `setup-host.sh` installiert es bei geänderter Prüfsumme der Anforderungen (`sudo pocket-update`). Kein node und kein Browser auf dem Server. Fehlt Pillow, antwortet nur der Bild-Endpunkt mit 503.
