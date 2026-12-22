# Anleitung: Netzgrenze – von außen nur das Tailnet

Stand: gebaut, **standardmäßig aus**. Spec: [064](../specs/064-netzgrenze/spec.md), Hintergrund und Quellen: [research.md](../specs/064-netzgrenze/research.md).

Platzhalter: `<server>` ist der Name des Servers im Tailnet, `<öffentliche-adresse>` seine Adresse im Internet.

## Worum es geht

Der Server braucht von außen nur Tailscale. Webseiten, Broker und Web-UI laufen über Tailscale Serve und Funnel, die Anmeldung per SSH über Tailscale SSH. Trotzdem lauscht sshd auf einer frischen Ubuntu-VM auf der öffentlichen Adresse. Es lässt niemanden herein, solange keine Schlüssel hinterlegt sind, ist aber unnötige Angriffsfläche.

Mit der Netzgrenze:

- **Firewall (UFW)**: Eingehend nur Verkehr über `tailscale0` und der direkte UDP-Port von Tailscale (41641). Alles andere von außen wird verworfen, auch SSH. Ausgehend bleibt alles erlaubt.
- **sshd**: `PermitRootLogin no`, `PasswordAuthentication no`, `KbdInteractiveAuthentication no` in `/etc/ssh/sshd_config.d/00-pocket-netzgrenze.conf`.
- **Unverändert**: Tailscale SSH (läuft in tailscaled, nicht in sshd), Tailnet-Webseiten, Funnel (kommt über die Tailscale-Verbindung an, nicht über einen offenen Port), DHCP, IPv6, Loopback.

`sudo pocket-update` schaltet nichts ein. Einschalten ist ein bewusster Schritt.

## Vorher prüfen

```sh
pocket-netzgrenze plan
```

zeigt die Vorbedingungen (Tailscale verbunden, `tailscale0` UP, `ufw` vorhanden) und jede geplante Änderung. Steht dort `ACHTUNG SSH-Sitzung über das öffentliche Netz`, bist du gerade über die öffentliche Adresse angemeldet; diese Sitzung bleibt bestehen, eine neue auf diesem Weg geht danach nicht mehr.

Außerdem in der Tailscale-Konsole: Für diesen Server den Ablauf des Schlüssels (Key Expiry) abschalten. Läuft er ab, ist der Server aus dem Tailnet raus und mit der Netzgrenze nur noch über die Rettungskonsole erreichbar.

## Einschalten mit Totmannschalter

1. In einer Sitzung **über das Tailnet** (z. B. `ssh <server>` mit Tailscale SSH):

   ```sh
   sudo pocket-netzgrenze an --probe 300
   ```

   Das sichert den bisherigen Zustand nach `/var/lib/pocket-concierge/netzgrenze/backup/`, legt das Drop-in an (geprüft mit `sshd -t` und `sshd -T`), setzt die UFW-Regeln, schaltet UFW ein und lädt sshd neu. Ein Timer nimmt alles nach 300 Sekunden wieder zurück, wenn du nicht bestätigst.

2. Dieses Terminal **offen lassen**. In einer **zweiten** Sitzung von einem anderen Gerät im Tailnet:

   ```sh
   ssh <server>
   pocket-netzgrenze status
   sudo pocket-netzgrenze status        # laufende UFW-Regeln und wirksame sshd-Werte
   ```

   Erwartet: `Netzgrenze: an, PROBEZEIT bis …`, in UFW `Anywhere on tailscale0 ALLOW IN` und `41641/udp ALLOW IN`, Vorgabe `deny (incoming)`; sshd `permitrootlogin no`.

3. Weitere Prüfungen (in der Probezeit):
   - Eine Tailnet-Webseite und, falls eingeschaltet, die öffentliche Funnel-Adresse im Browser öffnen.
   - Von einem Rechner **außerhalb** des Tailnets (Tailscale dort kurz aus): `ssh -o ConnectTimeout=5 root@<öffentliche-adresse>` läuft in einen Timeout.
   - `pocket-status` zeigt die Zeile `Netzgrenze: …`.

4. Klappt alles, in der zweiten Sitzung:

   ```sh
   sudo pocket-netzgrenze bestaetigen
   ```

   Klappt die zweite Sitzung nicht, nichts tun: Nach Ablauf der Frist stellt der Timer den alten Zustand her, und `pocket-status` zeigt `Netzgrenze: aus (vom Totmannschalter zurückgenommen …)`.

Ohne `--probe` schaltet `sudo pocket-netzgrenze an` sofort und dauerhaft ein. Bei einer offenen SSH-Sitzung über die öffentliche Adresse lehnt es das ab (außer mit `--trotzdem`).

## Rückweg

```sh
sudo pocket-netzgrenze aus
```

stellt den Zustand vor dem ersten Einschalten her: War UFW aus, wird es wieder ausgeschaltet; war es an, kommen die alten Regeln und Vorgaben zurück. Das Drop-in verschwindet (oder die frühere Datei gleichen Namens kommt zurück), sshd wird neu geladen. Die Sicherung wird mit Zeitstempel beiseitegelegt.

**Wenn das Tailnet nicht mehr geht** (Tailscale abgemeldet, Schlüssel abgelaufen, tailscaled startet nicht): Über die **Rettungskonsole des Hosters** (Konsole im Browser, unabhängig vom Netz) als root oder Admin-Kennung anmelden und dort `pocket-netzgrenze aus` ausführen, oder kurz von Hand:

```sh
ufw --force disable
rm -f /etc/ssh/sshd_config.d/00-pocket-netzgrenze.conf
systemctl try-reload-or-restart ssh.service
```

Danach Tailscale reparieren (`tailscale up …`) und die Netzgrenze neu einschalten. Für die Konsole braucht root bzw. die Admin-Kennung ein Passwort; prüfe vorher, dass du es hast.

## Neue Server

Mit `POCKET_CONCIERGE_NETZGRENZE=1` in `/etc/pocket-concierge/pocket-concierge.env` schaltet `setup-host.sh` die Netzgrenze selbst ein, sobald Tailscale verbunden ist (Empfehlung für neue Server). Standard ist 0: Dann ändert `setup-host.sh` bzw. `pocket-update` nichts, und es nimmt auch nie etwas zurück. Auf einem laufenden Server lieber den Weg oben mit Totmannschalter.

## Was die Netzgrenze nicht tut

- Keine Firewall des Hosters (vor der VM); die kann zusätzlich bestehen.
- Keine Weiterleitung: Ist der Server ein Subnet-Router oder Exit-Node, braucht es eigene Regeln (heute nicht der Fall).
- Kein Schutz innerhalb des Tailnets: Wer im Tailnet ist, erreicht alle Ports des Servers auf der Tailnet-Adresse. Wer was darf, regeln die ACLs des Tailnets.
