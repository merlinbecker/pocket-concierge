# Data Model: Erinnerungen

## Erinnerung (`~/.local/state/pocket-concierge/reminders/<id>.json`)

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | Text | `r<Zahl>`, fortlaufend aus `.seq` |
| `text` | Text | kurzer Text, Zeilenumbrüche zu Leerzeichen, max. 500 Zeichen |
| `ref` | Text | optionaler Verweis auf den Eintrag in `todos.md`, max. 120 Zeichen |
| `repeat` | Text | `none`, `daily`, `weekdays`, `weekly` |
| `hm` | Text | geplante Ortszeit HH:MM (für „Morgen“ und Wiederholungen) |
| `dow` | Zahl | Wochentag 1–7 (Mo–So) bei `weekly` |
| `anchor` | Epoch | regulärer Termin des aktuellen Vorkommens |
| `due` | Epoch | nächster Auslösezeitpunkt (nach „In 1 Stunde“ ≠ `anchor`) |
| `state` | Text | siehe unten |
| `n` | Zahl | Vorkommen, +1 bei jeder Zustellung |
| `fired` | Epoch | Zeitpunkt der letzten Zustellung (Auftrag in der Inbox) |
| `late` | bool | letzte Zustellung mehr als 120 s nach `due` |
| `next` | Epoch | nur Wiederholung: nächstes reguläres Vorkommen nach der Zustellung |
| `created` | Epoch | Anlage |

Daneben: `.seq` (letzte vergebene Zahl), `.lock` (Sperre). Dateien gehören dem Pocket-Benutzer.

## Zustände

```text
scheduled ──tick (due ≤ jetzt, Auftrag geschrieben)──▶ due
due ──Karte mit key remind-<id> / pocket-remind ack──▶ acked
due ──Pause oder Frist abgelaufen, Karte angenommen──▶ fallback
due|acked|fallback ──answer done──▶ gelöscht (einmalig) | scheduled mit due=anchor=next (Wiederholung)
due|acked|fallback ──answer 1h / tomorrow──▶ scheduled (due neu, anchor bleibt)
due|acked|fallback ──Wiederholung: next ≤ jetzt──▶ scheduled (due=anchor=next) ──▶ sofort due
jeder Zustand ──move──▶ scheduled (due=anchor=neu, hm/dow neu)
jeder Zustand ──delete──▶ gelöscht
```

„Offen“ für `pocket-status` sind alle vorhandenen Dateien; „zugestellt“ sind `due`, `acked`, `fallback`.

## Kartenschlüssel und Werte

- Kartenschlüssel: `remind-<id>` (gleich für Karte des Concierge, Rückfallkarte und Bestätigung).
- Werte der Vorlagen: `remind:<id>:<n>:done` („Erledigt“), `remind:<id>:<n>:1h` („In 1 Stunde“), `remind:<id>:<n>:tomorrow` („Morgen“). Prüfung im Server: `^remind:(r[0-9]{1,9}):([0-9]{1,9}):(done|1h|tomorrow)$`.

## Konfiguration (`/etc/pocket-concierge/remind.env`, optional)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `POCKET_CONCIERGE_TZ` | `Europe/Berlin` | Ortszeit für Ein- und Ausgabe (auch in `pocket-concierge.env` möglich) |
| `POCKET_CONCIERGE_REMIND_GRACE` | `10` | Minuten bis zur Rückfallkarte ohne Übernahme |
| `POCKET_CONCIERGE_REMIND_TICK` | `60` | Takt des Timers in Sekunden (15, 20, 30, 60) |

Server: `PDC_REMIND_CMD` (Standard `pocket-remind`).
