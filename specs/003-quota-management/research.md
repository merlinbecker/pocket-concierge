# Research: Quota-Management

Stand 2026-11-29. Geprüft auf einem laufenden Server (Claude Code 2.1.x) und gegen die Doku von Claude Code (Statuszeile: <https://code.claude.com/docs/en/statusline>). Aus echten Verläufen wurden nur Feldnamen und die Form der Limit-Meldung übernommen, keine Inhalte; alle Testdaten sind synthetisch.

## 1. Limit-Meldung im Terminal

- **Befund**: Beobachtet wurde `You've hit your 5-hour limit · resets 8am (UTC)` und `You've hit your 5-hour limit · resets 6:20pm (UTC)`. Die Zeit hat keine Minuten, wenn sie voll ist, Zeitzone in Klammern, kein Datum. Im Programm von Claude Code heißen die Grenzen `5-hour limit`, `weekly limit`, `Opus limit`, `Sonnet limit`; daneben gibt es die Form `You've hit your session limit`.
- **Entscheidung**: Muster `hit your .*limit` (einstellbar, `LIMIT_PATTERN` bleibt als Rückfall-Muster) und Zeit `resets (<Mon> <Tag>, )?<h>[:mm](am|pm) (<Zone>)`. Ohne Datum: nächstes Vorkommen. Zone über `zoneinfo`, unbekannte Zone → `POCKET_CONCIERGE_TZ`.
- **Annahme**: Die Form mit Datum für das Wochenlimit ist nicht belegt; sie ist vorsorglich enthalten.

## 2. Limit-Eintrag im Verlauf (Hauptquelle)

- **Befund**: Beim Limit schreibt Claude Code in den Verlauf (`~/.claude/projects/<Pfad>/<Sitzung>.jsonl`) einen `assistant`-Eintrag mit `model: "<synthetic>"`, `error: "rate_limit"`, `isApiErrorMessage: true`, `apiError: "usage_limit_reached"`, `apiErrorStatus: 429` und `quotaLimits` bzw. `apiErrorParams.rate_limit_info` mit `status: "rejected"`, `resetsAt` (Unix-Sekunden) und `rateLimitType` (`five_hour`; im Programm außerdem `seven_day`, `seven_day_opus`, `seven_day_sonnet`, `seven_day_overage_included`, `overage`). Der Text ist dieselbe Meldung wie im Terminal. Beispiel: `resetsAt` 08:00 UTC passte genau zu „resets 8am (UTC)“.
- **Entscheidung**: Diese Einträge sind die erste Quelle für Pause, Art und Reset-Zeit, weil sie genau, mit Zeitstempel und auch für Sitzungen ohne Wecken (Nutzer direkt in der Sitzung, Unteragenten) vorliegen. Das Format ist nicht dokumentiert: Jedes Feld wird einzeln geprüft, Fehlendes fällt auf den Text bzw. die Terminal-Meldung bzw. die pauschale Pause zurück.
- **Verworfen**: Nur das Terminal lesen (ungenau, Wortlaut ändert sich, alte Meldungen bleiben stehen).

## 3. Statuszeile (echte Prozentwerte)

- **Befund (dokumentiert)**: Ein Statuszeilen-Befehl (`statusLine` in `~/.claude/settings.json`) bekommt JSON auf stdin, darunter `rate_limits.five_hour.used_percentage`, `rate_limits.seven_day.used_percentage` (0–100) und je `resets_at` (Unix-Sekunden). Nur für Abo-Konten (Pro, Max, …) und erst nach der ersten Antwort. Er läuft bei neuen Antworten, beim Start und wenn ein Fenster sein `resets_at` erreicht; „runs locally and does not consume API tokens“.
- **Entscheidung**: Das Setup trägt `/usr/local/bin/pocket-quota statusline` ein, wenn keine Statuszeile gesetzt ist (`POCKET_CONCIERGE_QUOTA_STATUSLINE=0` schaltet das ab), und überschreibt nie eine eigene. Der Befehl speichert nur die vier Zahlen und den Zeitpunkt je Rolle und zeigt `Quota 5h 42 % · Woche 63 %`. Das ist passiv: Es wird nichts in Sitzungen getippt (FR-017 bleibt).
- **Grenze**: Der Wert ist so frisch wie die letzte Antwort irgendeiner Rolle (alle teilen das Konto). Innerhalb einer Woche steigt er nur; ein alter Wert ist eine Untergrenze. Ist `resets_at` vorbei, gilt er als unbekannt.
- **Verworfen**: `/usage` per tmux tippen (Clarification 2026-11-28), eigene Abfrage der API (nicht dokumentiert, Zugangsdaten).

## 4. Unterbrochene Aufgabe erkennen

- **Entscheidung**: Eine Rolle ist unterbrochen, wenn ihr letzter relevanter Verlaufseintrag (über alle Dateien der Rolle, auch `subagents/`) ein Limit-Eintrag ist oder der Watcher nach dem Wecken eine neue Limit-Meldung im Terminal sah, und danach keine Antwort mit `message.usage` eines echten Modells kam. Die Markierung entfällt mit dem Anstoß (`woke`) oder einer späteren Antwort; ein neues Limit setzt sie wieder.
- **Begründung**: Offene Inbox-Dateien zeigen nur, dass Arbeit wartet, nicht, ob eine Rolle mitten in etwas war; Rollen arbeiten auch ohne Auftrag direkt mit dem Nutzer. Der Verlauf ist die einzige Quelle, die beides sieht.
- **Anstoß**: `Das Limit ist zurückgesetzt. Bitte mach mit der unterbrochenen Aufgabe weiter und arbeite danach offene Aufträge in deiner Inbox (inbox/) nach Priorität ab.` (einstellbar, `CONTINUE_MESSAGE`).

## 5. Weck-Reihenfolge

- **Entscheidung**: (1) Rollen mit dringendem Auftrag, ältester zuerst; (2) unterbrochene und Rollen mit normalen Aufträgen gemeinsam nach Alter (Unterbrechung bzw. ältester Auftrag). Zwischen zwei Rollen `POCKET_QUOTA_WAKE_GAP` (60 s) nach der Limit-Prüfung (`LIMIT_CHECK_DELAY`, 45 s). Neue Pause → Abbruch. Im Sparbetrieb nur (1).
- **Fortsetzung übersteht Neustarts**: `state.json` hält `pause.resumed`; der Watcher startet die Reihe, wenn die Pause vorbei und noch nicht fortgesetzt ist.

## 6. Verbrauchsschätzung aus den Verläufen

- **Befund**: Jede Antwort steht mehrfach im Verlauf (ein Eintrag je Inhaltsblock) mit derselben `message.id` und `usage`. Felder: `input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, `timestamp` (ISO, UTC), `message.model`. Unteragenten haben eigene Dateien unter `<Sitzung>/subagents/`. Limit-Einträge haben `model: "<synthetic>"` und zählen nicht.
- **Entscheidung**: Je `message.id` einmal (letzter Eintrag gewinnt). Gewicht = Modellfaktor × (`input` + 1,25 × `cache_creation` + 0,1 × `cache_read` + 5 × `output`). Modellfaktor nach Namensteil: `opus` 1, `sonnet` 0,6, `haiku` 0,2, sonst 1. Beide einstellbar (`POCKET_QUOTA_WEIGHTS`, `POCKET_QUOTA_MODEL_FACTORS`). Angezeigt werden nur Anteile.
- **Annahme**: Die Abo-Quota bemisst sich ungefähr wie die API-Kosten; das ist nicht zugesagt. Deshalb „Schätzung“ überall, und echte Prozente nur aus der Statuszeile.

## 7. Zuordnung zu Aufträgen und Auftragsarten

- **Entscheidung**: Fenster je Auftragsdatei: `created` (Kopf) bis ctime der Datei in `done/` bzw. `parked/`, offen bis jetzt. Antworten der Rolle im Fenster gehören dem zuletzt begonnenen offenen Fenster. Art aus dem neuen Kopffeld `kind` (`inbox`, `web`, `nightly`, `remind`, `quota`), sonst `from: web` → `web`, sonst `inbox`; außerhalb aller Fenster `direkt` („ohne Auftrag“, z. B. Nutzer in der Sitzung).
- `pocket-inbox --kind` setzt das Feld; ohne Angabe `web`, wenn `--from web`, sonst `inbox`. `pocket-maintenance nightly` nutzt `nightly`, `pocket-remind` nutzt `remind`, Warnungen `quota`. Der Server braucht keine Änderung.
- **Grenze**: Parallele Aufträge derselben Rolle sind nicht trennbar; ctime ändert sich auch bei `chmod`. Ausgewiesen als Schätzung.
- **Verworfen**: Weck-Nachrichten im Verlauf suchen (Inhalte lesen), Auftrags-ID in Sitzungen tippen.

## 8. Warnung und Sparbetrieb

- **Entscheidung**: `tick` vergleicht den neuesten Wochen-Stand mit 80 % und 95 %. Je Stufe und Woche (Schlüssel `seven_day.resets_at`) höchstens ein Auftrag an den Concierge, `kind: quota`; 95 % als dringend. Inhalt: Stand, Reset der Woche in Ortszeit, die drei größten Rollen und Auftragsarten der letzten 7 Tage (Schätzung), Hinweis auf Sparbetrieb. Ohne Daten: keine Warnung, `status` sagt „Warnung mangels Daten nicht möglich“.

## 9. Quota-Karte

- **Entscheidung**: `{"v":1,"title":"Quota","kind":"status","key":"quota","topic":"quota", elements:[…]}` mit `kv` „Pause“ bzw. „Woche“/„5 Stunden“ (mit Quelle), je Rolle ein `bar` (Anteil der letzten 7 Tage, Beschriftung „<rolle> 42 %“), `text` „Am meisten: <rolle>, <art>“ und `text` „_Anteile geschätzt_“; höchstens 12 Elemente (Server-Grenze). Ohne Daten `text` „Verbrauch: nicht verfügbar“. Der Timer schickt sie mit `pocket-card -` (ohne Job, Job `concierge`) nur bei geändertem Inhalt (SHA-256 des JSON in `quota/card.sha256`). `kind: status` braucht keine Auswahl.

## 10. Quittung während einer Pause

- **Entscheidung**: Der Server schreibt in den Auftrag „(Job <id>, …)“. Der Watcher ruft bei neuen Dateien mit `from: web` während einer Pause `pocket-quota ack-paused <datei>`; das liest nur Kopf und die Job-ID (Muster `Job [A-Za-z0-9_-]+`), schickt `pocket-card --job <id> --text "Quota-Pause bis <Zeit>. Dein Auftrag ist abgelegt und wird danach bearbeitet."` und merkt sich die ID.

## 11. Nachtwartung

- **Entscheidung**: Bei Pause oder Sparbetrieb entfällt sie (Protokoll). Sonst Start mit Wochen-Stand. Budget 3 Prozentpunkte, ersatzweise 45 Minuten. Bei Überschreitung ein dringender Auftrag an den Concierge, die Nachtwartung abzuschließen. Das Wecken bleibt beim Watcher.

## 12. Konfiguration

`/etc/pocket-concierge/quota.env` (optional, gelesen von `pocket-watch.service`, `pocket-quota.service` und `pocket-quota`): `POCKET_QUOTA_SAFETY` (120 s), `LIMIT_BACKOFF` (3600 s), `POCKET_QUOTA_WARN` (80), `POCKET_QUOTA_SAVE` (95), `POCKET_QUOTA_WAKE_GAP` (60 s), `POCKET_QUOTA_NIGHTLY_BUDGET` (3), `POCKET_QUOTA_NIGHTLY_MAX_MINUTES` (45), `POCKET_QUOTA_CARD` (1), `POCKET_QUOTA_WEIGHTS`, `POCKET_QUOTA_MODEL_FACTORS`, `CONTINUE_MESSAGE`; im Setup `POCKET_CONCIERGE_QUOTA_STATUSLINE` (1).
