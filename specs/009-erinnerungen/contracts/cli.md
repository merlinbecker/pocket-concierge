# Contract: `pocket-remind`

Läuft als Pocket-Benutzer ohne sudo (als root ruft es sich per `runuser` als Pocket-Benutzer auf). Zeiten gelten in `POCKET_CONCIERGE_TZ`.

| Aufruf | Wirkung | Ausgabe |
| --- | --- | --- |
| `pocket-remind add [--repeat daily\|weekdays\|weekly] [--ref "<todo>"] <wann> <text…>` | legt eine Erinnerung an | `r3 Sa 29.11.2026 09:00 Werkstatt anrufen` |
| `pocket-remind list` | alle Erinnerungen, nach Termin | je Zeile Kennung, Termin, Zustand, Wiederholung, Text, Verweis |
| `pocket-remind move <id> <wann>` | neuer Termin (gilt auch als neuer regulärer Termin einer Wiederholung) | wie `add` |
| `pocket-remind delete <id>` | löscht, beendet Wiederholung | `r3 gelöscht` |
| `pocket-remind ack <id>` | übernommen: keine Rückfallkarte | `r3 übernommen` (bzw. Hinweis, wenn schon Rückfall) |
| `pocket-remind answer remind:<id>:<n>:<done\|1h\|tomorrow>` | Antwort vom Gerät (Server) | eine kurze Zeile für die Bestätigungskarte |
| `pocket-remind tick` | Timer: fällige zustellen, Rückfallkarten | Protokoll nur mit Kennungen und Zeiten |
| `pocket-remind summary` | Überblick ohne Texte (für `pocket-status`) | `Erinnerungen: 3 offen (1 zugestellt), nächste So 29.11.2026 09:00` |

`<wann>`: alles, was `date -d` versteht, z. B. `"tomorrow 09:00"`, `"+2 hours"`, `"2026-12-03 18:00"`, `"monday 07:00"`. Eine reine Uhrzeit (`08:00`) meint ihr nächstes Vorkommen. Bei `weekly` gilt der Wochentag des ersten Termins.

**Exit-Codes**: 0 ok; 1 Fehler (Sperre, Schreiben, `pocket-inbox`); 2 Aufruf oder Zeitangabe ungültig, Zeitpunkt in der Vergangenheit; 3 Erinnerung unbekannt oder Antwort nicht mehr aktuell.

**Umgebung**: `POCKET_CONCIERGE_ENV_FILE`, `POCKET_CONCIERGE_REMIND_ENV` (Standard `/etc/pocket-concierge/remind.env`), `POCKET_CONCIERGE_HOME`, `POCKET_REMIND_NOW` (nur Tests: Uhr).

## Auftrag an den Concierge (`tick`)

`pocket-inbox --to concierge --from concierge --priority dringend -` mit:

```text
Erinnerung fällig (pocket-remind, Zeiten in Europe/Berlin):

- r3 „Werkstatt anrufen“, geplant Sa 29.11.2026 09:00, Vorkommen 1 [verspätet] [täglich] [To-do: …]

Jetzt erinnern: Zusammenhang in todos.md nachsehen und diese Karte(n) schicken. …
pocket-card <<'KARTE'
[{…Rückfallkarte…}]
KARTE
…
```

## Rückfallkarte

```json
{"v":1,"title":"Erinnerung","kind":"question","key":"remind-r3","topic":"erinnerung",
 "elements":[{"t":"icon","tile":4},{"t":"text","s":"Werkstatt anrufen"},{"t":"kv","k":"Geplant","val":"Sa 29.11. 09:00"}],
 "choices":[{"label":"Erledigt","value":"remind:r3:1:done"},{"label":"In 1 Stunde","value":"remind:r3:1:1h"},
            {"label":"Morgen","value":"remind:r3:1:tomorrow"}]}
```

Bei Verspätung zusätzlich `{"t":"text","s":"_verspätet_"}`.
