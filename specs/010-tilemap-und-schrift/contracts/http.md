# Contract: Auslieferung der Grafik-Assets

## `GET /web/gfx/{folder}/{file}`

| | |
| --- | --- |
| Zone | Web (Spec 008): Tailnet mit Allowlist, öffentlicher Eingang, lokal mit `PDC_ALLOW_LOCAL=1` |
| Sitzung | nötig (`require_session`), sonst 401 |
| `folder` | `tilemap` oder `fonts`, sonst 404 |
| `file` | `[a-z0-9][a-z0-9-]{0,63}\.(png|fnt|json)`, sonst 404 |
| Quelle | `$PDC_ASSETS_DIR/{folder}/{file}`, Standard `<repo>/assets` |
| 200 | Inhalt; `Content-Type` `image/png`, `text/plain; charset=utf-8` oder `application/json`; `ETag: "<sha256, 20 Zeichen>"`; `Cache-Control: private, no-cache` |
| 304 | bei passendem `If-None-Match`, mit `ETag` und `Cache-Control` |
| 404 | Datei fehlt oder Name/Ordner ungültig |

Alle anderen Sicherheitskopfzeilen der Web-Zone (CSP, `X-Frame-Options` …) gelten unverändert; nur `Cache-Control` weicht von `no-store` ab.

Web-UI lädt beim Start:

- `/web/gfx/tilemap/std-table-16-16.png`
- `/web/gfx/fonts/pocket-8x16.fnt`, `/web/gfx/fonts/pocket-8x16-table-8-16.png`
- `/web/gfx/fonts/pocket-8x16-bold.fnt`, `/web/gfx/fonts/pocket-8x16-bold-table-8-16.png`
