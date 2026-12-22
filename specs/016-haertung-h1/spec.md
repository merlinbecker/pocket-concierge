# Feature Specification: Härtung H1 – Agenten ohne allgemeines sudo, privilegierte Aktionen über den Broker

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt, standardmäßig aus; Einschalten bleibt ein Schritt des Nutzers.

**Feature Branch**: `main`

**Created**: 2026-11-30 (Skizze), ausgearbeitet 2026-11-30

**Status**: **Gebaut, standardmäßig aus** (`POCKET_CONCIERGE_HARDENING=0`). Mit 0 ändert ein `pocket-update` nichts am Verhalten. Aktivieren ist ein bewusster Schritt des Nutzers: [`docs/anleitung-haertung.md`](../../docs/anleitung-haertung.md). Plan: [plan.md](plan.md), Aufgaben: [tasks.md](tasks.md).

**Input**: Entscheidung E1 des Nutzers vom 2026-11-30 („Die Härtung H1 – sudo für den Agenten-Nutzer eng begrenzen, eigene Admin-Kennung – kommt direkt danach als eigenes Vorhaben“), Nachtrag zu privilegierten Aktionen ([research.md 005, Abschnitt 14](../005-rechte-broker/research.md)) und die Vorgaben vom 2026-11-30 zur Ausarbeitung:

> **Korrektur vom 2026-11-30 (spät):** Im Tailnet darf der Nutzer allein über die Tailscale-Identität alles, auch privilegierte Aktionen freigeben ([Spec 005](../005-rechte-broker/spec.md)); Step-up und `setup-code` entfallen. Neue Vorbedingung für H1: eine nicht fälschbare Tailnet-Zone (`tailscale serve` auf einen Unix-Socket der Frontdoor), geprüft von `hardening_zone_problems`. Noch nicht gebaut; bis dahin lässt sich H1 nicht einschalten.

> **Erratum vom 2026-11-30 (abends):** Passkeys entfallen ([Spec 005, Erratum](../005-rechte-broker/spec.md)). Privilegierte Freigaben brauchen einen frischen Step-up über GitHub (Eigentümerkonto mit 2FA, höchstens 5 Minuten) statt einer Passkey-Bestätigung je Freigabe; die Bindung an Anfrage, Hash, Art und Dauer bleibt. Der Einmal-Code `pocket-broker setup-code` öffnet nicht mehr „den ersten Passkey“, sondern die einfache Bestätigung der Ersteinrichtung (nur solange GitHub nicht eingerichtet ist). Vorbedingung für H1 ist „Broker bestätigt über GitHub“ statt „Passkey vorhanden“.

- Die **Agenten-Kennung** (Unix-Nutzer der Rollen) verliert das allgemeine sudo. Es bleibt eine enge sudoers-Allowlist ohne Rückfrage, nur mit festen Argumentvektoren, keine Platzhalter mit Leerzeichen-Risiko; jede Zeile kritisch geprüft.
- Eine **eigene Admin-Kennung** für den Menschen mit sudo und SSH-Schlüssel aus der bisherigen `authorized_keys` des Agenten oder einer konfigurierten Quelle. Ohne funktionierende Admin-Kennung wird H1 **nicht** aktiviert; niemand sperrt sich aus.
- **`pocket-update`**: Änderungen außer Doku, Specs und Web-Oberfläche brauchen eine Freigabe per Passkey im Broker, gebunden an den Commit-Hash; root spielt genau diesen Commit aus dem eigenen Klon ein. Ohne aktiven Broker eine verständliche Meldung; das Update wartet bzw. endet.
- **Privilegierte Aktionen** über den Broker: Katalog mit typisierten Parametern, Freigabe einmalig oder für eine Zeitspanne nur für exakt dieselbe Aktion samt Parametern; Pakete, Netzwerk, Firewall und freie Befehle nur einmalig; root-Helfer mit Socket-Aktivierung, `execve` ohne Shell, leere Umgebung, Zeitlimit, begrenzte und bereinigte Ausgabe; Hash der Anzeige gleich Hash der Ausführung; `--wait`; Hinweis an den Concierge.
- Alles hinter **`POCKET_CONCIERGE_HARDENING=1`** (Standard 0).
- **Broker-Sockets** (heute 0666) und lokal fälschbare Frontdoor-Kopfzeilen prüfen und verbessern, soweit sinnvoll.
- Ehrliche **Restrisiken** in arc42 Kapitel 11.

## Überblick

Heute läuft jede Rolle unter einer Kennung mit `sudo NOPASSWD:ALL` (Cloud-Init). Eine kompromittierte oder verführte Rolle ist damit root, und der Broker schützt Geheimnisse nicht vor ihr (Bedrohungsmodell 005, Stufe B). H1 macht den Broker zur echten Grenze:

Das Bild zeigt, warum der Broker mit H1 zur echten Grenze wird: Nur der Mensch hat volles sudo; Rollen kommen an root nur über eine kurze Allowlist oder über eine Freigabe im Broker, die `pocket-privd` ohne Shell ausführt.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(m, "Mensch", "Admin-Kennung")
Person(n, "Nutzer im Browser")
System_Boundary(ak, "Agenten-Kennung") {
  Container(r, "Rollen, pocket-server, Watcher", "")
}
Container(a, "sudo-Allowlist", "", "pocket-update, pocket-restart, pocket-site, Status")
Container(b, "pocket-broker", "")
Container(h, "pocket-privd", "root, Socket-Aktivierung")
System(root, "root")
Rel_D(r, a, "sudo, nur Allowlist")
Rel_D(r, b, "pocket-priv request")
Rel_D(n, b, "Passkey je Freigabe")
Rel_D(b, h, "Aktion, Parameter, Hash")
Rel_D(h, root, "execve ohne Shell")
Rel_D(a, root, "")
Rel_D(m, root, "sudo ALL")
@enduml
```

Die Rollen bleiben unter ihrer bisherigen Kennung. Nicht die Rollen ziehen um, sondern der **Mensch bekommt eine neue Admin-Kennung**. Das vermeidet den Umzug von Home, Claude-Anmeldung, Remote Control, tmux und Gedächtnis (Annahme A1).

## User Scenarios & Testing

### User Story 1 – Rollen sind nicht mehr root (Priorität: P1)

Nach dem Aktivieren kann eine Rolle nur noch die Befehle der Allowlist mit `sudo` aufrufen. `sudo bash`, `sudo -i`, `sudo cat /etc/shadow` scheitern.

**Unabhängiger Test**: `sudo -l -U <agent>` zeigt nur die Allowlist; `visudo -c` ist sauber; `sudo -n true` als Agent scheitert.

**Akzeptanz**:
1. **Given** H1 aktiv, **When** eine Rolle `sudo -n id` aufruft, **Then** lehnt sudo ab.
2. **Given** H1 aktiv, **When** eine Rolle `sudo pocket-restart role <name>` aufruft, **Then** startet genau diese Rollen-Unit neu.
3. **Given** H1 aktiv, **When** eine Rolle `sudo pocket-restart role 'x ssh'` oder eine unbekannte Rolle angibt, **Then** lehnt sudo (keine passende Zeile) bzw. der Wrapper ab.

### User Story 2 – Der Mensch behält Zugang (Priorität: P1)

Der Nutzer legt eine Admin-Kennung an, meldet sich damit per SSH an und bestätigt das. Erst dann lässt sich H1 einschalten. Über die Admin-Kennung kommt er jederzeit zurück.

**Akzeptanz**:
1. **Given** keine bestätigte Admin-Kennung, **When** `POCKET_CONCIERGE_HARDENING=1` und `pocket-update`, **Then** bricht das Setup die Härtung mit Begründung ab und **ändert nichts** an sudo (Agent behält seine Rechte).
2. **Given** bestätigte Admin-Kennung, **When** H1 aktiv, **Then** hat die Admin-Kennung weiter `sudo` und kann H1 mit `sudo pocket-hardening off` zurücknehmen.
3. **Given** H1 aktiv, **When** die Admin-Kennung gelöscht wurde, **Then** nimmt setup-host die Härtung **nicht** zurück, warnt aber laut (kein automatischer Weg zu root für Rollen).

### User Story 3 – `pocket-update` mit Freigabe (Priorität: P1)

Die Bau-Rolle pusht und ruft `sudo pocket-update`. Ändern sich nur Doku, Specs oder Web-Oberfläche, spielt root ohne Rückfrage ein. Sonst entsteht eine Anfrage im Broker mit Commit-Hash, Commit-Liste und Diffstat; nach Freigabe per Passkey spielt root genau diesen Commit ein.

**Akzeptanz**:
1. **Given** H1 aktiv, Unterschied nur in `docs/`, **When** `sudo pocket-update`, **Then** wird ohne Anfrage eingespielt.
2. **Given** H1 aktiv, Unterschied in `host/`, **When** `sudo pocket-update`, **Then** entsteht eine Anfrage „pocket-update <hash>“, die Rolle wartet (Standard 15 Minuten) und endet mit klarer Meldung, wenn keine Freigabe kommt.
3. **Given** Freigabe für Commit X, **When** `main` inzwischen auf Y steht, **Then** wird X eingespielt, nicht Y.
4. **Given** Broker nicht erreichbar, **When** Freigabe nötig, **Then** Meldung „Freigabe nötig, Broker nicht erreichbar; Update nicht eingespielt“ und Exit-Code ≠ 0.

### User Story 4 – Privilegierte Aktion anfragen und freigeben (Priorität: P2)

Eine Rolle braucht ein Paket: `pocket-priv request apt-install ripgrep --zweck "Suche im Repo" --wait 10m`. Der Concierge bekommt einen Hinweis, der Nutzer sieht auf `/broker/` den Befehl wörtlich, Zweck, Rolle und Hash und gibt mit Passkey frei. Der Helfer führt aus, die Rolle bekommt Exit-Code und Ausgabe.

**Akzeptanz**:
1. **Given** Freigabe „1 Tag“ für `journal pocket-server.service 200`, **When** dieselbe Rolle dieselbe Aktion mit denselben Parametern erneut anfragt, **Then** läuft sie ohne neue Freigabe; mit anderen Parametern entsteht eine neue Anfrage.
2. **Given** eine Aktion der Klassen Paket, Netzwerk, Firewall, System, Update oder raw, **When** der Nutzer „für eine Zeitspanne“ wählt, **Then** lehnt der Broker ab (nur einmalig).
3. **Given** ein Parameter mit Leerzeichen oder Shell-Metazeichen, **When** angefragt, **Then** Ablehnung mit Exit-Code 2, ohne Anfrage im Broker.
4. **Given** der Katalog baut für die Freigabe ein anderes argv als angezeigt (z. B. verändertes Programm), **When** ausgeführt, **Then** verweigert der Helfer wegen Hash-Abweichung.

### User Story 5 – Rückweg (Priorität: P2)

Über die Admin-Kennung: `sudo pocket-hardening off` stellt die gesicherten sudoers-Dateien und Gruppen wieder her, setzt den Schalter auf 0 und richtet den Host neu ein.

### User Story 6 – Broker-Sockets (Priorität: P3)

Mit H1 nimmt der Web-Socket des Brokers nur Verbindungen aus der cgroup der Frontdoor an; die Frontdoor läuft unter einer eigenen Kennung, die Rollen weder beenden noch ersetzen können. Freigaben privilegierter Aktionen brauchen je Freigabe eine frische Passkey-Bestätigung, gebunden an Anfrage, Hash, Art und Dauer.

### Edge Cases

- Admin-Kennung existiert, aber Login nie bestätigt → keine Aktivierung.
- Repo-Klon `/opt/pocket-concierge` oder einer seiner Pfade für die Agenten-Kennung schreibbar → keine Aktivierung (sonst wäre jede sudoers-Zeile ein Weg zu root).
- Noch kein Passkey im Broker → keine Aktivierung (sonst könnte eine Rolle im Einrichtungsmodus den ersten Passkey anlegen).
- Cloud-Init schreibt `90-cloud-init-users` nur beim ersten Start einer Instanz; nach einem Neubau ist das allgemeine sudo zurück, bis setup-host wieder läuft (Restrisiko).
- `pocket-update` mit unverändertem Commit → spielt ohne Rückfrage ein (bereits eingespielter Code).
- Freigegebene Anfrage verfällt nach 24 Stunden, wenn sie nicht entschieden wurde.
- Broker-Neustart während einer laufenden Aktion → Anfrage bleibt „läuft“ und wird beim Start als „abgebrochen (Broker neu gestartet)“ markiert; `pocket-update` läuft als eigene Unit weiter.

## Requirements

### Schalter und Aktivierung

- **FR-001**: Alles hinter `POCKET_CONCIERGE_HARDENING` in `pocket-concierge.env` (Standard 0). Mit 0 und ohne frühere Aktivierung ändert setup-host nichts an sudoers, Gruppen, Diensten oder Broker-Einstellungen; neue Unit-Dateien werden kopiert, aber nicht aktiviert.
- **FR-002**: Mit 1 prüft setup-host **vorher** (Vorbedingungen, alle nötig): (a) `POCKET_CONCIERGE_ADMIN_USER` gesetzt, ungleich Agenten-Kennung und root; (b) Kennung existiert, hat Login-Shell und Home; (c) sudoers-Datei der Admin-Kennung vorhanden und gültig, `sudo -l -U <admin>` zeigt `ALL`; (d) Login bestätigt (`sudo pocket-hardening confirm-admin` aus einer Sitzung der Admin-Kennung); (e) Repo-Klon und Pfade für die Agenten-Kennung nicht schreibbar; (f) Broker hat mindestens einen Passkey (oder ist abgeschaltet, dann Warnung). Fehlt etwas: Warnung mit Liste, H1 bleibt aus, sonst läuft das Setup normal weiter.
- **FR-003**: Aktivieren: sudoers-Allowlist schreiben (geprüft mit `visudo -cf`), Zeilen der Agenten-Kennung in anderen sudoers-Dateien auskommentieren (Sicherung), Agent aus den Gruppen `sudo`, `admin`, `wheel`, `lxd`, `docker`, `disk` entfernen (Sicherung), danach `sudo -l -U <agent>` prüfen: kein `ALL` mehr. Marker `/etc/pocket-concierge/hardening/active`.
- **FR-004**: Rückweg mit Schalter 0 (nach früherer Aktivierung) oder `sudo pocket-hardening off`: Sicherungen zurück, Allowlist entfernen, Gruppen wieder hinzufügen, Frontdoor wieder unter der Agenten-Kennung, Broker-Einstellungen wie vorher, Helfer aus. Die Admin-Kennung bleibt.

### Admin-Kennung

- **FR-005**: `sudo pocket-hardening prepare [--admin <name>]` legt die Kennung an (Home, `/bin/bash`, gesperrtes Passwort), schreibt `/etc/sudoers.d/50-pocket-admin` (`<admin> ALL=(ALL:ALL) NOPASSWD: ALL`, geprüft) und übernimmt SSH-Schlüssel aus `POCKET_CONCIERGE_ADMIN_KEYS_FILE` oder, falls nicht gesetzt, aus `~<agent>/.ssh/authorized_keys` (gelesen als Agent, jede Zeile mit `ssh-keygen -l` geprüft, Fingerabdrücke angezeigt). Schlüssel werden **nur** bei `prepare` übernommen, nie automatisch bei `pocket-update` (sonst könnte eine Rolle eigene Schlüssel einschleusen).
- **FR-006**: Zugang per Tailscale SSH braucht keine Schlüssel, aber eine ACL, die die Admin-Kennung erlaubt (Anleitung).
- **FR-007**: `sudo pocket-hardening confirm-admin` gilt nur, wenn `SUDO_USER` die Admin-Kennung ist und auf einem Terminal läuft; schreibt die Bestätigung mit Zeit.

### Allowlist (sudoers, ohne Rückfrage)

- **FR-008**: Datei `/etc/sudoers.d/60-pocket-agent`, nur feste Argumentvektoren (`""` = keine Argumente), keine `*`, `Defaults` mit `env_reset` und festem `secure_path`. Einzige Zeile mit freien Argumenten: `pocket-site` (Wrapper prüft Unterbefehl, Name, Ordner, Upstream selbst; siehe Tabelle).

| Zeile | Bewertung |
| --- | --- |
| `pocket-update ""` | Ohne Argumente. Mit H1 nur nach Freigabe bzw. Positivliste (FR-013). `--apply` ist über sudo nicht erreichbar. |
| `pocket-status ""` | Nur Lesen. Liest Dateien im Home der Rollen als Agent (`runuser`), nie als root, damit kein Symlink auf `/etc/shadow` ausgegeben wird. |
| `pocket-restart role <name>` (je konfigurierte Rolle eine Zeile), `pocket-restart server`, `pocket-restart watch`, `pocket-restart frontdoor` | Wrapper statt `systemctl restart pocket-role@*` (in sudoers passt `*` auch auf Leerzeichen). Frontdoor nur `reload` (kein Freigeben des Ports). Höchstens Störung. |
| `pocket-web-password --status`, `pocket-web-login status`, `pocket-web-login check` | Nur Lesen, ohne Hash oder Secret. |
| `pocket-broker status`, `pocket-broker status --short`, `pocket-broker lock` | Status ohne Namen von Geheimnissen; „Alles sperren“ kann nur Rechte nehmen. Nicht: `passkey-reset`, `setup-code`, `seal`, `reset-vault`, `spool`. |
| `pocket-site` (Argumente frei) | Wrapper mit eigener Prüfung (Name nach Muster, Ordner unter dem Home, Upstream nur `127.0.0.1` und nicht die Ports von pocket-server und Frontdoor, `nginx -t`); schreibt nur die Frontdoor-Konfiguration. Kann Seiten anderer Rollen entfernen (Störung, kein root). |

- **FR-009**: Neuer Wrapper `pocket-restart role <name>|server|watch|frontdoor`: prüft den Namen gegen `POCKET_CONCIERGE_ROLES`, ruft `systemctl restart -- <unit>` bzw. `reload` für die Frontdoor; nichts sonst.

### Privilegierte Aktionen

- **FR-010**: Rollen fragen mit `pocket-priv request <aktion> [param …] --zweck "…" [--wait 10m]` an; `pocket-priv status <id> [--wait]`, `pocket-priv list`, `pocket-priv katalog`. Rolle per cgroup erkannt. Ohne H1: Fehler „nur mit Härtung H1“.
- **FR-011**: Der Broker lässt den Helfer die Anfrage **rendern** (Katalog nur im Helfer): kanonische Form `{"v":1, "action", "argv", "env", "cwd", "timeout", "inputs"}` als JSON mit sortierten Schlüsseln, SHA-256 darüber. Anzeige auf `/broker/`: argv wörtlich (als Liste und shell-quotiert), Zweck (als Angabe der Rolle markiert), Rolle, Klasse, Hash, Zusatzinfo (bei `pocket-update` Commit-Liste und Diffstat). `raw` rot markiert („voller root-Zugriff“).
- **FR-012**: Freigabe je Anfrage mit **frischer Passkey-Bestätigung**, deren Challenge an Anfrage-ID, Hash, Art und Dauer gebunden ist (kein 15-Minuten-Step-up). Arten: einmalig; Zeitspanne (1h, 1d, 7d) nur für Klassen `dienst` und `lesen` und nur für denselben Hash und dieselbe Identität. Ablehnen und Entziehen ohne Passkey.
- **FR-013**: Ausführung durch `pocket-privd` (root, `pocket-privd.socket` mit Socket-Aktivierung, Socket nur für die Broker-Kennung, zusätzlich `SO_PEERCRED`): baut argv selbst, vergleicht den Hash, prüft zur Laufzeit (Programm, Units und ihre Programme root-eigen und nicht schreibbar), führt per `systemd-run --wait --pipe` als kurzlebige Unit aus (`execve`, keine Shell, Umgebung nur `PATH`, `LANG`, `HOME` und ggf. `DEBIAN_FRONTEND`, `cwd=/`, `RuntimeMaxSec`, stdin leer), Ausgabe höchstens 64 KB, ANSI- und Steuerzeichen entfernt, bekannte Token-Muster ersetzt. Ergebnis zurück an den Broker, im Protokoll (ohne Ausgabe), Hinweis an den Concierge.
- **FR-014**: Parameter: nur `[A-Za-z0-9@%+=:,./_-]`, typisiert (Paketname nach Debian-Regel, Unit-Name, Zahl mit Grenzen, Aufzählung, Commit als 40 Hex-Zeichen, Dauer); typisierte Parameter beginnen nie mit `-`. Leerzeichen und Shell-Metazeichen werden überall abgewiesen, auch bei `raw`.
- **FR-015**: Katalog (erste Fassung):

| Aktion | Parameter | argv | Klasse | Freigabe |
| --- | --- | --- | --- | --- |
| `apt-install` | 1–10 Paketnamen | `/usr/bin/apt-get install -y --no-install-recommends <pakete>` | paket | einmalig |
| `apt-update` | – | `/usr/bin/apt-get update` | paket | einmalig |
| `systemctl` | `restart\|start\|stop\|reload\|enable\|disable`, Unit | `/usr/bin/systemctl <verb> -- <unit>` | dienst | einmalig oder Zeitspanne |
| `journal` | Unit, Zeilen (1–5000, Standard 200), seit (z. B. `2h`) | `/usr/bin/journalctl --no-pager -o short-iso -u <unit> -n <n> [--since=-2h]` | lesen | einmalig oder Zeitspanne |
| `ufw-status` | – | `/usr/sbin/ufw status verbose` | lesen | einmalig oder Zeitspanne |
| `ufw-allow`, `ufw-deny` | Port (1–65535), `tcp\|udp` | `/usr/sbin/ufw allow\|deny <port>/<proto>` | firewall | einmalig |
| `ufw-delete-allow` | Port, `tcp\|udp` | `/usr/sbin/ufw --force delete allow <port>/<proto>` | firewall | einmalig |
| `reboot` | – | `/usr/bin/systemctl reboot` | system | einmalig |
| `pocket-update` | Commit (40 Hex) | `/usr/local/bin/pocket-update --apply <commit>` (als eigene Unit, läuft weiter, wenn der Broker neu startet) | update | einmalig |
| `raw` | Programm (absoluter Pfad, root-eigen) und Argumente | wörtlich | raw | einmalig, rot |

  Gesperrte Units für `systemctl` und `journal`-unabhängig: `ssh`, `sshd`, `tailscaled`, `dbus*`, `systemd-*`, `pocket-privd*` (Zugang und Helfer nicht abschießbar).

### `pocket-update`

- **Nachtrag 2026-12-22 (Spec 065)**: `server/web/` gehört nicht mehr zur Positivliste. Die Web-Oberfläche läuft auf derselben Herkunft wie `/broker/`; eine Änderung dort braucht deshalb dieselbe Freigabe wie Code.
- **FR-016**: Mit H1: `git fetch` in den root-eigenen Klon `/opt/pocket-concierge`, Vergleich mit dem eingespielten Commit (`HEAD`). **Positivliste ohne Rückfrage**: Pfade unter `docs/`, `specs/`, `server/web/` und `README.md` im Wurzelverzeichnis. Alles andere (vor allem `host/`, `broker/`, `server/*.py`, Abhängigkeitslisten, Vorlagen, `infra/`, `.github/`, Umbenennungen von oder nach außerhalb) braucht eine Freigabe.
  - **Begründung**: root führt `host/` aus, installiert Abhängigkeiten aus `*/requirements.txt` und startet die Python-Dienste aus `server/` und `broker/` neu (pocket-broker unter eigener Kennung: eine Änderung dort hebelt die Freigaben aus). Vorlagen werden zu Anweisungen neuer Rollen. `docs/` und `specs/` liest nur der Mensch bzw. ein Agent; `server/web/` sind statische Dateien, die pocket-server unter der Agenten-Kennung ausliefert (keine neuen Rechte). Die Broker-Seite (`broker/pocket_broker/static/`) gehört **nicht** zur Positivliste, weil sie die Freigaben anzeigt.
- **FR-017**: Freigabe nötig und Aufruf durch die Agenten-Kennung: `pocket-update` stellt als Agent (`runuser`, gleiche cgroup) die Anfrage `pocket-priv request pocket-update <commit> --wait <POCKET_CONCIERGE_UPDATE_WAIT, Standard 15m>`; meldet „freigegeben, läuft als Unit …“, „abgelehnt“, „wartet noch, Update nicht eingespielt“ oder „Broker nicht erreichbar/gesperrt, Freigabe nötig“. Aufruf durch die Admin-Kennung oder root am Terminal: direkt einspielen (der Mensch ist ohnehin root).
- **FR-018**: `pocket-update --apply <commit>` nur als root ohne `SUDO_USER`; prüft Format, holt `origin`, verlangt, dass der Commit Vorfahre von `origin/<ref>` ist, `git checkout --detach <commit>`, dann setup-host.
- **FR-019**: Mit Schalter 0 verhält sich `pocket-update` wie bisher (`reset --hard origin/<ref>`).

### Broker-Sockets und Einrichtungsmodus

- **FR-020**: Mit H1 läuft die Frontdoor (nginx) unter der eigenen Kennung `pocket-frontdoor` (Mitglied der Gruppe der Agenten-Kennung, damit statische Seiten lesbar bleiben). Rollen können sie nicht mehr per Signal beenden und ihren Port nicht übernehmen.
- **FR-021**: Mit H1 nimmt der Web-Socket des Brokers nur Verbindungen aus der cgroup `pocket-frontdoor.service` an (`SO_PEERCRED` + cgroup, wie beim Rollen-Socket). Der Rollen-Socket bleibt 0666 (Erkennung per cgroup).
- **FR-022**: Mit H1 ist der Einrichtungsmodus aus; nach `sudo pocket-broker passkey-reset` öffnet ihn nur `sudo pocket-broker setup-code` (nur root außerhalb einer Rollen-cgroup): Einmal-Code, 15 Minuten gültig, beim ersten Passkey einzugeben.
- **FR-023**: Admin-Endpunkte des Rollen-Sockets außer `lock` verlangen mit H1 zusätzlich die Identität `admin` (root außerhalb eines Dienstes).
- **FR-024**: Rollen-Erkennung nur unter `system.slice` (eine Nutzer-Unit gleichen Namens unter `user.slice` gilt nicht als Rolle).

### Status und Doku

- **FR-025**: `pocket-status` und `pocket-hardening status` zeigen H1 (aus, aktiv, Vorbedingungen fehlen) und die Admin-Kennung.
- **FR-026**: Anleitung `docs/anleitung-haertung.md`: Vorbereitung (Admin-Kennung anlegen, SSH-Login prüfen, bestätigen), Aktivieren, Prüfen, Rückweg. arc42 5, 6, 7, 8, 9, 11, 12, 13; `docs/rollen.md`, `docs/poc-setup.md`, Vorlagen der Rollen.

## Annahmen

- **A1**: Die Rollen bleiben unter der bisherigen Kennung; der Mensch bekommt eine neue. Kein Umzug von Home, Claude-Anmeldung oder Remote Control. Die Skizze (SK-001, „neue Dienst-Kennung für die Rollen“) ist damit abgelöst.
- **A2**: pocket-server bleibt unter der Agenten-Kennung (eigene Kennung wäre Spec 015/H1b). Eine Rolle kann deshalb weiter Web-Sitzungen von pocket-server fälschen und `/broker/` über die Frontdoor **lesen**; verändern kann sie dort nichts ohne Passkey.
- **A3**: Privilegierte Aktionen brauchen den laufenden Broker und einen Passkey, aber **keinen entsperrten Tresor** (Passkeys liegen im Broker, nicht in OpenBao). „Alles sperren“ sperrt auch privilegierte Aktionen.
- **A4**: Die Admin-Kennung hat `NOPASSWD: ALL`. Ihr Schutz ist der Zugang (Tailscale-SSH-ACL bzw. Schlüssel). Wer ein sudo-Passwort will, setzt eines und ändert die Datei von Hand (Anleitung).
- **A5**: Die Bestätigung des Admin-Logins schützt vor Aussperren, nicht vor einem Angreifer: Vor H1 ist die Agenten-Kennung root und könnte sie fälschen.
- **A6**: Offene Anfragen für privilegierte Aktionen verfallen nach 24 Stunden; Zeitspannen höchstens 7 Tage.
- **A7**: Die Positivliste von `pocket-update` gilt für den Unterschied zwischen eingespieltem und neuem Commit, auch wenn dazwischen mehrere Commits liegen.

## Success Criteria

- **SC-001**: Mit H1 hat die Agenten-Kennung laut `sudo -l -U` keine Zeile mit `ALL` und keine mit `*`.
- **SC-002**: Ohne bestätigte Admin-Kennung bricht die Aktivierung ab, bevor sudoers oder Gruppen geändert werden (Host-Test).
- **SC-003**: Hash der Anzeige gleich Hash der Ausführung; jede Abweichung verhindert die Ausführung (pytest).
- **SC-004**: Parameter mit Leerzeichen oder Metazeichen (`; | & $ \` < > ( ) * ? ! ' " \ ~ { }` und Steuerzeichen) werden abgewiesen (pytest).
- **SC-005**: `visudo -c` für die erzeugten Dateien und shellcheck laufen in der CI.
- **SC-006**: Mit Schalter 0 sind sudoers, Gruppen, Units der Frontdoor und `broker.env` nach `pocket-update` byte-gleich (Host-Test für die Erzeuger).

## Betroffene arc42-Kapitel

05 (pocket-privd, pocket-priv, pocket-restart, pocket-hardening), 06 (Szenario Q: privilegierte Aktion, `pocket-update` mit Freigabe), 07 (Kennungen, sudoers, Sockets), 08 (Sicherheit, Härtungsstufen), 09 (ADR), 11 (Restrisiken), 12, 13.
