# Datenmodell: Rechte-Broker (MVP)

Zwei Speicher: **OpenBao** (nur Werte) und **SQLite des Brokers** (`/var/lib/pocket-broker/broker.db`, alles andere, ohne Werte). Die SQLite ist auch bei versiegeltem Tresor lesbar.

## OpenBao (KV v2, Mount `pocket/`)

| Pfad | Inhalt |
| --- | --- |
| `pocket/data/<name>` (HTTP-Zugang) | `{"value": "<token>"}` |
| `pocket/data/<name>` (Dienst-Zugang) | `{"<FELD>": "<wert>", …}` |

Policy `pocket-broker`: `pocket/data/*` create/read/update/delete, `pocket/metadata/*` read/delete/list. Sonst nichts.

## SQLite

### secrets
| Feld | Bedeutung |
| --- | --- |
| name (PK) | `[a-z0-9][a-z0-9-]{0,62}` |
| kind | `http` (HTTP-Zugang) oder `service` (Dienst-Zugang) |
| base_url, methods (JSON), paths (JSON), header, attributes (JSON), redact_prefix | Ziel-Bindung (nur `http`) |
| service, credential, fields (JSON, nur Namen) | Auslieferung (nur `service`) |
| hint | `…` + letzte vier Zeichen, nur bei Werten ab 16 Zeichen |
| created, updated, delivered | Zeitpunkte |

Regeln: Basis-URL nur `https://host[:port][/pfad]` (Tests: `http://127.0.0.1`); Methoden aus GET, HEAD, POST, PUT, PATCH, DELETE; Pfadmuster beginnen mit `/`, ohne `..`, `?`, `%`; Platzhalter `{attr}`, `*` (ein Segment), `**` (Rest); Kopfzeile `Name: … {secret} …`; Wert 8 bis 8192 Zeichen ohne Leer-/Steuerzeichen; Dienst aus `PKB_DELIVER_TARGETS`; Feldnamen `[A-Z][A-Z0-9_]{0,63}`.

### requests
| Feld | Bedeutung |
| --- | --- |
| id | fortlaufend |
| identity | `rolle:<name>` oder `dienst:<unit>` (vom Broker erkannt) |
| secret, mode (`use`), duration, purpose (≤ 500 Zeichen) | Wunsch |
| state | `offen` → `freigegeben` \| `abgelehnt` \| `verfallen` (nach 7 Tagen) |
| reason, created, decided, grant_id | |

Höchstens 10 offene je Identität; eine erneute Anfrage zum selben Geheimnis aktualisiert die offene.

### grants
| Feld | Bedeutung |
| --- | --- |
| id, identity, secret | |
| mode | `use` (benutzen, HTTP-Zugang) oder `deliver` (ausliefern, Dienst-Zugang an `dienst:<service>`) |
| created, expires (NULL = bis Widerruf), ended | |
| state | `active` → `entzogen` \| `abgelaufen` \| `verfallen` (Geheimnis gelöscht) \| `ersetzt` |
| request_id | Bezug zur Anfrage |

Dauern: `1h`, `1d`, `7d`, `30d`, `unbefristet`, `<n>h`, `<n>d` (≤ 365 Tage). Eine neue Freigabe für dieselbe Identität und dasselbe Geheimnis ersetzt die alte.

### passkeys
`id, cred_id (base64url, eindeutig), public_key (COSE), sign_count, name, created, last_used`. Dazu in `state`: `rp_id`, `origin` (beim ersten Passkey festgehalten).

### state (Schlüssel/Wert)
`locked` (0/1), `sealed_since` (`<boot_id>|<zeit>`), `sealed_notified`, `audit_anchor`, `last_prune`, `rp_id`, `origin`.

### audit (Hash-Kette)
`id, ts, actor, event, secret, target, result, size, detail, prev, hash` mit `hash = SHA-256(prev || JSON[ts, actor, event, secret, target, result, size, detail])`. Erster `prev` = 64 × `0` bzw. `audit_anchor` nach dem Kürzen (90 Tage). Nie Werte, nie Bodies; Ziel ohne Query-String; Zweck ≤ 200 Zeichen.

Ereignisse: `start`, `tresor-einrichtung`, `tresor-anmeldung`, `entsperren`, `entsperren-pause`, `versiegelt-hinweis`, `geheimnis-angelegt|-ersetzt|-gelöscht`, `ausgeliefert`, `anfrage`, `anfrage-aktualisiert|-abgewiesen|-abgelehnt|-verfallen`, `freigabe`, `verlängert`, `freigabe-entzogen|-abgelaufen|-verfallen|-ersetzt`, `nutzung` (Ergebnis `HTTP <status>` oder `abgelehnt: <code>`), `alles-sperren`, `sperre-aufheben`, `passkey-angelegt|-entfernt|-registrierung`, `step-up`, `passkeys-zurückgesetzt`.

## Im Speicher (nie auf Platte)

Token des Brokers bei OpenBao, AppRole-Werte (bis zum Neustart), Broker-Sitzungen mit CSRF-Token, Step-up-Ende und Challenge, Fehlversuche beim Entsperren, Rate-Limit-Zähler.

## Dateien

| Datei | Eigentümer, Modus | Inhalt |
| --- | --- | --- |
| `/run/pocket-broker/status.json` | pocket-broker, 0644 | Zustand ohne Namen von Geheimnissen (für `pocket-status`) |
| `/var/lib/pocket-broker/notify/*.txt` | pocket-broker, 0600 | Hinweis an den Concierge, ohne Geheimnisse |
| `/var/lib/pocket-broker/outbox/<dienst>--<name>[.delete]` | pocket-broker, 0600 | Credential für einen Dienst (Sekunden, bis der Spool zustellt) |
| `/etc/credstore.encrypted/pocket-broker.openbao-approle` | root, 0600 | AppRole des Brokers, `systemd-creds` |
| `/etc/pocket-concierge/credentials/<dienst>/<name>` | Dienstnutzer, 0600 (Ordner 0700) | `NAME=wert` je Zeile |
| `/etc/pocket-concierge/broker.env` | root:pocket-broker, 0640 | Einstellungen ohne Geheimnisse |
| `/etc/openbao/openbao.hcl` | root:openbao, 0640 | Konfiguration von OpenBao |
