# Befehle: pocket-quota

Ohne sudo nutzbar. Als root wechselt `pocket-quota` für schreibende Befehle zum Pocket-Benutzer; `status`, `stats` und `card` lesen nur. Exit 0 = ok, 1 = Fehler, 2 = falscher Aufruf.

| Befehl | Wer | Wirkung |
| --- | --- | --- |
| `pocket-quota status [--json \| --short]` | Concierge, `pocket-status` | Pause (Art, Ende, Auslöser, Quelle), Stufe, Wochen-/5-h-Stand mit Quelle und Alter, unterbrochene Rollen, Anteile der letzten 24 h (Schätzung) |
| `pocket-quota stats [--json] [--days N]` | Concierge | Verbrauch je Rolle, Auftragsart, Tag, Woche (Schätzung), Standard 7 Tage, N 1–90 |
| `pocket-quota card [--send]` | Concierge, Timer | Quota-Karte als JSON; `--send` per `pocket-card` |
| `pocket-quota pause <bis>` | Concierge | Pause von Hand bis `<bis>` (`date -d`, reine Uhrzeit = nächstes Vorkommen); Vergangenheit/unlesbar → Exit 2; verlängert nur |
| `pocket-quota resume` | Concierge | Pause aufheben; der Watcher weckt danach geordnet |
| `pocket-quota scan [--role R --pane --before N]` | Watcher, Timer | Verläufe inkrementell lesen, Limits erkennen; mit `--pane` Terminaltext von stdin (nur neue Meldung zählt, wenn mehr Limit-Zeilen als `N`) |
| `pocket-quota count-limit-lines` | Watcher | Zahl der Limit-Zeilen im Text auf stdin |
| `pocket-quota mode` | Watcher | `paused`, `save` oder `normal` |
| `pocket-quota pending-resume` | Watcher | Exit 0, wenn eine Pause vorbei und noch nicht fortgesetzt ist |
| `pocket-quota wake-plan [--after-pause]` | Watcher | Reihe `rolle grund` (dringend, unterbrochen, normal); mit `--after-pause` quota-geparkte zurück und Pause als fortgesetzt vermerken |
| `pocket-quota is-interrupted <rolle>` | Watcher | Exit 0, wenn unterbrochen |
| `pocket-quota woke <rolle> [--continued]` | Watcher | Weckzeit vermerken; mit `--continued` (Anstoß geschickt) entfällt die Markierung „unterbrochen“ |
| `pocket-quota ack-paused <datei>…` | Watcher | Während der Pause: Quittungskarte an den Web-Job (einmal) |
| `pocket-quota statusline` | Claude Code | stdin: JSON der Statuszeile; speichert `rate_limits`; gibt eine Zeile aus |
| `pocket-quota tick` | Timer | scan, Stufen und Warnungen, Budget der Nachtwartung, feste Karte |
| `pocket-quota nightly-allowed` | `pocket-maintenance` | Exit 0, wenn Nachtwartung laufen darf |
| `pocket-quota nightly-start <datei>` | `pocket-maintenance` | Start der Nachtwartung fürs Budget |

## Änderungen an bestehenden Befehlen

- `pocket-inbox --kind inbox|web|nightly|remind|quota`: Kopfzeile `kind:`; Standard `web` bei `--from web`, sonst `inbox`.
- `pocket-watch`: Pause über `pocket-quota`, Reihe nach dem Reset, Anstoß `CONTINUE_MESSAGE`, Sparbetrieb, Quittung während der Pause, Funktionen mit `POCKET_WATCH_LIB=1` einbindbar (Tests).
- `pocket-maintenance nightly`: entfällt bei Pause/Sparbetrieb, `--kind nightly`, meldet den Start.
- `pocket-status`: Zeilen aus `pocket-quota status --short`.
