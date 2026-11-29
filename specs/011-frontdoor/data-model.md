# Data Model: Frontdoor

## Seite (`/etc/pocket-concierge/sites.d/<name>.conf`)

```text
# Von pocket-site verwaltet. Format: SCHLÜSSEL=wert, eine Zeile je Schlüssel.
NAME=app
TITLE=Meine App
TYPE=static
TARGET=/home/<benutzer>/roles/<rolle>/app/dist
ZONE=public
SPA=1
```

| Feld | Pflicht | Werte | Bedeutung |
| --- | --- | --- | --- |
| `NAME` | ja | `[a-z0-9]([a-z0-9-]{0,30}[a-z0-9])?`, nicht reserviert, = Dateiname | Unterpfad `/<name>/` |
| `TITLE` | nein | bis 60 Zeichen, ohne Steuerzeichen; Standard = Name | Anzeige auf der Startseite |
| `TYPE` | ja | `static` \| `upstream` | statisches Verzeichnis oder lokaler Dienst |
| `TARGET` | ja | `static`: absoluter Pfad unter der erlaubten Wurzel; `upstream`: `http://127.0.0.1:<port>` oder `http://[::1]:<port>` | Ziel |
| `ZONE` | nein | `public` (Standard) \| `tailnet-only` | wo die Seite erreichbar ist |
| `SPA` | nein | `1` (Standard) \| `0` | nur `static`: unbekannte Pfade → `index.html` |
| `STRIP` | nein | `0` (Standard) \| `1` | nur `upstream`: Präfix `/<name>` entfernen |

Werte dürfen in `"…"` oder `'…'` stehen; Zeilen mit `#` sind Kommentare; unbekannte Schlüssel sind ein Fehler.

## Erzeugt (`/etc/pocket-concierge/frontdoor/`)

- `nginx.conf`: vollständige Konfiguration der Instanz (zwei `server`-Blöcke).
- `sites.json`: Liste für Startseite und `pocket-status`:

```json
{"sites": [{"name": "app", "title": "Meine App", "type": "static", "zone": "public"}]}
```

Ohne Ziele, damit die Startseite keine Pfade des Hosts zeigt. pocket-server liest die Datei über `PDC_SITES_FILE` bei jedem Aufruf von `/` (klein, ändert sich selten). Fehlt sie, listet die Startseite nur die Web-UI.

## Einstellungen (`/etc/pocket-concierge/pocket-concierge.env`)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `POCKET_CONCIERGE_FRONTDOOR` | `1` | `0` = keine Frontdoor, Serve/Funnel direkt auf pocket-server |
| `POCKET_CONCIERGE_FRONTDOOR_PORT` | `8080` | Tailnet-Eingang; öffentlicher Eingang = Port + 1 |
| `POCKET_CONCIERGE_SITES_ROOT` | Home des Pocket-Benutzers | erlaubte Wurzel für statische Seiten |

## Zone

| Zone | Frontdoor-Port | pocket-server-Port | Cookie | Allowlist |
| --- | --- | --- | --- | --- |
| `tailnet` | 8080 | 8000 | `__Host-pdc-ts` | ja |
| `public` | 8081 | 8001 | `__Host-pdc-pub` | nein |
