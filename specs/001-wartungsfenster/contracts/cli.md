# Contract: `pocket-maintenance`

```text
pocket-maintenance --postpone <bis>   Wartung (Update, Neustarts, Reboot) bis <bis> aussetzen
pocket-maintenance --resume           Verschiebung aufheben
pocket-maintenance --status           Verschiebung, Reboot ausstehend, nächste Termine
pocket-maintenance run                Update und Neustarts (Timer, als root)
pocket-maintenance reboot             Reboot, falls nötig (Timer, als root)
pocket-maintenance nightly            Nachtwartung an den Concierge (Timer, als Benutzer)
```

`<bis>`: alles, was `date -d` versteht, z. B. `2026-12-03`, `"2026-12-03 18:00"`, `"+3 days"`, `"tomorrow 20:00"`. Eine reine Uhrzeit `HH:MM` meint ihr nächstes Vorkommen. Ein Datum ohne Uhrzeit meint 00:00 dieses Tages.

Exit-Codes: `0` Erfolg (auch „nichts zu tun“ oder „verschoben“), `2` falsche Eingabe (unlesbarer oder vergangener Zeitpunkt, unbekannter Befehl), `1` sonstiger Fehler.

Ausgaben (Beispiele):

```text
$ pocket-maintenance --postpone "2026-12-03 18:00"
Wartung verschoben bis 2026-12-03 18:00
$ pocket-maintenance --status
Wartung verschoben bis 2026-12-03 18:00
Reboot ausstehend: nein
Nächste Wartung: 2026-11-29 04:37
$ pocket-maintenance --resume
Verschiebung aufgehoben
```

Umgebung (für Tests und Sonderfälle): `POCKET_CONCIERGE_ENV_FILE`, `POCKET_CONCIERGE_HOME`, `POCKET_CONCIERGE_REBOOT_FLAG`, `MAINT_LOCK`, `MAINT_BUSY_WINDOW` (300), `MAINT_BUSY_RETRIES` (6), `MAINT_BUSY_DELAY` (600).
