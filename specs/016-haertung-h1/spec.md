# Feature Specification (Skizze): Härtung H1 – Agenten ohne allgemeines sudo, privilegierte Aktionen über den Broker

**Feature Branch**: `005-broker-design` (Skizze entsteht mit Spec 005; eigene Ausarbeitung später)

**Created**: 2026-11-30

**Status**: **Skizze.** Kommt direkt nach dem MVP des Rechte-Brokers (Spec 005, Entscheidung E1). Vor dem Plan mit `/speckit-specify` bzw. `/speckit-clarify` ausarbeiten.

**Input**: Entscheidung E1 des Nutzers vom 2026-11-30 („Die Härtung H1 – sudo für den Agenten-Nutzer eng begrenzen, eigene Admin-Kennung – kommt direkt danach als eigenes Vorhaben“) und Nachtrag: „Ohne allgemeines sudo laufen privilegierte Aktionen über den Broker. Der Nutzer gibt sie auf der Webseite frei. (1) Eine kleine Allowlist bekannter, ungefährlicher Aktionen bleibt ohne Rückfrage per eng gefasster sudoers-Regel. (2) Alles andere wird eine Anfrage ‚privilegierte Aktion‘ an den Broker … Ein eigener, eng begrenzter root-Helfer führt sie aus. (3) Paketinstallation, Netzwerk und Firewall immer nur mit einmaliger Freigabe.“

Recherche und Bewertung: [Spec 005, research.md, Abschnitte 2 und 14](../005-rechte-broker/research.md).

## Ziel

Heute läuft jeder Agent unter dem Admin-Nutzer mit `sudo NOPASSWD:ALL`. Eine kompromittierte Rolle ist damit root, und kein Broker schützt Geheimnisse vor ihr. H1 macht den Broker (eigene Kennung, OpenBao, eigener Passkey-Faktor) zur echten Grenze:

1. **Agenten-Nutzer ohne allgemeines sudo.** Die Rollen laufen unter einer eigenen Dienst-Kennung (z. B. `pocket`), nicht mehr unter dem Admin-Login.
2. **Eigene Admin-Kennung für den Menschen** mit sudo, Zugang per Tailscale SSH bzw. Konsole.
3. **Allowlist** weniger Befehle per sudoers, ohne Rückfrage.
4. **Privilegierte Aktionen** als Anfrage an den Broker, freigegeben per Passkey, ausgeführt von einem eng begrenzten root-Helfer.
5. **`pocket-update` abgesichert**, damit „pushen und einspielen“ kein Weg zu root bleibt.

## Skizze der Anforderungen

**Kennungen**

- **SK-001**: Rollen, Watcher, pocket-server und Frontdoor laufen unter einer Dienst-Kennung ohne Login-Passwort und ohne allgemeines sudo. Prüfen, ob pocket-server eine eigene Kennung bekommt (Sitzungen nicht mehr durch Rollen fälschbar, `github-oauth`-Credential nicht lesbar; Spec 015).
- **SK-002**: Der Mensch hat eine eigene Admin-Kennung mit sudo. Claude-Anmeldung, Remote Control und tmux-Sitzungen ziehen mit den Rollen um; der Umzug ist idempotent und verliert keine Inbox, kein Gedächtnis, keine Sitzung.

**Allowlist (sudoers, ohne Rückfrage)**

- **SK-003**: Nur feste Argumentvektoren oder Wrapper mit eigener Prüfung, keine `*` in Argumenten (in sudoers passt `*` auch auf Leerzeichen).
- **SK-004**: Kandidaten: `pocket-site` (prüft Ziele selbst), `pocket-restart <unit>` (Wrapper, nur `pocket-role@<name>`, `pocket-server`, `pocket-frontdoor`), `pocket-web-password --status`, `pocket-status`, `pocket-update` (nur mit SK-008).

**Privilegierte Aktionen**

- **SK-005**: Anfrage über `pocket-secret priv <aktion> [parameter …] --purpose "…"` an den Broker; Rolle per cgroup erkannt; Hinweis an den Concierge, Karte an den Nutzer.
- **SK-006**: Der Nutzer sieht Aktion, argv wörtlich, Eingabe-Hashes und Zweck; Freigabe per Passkey **einmalig** oder **für eine Zeitspanne nur für exakt dieselbe Aktion mit denselben Parametern**. Paketinstallation, Netzwerk, Firewall und freie Befehle („raw“, rot markiert) nur einmalig.
- **SK-007**: Ausführung durch `pocket-privd` (root, Socket-Aktivierung, Socket nur für `pocket-broker`): Katalog vordefinierter Aktionen mit typisierten Parametern, `execve` ohne Shell, absolute Pfade, leere Umgebung mit festem `PATH`, `cwd=/`, Eingaben nur als Kopie mit Hash, Hash der Anzeige gleich Hash der Ausführung, Zeitlimit, Ausgabe begrenzt und bereinigt, Ausführung als kurzlebige systemd-Unit, Protokoll im Broker. Einzelheiten: research.md 005, Abschnitt 14.

**`pocket-update`**

- **SK-008**: `pocket-update` holt `origin/main` in ein root-eigenes Repo. Ändert sich nur die Positivliste (Doku, Specs, Web-Oberfläche), spielt es ohne Rückfrage ein. Sonst (vor allem `host/`) wird es eine privilegierte Aktion mit Commit-Hash, Commit-Liste und Diffstat; nach Freigabe wird **genau dieser Commit** eingespielt.
- **SK-009**: Die Bau-Rolle meldet nach dem Push wie bisher an den Concierge; die Freigabe von `pocket-update` mit Änderungen an `host/` ersetzt die heutige Erlaubnis, es ohne Rückfrage einzuspielen.

## Offen für die Ausarbeitung

- Kennungsname, Umzugsweg, Folgen für Remote Control und Claude-Anmeldung (eine Anmeldung je Kennung).
- Genaue Positivliste für `pocket-update` ohne Rückfrage.
- Katalog der ersten vordefinierten Aktionen (z. B. `apt-install <paket>`, `ufw-allow <port>`, `systemctl-restart <unit>`, `journal <unit> [--since]`, `reboot`).
- Ob H2 (eigener Unix-Nutzer je Rolle) je nötig wird; bisher nicht (research.md 005, Abschnitt 2).

## Betroffene arc42-Kapitel (bei Umsetzung)

05 (root-Helfer, Wrapper), 06 (Ablauf „privilegierte Aktion“), 07 (Kennungen, sudoers, Sockets), 08 (Sicherheit, Härtungsstufen), 09 (ADR 41), 11 (Risiken: sudo, `pocket-update`), 13.
