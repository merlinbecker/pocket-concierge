# Contract: Pfade, Zonen und Prüfstelle der Frontdoor

## Frontdoor (nginx)

| Pfad | Tailnet (8080 → 8000) | öffentlich (8081 → 8001) |
| --- | --- | --- |
| `/<name>/` (Seite, Zone `public`) | `auth_request`, dann Seite | `auth_request`, dann Seite |
| `/<name>/` (Seite, Zone `tailnet-only`) | `auth_request`, dann Seite | **404** (an pocket-server, der sie nicht kennt) |
| `/<name>` | 301 → `/<name>/` | wie links bzw. 404 |
| `/concierge/…` | `auth_request`, dann pocket-server | `auth_request`, dann pocket-server |
| `/internal/…`, `/health`, `/auth/check` | **404** | **404** |
| Pfad mit Segment, das mit `.` beginnt | **404** | **404** |
| Geräte-API (`/rec`, `/task-text`, `/interaction`, `/inbox`, `/events`, `/assets`) | pocket-server (Token, Allowlist) | **404** |
| alles andere (`/`, `/login`, `/auth/*`, alte Pfade) | pocket-server | pocket-server |

`auth_request`-Ergebnis: 2xx → weiter; 401 → bei `GET` mit `Accept: …text/html…` 302 `/login?next=<request_uri>`, sonst 401; 403 → 403; Fehler/keine Antwort → 500.

Weitergegebene Kopfzeilen: `Host: $http_host`, `X-PDC-Zone: tailnet|public` (überschreibt), `X-Forwarded-For`/`X-Forwarded-Proto` unverändert; öffentlich `Tailscale-User-*` und `Tailscale-Headers-Info` leer; an lokale Dienste `Cookie` ohne `__Host-pdc-*`, `X-Forwarded-Prefix: /<name>`, `Upgrade`/`Connection`.

Antwort-Kopfzeilen: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` (pocket-server-Antworten: `no-referrer` bleibt), `X-Frame-Options: DENY`, für Seiten `Content-Security-Policy: frame-ancestors 'none'`, öffentlich `Strict-Transport-Security: max-age=31536000`.

## pocket-server

| Methode und Pfad | Sitzung | Antwort |
| --- | --- | --- |
| `GET /` | ja (sonst 302 `/login`) | Startseite: Web-UI und Seiten aus `sites.json`, öffentlich nur Zone `public` |
| `GET /login` | nein | Anmeldeseite (mit Sitzung: 302 `/`) |
| `GET /auth/login.js`, `/auth/style.css`, `/auth/home.js` | nein (`home.js` ja) | Dateien der Anmelde- und Startseite |
| `POST /auth/login` | nein | wie bisher `POST /web/login` |
| `POST /auth/logout` | ja + CSRF | wie bisher `/web/logout` |
| `GET /auth/session` | ja | wie bisher `/web/session` |
| `GET /auth/check` | – | 204 mit Sitzung; 401 ohne; 403 fremder Login (Tailnet) oder `X-Original-Method` verändernd und fremde Herkunft |
| `GET /concierge/`, `/concierge/index.html`, `app.js`, `render.js`, `style.css` | ja (Navigation ohne Sitzung: 302 `/login?next=/concierge/`, Dateien: 401) | Web-UI |
| `* /concierge/api/…` | ja + CSRF | bisher `/web/…` (task-text, rec, interaction, inbox, events, assets) |
| `GET /concierge/gfx/{folder}/{name}` | ja | bisher `/web/gfx/…` |
| alte Pfade | – | 308: `/web/login|logout|session` → `/auth/…`; `/web/gfx/…` → `/concierge/gfx/…`; `/web/…` → `/concierge/api/…`; `/index.html` → `/concierge/`; `/login.html` → `/login`; `/app.js`, `/render.js`, `/style.css`, `/login.js` → `/concierge/…` bzw. `/auth/login.js`; `/concierge` → `/concierge/` |

Eingang wie Spec 008 (Socket-Port), zusätzlich: `X-PDC-Zone: public` → öffentlich; `X-PDC-Zone` vorhanden → nie „lokal“.

Weiterleitung nach dem Login (`login.js`): `next` nur, wenn es mit `/` beginnt, nicht mit `//` und ohne `\`; sonst `/`.
