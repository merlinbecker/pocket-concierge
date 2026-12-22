# Feature Specification: Netzgrenze – SSH nur übers Tailnet, Firewall

**Feature Branch**: `064-netzgrenze`
**Created**: 2026-12-22
**Status**: gebaut, standardmäßig aus (Einschalten auf dem Server mit `sudo pocket-netzgrenze an --probe 300` steht aus)
**Input**: Teil einer Sicherheitsrunde. Der Server soll von außen nur noch über das Tailnet erreichbar sein; SSH aus dem öffentlichen Netz zu, eine Host-Firewall an, Root-Login per SSH aus. Mit Sicherheitsnetz gegen Aussperren.

## Befund (Ubuntu 24.04, Cloud-VM)

1. Port 22 lauscht auf allen Adressen (IPv4 und IPv6) über `ssh.socket`. sshd: `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, aber `PermitRootLogin yes`. Für root und die Agenten-Kennung sind keine Schlüssel hinterlegt; Zugang heute faktisch nur über Tailscale SSH (`RunSSH`).
2. UFW ist installiert, aber inaktiv. Öffentlich lauschen sonst nur tailscaled (UDP 41641) und der DHCP-Client. Webzugang nur über Tailscale Serve/Funnel (tailscaled auf der Tailnet-Adresse, Port 443) → Frontdoor auf `127.0.0.1`. Interne Dienste nur auf `127.0.0.1` oder Unix-Sockets.
3. `unattended-upgrades` läuft.

Damit ist der einzige unnötig offene Dienst sshd auf der öffentlichen Adresse. Er lässt heute niemanden herein (keine Schlüssel, keine Passwörter), ist aber Angriffsfläche (Lücken in OpenSSH, Rauschen im Log), und eine spätere Schlüsseldatei würde ihn ungewollt öffnen.

## User Scenarios & Testing

### User Story 1 – Von außen nur das Tailnet (P1)

Der Nutzer schaltet die Netzgrenze ein. Danach nimmt der Server eingehend nur noch Verkehr über `tailscale0` und den direkten WireGuard-Port von Tailscale an; SSH auf die öffentliche Adresse läuft ins Leere. Tailscale SSH, das Tailnet und Funnel funktionieren weiter.

**Acceptance** (`host/tests/test-netzgrenze.sh`, Attrappen): `an` setzt `ufw default deny incoming`, `default allow outgoing`, `allow in on tailscale0`, `allow 41641/udp`, entfernt eine alte Regel `22/tcp`, `ufw --force enable`; legt `/etc/ssh/sshd_config.d/00-pocket-netzgrenze.conf` mit `PermitRootLogin no`, `PasswordAuthentication no`, `KbdInteractiveAuthentication no` an, prüft mit `sshd -t` und `sshd -T` und lädt sshd neu.

### User Story 2 – Nicht aussperren (P1)

Vor dem Einschalten prüft das Werkzeug, dass `tailscale0` UP und Tailscale verbunden ist; sonst ändert es nichts. Mit `an --probe <s>` nimmt ein Timer alles nach `<s>` Sekunden selbst zurück, wenn der Nutzer nicht in einer zweiten Sitzung über das Tailnet `bestaetigen` aufruft.

**Acceptance**: tailscale0 nicht UP, fehlt, oder Tailscale nicht verbunden → Abbruch, Dateien unverändert, keine Sicherung. `--probe 300` → `systemd-run --unit=pocket-netzgrenze-probe --on-active=300s … pocket-netzgrenze aus --totmann`; `bestaetigen` stoppt den Timer; `aus --totmann` stellt den alten Zustand her und vermerkt den Grund. Lässt sich der Timer nicht anlegen, wird sofort zurückgenommen. Eine offene SSH-Sitzung über die öffentliche Adresse verhindert `an` ohne `--probe` (oder `--trotzdem`).

### User Story 3 – Rückweg (P1)

`sudo pocket-netzgrenze aus` stellt den Zustand vor dem ersten Einschalten exakt her.

**Acceptance**: UFW vorher inaktiv → `ufw --force disable`, `ufw.conf`, `user.rules`, `user6.rules` und `/etc/default/ufw` byte-gleich zurück. UFW vorher aktiv → Dateien zurück, `ufw reload`, bleibt aktiv. Ein vorher vorhandenes Drop-in gleichen Namens kommt zurück, sonst wird es entfernt; sshd neu geladen. Scheitert ein Schritt von `an` (sshd -t, sshd -T, ufw), läuft derselbe Rückweg sofort.

### User Story 4 – Sichtbar (P2)

`pocket-status` zeigt `Netzgrenze: an (…)`, `Netzgrenze: an, PROBEZEIT bis …`, `Netzgrenze: unvollständig (…)` oder `Netzgrenze: aus (…)`; `pocket-netzgrenze status` zeigt ohne root, was lesbar ist, und mit sudo die laufenden UFW-Regeln und die wirksamen sshd-Werte.

### Edge Cases

- Eine frühere Datei in `sshd_config.d` (Name vor `00-`) oder eine Einstellung in `sshd_config` vor dem `Include` setzt `PermitRootLogin` anders → `sshd -T` zeigt das, `an` bricht ab und nimmt zurück.
- Eine alte UFW-Regel öffnet Port 22 auf andere Weise (z. B. nur auf einer Schnittstelle) → Warnung mit der Regel, keine stille Änderung.
- Neustart des Servers während der Probezeit → der flüchtige Timer ist weg, die Netzgrenze bleibt an (Annahme 4).
- Zweites `an` → Sicherung bleibt die vom ersten Mal; zweites `aus` → „nichts zurückzunehmen“.

## Requirements

- **FR-001**: Neues Werkzeug `pocket-netzgrenze status|plan|an [--probe <s>] [--trotzdem]|bestaetigen|aus [--totmann]` (`host/bin/`), Logik in `host/lib/netzgrenze.sh`. `an`, `bestaetigen`, `aus` nur als root.
- **FR-002**: Sicherung vor dem ersten Einschalten nach `/var/lib/pocket-concierge/netzgrenze/backup/` (UFW-Zustand aktiv/inaktiv, `ufw.conf`, `user.rules`, `user6.rules`, `/etc/default/ufw`, vorhandenes Drop-in). Nach dem Rückweg wird sie mit Zeitstempel beiseitegelegt.
- **FR-003**: Drop-in erst prüfen (`sshd -t`), dann wirksame Werte prüfen (`sshd -T`: alle drei `no`), dann UFW, dann `systemctl try-reload-or-restart ssh.service`. Bestehende Sitzungen bleiben.
- **FR-004**: Totmannschalter mit `systemd-run` (Timer-Unit `pocket-netzgrenze-probe`), Frist 60–3600 s.
- **FR-005**: `pocket-update` ändert nichts. Schalter `POCKET_CONCIERGE_NETZGRENZE=1` (Standard 0) lässt `setup-host.sh` die Netzgrenze einschalten, wenn Tailscale verbunden ist und keine öffentliche SSH-Sitzung offen ist; 0 nimmt nie etwas zurück. Empfehlung für neue Server: 1.
- **FR-006**: `pocket-status` zeigt eine Zeile `Netzgrenze: …` ohne root.
- **FR-007**: Keine neue Abhängigkeit außer `ufw` (Ubuntu-Standard; `setup-host.sh` installiert es nur bei Schalter 1).

## Annahmen

1. **Niemand nutzt root-SSH über sshd.** `authorized_keys` von root ist leer, Passwörter sind aus. Tailscale SSH (auch als root) läuft in tailscaled und ist von `sshd_config` unabhängig (research.md, R3).
2. **Funnel und Tailnet brauchen keinen offenen TCP-Port auf der öffentlichen Schnittstelle** (research.md, R1, R2). Der direkte UDP-Port 41641 bleibt offen, damit Verbindungen nicht unnötig über DERP-Relais laufen.
3. **Keine Weiterleitung**: Der Server ist kein Exit-Node und kein Subnet-Router; UFW lässt die Vorgabe für weitergeleiteten Verkehr unverändert.
4. **Neustart in der Probezeit** ist unwahrscheinlich (300 s). Passiert er, bleibt die Netzgrenze an; der Rückweg geht dann über Tailscale (`sudo pocket-netzgrenze aus`) oder die Rettungskonsole des Hosters.
5. **Schnittstellenname** `tailscale0` (Standard von tailscaled auf Linux), änderbar über `POCKET_NETZGRENZE_TS_IF`; Port über `POCKET_NETZGRENZE_TS_PORT`.
6. Eine Firewall des Hosters (außerhalb der VM) ist nicht Teil dieser Spec.

## Success Criteria

- **SC-001**: Nach `an` ist Port 22 der öffentlichen Adresse von außen nicht erreichbar; Tailscale SSH, Tailnet-Webseiten und Funnel funktionieren (Prüfschritte in der Anleitung).
- **SC-002**: `aus` stellt den alten Zustand her (Test: byte-gleiche Dateien).
- **SC-003**: Ein fehlgeschlagener Zugang über das Tailnet nach `an --probe` führt ohne Eingriff zum alten Zustand.
- **SC-004**: Host-Tests und shellcheck grün.

## Betroffene arc42-Kapitel

7 (Verteilungssicht: Netzgrenze), 15 (Anhang: Schalter).
