# Vertrag: Broker-Seite `/broker/api/web-accounts`

Alle POST mit `X-PKB-CSRF`; nur im Tailnet (Tailscale-Identität aus der Allowlist), Akteur `tailnet:<login>` im Protokoll.

| Methode und Pfad | Body | Antwort | Tailnet |
| --- | --- | --- | --- |
| `GET /broker/api/state` | – | zusätzlich `web_accounts: {accounts, sites, legacy}` | nein |
| `POST /broker/api/web-accounts/resolve` | `{"query": "<login>|<id>"}` | `{"id", "login"}` | nein |
| `POST /broker/api/web-accounts` | `{"id", "login", "sites": "*"|[…]}` | `{"account"}` | ja |
| `POST /broker/api/web-accounts/{id}/sites` | `{"sites": "*"|[…]}` | `{"account"}` | ja |
| `POST /broker/api/web-accounts/{id}/owner` | `{}` | `{"account"}` | ja |
| `POST /broker/api/web-accounts/{id}/delete` | `{}` | `{}` | ja |

Fehler: 400 `bad_request` (ID, Seiten, letztes Konto, Eigentümer), 404 `not_found`, 409 `conflict` (schon vorhanden), 403 `forbidden` (pocket-server kein Auslieferungsziel), 502 `upstream` (GitHub nicht erreichbar), 429 `rate_limited`.

# Vertrag: `/auth/check` (pocket-server)

Eingänge: Sitzungs-Cookie, `X-Original-Method`, `X-Original-URI`, `X-PDC-Site` (von der Frontdoor gesetzt).

- 401 ohne gültige Sitzung (Konto entfernt = keine Sitzung).
- 403, wenn die Sitzung eine der beiden Seiten (Kopfzeile, Name aus dem Pfad) nicht darf; `broker` nur Eigentümer, Passwort und Notzugang.
- 403 bei fremder Herkunft für verändernde Methoden (wie bisher).
- sonst 204.
