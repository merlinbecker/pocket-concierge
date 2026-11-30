# Datenmodell: Eingangs-Queue mit Triage und Ausgang

SQLite (WAL) `PQE_DATA/eingang.db`, Standard `~/.local/share/pocket-concierge/eingang/`. Zeiten als Unix-Sekunden (REAL).

## Tabellen

| Tabelle | Spalten | Hinweis |
| --- | --- | --- |
| `meta` | `k`, `v` | `version`, `notified` (Stand der letzten Benachrichtigung), `last_purge` |
| `themen` | `name` (PK, Slug), `titel`, `pos` REAL, `erstellt` | „allgemein“ und „erinnerungen“ immer vorhanden |
| `eintraege` | `id` (PK), `seq` (eindeutig, steigend), `art`, `quelle`, `geraet`, `erstellt`, `text`, `audio`, `meta` (JSON: Kartenbezug, Aktion), `zustand`, `park_grund`, `versuche`, `thema`, `projekt`, `typ`, `dringend` INTEGER, `ziel_rolle`, `kurz`, `einordnung` (`triage`, `rueckfall`, `regel`, `manuell`), `pos` REAL, `batch`, `zusammengelegt_in`, `warnung`, `notiz`, `inhalt_hash`, `geaendert`, `seit` (Zeit des letzten Zustandswechsels) | Index auf (`zustand`, `thema`, `pos`) |
| `verlauf` | `id`, `eintrag`, `ts`, `von`, `nach`, `grund`, `akteur` | unveränderlich |
| `batches` | `id`, `erstellt`, `akteur`, `eintraege` (JSON) | |
| `ausgang` | `id` (PK), `rolle`, `art` (`meldung`, `frage`), `thema`, `text`, `bezug`, `status` (`offen`, `besprochen`, `entschieden`), `notiz`, `erstellt`, `geaendert`, `hash` (eindeutig, für den Import) | |

**Arten eines Eintrags**: `text`, `sprache`, `interaktion`, `nachtrag`, `chat`.
**Quelle**: Identität am Socket (`dienst:pocket-server`, `rolle:concierge`, `admin`, `nutzer:<uid>`) bzw. `web:<zone>` für Eingriffe aus der UI (nur im Verlauf).

## Zustände und Übergänge

```text
received    → transcribed | triaged | error
transcribed → triaged | error
triaged     → queued
queued      → in_progress | parked | done (erledigt ohne Batch, zusammengelegt)
in_progress → done | parked | error | queued (requeue, Zeitgrenze)
parked      → queued | done | error
error       → queued | done
done        → (keiner)
```

- Text, Chat: `received → triaged → queued` (Triage), Interaktion und Nachtrag: `received → triaged (regel) → queued`.
- Sprache: `received` (Aufnahme da) → `transcribed` (pocket-server meldet) → `triaged → queued`.
- Park-Gründe: `rueckfrage`, `bestaetigung`, `quota`, `spaeter`.
- `requeue` aus `parked`/`error`/`in_progress` behält Thema und Position.
- Zusammenlegen: Ziel und Quellen in `received`, `transcribed`, `triaged`, `queued`, `parked`; Quellen → `done`, Grund „zusammengelegt in <ziel>“.

## Ordnung

Reihenfolge der wartenden Einträge: `themen.pos`, dann `eintraege.pos`, dann `seq`. Neuer Eintrag bekommt `pos = max(pos im Thema) + 1`. „Platz“ = 1-basierte Stelle unter den Einträgen in `queued` (bzw. `triaged`) desselben Themas. `claim` nimmt erst alle dringenden (in obiger Reihenfolge), sonst das erste Thema mit wartenden Einträgen.

## Ausgang-Status

`offen → besprochen → entschieden`, jeder Wechsel auch zurück (Korrektur); Notiz optional.

## Aufbewahrung

Täglich: `done` und `error` mit `seit` älter als `PQE_AUFBEWAHRUNG_TAGE` (90) samt Verlauf löschen, Aufnahme-Ordner unter `PQE_AUDIO_ROOT/<id>/` löschen (nur, wenn der Pfad darunter liegt); Ausgang mit Status `besprochen`/`entschieden` und `geaendert` älter als die Frist löschen; leere Batches löschen.

## Triage-Verbrauch

JSON-Zeilen in `PQE_USAGE_FILE` (Standard `~/.local/state/pocket-concierge/eingang-triage.jsonl`): `{"ts", "model", "usage": {input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens}, "cost_usd"}`. Keine Inhalte. `pocket-quota` liest sie als Rolle `triage`, Auftragsart `eingang`.
