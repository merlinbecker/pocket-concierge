# Feature Specification: Rollenstart pflegen (Vertrauensdialog, Neustart-Schleife, Rollen-Repos)

**Feature Branch**: `063-rollenstart-pflege`
**Created**: 2026-12-21
**Status**: gebaut (Einspielen mit `pocket-update` steht aus)
**Input**: Beim ersten Start einer neuen Rolle zeigte Claude Code „Trust this folder?“ (Vorgabe „No, exit“). Ohne Antwort beendete es sich nach etwa einer Minute, systemd startete neu, und das lief in einer Schleife, bis jemand im Terminal antwortete. `pocket-status` zeigte dabei nur „active“. Dazu beschreibt die Doku `POCKET_CONCIERGE_ROLE_REPOS`, das nur über Pulumi wirkt.

## Befund

1. **Wo Claude Code die Antwort ablegt** (Version 2.1.353, nur Schlüssel angesehen, keine Werte): `~/.claude.json`, Objekt `projects`, je absolutem Pfad ein Objekt mit u. a. `hasTrustDialogAccepted` (Boolean). Format: zwei Leerzeichen Einrückung, kein Zeilenende am Schluss, Rechte `0600`. Mit `CLAUDE_CONFIG_DIR` liegt die Datei dort.
2. **Die Datei ist groß und wird live geschrieben**: Alle Rollen teilen ein Home, laufende Sitzungen schreiben Zähler und Anzeigedaten ständig.
3. **`pocket-role@.service`** hat `Restart=always`, `RestartSec=30`, `StartLimitIntervalSec=0`: Eine Schleife hört nie von selbst auf. systemd zählt automatische Neustarts in `NRestarts`; `ActiveEnterTimestamp` ist der letzte Start.
4. **Rollen-Repos**: `host/setup-host.sh` liest nur `/etc/pocket-concierge/role-repos` (`POCKET_CONCIERGE_REPOS_FILE`, Zeilen `rolle=url`). Die Variable `POCKET_CONCIERGE_ROLE_REPOS` schreibt nur Cloud-Init (Pulumi) in diese Datei.

## User Scenarios & Testing

### User Story 1 – Neue Rolle startet ohne Rückfrage (P1)

Der Nutzer trägt eine neue Rolle ein und führt `pocket-update` aus. Die Rolle startet und läuft, ohne dass jemand im Terminal „Trust this folder?“ beantworten muss.

**Acceptance** (`host/tests/test-pocket-run.sh`, `host/tests/test_claude_trust.py`, eigenes HOME im temporären Ordner): Nach `pocket-run` steht `projects["<ordner>"].hasTrustDialogAccepted = true`; alle anderen Inhalte, Rechte und das Format bleiben; ist der Schlüssel schon `true`, wird die Datei nicht angefasst; kaputtes JSON, fehlende Datei, Symlink oder unerwarteter Aufbau → Datei unverändert, Warnung, die Rolle startet trotzdem; schreibt eine Sitzung zwischen Lesen und Umbenennen, geht ihre Änderung nicht verloren.

### User Story 2 – Schleife sichtbar (P1)

`pocket-status` zeigt eine Rolle, die immer wieder neu startet, als `neustart-schleife (N×)` in der Spalte DIENST und darunter eine Warnzeile mit dem Weg ins Terminal.

**Acceptance** (`host/tests/test-maintenance.sh` mit nachgebautem `systemctl`): 7 Neustarts, letzter Start vor 40 s → Schleife; 7 Neustarts, letzter Start vor 2 h → keine; 2 Neustarts → keine; gestoppte Rolle → keine.

### User Story 3 – Rolle aus eigenem Repo (P2)

Die Doku beschreibt beide Wege zu `/etc/pocket-concierge/role-repos` (Pulumi und von Hand) und die Schritte für eine neue Rolle aus einem schon gefüllten Repo.

### Edge Cases

- Alle Rollen starten nach einem Reboot gleichzeitig → eine flock-Sperre ordnet die Aufrufe.
- Die Datei ändert sich bei jedem Versuch → nach 5 Versuchen aufgeben, Warnung, nächster Start versucht es wieder.
- Rollen-Ordner hinter einem Symlink → Schlüssel für den echten Pfad (Claude Code nutzt das Arbeitsverzeichnis des Prozesses).
- `python3` fehlt → nichts tun, Start wie bisher.

## Requirements

- **FR-001**: `pocket-run` ruft vor dem Start `python3 -I host/lib/claude_trust.py accept <ordner>` auf; das Ergebnis hält den Start nie auf.
- **FR-002**: Geändert wird nur `projects["<ordner>"].hasTrustDialogAccepted`, nur wenn er nicht `true` ist: lesen, ändern, temporäre Datei im selben Ordner mit gleichen Rechten und Eigentümer, `fsync`, `rename`. Ausgaben nennen keine Werte aus der Datei.
- **FR-003**: Kurz vor dem Umbenennen prüft das Skript Inode, Größe und mtime; hat sich etwas geändert, beginnt es von vorn (höchstens 5 Versuche).
- **FR-004**: `pocket-status` meldet eine Schleife, wenn die Rolle `active` oder `activating` ist, `NRestarts ≥ 3` und der letzte Start weniger als 300 s zurückliegt.
- **FR-005**: Doku (`docs/rollen.md`, `docs/bootstrap.md`): `role-repos` von Hand und über Pulumi, neue Rolle aus eigenem Repo, Vertrauensdialog automatisch.

## Annahmen

1. **Nur `pocket-run`, nicht `setup-host.sh`.** `pocket-run` läuft vor jedem Start als Rollen-Kennung; root soll im Home so wenig wie möglich schreiben (vgl. ADR 87). Damit greift die Bestätigung auch für Rollen, die von Hand ohne `pocket-update` dazukommen.
2. **Fehlende `~/.claude.json` wird nicht angelegt.** Dann lief Claude Code auf diesem Server noch nie, und die erste Anmeldung im Terminal (`/login`) steht ohnehin aus; dort lässt sich der Dialog mit beantworten.
3. **Fehlende Felder des Projekt-Eintrags** ergänzt Claude Code selbst mit seinen Vorgaben; ein neuer Eintrag enthält nur den einen Schlüssel.
4. **Wettlauf mit laufenden Sitzungen** ist hinnehmbar: Das Fenster zwischen Prüfung und Umbenennen ist kurz und tritt nur beim ersten Start einer Rolle auf. Geht trotzdem eine Änderung einer Sitzung verloren, sind es Zähl- und Anzeigedaten. Überschreibt eine Sitzung den Schlüssel mit ihrem alten Stand, erscheint der Dialog einmal; der nächste Start setzt ihn wieder.
5. **`NRestarts`** zählt nur automatische Neustarts; ob ein Neustart von Hand den Zähler zurücksetzt, hängt von der systemd-Version ab. Deshalb gilt zusätzlich die kurze Laufzeit: Eine Rolle mit alten Neustarts, die seit Stunden läuft, ist keine Schleife. Ein Fehlalarm ist höchstens in den ersten 5 Minuten nach einem Neustart von Hand möglich.
6. Keine neue Unit, keine neue Variable.

## Success Criteria

- **SC-001**: Eine neue Rolle läuft nach `pocket-update` ohne Eingriff im Terminal (bei vorhandener Anmeldung).
- **SC-002**: Eine Rolle in einer Schleife ist in `pocket-status` auf einen Blick erkennbar.
- **SC-003**: Host-Tests und shellcheck grün.
