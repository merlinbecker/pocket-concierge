# Quickstart: Zugang von außen zur Web-UI

## Lokal ausprobieren

```bash
cd server
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
HASH=$(printf '%s' 'ein-langes-test-passwort-1234' | .venv/bin/python webauth.py hash)
PDC_WEB_PASSWORD_HASH="$HASH" PDC_TOKEN=geheim PDC_AGENT=echo PDC_ALLOW_LOCAL=1 \
  PDC_PORT=8000 PDC_PUBLIC_PORT=8001 .venv/bin/python serve.py
```

- `http://localhost:8000/` (privat, lokal) und `http://localhost:8001/` (wie öffentlich): Anmeldeseite, nach dem Login die Web-UI. Browser behandeln `localhost` als sicheren Kontext; das Secure-Cookie und das Mikrofon funktionieren.
- `curl -i localhost:8001/inbox` → 404; `curl -i localhost:8001/health` → 404; `curl -i localhost:8000/health` → 200.

## Tests

```bash
server/.venv/bin/python -m pytest -q server/tests
bash host/tests/test-web-password.sh
bash host/tests/test-funnel.sh
shellcheck host/setup-host.sh host/bin/* host/lib/*.sh host/tests/*.sh
```

## Auf dem Host (Schritte für den Nutzer)

1. Tailscale-Admin-Konsole: HTTPS-Zertifikate aktiv (DNS → HTTPS Certificates); in der Policy das Knotenattribut `funnel` für den Server erlauben, z. B. `"nodeAttrs": [{"target": ["<dein-login>"], "attr": ["funnel"]}]`.
2. `sudo pocket-web-password` → Passwort in den Passwort-Manager.
3. In `/etc/pocket-concierge/pocket-concierge.env`: `POCKET_CONCIERGE_SERVER_FUNNEL=1`.
4. `sudo pocket-update`.
5. `pocket-status` zeigt „Funnel: an, https://…:8443/“, „Passwort: gesetzt“. Vom Mac die Adresse öffnen und anmelden.

Erwartung: Über die öffentliche Adresse sind nur Anmeldeseite und Web-UI erreichbar; `…:8443/health`, `…:8443/inbox`, `…:8443/internal/cards` → 404.
