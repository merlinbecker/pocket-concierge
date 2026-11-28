# Research: Erinnerungen

Entscheidungen und Annahmen der Bau-Rolle zu den Punkten, die die Spec dem Plan überlässt.

## 1. Wo liegt der Zustand?

- **Entscheidung**: Eine JSON-Datei je Erinnerung unter `~/.local/state/pocket-concierge/reminders/<id>.json`, geschrieben über eine temporäre Datei und `mv`. Alle Änderungen laufen unter einer Sperre (`flock` auf `reminders/.lock`). Kennungen sind kurz und fortlaufend (`r1`, `r2`, …, Zähler in `.seq`), damit der Concierge sie leicht nennen kann.
- **Begründung**: Übersteht Neustarts, ist ohne laufenden Server nutzbar, und `jq` ist schon Teil der Host-Pakete. Eine Datei je Erinnerung hält Schreibvorgänge klein.
- **Verworfen**: SQLite im Server (Timer und Concierge bräuchten den Server), eine gemeinsame Datei (größere Schreibvorgänge, schlechter lesbar).

## 2. Zeitzone und Sommerzeit

- **Entscheidung**: Jede Umrechnung läuft mit `TZ=$POCKET_CONCIERGE_TZ date …` (Standard `Europe/Berlin`). Gespeichert werden Epoch-Sekunden plus die geplante Ortszeit `hm` (HH:MM) und bei wöchentlicher Wiederholung der Wochentag. Das nächste Vorkommen entsteht aus Datum (Kalendertag + 1) und `hm`, nicht aus „+24 Stunden“, deshalb bleibt 08:00 auch am Tag der Umstellung 08:00. Eine ungültige Zeitzone (keine Datei unter `/usr/share/zoneinfo`) meldet der Befehl auf stderr und nimmt den Standard.
- **Sommerzeit-Lücke** (Annahme): GNU `date` lehnt z. B. „02:30“ am Umstellungstag ab. Dann gilt die Uhrzeit um die Länge der Lücke später (02:30 → 03:30), wie bei Pythons `zoneinfo` und den meisten Kalendern. Das ist eine gültige Ortszeit kurz nach der Lücke; die Spec („nächste gültige Ortszeit“) wird so ausgelegt.

## 3. Wie erkennt der Server Antworten auf Erinnerungskarten?

- **Entscheidung**: Die drei Vorlagen tragen den Wert `remind:<id>:<n>:<aktion>` mit `aktion` ∈ `done`, `1h`, `tomorrow` und dem Vorkommen `n` (zählt jede Zustellung). Der Server prüft den Wert streng per regulärem Ausdruck und ruft `pocket-remind answer <wert>` ohne Shell auf (`PDC_REMIND_CMD`, Standard `pocket-remind`, im Threadpool, Zeitlimit 10 s). Passt `n` nicht oder ist die Erinnerung nicht (mehr) zugestellt, bleibt alles unverändert (Exit 3), und der Nutzer sieht „Erinnerung gibt es nicht mehr“.
- **Begründung**: Wirkt ohne Modell und ohne neuen Endpunkt; doppelte Antworten fängt schon die Interaktions-ID ab, alte Karten fängt `n` ab. Der Kartenschlüssel `remind-<id>` ersetzt die Karte auf dem Gerät durch eine kurze Bestätigung.
- Die Interaktion geht anschließend wie jede andere an den Concierge, mit dem Zusatz, dass der Server sie schon ausgeführt hat. Im Modus `concierge` entfällt die Statuskarte „An Concierge übergeben“, und der Job gilt nach der Übergabe als erledigt (keine Antwort nötig). In `echo`- und `claude`-Modus wird die Interaktion nicht an einen Agenten gegeben.

## 4. Wann gilt eine Erinnerung als übernommen?

- **Entscheidung**: Wenn der Concierge eine Karte mit Schlüssel `remind-<id>` über `pocket-card` schickt; der Server ruft dann `pocket-remind ack <id>`. Alternativ ruft der Concierge `pocket-remind ack <id>` selbst. Die Rückfallkarte schickt der Timer mit `pocket-card --job remind-<id>`; für diese Jobs quittiert der Server nicht (sonst würde der Timer, der die Sperre hält, auf sich selbst warten).
- **Begründung**: Der übliche Weg (Karte schicken) reicht, der Concierge muss nichts extra tun.

## 5. Auftrag an den Concierge

- **Entscheidung**: Ein Auftrag je Timer-Lauf für alle in diesem Lauf fälligen Erinnerungen, `--priority dringend`, `--from concierge` (wie die Nachtwartung, kein Antwortweg ins Leere). Inhalt: Kennung, Text, geplante Ortszeit, „verspätet“, Wiederholung, Verweis, und die fertige Karte zum Abschicken (`pocket-card <<'KARTE' … KARTE`, bis fünf Karten je Aufruf). Der Concierge darf Text und weitere Vorlagen ergänzen, lässt aber `key` und die drei Werte unverändert.
- **Verspätet**: wenn der Lauf mehr als 120 s nach dem geplanten Zeitpunkt stattfindet (z. B. nach einem Ausfall).
- **Zustand erst nach dem Auftrag**: Scheitert `pocket-inbox`, bleibt die Erinnerung geplant und wird im nächsten Lauf erneut versucht. Stirbt der Lauf zwischen Auftrag und Zustand, entsteht im nächsten Lauf ein zweiter Auftrag; der Concierge erkennt ihn an Kennung und Vorkommen (Spec: lieber einmal zu viel).

## 6. Rückfallkarte

- **Entscheidung**: Für Erinnerungen im Zustand `due`, wenn die Quota-Pause aktiv ist (`paused-until` in der Zukunft) oder seit der Zustellung `POCKET_CONCIERGE_REMIND_GRACE` Minuten (Standard 10) vergangen sind. Höchstens fünf je Lauf (Spec 006), der Rest im nächsten. Bei Erfolg Zustand `fallback`, bei Fehler (Server nicht erreichbar) nächster Versuch im nächsten Lauf. Karte: Titel „Erinnerung“, `kind: question`, `key: remind-<id>`, `topic: erinnerung`, Uhr-Icon, Text, `kv` „Geplant“, ggf. „verspätet“, die drei Vorlagen.
- Die Ausgaben von `pocket-inbox` und `pocket-card` landen nicht im Journal; protokolliert werden nur Kennung, Zeitpunkte und Ergebnis.

## 7. Wiederholungen

- **Entscheidung**: Umgesetzt (US 4), weil es bei drei Regeln bleibt: `daily`, `weekdays`, `weekly` (Wochentag des ersten Termins). Nach der Zustellung wird das nächste Vorkommen `next` berechnet (erstes Vorkommen nach dem späteren von geplantem Termin und jetzt). Bleibt eine Erinnerung unbeantwortet, beginnt beim Erreichen von `next` das nächste Vorkommen. „Erledigt“ plant sofort `next`, „In 1 Stunde“ und „Morgen“ verschieben nur das aktuelle Vorkommen; Löschen beendet die Reihe. Monatlich, Ausnahmen und Enddatum: späterer Schritt.

## 8. Takt, Frist, Zeitzone

- **Entscheidung**: Optionale Datei `/etc/pocket-concierge/remind.env` mit `POCKET_CONCIERGE_TZ`, `POCKET_CONCIERGE_REMIND_GRACE` (Minuten) und `POCKET_CONCIERGE_REMIND_TICK` (Sekunden: 15, 20, 30 oder 60; Standard 60). `setup-host.sh` liest sie ohne Pipe und setzt den Takt als `OnCalendar` ein; ungültige Werte → Warnung und Standard. `pocket-remind` liest dieselben Dateien selbst, damit der Concierge in seiner Sitzung dieselbe Zeitzone nutzt. `POCKET_CONCIERGE_TZ` darf auch in `pocket-concierge.env` stehen.
- Der Timer hat `AccuracySec=1s`; nach einem Reboot startet er mit dem System und holt alle inzwischen fälligen Erinnerungen im ersten Lauf nach (FR-014).

## 9. Sparbetrieb und Quota-Pause

- **Annahme**: Den Sparbetrieb aus Spec 003 gibt es im Watcher noch nicht. Erinnerungs-Aufträge tragen `priority: dringend`, damit sie nach Spec 003 vorrangig geweckt werden. Während einer Quota-Pause weckt der Watcher den Concierge nicht; deshalb geht die Rückfallkarte sofort.

## 10. Wer darf was?

- `pocket-remind` läuft als Pocket-Benutzer (Concierge, Timer, Server). Ruft root es auf, führt es sich per `runuser` als Pocket-Benutzer aus, damit die Dateien dem Benutzer gehören.
- `pocket-status` zeigt nur Anzahl, Zahl der zugestellten unbeantworteten und den nächsten Zeitpunkt (`pocket-remind summary`), keine Texte.

## 11. Testbarkeit

- Uhr über `POCKET_REMIND_NOW` (Epoch), Zustandsordner über `POCKET_CONCIERGE_HOME`, Pausendatei im selben Ordner, Attrappen für `pocket-inbox` und `pocket-card` per `PATH`. Relative Zeitangaben („+2 hours“) bezieht `date` immer auf die echte Uhr; die Tests nutzen dafür absolute Zeiten in der Zukunft.

## 12. Grenzen und Abweichungen

- Scheitert `pocket-inbox` dauerhaft (z. B. Inbox des Concierge fehlt), bleibt die Erinnerung geplant, und es gibt auch keine Rückfallkarte; der Timer protokolliert das jede Minute (arc42 Kapitel 11). Bewusst so, damit „zugestellt“ nur nach geschriebenem Auftrag gilt.
- Eine zugestellte, nie beantwortete einmalige Erinnerung bleibt offen, bis der Concierge sie in der Nachtwartung löscht; `pocket-status` zählt sie als „zugestellt“.
- Die Bestätigungskarte zeigt nur das Ergebnis („Neu um …“), nicht den Text der Erinnerung; der Server kennt die Texte nicht.
