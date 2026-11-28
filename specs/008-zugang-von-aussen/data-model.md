# Data Model: Zugang von außen zur Web-UI

## Server (SQLite unter `PDC_DATA/pdc.db`, neue Tabellen)

| Tabelle | Spalten | Bemerkung |
| --- | --- | --- |
| `web_sessions` | `id_hash` (PK, SHA-256 hex des Geheimnisses), `created`, `expires`, `last_used`, `entrance` (`public`, `tailnet`, `local`), `pw_tag` | Geheimnis selbst nie gespeichert |
| `web_failures` | `source`, `entrance`, `ts` | Fehlversuche; älter als 1 h wird gelöscht |
| `web_locks` | `source` (PK), `level`, `until`, `last_fail` | Sperre je Quelle; `level` 0 = keine |
| `state` | `k`, `v` | neu: `web_unlock_done` (zuletzt angewandtes `PDC_WEB_UNLOCK_AT`), `web_brake_at` (letzte Auslösung der Gesamtbremse) |

### Sitzung (`web_sessions`)

- **Gültig**, wenn `expires > jetzt`, `created ≥ PDC_WEB_SESSIONS_NOT_BEFORE`, `entrance` = Eingang der Anfrage, `pw_tag` = Kennung des aktuellen Hashs.
- `expires` = `created + PDC_WEB_SESSION_DAYS` (fest, kein Verlängern). Beim Start: `expires = min(expires, jetzt + Laufzeit)`.
- Cookie-Name je Eingang: `__Host-pdc-pub`, `__Host-pdc-ts`, `__Host-pdc-local`.
- CSRF-Token: `HMAC-SHA256(key=geheimnis, msg="csrf")`, hex, nicht gespeichert.
- Übergänge: angelegt (Login) → gültig → abgelaufen | abgemeldet (Zeile gelöscht) | widerrufen (`NOT_BEFORE`, neues Passwort).

### Quelle und Sperre

- **Quelle**: öffentlich `pub:<ip>` (IPv6 als `/64`), ohne gültiges `X-Forwarded-For` `pub:unbekannt`; Tailnet `ts:<login>`; lokal `local`.
- **Sperre**: 5 Fehlversuche in 60 s → `level += 1` (höchstens 12), `until = jetzt + min(60 · 2^(level−1), 86400)`. Erfolg → Zeile gelöscht, Fehlversuche der Quelle gelöscht. 24 h nach Sperrende ohne Fehlversuch → `level` gilt als 0.
- **Gesamtbremse**: Fehlversuche mit `entrance = public` in der laufenden Kalenderminute ≥ 30 → öffentliche Versuche bis Minutenende abgelehnt.

## Konfiguration

`/etc/pocket-concierge/server.env` (root, 0600):

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `PDC_WEB_PASSWORD_HASH` | leer | argon2id-Hash, in einfachen Anführungszeichen; leer = Web-UI gesperrt |
| `PDC_WEB_SESSION_DAYS` | 30 | Sitzungslaufzeit in Tagen (1–365) |
| `PDC_WEB_SESSIONS_NOT_BEFORE` | 0 | Unix-Zeit; ältere Sitzungen ungültig (von `pocket-web-password`) |
| `PDC_WEB_UNLOCK_AT` | 0 | Unix-Zeit; beim Start Sperren aufheben, wenn neuer als zuletzt angewandt |

Vom Dienst (Unit):

| Variable | Bedeutung |
| --- | --- |
| `PDC_HOST` | 127.0.0.1 |
| `PDC_PORT` | privater Port (Serve), Standard 8000 |
| `PDC_PUBLIC_PORT` | öffentlicher Port (Funnel); leer = kein öffentlicher Socket |

`/etc/pocket-concierge/pocket-concierge.env`:

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `POCKET_CONCIERGE_SERVER_FUNNEL` | 0 | 1 = öffentlicher Eingang über Funnel |
| `POCKET_CONCIERGE_SERVER_PUBLIC_PORT` | privater Port + 1 | lokaler Socket für Funnel |
| `POCKET_CONCIERGE_SERVER_FUNNEL_PORT` | 8443 | öffentlicher Port (8443 oder 10000) |

## `/health` (Ergänzung)

```json
{"ok": true, "agent": "…", "stt": "…", "access": "open",
 "web": {"password": true, "public": true, "sessions": 2, "locks": 0, "brake_last_hour": false}}
```
