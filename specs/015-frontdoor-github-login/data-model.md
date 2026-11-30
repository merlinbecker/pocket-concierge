# Datenmodell: Spec 015

Alles in der SQLite-Datenbank von pocket-server (`$PDC_DATA/pdc.db`), neben Spec 008.

## web_sessions (Spec 008, erweitert)

| Spalte | Bedeutung |
| --- | --- |
| `id_hash` | SHA-256 des Sitzungsgeheimnisses (Cookie) |
| `created`, `expires`, `last_used` | Zeitpunkte; `expires` absolut |
| `entrance` | `public`, `tailnet`, `local` |
| `pw_tag` | Bindung: bei `password` die ersten 16 Zeichen des SHA-256 des Hashs, bei `github` des SHA-256 von `github:<erlaubte ID>` |
| `origin` (neu) | `password` (Standard für alte Zeilen), `github`; `emergency` mit Teil B |

Gültig, wenn nicht abgelaufen, nicht vor `PDC_WEB_SESSIONS_NOT_BEFORE`, Eingang passt und die Herkunft im aktuellen Modus erlaubt ist: `password` nur in `password`/`both` mit passendem Hash, `github` nur in `both`/`github` mit passender Konto-ID; `emergency` (Teil B) immer.

Dauer: GitHub-Sitzungen `PDC_WEB_GITHUB_SESSION_DAYS` (Standard 7, beide Zonen), Passwort-Sitzungen unverändert `PDC_WEB_SESSION_DAYS` (Standard 30), Notzugang (Teil B) 12 Stunden.

## web_oauth (neu)

| Spalte | Bedeutung |
| --- | --- |
| `id_hash` | SHA-256 des Werts im Cookie `__Host-pdc-oauth` |
| `state` | Zufall (256 Bit) |
| `verifier` | PKCE-Verifier (43+ Zeichen) |
| `next` | geprüftes Rücksprungziel |
| `entrance`, `source` | Zone und Quelle beim Start |
| `created` | Start; gültig 10 Minuten, einmal (wird beim Rückruf gelöscht) |

## web_github_logins (neu)

`ts`, `entrance`, `two_fa` (1, 0, NULL = Feld fehlte). Nur erfolgreiche Anmeldungen; für `pocket-web-login status` und `switch github`. Keine IDs, keine Tokens.

## web_emergency (Teil B, noch nicht angelegt)

`hash` (SHA-256 des Einmalwerts), `created`, `expires` (10 Minuten), `used` (Zeitpunkt oder NULL).

## Anmeldemodus

`PDC_WEB_LOGIN_MODE` in `server.env` (später gesetzt von `pocket-web-login`): `password` (Standard, auch bei leerem oder unbekanntem Wert), `both` (Alias `password+github`), `github`. GitHub gilt nur in `both`/`github` und nur mit gültigen Zugangsdaten.
