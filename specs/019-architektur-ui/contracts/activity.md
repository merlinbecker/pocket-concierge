# Contract: `pocket-activity` und `activity.json`

Werkzeug für Rollen, um laufende Arbeit (vor allem Unteragenten) für die Architektur-UI sichtbar zu machen.

```text
pocket-activity start <id> --repo <key> [--spec <NNN-name>] [--phase specify|plan|tasks|implement|review] [--text "<kurz>"]
pocket-activity beat  <id> [--phase …] [--text …]
pocket-activity done  <id>
pocket-activity list
```

- Schreibt atomar `<arbeitsverzeichnis-der-rolle>/.pocket/activity.json` (Rolle aus `POCKET_ROLE` bzw. dem Arbeitsverzeichnis). Die Datei liegt nie in einem Repo.
- `<id>`: `[A-Za-z0-9._-]{1,64}`; `--text` höchstens 120 Zeichen, Steuerzeichen entfernt. Regel in der Vorlage: kein Inbox-Inhalt, keine Namen Dritter, keine Geheimnisse.
- Höchstens 50 Einträge; älteste fallen weg.

```json
{"version": 1, "entries": [
  {"id": "agent-1", "repo": "beispiel-app", "spec": "007-beispiel", "phase": "implement",
   "text": "Aufgaben 3–5", "started": "2026-11-30T11:20:00Z", "beat": "2026-11-30T11:50:00Z"}
]}
```

- Sammler: liest nur Rollen vom Typ `bauen`; ungültige Einträge werden verworfen; `beat` älter als 2 h → `stale: true`, älter als 24 h → nicht angezeigt.
- Hooks (Vorlage der Bau-Rolle, Projekteinstellungen der Rolle): beim Start eines Unteragenten `pocket-activity start`, beim Ende `pocket-activity done`, mit der Kennung aus den Hook-Daten. Ohne Hook-Unterstützung ruft die Rolle das Werkzeug laut Arbeitsanweisung selbst.
