# Quickstart: Nächtliches Wartungsfenster

## Lokal testen (ohne Server)

```bash
bash host/tests/test-maintenance.sh
shellcheck host/setup-host.sh host/bin/* host/tests/*.sh
```

## Auf dem Server

```bash
sudo pocket-update                      # Timer einrichten
systemctl list-timers 'pocket-*'        # Termine ansehen
pocket-status                           # Versionen, Wartung, Reboot, Verschiebung
pocket-maintenance --postpone "+5 days" # z. B. vor einer Reise
pocket-maintenance --resume
journalctl -u pocket-maintenance -u pocket-reboot -u pocket-nightly --since yesterday
```

Andere Zeiten: in `/etc/pocket-concierge/maintenance.env` z. B. `POCKET_CONCIERGE_MAINTENANCE_TIME=05:15` eintragen, dann `sudo pocket-update`.
