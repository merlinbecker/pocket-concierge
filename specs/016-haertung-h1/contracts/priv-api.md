# Contract: privilegierte Aktionen

## Rollen-Socket (`/run/pocket-broker/role.sock`)

| Methode, Pfad | Body | Antwort |
| --- | --- | --- |
| `POST /v1/priv/request` | `{"action", "params": [...], "purpose"}` | `{"id", "state", "hash", "argv", "display", ...}`; bei bestehender Freigabe für die Zeitspanne sofort `state: läuft` |
| `GET /v1/priv/<id>` | – | Anfrage der eigenen Identität mit Ergebnis (`exit_code`, `output`, `truncated`) |
| `GET /v1/priv` | – | eigene Anfragen (20) und aktive Freigaben |
| `POST /v1/admin/setup-code` | – | nur root außerhalb einer Rolle: `{"code", "valid_until"}` |

Fehler wie bisher (`{"error", "message"}`): `priv_off` (403, ohne H1), `bad_request` (400, Validierung), `locked` (403), `too_many` (429), `unavailable` (503, Helfer nicht erreichbar).

## Web (`/broker/api/…`, Frontdoor, nur Tailnet)

| Pfad | Passkey |
| --- | --- |
| `GET state` → zusätzlich `priv: {enabled, requests, grants}` | – |
| `POST priv/<id>/options {"mode": "once"\|"window", "duration"}` → WebAuthn-Optionen | – |
| `POST priv/<id>/approve {"mode", "duration", "credential"}` | **ja, je Freigabe** (Challenge an id, Hash, Art, Dauer gebunden) |
| `POST priv/<id>/deny {"reason"}` | nein |
| `POST priv/grants/<gid>/revoke` | nein |

## Helfer (`/run/pocket-privd/privd.sock`, nur Broker-Kennung)

Eine Zeile JSON hinein, eine Zeile JSON hinaus, dann Ende der Verbindung.

- `{"op": "render", "action", "params"}` → `{"ok": true, "canonical", "hash", "display"}` oder `{"ok": false, "error", "message"}`
- `{"op": "execute", "action", "params", "hash"}` → `{"ok": true, "exit_code", "output", "truncated", "duration", "async"}`; `error: "hash"` bei Abweichung
- `{"op": "catalog"}` → Liste der Aktionen

## Werkzeug `pocket-priv`

```
pocket-priv request <aktion> [param …] --zweck "…" [--wait 10m]
pocket-priv status <id> [--wait 10m]
pocket-priv list
pocket-priv katalog
```

Exit-Codes: 0 ausgeführt mit Exit 0; 1 ausgeführt mit anderem Exit-Code oder fehlgeschlagen; 2 Aufruf oder Parameter falsch; 69 Broker nicht erreichbar; 75 wartet noch (offen), Helfer nicht erreichbar; 77 abgelehnt, gesperrt, ohne H1.
