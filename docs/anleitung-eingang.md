# Anleitung: Eingangs-Queue mit Triage und Ausgang

> [Spec 024](../specs/024-eingangs-queue-triage/spec.md). Dienst `pocket-eingang`, Code in `eingang/`, Host-Teil `host/lib/eingang.sh`.

Die Eingangs-Queue steht vor dem Concierge. Jede Eingabe vom Gerät (Text, Sprache, Abhaken, Auswahl) wird sofort gespeichert und quittiert, eine kleine Triage ordnet sie ein und sagt dir, wo sie liegt. Der Concierge holt sich die Arbeit in Themen-Batches, nur wenn Quota da ist. Daneben sammelt der **Ausgang** alles, was die Rollen dir melden oder fragen wollen.

## 1. Was nach `sudo pocket-update` läuft

| Teil | Zustand |
| --- | --- |
| Dienst `pocket-eingang.service` | an (`POCKET_CONCIERGE_EINGANG=0` in `pocket-concierge.env` schaltet ab) |
| Seite `/eingang/` | hinter dem Login, Zone `public` (im Tailnet und von außen nach GitHub-Anmeldung) |
| `pocket-queue`, `pocket-ausgang`, `pocket-eingang-mode` | in `/usr/local/bin` |
| Weg der Geräte-Eingänge | **unverändert** (`inbox`): Text und Sprache gehen wie bisher als Job an den Concierge |
| `pocket-quota stats` | zeigt eine Zeile `triage`, sobald die Triage etwas kostet |

Am Alltag ändert sich nichts, solange du nicht umleitest. Der Ausgang ist sofort nutzbar.

## 2. Umleiten und zurück

```bash
sudo pocket-eingang-mode status   # Modus, Dienst, Probe
sudo pocket-eingang-mode queue    # umleiten (nur mit grüner Probe), startet pocket-server neu
sudo pocket-eingang-mode inbox    # Rückweg, startet pocket-server neu
```

- **Vorher:** `pocket-status` zeigt „Eingangs-Queue: Dienst active“. Einmal testen, ohne umzuleiten: `pocket-queue add "Test der Queue"` (als Nutzer am Terminal), nach ein paar Sekunden `pocket-queue list` und `/eingang/` ansehen; danach `pocket-queue done <id>`.
- **Umleiten** schreibt `/etc/pocket-concierge/eingang-mode.env` (`PDC_EINGANG_MODE=queue`). Danach bekommt das Gerät, von dem die Eingabe kam, sofort die Karte „Abgelegt“, kurz darauf „Thema X, Platz n“ (siehe Abschnitt 3a).
- **Rückfall:** Ist die Queue im Modus `queue` nicht erreichbar, nimmt pocket-server von selbst den heutigen Weg (Warnung im Journal). Es geht nichts verloren.
- **Rückweg:** Neue Eingaben gehen wieder als Job an den Concierge. Was schon in der Queue liegt, bleibt dort, bis der Concierge es abarbeitet (`pocket-queue list`).
- `pocket-update` stellt den Schalter nie um.

Komplette Prüfung nach dem Umschalten: [Prüfliste Durchstich über die Web-Ansicht](pruefliste-durchstich.md).

**Transkription gescheitert** (z. B. Mistral ohne Guthaben, HTTP 402): Der Eintrag steht auf „Fehler“, das Audio bleibt. Nach der Ursache (Guthaben, Key, Freigabe) auf `/eingang/` „wieder einreihen“ bzw. `pocket-queue requeue <id>`: pocket-server transkribiert ihn innerhalb von 2 Minuten erneut.

## 3. Die Seite `/eingang/`

- **Eingang:** Einträge nach Thema, mit Platz, Zustand (abgelegt → transkribiert → eingeordnet → wartet → in Arbeit → erledigt, geparkt oder Fehler), Gerät, Zeit, Text bzw. Transkript und Einordnung der Triage. Umordnen per Ziehen (auch in ein anderes Thema) oder mit ↑ ↓; Themen mit den Pfeilen im Kopf. Knöpfe: dringend, parken, einreihen, erledigt, zusammenlegen (andere Einträge anhaken, dann beim Ziel „zusammenlegen“), Verlauf.
- **Quota:** Modus (normal, Sparbetrieb, Pause bis …), Woche und 5 Stunden laut Statuszeile, Aufrufe und Token der Triage in 24 Stunden.
- **Ausgang:** Meldungen und Fragen der Rollen mit Rolle, Datum und Status; offene zuerst. „besprochen“, „entschieden“ (mit Notiz) und „wieder offen“.
- **Von außen** gilt dasselbe wie im Tailnet (GitHub-Login, Seitenrecht `eingang`, gleiche Herkunft, eigenes CSRF-Cookie). `PQE_UI_PUBLIC_WRITE=0` in `/etc/pocket-concierge/eingang.env` macht die Seite von außen nur lesbar.

## 3a. Quittung am Gerät ([Spec 025](../specs/025-quittung-am-geraet/spec.md))

- **Nur am Herkunftsgerät:** Meldet sich das Gerät mit eigenem Schlüssel (`pkd_…`) bzw. der Browser mit Gerätecookie an (Kartenverteiler, Seite `/karten/`), geht die Quittung (Typ `eingang`) nur an dieses Gerät, und `/eingang/` zeigt seinen Namen. Mit dem alten gemeinsamen Token oder einem Browser ohne Gerätecookie ist das Gerät unbekannt: die Quittung geht wie bisher an alle Geräte, bei denen `eingang` an ist, als Gerät steht „geraet“ bzw. „web“.
- **Knöpfe:** Wartet der Eintrag, zeigt die Quittung „Okay“, „Dringend“ (bzw. „Normal“) und „Zurückziehen“; geparkt oder mit Fehler „Okay“, „Einreihen“ und „Zurückziehen“; in Arbeit oder erledigt keine. „Okay“ steht vorn und hat den Fokus: Es schließt nur das Fenster, der Eintrag bleibt in der Queue (Spec 052). Parken geht nur noch auf `/eingang/`. Die anderen Knöpfe ändern den Eintrag direkt in der Queue, ohne Auftrag an den Concierge, und die Karte zeigt den neuen Stand. Im Verlauf steht `geraet:<name>`. „Zurückziehen“ heißt: erledigt, mit der Notiz „zurückgezogen am Gerät“.
- **Veraltete Knöpfe:** Hat der Concierge den Eintrag inzwischen gezogen, ändert ein Druck nichts; die Karte zeigt „In Arbeit“.
- **Rückfall:** Ist die Queue nicht erreichbar, geht der Knopf wie jede Auswahl an den Concierge.

## 4. Für den Concierge und die Rollen

```bash
pocket-queue status | next | claim | done <id> | park <id> --grund rueckfrage | requeue <id>
pocket-queue reorder <id> --vor <id> | prio <id> dringend | merge <ziel> <id>… | add "Wunsch aus dem Chat"
pocket-ausgang add --art meldung|frage [--thema T] "Text"
pocket-ausgang kurz | list | status <id> besprochen|entschieden [--notiz "…"]
pocket-ausgang import <datei> [--ausfuehren]
```

Einzelheiten: [contracts/cli.md](../specs/024-eingangs-queue-triage/contracts/cli.md). Exit 75 bei `claim` heißt „Quota-Pause, nichts gezogen“. Der Concierge wird per `pocket-inbox` benachrichtigt (nach 60 s Sammelzeit, dringend sofort, nie bei Pause). Die Vorlage der Concierge-Rolle (`host/templates/concierge/CLAUDE.md`) beschreibt den Ablauf; bestehende `CLAUDE.md`-Dateien ändert das Update nicht, den Abschnitt „Eingangs-Queue und Ausgang“ übernimmst du bei Bedarf von Hand.

**Bisherige Meldungsdatei umziehen:** `pocket-ausgang import <datei>` zeigt im Probelauf, was erkannt wird (Listenpunkte bzw. Abschnitte; Datum, Rolle, Frage, `[x]` = besprochen); mit `--ausfuehren` übernehmen. Ein zweiter Lauf legt nichts doppelt an.

## 5. Einstellungen (`/etc/pocket-concierge/eingang.env`, optional)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `PQE_TRIAGE` | `an` | `aus`: Einordnung nur nach Regeln, ohne Modell |
| `PQE_TRIAGE_MODEL` | `claude-haiku-5-5` | Modell der Triage |
| `PQE_TRIAGE_MODI` | `normal,save` | Quota-Modi, in denen die Triage läuft (nie bei Pause) |
| `PQE_TRIAGE_CMD` | – | eigener Befehl statt `claude -p …` (Prompt und Schema dann selbst) |
| `PQE_PROJEKTE` | – | bekannte Projekte als Hinweis für die Triage |
| `PQE_BATCH_MAX` | 10 | Einträge je Batch |
| `PQE_SAMMEL_S`, `PQE_SAMMEL_MAX_S` | 60, 300 | Sammelfenster für die Benachrichtigung |
| `PQE_MAX_BEARBEITUNG_S`, `PQE_MAX_VERSUCHE` | 14400, 3 | Zeitgrenze in Arbeit, danach wieder einreihen bzw. Fehler |
| `PQE_AUFBEWAHRUNG_TAGE` | 90 | Erledigtes, Fehler, Aufnahmen und abgeschlossener Ausgang werden danach gelöscht |
| `PQE_UI_PUBLIC_WRITE` | 1 | 0 = von außen nur lesen |

Nach Änderungen: `sudo systemctl restart pocket-eingang`.

## 6. Datenschutz und Sicherheit

- Eingaben, Transkripte und der Ausgang liegen nur auf dem Server (`~/.local/share/pocket-concierge/eingang/eingang.db`), nie im Repo.
- Token-Muster (GitHub, Bearer, private Schlüssel, API-Schlüssel, Geräteschlüssel, Tailscale) werden vor dem Speichern ersetzt (`[maskiert: github]`); die Quittung warnt. Geheimnisse gehören in den Rechte-Broker.
- Die Triage läuft ohne Werkzeuge und ohne gespeicherte Sitzung; ihr Ergebnis wird geprüft. Eine Anweisung im Text kann höchstens die Einordnung verfälschen.
- Steuern dürfen nur Concierge, Admin und du am Terminal; andere Rollen schreiben nur in den Ausgang.

## 7. Fehlersuche

| Zeichen | Ursache | Abhilfe |
| --- | --- | --- |
| Einträge bleiben „abgelegt“ | Quota-Pause oder `claude` nicht angemeldet | `pocket-quota status`; `journalctl -u pocket-eingang`; sonst `PQE_TRIAGE=aus` |
| Viele „Rückfall-Einordnung“ im Verlauf | Triage-Ausgabe unbrauchbar (Optionen von `claude` geändert) | Journal prüfen, ggf. `PQE_TRIAGE_CMD` setzen |
| Keine Karte „Thema X“ | `pocket-card` scheitert (Karten-Token) | `pocket-card --check`; Journal |
| Concierge wird nicht benachrichtigt | Batch offen oder Pause | `pocket-queue status`; offenen Batch abschließen |
| Sprache bleibt „abgelegt“ | Spracherkennung scheitert | Journal von pocket-server; nach drei Versuchen „Fehler“, Aufnahme bleibt 90 Tage |
