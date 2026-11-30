# Contract: `status.json`

Vom Sammler jede Minute atomar geschrieben (`status.json.tmp` → `rename`) ins Ausgabeverzeichnis der Seite; der Browser lädt `./status.json` mit `cache: "no-store"`. Enthält nie Tokens, Geheimniswerte, Zweck-Texte von Broker-Anfragen, Pfade auf dem Server oder Inbox-Inhalte.

```json
{
  "version": 1,
  "generated": "2026-11-30T12:00:00Z",
  "sources": {
    "github":   {"ok": true,  "at": "2026-11-30T11:58:00Z", "problem": ""},
    "broker":   {"ok": true,  "at": "2026-11-30T12:00:00Z", "problem": ""},
    "activity": {"ok": true,  "at": "2026-11-30T12:00:00Z", "problem": ""},
    "host":     {"ok": true,  "at": "2026-11-30T12:00:00Z", "problem": ""}
  },
  "running": [
    {"kind": "subagent", "repo": "beispiel-app", "spec": "007-beispiel", "phase": "implement",
     "text": "Aufgaben 3–5", "since": "2026-11-30T11:20:00Z", "stale": false, "link": "spec/beispiel-app/007-beispiel/"},
    {"kind": "pr", "repo": "beispiel-app", "title": "Beispiel", "number": 12, "checks": "running",
     "link": "https://github.com/<owner>/<repo>/pull/12"},
    {"kind": "workflow", "repo": "beispiel-app", "name": "Infra", "since": "…", "link": "https://github.com/<owner>/<repo>/actions/runs/1"},
    {"kind": "pocket-update", "since": "…", "link": ""}
  ],
  "approvals": [
    {"kind": "deploy", "repo": "beispiel-app", "environment": "infra", "since": "…", "link": "https://github.com/<owner>/<repo>/actions/runs/2"},
    {"kind": "merge", "repo": "beispiel-app", "number": 13, "title": "…", "link": "https://github.com/<owner>/<repo>/pull/13"},
    {"kind": "broker-request", "id": "r-…", "identity": "rolle:<rolle>", "secret": "<name>", "since": "…", "link": "/broker/"},
    {"kind": "priv-request", "id": "p-…", "identity": "rolle:<rolle>", "action": "pocket-update", "since": "…", "link": "/broker/"}
  ]
}
```

- `kind`: `subagent` | `pr` | `workflow` | `pocket-update` bzw. `deploy` | `merge` | `broker-request` | `priv-request`.
- `merge`: PR offen, kein Entwurf, alle Checks erfolgreich, kein „changes requested“.
- `pr` unter `running`: PR offen mit laufenden oder fehlgeschlagenen Checks bzw. Entwurf.
- Name eines Geheimnisses (`secret`) ist kein Geheimnis und steht schon heute in der Broker-Seite; Wert und Zweck nie.
- Fällt eine Quelle aus: `ok: false`, `problem` kurz (`kein Token`, `GitHub 403`, `Broker nicht erreichbar`), Einträge dieser Quelle aus dem letzten erfolgreichen Lauf mit `"stale": true`.
