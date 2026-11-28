# Data Model: Web-UI als erster Geräte-POC

## Server (SQLite unter `PDC_DATA/pdc.db`)

| Tabelle | Spalten | Bemerkung |
| --- | --- | --- |
| `jobs` | `id`, `kind` (`text`, `voice`, `interaction`), `input`, `status`, `created` | `id` = Aufnahme-ID, Interaktions-ID oder zufällig; neuer Zustand `waiting` (beim Concierge) |
| `cards` | `seq` (since-Cursor), `job`, `body` (JSON), `ts` | unverändert; `body` ist eine geprüfte Karte |
| `state` | `k`, `v` | Session-ID des Modus `claude` |

Zustände eines Jobs: `uploading` → `transcribing` → `queued` → `running` → `waiting` (nur Modus `concierge`) → `done`; jederzeit `error`. Text und Interaktionen beginnen bei `queued`. `pocket-card` setzt `waiting` bzw. `running` auf `done`.

## Karte (DSL v1, Ergänzungen dieses Features)

| Feld | Neu | Regel |
| --- | --- | --- |
| `v` | – | fehlt → 1 (Reparatur); andere Werte → Textkarte |
| `title` | – | Pflicht, max. 30 Zeichen; fehlt → „Antwort“ |
| `kind` | – | `status`, `result`, `question`, `error`; sonst `result` |
| `key` | ja | optional, `[A-Za-z0-9_.:-]{1,64}`; neue Karte mit gleichem Schlüssel ersetzt die alte in der UI |
| `topic` | ja | optional, max. 24 Zeichen, z. B. `todos`, `kalender`, `projekt` |
| `elements` | – | Liste, max. 12; unbekannte Typen entfernt |
| `choices` | – | max. 4; `label` Pflicht (max. 24 Zeichen), `value` fehlt → `label`; fehlt ganz → `[{"label":"OK","value":"ok"}]` außer bei `status` |

Elemente:

| `t` | Felder | Grenzen |
| --- | --- | --- |
| `text` | `s` | 120 Zeichen |
| `list` | `items` | 6 Einträge à 40 Zeichen, Rest als „… und N weitere“ |
| `icon` | `tile` | 1–8, sonst 1 |
| `bar` | `value`, `label` | `value` als Zahl 0–1, sonst 0 |
| `kv` | `k`, `val` | je 20 Zeichen |
| `sep` | – | – |
| `checklist` (neu) | `items`: `[{"id","s","done"}]` | 6 Einträge; `id` fehlt → Position; `s` 40 Zeichen; `done` boolesch |

Server-Felder in `/inbox` und `/events`: `id` (= `seq`), `job`, `ts`.

## Interaktion (`POST /interaction`)

| Feld | Pflicht | Bedeutung |
| --- | --- | --- |
| `id` | ja | Kennung vom Gerät, wird Job-ID; zweites Senden ändert nichts |
| `card` | nein | `seq` der Karte |
| `action` | nein | `choose` (Standard), `check`, `uncheck` |
| `item` | bei `check`/`uncheck` | `id` des Eintrags |
| `value` | bei `choose` | Wert der Auswahl |

## Browser (`localStorage`)

| Schlüssel | Inhalt |
| --- | --- |
| `pdc.token` | Geräte-Token |
| `pdc.cards` | letzte 30 Karten (Offline-Ansicht) |
| `pdc.since` | letzter since-Cursor |

Vorgemerkte Häkchen leben nur im Speicher der Seite, bis eine neuere Karte mit gleichem `key` oder gleichem Job kommt.

## Host

| Pfad | Inhalt | Rechte | Erzeugt |
| --- | --- | --- | --- |
| `/etc/pocket-concierge/server.env` | `PDC_TOKEN`, `PDC_ALLOWED_LOGINS` (leer = gesperrt), `PDC_AGENT`, `PDC_STT`, `MISTRAL_API_KEY` … | root, 0600 | einmal von `setup-host.sh`, dann vom Nutzer gepflegt |
| `/etc/pocket-concierge/card.env` | `PDC_CARD_TOKEN`, `PDC_URL` | root:Pocket-Gruppe, 0640 | `setup-host.sh`; Token bleibt erhalten |
| `<checkout>/server/.venv/` | Python-Umgebung | root | `setup-host.sh`, neu bei geänderten Anforderungen |
| `~<pocket-user>/.local/share/pocket-concierge/server/` | `PDC_DATA` | Pocket-Benutzer | Dienst |

`pocket-concierge.env` (optional): `POCKET_CONCIERGE_SERVER` (`1`/`0`), `POCKET_CONCIERGE_SERVER_PORT` (8000), `POCKET_CONCIERGE_SERVER_SERVE` (`tailscale`/`none`).
