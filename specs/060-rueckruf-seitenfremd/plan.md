# Plan: Rückruf fremder Anmeldedienste trotz Strict-Cookie

- **Frontdoor** (`host/lib/frontdoor.py`): `@pdc_login` gibt kein eigenes `return 302/401` mehr, sondern `rewrite ^ /auth/weiter? break;` und `proxy_pass` an pocket-server (mit `X-Original-URI`, ohne Körper). Die Map `$pdc_navigate` entfällt.
- **pocket-server** (`server/main.py`): `/auth/weiter` (alle Methoden) entscheidet nach Navigation, `Sec-Fetch-Site` und `RELAY_PATHS`. Die Zwischenseite ist `continue_page` mit eigenem Titel. `/auth/weiter` steht in `WEB_OPEN` und `PUBLIC_CLOSED_OPEN`. `NEXT_MAX` = 2048.
- **Tests**:
  - `server/tests/test_github_login.py`: Zwischenseite, Anmeldung mit Query bis zur Rückkehr, andere Pfade, fremde Adressen, 401, geschlossener Eingang.
  - `host/tests/frontdoor_integration.sh`: echtes nginx mit seitenfremdem Rückruf, gleicher Herkunft und POST.
- **Server betroffen**: ja, Frontdoor-Konfiguration und pocket-server. Eingespielt wird mit `pocket-update`.
