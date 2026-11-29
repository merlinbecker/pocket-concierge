# Quickstart: Frontdoor

## Tests

```bash
server/.venv/bin/python -m pytest -q server/tests host/tests
bash host/tests/test-pocket-site.sh
shellcheck host/setup-host.sh host/bin/* host/lib/*.sh host/tests/*.sh
# mit nginx im PATH (CI): Integrationsdurchlauf
bash host/tests/frontdoor_integration.sh
```

## Auf dem Host

1. `sudo pocket-update` installiert nginx, erzeugt die Frontdoor und richtet `tailscale serve` (und Funnel, falls eingeschaltet) auf sie aus.
2. Seite einer Rolle anmelden (Vite: `base: "/app/"` setzen und bauen):

   ```bash
   sudo pocket-site add app --static /home/<benutzer>/roles/<rolle>/<projekt>/dist --title "App"
   sudo pocket-site list
   pocket-status
   ```

3. Prüfen: Tailnet `https://<knoten>/` → Anmeldung → Startseite listet „Concierge“ und „App“; `/app/` zeigt die App. Öffentlich `https://<knoten>:8443/app/` ohne Sitzung → Anmeldung; `…:8443/internal/cards` und `…:8443/health` → 404.
