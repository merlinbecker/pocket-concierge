# 7. Verteilungssicht

> Teil der [Architektur nach arc42](README.md).

| Variante | Läuft auf | Erreichbarkeit | Zweck |
| --- | --- | --- | --- |
| Bootstrap | Hetzner-Server (CX23/CAX11), Claude-Code-Rollen mit Remote Control | Nur ausgehend; SSH für Admin | Agent sofort nutzbar, baut den Rest |
| POC | Lokaler Rechner (localhost) oder der Bootstrap-Server: `pocket-server` an 127.0.0.1, davor `tailscale serve`, auf Wunsch `tailscale funnel` nur für die Web-UI | Tailnet mit Login-Allowlist (reicht auch für die Web-UI); öffentlich nur GitHub-Anmeldung; Geräte-API mit Geräte-Token; HTTPS sobald im Tailnet aktiviert | Web-UI, Ablauf und Latenz testen |
| V2 (Zielbild, nicht gebaut) | Derselbe Server mit Gateway, Queue und Agent in Containern; Broker und OpenBao laufen schon heute als eigene Dienste (siehe unten) | HTTPS über Reverse Proxy oder Tunnel | Dauerbetrieb |

```mermaid
flowchart TB
    subgraph Geräte
        PD[Playdate]
        WEB[Browser / Handy]
        PH[Handy mit Mentra-App] --- G1[Even Realities G1]
        EI[E-Ink-Display]
    end

    subgraph Cloud[Hetzner Cloud, per Pulumi provisioniert]
        subgraph VM[Linux-Server, z. B. CX23]
            RP[Reverse Proxy<br/>HTTPS, Port 443]
            subgraph Docker[Docker, je Instanz ein Satz]
                GW[Device-Gateway]
                IN[Intake-Agent]
                AR[Main-Agent<br/>Claude Code]
                BR[Tool-Broker]
                DB[(SQLite-Volume)]
            end
            SCH[Scheduler]
            KV[(OpenBao<br/>nur Unix-Socket)]
        end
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
        PS[pocket-server<br/>127.0.0.1:8000 privat<br/>127.0.0.1:8001 öffentlich, nur Web-UI<br/>Zugang, Sitzungen, Karten, SQLite]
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

Konfiguration: `/etc/pocket-concierge/server.env` (Geräte-Token, Allowlist, Provider, Key; nur root; ein Passwort-Hash der Web-UI wird seit dem Nachtrag zu Spec 015 ignoriert) und `card.env` (Karten-Token; Pocket-Benutzer). Kein offener Port. `tailscale funnel` nur mit `POCKET_CONCIERGE_SERVER_FUNNEL=1` in `pocket-concierge.env`, HTTPS und dem Knotenattribut `funnel` (ohne gültige GitHub-Werte bleibt er auf 8443 stehen, pocket-server hält den Eingang zu); er zeigt nur auf den öffentlichen Socket (8443 → 8001, Port 10000 wählbar). Ein Port kann nicht zugleich Serve und Funnel bedienen, darum der eigene Port. Zeigt Funnel je auf den privaten Port, hält `setup-host.sh` den Dienst an.

Frontdoor (Spec 011): eigene nginx-Instanz `pocket-frontdoor.service` (Ubuntu-Paket, Systemdienst `nginx.service` maskiert bzw. aus), Konfiguration erzeugt aus `/etc/pocket-concierge/sites.d/*.conf` nach `/etc/pocket-concierge/frontdoor/` (`nginx.conf`, `sites.json`). `tailscale serve` 443 → 8080 und Funnel 8443 → 8081 zeigen nur auf die Frontdoor; läuft sie nicht, zeigen sie wie zuvor direkt auf 8000 bzw. 8001. Ports über `POCKET_CONCIERGE_FRONTDOOR_PORT` (öffentlich = Port + 1), ausschalten mit `POCKET_CONCIERGE_FRONTDOOR=0`. Die Schutzprüfung hält pocket-server und Frontdoor an, wenn Funnel auf 8000 oder 8080 zeigt.

Erinnerungen (Spec 009): `pocket-remind.timer` und `pocket-remind.service` laufen als Pocket-Benutzer im Minutentakt; Zustand unter `~/.local/state/pocket-concierge/reminders/`, Einstellungen optional in `/etc/pocket-concierge/remind.env` (Zeitzone, Frist, Takt).

Bilderrahmen-Upload (Spec 020): `pocket-frame-push.service` läuft als Pocket-Benutzer dauerhaft (Python der Server-Venv), nur wenn `POCKET_CONCIERGE_FRAME_PUSH` in `pocket-concierge.env` gesetzt ist; liest `pdc.db` nur lesend, spricht nur mit `role.sock` des Brokers (Identität `dienst:pocket-frame-push`) und per `pocket-inbox` mit dem Concierge. Zustand `~/.local/state/pocket-concierge/frame-push.json`.

Quota (Spec 003): `pocket-quota.timer` und `pocket-quota.service` laufen als Pocket-Benutzer alle 5 Minuten; `pocket-watch.service` liest zusätzlich `remind.env` und `quota.env`. Zustand unter `~/.local/state/pocket-concierge/quota/` (`state.json`, Lesestand der Verläufe, Statuszeilen-Werte je Rolle) und wie bisher `paused-until`. Einstellungen optional in `/etc/pocket-concierge/quota.env`. `setup-host.sh` trägt in `~/.claude/settings.json` die Statuszeile `/usr/local/bin/pocket-quota statusline` ein, wenn keine gesetzt ist.

Kartenprofil `picpak-400x300` (Spec 014): Das PNG zeichnet `pocket-server` selbst mit Pillow aus `server/requirements.txt` im venv des Servers; `setup-host.sh` installiert es bei geänderter Prüfsumme der Anforderungen (`sudo pocket-update`). Kein node und kein Browser auf dem Server. Fehlt Pillow, antwortet nur der Bild-Endpunkt mit 503.

## Broker und OpenBao (gebaut), ein Eingang auf 443 und Härtung H1 (gebaut, hinter Schaltern)

> **Stand 2026-11-30 (spät):** **Gebaut** sind `pocket-broker` und OpenBao (Spec 005, MVP; standardmäßig an, `POCKET_CONCIERGE_BROKER=0` schaltet ab) samt Spool und `/broker/` im Tailnet-Block der Frontdoor (8080); im Tailnet volle Rechte ohne Step-up (ADR 47); seit Spec 018 auch im öffentlichen Block nur für den Eigentümer mit eigenem GitHub-Step-up (ADR 52). Die Kontenliste `github-accounts` (Spec 017) pflegt der Broker, pocket-server liest sie bei Änderung neu. **Nicht gebaut** ist `tailscale serve` auf einen Unix-Socket der Frontdoor (ADR 48), Vorbedingung für H1. **Gebaut, aber hinter einem Schalter** ist der gemeinsame Eingang auf 443 (Spec 015 Teil B, `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443`, nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung; Standard weiter Funnel auf 8443 und Listener 8080/8081; mit Schalter: Verteiler an 8080, Zonen-Blöcke an Unix-Sockets, kein 8081). **Gebaut, standardmäßig aus** ist die Härtung H1 mit `pocket-privd` (Spec 016, `POCKET_CONCIERGE_HARDENING=1`, nur mit bestätigter Admin-Kennung und nicht fälschbarer Tailnet-Zone; derzeit also nicht einschaltbar). Das Bild zeigt den Zielzustand mit beiden Schaltern. Quellen: [Spec 005](../../specs/005-rechte-broker/spec.md), [Spec 015](../../specs/015-frontdoor-github-login/spec.md), [Spec 016](../../specs/016-haertung-h1/spec.md).

```mermaid
flowchart LR
    BX[Browser im Internet] -->|Funnel-Relay| TS
    B[Gerät im Tailnet] -->|WireGuard| TS
    subgraph Server
        TS[tailscaled :443<br/>Serve + Funnel, ein Handler<br/>setzt Funnel-Kennung oder Identität]
        FD[Frontdoor nginx 127.0.0.1:8080<br/>Zone aus Kopfzeilen]
        PS[pocket-server<br/>:8000 Tailnet, :8001 öffentlich]
        subgraph BRK[Kennung pocket-broker]
            BR[pocket-broker<br/>/run/pocket-broker/web.sock<br/>/run/pocket-broker/role.sock]
            BD[(SQLite: Freigaben,<br/>Protokoll)]
        end
        subgraph OB[Kennung openbao]
            OBS[OpenBao<br/>/run/openbao/openbao.sock<br/>pebbledb, kein TCP]
        end
        PV[pocket-privd<br/>root, Socket-Aktivierung<br/>/run/pocket-privd/privd.sock 0600 pocket-broker<br/>mit H1]
        R[Rollen<br/>pocket-secret]
    end
    GH[GitHub OAuth]
    X[Externe Dienste<br/>z. B. Bilderrahmen-Dienst]
    TS --> FD
    FD -->|Zone öffentlich| PS
    FD -->|Zone Tailnet| PS
    FD -->|/broker/| BR
    PS <-->|Anmeldung, nur öffentlich| GH
    SP[Spool root] -->|github-oauth, github-accounts<br/>Credential-Dateien 0600| PS
    BR -->|outbox, notify| SP
    R -->|role.sock| BR
    BR -->|AppRole| OBS
    BR -->|HTTPS mit Token| X
    BR -.->|mit H1: render, execute| PV
    BR --- BD
```

| Bestandteil | Kennung | Erreichbar über | Daten |
| --- | --- | --- | --- |
| `tailscaled` | root | Port 443 (Serve und Funnel; Funnel kann nur 443, 8443, 10000) | – |
| Frontdoor (nginx) | Pocket-Benutzer; mit H1 eigene Kennung `pocket-frontdoor` (Mitglied der Gruppe des Pocket-Benutzers für statische Seiten) | `127.0.0.1:8080` (ein Listener statt 8080/8081) | erzeugte Konfiguration |
| pocket-server | Pocket-Benutzer (auch mit H1; eigene Kennung offen, Kapitel 13) | `127.0.0.1:8000` (Tailnet), `127.0.0.1:8001` (öffentlich), nur von der Frontdoor | SQLite, `server.env`; GitHub-Zugang als Credential-Datei `/etc/pocket-concierge/credentials/pocket-server/github-oauth` (vom Broker geliefert, `PDC_GITHUB_CREDENTIAL_FILE`), daneben die Kontenliste `github-accounts` (Spec 017), Rückruf-Adresse in `web-origin.env` (von `setup-host.sh`) |
| `pocket-broker` (gebaut) | `pocket-broker` (Systemnutzer, kein Login) | `/run/pocket-broker/web.sock` (Frontdoor, `/broker/`: Tailnet; von außen nur Eigentümer, Spec 018; ausgehend HTTPS zu GitHub für den Step-up), `/run/pocket-broker/role.sock` (0666; Identität per `SO_PEERCRED` und cgroup, Rollen nur unter `system.slice`); mit H1 nimmt `web.sock` nur Verbindungen aus der cgroup `pocket-frontdoor.service` an | SQLite in `/var/lib/pocket-broker` (0700), Spool `outbox/`, `notify/`; AppRole und Kopie der OAuth-Werte (`pocket-broker.github-oauth`, Spec 018) per `ImportCredential=` aus `/etc/credstore.encrypted/`; `web-origin.env` für die Rückruf-Adresse; `broker.env` (root:pocket-broker, 0640); Code und Venv unter `/opt/pocket-concierge/broker` (root) |
| OpenBao (gebaut) | `openbao` (von `setup-host.sh`, Mitglied von `pocket-broker`) | nur `/run/openbao/openbao.sock` (Gruppe `pocket-broker`, 0660), kein TCP, keine UI, `PrivateNetwork` | `/var/lib/openbao/data` (`pebbledb`), Audit-Log `/var/log/openbao/`; Binärdatei `/usr/local/lib/openbao/<version>/bao`; versiegelt nach jedem Start |
| Spool (gebaut) | root (`pocket-broker-spool.path` → `.service`) | – | stellt Hinweise per `pocket-inbox` zu, schreibt Credential-Dateien und die verschlüsselten Credentials des Brokers (AppRole, Kopie `github-oauth`) |
| `pocket-privd` (mit H1) | root, je Verbindung eine Instanz `pocket-privd@.service` | `/run/pocket-privd/privd.sock` (0600, Eigentümer `pocket-broker`, zusätzlich `SO_PEERCRED`) | Katalog im root-eigenen Klon; Aktionen als kurzlebige Units `pocket-priv-*`, Updates als `pocket-update-<commit>` |
| Rollen | Pocket-Benutzer; mit H1 ohne allgemeines sudo, nur Allowlist | – | Arbeitsverzeichnisse, Inboxen |
| Admin-Kennung (mit H1) | Mensch, `sudo` ohne Passwort | Tailscale SSH (ACL), Schlüssel, Konsole | – |

**sudoers mit H1** (Spec 016, [contracts/sudoers.md](../../specs/016-haertung-h1/contracts/sudoers.md)):

| Datei | Inhalt |
| --- | --- |
| `/etc/sudoers.d/90-cloud-init-users` | von Cloud-Init; Zeile der Agenten-Kennung mit H1 auskommentiert (Original in `/etc/pocket-concierge/hardening/backup/`) |
| `/etc/sudoers.d/50-pocket-admin` | `<admin> ALL=(ALL:ALL) NOPASSWD: ALL` (von `pocket-hardening prepare`) |
| `/etc/sudoers.d/60-pocket-agent` | Allowlist der Agenten-Kennung: `pocket-update ""`, `pocket-status ""`, `pocket-restart role <rolle>` je Rolle, `server`, `watch`, `frontdoor`, `pocket-web-password --status` (abgekündigt, leitet weiter), `pocket-web-login status\|check`, `pocket-broker status [--short]\|lock`, `pocket-site` (Wrapper); `env_reset`, fester `secure_path` |

Alle Befehle der Allowlist zeigen über `/usr/local/bin` in den root-eigenen Klon `/opt/pocket-concierge`; Vorbedingung von H1 ist, dass darin nichts für die Agenten-Kennung schreibbar ist.

Mit H1 (ADR 48, nicht gebaut) soll `tailscale serve` statt auf `127.0.0.1:8080` auf einen Unix-Socket der Frontdoor zeigen, den nur `tailscaled` und nginx öffnen dürfen; dann können lokale Prozesse die Tailnet-Zone nicht mehr nachahmen.

Ports: Von außen weiterhin keiner; der Broker bringt keinen TCP-Port mit, nur Unix-Sockets. Der bisherige Funnel-Port 8443 und der öffentliche Frontdoor-Listener 8081 entfallen, sobald der Schalter für 443 gesetzt ist (Spec 015 Teil B, gebaut; erst mit gültigen GitHub-Werten und nach einer vermerkten Probe-Anmeldung).
