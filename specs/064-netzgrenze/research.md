# Research: Netzgrenze

Stand 2026-12-22. Quellen: Tailscale-Doku (abgerufen am selben Tag), Ubuntu-Standardregeln von UFW.

## R1 – UFW mit Tailscale: was offen bleiben muss

**Quelle**: [Tailscale: Secure a server with Tailscale and UFW (Ubuntu)](https://tailscale.com/kb/1077/secure-server-ubuntu).

Die Anleitung empfiehlt genau die Folge, die `pocket-netzgrenze an` ausführt: `ufw default deny incoming`, `ufw default allow outgoing`, `ufw allow in on tailscale0`, die öffentliche Regel für 22/tcp löschen, `ufw reload` bzw. sshd neu starten. Wörtlich: „The best way to secure a server with Tailscale is to accept connections from Tailscale.“ Danach bleibe nur „Anywhere on tailscale0“, „meaning SSH can only occur over Tailscale“. Als Schutz gegen Aussperren lässt die Anleitung zuerst den Weg über die Tailnet-Adresse prüfen und warnt vor ablaufenden Schlüsseln des Knotens (Key Expiry); für einen Server empfiehlt sie, den Ablauf abzuschalten. Den Rückweg über die Konsole des Hosters nennt sie ausdrücklich.

**Prüfung**: Die Anleitung sagt nichts über eingehendes UDP 41641 und nichts über DERP. Das ergänzt R2.

## R2 – Ports, die Tailscale braucht

**Quelle**: [Tailscale: What firewall ports should I open to use Tailscale?](https://tailscale.com/kb/1082/firewall-ports).

„Most of the time, you don't need to open any firewall ports for Tailscale.“ Alle genannten Regeln sind ausgehend: TCP 443 zu den DERP-Relais (Datenverbindungen über HTTPS), UDP von 41641 zu beliebigen Zielen (WireGuard direkt), UDP 3478 (STUN), optional TCP 80. Für Linux zeigt die Seite zusätzlich `sudo ufw allow 41641/udp`.

**Entscheidung**: Ausgehend bleibt alles erlaubt (`default allow outgoing`); Antworten auf ausgehende Verbindungen lässt UFW über Conntrack (`ESTABLISHED,RELATED` in `before.rules`) ohnehin herein. Eingehend wird 41641/udp zusätzlich erlaubt, damit andere Knoten direkte Verbindungen aufbauen können und nicht über DERP ausweichen müssen. Ohne diese Regel funktioniert Tailscale weiter, nur eventuell langsamer.

## R3 – Tailscale SSH ist unabhängig von sshd

**Quelle**: [Tailscale SSH](https://tailscale.com/kb/1193/tailscale-ssh).

`tailscale set --ssh` „configures tailscaled to intercept all traffic from your tailnet that is routed to port 22 on the Tailscale IP address“. Und: „Your SSH configuration (/etc/ssh/sshd_config) and keys (~/.ssh/authorized_keys) files will not be modified.“ Daraus folgt: `PermitRootLogin no` im Drop-in betrifft Tailscale SSH nicht; der heutige Zugang (Tailscale SSH) bleibt. Läuft Tailscale SSH nicht, bleibt OpenSSH über die Tailnet-Adresse erreichbar (UFW erlaubt alles auf `tailscale0`), dann aber nur mit Schlüssel.

## R4 – Funnel und Serve

**Quelle**: [Tailscale Funnel](https://tailscale.com/kb/1223/funnel).

Die öffentlichen DNS-Namen zeigen auf Funnel-Relais, nicht auf den Server: „These DNS servers respond with the IP address of a Funnel relay server, not your device's IP address.“ Das Relais „creates a TCP proxy to your device over Tailscale“; „The Tailscale server running on your device receives the encrypted request“. Und: „It ensures that your device's IP address is never exposed to the internet.“

**Prüfung**: Funnel-Verkehr kommt also über die Tailscale-Verbindung (WireGuard über UDP 41641 bzw. über DERP, beides von tailscaled aufgebaut) bei tailscaled an, nicht über einen eingehenden TCP-Port der öffentlichen Schnittstelle. tailscaled terminiert TLS selbst und reicht an die Frontdoor auf `127.0.0.1` weiter (Loopback bleibt bei UFW immer offen, `before.rules`). Serve im Tailnet läuft ebenso über `tailscale0` bzw. tailscaled. Die Netzgrenze lässt beides unberührt. Der Befund passt dazu: Port 443 lauscht nur auf der Tailnet-Adresse.

## R5 – Reihenfolge der sshd-Einstellungen

`sshd_config(5)`: „For each keyword, the first obtained value will be used.“ Ubuntu 24.04 hat `Include /etc/ssh/sshd_config.d/*.conf` als erste Zeile von `sshd_config`; die Dateien werden in alphabetischer Reihenfolge gelesen. Cloud-Images legen `50-cloud-init.conf` (u. a. `PasswordAuthentication`) dorthin; `00-pocket-netzgrenze.conf` kommt davor und gewinnt. Weil ein Server davon abweichen kann (andere Datei mit kleinerem Namen, Einstellung vor dem Include), prüft `an` nicht die Annahme, sondern das Ergebnis: `sshd -T` muss alle drei Werte als `no` zeigen, sonst Rückweg.

## R6 – Was UFW mit `default deny incoming` sonst durchlässt

Ubuntus `before.rules`/`before6.rules` erlauben unabhängig von den Nutzerregeln: Loopback, `ESTABLISHED,RELATED`, ICMP-Echo und nötige ICMP-Typen, ICMPv6 für Nachbar- und Router-Erkennung (IPv6 per SLAAC bleibt), den DHCP-Client (UDP 67 → 68). Damit bleiben DHCP und IPv6-Adressen der VM erhalten.

## R7 – Totmannschalter

`systemd-run --unit=<name> --on-active=<s>s <befehl>` legt eine flüchtige Timer- und Service-Unit an; `systemctl stop <name>.timer` hebt sie auf. Flüchtige Units überleben keinen Neustart (Annahme 4 der Spec). Verworfen: `at` (nicht überall installiert), `sleep` im Hintergrund (stirbt mit der Sitzung, die gerade gefährdet ist).

## R8 – Bestehende Sitzungen

`ufw enable` warnt, dass bestehende SSH-Verbindungen gestört werden könnten; durch die Regel für `ESTABLISHED` bleiben sie in der Praxis bestehen. Ein Neuladen von sshd beendet keine laufenden Sitzungen. Trotzdem: Der Test in einer zweiten Sitzung über das Tailnet ist der eigentliche Nachweis, deshalb der Totmannschalter.
