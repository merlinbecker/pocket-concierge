# Datenmodell: Quota-Management

Alle Dateien liegen unter `~/.local/state/pocket-concierge/` des Pocket-Benutzers, werden atomar (temporär + Umbenennen) und unter der Sperre `quota/.lock` geschrieben. Keine Inhalte aus Verläufen, Aufträgen oder Erinnerungen.

## `paused-until` (bestehend)

Eine Zeile, Unix-Sekunden. Wird von `pocket-quota` zusammen mit `state.json` geschrieben und von `pocket-watch` und `pocket-remind` gelesen.

## `quota/state.json`

```json
{
  "pause": {"until": 1795939320, "kind": "five_hour", "role": "concierge",
            "source": "transcript", "reset": 1795939200, "since": 1795920843, "resumed": false},
  "continued": {"concierge": 1795939400},
  "wakes": {"concierge": 1795939400},
  "warned": {"1796112000": ["warn"]},
  "nightly": {"file": "2026-11-29-030000-concierge-123.md", "start": 1795916400, "start_pct": 41.0, "stop_sent": false},
  "silent": {"concierge": 1795940000},
  "acked": ["j-abc123"]
}
```

| Feld | Bedeutung |
| --- | --- |
| `pause.kind` | `five_hour`, `seven_day`, `unknown`, `manual` |
| `pause.source` | `transcript` (resetsAt), `text` (Meldung gelesen), `fallback` (pauschal), `manual` |
| `pause.resumed` | Reihe nach der Pause schon gelaufen (übersteht Neustarts) |
| `continued` | Rolle → Zeitpunkt des letzten Anstoßes zum Weitermachen |
| `wakes` | Rolle → letzte Weckzeit (für den Verdacht „geweckt, aber keine Reaktion“) |
| `silent` | Rolle → wann der Concierge zuletzt über eine Rolle ohne Reaktion informiert wurde |
| `warned` | Wochen-Reset → verschickte Stufen (`warn`, `save`) |
| `nightly` | laufende Nachtwartung fürs Budget |
| `acked` | Job-IDs, die während der Pause schon quittiert wurden (höchstens 200) |

## `quota/scan.json`

Lesestand je Verlaufsdatei und je Rolle die Zeit des letzten Limits und der letzten Antwort: `{"files": {"<pfad>": {"pos": 120}}, "roles": {"concierge": {"last_limit": 1795920843, "limit_source": "transcript", "last_reply": 1795920000}}}`. Nur Positionen und Zeiten. **Unterbrochen** ist eine Rolle, wenn `last_limit` jünger ist als `last_reply` und als `continued`.

## `quota/rate-<rolle>.json`

```json
{"ts": 1795930000, "five_hour": {"pct": 42.0, "resets_at": 1795939200},
 "seven_day": {"pct": 63.0, "resets_at": 1796112000}}
```

## Auftragskopf (Inbox-Datei)

Neu: `kind: inbox|web|nightly|remind|quota` (von `pocket-inbox --kind`). Optional von Rollen: `park_reason: quota` für Aufträge, die bis zum Reset warten (alles andere in `parked/` bleibt liegen).

## Statistik (`pocket-quota stats --json`)

```json
{"estimate": true, "days": 7, "unit": "gewichtete Token (Schätzung)", "from": "...", "to": "...",
 "total": 123456.0,
 "roles": [{"role": "concierge", "weight": 80000.0, "share": 64.8, "replies": 120, "subagents": 0.0}],
 "kinds": [{"kind": "web", "weight": 50000.0, "share": 40.5}],
 "days_detail": [{"day": "2026-11-29", "weight": 1000.0, "roles": {"concierge": 800.0}}],
 "role_kind": [{"role": "concierge", "kind": "web", "weight": 50000.0}],
 "weeks": [{"week": "2026-W48", "weight": 123456.0}]}
```

## Status (`pocket-quota status --json`)

```json
{"now": 0, "pause": {...} | null, "stage": "normal|warn|save|unknown",
 "usage": {"seven_day": {"pct": 63.0, "resets_at": 0, "age": 120} | null, "five_hour": {...} | null,
           "source": "statusline"},
 "interrupted": ["concierge"], "shares_24h": [{"role": "concierge", "share": 70.0}], "estimate": true}
```
