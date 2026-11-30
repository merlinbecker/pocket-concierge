# Vertrag: `pocket-queue` und `pocket-ausgang`

Beide sprechen HTTP mit `PQE_ROLE_SOCKET` (Standard `/run/pocket-eingang/rolle.sock`); die Identität kommt aus dem Socket. Exit-Codes: 0 ok, 1 Fehler, 2 falscher Aufruf, 3 nicht gefunden, 4 Konflikt (Übergang nicht erlaubt), 69 Dienst nicht erreichbar, 75 Quota-Pause (nichts gezogen), 77 keine Berechtigung. `--json` gibt die Antwort des Dienstes unverändert aus.

## `pocket-queue` (Concierge, Admin, Nutzer am Terminal)

| Befehl | Wirkung |
| --- | --- |
| `status [--json]` | Anzahl je Zustand und Thema, offener Batch, Quota-Modus, Triage-Rückstand |
| `list [--zustand Z] [--thema T] [--alle] [--json]` | wartende Einträge in Reihenfolge (Standard: alles außer `done`) |
| `show <id> [--json]` | Eintrag mit Text, Triage, Verlauf |
| `next [--max N] [--thema T]` | Vorschau des nächsten Batches, ohne zu ziehen |
| `claim [--max N] [--thema T] [--json]` | Batch ziehen (`in_progress`); Pause → 75; Sparbetrieb nur dringende |
| `done <id>… [--notiz TEXT]` | erledigt |
| `park <id>… --grund rueckfrage\|bestaetigung\|quota\|spaeter [--notiz]` | parken |
| `requeue <id>…` | wieder einreihen |
| `error <id> --grund TEXT` | fehlgeschlagen |
| `prio <id> dringend\|normal` | priorisieren |
| `reorder <id> (--vor <id> \| --nach <id> \| --platz N) [--thema T]` | umordnen, auch in ein anderes Thema |
| `thema <name> --platz N` / `thema <name> --titel T` | Themen ordnen bzw. umbenennen (Titel) |
| `merge <ziel> <id>…` | zusammenlegen |
| `add [--thema T] [--dringend] "Text" \| -` | Wunsch aus dem Chat einreihen (Herkunft `chat`, mit Triage) |
| `note <id> "Text"` | Notiz |

## `pocket-ausgang` (alle Rollen schreiben, Concierge und Nutzer steuern)

| Befehl | Wer | Wirkung |
| --- | --- | --- |
| `add --art meldung\|frage [--thema T] [--bezug ID] [--rolle R] "Text" \| -` | jede Rolle (`--rolle` nur Concierge, Admin, Nutzer) | ablegen; gibt die ID aus |
| `kurz` | alle | eine Zeile, z. B. „Ausgang: 2 Meldungen (bauen, wissen), 1 offene Frage“; leer, wenn nichts offen |
| `list [--status S] [--json]` | alle | Einträge (Standard: nicht `entschieden`) |
| `show <id>` | alle | ein Eintrag |
| `status <id> offen\|besprochen\|entschieden [--notiz]` | Concierge, Admin, Nutzer | Status setzen |
| `import <datei> [--ausfuehren] [--rolle R]` | Concierge, Admin, Nutzer | Meldungsdatei übernehmen, Probelauf als Standard |

### Importformat (Markdown, tolerant)

Jeder Listenpunkt (`- `, `* `, `1. `) oder Abschnitt unter `##`/`###` ist ein Eintrag. Erkannt werden: Datum `JJJJ-MM-TT` (sonst Importzeit), Rolle als `rolle:` bzw. `[rolle]` bzw. erstes Wort vor `:` aus den Rollen der Instanz (sonst `--rolle`, sonst `concierge`), Frage bei `Frage`/`?` am Ende, Status `[x]` → `besprochen`, „entschieden“ im Text → `entschieden`. Gleicher Text (Hash) wird nicht doppelt übernommen.

## `pocket-eingang-mode` (nur root)

| Befehl | Wirkung |
| --- | --- |
| `status` | Modus (`inbox`/`queue`), Dienst aktiv?, Probe |
| `queue` | Probe (`/v1/status` als Admin), schreibt `/etc/pocket-concierge/eingang-mode.env` (`PDC_EINGANG_MODE=queue`), startet pocket-server neu |
| `inbox` | Rückweg: Datei auf `inbox`, pocket-server neu; Einträge der Queue bleiben |
