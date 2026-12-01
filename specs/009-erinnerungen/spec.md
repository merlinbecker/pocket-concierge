# Feature Specification: Erinnerungen

> **Status:** umgesetzt · Stand 2026-12-01  
> Erinnerungen, die der Nutzer stellt, gelten. Einen eigenen Wecker für den Concierge gibt es nicht (Spec 038 verworfen, PR #18 geschlossen): Er wird nie von selbst tätig.

**Feature Branch**: `main` (kleines Vorhaben, kein eigener Branch, wie Spec 001)

**Created**: 2026-11-28

**Status**: Umgesetzt (2026-11-28); im Betrieb zu prüfen: Pünktlichkeit, Rückfallkarte bei Quota-Pause, Antworten in der Web-UI

**Input**: Entscheidung des Nutzers: „To-dos sind erst mal nur im Gedächtnis des Concierge, ich brauche keine großen Funktionen. Er soll sich nur merken, was ich vorhabe, und mich ggf. rechtzeitig erinnern.“ Es gibt also keine To-do-App und keinen externen To-do-Dienst. Der Concierge führt `todos.md` in seinem privaten Gedächtnis-Repo. Neu ist nur der Auslöser zum Erinnern: Der Concierge kann nicht von selbst aufwachen, daher braucht es einen kleinen Mechanismus außerhalb des Modells (Scheduler, `docs/vision.md`: „Kein Polling durch das Modell“).

## Überblick

Eine Erinnerung ist ein Zeitpunkt plus ein kurzer Text. Der Concierge legt sie per Befehl an, wenn der Nutzer ein Vorhaben mit Termin nennt („Erinnere mich morgen um 9, die Werkstatt anzurufen“). Der Inhalt des Vorhabens bleibt in `todos.md`; die Erinnerung ist nur der Wecker dazu. Ein Zeitgeber auf dem Server prüft regelmäßig, ob etwas fällig ist, und legt fällige Erinnerungen in die Inbox des Concierge. Der Watcher weckt ihn, und er erinnert den Nutzer mit einer Karte samt Antwort-Vorlagen („Erledigt“, „In 1 Stunde“, „Morgen“). Kann der Concierge nicht (Quota-Pause) oder reagiert er nicht rechtzeitig, schickt der Server selbst eine einfache Erinnerungskarte, ganz ohne Modell.

## Clarifications

### Session 2026-11-28

- Eigene To-do-Funktionen oder externer To-do-Dienst? → Nein. To-dos stehen nur im Gedächtnis des Concierge (`todos.md`); neu ist allein der Auslöser zum Erinnern (FR-001, FR-019). Gleiche Linie wie Spec 005 (To-dos laufen nicht über den Broker) und Spec 006.
- Erinnerung auch ohne Modell zustellen? → Ja, als Rückfall: bei aktiver Quota-Pause sofort, sonst wenn der Concierge die Erinnerung nach einer einstellbaren Frist nicht übernommen hat (FR-009 bis FR-011). Vorgabe der koordinierenden Bau-Rolle, als Annahme festgehalten.
- Wiederholungen? → Nur einfache Regeln (täglich, werktags, wöchentlich) als eigene, nachrangige User Story (US 4, FR-016). Alles Weitere (monatlich, Ausnahmen, Enddatum) ist ein späterer Schritt.
- Zeitzone? → Der Server läuft in UTC, der Nutzer denkt in Ortszeit. Eingaben und Anzeigen gelten in einer einstellbaren Zeitzone, Standard `Europe/Berlin` (FR-004).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Concierge merkt sich ein Vorhaben mit Termin (Priority: P1)

Der Nutzer sagt „Erinnere mich morgen um 9, die Werkstatt anzurufen“. Der Concierge trägt das Vorhaben in `todos.md` ein und legt mit einem einzigen Befehl eine Erinnerung für morgen 09:00 Ortszeit an. Er bestätigt dem Nutzer den Zeitpunkt in Ortszeit. Er kann seine Erinnerungen jederzeit auflisten, verschieben und löschen.

**Why this priority**: Ohne angelegte Erinnerungen gibt es nichts zu erinnern. Das Anlegen ist zugleich der Teil, den der Concierge selbst steuert.

**Independent Test**: Befehl mit verschiedenen Zeitangaben aufrufen („tomorrow 09:00“, „+2 hours“, „2026-12-03 18:00“, „08:00“), dann auflisten: Jede Erinnerung steht mit Kennung, Text und Zeitpunkt in Ortszeit in der Liste. Verschieben und Löschen ändern die Liste entsprechend. Unlesbare und vergangene Zeitpunkte werden abgelehnt.

**Acceptance Scenarios**:

1. **Given** keine Erinnerungen, **When** der Concierge eine Erinnerung für „tomorrow 09:00“ mit Text anlegt, **Then** bekommt er eine Kennung und den Zeitpunkt in Ortszeit zurück, und die Erinnerung erscheint in der Liste.
2. **Given** eine Uhrzeit ohne Datum („08:00“), die heute schon vorbei ist, **When** der Concierge sie anlegt, **Then** gilt das nächste Vorkommen, also morgen 08:00.
3. **Given** ein unlesbarer oder vergangener Zeitpunkt, **When** der Concierge eine Erinnerung anlegt oder verschiebt, **Then** wird das mit einer verständlichen Meldung abgelehnt, und nichts ändert sich.
4. **Given** eine offene Erinnerung, **When** der Concierge sie auf einen neuen Zeitpunkt verschiebt, **Then** gilt nur noch der neue Zeitpunkt.
5. **Given** eine offene Erinnerung, **When** der Concierge sie löscht, **Then** wird sie nie zugestellt.

---

### User Story 2 - Erinnerung kommt rechtzeitig an (Priority: P1)

Zum Zeitpunkt der Erinnerung legt der Server einen Auftrag in die Inbox des Concierge. Der Watcher weckt ihn. Der Concierge schaut in `todos.md` nach dem Zusammenhang und schickt dem Nutzer eine Karte, z. B. „Werkstatt anrufen“ mit den Antwort-Vorlagen „Erledigt“, „In 1 Stunde“, „Morgen“. Die Antwort des Nutzers kommt als Interaktion zurück und wirkt: „Erledigt“ schließt die Erinnerung, und der Concierge hakt das To-do ab; „In 1 Stunde“ und „Morgen“ verschieben sie.

**Why this priority**: Das ist der eigentliche Zweck: rechtzeitig erinnert werden.

**Independent Test**: Mit Attrappen für `pocket-inbox` und den Karten-Endpunkt eine Erinnerung für in einer Minute anlegen, den Zeitgeber laufen lassen: In der Inbox des Concierge liegt genau ein Auftrag mit Kennung, Text, geplanter Zeit (Ortszeit) und Antwort-Anleitung. Eine Interaktion „In 1 Stunde“ mit der Kennung verschiebt die Erinnerung um eine Stunde.

**Acceptance Scenarios**:

1. **Given** eine Erinnerung für 09:00, **When** es 09:00 wird, **Then** liegt spätestens zwei Minuten später ein Auftrag „Erinnerung“ in der Inbox des Concierge, und der Watcher weckt ihn nach den üblichen Regeln.
2. **Given** ein solcher Auftrag, **When** der Concierge ihn bearbeitet, **Then** erhält der Nutzer eine Karte mit dem Text der Erinnerung und mindestens den Vorlagen „Erledigt“, „In 1 Stunde“ und „Morgen“, und die Erinnerung gilt als übernommen.
3. **Given** eine zugestellte Erinnerung, **When** der Nutzer „In 1 Stunde“ wählt, **Then** wird sie eine Stunde nach dem Zeitpunkt der Antwort erneut fällig; bei „Morgen“ am nächsten Tag zur selben Uhrzeit wie geplant (Ortszeit).
4. **Given** eine zugestellte Erinnerung, **When** der Nutzer „Erledigt“ wählt, **Then** wird sie geschlossen und nicht mehr fällig, und der Concierge erfährt es, um `todos.md` nachzuziehen.
5. **Given** dieselbe Interaktion kommt zweimal an (Wiederholung durch das Gerät), **When** sie verarbeitet wird, **Then** wird die Erinnerung nur einmal verschoben bzw. geschlossen.
6. **Given** eine fällige Erinnerung wurde schon in die Inbox gelegt, **When** der Zeitgeber erneut läuft, **Then** entsteht kein zweiter Auftrag dafür.

---

### User Story 3 - Erinnerung auch ohne Modell (Priority: P1)

Ist das Kontingent leer, kann der Concierge erst nach dem Reset arbeiten, und eine Erinnerung käme Stunden zu spät. Deshalb schickt der Server in diesem Fall selbst eine einfache Erinnerungskarte mit Text und den drei Antwort-Vorlagen an die Geräte, ohne Modell. Dasselbe passiert, wenn der Concierge eine fällige Erinnerung nicht innerhalb einer einstellbaren Frist übernommen hat (Standard 10 Minuten), etwa weil seine Sitzung gerade lange arbeitet oder nicht läuft. Die Antworten auf diese Karte wirken ebenfalls ohne Modell.

**Why this priority**: Eine Erinnerung, die zu spät kommt, ist wertlos. Quota-Pausen sind im Dauerbetrieb normal (Spec 003).

**Independent Test**: Quota-Pause setzen (Pausendatei), Erinnerung fällig werden lassen: Beim Karten-Endpunkt kommt sofort eine Textkarte mit Text, geplanter Zeit und den Vorlagen an, kein Modellaufruf. Ohne Pause, aber ohne Übernahme durch den Concierge: Die Karte kommt nach Ablauf der Frist. Übernimmt der Concierge rechtzeitig: keine Rückfallkarte.

**Acceptance Scenarios**:

1. **Given** eine aktive Quota-Pause, **When** eine Erinnerung fällig wird, **Then** erhält der Nutzer innerhalb von zwei Minuten eine einfache Erinnerungskarte vom Server.
2. **Given** keine Pause und der Concierge übernimmt die Erinnerung nicht, **When** die Frist abläuft, **Then** erhält der Nutzer die einfache Erinnerungskarte.
3. **Given** der Concierge hat die Erinnerung innerhalb der Frist übernommen, **When** die Frist abläuft, **Then** geht keine Rückfallkarte hinaus.
4. **Given** eine Rückfallkarte wurde zugestellt, **When** der Nutzer „In 1 Stunde“, „Morgen“ oder „Erledigt“ wählt, **Then** wirkt die Antwort sofort, auch während der Quota-Pause, und der Concierge erfährt es später über seine Inbox.
5. **Given** eine Rückfallkarte wurde zugestellt, **When** der Concierge den liegengebliebenen Auftrag nach dem Reset bearbeitet, **Then** erinnert er nicht ein zweites Mal, sondern zieht nur `todos.md` nach.
6. **Given** Rückfallkarte und Karte des Concierge zur selben Erinnerung, **When** beide auf einem Gerät ankommen, **Then** sieht der Nutzer nur eine, die neuere ersetzt die ältere.

---

### User Story 4 - Einfache Wiederholungen (Priority: P3)

Für Wiederkehrendes („jeden Morgen um 8 Tabletten“, „montags Müll rausstellen“) legt der Concierge eine Erinnerung mit einer einfachen Regel an: täglich, werktags (Montag bis Freitag) oder wöchentlich an einem Wochentag. Nach jeder Zustellung wird das nächste Vorkommen geplant. „Erledigt“ schließt nur das aktuelle Vorkommen; Löschen beendet die Wiederholung.

**Why this priority**: Nützlich, aber nicht nötig für den Kern. Der Aufwand ist klein, solange es bei diesen drei Regeln bleibt; ohne diese Story legt der Concierge Wiederkehrendes einzeln an.

**Independent Test**: Tägliche Erinnerung für 08:00 anlegen, Uhrzeit per Attrappe vorstellen: Nach der Zustellung steht das nächste Vorkommen am Folgetag 08:00 Ortszeit in der Liste, auch über eine Umstellung der Sommerzeit hinweg.

**Acceptance Scenarios**:

1. **Given** eine tägliche Erinnerung für 08:00, **When** sie zugestellt wurde, **Then** ist sie für den nächsten Tag 08:00 Ortszeit geplant.
2. **Given** eine werktägliche Erinnerung, **When** sie am Freitag zugestellt wurde, **Then** ist sie für Montag geplant.
3. **Given** eine wiederkehrende Erinnerung, **When** der Nutzer „Erledigt“ wählt, **Then** entfällt nur das aktuelle Vorkommen, das nächste bleibt geplant.
4. **Given** eine wiederkehrende Erinnerung, **When** der Concierge sie löscht, **Then** kommt kein weiteres Vorkommen.

---

### User Story 5 - Überblick im Status und in der Nachtwartung (Priority: P3)

`pocket-status` zeigt, wie viele Erinnerungen offen sind und wann die nächste fällig wird. In der Nachtwartung sieht der Concierge die Liste und gleicht sie mit `todos.md` ab: Erinnerungen ohne passendes To-do oder erledigte To-dos mit offener Erinnerung räumt er auf.

**Why this priority**: Kontrolle und Pflege, nicht zwingend für den Ablauf.

**Independent Test**: Status mit und ohne offene Erinnerungen aufrufen und die Zeilen prüfen; der Status zeigt keine Erinnerungstexte.

**Acceptance Scenarios**:

1. **Given** drei offene Erinnerungen, **When** der Status abgerufen wird, **Then** stehen dort die Anzahl und der nächste Zeitpunkt in Ortszeit, ohne Texte.

### Edge Cases

- Server oder Zeitgeber war aus (Reboot im Wartungsfenster, Ausfall): Nach dem Start werden alle inzwischen fälligen Erinnerungen sofort ausgelöst und als verspätet mit dem ursprünglichen Zeitpunkt gekennzeichnet. Keine geht verloren, keine kommt doppelt.
- Neustart des Servers mitten in der Zustellung: Eine Erinnerung ist erst als „in Inbox gelegt“ vermerkt, wenn der Auftrag sicher geschrieben ist; im Zweifel lieber einmal zu viel als gar nicht, doppelte Aufträge erkennt der Concierge an der Kennung.
- Verschiebung des Wartungsfensters (Spec 001) aktiv: hat keinen Einfluss auf Erinnerungen.
- Sparbetrieb ab 95 % Wochenverbrauch (Spec 003, FR-012): Erinnerungs-Aufträge gelten als dringend und wecken den Concierge weiterhin.
- Web-Server nicht erreichbar, wenn die Rückfallkarte raus soll: Der Zeitgeber versucht es bei jedem Lauf erneut, bis die Karte angenommen ist.
- Kein Gerät gerade offen: Die Karte liegt im Server und erscheint beim nächsten Öffnen (since-Cursor, Spec 007).
- Viele Erinnerungen zur selben Minute: Sie werden zu einem Auftrag an den Concierge zusammengefasst; Rückfallkarten gibt es je Erinnerung, höchstens fünf auf einmal (Spec 006), der Rest in der folgenden Minute.
- Antwort auf eine Erinnerung, die inzwischen gelöscht oder schon erledigt ist: wird ignoriert, mit Protokolleintrag; der Nutzer sieht einen kurzen Hinweis „Erinnerung gibt es nicht mehr“.
- Zeitangabe fällt in eine Sommerzeit-Lücke (z. B. 02:30 am Umstellungstag): Es gilt die nächste gültige Ortszeit.
- Zeitzone in der Konfiguration ungültig: Befehle und Zeitgeber melden das deutlich und verwenden den Standard `Europe/Berlin`.
- Sehr langer Erinnerungstext: wird gespeichert; auf der Karte nach den Regeln der DSL gekürzt.
- Erinnerung für einen Zeitpunkt weniger als eine Minute in der Zukunft: wird angenommen und im nächsten Lauf zugestellt.

## Requirements *(mandatory)*

### Anlegen und Verwalten

- **FR-001**: Der Concierge MUSS eine Erinnerung mit einem einzigen Befehl anlegen können, mit Zeitpunkt und kurzem Text, ohne Root-Rechte. Er bekommt eine stabile Kennung und den Zeitpunkt in Ortszeit zurück.
- **FR-002**: Zeitangaben MÜSSEN dieselben Formen annehmen wie die Verschiebung des Wartungsfensters (Spec 001, FR-006): absolute Angaben (Datum, Datum mit Uhrzeit), relative („+2 hours“, „tomorrow 09:00“) und reine Uhrzeiten, die ihr nächstes Vorkommen meinen. Unlesbare oder vergangene Zeitpunkte MÜSSEN mit verständlicher Meldung abgelehnt werden.
- **FR-003**: Der Concierge MUSS seine Erinnerungen auflisten (Kennung, Zeitpunkt in Ortszeit, Text, Wiederholung, Zustand), eine Erinnerung auf einen neuen Zeitpunkt verschieben und sie löschen können.
- **FR-004**: Alle Zeitangaben in Eingabe und Anzeige MÜSSEN in einer einstellbaren Zeitzone gelten (Konfiguration unter `/etc/pocket-concierge/`, z. B. `POCKET_CONCIERGE_TZ`, Standard `Europe/Berlin`), unabhängig von der Serverzeit. Gespeichert wird ein eindeutiger Zeitpunkt.
- **FR-005**: Erinnerungen MÜSSEN als Zustandsdateien im Zustandsordner des Pocket-Benutzers liegen (wie die Verschiebung in Spec 001), sodass sie Neustarts von Rollen, Server und Rechner überstehen. Änderungen MÜSSEN atomar geschrieben werden.

### Auslösen und Zustellen

- **FR-006**: Ein Zeitgeber außerhalb des Modells MUSS mindestens einmal pro Minute prüfen, ob Erinnerungen fällig sind. Er DARF kein Modell aufrufen und keine Rolle anders wecken als über den normalen Inbox-Weg.
- **FR-007**: Für fällige Erinnerungen MUSS der Zeitgeber einen Auftrag über `pocket-inbox` an den Concierge legen, mit Kennung, Text, geplanter Zeit in Ortszeit, Kennzeichen „verspätet“ falls zutreffend und einer kurzen Antwort-Anleitung (Karte mit den Vorlagen aus FR-012). Der Auftrag MUSS als dringend gelten. Je Fälligkeit DARF höchstens ein Auftrag entstehen; gleichzeitig fällige Erinnerungen werden zu einem Auftrag zusammengefasst.
- **FR-008**: Der Concierge MUSS eine Erinnerung als übernommen markieren können (per Befehl oder dadurch, dass er eine Karte mit Bezug auf die Erinnerung schickt). Damit entfällt die Rückfallkarte.
- **FR-009**: Ist bei Fälligkeit eine Quota-Pause aktiv (Spec 003), MUSS der Server sofort eine einfache Erinnerungskarte ohne Modell an die Geräte schicken. Der Auftrag an den Concierge wird trotzdem angelegt, damit er `todos.md` später nachziehen kann.
- **FR-010**: Ist eine fällige Erinnerung nach einer einstellbaren Frist (Standard 10 Minuten) nicht übernommen, MUSS der Server ebenfalls die einfache Erinnerungskarte schicken.
- **FR-011**: Die einfache Erinnerungskarte MUSS eine gültige Karte der DSL sein (Text, geplante Zeit in Ortszeit, Hinweis „verspätet“ falls zutreffend, die Vorlagen aus FR-012) und denselben Kartenschlüssel tragen wie eine Karte des Concierge zur selben Erinnerung, sodass je Erinnerung nur eine Karte sichtbar ist (Spec 006, FR-004).
- **FR-012**: Erinnerungskarten MÜSSEN mindestens die Antwort-Vorlagen „Erledigt“, „In 1 Stunde“ und „Morgen“ anbieten. Der Concierge DARF passende weitere Vorlagen ergänzen (höchstens vier Auswahlen insgesamt, Spec 006).
- **FR-013**: Antworten mit Bezug auf eine Erinnerung MÜSSEN ohne Modell wirksam werden: „Erledigt“ schließt die Erinnerung, „In 1 Stunde“ plant sie eine Stunde nach der Antwort neu, „Morgen“ am Folgetag zur ursprünglich geplanten Ortszeit. Zusätzlich MUSS die Antwort als Interaktion an den Concierge gehen, damit er `todos.md` nachzieht. Doppelte Antworten mit derselben Kennung DÜRFEN nur einmal wirken.
- **FR-014**: Nach einem Ausfall MÜSSEN alle in der Zwischenzeit fälligen Erinnerungen beim nächsten Lauf ausgelöst werden, gekennzeichnet als verspätet mit dem ursprünglichen Zeitpunkt. Eine Erinnerung DARF durch Neustarts nicht verloren gehen.
- **FR-015**: Kann die Rückfallkarte nicht zugestellt werden (Server nicht erreichbar), MUSS der Zeitgeber es bei jedem Lauf erneut versuchen, bis sie angenommen ist oder die Erinnerung inzwischen übernommen, verschoben oder erledigt wurde.

### Wiederholungen

- **FR-016**: Eine Erinnerung KANN eine einfache Wiederholung tragen: täglich, werktags (Montag bis Freitag) oder wöchentlich an einem Wochentag, jeweils zur selben Ortszeit, auch über Sommerzeit-Umstellungen. Nach Zustellung bzw. „Erledigt“ MUSS das nächste Vorkommen geplant werden; „In 1 Stunde“ und „Morgen“ verschieben nur das aktuelle Vorkommen. Andere Regeln sind nicht Teil dieses Features.

### Überblick, Datenschutz, Betrieb

- **FR-017**: `pocket-status` MUSS die Zahl offener Erinnerungen und den nächsten Zeitpunkt in Ortszeit zeigen, ohne Erinnerungstexte.
- **FR-018**: Erinnerungstexte DÜRFEN nur in den Zustandsdateien, im Auftrag an den Concierge und auf den Karten stehen, nicht im Systemprotokoll (dort nur Kennung und Zeitpunkte) und nie im öffentlichen Repo.
- **FR-019**: Das Feature DARF keine eigene To-do-Verwaltung einführen. Inhalt und Stand der Vorhaben bleiben in `todos.md` des Concierge; die Erinnerung trägt höchstens einen kurzen Text und optional einen Verweis auf den Eintrag.
- **FR-020**: Die Concierge-Vorlage MUSS beschreiben, wann er Erinnerungen anlegt, wie er sie mit `todos.md` verknüpft, wie er auf einen Erinnerungs-Auftrag antwortet und dass er nach einer schon zugestellten Rückfallkarte nicht erneut erinnert. Bestehende `CLAUDE.md`-Dateien werden nicht automatisch geändert.
- **FR-021**: Frist, Zeitzone und Takt MÜSSEN über die Konfiguration unter `/etc/pocket-concierge/` einstellbar sein. Die Einrichtung MUSS idempotent über das Host-Setup erfolgen.
- **FR-022**: Der gesamte Ablauf MUSS lokal mit Attrappen testbar sein (`pocket-inbox`, Karten-Endpunkt, Uhrzeit, Quota-Pause), ohne echten Server und ohne Modell.

### Key Entities

- **Erinnerung**: Kennung, Zeitpunkt (eindeutig, angezeigt in Ortszeit), kurzer Text, optional Verweis auf einen Eintrag in `todos.md`, optional Wiederholung, Zustand, Zeitpunkt der Anlage.
- **Zustand einer Erinnerung**: geplant → fällig (Auftrag in Inbox gelegt) → übernommen (Concierge) oder per Rückfall zugestellt → erledigt bzw. erneut geplant (verschoben, nächstes Vorkommen) oder gelöscht.
- **Wiederholung**: täglich, werktags oder wöchentlich an einem Wochentag, immer zur selben Ortszeit.
- **Erinnerungskarte**: Karte mit Text, Zeitpunkt und Antwort-Vorlagen, Kartenschlüssel je Erinnerung; kommt vom Concierge oder als Rückfall vom Server.
- **Zeitzone der Instanz**: Ortszeit des Nutzers, in der alle Erinnerungszeiten gelten.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Läuft der Server, erreicht jede Erinnerung den Nutzer spätestens zwei Minuten nach dem geplanten Zeitpunkt, wenn eine Quota-Pause aktiv ist; sonst spätestens nach Ablauf der Frist plus zwei Minuten.
- **SC-002**: Über Neustarts von Rollen, Server und Rechner geht keine Erinnerung verloren (0 verlorene in den Tests zu Neustart vor, während und nach der Fälligkeit).
- **SC-003**: Je Fälligkeit sieht der Nutzer genau eine Erinnerungskarte, auch wenn Rückfall und Concierge beide eine schicken.
- **SC-004**: Der Concierge legt eine Erinnerung mit einem einzigen Befehl an, verschiebt oder löscht sie ebenso mit einem.
- **SC-005**: Die Antworten „Erledigt“, „In 1 Stunde“ und „Morgen“ wirken auch während einer Quota-Pause, binnen zwei Sekunden nach der Auswahl.
- **SC-006**: Prüfen und Auslösen von Erinnerungen verbrauchen keine Quota; der Concierge wird nur geweckt, wenn tatsächlich etwas fällig ist.
- **SC-007**: Eine Erinnerung für 08:00 Ortszeit kommt auch an den Tagen der Sommerzeit-Umstellung um 08:00 Ortszeit.

## Assumptions

- Der Befehl heißt vorläufig `pocket-remind` (z. B. `pocket-remind <wann> "<text>"`, dazu Unterbefehle für Liste, Verschieben, Löschen, Übernehmen); Name und Form legt der Plan fest. Zeitangaben werden wie bei `pocket-maintenance --postpone` gelesen (alles, was `date -d` versteht), aber in der Zeitzone der Instanz.
- Der Zeitgeber ist ein systemd-Timer mit Takt einer Minute, der verpasste Läufe nach einem Neustart nachholt; Takt und Frist sind einstellbar.
- Standardwerte: Frist bis zur Rückfallkarte 10 Minuten, Zeitzone `Europe/Berlin`, „Morgen“ = Folgetag zur ursprünglich geplanten Ortszeit, „In 1 Stunde“ = eine Stunde ab der Antwort.
- Die Rückfallkarte geht über den bestehenden lokalen Karten-Endpunkt des Web-POC (Spec 007, `pocket-card` ohne Job) an die Geräte. Solange es nur die Web-UI gibt, ist sie das einzige Ziel; mit dem Device-Gateway (Spec 004) gehen Karten an alle Geräte.
- Antworten auf Erinnerungskarten erkennt der Server an der Kennung der Erinnerung in der Karte (Kartenschlüssel bzw. Wert der Auswahl). Wie genau, legt der Plan fest.
- Die Quota-Pause wird über den bestehenden Pausenzustand des Watchers erkannt (Spec 003); die Erinnerung selbst braucht dafür keine eigene Erkennung.
- Solange es die Eingangs-Queue (Spec 002) nicht gibt, ist die Inbox-Datei der Auftrag; „dringend“ entspricht `--priority dringend`.
- Die Verschiebung des Wartungsfensters (Spec 001) betrifft Erinnerungen nicht. Ein Reboot im Wartungsfenster verzögert eine Erinnerung höchstens um die Dauer des Neustarts.
- Ein Nutzer, eine Zeitzone je Instanz. Reisen in andere Zeitzonen sind nicht Teil dieses Features; der Nutzer kann die Zeitzone in der Konfiguration ändern.
- Externe To-do- oder Kalenderdienste bleiben außen vor; sie kämen später über den Broker (Spec 005).

## Betroffene arc42-Kapitel

| Kapitel | Änderung bei Umsetzung |
| --- | --- |
| [5 Bausteinsicht](../../docs/arc42/05-bausteinsicht.md) | Baustein „Scheduler“ um den Erinnerungs-Zeitgeber und den Erinnerungsbefehl konkretisieren; Rückfallkarte des Servers; Subagent „To-dos und Erinnerungen“ heißt vorerst: Concierge mit `todos.md` |
| [6 Laufzeitsicht](../../docs/arc42/06-laufzeitsicht.md) | Neues Szenario „Erinnerung fällig“: Zeitgeber → Inbox → Watcher → Concierge → Karte, mit Zweig „Quota-Pause / Frist abgelaufen → Rückfallkarte“ und Antwort „In 1 Stunde“ |
| [7 Verteilungssicht](../../docs/arc42/07-verteilungssicht.md) | Neuer systemd-Timer und Dienst für Erinnerungen; Zustandsdateien im Zustandsordner |
| [8 Querschnittliche Konzepte](../../docs/arc42/08-querschnittliche-konzepte.md) | Gedächtnis: `todos.md` als Quelle der Wahrheit, Erinnerung nur als Auslöser; neues Konzept Zeitzone (Server UTC, Nutzer Ortszeit); Datenschutz der Erinnerungstexte |
| [9 Architekturentscheidungen](../../docs/arc42/09-architekturentscheidungen.md) | Neue ADR: Erinnerungen ohne To-do-Dienst, Zeitgeber außerhalb des Modells, Rückfallkarte ohne Modell |
| [10 Qualitätsszenarien](../../docs/arc42/10-qualitaetsszenarien.md) | Szenario „Erinnerung während Quota-Pause kommt trotzdem pünktlich“ und „Neustart verliert keine Erinnerung“ |
| [11 Risiken](../../docs/arc42/11-risiken.md) | Doppelte oder verpasste Erinnerungen; Fehler bei Zeitzone und Sommerzeit |
| [12 Meilensteine](../../docs/arc42/12-meilensteine.md) | Meilenstein 4 (Scheduler) und 7 (Wiedervorlagen): Erinnerungen als erster Teil |
| [13 Offene Fragen](../../docs/arc42/13-offene-fragen.md) | Spätere Anbindung eines externen To-do- oder Kalenderdienstes; weitere Wiederholungsregeln |

Außerdem `docs/rollen.md` (Zeitplan und Befehle), `host/templates/concierge/CLAUDE.md` (FR-020) und `docs/karten-dsl.md` (Thema bzw. Kartenschlüssel für Erinnerungen, falls nötig).
