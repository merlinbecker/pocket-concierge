# Datenmodell: GitHub über den Broker

Neue Tabellen in `broker.db` (SQLite des Brokers, ohne Geheimniswerte). Der Wert des PAT liegt nur in OpenBao unter `pocket/github-pat`; in `secrets` steht ein Eintrag `kind=github` mit Metadaten wie bei den übrigen Geheimnissen.

## `secrets` (vorhanden, neuer Typ)

| Feld | Bedeutung für `kind=github` |
| --- | --- |
| `name` | `github-pat` (A1: eines; weitere möglich) |
| `kind` | `github` |
| `hint` | Art (`fine-grained`, `classic`, später `app`) und letzte vier Zeichen |
| `attributes` | JSON: `expires` (aus der Antwortkopfzeile von GitHub, falls gemeldet), `checked` (letzte erfolgreiche Prüfung), `rotation_due` (bis zur bestätigten Rotation `1`) |

## `github_repos`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | INTEGER PK | |
| `identity` | TEXT | `rolle:<name>` oder `dienst:<unit>` |
| `repo` | TEXT | `<owner>/<repo>`, klein geschrieben |
| `state` | TEXT | `angefragt`, `bestätigt`, `abgelehnt`, `entfernt` |
| `profile` | TEXT | `arbeiten` oder `nur-lesen` |
| `default_rule` | TEXT | `freigabe` (Standard), `frei`, `frei-nach-ci` |
| `workflow_rule` | TEXT | `freigabe` (Standard) oder `frei` |
| `origin` | TEXT | `anfrage`, `vorschlag`, `nutzer` |
| `purpose` | TEXT | Zweck der Anfrage (Angabe der Rolle) |
| `created`, `decided` | REAL | |
| `actor` | TEXT | wer bestätigt hat (`tailnet:<login>`, `github:<login>`) |

Eindeutig: (`identity`, `repo`) für Zustände `angefragt` und `bestätigt`.

## `github_context`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `identity` | TEXT PK | |
| `purpose` | TEXT | höchstens 300 Zeichen, Angabe der Rolle |
| `repo` | TEXT | optional |
| `expires` | REAL | 4 Stunden nach dem Setzen |

## `github_requests`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | INTEGER PK | Nummer der Anfrage (`#N`) |
| `identity`, `repo` | TEXT | |
| `op` | TEXT | z. B. `pr.merge`, `ref.push.default`, `ref.force`, `ref.delete`, `tag.push`, `release.create`, `env.approve`, `secret.write`, `repo.settings`, `workflow.dispatch`, `workflow.paths`, `unknown.write` |
| `display` | TEXT | JSON zur Anzeige (Ref-Befehle, PR-Nummer und Titel, Methode und Pfad) |
| `canonical` | TEXT | kanonische Form der Bindung |
| `hash` | TEXT | SHA-256 von `canonical` |
| `purpose` | TEXT | aus dem Arbeitskontext oder nachgereicht |
| `state` | TEXT | `offen`, `freigegeben`, `abgelehnt`, `verbraucht`, `verfallen` |
| `created`, `decided`, `valid_until`, `used` | REAL | Freigabe gilt 60 Minuten ab `decided` |
| `actor`, `reason` | TEXT | |

Zustandsfolge: `offen` → `freigegeben` → `verbraucht` | `verfallen`; `offen` → `abgelehnt` | `verfallen` (nach 24 h).

## `audit` (vorhanden)

Neues Ereignis `github`: `actor` = Identität, `secret` = `github-pat`, `target` = `<repo> <op> <ziel kurz>`, `result` = `frei`, `freigabe #N`, `abgelehnt: <grund>` bzw. `HTTP <status>`, `size` = Bytes, `detail` = Zweck (gekürzt) und Bindungshash (16 Zeichen). Nie Token, Datei- oder Textinhalte. Hash-Kette wie bisher.

## Dateien

- Spiegel: `/var/lib/pocket-broker/git/<owner>/<repo>.git` (bare, Broker-Kennung, 0700). Löschen eines Repo-Eintrags aller Identitäten entfernt den Spiegel.
- Sicherung der alten Anmeldung (nur bis zur Rotation): `/var/lib/pocket-concierge/github-direkt.bak` (root, 0600).
