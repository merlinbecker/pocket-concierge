# Research: Härtung H1 (Entscheidungen im Plan, 2026-11-30)

Grundlage: [research.md 005](../005-rechte-broker/research.md), Abschnitte 2 (Bedrohungsmodell, Härtungsstufen) und 14 (privilegierte Aktionen, Allowlist, `pocket-update`). Hier nur, was beim Ausarbeiten neu entschieden oder gefunden wurde. Format: Entscheidung, Begründung, verworfene Alternativen.

**R1 Mensch zieht um, nicht die Rollen.** Die Agenten-Kennung bleibt; der Mensch bekommt eine Admin-Kennung. *Begründung:* Claude-Anmeldung, Remote Control, tmux-Sitzungen, Gedächtnis und Inboxen hängen am Home der Agenten-Kennung; ein Umzug wäre riskant und nicht nötig, weil die Rechte an der Kennung hängen, nicht am Namen. *Verworfen:* neue Dienst-Kennung für die Rollen (Skizze SK-001/SK-002).

**R2 Bestätigung des Admin-Logins.** setup-host kann nicht prüfen, ob Tailscale SSH die Admin-Kennung zulässt (ACL liegt in der Admin-Konsole). Deshalb muss der Nutzer sich einmal mit der Kennung anmelden und `sudo pocket-hardening confirm-admin` ausführen; das beweist Login und sudo zugleich. *Verworfen:* `lastlog`/`wtmp` auswerten (Tailscale SSH schreibt nicht zuverlässig dorthin), nur Existenz prüfen (sperrt aus, wenn die ACL fehlt).

**R3 Allgemeines sudo entfernen.** Cloud-Init schreibt `/etc/sudoers.d/90-cloud-init-users` mit `NOPASSWD:ALL` und setzt die Gruppe `sudo`. sudoers kennt kein „entziehen“ durch eine spätere Datei (die letzte passende Regel gilt je Befehl; `!ALL` ist laut `sudoers(5)` unzuverlässig). Deshalb werden die Zeilen der Agenten-Kennung in allen anderen Dateien auskommentiert (Sicherung), die Gruppen entfernt und das Ergebnis mit `sudo -l -U` geprüft. *Verworfen:* Datei löschen (enthält ggf. weitere Nutzer), `!ALL`.

**R4 Pfade müssen root gehören.** Jede sudoers-Zeile zeigt auf `/usr/local/bin/<tool>` → Symlink in den Klon `/opt/pocket-concierge`. Ist irgendein Teil davon für die Agenten-Kennung schreibbar, ist jede Zeile ein Weg zu root. Vorbedingung: Klon und Elternordner root-eigen, nichts darin für Gruppe/Andere schreibbar. Der Arbeitsklon der Bau-Rolle bleibt davon getrennt.

**R5 `pocket-status` las als root Dateien der Rollen.** `cat "$state_dir/version-$role"` hätte über einen Symlink jede root-lesbare Datei ausgegeben. Mit H1 (sudo) liest es solche Dateien als Agent (`runuser`). Gleiches Prinzip für `pocket-hardening prepare` beim Lesen von `authorized_keys`.

**R6 Frontdoor unter eigener Kennung.** Die Frontdoor lief unter der Agenten-Kennung. Eine Rolle konnte nginx per Signal beenden, Port 8080 übernehmen und eine gefälschte Broker-Seite zeigen (gleicher Origin, also gleiche Cookies und Passkey-Abfrage). Mit H1 läuft nginx als `pocket-frontdoor` (Gruppe der Agenten-Kennung für statische Seiten), Neustart über `pocket-restart frontdoor` ist nur `reload` (Port bleibt gebunden). *Verworfen:* nur Socket-Rechte (die Frontdoor wäre weiter fälschbar).

**R7 Web-Socket nur aus der cgroup der Frontdoor.** uvicorn reicht den Socket nicht an die Anwendung; deshalb prüft eine Unterklasse des HTTP-Protokolls von uvicorn in `connection_made` `SO_PEERCRED` und cgroup und schließt fremde Verbindungen. Der Rollen-Socket bleibt 0666 (Erkennung per cgroup). *Verworfen:* Socket 0660 mit Gruppe (der Broker müsste Mitglied einer Gruppe der Frontdoor werden, und Rollen könnten über nginx auf 8080 trotzdem hinein).

**R8 Passkey je Freigabe.** Der 15-Minuten-Step-up genügt für privilegierte Aktionen nicht: Wer die Sitzung (Cookie) in die Hand bekommt, könnte in der Zeit beliebige Aktionen freigeben. Jede Freigabe verlangt eine eigene WebAuthn-Bestätigung; der Server bindet die Challenge an `(Anfrage, Hash, Art, Dauer)` und nimmt sie genau einmal an.

**R9 Einrichtungsmodus mit Code.** Ohne Passkey könnte eine Rolle über die Frontdoor (gefälschte Kopfzeilen, gefälschte pocket-server-Sitzung) den ersten Passkey anlegen und danach alles freigeben. Mit H1: Einrichtungsmodus aus; Vorbedingung „Passkey vorhanden“; nach `passkey-reset` öffnet nur `sudo pocket-broker setup-code` (root außerhalb einer Rolle) für 15 Minuten, mit Code.

**R10 Rollen-Erkennung nur unter `system.slice`.** Eine Nutzer-Unit `pocket-role@x.service` im Nutzer-Manager hätte als Rolle `x` gegolten. Kein Rechtegewinn (gleiche Kennung), aber für die Anzeige „anfragende Rolle“ falsch. Korrigiert ohne Schalter (betrifft echte Rollen nicht).

**R11 Ausführung als kurzlebige Unit.** `systemd-run --wait --pipe --collect --service-type=exec -p RuntimeMaxSec=…` beendet Kindprozesse sicher und gibt eine leere Umgebung vom Dienstmanager; `--setenv` setzt nur `PATH`, `LANG`, `HOME` (und `DEBIAN_FRONTEND` für apt). `pocket-update` läuft mit `--no-block` als eigene Unit, weil setup-host den Broker neu startet.

**R12 Positivliste von `pocket-update`.** Siehe spec FR-016. Zusätzlich `git diff --no-renames`, damit eine Umbenennung von `host/x` nach `docs/x` beide Pfade zählt.

**R13 Privilegierte Aktionen ohne entsperrten Tresor.** Passkeys und Protokoll liegen im Broker (SQLite), nicht in OpenBao. Ein versiegelter Tresor würde nach jedem nächtlichen Reboot alle Wartung blockieren, ohne Schutz zu bringen. Was zählt, ist „Broker erreichbar, Passkey vorhanden, nicht gesperrt“.

**R14 Zeitspannen.** Nur für Klassen `dienst` und `lesen`, nur 1h, 1d, 7d, nur für dieselbe Identität und denselben Hash. Anfragen verfallen nach 24 h.
