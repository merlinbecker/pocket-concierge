# Vertrag: Rollen-Schnittstelle und `pocket-secret`

Unix-Socket `/run/pocket-broker/role.sock` (0666), HTTP/1.1, eine Anfrage je Verbindung. Identität aus `SO_PEERCRED` und cgroup, nie aus der Anfrage.

## Endpunkte

| Methode, Pfad | Eingabe | Antwort 200 |
| --- | --- | --- |
| `GET /v1/status` | – | `{"identity", "vault": ready\|sealed\|uninitialized\|unavailable\|no_login, "locked", "sealed_since"}` |
| `GET /v1/list` | – | `{"identity", "secrets": [{name, kind, methods, paths, attributes: [Namen]}], "grants": [eigene aktive], "requests": [eigene, letzte 20]}`; Dienst-Zugänge erscheinen nicht |
| `POST /v1/request` | JSON `{"secret", "purpose", "duration"}` | `{"id", "state": "offen", "updated"?}` |
| `POST /v1/http` | Kopfzeilen `X-PKB-Secret`, `X-PKB-Method`, `X-PKB-Target` (`/pfad` relativ zur Basis-URL oder volle URL), `X-PKB-Headers` (JSON-Objekt); Body = Request-Body (≤ 20 MB) | Body = bereinigte Antwort (≤ 5 MB), Kopfzeilen `X-PKB-Status` (Status des Ziels), `X-PKB-Upstream-Headers` (JSON, bereinigt, ohne `Set-Cookie`), `X-PKB-Truncated` |
| `POST /v1/inbox/attest` | JSON `{"to", "id", "sha256"}` (Spec 069); Absender bestimmt der Broker am Socket | `{"sender", "at", "attest": "v1 <identität> <at> <Signatur base64>"}`; ohne Schlüssel `unavailable` (503), über 120/min `rate_limited` |
| `POST /v1/admin/lock` | nur uid 0 | `{"ok": true}` |
| `POST /v1/admin/passkey-reset` | nur uid 0 | `{"ok": true, "removed": n}` |

Fehler: JSON `{"error": code, "message": text}` und Kopfzeile `X-PKB-Error: code`.

| code | HTTP | `pocket-secret` |
| --- | --- | --- |
| `sealed`, `uninitialized`, `unavailable` | 503 | 75 |
| `rate_limited`, `paused` | 429 | 75 |
| `timeout` | 504 | 75 |
| `locked`, `no_grant`, `binding`, `forbidden` | 403 | 77 |
| `not_found` | 404 | 77 |
| `bad_request` | 400 | 2 |
| `too_large` | 413 | 1 |
| `too_many` | 429 | 1 |
| `upstream` | 502 | 1 |

## `pocket-secret`

```text
pocket-secret request <name> --zweck "wozu" [--dauer 7d]
pocket-secret list
pocket-secret status
pocket-secret http <name> <METHODE> <url|/pfad> [--data-file datei] [--header 'Name: Wert']... [-o ausgabe] [--wait 10m] [-v]
```

- Exit-Codes: 0 Ziel 2xx/3xx, 1 Ziel 4xx/5xx oder Fehler, 2 Aufruf falsch, 69 Broker nicht erreichbar, 75 später erneut (versiegelt …), 77 nicht erlaubt.
- `http`: Body nach stdout bzw. `-o`, `HTTP <status>` nach stderr, mit `-v` auch die Kopfzeilen der Antwort. `--wait` (≤ 30 min) wartet nur bei `sealed`/`uninitialized`/`unavailable`.
- Verbotene Kopfzeilen: `Authorization`, `Cookie`, `Host`, `Proxy-*`, `Content-Length`, `Transfer-Encoding`, `Connection`, `Upgrade`, `TE`, `Trailer`, `Keep-Alive`, `Expect` und die Kopfzeile der Schablone.

Beispiel (Bilderrahmen-Dienst):

```bash
pocket-secret request bilderrahmen-wohnzimmer --zweck "Tagesbild hochladen" --dauer 30d
pocket-secret http bilderrahmen-wohnzimmer PUT '/api/push/v1/frames/{frame_id}/image' \
  --data-file bild.png --header 'Content-Type: image/png'
```
