# Quickstart: Erinnerungen

## Lokal testen (ohne Server, ohne Modell)

```bash
bash host/tests/test-remind.sh
shellcheck host/setup-host.sh host/bin/* host/lib/*.sh host/tests/*.sh
cd server && python -m pytest -q tests/test_remind.py
```

## Auf dem Server (nach `sudo pocket-update`)

```bash
systemctl list-timers pocket-remind.timer
pocket-remind add "+2 minutes" "Test-Erinnerung"
pocket-remind list
# nach 1–2 Minuten: Auftrag „Erinnerung fällig“ in ~/roles/concierge/inbox, Karte in der Web-UI
pocket-status                          # Zeile „Erinnerungen“, ohne Text
journalctl -u pocket-remind --since -10min   # nur Kennungen und Zeiten
```

Rückfall prüfen: Concierge-Sitzung nicht reagieren lassen → nach 10 Minuten Karte „Erinnerung“ vom Server; „In 1 Stunde“ wählen → `pocket-remind list` zeigt den neuen Termin.

Andere Zeitzone, Frist oder Takt: `/etc/pocket-concierge/remind.env` (data-model.md), dann `sudo pocket-update`.
