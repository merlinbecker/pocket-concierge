# Data Model: Härtung H1

## Broker (SQLite, `/var/lib/pocket-broker/broker.db`)

### `priv_requests`

| Feld | Bedeutung |
| --- | --- |
| `id` | Nummer der Anfrage |
| `identity` | `rolle:<name>` oder `dienst:<unit>` (aus cgroup) |
| `action` | Name im Katalog |
| `params` | JSON-Liste der Parameter, wie angefragt |
| `purpose` | Zweck (Angabe der Rolle, als Daten behandelt) |
| `canonical` | kanonische Form vom Helfer (JSON) |
| `hash` | SHA-256 der kanonischen Form |
| `display` | JSON: argv, shell-quotiert, Titel, Klasse, nur einmalig, raw, Zusatzinfo |
| `klass`, `once_only` | Klasse und ob nur einmalige Freigabe |
| `state` | `offen` → `freigegeben` → `läuft` → `ausgeführt`/`fehlgeschlagen`; `abgelehnt`, `verfallen`, `abgebrochen` |
| `mode`, `duration` | Art der Freigabe (`once`, `window`) und Dauer |
| `created`, `decided`, `finished` | Zeiten |
| `exit_code`, `output`, `truncated`, `reason` | Ergebnis (Ausgabe höchstens 64 KB, bereinigt) |
| `grant_id` | Freigabe für eine Zeitspanne, falls gewählt bzw. genutzt |

### `priv_grants`

`id`, `identity`, `action`, `hash`, `created`, `expires`, `state` (`active`, `entzogen`, `abgelaufen`), `request_id`, `ended`. Eine Freigabe gilt nur für **dieselbe Identität und denselben Hash**.

### Protokoll

Neue Ereignisse: `priv-anfrage`, `priv-freigabe` (detail: Art, Dauer, Hash), `priv-abgelehnt`, `priv-ausführung` (result: Exit-Code, size: Ausgabe), `priv-fehler`, `priv-freigabe-entzogen`, `priv-verfallen`, `setup-code`.

## Host

| Pfad | Inhalt |
| --- | --- |
| `/etc/pocket-concierge/hardening/` | root, 0700 |
| `…/active` | Marker: H1 ist aktiv (Zeit, Agent, Admin) |
| `…/admin-confirmed` | `user=<admin>` und Zeit der Bestätigung |
| `…/backup/sudoers/<datei>` | Originale der veränderten sudoers-Dateien |
| `…/backup/groups` | Gruppen, aus denen der Agent entfernt wurde |
| `/etc/sudoers.d/50-pocket-admin` | `<admin> ALL=(ALL:ALL) NOPASSWD: ALL` |
| `/etc/sudoers.d/60-pocket-agent` | Allowlist (nur mit H1) |

## Einstellungen (`pocket-concierge.env`)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `POCKET_CONCIERGE_HARDENING` | `0` | H1 an (1) oder aus (0) |
| `POCKET_CONCIERGE_ADMIN_USER` | – | Name der Admin-Kennung |
| `POCKET_CONCIERGE_ADMIN_KEYS_FILE` | – | Datei mit öffentlichen SSH-Schlüsseln (sonst `authorized_keys` des Agenten) |
| `POCKET_CONCIERGE_UPDATE_WAIT` | `15m` | Wie lange `pocket-update` auf die Freigabe wartet |

`broker.env` bekommt mit H1 `PKB_HARDENING=1` (privilegierte Aktionen an, Einrichtungsmodus nur mit Code, Web-Socket nur aus der Frontdoor).
