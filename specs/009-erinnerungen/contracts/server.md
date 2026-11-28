# Contract: Server und Erinnerungen

## `POST /interaction` (Geräte-API und `/web/interaction`)

Ist `action` = `choose` und `value` passt auf `^remind:(r[0-9]{1,9}):([0-9]{1,9}):(done|1h|tomorrow)$`:

1. Wie bisher: bekannte Interaktions-ID → `{"job": …, "already": true}`, nichts passiert.
2. `PDC_REMIND_CMD answer <value>` (ohne Shell, Zeitlimit 10 s, im Threadpool).
3. Sofort eine Bestätigungskarte: `kind: status`, `key: remind-<id>`, `topic: erinnerung`, Text aus der ersten Ausgabezeile (Exit 0) bzw. „Erinnerung gibt es nicht mehr“ (Exit 3) bzw. „Erinnerung gerade nicht änderbar“ (sonst). Die Karte ersetzt auf dem Gerät die Erinnerungskarte.
4. Exit 0: Job `interaction` mit `meta.remind` für den Concierge; der Text endet mit „Vom Server schon ausgeführt: … Bitte nur todos.md nachziehen, keine Karte nötig.“ Sonst: Job sofort `done`, nichts an den Concierge (Protokolleintrag mit Kennung).
5. Antwort: `{"job": …, "remind": "ok" | "stale" | "error"}`.

Bei der Bearbeitung des Jobs: `PDC_AGENT=concierge` → Übergabe per `pocket-inbox` ohne Statuskarte, danach `done`. Andere Agenten → `done` ohne Agentenaufruf.

## `POST /internal/cards`

Nach dem Speichern: Für jede Karte mit `key` = `remind-<id>` ruft der Server `PDC_REMIND_CMD ack <id>` auf (Threadpool, Fehler nur im Protokoll), außer der Job beginnt mit `remind-` (Rückfallkarte des Timers).
