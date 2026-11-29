# Contract: Eingänge, Zonen und Endpunkte der Web-UI

> **Nachtrag (Spec 011, 2026-11-29):** Pfade geändert: `/web/login|logout|session` → `/auth/…`, übrige `/web/*` → `/concierge/api/*`, `/web/gfx/*` → `/concierge/gfx/*`, Web-UI unter `/concierge/`, Anmeldeseite `/login`, Startseite `/`. Alte Pfade leiten mit 308 weiter. Davor steht die Frontdoor; siehe [`specs/011-frontdoor/contracts/http.md`](../../011-frontdoor/contracts/http.md). Die Regeln unten (Eingänge, Zonen, CSRF) gelten unverändert.

## Eingang bestimmen (Middleware, vor jedem Endpunkt)

1. Lokaler Port des Sockets = `PDC_PUBLIC_PORT` **oder** Kopfzeile `Tailscale-Funnel-Request` vorhanden → **öffentlich**. `Tailscale-User-*` werden aus der Anfrage entfernt.
2. Sonst `Tailscale-User-Login` vorhanden → **Tailnet**: Login muss in `PDC_ALLOWED_LOGINS` stehen (sonst 403), `/internal/*` immer 403.
3. Sonst Client 127.0.0.1/::1 ohne `X-Forwarded-For`, `Forwarded`, `Tailscale-User-Name` → **lokal**: nur `/health`, `/internal/cards`; mit `PDC_ALLOW_LOCAL=1` alles.
4. Sonst 403.

## Zonen je Eingang

| Zone | öffentlich | Tailnet | lokal |
| --- | --- | --- | --- |
| Web-UI (statische Dateien, `/web/*`) | Sitzung | Allowlist + Sitzung | nur mit `PDC_ALLOW_LOCAL=1`, Sitzung |
| Geräte-API (`/rec`, `/task-text`, `/interaction`, `/inbox`, `/events`, `/assets`) | **404** | Allowlist + `X-Token` | mit `PDC_ALLOW_LOCAL=1`, `X-Token` |
| Intern (`/health`, `/internal/cards`) | **404** | `/health` mit Allowlist; `/internal/*` 403 | ja (Karten-Token) |

Ohne Sitzung liefert die Web-UI-Zone nur `GET /` und `GET /index.html` (Inhalt von `login.html`), `/login.html`, `/login.js`, `/style.css` und `POST /web/login`. Andere Pfade: 401 `{"detail":"Anmeldung nötig"}`. Fehlt der Hash: dieselben Seiten, Login 503.

Alle Antworten der Web-UI-Zone tragen `Cache-Control: no-store`, `X-Frame-Options: DENY`, `Content-Security-Policy` (research.md Punkt 6), `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`.

## CSRF (jede verändernde Methode in `/web/*`)

- `Sec-Fetch-Site`, falls vorhanden, = `same-origin`; `Origin`, falls vorhanden, Host-Teil = `Host`.
- `X-PDC-CSRF`: `login` bei `POST /web/login`, sonst das Token aus `GET /web/session`.
- Verstoß: 403 `{"detail":"Herkunft abgelehnt"}`.

## Endpunkte der Web-UI-Zone

| Methode und Pfad | Sitzung | Antwort |
| --- | --- | --- |
| `POST /web/login` | nein | Body `{"password":"…"}`. 200 `{"ok":true}` + `Set-Cookie`; 401 „Anmeldung fehlgeschlagen“; 429 „Zu viele Versuche, bitte später erneut“ (`Retry-After`); 400 „HTTPS nötig“; 503 „Zugang nicht eingerichtet“ |
| `POST /web/logout` | ja | 200 `{"ok":true}`, Sitzung gelöscht, Cookie mit `Max-Age=0` |
| `GET /web/session` | ja | `{"csrf":"…","expires":<unix>,"entrance":"public"\|"tailnet"\|"local"}` |
| `POST /web/task-text`, `PUT /web/rec/{id}/chunk/{n}`, `GET /web/rec/{id}`, `POST /web/rec/{id}/done`, `POST /web/interaction`, `GET /web/inbox`, `GET /web/events`, `GET /web/assets/{name}` | ja | wie die Geräte-API in Spec 007, ohne `X-Token`; `/web/events` endet spätestens 2 s nach Widerruf der Sitzung |

Ohne gültige Sitzung: 401. Die UI sichert dann die Texteingabe und zeigt die Anmeldeseite.
