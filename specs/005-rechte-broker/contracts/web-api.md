# Vertrag: Seite `/broker/` (hinter der Frontdoor, nur Tailnet)

Zugang: Frontdoor-Sitzung (nginx `auth_request`), `X-PDC-Zone: tailnet`, `Tailscale-User-Login` in `PKB_ALLOWED_LOGINS`. Der öffentliche Eingang liefert 404. Eigenes Cookie `__Host-pkb` (HttpOnly, Secure, SameSite=Strict, 12 h); jede verändernde Anfrage mit `X-PKB-CSRF` aus `GET /broker/api/state`. Antworten `Cache-Control: no-store`.

| Methode, Pfad | Step-up | Zweck |
| --- | --- | --- |
| `GET /broker/`, `/broker/static/{app.js,style.css}` | – | Seite |
| `GET /broker/api/state` | – | Zustand, CSRF, Geheimnisse (ohne Werte), Anfragen, Freigaben, Passkeys, Rollen, Dienste |
| `GET /broker/api/audit?actor&secret&event&limit` | – | Protokoll und Prüfung der Kette |
| `POST /broker/api/passkey/options` `{purpose: register\|stepup}` | register: ja, außer im Einrichtungsmodus | WebAuthn-Optionen |
| `POST /broker/api/passkey/register` `{credential, name}` | wie oben | Passkey anlegen; danach Step-up 15 min |
| `POST /broker/api/passkey/stepup` `{credential}` | – | Step-up 15 min |
| `POST /broker/api/passkey/{id}/delete` | ja | Passkey entfernen (nicht den letzten) |
| `POST /broker/api/init` | ja, sobald ein Passkey existiert | OpenBao einrichten; Antwort `{unseal_key}` genau einmal |
| `POST /broker/api/unseal` `{key}` | ja | an `sys/unseal` durchreichen |
| `POST /broker/api/secrets` | ja | anlegen/ersetzen (`kind: http\|service`, `replace`) |
| `POST /broker/api/secrets/{name}/delete` | ja | löschen, Freigaben verfallen |
| `POST /broker/api/requests/{id}/approve` `{duration}` | ja | freigeben |
| `POST /broker/api/requests/{id}/deny` `{reason}` | nein | ablehnen |
| `POST /broker/api/grants` `{identity, secret, duration}` | ja | direkt freigeben |
| `POST /broker/api/grants/{id}/extend` `{duration}` | ja | verlängern |
| `POST /broker/api/grants/{id}/revoke` | nein | entziehen |
| `POST /broker/api/lock` | nein | „Alles sperren“ |
| `POST /broker/api/unlock` | ja | Sperre aufheben |

Fehler: `{"error", "message"}`; `stepup` (401) → die Seite startet die Passkey-Bestätigung und wiederholt die Aktion.

Körper der Anfrage `secrets`:

```json
{"kind": "http", "name": "bilderrahmen-wohnzimmer", "value": "<token>", "base_url": "https://<dienst>",
 "methods": ["PUT"], "paths": ["/api/push/v1/frames/{frame_id}/image"],
 "header": "Authorization: Bearer {secret}", "attributes": {"frame_id": "<id>"}, "redact_prefix": ""}
{"kind": "service", "name": "github-oauth", "service": "pocket-server", "credential": "github-oauth",
 "fields": {"PDC_GITHUB_CLIENT_ID": "…", "PDC_GITHUB_CLIENT_SECRET": "…", "PDC_GITHUB_ALLOWED_ID": "…"}}
```
