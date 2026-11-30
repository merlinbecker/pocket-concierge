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

## Geplant: Broker, OpenBao, ein Eingang auf 443, Härtung H1

> **Stand:** entschieden bzw. spezifiziert am 2026-11-30, **nicht gebaut**. Von Spec 015 ist nur die Anmeldung im Server gebaut (Teil A, ohne Konfiguration aus); Funnel bleibt bis zu einer erfolgreichen Probe-Anmeldung auf 8443, die GitHub-Zugangsdaten kommen aus dem Broker. Quellen: [Spec 005](../../specs/005-rechte-broker/spec.md), [Spec 015](../../specs/015-frontdoor-github-login/spec.md), [Spec 016](../../specs/016-haertung-h1/spec.md) (Skizze).

```mermaid
flowchart LR
    BX[Browser im Internet] -->|Funnel-Relay| TS
    B[Gerät im Tailnet] -->|WireGuard| TS
    subgraph Server
        TS[tailscaled :443<br/>Serve + Funnel, ein Handler<br/>setzt Funnel-Kennung oder Identität]
        FD[Frontdoor nginx 127.0.0.1:8080<br/>Zone aus Kopfzeilen]
        PS[pocket-server<br/>:8000 Tailnet, :8001 öffentlich]
        subgraph BRK[Kennung pocket-broker]
            BR[pocket-broker<br/>/run/pocket-broker/web.sock<br/>/run/pocket-broker/roles.sock]
            BD[(SQLite: Freigaben,<br/>Passkeys, Protokoll)]
        end
        subgraph OB[Kennung openbao]
            OBS[OpenBao<br/>/run/openbao/openbao.sock<br/>pebbledb, kein TCP]
        end
        PV[pocket-privd<br/>root, Socket-Aktivierung<br/>nach H1]
        R[Rollen<br/>pocket-secret]
    end
    GH[GitHub OAuth]
    X[Externe Dienste<br/>z. B. Bilderrahmen-Dienst]
    TS --> FD
    FD -->|Zone öffentlich| PS
    FD -->|Zone Tailnet| PS
    FD -->|/broker/| BR
    PS <-->|Anmeldung| GH
    R -->|roles.sock| BR
    BR -->|AppRole| OBS
    BR -->|HTTPS mit Token| X
    BR -.->|nach H1| PV
    BR --- BD
```

| Bestandteil | Kennung | Erreichbar über | Daten |
| --- | --- | --- | --- |
| `tailscaled` | root | Port 443 (Serve und Funnel; Funnel kann nur 443, 8443, 10000) | – |
| Frontdoor (nginx) | Pocket-Benutzer (nach H1: Dienst-Kennung) | `127.0.0.1:8080` (ein Listener statt 8080/8081) | erzeugte Konfiguration |
| pocket-server | Pocket-Benutzer (nach H1 ggf. eigene Kennung) | `127.0.0.1:8000` (Tailnet), `127.0.0.1:8001` (öffentlich), nur von der Frontdoor | SQLite, `server.env`, GitHub-Zugang als Credential-Datei `github-oauth` (vom Broker bereitgestellt, per `LoadCredential=`) |
| `pocket-broker` | `pocket-broker` (Systemnutzer, kein Login) | `/run/pocket-broker/web.sock` (Frontdoor, `/broker/`), `/run/pocket-broker/roles.sock` (Gruppe der Rollen, 0660) | SQLite im `StateDirectory` (0700), AppRole-Credential per `LoadCredentialEncrypted=` aus `/etc/credstore.encrypted/` |
| OpenBao | `openbao` (aus dem Paket) | nur `/run/openbao/openbao.sock` (Gruppe `pocket-broker`, 0660), kein TCP, keine UI | Datenverzeichnis `pebbledb`, Audit-Log; versiegelt nach jedem Start |
| `pocket-privd` (nach H1) | root | Socket nur für `pocket-broker` | Katalog der Aktionen (root-eigen) |
| Rollen | Pocket-Benutzer, nach H1 ohne allgemeines sudo | – | Arbeitsverzeichnisse, Inboxen |
| Admin-Kennung (nach H1) | Mensch, mit sudo | Tailscale SSH, Konsole | – |

Ports: Von außen weiterhin keiner. Der bisherige Funnel-Port 8443 und der öffentliche Frontdoor-Listener 8081 entfallen mit Spec 015 Teil B, erst nach einer erfolgreichen Probe-Anmeldung.
