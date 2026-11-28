# Quickstart: Web-UI als erster Geräte-POC

## Lokal ohne Server-Dienste

```bash
cd server
PDC_ALLOW_LOCAL=1 PDC_TOKEN=test PDC_AGENT=echo PDC_STT=none PDC_DATA=/tmp/pdc \
  ~/.local/bin/uv run --with-requirements requirements.txt uvicorn main:app --port 8000
# Browser: http://localhost:8000  (localhost gilt als sicher, Mikrofon geht)
```

Mit Concierge-Modus lokal: `PDC_AGENT=concierge PDC_CARD_TOKEN=k` setzen, Text senden, dann

```bash
PDC_CARD_TOKEN=k PDC_URL=http://127.0.0.1:8000 host/bin/pocket-card --job <id> --text "Hallo"
```

## Tests

```bash
~/.local/bin/uv run --with-requirements server/requirements.txt --with-requirements server/requirements-dev.txt \
  pytest -q server/tests
bash host/tests/test-pocket-card.sh
shellcheck host/setup-host.sh host/bin/* host/tests/*.sh   # in CI
```

## Auf dem Host

```bash
sudo pocket-update                                  # Dienst, venv, server.env, card.env, tailscale serve
systemctl status pocket-server
sudo grep PDC_TOKEN /etc/pocket-concierge/server.env   # Token für die Web-UI
sudoedit /etc/pocket-concierge/server.env           # PDC_ALLOWED_LOGINS=<dein Tailscale-Login>, PDC_STT=voxtral, MISTRAL_API_KEY=…
sudo systemctl restart pocket-server
tailscale serve status                              # Adresse der Web-UI im Tailnet
pocket-card --check
journalctl -u pocket-server -f
```

Ohne HTTPS im Tailnet: Texteingabe über die HTTP-Adresse von `tailscale serve`. Das Mikrofon geht erst mit HTTPS (HTTPS-Zertifikate in der Tailscale-Admin-Konsole unter DNS aktivieren, dann `sudo pocket-update`). Nie `tailscale funnel` verwenden.
