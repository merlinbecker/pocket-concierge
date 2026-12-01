# 7. Verteilungssicht

> Teil der [Architektur nach arc42](README.md). Stand: Gesamtdurchgang 2026-11-30.

Alles läuft auf **einem** Linux-Server ohne offenen Port. Getrennt wird nicht über Container oder Netze, sondern über Unix-Kennungen, Unix-Sockets mit Prozess-Identität (`SO_PEERCRED`, cgroup) und systemd-Härtung. Warum: Ein Server für eine Person bleibt so einfach zu betreiben und zu verstehen, und jede Grenze, auf die es ankommt (Geheimnisse, root, Tresor), ist eine eigene Kennung.

## Varianten

| Variante | Läuft auf | Erreichbarkeit | Stand |
| --- | --- | --- | --- |
| Betrieb (aus dem Bootstrap) | Hetzner-Server (CX23/CAX11), provisioniert mit Pulumi; alle Dienste als systemd-Units, Rollen mit Remote Control | Tailnet über `tailscale serve`; auf Wunsch öffentlich über `tailscale funnel` nur mit GitHub-Login; kein SSH von außen (ADR 20) | läuft; Updates nur per `sudo pocket-update` (ADR 18) |
| Entwicklung | Lokaler Rechner: `uvicorn main:app` in `server/`, Tests mit Attrappen | localhost | für Tests |
| Zielbild V2 aus der Vision | Gateway, Queue und Agent in Containern hinter einem Reverse Proxy | HTTPS über Proxy oder Tunnel | **nicht gebaut**; heute übernehmen Kennungen und Sockets die Trennung, ob Container noch nötig sind, ist offen (Kapitel 13) |

## Gesamtbild: Dienste, Kennungen, Sockets

Das Bild zeigt, warum die Grenzen an den Kennungen liegen: Alles, was Rollen erreichen können, läuft unter der Agenten-Kennung; der Broker, der Tresor und die root-Helfer haben je eine eigene Kennung und sind nur über Sockets mit Identitätsprüfung erreichbar. Von außen kommt nur `tailscaled` herein.

```plantuml
@startuml
!include C4_Deployment.puml
!include stil.puml
Person(b, "Browser, Geräte")
Deployment_Node(srv, "Server", "Ubuntu, ohne offenen Port") {
  Deployment_Node(kr, "root") {
    Container(ts, "tailscaled", "443, 8443", "Identität, Funnel")
    Container(sp, "Spool", "path-Unit", "stellt zu")
    Container(pv, "pocket-privd", "privd.sock, nur H1")
  }
  Deployment_Node(kp, "Pocket-Benutzer (Agenten-Kennung)") {
    Container(fd, "Frontdoor", "127.0.0.1:8080, 8081")
    Container(ps, "pocket-server", "127.0.0.1:8000, 8001")
    Container(eq, "pocket-eingang", "rolle.sock, web.sock")
    Container(kv, "pocket-karten", "rolle.sock, web.sock")
    Container(ro, "Rollen, Timer", "tmux, systemd")
    Container(fp, "frame-push, Architektur", "ohne eigenen Socket")
  }
  Deployment_Node(kb, "pocket-broker") {
    Container(br, "pocket-broker", "3 Sockets, :7380")
  }
  Deployment_Node(ko, "openbao") {
    ContainerDb(ob, "OpenBao", "openbao.sock")
  }
}
Rel_D(b, ts, "WireGuard bzw. Funnel")
Rel_D(ts, fd, "TCP")
Rel_D(fd, ps, "TCP")
Rel(fd, br, "web.sock")
Rel_D(ps, eq, "Socket")
Rel_D(ps, kv, "Socket")
Rel_D(ro, br, "role.sock, gh.sock, Git")
Rel_D(br, ob, "Socket")
Rel(br, sp, "outbox")
Rel(br, pv, "Socket")
Lay_D(eq, br)
Lay_D(fp, eq)
Rel(fp, br, "role.sock")
Lay_R(br, ob)
Lay_D(ts, fd)
@enduml
```

Nicht im Bild: Die Frontdoor spricht auch mit `web.sock` von Eingangs-Queue (`/eingang/`) und Kartenverteiler (`/karten/`); Rollen und `pocket-card` sprechen mit deren `rolle.sock`; der Kartenverteiler lädt PicPak-Bilder über `role.sock` des Brokers hoch bzw. liefert sie seit Spec 039 beim Abruf durch den PikPakFeeder (von außen über Funnel, Frontdoor und pocket-server, `GET /geraet/v1/picpak/bild`).

| Dienst (Unit) | Kennung | Erreichbar über | Daten und Konfiguration | Standard |
| --- | --- | --- | --- | --- |
| `tailscaled` | root | 443 (Serve, Tailnet), 8443 (Funnel, öffentlich; Funnel kann nur 443, 8443, 10000) | – | an; Funnel nur mit `POCKET_CONCIERGE_SERVER_FUNNEL=1` |
| Frontdoor (`pocket-frontdoor.service`, nginx) | Agenten-Kennung; mit H1 eigene Kennung `pocket-frontdoor` (in der Gruppe der Agenten-Kennung für statische Seiten) | `127.0.0.1:8080` (Tailnet), `127.0.0.1:8081` (öffentlich); mit gemeinsamem Eingang nur 8080 als Verteiler, Zonen-Blöcke an `/run/pocket-frontdoor/tailnet.sock` und `public.sock` | erzeugt aus `/etc/pocket-concierge/sites.d/*.conf` nach `/etc/pocket-concierge/frontdoor/` (`nginx.conf`, `sites.json`); Systemdienst `nginx.service` maskiert | an (`POCKET_CONCIERGE_FRONTDOOR=1`) |
| `pocket-server.service` | Agenten-Kennung (auch mit H1; eigene Kennung offen, Kapitel 13) | `127.0.0.1:8000` (Tailnet), `127.0.0.1:8001` (öffentlich), nur von der Frontdoor | `pdc.db` (SQLite), `server.env` (root, Geräte-Token, Allowlist, STT-Provider und Key), `card.env` (Karten-Token), Credential-Dateien `github-oauth` und `github-accounts` unter `/etc/pocket-concierge/credentials/pocket-server/` (vom Broker), `web-origin.env`, `eingang-mode.env` | an |
| `pocket-eingang.service` | Agenten-Kennung | `/run/pocket-eingang/rolle.sock` (pocket-server, Concierge, Rollen), `web.sock` (Frontdoor, `/eingang/`) | `~/.local/share/pocket-concierge/eingang/eingang.db`, Triage-Verbrauch `~/.local/state/pocket-concierge/eingang-triage.jsonl`, leerer Arbeitsordner der Triage; optional `/etc/pocket-concierge/eingang.env` (`PQE_*`); löscht nach 90 Tagen auch Aufnahmen unter `…/server/rec/<id>/` | Dienst an; Geräte-Eingänge erst mit `PDC_EINGANG_MODE=queue` |
| `pocket-karten.service` | Agenten-Kennung | `/run/pocket-karten/rolle.sock` (Rollen, Dienste, pocket-server), `web.sock` (Frontdoor, `/karten/`) | `~/.local/share/pocket-concierge/karten/karten.db`; liest `pdc.db` nur lesend (Bestand) | an, Modus `parallel` |
| Rollen (`pocket-role@<rolle>.service`), `pocket-watch.service` | Agenten-Kennung; mit H1 ohne allgemeines sudo | tmux; kein Socket | Arbeitsverzeichnisse `~/roles/<rolle>`, Inboxen, Gedächtnis | an |
| Timer: `pocket-remind`, `pocket-quota`, `pocket-nightly`, `pocket-maintenance`, `pocket-reboot` | Agenten-Kennung (Reboot und Update root) | – | Zustand unter `~/.local/state/pocket-concierge/` (`reminders/`, `quota/`, `paused-until`); optional `remind.env`, `quota.env` | an |
| `pocket-frame-push.service` | Agenten-Kennung | spricht nur mit `role.sock` des Brokers (`dienst:pocket-frame-push`) und per `pocket-inbox` | liest `pdc.db` nur lesend; Zustand `frame-push.json` | aus (nur mit `POCKET_CONCIERGE_FRAME_PUSH`) |
| `pocket-architektur.timer` + `.service` | Agenten-Kennung | – (statisch über die Frontdoor) | Ausgabe `~/sites/architektur/`, Cache `~/.cache/pocket-architektur/` (siehe unten) | an |
| `pocket-broker.service` | `pocket-broker` (Systemnutzer ohne Login) | `/run/pocket-broker/role.sock` (0666, Identität per `SO_PEERCRED` und cgroup, Rollen nur unter `system.slice`), `web.sock` (Frontdoor; mit H1 nur aus der cgroup `pocket-frontdoor.service`), `gh.sock` (0666, für `gh`), Git-Gateway `127.0.0.1:7380` (Identität per `sock_diag`, daher `AF_NETLINK`); ausgehend HTTPS zu Diensten und GitHub | `/var/lib/pocket-broker` (0700: SQLite ohne Werte, Spool `outbox/`, `notify/`, Spiegel `git/<owner>/<repo>.git` mit Quarantäne), `broker.env` (root:pocket-broker, 0640), AppRole und Kopie der OAuth-Werte per `ImportCredential=` aus `/etc/credstore.encrypted/`, Code und Venv unter `/opt/pocket-concierge/broker` (root) | an (`POCKET_CONCIERGE_BROKER=1`, GitHub-Teil `POCKET_CONCIERGE_BROKER_GITHUB=1`) |
| `openbao.service` | `openbao` (Mitglied von `pocket-broker`) | nur `/run/openbao/openbao.sock` (Gruppe `pocket-broker`, 0660); kein TCP, keine UI, `PrivateNetwork` | `/var/lib/openbao/data` (`pebbledb`), Audit-Log `/var/log/openbao/`, Binärdatei `/usr/local/lib/openbao/<version>/bao` (GPG und SHA-256 geprüft); versiegelt nach jedem Start | an |
| Spool (`pocket-broker-spool.path` → `.service`) | root | – | stellt Hinweise per `pocket-inbox` zu, schreibt Credential-Dateien (0600, nur Ziele aus `PKB_DELIVER_TARGETS`) und verschlüsselte Credentials des Brokers | an |
| `pocket-privd.socket` + `pocket-privd@.service` | root, je Verbindung eine Instanz | `/run/pocket-privd/privd.sock` (0600, Eigentümer `pocket-broker`, zusätzlich `SO_PEERCRED`) | Katalog im root-eigenen Klon `/opt/pocket-concierge`; Aktionen als Units `pocket-priv-*`, Updates als `pocket-update-<commit>` | wirkt nur mit H1 |
| Admin-Kennung | Mensch, sudo | Tailscale SSH (ACL), Schlüssel, Konsole des Hosters | – | nur mit H1 |

Nach der GitHub-Umstellung zusätzlich: Sicherung der alten Anmeldung `/var/lib/pocket-concierge/github-direkt.bak` (root, 0600) bis zur Rotation, Markierung `/var/lib/pocket-concierge/github-mode`.

**Ports:** Von außen keiner. Auf `127.0.0.1` nur Frontdoor (8080, 8081), pocket-server (8000, 8001) und das Git-Gateway (7380, lehnt Verbindungen unbekannter cgroups sofort ab); alles andere sind Unix-Sockets. Mit dem gemeinsamen Eingang auf 443 entfallen Funnel 8443 und der Listener 8081.

## Schalter und Standardwerte

Was gebaut, aber standardmäßig aus ist, schaltet nur der Nutzer um; `pocket-update` stellt nichts davon um. Die Schalter in `pocket-concierge.env` wirken nach `sudo pocket-update`.

| Schalter | Datei | Standard | Anderer Wert bewirkt | Umschalten |
| --- | --- | --- | --- | --- |
| `POCKET_CONCIERGE_FRONTDOOR` | `pocket-concierge.env` | `1` | `0`: Serve und Funnel zeigen direkt auf pocket-server | Nutzer |
| `POCKET_CONCIERGE_SERVER_FUNNEL` | `pocket-concierge.env` | `0` | `1`: öffentlicher Eingang über Funnel (zu, solange keine gültigen GitHub-Werte da sind) | Nutzer |
| `POCKET_CONCIERGE_SERVER_FUNNEL_PORT` | `pocket-concierge.env` | `8443` | `443`: gemeinsamer Eingang (Spec 015 Teil B); nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung, sonst bleibt 8443 | Nutzer |
| `POCKET_FRONTDOOR_BROKER_PUBLIC` | `pocket-concierge.env` | `1` | `0`: `/broker/` von außen gar nicht (404) (Spec 018) | Nutzer |
| `POCKET_CONCIERGE_BROKER` | `pocket-concierge.env` | `1` | `0`: kein Broker, kein OpenBao | Nutzer |
| `POCKET_CONCIERGE_BROKER_GITHUB` | `pocket-concierge.env` | `1` | `0`: kein `gh.sock`, kein Git-Gateway | Nutzer |
| GitHub-Modus | `/var/lib/pocket-concierge/github-mode` | `direkt` (PAT im Home, ADR 22) | `broker`: Rollen ohne Token über `gh.sock` und Gateway (ADR 58) | nur `sudo pocket-github-mode broker\|direkt` nach grüner Probe |
| `POCKET_CONCIERGE_HARDENING` | `pocket-concierge.env` | `0` (H0) | `1`: Härtung H1; derzeit nicht einschaltbar, weil die Tailnet-Zone noch fälschbar ist (ADR 48) | Nutzer mit `pocket-hardening` |
| `POCKET_CONCIERGE_KARTEN` | `pocket-concierge.env` | `1` | `0`: kein Kartenverteiler | Nutzer |
| `PDC_KARTEN_MODE` | `server.env` | `parallel` | `karten`: alle Geräte über den Kartenverteiler, gemeinsames Token nur noch als Bestandsgerät | Nutzer nach Neukoppeln |
| `POCKET_FRONTDOOR_GERAETE_PUBLIC` | `pocket-concierge.env` | `0` | `1`: Frontdoor reicht `/r1/`, die Geräte-API, die Gerätecode-Kopplung und den Bild-Abruf des Rahmens (6/min) von außen durch, gebremst (Spec 028 B, 037, 039, ADR 66, 72, 73) | Nutzer, nur zusammen mit `PDC_PUBLIC_DEVICES` |
| `PDC_PUBLIC_DEVICES` | `server.env` | `0` | `1`: pocket-server nimmt `/r1/` und die Geräte-API von außen an, nur mit Geräteschlüssel (Spec 028 B), dazu `POST /geraet/v1/kopplung[/abholen]` (Spec 037) und `GET /geraet/v1/picpak/bild` (Spec 039, nur Abruf-Schlüssel) | Nutzer, für Rabbit R1, Playdate und den Bild-Abruf des Rahmens |
| `POCKET_CONCIERGE_KARTEN_PICPAK` | `pocket-concierge.env` | `schatten` (rendern ohne Upload) | `upload`: PicPak-Adapter lädt hoch, `pocket-frame-push` wird abgeschaltet; `pull` (Spec 039): kein Upload, der Rahmen holt sein Bild über den PikPakFeeder ab, `pocket-frame-push` aus. Der Bild-Abruf antwortet in allen drei Modi, sobald ein Abruf-Schlüssel existiert (Probe vor dem Umstellen) | Nutzer |
| `POCKET_CONCIERGE_FRAME_PUSH` | `pocket-concierge.env` | leer (aus) | Liste von Zugängen: `pocket-frame-push` lädt hoch (Spec 020) | Nutzer |
| `POCKET_CONCIERGE_EINGANG` | `pocket-concierge.env` | `1` | `0`: keine Eingangs-Queue | Nutzer |
| `PDC_EINGANG_MODE` | `eingang-mode.env` | `inbox` (heutiger Weg) | `queue`: Geräte-Eingänge in die Eingangs-Queue (Rückfall auf `inbox`, wenn sie fehlt) | nur `sudo pocket-eingang-mode queue\|inbox` mit Probe |
| `PQE_TRIAGE` | `eingang.env` | `an` | `aus`: nur Rückfall-Einordnung nach Regeln | Nutzer |
| `PQE_UI_PUBLIC_WRITE` | `eingang.env` | `1` | `0`: `/eingang/` von außen nur lesbar | Nutzer |
| `POCKET_CONCIERGE_ARCHITEKTUR` | `pocket-concierge.env` | `1` | `0`: keine Architektur-Seite | Nutzer |
| `PDC_STT` | `server.env` | `none` (von `setup-host.sh`) | `faster-whisper` bzw. lokal, `voxtral` (Audio geht an Mistral) | Nutzer |
| `PDC_VOXTRAL_ZUGANG` | `server.env` | leer (alter Weg mit `MISTRAL_API_KEY`) | Name des HTTP-Zugangs im Broker, z. B. `mistral`: Key nur im Broker (Spec 029) | Nutzer |
| `PDC_PICPAK_THEME` | `server.env` | `rot` | `gelb` | Nutzer |
| `PDC_GITHUB_REQUIRE_2FA` | Dienst-Zugang `github-oauth` | `1` | `0` lässt nur ein ausdrückliches `false` zu; ein fehlendes Feld bleibt Ablehnung | Nutzer |

## Zwei Eingänge: Tailnet und Funnel

Das Bild zeigt, warum es zwei getrennte Eingänge gibt: Im Tailnet bringt `tailscale serve` die Identität mit, über Funnel kommt nur der öffentliche Block der Frontdoor an pocket-server, und jede Seite wird vorher geprüft. Den gemeinsamen Eingang auf 443 und die Zonen-Erkennung erklärt [Kapitel 8](08-querschnittliche-konzepte.md#zonen-und-ihre-erkennung).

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

Konfiguration: `/etc/pocket-concierge/server.env` (Geräte-Token, Allowlist, Provider, Key; nur root; ein Passwort-Hash der Web-UI wird seit dem Nachtrag zu Spec 015 ignoriert) und `card.env` (Karten-Token; Pocket-Benutzer). Kein offener Port. `tailscale funnel` nur mit `POCKET_CONCIERGE_SERVER_FUNNEL=1` in `pocket-concierge.env`, HTTPS und dem Knotenattribut `funnel` (ohne gültige GitHub-Werte bleibt er auf 8443 stehen, pocket-server hält den Eingang zu); er zeigt nur auf den öffentlichen Socket (8443 → 8001, Port 10000 wählbar). Ein Port kann nicht zugleich Serve und Funnel bedienen, darum der eigene Port. Zeigt Funnel je auf den privaten Port, hält `setup-host.sh` den Dienst an.

Frontdoor (Spec 011): eigene nginx-Instanz `pocket-frontdoor.service` (Ubuntu-Paket, Systemdienst `nginx.service` maskiert bzw. aus), Konfiguration erzeugt aus `/etc/pocket-concierge/sites.d/*.conf` nach `/etc/pocket-concierge/frontdoor/` (`nginx.conf`, `sites.json`). `tailscale serve` 443 → 8080 und Funnel 8443 → 8081 zeigen nur auf die Frontdoor; läuft sie nicht, zeigen sie wie zuvor direkt auf 8000 bzw. 8001. Ports über `POCKET_CONCIERGE_FRONTDOOR_PORT` (öffentlich = Port + 1), ausschalten mit `POCKET_CONCIERGE_FRONTDOOR=0`. Die Schutzprüfung hält pocket-server und Frontdoor an, wenn Funnel auf 8000 oder 8080 zeigt.

## Agent, Inbox und Timer

Das Bild zeigt, warum der Agent nicht direkt mit dem Browser spricht: pocket-server legt Aufträge in die Inbox, der Watcher weckt den Concierge (unter Beachtung der Quota-Pause), und Karten kommen nur über `pocket-card` zurück. Erinnerungen und Quota laufen als eigene Timer ohne Modell: `pocket-remind.timer` (jede Minute, Zustand `reminders/*.json`) legt dringende Aufträge ab und schickt bei Bedarf eine Rückfallkarte, pocket-server meldet Antworten direkt zurück (`pocket-remind answer`, `ack`); `pocket-quota.timer` (alle 5 Minuten, Zustand `quota/*.json`, `paused-until`, liest die Verläufe unter `~/.claude/projects`) legt Warnungen ab und pflegt die Quota-Karte, der Watcher fragt ihn vor dem Wecken (`scan`, `wake-plan`).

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

Quota (Spec 003): `pocket-quota.timer` und `pocket-quota.service` laufen als Pocket-Benutzer alle 5 Minuten; `pocket-watch.service` liest zusätzlich `remind.env` und `quota.env`. Zustand unter `~/.local/state/pocket-concierge/quota/` (`state.json`, Lesestand der Verläufe, Statuszeilen-Werte je Rolle) und wie bisher `paused-until`. Einstellungen optional in `/etc/pocket-concierge/quota.env`. `setup-host.sh` trägt in `~/.claude/settings.json` die Statuszeile `/usr/local/bin/pocket-quota statusline` ein, wenn keine gesetzt ist.

Kartenprofil `picpak-400x300` (Spec 014): Das PNG zeichnet `pocket-server` selbst mit Pillow aus `server/requirements.txt` im venv des Servers; `setup-host.sh` installiert es bei geänderter Prüfsumme der Anforderungen (`sudo pocket-update`). Kein node und kein Browser auf dem Server. Fehlt Pillow, antwortet nur der Bild-Endpunkt mit 503.

## Härtung H1: sudoers

**sudoers mit H1** (Spec 016, [contracts/sudoers.md](../../specs/016-haertung-h1/contracts/sudoers.md)):

| Datei | Inhalt |
| --- | --- |
| `/etc/sudoers.d/90-cloud-init-users` | von Cloud-Init; Zeile der Agenten-Kennung mit H1 auskommentiert (Original in `/etc/pocket-concierge/hardening/backup/`) |
| `/etc/sudoers.d/50-pocket-admin` | `<admin> ALL=(ALL:ALL) NOPASSWD: ALL` (von `pocket-hardening prepare`) |
| `/etc/sudoers.d/60-pocket-agent` | Allowlist der Agenten-Kennung: `pocket-update ""`, `pocket-status ""`, `pocket-restart role <rolle>` je Rolle, `server`, `watch`, `frontdoor`, `pocket-web-password --status` (abgekündigt, leitet weiter), `pocket-web-login status\|check`, `pocket-broker status [--short]\|lock`, `pocket-site` (Wrapper); `env_reset`, fester `secure_path` |

Alle Befehle der Allowlist zeigen über `/usr/local/bin` in den root-eigenen Klon `/opt/pocket-concierge`; Vorbedingung von H1 ist, dass darin nichts für die Agenten-Kennung schreibbar ist.

Mit H1 (ADR 48, **nicht gebaut**) soll `tailscale serve` statt auf `127.0.0.1:8080` auf einen Unix-Socket der Frontdoor zeigen, den nur `tailscaled` und nginx öffnen dürfen; dann können lokale Prozesse die Tailnet-Zone nicht mehr nachahmen.

## Playdate-App aus der CI (Spec 037)

Die App für den Playdate wird nicht auf dem Server und nicht beim Nutzer gebaut, sondern in GitHub Actions (`.github/workflows/pdx-build.yml`, ADR 72). Der Server hat damit nichts zu tun; er sieht die App erst, wenn sie sich koppelt.

| Teil | Ort | Hinweis |
| --- | --- | --- |
| Auslöser | Push und PR mit Änderungen unter `playdate/**` oder am Workflow; Tag `playdate-v*`; von Hand | PRs aus Forks bauen nicht (kein SDK-Download für fremden Code) |
| Playdate SDK 3.1.2 | je Lauf von `download.panic.com`, SHA-256 im Workflow, nur in `$RUNNER_TEMP` | kein `actions/cache`, nie im Artefakt (SDK-Lizenz: Nutzen ja, Weitergabe nein) |
| Artefakt `PocketConcierge-<sha7>.pdx.zip` | Actions, 30 Tage | nur `Pocket Concierge.pdx/`; Prüfjob sucht SDK-Pfade und `config.pdz`/`config.lua` |
| Release-Anhang | Release zum Tag `playdate-v*` | einziger Job mit `contents: write` |
| Weg aufs Gerät | play.date/account/sideload → am Gerät Einstellungen → Spiele | Adresse und Schlüssel erst am Gerät (Ablauf 4c) |

Das Tag-Präfix `playdate-` lässt Platz für Tags anderer Teile. Actions sind per Commit-SHA gepinnt, der Checkout behält keine Zugangsdaten.

## Architektur-Seite (Spec 019)

| Teil | Ort | Hinweis |
| --- | --- | --- |
| `pocket-architektur.service` (oneshot) + `.timer` (jede Minute) | systemd, Pocket-Benutzer | `PrivateNetwork=yes`, `ProtectSystem=strict`, `ProtectHome=read-only`, schreibt nur Ausgabe und Cache, `MemoryMax=1G`, `Nice=10`; Java mit 384 MB Heap |
| Pakete `default-jre-headless`, `graphviz`, `fonts-dejavu-core`, `fontconfig`, `python3-markdown-it` | apt, ohne Recommends | etwa 230 MB |
| `plantuml.jar` (MIT, Version und SHA-256 aus `tools/plantuml/plantuml.lock`) | `/usr/local/lib/pocket-concierge/plantuml/` | etwa 18 MB, wird nur ausgeführt |
| Ausgabe | `~/sites/architektur/` des Pocket-Benutzers | statisch, über `pocket-site` als `/architektur/` (Zone `public`, ohne SPA-Rückfall) |
| Cache | `~/.cache/pocket-architektur/` | gerenderte Diagramme je Prüfsumme, Fingerabdruck des letzten Baus |

Ein/Aus: `POCKET_CONCIERGE_ARCHITEKTUR` (Standard `1`). Kein Port, kein Netz, kein Token.

