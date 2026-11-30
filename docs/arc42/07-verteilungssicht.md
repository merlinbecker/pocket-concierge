# 7. Verteilungssicht

> Teil der [Architektur nach arc42](README.md).

| Variante | Läuft auf | Erreichbarkeit | Zweck |
| --- | --- | --- | --- |
| Bootstrap | Hetzner-Server (CX23/CAX11), Claude-Code-Rollen mit Remote Control | Nur ausgehend; SSH für Admin | Agent sofort nutzbar, baut den Rest |
| POC | Lokaler Rechner (localhost) oder der Bootstrap-Server: `pocket-server` an 127.0.0.1, davor `tailscale serve`, auf Wunsch `tailscale funnel` nur für die Web-UI | Tailnet mit Login-Allowlist (reicht auch für die Web-UI); öffentlich nur GitHub-Anmeldung; Geräte-API mit Geräte-Token; HTTPS sobald im Tailnet aktiviert | Web-UI, Ablauf und Latenz testen |
| V2 (Zielbild, nicht gebaut) | Derselbe Server mit Gateway, Queue und Agent in Containern; Broker und OpenBao laufen schon heute als eigene Dienste (siehe unten) | HTTPS über Reverse Proxy oder Tunnel | Dauerbetrieb |

Zielbild V2: Das Bild zeigt, warum nur ein Eingang offen ist und der Agent eingesperrt läuft: Geräte erreichen nur den Reverse Proxy, der Agent-Container darf nur zum Broker und zu Anthropic, Geheimnisse liegen außerhalb der Container in OpenBao.

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
System_Ext(client, "Geräte", "Playdate, Browser, Handy mit G1, E-Ink")
Deployment_Node(vm, "Linux-Server", "Hetzner Cloud, per Pulumi") {
  Container(rp, "Reverse Proxy", "HTTPS 443", "einziger offener Port")
  Deployment_Node(docker, "Docker", "je Instanz ein Satz") {
    Container(gw, "Device-Gateway", "FastAPI")
    Container(in, "Intake-Agent", "Python")
    ContainerDb(db, "SQLite-Volume", "Queue, Karten")
    Container(ar, "Main-Agent", "Claude Code")
    Container(br, "Tool-Broker", "")
  }
  Container(sch, "Scheduler", "systemd-Timer")
  ContainerDb(kv, "OpenBao", "nur Unix-Socket")
}
System_Ext(ant, "Anthropic")
System_Ext(ext, "Externe Dienste")
Rel_D(client, rp, "HTTPS")
Rel_D(rp, gw, "")
Rel_D(gw, db, "")
Rel_D(in, db, "")
Rel_U(ar, db, "")
Rel_D(ar, br, "MCP")
Rel_R(br, kv, "Werte")
Rel_D(br, ext, "mit Token")
Rel_L(ar, ant, "Modell")
Rel_R(sch, ar, "startet")
@enduml
```

Netzwerk: Der Agent-Container darf nur zum Broker und zu Anthropic. Nur der Reverse Proxy ist von außen erreichbar. Für den POC reicht ein Prozess.

## POC auf dem Bootstrap-Server

Zwei Bilder zum POC. Das erste zeigt, warum es zwei getrennte Eingänge gibt: Im Tailnet bringt `tailscale serve` die Identität mit, über Funnel kommt nur der öffentliche Block der Frontdoor an pocket-server, und jede Seite wird vorher geprüft.

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
Person(bt, "Browser im Tailnet")
Person(bi, "Browser im Internet")
Deployment_Node(srv, "Bootstrap-Server", "Linux") {
  Container(ts, "tailscale serve", "HTTPS 443", "setzt Tailscale-User-Login")
  Container(tf, "tailscale funnel", "HTTPS 8443, auf Wunsch", "ohne Identität")
  Container(fd, "Frontdoor", "nginx 8080 / 8081", "auth_request vor jeder Seite")
  Container(ps, "pocket-server", "8000 privat, 8001 öffentlich", "Zugang, Sitzungen, Karten")
  ContainerDb(sd, "Seiten der Rollen", "sites.d", "Build-Ordner, lokale Dienste")
}
System_Ext(mi, "Mistral API", "nur bei PDC_STT=voxtral")
Rel_D(bt, ts, "WireGuard")
Rel_D(bi, tf, "Funnel-Relay")
Rel_D(ts, fd, "8080")
Rel_D(tf, fd, "8081")
Rel_D(fd, ps, "/auth/check")
Rel_D(fd, sd, "nach Prüfung")
Rel_D(ps, mi, "Audio")
@enduml
```

Das zweite zeigt, warum der Agent nicht direkt mit dem Browser spricht: pocket-server legt Aufträge in die Inbox, der Watcher weckt den Concierge (unter Beachtung der Quota-Pause), und Karten kommen nur über `pocket-card` zurück. Erinnerungen und Quota laufen als eigene Timer ohne Modell: `pocket-remind.timer` (jede Minute, Zustand `reminders/*.json`) legt dringende Aufträge ab und schickt bei Bedarf eine Rückfallkarte, pocket-server meldet Antworten direkt zurück (`pocket-remind answer`, `ack`); `pocket-quota.timer` (alle 5 Minuten, Zustand `quota/*.json`, `paused-until`, liest die Verläufe unter `~/.claude/projects`) legt Warnungen ab und pflegt die Quota-Karte, der Watcher fragt ihn vor dem Wecken (`scan`, `wake-plan`).

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
Deployment_Node(srv, "Bootstrap-Server", "Pocket-Benutzer") {
  Container(ps, "pocket-server", "FastAPI", "Karten, SQLite")
  ContainerDb(in, "Inbox des Concierge", "Dateien")
  Container(w, "pocket-watch", "Dienst", "weckt, achtet auf Quota-Pause")
  Container(c, "Concierge", "Claude Code", "Sitzung")
  Container(tm, "pocket-remind, pocket-quota", "Timer", "ohne Modell")
  Container(pc, "pocket-card", "CLI", "Karten-Token, localhost")
}
Rel_D(ps, in, "pocket-inbox")
Rel_D(in, c, "Auftrag")
Rel_R(w, c, "weckt")
Rel_D(c, pc, "Karte")
Rel_U(pc, ps, "prüft, speichert")
Rel_U(tm, in, "dringend, Warnung")
Rel_D(tm, pc, "Rückfallkarte, Quota-Karte")
Lay_R(c, tm)
@enduml
```

Konfiguration: `/etc/pocket-concierge/server.env` (Geräte-Token, Allowlist, Provider, Key; nur root; ein Passwort-Hash der Web-UI wird seit dem Nachtrag zu Spec 015 ignoriert) und `card.env` (Karten-Token; Pocket-Benutzer). Kein offener Port. `tailscale funnel` nur mit `POCKET_CONCIERGE_SERVER_FUNNEL=1` in `pocket-concierge.env`, HTTPS und dem Knotenattribut `funnel` (ohne gültige GitHub-Werte bleibt er auf 8443 stehen, pocket-server hält den Eingang zu); er zeigt nur auf den öffentlichen Socket (8443 → 8001, Port 10000 wählbar). Ein Port kann nicht zugleich Serve und Funnel bedienen, darum der eigene Port. Zeigt Funnel je auf den privaten Port, hält `setup-host.sh` den Dienst an.

Frontdoor (Spec 011): eigene nginx-Instanz `pocket-frontdoor.service` (Ubuntu-Paket, Systemdienst `nginx.service` maskiert bzw. aus), Konfiguration erzeugt aus `/etc/pocket-concierge/sites.d/*.conf` nach `/etc/pocket-concierge/frontdoor/` (`nginx.conf`, `sites.json`). `tailscale serve` 443 → 8080 und Funnel 8443 → 8081 zeigen nur auf die Frontdoor; läuft sie nicht, zeigen sie wie zuvor direkt auf 8000 bzw. 8001. Ports über `POCKET_CONCIERGE_FRONTDOOR_PORT` (öffentlich = Port + 1), ausschalten mit `POCKET_CONCIERGE_FRONTDOOR=0`. Die Schutzprüfung hält pocket-server und Frontdoor an, wenn Funnel auf 8000 oder 8080 zeigt.

Erinnerungen (Spec 009): `pocket-remind.timer` und `pocket-remind.service` laufen als Pocket-Benutzer im Minutentakt; Zustand unter `~/.local/state/pocket-concierge/reminders/`, Einstellungen optional in `/etc/pocket-concierge/remind.env` (Zeitzone, Frist, Takt).

Bilderrahmen-Upload (Spec 020): `pocket-frame-push.service` läuft als Pocket-Benutzer dauerhaft (Python der Server-Venv), nur wenn `POCKET_CONCIERGE_FRAME_PUSH` in `pocket-concierge.env` gesetzt ist; liest `pdc.db` nur lesend, spricht nur mit `role.sock` des Brokers (Identität `dienst:pocket-frame-push`) und per `pocket-inbox` mit dem Concierge. Zustand `~/.local/state/pocket-concierge/frame-push.json`.

Quota (Spec 003): `pocket-quota.timer` und `pocket-quota.service` laufen als Pocket-Benutzer alle 5 Minuten; `pocket-watch.service` liest zusätzlich `remind.env` und `quota.env`. Zustand unter `~/.local/state/pocket-concierge/quota/` (`state.json`, Lesestand der Verläufe, Statuszeilen-Werte je Rolle) und wie bisher `paused-until`. Einstellungen optional in `/etc/pocket-concierge/quota.env`. `setup-host.sh` trägt in `~/.claude/settings.json` die Statuszeile `/usr/local/bin/pocket-quota statusline` ein, wenn keine gesetzt ist.

Kartenprofil `picpak-400x300` (Spec 014): Das PNG zeichnet `pocket-server` selbst mit Pillow aus `server/requirements.txt` im venv des Servers; `setup-host.sh` installiert es bei geänderter Prüfsumme der Anforderungen (`sudo pocket-update`). Kein node und kein Browser auf dem Server. Fehlt Pillow, antwortet nur der Bild-Endpunkt mit 503.

Kartenverteiler (Spec 023): `pocket-karten.service` als Pocket-Benutzer (Python der Server-Venv, Arbeitsordner `karten/`), Sockets `/run/pocket-karten/rolle.sock` (Rollen, Dienste, pocket-server) und `web.sock` (Frontdoor, `/karten/`), Datenbank `~/.local/share/pocket-concierge/karten/karten.db`; liest `pdc.db` nur lesend (Bestandsübernahme, Cursor-Untergrenze). Schalter `POCKET_CONCIERGE_KARTEN` (Standard an), `POCKET_CONCIERGE_KARTEN_PICPAK` (`schatten` Standard, `upload`) in `pocket-concierge.env`, Weiche `PDC_KARTEN_MODE` (`parallel` Standard, `karten`) in `server.env`.

Eingangs-Queue (Spec 024): `pocket-eingang.service` als Pocket-Benutzer (Python der Server-Venv, Arbeitsordner `eingang/`, `PATH` mit `~/.local/bin` für `claude`), Sockets `/run/pocket-eingang/rolle.sock` (pocket-server, Concierge, Rollen, `pocket-queue`, `pocket-ausgang`) und `web.sock` (Frontdoor, `/eingang/`, Zone `public`), Datenbank `~/.local/share/pocket-concierge/eingang/eingang.db`, Triage-Verbrauch `~/.local/state/pocket-concierge/eingang-triage.jsonl` (liest `pocket-quota`), leerer Arbeitsordner der Triage `~/.local/state/pocket-concierge/eingang-triage/`. Löscht nach 90 Tagen auch Aufnahmen unter `~/.local/share/pocket-concierge/server/rec/<id>/`. Schalter `POCKET_CONCIERGE_EINGANG` (Standard an) in `pocket-concierge.env`, Einstellungen `PQE_*` optional in `/etc/pocket-concierge/eingang.env`; Weg der Geräte-Eingänge `PDC_EINGANG_MODE` (`inbox` Standard, `queue`) in `/etc/pocket-concierge/eingang-mode.env`, geschrieben nur von `sudo pocket-eingang-mode`, gelesen von `pocket-server.service`.

## Broker und OpenBao (gebaut), ein Eingang auf 443 und Härtung H1 (gebaut, hinter Schaltern)

> **Stand 2026-11-30 (spät):** **Gebaut** sind `pocket-broker` und OpenBao (Spec 005, MVP; standardmäßig an, `POCKET_CONCIERGE_BROKER=0` schaltet ab) samt Spool und `/broker/` im Tailnet-Block der Frontdoor (8080); im Tailnet volle Rechte ohne Step-up (ADR 47); seit Spec 018 auch im öffentlichen Block nur für den Eigentümer mit eigenem GitHub-Step-up (ADR 52). Die Kontenliste `github-accounts` (Spec 017) pflegt der Broker, pocket-server liest sie bei Änderung neu. **Nicht gebaut** ist `tailscale serve` auf einen Unix-Socket der Frontdoor (ADR 48), Vorbedingung für H1. **Gebaut, aber hinter einem Schalter** ist der gemeinsame Eingang auf 443 (Spec 015 Teil B, `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443`, nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung; Standard weiter Funnel auf 8443 und Listener 8080/8081; mit Schalter: Verteiler an 8080, Zonen-Blöcke an Unix-Sockets, kein 8081). **Gebaut, standardmäßig aus** ist die Härtung H1 mit `pocket-privd` (Spec 016, `POCKET_CONCIERGE_HARDENING=1`, nur mit bestätigter Admin-Kennung und nicht fälschbarer Tailnet-Zone; derzeit also nicht einschaltbar). Das Bild zeigt den Zielzustand mit beiden Schaltern. Quellen: [Spec 005](../../specs/005-rechte-broker/spec.md), [Spec 015](../../specs/015-frontdoor-github-login/spec.md), [Spec 016](../../specs/016-haertung-h1/spec.md).

Das Bild zeigt, warum Geheimnisse und root-Rechte in eigenen Kennungen liegen: Rollen erreichen den Broker nur über `role.sock`, nur der Broker spricht mit OpenBao und `pocket-privd`, und pocket-server bekommt seine Zugangsdaten nur als Datei über den Spool.

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
Deployment_Node(srv, "Server", "Linux") {
  Container(ts, "tailscaled", "443", "Browser über Tailnet oder Funnel")
  Container(fd, "Frontdoor", "nginx", "Zone aus Kopfzeilen")
  Container(r, "Rollen", "pocket-secret, pocket-priv")
  Container(ps, "pocket-server", "8000 / 8001", "Anmeldung, Seitenrechte")
  Container(sp, "Spool", "root", "Dateien 0600")
  Deployment_Node(kb, "Kennung pocket-broker", "") {
    Container(br, "pocket-broker", "web.sock, role.sock", "Freigaben, Protokoll")
  }
  Deployment_Node(ko, "Kennung openbao", "") {
    ContainerDb(ob, "OpenBao", "Unix-Socket", "kein TCP")
  }
  Container(pv, "pocket-privd", "root, nur mit H1")
}
System_Ext(gh, "GitHub OAuth")
System_Ext(x, "Externe Dienste", "z. B. Bilderrahmen")
Rel_D(ts, fd, "")
Rel_D(fd, ps, "Zone")
Rel_D(fd, br, "/broker/")
Rel_D(r, br, "role.sock")
Rel(br, sp, "outbox")
Rel(sp, ps, "Zugangsdaten")
Rel_D(ps, gh, "Anmeldung")
Rel_D(br, ob, "AppRole")
Rel_D(br, pv, "render, execute")
Rel_D(br, x, "mit Token")
Lay_R(ps, sp)
Lay_R(sp, br)
Lay_D(pv, gh)
Lay_D(ob, x)
@enduml
```

| Bestandteil | Kennung | Erreichbar über | Daten |
| --- | --- | --- | --- |
| `tailscaled` | root | Port 443 (Serve und Funnel; Funnel kann nur 443, 8443, 10000) | – |
| Frontdoor (nginx) | Pocket-Benutzer; mit H1 eigene Kennung `pocket-frontdoor` (Mitglied der Gruppe des Pocket-Benutzers für statische Seiten) | `127.0.0.1:8080` (ein Listener statt 8080/8081) | erzeugte Konfiguration |
| pocket-server | Pocket-Benutzer (auch mit H1; eigene Kennung offen, Kapitel 13) | `127.0.0.1:8000` (Tailnet), `127.0.0.1:8001` (öffentlich), nur von der Frontdoor | SQLite, `server.env`; GitHub-Zugang als Credential-Datei `/etc/pocket-concierge/credentials/pocket-server/github-oauth` (vom Broker geliefert, `PDC_GITHUB_CREDENTIAL_FILE`), daneben die Kontenliste `github-accounts` (Spec 017), Rückruf-Adresse in `web-origin.env` (von `setup-host.sh`) |
| `pocket-broker` (gebaut) | `pocket-broker` (Systemnutzer, kein Login) | `/run/pocket-broker/web.sock` (Frontdoor, `/broker/`: Tailnet; von außen nur Eigentümer, Spec 018; ausgehend HTTPS zu GitHub für den Step-up), `/run/pocket-broker/role.sock` (0666; Identität per `SO_PEERCRED` und cgroup, Rollen nur unter `system.slice`); mit H1 nimmt `web.sock` nur Verbindungen aus der cgroup `pocket-frontdoor.service` an | SQLite in `/var/lib/pocket-broker` (0700), Spool `outbox/`, `notify/`; AppRole und Kopie der OAuth-Werte (`pocket-broker.github-oauth`, Spec 018) per `ImportCredential=` aus `/etc/credstore.encrypted/`; `web-origin.env` für die Rückruf-Adresse; `broker.env` (root:pocket-broker, 0640); Code und Venv unter `/opt/pocket-concierge/broker` (root) |
| GitHub über den Broker (Spec 022, gebaut) | `pocket-broker` | `/run/pocket-broker/gh.sock` (0666, `SO_PEERCRED`) für `gh`; Git-Gateway nur auf `127.0.0.1:7380` (`PKB_GIT_PORT`, Identität per `sock_diag`, daher `AF_NETLINK` in der Unit); `POCKET_CONCIERGE_BROKER_GITHUB=0` schaltet beide ab | Spiegel je Repo unter `/var/lib/pocket-broker/git/<owner>/<repo>.git`, Quarantäne daneben (je Push, danach gelöscht); Wert des PAT nur in OpenBao (`pocket/github-pat`). Nach der Umstellung: Sicherung der alten Anmeldung `/var/lib/pocket-concierge/github-direkt.bak` (root, 0600) bis zur Rotation, Markierung `/var/lib/pocket-concierge/github-mode` |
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

Ports: Von außen weiterhin keiner; der Broker bringt nur einen TCP-Port auf `127.0.0.1` mit (Git-Gateway, Spec 022), der Verbindungen unbekannter cgroups sofort ablehnt; sonst nur Unix-Sockets. Der bisherige Funnel-Port 8443 und der öffentliche Frontdoor-Listener 8081 entfallen, sobald der Schalter für 443 gesetzt ist (Spec 015 Teil B, gebaut; erst mit gültigen GitHub-Werten und nach einer vermerkten Probe-Anmeldung).

## Architektur-Seite (Spec 019)

| Teil | Ort | Hinweis |
| --- | --- | --- |
| `pocket-architektur.service` (oneshot) + `.timer` (jede Minute) | systemd, Pocket-Benutzer | `PrivateNetwork=yes`, `ProtectSystem=strict`, `ProtectHome=read-only`, schreibt nur Ausgabe und Cache, `MemoryMax=1G`, `Nice=10`; Java mit 384 MB Heap |
| Pakete `default-jre-headless`, `graphviz`, `fonts-dejavu-core`, `fontconfig`, `python3-markdown-it` | apt, ohne Recommends | etwa 230 MB |
| `plantuml.jar` (MIT, Version und SHA-256 aus `tools/plantuml/plantuml.lock`) | `/usr/local/lib/pocket-concierge/plantuml/` | etwa 18 MB, wird nur ausgeführt |
| Ausgabe | `~/sites/architektur/` des Pocket-Benutzers | statisch, über `pocket-site` als `/architektur/` (Zone `public`, ohne SPA-Rückfall) |
| Cache | `~/.cache/pocket-architektur/` | gerenderte Diagramme je Prüfsumme, Fingerabdruck des letzten Baus |

Ein/Aus: `POCKET_CONCIERGE_ARCHITEKTUR` (Standard `1`). Kein Port, kein Netz, kein Token.

