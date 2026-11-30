# Schnittstellen: öffentlicher Broker und Step-up (Spec 018)

## Frontdoor → pocket-server (`auth_request`)

| Kopfzeile | Quelle | Bedeutung |
| --- | --- | --- |
| `X-PDC-Site` | `set $pdc_site <name>` je `location` | Seitenname (Spec 017) |
| `X-PDC-Site-Zone` | `set $pdc_site_zone owner-only` je `location` | Seite nur für den Eigentümer; sonst leer |

Beide überschreibt nginx in der Unteranfrage; Werte des Clients kommen nie an.

## Seitenzonen (`ZONE=` in `sites.d/<name>.conf`, `sites.json`)

| Zone | Tailnet | öffentlich | Startseite öffentlich |
| --- | --- | --- | --- |
| `public` | ja | hinter GitHub-Login, Seitenrechte (017) | verlinkt |
| `owner-only` | ja | hinter GitHub-Login, nur Eigentümer | verlinkt nur für den Eigentümer |
| `tailnet-only` | ja | 404 | grau, „nur im Tailnet“, ohne Link |

Der Rechte-Broker steht in `sites.json` als `{"name": "broker", "type": "broker", "zone": "owner-only"}`.

## Broker-API (zusätzlich zu Spec 005/017)

Alle Pfade unter `/broker/api/`. Öffentlich (`X-PDC-Zone: public`):

| Methode, Pfad | Step-up nötig | Antwort |
| --- | --- | --- |
| `GET state`, `GET audit` | nein | wie bisher; `state` enthält `zone`, `stepup` (Sekunden), `stepup_ready`, `actor` |
| `POST web-accounts/resolve` | nein | wie Spec 017 |
| `POST stepup/github` | nein (CSRF ja) | `{"ok": true, "url": "https://github.com/login/oauth/authorize?…"}`, setzt `__Host-pkb-flow` (Lax, 10 min) |
| `GET stepup/callback?code&state` | nein (Ablauf-Cookie, state, PKCE, Konto, 2FA) | 200 HTML mit `meta refresh` zu `/broker/?bestaetigt=1`; Fehler 403 HTML |
| jede andere Änderung (`POST`) | ja | ohne gültigen Step-up 403 `{"error": "stepup"}` |

Im Tailnet: keine Änderung; `stepup/*` antwortet 404.

## Rückruf über die Frontdoor

`GET /auth/github/callback/broker?code=…&state=…` (nur öffentlicher Zonen-Block, ohne `auth_request`) → Broker `GET /broker/api/stepup/callback?…`.

## Credential `pocket-broker.github-oauth`

Spool-Datei `outbox/pocket-broker--github-oauth`, Inhalt `SCHLÜSSEL=wert`: `PDC_GITHUB_CLIENT_ID`, `PDC_GITHUB_CLIENT_SECRET`, optional `PDC_GITHUB_ALLOWED_ID`, `PDC_WEB_ORIGIN`. `pocket-broker spool` legt sie mit `systemd-creds encrypt` unter `/etc/credstore.encrypted/` ab (Rückfall root-lesbar), die Unit lädt sie per `ImportCredential`.

## Protokoll (Audit)

- `step-up` mit Akteur `github:<login>` (bzw. `github:?`), Ergebnis `ok`, `abgelehnt` (mit Grund: falsches Konto, ohne 2FA, kein Eigentümer) oder `fehler`.
- Änderungen öffentlich: Akteur `github:<login>` aus dem Step-up.
