# Anleitung: Härtung H1 – Rollen ohne allgemeines sudo

Stand: gebaut, **standardmäßig aus** (`POCKET_CONCIERGE_HARDENING=0`). Spec: [016](../specs/016-haertung-h1/spec.md).

Platzhalter: `<agent>` ist die Kennung, unter der die Rollen laufen (`POCKET_CONCIERGE_USER`), `<admin>` deine neue Admin-Kennung, `<server>` der Name des Servers im Tailnet.

## Worum es geht

Heute darf jede Rolle `sudo` ohne Passwort und ist damit root. Eine verführte oder kompromittierte Rolle könnte alles auf dem Server lesen und ändern, auch die Daten des Rechte-Brokers. Mit H1:

- Die Rollen behalten ihre Kennung `<agent>`, verlieren aber das allgemeine sudo. Es bleibt eine kurze Liste fester Befehle (Allowlist, unten).
- Du bekommst eine **eigene Admin-Kennung** `<admin>` mit sudo. Du meldest dich für Admin-Arbeit damit an.
- Alles andere, was root braucht (Pakete, Firewall, Dienste, Logs), fragt eine Rolle mit `pocket-priv` beim Broker an. Du siehst den Befehl wörtlich auf `/broker/` und gibst ihn mit einer frischen Anmeldung über GitHub frei.
- `sudo pocket-update` spielt Änderungen an Doku, Specs und Web-Oberfläche weiter ohne Rückfrage ein. Ändert sich etwas anderes (vor allem `host/`), braucht es deine Freigabe, gebunden an den Commit.

Mit `0` ändert sich nichts. Einschalten ist ein bewusster Schritt, den nur du machst.

## Vorbereitung

1. **Broker bestätigt über GitHub.** Die GitHub-Werte (OAuth App, Konto-ID) müssen auf `/broker/` eingetragen sein und pocket-server muss sie als gültig melden (`pocket-broker status`: „github_ready“, [Anleitung Broker](anleitung-broker.md), [Anleitung GitHub-Login](anleitung-github-login.md)). Solange das fehlt, gilt im Broker nur die einfache Bestätigung der Ersteinrichtung, und H1 lässt sich nicht einschalten.

2. **Admin-Kennung anlegen** (noch mit dem bisherigen Zugang):

   ```sh
   sudo pocket-hardening prepare --admin <admin>
   ```

   Das legt `<admin>` an (Home, Bash, Passwort gesperrt), schreibt `/etc/sudoers.d/50-pocket-admin` und trägt `POCKET_CONCIERGE_ADMIN_USER=<admin>` in `/etc/pocket-concierge/pocket-concierge.env` ein. SSH-Schlüssel kommen aus `POCKET_CONCIERGE_ADMIN_KEYS_FILE` (falls gesetzt) oder aus `~<agent>/.ssh/authorized_keys`; die Fingerabdrücke werden angezeigt. Prüfe, dass es **deine** Schlüssel sind. Schlüssel werden nur bei `prepare` übernommen, nie später automatisch.

3. **Tailscale SSH erlauben.** Meldest du dich per Tailscale SSH an, muss die ACL deines Tailnets die neue Kennung zulassen, zum Beispiel im Abschnitt `ssh`:

   ```json
   {"action": "accept", "src": ["autogroup:member"], "dst": ["autogroup:self"], "users": ["autogroup:nonroot"]}
   ```

   Oder statt `autogroup:nonroot` ausdrücklich `"<agent>", "<admin>"`.

4. **Login testen und bestätigen.** Das bisherige Terminal offen lassen, in einem **neuen** Terminal:

   ```sh
   ssh <admin>@<server>
   sudo pocket-hardening confirm-admin
   ```

   Das klappt nur, wenn du wirklich als `<admin>` angemeldet bist und sudo funktioniert. Erst damit gilt die Admin-Kennung als bereit.

5. **Prüfen:**

   ```sh
   sudo pocket-hardening check
   ```

   Alle Zeilen müssen `ok` sein. Sonst zeigt `FEHLT …`, was noch fehlt (Admin-Kennung, Bestätigung, Broker bestätigt über GitHub, Klon `/opt/pocket-concierge` nicht root-eigen).

## Aktivieren

Als `<admin>`:

```sh
sudo pocket-hardening on
```

Das setzt `POCKET_CONCIERGE_HARDENING=1` und richtet den Host neu ein. Gleichwertig: den Schalter in `pocket-concierge.env` von Hand setzen und `sudo pocket-update` ausführen.

`setup-host.sh` prüft die Vorbedingungen **vor** jeder Änderung. Fehlt etwas, bleibt sudo wie bisher und das Setup meldet „Härtung H1 NICHT aktiviert“ mit der Liste. Sonst:

- `/etc/sudoers.d/60-pocket-agent` mit der Allowlist (mit `visudo -c` geprüft),
- die Zeile `<agent> ALL=(ALL) NOPASSWD:ALL` in `/etc/sudoers.d/90-cloud-init-users` wird auskommentiert (Original in `/etc/pocket-concierge/hardening/backup/`),
- `<agent>` verlässt die Gruppen `sudo`, `admin`, `wheel`, `lxd`, `docker`, `disk` (gemerkt für den Rückweg),
- der root-Helfer `pocket-privd.socket` startet,
- die Frontdoor läuft unter der eigenen Kennung `pocket-frontdoor`,
- der Broker nimmt privilegierte Aktionen an, sein Web-Socket nur noch Verbindungen der Frontdoor, und die einfache Bestätigung der Ersteinrichtung (solange GitHub noch nicht gilt) braucht zusätzlich einen Einmal-Code vom Terminal (`sudo pocket-broker setup-code`).

## Prüfen

```sh
sudo pocket-hardening status        # als <admin>: „H1 aktiv“, sudo der Agenten-Kennung „nur Allowlist“
sudo -l -U <agent>                  # nur die Zeilen der Allowlist, kein ALL
```

Als `<agent>` (z. B. in einer Rolle oder per `ssh <agent>@<server>`):

```sh
sudo -n id                          # scheitert
sudo pocket-status                  # geht
pocket-priv request ufw-status --zweck "Test H1" --wait 5m
```

Die Anfrage erscheint auf `/broker/` unter „Privilegierte Aktionen“; der Concierge bekommt einen Hinweis. Nach deiner Freigabe (mit Bestätigung über GitHub) gibt `pocket-priv` die Ausgabe aus.

## Im Alltag

**Allowlist** (ohne Rückfrage, als `<agent>` mit `sudo`):

| Befehl | Wozu |
| --- | --- |
| `pocket-update` | Update; mit Freigabe, sobald sich mehr als Doku, Specs oder Web-Oberfläche ändert |
| `pocket-status` | Überblick |
| `pocket-restart role <rolle>`, `pocket-restart server`, `pocket-restart watch`, `pocket-restart frontdoor` | eigene Dienste neu starten (Frontdoor nur neu laden) |
| `pocket-web-login status`, `pocket-web-login check` | Anmeldung prüfen (`pocket-web-password --status` ist abgekündigt und leitet weiter) |
| `pocket-broker status [--short]`, `pocket-broker lock` | Broker prüfen, „Alles sperren“ |
| `pocket-site …` | Webseiten der Rollen anmelden (prüft alles selbst) |

Alles andere geht über **`pocket-priv`**:

```sh
pocket-priv katalog
pocket-priv request apt-install ripgrep --zweck "Suche im Repo" --wait 10m
pocket-priv request systemctl restart nginx.service --zweck "…"
pocket-priv request journal pocket-server.service 200 2h --zweck "Fehler suchen"
pocket-priv request raw --zweck "…" -- /usr/bin/chown <agent>:<agent> /srv/x
pocket-priv status <nummer> --wait 10m
```

Auf `/broker/` siehst du je Anfrage den Befehl wörtlich, argv, Umgebung, Zeitlimit, Klasse, Hash und den Zweck (eine Angabe der Rolle, nicht geprüft). Freigeben braucht eine **frische Anmeldung über GitHub** (Eigentümerkonto mit 2FA, höchstens 5 Minuten alt; die Bestätigung gilt bis 5 Minuten nach der Anmeldung für mehrere Aktionen, jede Freigabe bleibt an Anfrage, Hash, Art und Dauer gebunden):

- **einmalig** – immer möglich;
- **für 1 Stunde, 1 Tag oder 7 Tage** – nur für Dienste (`systemctl`) und Lesen (`journal`, `ufw-status`), und nur für **genau diesen Befehl** von **dieser Rolle**;
- Pakete, Firewall, Neustart, Update und freie Befehle (`raw`, rot markiert: voller root-Zugriff) gibt es nur einmalig.

**`pocket-update` mit Freigabe:** Die Bau-Rolle pusht und ruft `sudo pocket-update`. Bei Änderungen etwa in `host/` stellt `pocket-update` die Anfrage „pocket-update <commit>“ und wartet bis zu 15 Minuten (`POCKET_CONCIERGE_UPDATE_WAIT`). Auf `/broker/` siehst du die neuen Commits, den Diffstat und die Pfade außerhalb der Positivliste. Nach deiner Freigabe spielt root **genau diesen Commit** aus `/opt/pocket-concierge` ein, auch wenn `main` inzwischen weiter ist. Ohne Freigabe endet `pocket-update` mit „Update NICHT eingespielt“. Ist der Broker nicht erreichbar, steht das so da; als `<admin>` kannst du `sudo pocket-update` jederzeit ohne Freigabe ausführen.

**Kein Zugang zu GitHub?** Passkeys gibt es nicht mehr (`pocket-broker passkey-reset` entfällt). Ersatz ist, das GitHub-Konto wiederherzustellen (Wiederherstellungscodes von GitHub). Bis dahin: Ansehen, Ablehnen, Entziehen und „Alles sperren“ gehen weiter, Freigeben nicht; als `<admin>` geht `sudo` ohne Broker. Meldet pocket-server keine gültigen GitHub-Werte (ready=false, oder keine Antwort), öffnet sich die einfache Bestätigung der Ersteinrichtung, mit H1 nur mit `sudo pocket-broker setup-code` (als `<admin>`, Code gilt 15 Minuten, auf `/broker/` eingeben).

## Rückweg

Als `<admin>`:

```sh
sudo pocket-hardening off
```

Das stellt die gesicherten sudoers-Dateien und Gruppen wieder her, entfernt die Allowlist, setzt `POCKET_CONCIERGE_HARDENING=0` und richtet den Host neu ein (Frontdoor wieder unter `<agent>`, Broker ohne privilegierte Aktionen, Helfer aus). Die Admin-Kennung bleibt. Gleichwertig: Schalter auf 0 setzen und `sudo pocket-update`.

Wird der Schalter bei aktiver Härtung auf 1 gelassen und fällt eine Vorbedingung weg (z. B. Admin-Kennung gelöscht), nimmt das Setup H1 **nicht** von selbst zurück, sondern warnt. So bekommt keine Rolle root zurück, ohne dass du es willst.

**Notfall ohne Admin-Login** (z. B. Tailscale-ACL falsch geändert): Über die Konsole bzw. das Rettungssystem deines Anbieters den Datenträger einhängen und `/etc/pocket-concierge/hardening/backup/sudoers/90-cloud-init-users` nach `/etc/sudoers.d/` zurückkopieren (Modus 0440), `/etc/sudoers.d/60-pocket-agent` löschen und in `pocket-concierge.env` `POCKET_CONCIERGE_HARDENING=0` setzen. Deshalb vor dem Aktivieren Schritt 4 ernst nehmen.

## Was H1 nicht schützt

Ehrlich in [arc42, Kapitel 11](arc42/11-risiken.md): Rollen teilen weiter eine Kennung und können sich gegenseitig beeinflussen (H2 nicht geplant); pocket-server läuft weiter unter `<agent>`, Rollen können dort Sitzungen fälschen, `/broker/` lesen und, weil pocket-server auch die Bestätigung über GitHub vermerkt, im schlimmsten Fall eine solche Bestätigung vortäuschen und damit freigeben (mit Passkeys ging das nicht); `pocket-site` und `pocket-restart` können stören; eine freigegebene Aktion kann über ihr Ziel mehr bewirken als ihr Name sagt (Paket-Skripte laufen als root); root auf dem laufenden Host und der Anbieter bleiben außerhalb des Schutzes.
