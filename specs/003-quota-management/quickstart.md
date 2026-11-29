# Quickstart: Quota-Management

## Tests lokal

```bash
shellcheck host/setup-host.sh host/bin/* host/lib/*.sh host/tests/*.sh
python3 -m pytest -q host/tests/test_quota.py
bash host/tests/test-quota.sh
bash host/tests/test-maintenance.sh
bash host/tests/test-remind.sh
```

## Auf dem Host (nach `sudo pocket-update`)

```bash
pocket-quota status           # Pause, Stufe, Wochen-Stand (Statuszeile), unterbrochene Rollen
pocket-quota stats --days 7   # Anteile je Rolle, Auftragsart, Tag (Schätzung)
pocket-quota card | jq .      # Quota-Karte
pocket-quota card --send      # an die Web-UI
systemctl list-timers pocket-quota.timer
journalctl -u pocket-watch -n 50
jq .statusLine ~/.claude/settings.json   # "pocket-quota statusline", sofern keine eigene gesetzt war
```

Statuszeilen-Werte erscheinen erst nach der nächsten Antwort einer Rolle (`ls ~/.local/state/pocket-concierge/quota/`).
