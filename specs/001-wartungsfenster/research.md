# Research: Nächtliches Wartungsfenster

## 1. Woran erkennt man, ob eine Rolle gerade arbeitet?

- **Entscheidung**: Beschäftigt, wenn eine `.jsonl`-Datei im Verlaufsordner der Rolle (`~/.claude/projects/<kodierter Pfad>/`) in den letzten `MAINT_BUSY_WINDOW` Sekunden (Standard 300) geschrieben wurde **oder** der tmux-Bereich der Sitzung „esc to interrupt“ zeigt.
- **Begründung**: Claude Code schreibt den Verlauf während einer Aufgabe laufend; die Unterbrechen-Anzeige deckt lange Tool-Aufrufe ohne neue Verlaufszeilen ab. Beides lässt sich ohne Eingriff in die Sitzung lesen.
- **Verworfen**: Inbox-Inhalt (sagt nichts über laufende Arbeit), Prozess-CPU (unzuverlässig bei wartenden Tool-Aufrufen).

## 2. Neustart während einer Quota-Pause?

- **Entscheidung**: Erlaubt.
- **Begründung**: `pocket-run` startet mit `--continue` und schickt keinen Prompt; geweckt wird nur über den Watcher, und der respektiert `paused-until`.

## 3. Kollidiert `claude update` mit dem eingebauten Auto-Update?

- **Entscheidung**: `claude update` als Pocket-Benutzer ausführen, Fehler nur protokollieren. Maßgeblich ist der Vergleich der installierten Version (Ziel des Symlinks `~/.local/bin/claude` → `…/versions/<version>`, ersatzweise `claude --version`) mit der beim Start gespeicherten Version.
- **Begründung**: Beide Wege installieren in denselben Versionsordner; ein doppelter Aufruf ist harmlos. Der Vergleich funktioniert unabhängig davon, wer aktualisiert hat.

## 4. Reboot über unattended-upgrades oder selbst?

- **Entscheidung**: Selbst über `pocket-maintenance reboot`; `Unattended-Upgrade::Automatic-Reboot "false"` wird ausdrücklich gesetzt.
- **Begründung**: Nur so gelten Verschiebung und Beschäftigt-Prüfung auch für den Reboot (Zusatzanforderung des Nutzers). Abweichung vom Backlog-Vorschlag, Verhalten nach außen gleich.

## 5. Wie setzt der Concierge die Verschiebung ohne Root?

- **Entscheidung**: Datei `maintenance-postponed-until` im Zustandsordner des Pocket-Benutzers, Inhalt Epoch-Sekunden. Die root-Dienste lesen sie nur.
- **Begründung**: Gleiches Muster wie `paused-until` des Watchers; kein sudo nötig.
- **Zeitangaben**: alles, was `date -d` versteht („2026-12-03“, „2026-12-03 18:00“, „+3 days“, „tomorrow 20:00“). Nur eine Uhrzeit („08:00“) meint das nächste Vorkommen. Vergangene Zeitpunkte werden abgelehnt.

## 6. Einstellbare Zeiten in systemd

- **Entscheidung**: `setup-host.sh` liest `POCKET_CONCIERGE_NIGHTLY_TIME`, `POCKET_CONCIERGE_MAINTENANCE_TIME`, `POCKET_CONCIERGE_REBOOT_TIME` aus `pocket-concierge.env` oder optional `maintenance.env`, prüft das Format `HH:MM` und setzt sie in die Timer ein. `RandomizedDelaySec=15min`, `Persistent=false` (verpasste Wartung nicht tagsüber nachholen).
- **Begründung**: `OnCalendar` kann keine Umgebungsvariablen lesen.

## 7. Prüfung mit shellcheck

- **Entscheidung**: neuer Workflow `.github/workflows/host.yml` führt `shellcheck` und den Test bei Änderungen unter `host/` aus.
- **Begründung**: Auf dem Server ist `shellcheck` nicht installiert; Installation wäre ein eigener Eingriff. Die GitHub-Runner bringen es mit.
- **Stand**: Der Workflow ist noch nicht im Repo, weil das Token der Bau-Rolle keine Workflow-Dateien pushen darf. Bis dahin ist `shellcheck` für diese Änderung nicht gelaufen.
