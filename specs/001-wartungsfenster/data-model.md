# Data Model: Nächtliches Wartungsfenster

Alle Dateien liegen in `~<pocket-user>/.local/state/pocket-concierge/` und gehören dem Pocket-Benutzer.

| Datei | Inhalt | Schreibt | Liest |
| --- | --- | --- | --- |
| `version-<rolle>` | Version von Claude Code beim letzten Start der Rolle, z. B. `2.1.332` | `pocket-run` | `pocket-maintenance run`, `pocket-status` |
| `maintenance-postponed-until` | Epoch-Sekunden; fehlt die Datei oder liegt der Wert in der Vergangenheit, ist keine Verschiebung aktiv | `pocket-maintenance --postpone/--resume` | alle Unterbefehle, `pocket-status` |
| `paused-until` | (bestehend) Quota-Pause des Watchers | `pocket-watch` | `pocket-status` |

Systemweit:

| Pfad | Bedeutung |
| --- | --- |
| `/var/run/reboot-required` | vom System gesetzt, wenn ein Reboot aussteht |
| `/run/lock/pocket-maintenance.lock` | Sperre, damit Wartung und Reboot-Prüfung nicht gleichzeitig laufen |

Regeln:

- Neues Setzen einer Verschiebung ersetzt die alte.
- Eine abgelaufene Verschiebung wird beim nächsten Lauf gelöscht.
- Fehlt `version-<rolle>`, gilt die Rolle als veraltet.
