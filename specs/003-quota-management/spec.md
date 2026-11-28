# Feature Specification: Quota-Management

**Feature Branch**: `003-quota-management` (Spec-Ordner; Branch nach Wahl der Bau-Rolle)

**Created**: 2026-11-28

**Status**: Spec geklärt (2026-11-28), bereit für `/speckit-plan`

**Input**: Backlog-Eintrag „Quota-Management: Reset-Zeit, Vorrang, Budgets, Sichtbarkeit“ (`docs/backlog/README.md`). Alle Rollen teilen sich eine Abo-Quota (Fünf-Stunden-Fenster und Wochenlimit, keine Überlauf-Abrechnung). Limit erkennen und die echte Reset-Zeit übernehmen statt pauschal zu warten. Nach dem Reset dringende Aufträge zuerst, Rollen nacheinander wecken. Budgets für die Nachtwartung, gegebenenfalls je Rolle. Verbrauch und Pause in `pocket-status` und für den Concierge sichtbar. Warnung, bevor das Wochenlimit erreicht ist. Zusammenspiel mit Eingangs-Queue (Spec 002) und Wartungsfenster (Spec 001). Ehrlich festhalten, welche Verbrauchsdaten verlässlich verfügbar sind.

## Ausgangslage

Heute erkennt der Watcher (`pocket-watch`) eine Limit-Meldung von Claude Code, indem er kurz nach dem Wecken die letzten Zeilen des Terminals einer Rolle liest. Findet er sie, pausiert er alle Rollen pauschal für eine feste Zeit (Standard eine Stunde) und merkt sich das Ende der Pause in einer Zustandsdatei. Die in der Meldung genannte Reset-Zeit wird nicht ausgewertet. Nach Ablauf der Pause weckt er Rollen mit offenen Aufträgen im normalen Takt, ohne Reihenfolge und ohne Vorrang für Dringendes. `pocket-status` zeigt nur, ob und bis wann eine Pause gilt. Den Verbrauch selbst sieht niemand, und vor dem Wochenlimit warnt nichts.

Folgen: Ist das Wochenlimit erreicht, weckt der Watcher stündlich erneut, erzeugt jedes Mal eine neue Limit-Meldung und kostet Zeit ohne Nutzen. Ist nur das Fünf-Stunden-Fenster leer und der Reset in 20 Minuten, wartet er unnötig eine ganze Stunde.

## Was über den Verbrauch verlässlich bekannt ist

Diese Spec erfindet keine Schnittstelle. Stand November 2026 gilt nach bestem Wissen:

| Quelle | Was sie liefert | Verlässlichkeit |
| --- | --- | --- |
| Limit-Meldung im Terminal der Sitzung | Dass ein Limit erreicht ist, meist mit Reset-Zeitpunkt (Uhrzeit, ggf. Datum und Zeitzone) | Gut erkennbar, Wortlaut aber nicht garantiert und kann sich mit Versionen ändern |
| Verbrauchsanzeige in der interaktiven Sitzung (eingebauter Befehl von Claude Code) | Anteil am Fünf-Stunden-Fenster und am Wochenlimit, Reset-Zeiten | Für Menschen gedacht; ob sie ohne Eingriff in die Sitzung maschinell lesbar ist, ist offen |
| Gesprächsverläufe der Rollen auf dem Server | Eigene Token-Zahlen je Nachricht und Rolle | Verlässlich als **relativer** Anteil je Rolle; sagt nichts über das absolute Limit, weil Anthropic die Limits nicht in Token veröffentlicht |
| Öffentliche Angaben zum Abo | Es gibt ein Fünf-Stunden-Fenster und ein Wochenlimit | Höhe der Limits nicht fest zugesagt, kann sich ändern |

Daraus folgt: Die einzige sichere Grundlage ist die Limit-Meldung. Alles andere (Prozentanzeige, Prognose, Budgets in Anteilen) ist eine Schätzung und wird überall als solche gekennzeichnet. Die Funktion muss auch dann sinnvoll arbeiten, wenn nur die Limit-Meldung verfügbar ist.

## Clarifications

### Session 2026-11-28

- Was passiert ab der Warnschwelle? → Zwei Stufen: 80 % Warnung, 95 % Sparbetrieb (FR-012).
- Budgets je Rolle? → Nein, nur das Nachtwartungs-Budget; Verbrauch je Rolle wird angezeigt (FR-015).
- Aktive Abfrage der Verbrauchsanzeige in Sitzungen? → Nein, nur passive Auswertung (FR-017).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Pause genau bis zum echten Reset (Priority: P1)

Erreicht eine Rolle ein Limit, liest das System aus der Meldung, welches Limit es ist (Fünf-Stunden-Fenster oder Wochenlimit) und wann es zurückgesetzt wird. Alle Rollen pausieren genau bis zu diesem Zeitpunkt (plus kleiner Sicherheitsabstand). Ist keine Reset-Zeit lesbar, gilt wie heute eine pauschale Pause als Rückfallebene.

**Why this priority**: Kern des Vorhabens. Ohne die echte Reset-Zeit wartet das System entweder zu lange (verschenkte Quota) oder weckt zu früh (Fehlversuche, beim Wochenlimit über Tage).

**Independent Test**: Mit einer Attrappe, die im Terminal eine Limit-Meldung mit Reset-Zeit ausgibt, steht danach genau diese Zeit (plus Abstand) als Pausenende fest, und bis dahin wird keine Rolle geweckt. Mit einer Meldung ohne lesbare Zeit gilt die pauschale Pause.

**Acceptance Scenarios**:

1. **Given** eine Rolle meldet „Limit erreicht, Reset um 15:00“ und es ist 14:20, **When** das System die Meldung erkennt, **Then** pausieren alle Rollen bis 15:00 plus Sicherheitsabstand, und das Protokoll nennt Rolle, Art des Limits und Reset-Zeit.
2. **Given** eine Meldung zum Wochenlimit mit Reset in drei Tagen, **When** das System sie erkennt, **Then** gilt die Pause bis zu diesem Tag und dieser Uhrzeit, und in der Zwischenzeit wird keine Rolle geweckt, auch nicht durch neue Aufträge.
3. **Given** eine Limit-Meldung ohne lesbare Reset-Zeit, **When** das System sie erkennt, **Then** gilt die pauschale Pause, und das Protokoll vermerkt, dass die Zeit nicht lesbar war.
4. **Given** eine Reset-Zeit nur als Uhrzeit, die heute schon vorbei ist, **When** das System sie auswertet, **Then** bezieht es sie auf den nächsten Tag.
5. **Given** eine aktive Pause, **When** eine zweite Rolle später ein Limit mit späterer Reset-Zeit meldet, **Then** gilt die spätere Zeit; eine frühere Zeit verkürzt eine bestehende Pause nie.

---

### User Story 2 - Nach dem Reset geordnet weitermachen (Priority: P1)

Ist die Pause vorbei, weckt das System die Rollen nicht alle gleichzeitig, sondern nacheinander: zuerst Rollen mit dringenden Aufträgen, dann die übrigen, innerhalb einer Stufe die Rolle mit dem ältesten wartenden Auftrag zuerst. Zwischen zwei Rollen liegt ein Abstand, damit eine erneute Limit-Meldung erkannt wird, bevor die nächste Rolle anläuft. Aufträge, die wegen der Quota geparkt waren, werden wieder zur Bearbeitung freigegeben.

**Why this priority**: Ohne Reihenfolge verbrauchen nach dem Reset mehrere Rollen gleichzeitig das frische Fenster, und Dringendes kommt womöglich nicht mehr dran.

**Independent Test**: Mit drei Rollen-Attrappen (eine mit dringendem Auftrag, zwei mit normalen unterschiedlichen Alters) und abgelaufener Pause ist die Weck-Reihenfolge im Protokoll: dringend, ältester normaler, jüngerer normaler, jeweils mit Abstand. Meldet die erste Rolle sofort wieder ein Limit, wird keine weitere geweckt.

**Acceptance Scenarios**:

1. **Given** die Pause endet und zwei Rollen haben offene Aufträge, eine davon dringend, **When** der Reset erreicht ist, **Then** wird die Rolle mit dem dringenden Auftrag zuerst geweckt und die zweite erst nach dem Abstand.
2. **Given** die erste geweckte Rolle meldet erneut ein Limit, **When** das System das erkennt, **Then** gilt die neue Pause und die übrigen Rollen bleiben ungeweckt.
3. **Given** Aufträge wurden wegen der Quota geparkt, **When** der Reset erreicht ist, **Then** stehen sie wieder zur Bearbeitung bereit, ohne dass jemand eingreift; Aufträge, die auf eine Rückfrage warten, bleiben geparkt.
4. **Given** nach dem Reset hat keine Rolle offene Aufträge, **When** die Pause endet, **Then** wird niemand geweckt (Leerlauf ohne Modellaufrufe).

---

### User Story 3 - Verbrauch und Pause auf einen Blick (Priority: P2)

`pocket-status` zeigt, ob eine Quota-Pause gilt, welches Limit sie ausgelöst hat, bis wann sie dauert und welche Rolle sie ausgelöst hat. Soweit verfügbar, zeigt er außerdem den geschätzten Verbrauch im laufenden Fünf-Stunden-Fenster und in der laufenden Woche, aufgeteilt nach Rollen, klar als Schätzung gekennzeichnet. Der Concierge kann denselben Stand mit einem Befehl abfragen, um dem Nutzer verständlich zu antworten („Pause bis Donnerstag 09:00, dein Auftrag ist abgelegt“).

**Why this priority**: Der Nutzer und der Concierge müssen wissen, warum nichts passiert und wann es weitergeht. Der Ablauf selbst funktioniert aber auch ohne Anzeige.

**Independent Test**: Status mit und ohne aktive Pause aufrufen, mit und ohne vorhandene Verbrauchsdaten: Die Zeilen zeigen Pause, Art, Ende und Auslöser bzw. „keine Pause“; der Verbrauch ist als Schätzung markiert oder fehlt mit dem Hinweis „nicht verfügbar“.

**Acceptance Scenarios**:

1. **Given** eine Pause wegen des Wochenlimits, **When** der Status abgerufen wird, **Then** stehen dort Art des Limits, Ende der Pause und auslösende Rolle.
2. **Given** keine Verbrauchsdaten verfügbar, **When** der Status abgerufen wird, **Then** steht dort „Verbrauch: nicht verfügbar“ statt einer erfundenen Zahl.
3. **Given** der Concierge fragt den Quota-Stand ab, **When** eine Pause aktiv ist, **Then** bekommt er eine kurze, maschinen- und menschenlesbare Antwort mit Pausenende.

---

### User Story 4 - Warnung, bevor das Wochenlimit erreicht ist (Priority: P2)

Nähert sich der geschätzte Wochenverbrauch einer einstellbaren Schwelle, bekommt der Concierge einmal eine Warnung über den normalen Inbox-Weg, mit geschätztem Verbrauch, Reset-Zeitpunkt der Woche und den Rollen mit dem größten Anteil. Er entscheidet dann mit dem Nutzer, ob er sparsamer verteilt. Ab der Schwelle arbeitet das System im Sparbetrieb (siehe FR-012).

**Why this priority**: Ein erreichtes Wochenlimit legt alle Rollen für bis zu mehrere Tage still. Eine frühe Warnung ist der einzige Hebel davor. Sie hängt aber an Schätzdaten und ist deshalb nachrangig zu US 1 und 2.

**Independent Test**: Mit einem eingespielten Schätzwert über der Schwelle liegt genau ein Warnauftrag in der Inbox des Concierge; ein zweiter Lauf derselben Woche erzeugt keinen weiteren.

**Acceptance Scenarios**:

1. **Given** der geschätzte Wochenverbrauch überschreitet die Schwelle, **When** das System das feststellt, **Then** liegt ein Auftrag „Quota-Warnung“ beim Concierge mit Schätzwert, Wochen-Reset und Hauptverbrauchern.
2. **Given** die Warnung wurde in dieser Woche schon verschickt, **When** der Wert weiter steigt, **Then** kommt keine zweite Warnung derselben Stufe.
3. **Given** es gibt keine Verbrauchsdaten, **When** die Woche läuft, **Then** kommt keine Warnung, und der Status sagt, dass die Warnung mangels Daten nicht möglich ist.

---

### User Story 5 - Festes Budget für die Nachtwartung (Priority: P3)

Die Nachtwartung (Spec 001, US 4) zählt auf dasselbe Wochenlimit. Sie bekommt ein festes, einstellbares Budget. Ist es aufgebraucht, beendet der Concierge die Nachtwartung geordnet und hält fest, was liegen geblieben ist. Ist die Quota bei Beginn bereits pausiert oder der Sparbetrieb aktiv, entfällt die Nachtwartung in dieser Nacht mit einem Protokolleintrag.

**Why this priority**: Die Vision verlangt das Budget ausdrücklich, aber die Nachtwartung ist heute klein. Wichtiger ist, dass sie nie den Tag des Nutzers aufbraucht.

**Independent Test**: Nachtwartung mit einer Attrappe auslösen, die das Budget überschreitet: Die Wartung endet nach Erreichen des Budgets, im Protokoll stehen Budget und Abbruchgrund. Mit aktiver Pause wird sie gar nicht erst gestartet.

**Acceptance Scenarios**:

1. **Given** das Nachtwartungs-Budget ist erreicht, **When** die Nachtwartung noch läuft, **Then** wird sie geordnet beendet und das Liegengebliebene festgehalten.
2. **Given** eine Quota-Pause gilt zur Nachtwartungs-Zeit, **When** der Auslöser läuft, **Then** wird kein Auftrag gestellt, nur ein Protokolleintrag.
3. **Given** ein Budget je Rolle ist eingestellt (nur falls FR-015 so geklärt wird), **When** eine Rolle es überschreitet, **Then** wird sie bis zum nächsten Wochen-Reset nur noch für dringende Aufträge geweckt.

### Edge Cases

- Fünf-Stunden-Fenster und Wochenlimit gleichzeitig erreicht: Es gilt der spätere Reset.
- Limit-Meldung mit Zeitzone, die von der Serverzeit abweicht: Die Zeit wird in Serverzeit umgerechnet; ohne Zeitzone gilt die Zeitzone, die Claude Code für das Konto anzeigt, ersatzweise die Serverzeit.
- Unplausible Reset-Zeit (in der Vergangenheit nach Umrechnung oder mehr als acht Tage entfernt): verworfen, pauschale Pause, Protokolleintrag.
- Alte Limit-Meldung steht noch im Terminal, obwohl die Pause vorbei ist: Sie darf keine neue Pause auslösen; nur Meldungen nach dem letzten Wecken zählen.
- Der Nutzer arbeitet direkt in einer Rollensitzung und löst dort das Limit aus: Auch das wird erkannt, ohne dass der Watcher zuvor geweckt hat.
- Server-Neustart während einer Pause: Die Pause bleibt mit Ende und Art erhalten.
- Wartungsfenster während einer Pause: Neustarts der Rollen bleiben erlaubt (kosten keine Quota, siehe Spec 001); nach dem Neustart weckt die Wartung keine Rolle.
- Wortlaut der Limit-Meldung ändert sich mit einer neuen Claude-Code-Version: Erkennt das System eine Rolle über längere Zeit als „geweckt, aber keine Antwort“, meldet es den Verdacht auf ein unerkanntes Limit an den Concierge statt weiter zu wecken.
- Aufträge, die während der Pause eingehen: werden angenommen und quittiert („abgelegt, wird nach dem Reset bearbeitet“), aber nicht zugestellt.
- Pause durch den Nutzer: Der Nutzer bzw. Concierge kann eine Pause von Hand aufheben (z. B. nach einem Upgrade des Abos); dann gilt US 2 sofort.

## Requirements *(mandatory)*

### Functional Requirements

**Erkennen und Pausieren**

- **FR-001**: Das System MUSS eine Limit-Meldung von Claude Code in jeder Rollensitzung erkennen, auch wenn sie nicht durch das eigene Wecken ausgelöst wurde.
- **FR-002**: Das System MUSS aus der Meldung, soweit vorhanden, die Art des Limits (Fünf-Stunden-Fenster, Wochenlimit, unbekannt) und den Reset-Zeitpunkt entnehmen und in Serverzeit umrechnen.
- **FR-003**: Das System MUSS bei lesbarer Reset-Zeit alle Rollen genau bis zu diesem Zeitpunkt plus einstellbarem Sicherheitsabstand (Standard 2 Minuten) pausieren, bei nicht lesbarer oder unplausibler Zeit pauschal (Standard wie heute 60 Minuten).
- **FR-004**: Eine bestehende Pause DARF durch eine spätere Meldung nur verlängert, nie verkürzt werden; verkürzen geht nur von Hand (FR-016).
- **FR-005**: Während einer Pause DARF keine Rolle durch das System geweckt werden, auch nicht durch neue Aufträge oder liegengebliebene Aufträge.
- **FR-006**: Pause, Art, Ende und auslösende Rolle MÜSSEN einen Neustart des Servers überstehen und protokolliert werden.

**Nach dem Reset**

- **FR-007**: Nach dem Ende einer Pause MUSS das System Rollen mit offenen Aufträgen nacheinander wecken: erst Rollen mit dringenden Aufträgen, dann die übrigen, innerhalb einer Stufe nach Alter des ältesten wartenden Auftrags.
- **FR-008**: Zwischen zwei geweckten Rollen MUSS ein einstellbarer Abstand liegen (Standard: mindestens so lang wie die Prüfzeit auf eine Limit-Meldung). Meldet eine Rolle in dieser Zeit ein Limit, MUSS die Reihe abbrechen.
- **FR-009**: Aufträge, die wegen der Quota geparkt wurden, MÜSSEN beim Reset automatisch wieder zur Bearbeitung freigegeben werden (mit der Eingangs-Queue aus Spec 002: Zustand `parked` → `queued`). Aufträge, die aus anderem Grund geparkt sind (Rückfrage, Bestätigung), DÜRFEN NICHT freigegeben werden. Der Grund des Parkens MUSS deshalb unterscheidbar sein.

**Sichtbarkeit**

- **FR-010**: `pocket-status` MUSS Pause (ja/nein), Art des Limits, Pausenende und auslösende Rolle zeigen, und soweit verfügbar den geschätzten Verbrauch im Fünf-Stunden-Fenster und in der Woche je Rolle, ausdrücklich als Schätzung gekennzeichnet. Fehlen Daten, MUSS „nicht verfügbar“ statt einer Zahl erscheinen.
- **FR-011**: Der Concierge MUSS den Quota-Stand ohne Root-Rechte mit einem Befehl abfragen können, in einer Form, die er dem Nutzer direkt weitergeben kann, und eine Pause damit erklären können.

**Warnung und Sparbetrieb**

- **FR-012**: Das System MUSS den Concierge über den Inbox-Weg warnen, wenn der geschätzte Wochenverbrauch eine einstellbare Schwelle überschreitet (Standard 80 %), höchstens einmal je Schwelle und Woche. Geklärt am 2026-11-28: zwei Stufen. Ab 80 % (einstellbar) nur Warnung; ab 95 % (einstellbar) Sparbetrieb: Es werden nur noch dringende Aufträge geweckt, die Nachtwartung entfällt, der Concierge wird informiert. Der Sparbetrieb endet automatisch mit dem Wochen-Reset.
- **FR-013**: Ohne verlässliche Verbrauchsdaten MUSS die Warnung entfallen und der Status das ausweisen; es DARF kein erfundener Schätzwert verwendet werden.

**Budgets**

- **FR-014**: Die Nachtwartung MUSS ein einstellbares festes Budget haben und bei Erreichen geordnet enden. Bei aktiver Pause DARF sie nicht gestartet werden (Abweichung von Spec 001, wo der Auftrag nur „nach den üblichen Regeln“ zugestellt wird).
- **FR-015**: Es gibt kein Budget je Rolle (geklärt am 2026-11-28). Begrenzt wird nur die Nachtwartung (FR-014); der geschätzte Verbrauch je Rolle wird in `pocket-status` und für den Concierge nur angezeigt.

**Bedienung und Betrieb**

- **FR-016**: Der Concierge MUSS eine Pause von Hand aufheben und eine Pause von Hand bis zu einem Zeitpunkt setzen können, ohne Root-Rechte; unlesbare oder vergangene Zeitpunkte werden abgelehnt (gleiche Regeln wie die Verschiebung in Spec 001).
- **FR-017**: Das System DARF keine Befehle in Rollensitzungen tippen, um Verbrauchsdaten abzufragen (geklärt am 2026-11-28). Ausgewertet werden nur passiv vorhandene Quellen: Limit-Meldungen im Terminal und die Gesprächsverläufe.
- **FR-018**: Alle Schwellen, Abstände und Budgets MÜSSEN über die Konfiguration unter `/etc/pocket-concierge/` einstellbar sein; Einrichtung idempotent über das Host-Setup.
- **FR-019**: Der gesamte Ablauf MUSS lokal mit Attrappen für Claude Code und tmux testbar sein, einschließlich verschiedener Wortlaute der Limit-Meldung.
- **FR-020**: Das Erkennen eines Limits und das Lesen des Status DÜRFEN selbst keine Quota verbrauchen.

### Key Entities

- **Quota-Pause**: Zeitraum, in dem keine Rolle geweckt wird. Hat Ende, Art (Fünf-Stunden-Fenster, Wochenlimit, unbekannt, von Hand), auslösende Rolle und Quelle der Zeit (aus Meldung oder pauschal). Es gibt höchstens eine; sie wird nur verlängert.
- **Limit-Meldung**: Text von Claude Code in einer Sitzung, dass ein Limit erreicht ist, gegebenenfalls mit Reset-Zeit.
- **Verbrauchsschätzung**: Geschätzter Anteil am Fünf-Stunden-Fenster und an der Woche, gesamt und je Rolle, mit Quelle und Zeitpunkt. Immer als Schätzung gekennzeichnet; darf fehlen.
- **Budget**: Obergrenze für einen Teil des Verbrauchs (Nachtwartung, gegebenenfalls je Rolle), gemessen in derselben Einheit wie die Verbrauchsschätzung.
- **Weck-Reihenfolge**: Liste der nach dem Reset zu weckenden Rollen, sortiert nach Dringlichkeit und Alter der Aufträge.
- **Park-Grund**: Kennzeichen eines geparkten Auftrags, ob er auf den Quota-Reset oder auf etwas anderes wartet.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Bei einer Limit-Meldung mit lesbarer Reset-Zeit liegt die erste Rolle spätestens 5 Minuten nach dem Reset wieder in Arbeit, sofern Aufträge warten.
- **SC-002**: Während einer Pause gibt es 0 Weckversuche; insbesondere entsteht beim Wochenlimit keine wiederholte Limit-Meldung bis zum Reset.
- **SC-003**: Nach dem Reset wird ein dringender Auftrag in 100 % der Testfälle vor jedem normalen Auftrag zugestellt.
- **SC-004**: Der Concierge kann dem Nutzer mit einer einzigen Abfrage sagen, ob pausiert ist und bis wann.
- **SC-005**: Kein Auftrag geht durch eine Pause verloren; alle quota-geparkten Aufträge sind nach dem Reset wieder in Bearbeitung, alle aus anderem Grund geparkten bleiben geparkt.
- **SC-006**: Die Nachtwartung überschreitet ihr Budget in keinem Testlauf um mehr als einen Arbeitsschritt.
- **SC-007**: Jede angezeigte Verbrauchszahl ist als Schätzung gekennzeichnet; ohne Daten erscheint keine Zahl.

## Assumptions

- Die Limit-Meldung von Claude Code ist im Terminal der Sitzung lesbar und enthält in der Regel einen Reset-Zeitpunkt. Ihr Wortlaut ist nicht garantiert; die Erkennungsmuster sind deshalb einstellbar und werden mit Beispielen getestet.
- Es gibt keine offizielle, maschinenlesbare Schnittstelle für den Abo-Verbrauch, auf die sich diese Funktion verlassen kann. Verbrauchsanzeige, Warnung und Budgets sind deshalb „beste Schätzung“ und optional; US 1 und US 2 funktionieren allein mit der Limit-Meldung.
- Die Token-Zahlen aus den Gesprächsverläufen eignen sich für die Aufteilung nach Rollen und für Budgets in relativen Anteilen. Eine Umrechnung in Prozent des Limits braucht einen Bezugswert, der aus der Verbrauchsanzeige oder aus der Erfahrung mit früheren Limit-Meldungen kommt.
- Budgets werden in derselben geschätzten Einheit gemessen; ersatzweise in Laufzeit oder Zahl der Arbeitsschritte, wenn keine Schätzung verfügbar ist.
- Ein Abo-Konto für alle Rollen (Einzelnutzer, ADR 21). Keine Überlauf-Abrechnung über API-Key (ADR 12); ein API-Key wird nie als Ausweg gesetzt.
- Solange die Eingangs-Queue (Spec 002) noch nicht existiert, gelten die Inbox-Dateien als Queue: „parked“ entspricht `inbox/parked/`, mit einem Kennzeichen für den Park-Grund. Mit Spec 002 übernimmt die Queue die Zustände, das Verhalten bleibt gleich.
- Rollen-Neustarts durch das Wartungsfenster (Spec 001) bleiben während einer Pause erlaubt; die Verschiebung des Wartungsfensters und die Quota-Pause sind unabhängig voneinander.
- Standardwerte: Sicherheitsabstand 2 Minuten, pauschale Pause 60 Minuten, Weck-Abstand mindestens die Prüfzeit auf eine Limit-Meldung, Warnschwelle 80 % der Woche.
- Die Abo-Bedingungen können sich ändern (siehe `docs/vision.md`, Offene Fragen). Die Funktion wird so gebaut, dass sich Erkennungsmuster und Datenquellen ohne Änderung am Ablauf austauschen lassen.

## Betroffene arc42-Kapitel

| Kapitel | Änderung bei Umsetzung |
| --- | --- |
| 02 Randbedingungen | Klarstellen: keine verlässliche Verbrauchsschnittstelle; Limit-Meldung als einzige sichere Quelle |
| 04 Lösungsstrategie | „Im Rahmen der Quota“ um echte Reset-Zeit, Weck-Reihenfolge und Warnung ergänzen |
| 05 Bausteinsicht | Watcher mit Quota-Zustand; Befehl für Quota-Stand und Pause von Hand |
| 06 Laufzeitsicht | Szenario D um Reset-Zeit, geordnetes Wecken und `parked → queued` erweitern; ggf. neues Szenario „Warnung vor dem Wochenlimit“ |
| 08 Querschnittliche Konzepte | Quota-Konzept: Pause, Park-Grund, Budgets, Kennzeichnung von Schätzungen |
| 09 Architekturentscheidungen | Neue ADR: Pause nach echter Reset-Zeit, Verbrauch nur als Schätzung; Bezug zu ADR 10 und 12 |
| 10 Qualitätsszenarien | Szenario „Wochenlimit erreicht: keine Weckversuche bis zum Reset, dringender Auftrag zuerst danach“ |
| 11 Risiken | „Quota reicht nicht“ präzisieren; neu: „Wortlaut der Limit-Meldung ändert sich“, „Verbrauchsdaten nicht verfügbar“ |
| 13 Offene Fragen | Verlässliche Verbrauchsquelle; Budgets je Rolle: geklärt, keine |

Außerdem `docs/rollen.md` (Abschnitt Quota) und gegebenenfalls Spec 001 (Nachtwartung entfällt bei Pause).
