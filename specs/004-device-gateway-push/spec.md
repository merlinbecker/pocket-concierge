# Feature Specification: Device-Gateway mit Push und Pub/Sub

> **Status:** ersetzt durch Spec 023 · Stand 2026-12-01  
> Die Ausgabeseite liegt beim Kartenverteiler ([Spec 023](../023-kartenverteiler/spec.md)); Themen-Abos entfallen, die Matrix kennt nur noch `heute` ([Spec 041](../041-nur-heute/spec.md)).

> **Ersetzt durch [Spec 023 (Kartenverteiler)](../023-kartenverteiler/spec.md)** für die Ausgabeseite (Registry, Schlüssel je Gerät, Verteilung, Push und Pull, Abgleich). Übernommen und dort umgesetzt: FR-001–003, 010, 017–020, 022, 023, 028; Themen-Abos sind durch die Matrix ersetzt. Ingest (FR-024, FR-025) bleibt bei pocket-server bzw. Spec 002. Übersicht: Abschnitt „Was übernommen und was ersetzt wird“ in Spec 023.

**Feature Branch**: `004-device-gateway-push` (Spec-Ordner; ob ein eigener Branch entsteht, entscheidet die Umsetzung)

**Created**: 2026-11-28

**Status**: Spec geklärt (2026-11-28), bereit für `/speckit-plan`

**Input**: Wunsch des Nutzers nach einem „Push-Pub/Sub-Broker“, mit dem sich verschiedene Geräte bedienen lassen. In `docs/vision.md` (3.2) und `docs/arc42/05-bausteinsicht.md` heißt dieser Baustein **Device-Gateway** mit den Teilen Ingest, Push, Registry und Adapter. Diese Spec beschreibt die Ausgabeseite (Registry, Verteilung, Push und Pull, Quittungen, Adapter) und den Bezug zum Eingang.

## Abgrenzung

| Baustein | Aufgabe | Spec |
| --- | --- | --- |
| **Device-Gateway** (diese Spec) | Kennt die Geräte des Nutzers, nimmt ihre Eingaben an und reicht sie an die Eingangs-Queue weiter, verteilt Ausgaben des Agenten an die passenden Geräte und quittiert die Zustellung. Hält nur **Gerätetoken**. | 004 |
| Eingangs-Queue | Speichert jede Eingabe dauerhaft, bevor ein Modell beteiligt ist; Zustände, Batches, Verlauf. | 002 |
| **Rechte- und Tool-Broker** | Hält die Tokens **externer Dienste**, entscheidet, welche Tools der Agent nutzen darf, protokolliert Tool-Aufrufe und fordert Bestätigungen an. | 005 |

Das Gateway ist also ein Broker für **Nachrichten zwischen Agent und Geräten**, nicht für Rechte oder Werkzeuge. Es ruft nie externe Dienste auf und kennt keine Dienst-Tokens. Fordert der Tool-Broker eine Bestätigung an, ist das für das Gateway eine gewöhnliche Ausgabe mit Auswahl; die Antwort des Nutzers kommt als gewöhnliche Eingabe zurück. Was mit ihr geschieht, regelt Spec 005.

## Ist-Stand (POC)

- Ein einziges, gemeinsames Token für alle Clients (Umgebungsvariable), keine Geräteliste.
- Der Agent schreibt Karten in eine einzige Liste mit fortlaufender Nummer. Jeder Client holt sie mit `GET /inbox?since=<Nummer>` ab und merkt sich den Cursor selbst.
- Es gibt keinen Push, keine Quittung, keine Fähigkeiten pro Gerät und nur ein Ausgabeformat (Karten-DSL).
- `tools/fake_playdate.py` testet Upload, Interaktion und das Abholen per Cursor.

## Clarifications

### Session 2026-11-28

- Wie wird ein Gerät angemeldet? → Zuerst per Befehl bzw. Concierge mit Token von Hand, später zusätzlich Kopplungscode im Dashboard (FR-004).
- Web-Push bei geschlossenem Browser? → Spätere Ausbaustufe; vorerst Push nur bei offener Seite (User Story 4).
- (aus Spec 006) Startprofil: Playdate, G1 und Web zeigen zuerst dieselbe Darstellung, 400×240, 1 Bit, tilemap-basiert.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Geräte registrieren und einzeln sperren (Priority: P1)

Der Nutzer betreibt mehrere Geräte: Web-Dashboard, Handy, Playdate, später E-Ink und Brille. Jedes Gerät bekommt ein eigenes Token und meldet, was es kann (Eingabe: Sprache, Text, Auswahl; Ausgabe: HTML, 1-Bit-Karte, Kurztext, Bild; Push-Kanal ja oder nein). Das Gateway führt dazu eine Geräteliste mit „zuletzt gesehen“. Geht ein Gerät verloren, sperrt der Nutzer genau dieses Token; die anderen Geräte laufen weiter.

**Why this priority**: Ohne Registry gibt es weder gezielte Verteilung noch Sperren einzelner Geräte. Alle weiteren Stories bauen darauf auf. Das gemeinsame POC-Token ist zudem das größte Sicherheitsrisiko, sobald mehr als ein Gerät im Spiel ist.

**Independent Test**: Zwei Geräte registrieren, beide rufen erfolgreich ab. Eines sperren: Es bekommt nur noch „nicht berechtigt“, das andere arbeitet unverändert. Die Geräteliste zeigt beide mit Fähigkeiten und Zeitpunkt des letzten Kontakts.

**Acceptance Scenarios**:

1. **Given** ein neues Gerät, **When** es registriert wird, **Then** erhält es ein eigenes Token, und die Geräteliste zeigt Name, Gerätetyp, Fähigkeiten und „noch nie gesehen“.
2. **Given** ein registriertes Gerät, **When** es eine Anfrage mit seinem Token stellt, **Then** wird „zuletzt gesehen“ aktualisiert.
3. **Given** ein gesperrtes Token, **When** das Gerät damit Eingaben schickt oder Ausgaben abholt, **Then** wird die Anfrage abgelehnt, und es wird nichts angenommen oder ausgeliefert.
4. **Given** ein Gerät meldet beim nächsten Kontakt geänderte Fähigkeiten, **When** neue Ausgaben verteilt werden, **Then** gelten die neuen Fähigkeiten.
5. **Given** eine Anfrage ohne oder mit unbekanntem Token, **When** sie eintrifft, **Then** wird sie abgelehnt, ohne zu verraten, ob es das Token einmal gab.

---

### User Story 2 - Ausgabe einmal erzeugen, auf allen passenden Geräten sehen (Priority: P1)

Der Agent erzeugt eine Ausgabe genau einmal im generischen Format (Titel, Kernaussage, Details, Auswahl, Tagesthemen; arc42 Kapitel 8). Das Gateway verteilt sie an alle Geräte, für die sie bestimmt ist: standardmäßig an alle aktiven Geräte, auf Wunsch nur an ein Thema (z. B. „Lagebild“, „Bestätigungen“) oder an ein einzelnes Gerät. Geräte abonnieren Themen. Jedes Gerät bekommt die Ausgabe in seinem Format: das Dashboard als HTML, der Playdate als 1-Bit-Karte nach Karten-DSL, die Brille als wenige Zeilen Text.

**Why this priority**: Das ist der eigentliche Wunsch „verschiedene Geräte bedienen“ und die Grundlage für Qualitätsziel 4 (neues Gerät ohne Änderung am Kern) und Prinzip II (dünner Client).

**Independent Test**: Ein Web-Gerät und ein Playdate-Gerät registrieren. Der Agent (Attrappe) erzeugt eine Ausgabe mit drei Auswahlpunkten. Das Web-Gerät erhält HTML, der Playdate eine gültige Karte mit denselben Auswahlpunkten. Der Agent wurde dafür nur einmal aufgerufen.

**Acceptance Scenarios**:

1. **Given** drei aktive Geräte mit unterschiedlichen Ausgabeformaten, **When** der Agent eine Ausgabe ohne Ziel erzeugt, **Then** erhält jedes Gerät genau eine Fassung in seinem Format.
2. **Given** eine Ausgabe für das Thema „Lagebild“, **When** nur das E-Ink-Gerät und das Dashboard dieses Thema abonniert haben, **Then** wird sie nur dorthin verteilt.
3. **Given** eine Ausgabe an ein einzelnes Gerät, **When** sie verteilt wird, **Then** sieht kein anderes Gerät sie.
4. **Given** eine Ausgabe, die für ein Format zu lang ist, **When** der Adapter sie umsetzt, **Then** wird sie nach den Regeln des Formats gekürzt (Karte: höchstens sechs Zeilen à 40 Zeichen, Details als Folgekarte; Kurztext: Kernaussage und Auswahl), und die Auswahlpunkte bleiben erhalten.
5. **Given** eine fehlerhafte oder unvollständige Ausgabe des Agenten, **When** das Gateway sie verteilt, **Then** wird daraus eine Textfassung, und kein Gerät und kein Adapter stürzt ab (Prinzip III).
6. **Given** ein Gerät mit einem Format, für das es keinen Adapter gibt, **When** eine Ausgabe verteilt wird, **Then** erhält es die Kurztext-Fassung, und das Gateway protokolliert den fehlenden Adapter.

---

### User Story 3 - Geräte ohne Push holen ab, ohne etwas zu verpassen (Priority: P1)

Der Playdate hat Netz nur bei geöffneter App und keinen Push-Kanal (arc42 Kapitel 2, ADR 3), ein E-Ink-Display holt sein Bild zyklisch. Solche Geräte holen ihre Ausgaben per Abruf mit Cursor („alles seit X“). Ausgaben, die eintreffen, während ein Gerät offline ist, bleiben für dieses Gerät aufbewahrt, bis es sie abgeholt und quittiert hat. Das bestehende Abrufverfahren des POC bleibt für den Playdate nutzbar.

**Why this priority**: Der Playdate ist das Leitgerät des Projekts. Qualitätsziel 5 verlangt, dass nichts verloren geht. Dies ist zugleich der Ist-Stand, der erhalten bleiben muss.

**Independent Test**: Mit `tools/fake_playdate.py` (bzw. einer Erweiterung) offline gehen, drei Ausgaben erzeugen lassen, wieder online gehen: Alle drei kommen in der richtigen Reihenfolge, keine doppelt in der Anzeige, und nach der Quittung liefert ein weiterer Abruf nichts Neues.

**Acceptance Scenarios**:

1. **Given** ein Pull-Gerät war offline, während drei Ausgaben für es entstanden, **When** es mit seinem letzten Cursor abruft, **Then** bekommt es alle drei in Entstehungsreihenfolge und einen neuen Cursor.
2. **Given** ein Abruf ging unterwegs verloren (Antwort nie angekommen), **When** das Gerät mit dem alten Cursor erneut abruft, **Then** bekommt es dieselben Ausgaben noch einmal mit denselben IDs.
3. **Given** mehr Ausgaben liegen bereit, als ein Abruf liefern darf, **When** das Gerät abruft, **Then** bekommt es die ältesten zuerst und den Hinweis, dass mehr da ist.
4. **Given** ein bestehender POC-Client ruft `/inbox?since=` wie bisher auf, **When** die neue Registry aktiv ist, **Then** funktioniert der Abruf weiter, sobald der Client ein gültiges Gerätetoken nutzt.
5. **Given** ein Gerät startet ohne gespeicherten Cursor (Neuinstallation), **When** es abruft, **Then** bekommt es die noch offenen Ausgaben für sich, nicht den gesamten Verlauf aller Geräte.

---

### User Story 4 - Dauerhaft verbundene Geräte bekommen Ausgaben sofort (Priority: P2)

Dashboard und Handy-Browser halten eine Verbindung zum Gateway. Neue Ausgaben erscheinen dort ohne Neuladen und ohne Abfragen im Takt. Bricht die Verbindung ab (Tunnel, Funkloch), baut das Gerät sie neu auf und erhält alles, was in der Zwischenzeit kam.

**Why this priority**: Macht die Bedienung angenehm und schnell, ist aber nicht nötig, damit nichts verloren geht; das leistet schon Story 3, auf die Push bei Abbruch zurückfällt.

**Independent Test**: Ein Testclient mit dauerhafter Verbindung empfängt eine neue Ausgabe innerhalb der Zielzeit. Verbindung trennen, zwei Ausgaben erzeugen, Verbindung neu aufbauen: Beide kommen nach, in Reihenfolge.

**Acceptance Scenarios**:

1. **Given** ein verbundenes Push-Gerät, **When** eine Ausgabe für es entsteht, **Then** erscheint sie dort ohne Zutun des Nutzers.
2. **Given** die Verbindung war unterbrochen, **When** das Gerät sich mit seinem letzten Cursor wieder verbindet, **Then** bekommt es alle verpassten Ausgaben, bevor neue folgen.
3. **Given** ein Push-Gerät ist gerade nicht verbunden, **When** eine Ausgabe entsteht, **Then** bleibt sie für das Gerät aufbewahrt wie bei einem Pull-Gerät.
4. **Given** das Handy hat den Browser geschlossen, **When** eine dringende Ausgabe (z. B. Bestätigung) entsteht, **Then** bekommt es in diesem Feature keine Benachrichtigung; die Ausgabe wartet und wird beim nächsten Öffnen nachgeliefert. Benachrichtigungen bei geschlossenem Browser (Web-Push über den Browser-Anbieter) sind eine spätere Ausbaustufe (geklärt am 2026-11-28).

---

### User Story 5 - Zustellung quittieren und nachvollziehen (Priority: P2)

Jedes Gerät quittiert, welche Ausgaben es erhalten hat. Das Gateway weiß damit pro Ausgabe und Gerät, ob sie zugestellt ist, und liefert unquittierte Ausgaben erneut. Wird eine Auswahl auf einem Gerät beantwortet (z. B. „Erledigt“ auf dem Playdate), gilt die Frage auf allen anderen Geräten als beantwortet und wird dort als erledigt markiert, statt ein zweites Mal beantwortet zu werden. Der Nutzer und der Concierge sehen in einer Übersicht, welche Ausgaben noch auf welchem Gerät offen sind.

**Why this priority**: Macht „mindestens einmal“ überprüfbar und verhindert doppelte Antworten auf Fragen, die auf mehreren Geräten gleichzeitig stehen. Für den ersten Nutzen reicht aber der Cursor aus Story 3.

**Independent Test**: Eine Ausgabe mit Auswahl an zwei Geräte verteilen, auf einem antworten: Das andere Gerät bekommt die Markierung „beantwortet“; die Antwort landet genau einmal in der Eingangs-Queue. Eine Ausgabe ohne Quittung wird nach erneutem Kontakt wieder ausgeliefert.

**Acceptance Scenarios**:

1. **Given** ein Gerät hat Ausgaben bis Cursor X quittiert, **When** es erneut abruft, **Then** bekommt es nichts bis einschließlich X noch einmal.
2. **Given** eine Ausgabe wurde zugestellt, aber nicht quittiert, **When** das Gerät sich wieder meldet, **Then** wird sie erneut geliefert, mit derselben ID, damit das Gerät Doppelte erkennt.
3. **Given** dieselbe Frage steht auf zwei Geräten, **When** auf beiden fast gleichzeitig geantwortet wird, **Then** zählt nur die erste Antwort; die zweite wird als „schon beantwortet“ quittiert.
4. **Given** eine Ausgabe ist für ein Gerät seit langer Zeit offen, **When** die Übersicht abgerufen wird, **Then** zeigt sie das Gerät, die Ausgabe und seit wann sie offen ist.

---

### User Story 6 - Eingaben aller Geräte gehen über denselben Eingang (Priority: P2)

Alle Geräte schicken Eingaben (Audio in Stücken, Text, Auswahl) an das Gateway. Es prüft das Gerätetoken, vermerkt, von welchem Gerät die Eingabe kommt, und legt sie in der Eingangs-Queue (Spec 002) ab. Das Gerät bekommt die Quittung „abgelegt“, sobald die Queue die Eingabe sicher gespeichert hat. Das Gateway selbst verarbeitet nichts inhaltlich.

**Why this priority**: Der Eingang existiert im POC bereits; neu ist nur die Zuordnung zum Gerät und die klare Übergabe an die Queue. Er hängt von Spec 002 ab.

**Independent Test**: Von zwei Geräten je eine Text-Eingabe senden: Beide stehen in der Queue mit der richtigen Geräte-Herkunft, beide Geräte bekommen „abgelegt“. Dieselbe Eingabe zweimal senden: Sie steht nur einmal in der Queue.

**Acceptance Scenarios**:

1. **Given** ein registriertes Gerät, **When** es eine Eingabe schickt, **Then** steht sie mit Geräte-Herkunft in der Eingangs-Queue, und das Gerät erhält die Quittung „abgelegt“.
2. **Given** dieselbe Eingabe (gleiche ID) kommt zweimal, **When** das Gateway sie annimmt, **Then** entsteht nur ein Eintrag, und beide Antworten sind „abgelegt“.
3. **Given** Agent pausiert oder Quota leer, **When** ein Gerät eine Eingabe schickt, **Then** wird sie trotzdem angenommen und quittiert (Qualitätsziel 1).
4. **Given** die Antwort auf eine Ausgabe kommt von einem anderen Gerät als dem, das die Eingabe ursprünglich schickte, **When** der Agent antwortet, **Then** wird die Folgeausgabe nach den normalen Regeln verteilt, nicht nur an das antwortende Gerät.

### Edge Cases

- **Gerät lange offline** (Playdate wochenlang in der Schublade): Ausgaben bleiben bis zur Aufbewahrungsgrenze erhalten. Danach bekommt das Gerät beim nächsten Abruf einen Hinweis „ältere Ausgaben verworfen“ statt einer stillen Lücke.
- **Gerät abmelden** statt sperren: Seine offenen Ausgaben werden verworfen, sein Token wird ungültig.
- **Token gesperrt, während ein Push-Gerät verbunden ist**: Die Verbindung wird beendet; weitere Ausgaben gehen nicht mehr an dieses Gerät.
- **Cursor aus der Zukunft oder unbekannt** (z. B. nach Datenverlust auf dem Server): Das Gerät bekommt die offenen Ausgaben für sich und einen gültigen Cursor, keinen Fehler.
- **Kein Gerät abonniert ein Thema**: Die Ausgabe bleibt im Verlauf erhalten und ist im Dashboard sichtbar; sie wird nicht verworfen.
- **Ausgabe veraltet** (z. B. eine Bestätigung, die inzwischen anderweitig beantwortet oder abgelaufen ist): Sie wird auf allen Geräten als erledigt markiert; Geräte, die sie noch nicht abgeholt haben, bekommen nur die erledigte Fassung.
- **Viele Ausgaben in kurzer Zeit** (Batch des Agenten): Reihenfolge pro Gerät bleibt die Entstehungsreihenfolge; ein Abruf liefert höchstens eine begrenzte Zahl, der Rest folgt.
- **Adapter schlägt für ein Gerät fehl**: Nur dieses Gerät bekommt die Textfassung; die anderen Geräte sind nicht betroffen.
- **Zwei Geräte mit demselben Namen**: Erlaubt; unterschieden wird über eine eindeutige Geräte-ID.
- **Uhrzeit des Geräts falsch**: Reihenfolge und Cursor hängen nie an der Geräteuhr.

## Requirements *(mandatory)*

### Functional Requirements

**Registry und Sicherheit**

- **FR-001**: Das Gateway MUSS eine Geräteliste führen mit eindeutiger Geräte-ID, Name, Gerätetyp, Fähigkeiten (Eingabe, Ausgabe, Push-Kanal), abonnierten Themen, Zeitpunkt der Registrierung und „zuletzt gesehen“.
- **FR-002**: Jedes Gerät MUSS ein eigenes Token erhalten. Tokens DÜRFEN nur bei der Registrierung einmal im Klartext sichtbar sein und MÜSSEN danach nur in nicht umkehrbarer Form gespeichert werden.
- **FR-003**: Ein Token MUSS einzeln widerrufbar sein; nach dem Widerruf MUSS jede Anfrage damit abgelehnt werden, auch bestehende Verbindungen.
- **FR-004**: Neue Geräte MÜSSEN über einen vom Nutzer kontrollierten Weg registriert werden (geklärt am 2026-11-28): zuerst per Befehl auf dem Server bzw. auf Zuruf an den Concierge, das Token wird von Hand ins Gerät übertragen. Sobald es ein angemeldetes Dashboard gibt, kommt ein Kopplungscode hinzu, den das Dashboard erzeugt und das neue Gerät einmalig eingibt. Gebaut wird zuerst der Befehl.
- **FR-005**: Geräte, Tokens und Themen DÜRFEN NICHT im Repo stehen; sie liegen ausschließlich im Datenbereich der Instanz (Prinzip I).
- **FR-006**: Das Gateway DARF keine Tokens externer Dienste halten und keine externen Dienste aufrufen; das ist Aufgabe des Rechte- und Tool-Brokers (Spec 005).

**Verteilung (Fan-out, Themen)**

- **FR-007**: Der Agent MUSS eine Ausgabe genau einmal im generischen Format übergeben; das Gateway MUSS sie ohne erneuten Agent-Aufruf an alle Zielgeräte verteilen.
- **FR-008**: Eine Ausgabe MUSS ein Ziel haben können: alle aktiven Geräte (Standard), ein oder mehrere Themen, oder ein einzelnes Gerät.
- **FR-009**: Geräte MÜSSEN Themen abonnieren und abbestellen können; ohne Angabe abonniert ein Gerät alle Themen.
- **FR-010**: Pro Gerät MUSS die Reihenfolge der Ausgaben der Entstehungsreihenfolge entsprechen.

**Adapter**

- **FR-011**: Für jedes Ausgabeformat MUSS es einen Adapter geben, der die generische Ansicht in dieses Format umsetzt; mindestens für HTML (Dashboard, Handy), 1-Bit-Karte nach Karten-DSL (Playdate, Web-Kartensimulator) und Kurztext (Brille, Rückfall).
- **FR-012**: Adapter MÜSSEN die Grenzen ihres Formats einhalten und dabei Auswahlpunkte erhalten (Qualitätsziel 2).
- **FR-013**: Fehlerhafte Ausgaben oder Adapterfehler MÜSSEN zu einer Textfassung führen, nie zu einem Absturz oder einer verlorenen Ausgabe.
- **FR-014**: Ein neues Gerät MUSS sich durch einen neuen Adapter und einen Registry-Eintrag anbinden lassen, ohne Änderungen an Agent, Queue oder anderen Adaptern (arc42 Kapitel 8, Anpassbarkeit).
- **FR-015**: Geräte DÜRFEN keine Logik zur Auswahl oder Umformung von Inhalten brauchen; sie zeigen nur an, was ihr Adapter liefert (Prinzip II).

**Zustellung, Push und Pull**

- **FR-016**: Die Zustellung MUSS mindestens einmal erfolgen: Jede Ausgabe bleibt für jedes Zielgerät aufbewahrt, bis dieses Gerät sie quittiert hat oder die Aufbewahrungsgrenze erreicht ist.
- **FR-017**: Jede Ausgabe MUSS eine stabile ID haben, damit Geräte erneute Zustellungen erkennen.
- **FR-018**: Geräte ohne Push-Kanal MÜSSEN ihre Ausgaben per Abruf mit Cursor holen können; der Abruf MUSS wiederholbar sein und eine begrenzte Menge pro Antwort liefern.
- **FR-019**: Das bestehende Abrufverfahren des POC (`/inbox?since=`) MUSS für Playdate und Web-Kartensimulator weiter funktionieren oder durch ein gleichwertiges ersetzt werden, das mit einer kleinen, dokumentierten Anpassung des Clients auskommt.
- **FR-020**: Geräte mit dauerhafter Verbindung MÜSSEN neue Ausgaben ohne Abfragen im Takt erhalten und nach einem Verbindungsabbruch ab ihrem letzten Cursor fortsetzen können.
- **FR-021**: Geräte MÜSSEN den Empfang quittieren können (einzeln oder „alles bis Cursor X“); das Gateway MUSS den Zustellstand pro Ausgabe und Gerät führen.
- **FR-022**: Eine Ausgabe mit Auswahl MUSS nach der ersten Antwort auf allen Geräten als beantwortet gelten; weitere Antworten darauf MÜSSEN als „schon beantwortet“ quittiert und nicht erneut an die Queue gegeben werden.
- **FR-023**: Ausgaben MÜSSEN eine Aufbewahrungsgrenze haben (Standard siehe Annahmen); wird sie für ein Gerät überschritten, MUSS das Gerät beim nächsten Kontakt einen Hinweis bekommen.

**Ingest**

- **FR-024**: Das Gateway MUSS der einzige Eingang für Geräte bleiben (Audio in Stücken, Text, Auswahl) und jede Eingabe mit Geräte-Herkunft an die Eingangs-Queue (Spec 002) übergeben.
- **FR-025**: Die Quittung „abgelegt“ an das Gerät DARF erst erfolgen, wenn die Queue die Eingabe dauerhaft gespeichert hat; doppelte Eingaben mit gleicher ID MÜSSEN idempotent behandelt werden (Prinzip III).

**Betrieb und Test**

- **FR-026**: Der Concierge und der Nutzer MÜSSEN eine Übersicht abrufen können: Geräte mit Status und „zuletzt gesehen“, offene Ausgaben je Gerät, gesperrte Tokens.
- **FR-027**: Das Gateway MUSS den Leerlauf respektieren: Verteilung, Push und Pull laufen ohne Modellaufrufe und wecken den Agenten nicht.
- **FR-028**: Alle Abläufe MÜSSEN lokal ohne echte Geräte testbar sein: mit Attrappe für den Agenten und Testclients für ein Pull-Gerät (`tools/fake_playdate.py`) und ein Push-Gerät (Prinzip V).

### Key Entities

- **Gerät**: Ein registrierter Endpunkt des Nutzers. Geräte-ID, Name, Gerätetyp, Fähigkeiten, Push-Kanal ja/nein, abonnierte Themen, Status (aktiv, gesperrt), registriert seit, zuletzt gesehen.
- **Gerätetoken**: Zugangsnachweis genau eines Geräts; gespeichert nur in nicht umkehrbarer Form; widerrufbar. Nicht zu verwechseln mit Tokens externer Dienste (Broker, Spec 005).
- **Fähigkeiten**: Eingabearten (Sprache, Text, Auswahl) und Ausgabeformate (HTML, 1-Bit-Karte, Kurztext, Bild) eines Geräts; bestimmen den Adapter.
- **Thema**: Benannter Kanal für Ausgaben (z. B. Lagebild, Tagesthemen, Bestätigungen, Projekt X). Geräte abonnieren Themen.
- **Ausgabe**: Eine generische Ansicht des Agenten mit stabiler ID, Ziel (alle, Themen, Gerät), Entstehungszeitpunkt, fortlaufender Position und Zustand (offen, beantwortet, erledigt).
- **Zustellung**: Verbindung aus Ausgabe und Gerät mit Stand (bereit, ausgeliefert, quittiert, verworfen) und Zeitpunkten.
- **Cursor**: Position eines Geräts im Strom seiner Ausgaben; vom Server vergeben, unabhängig von der Geräteuhr.
- **Adapter**: Umsetzung der generischen Ansicht in ein Ausgabeformat mit dessen Grenzen.
- **Eingabe**: Was ein Gerät schickt (Audio, Text, Auswahl), mit ID und Geräte-Herkunft; wird an die Eingangs-Queue (Spec 002) übergeben.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In einem Test mit einem Pull-Gerät, das während 100 Ausgaben zehnmal zufällig offline geht, kommen alle 100 Ausgaben an, in Reihenfolge, und jede wird dem Nutzer genau einmal angezeigt.
- **SC-002**: Eine neue Ausgabe erscheint auf einem verbundenen Push-Gerät in 95 % der Fälle innerhalb von 2 Sekunden nach ihrer Entstehung.
- **SC-003**: Ein Pull-Gerät sieht eine neue Ausgabe spätestens beim nächsten Abruf; ein Abruf ohne neue Ausgaben ist für den Nutzer nicht spürbar (unter 1 Sekunde im gleichen Netz).
- **SC-004**: Eine Ausgabe an fünf Geräte mit drei verschiedenen Formaten verursacht genau einen Agent-Aufruf.
- **SC-005**: Nach dem Sperren eines Tokens wird die nächste Anfrage dieses Geräts abgelehnt, eine bestehende Verbindung ist innerhalb von 5 Sekunden getrennt; alle anderen Geräte laufen ohne Unterbrechung weiter.
- **SC-006**: Ein neuer Gerätetyp lässt sich anbinden, indem nur ein Adapter ergänzt und ein Gerät registriert wird; die Tests der bestehenden Geräte bleiben unverändert grün.
- **SC-007**: Eine Frage, die auf zwei Geräten gleichzeitig beantwortet wird, erzeugt genau einen Eintrag in der Eingangs-Queue.
- **SC-008**: Der bestehende Playdate-Testclient läuft nach der Umstellung mit höchstens einer dokumentierten Anpassung (eigenes Gerätetoken) erfolgreich durch.

## Assumptions

- **Eine Person, wenige Geräte**: Ausgelegt auf einen Nutzer mit bis zu etwa zehn Geräten und einigen hundert Ausgaben pro Tag (Vision, Scope). Mehrbenutzerbetrieb ist ausgeschlossen.
- **Technik offen**: Ob die Verteilung eingebettet im Gateway (z. B. auf derselben Datenbank wie der POC) oder über einen eigenen Nachrichtendienst (z. B. NATS JetStream oder Redis Streams) läuft, entscheidet der Plan. Ausgangspunkt ist die Empfehlung aus `docs/vision.md` 3.3: klein und eingebettet starten, hinter einer Schnittstelle, die einen späteren Wechsel erlaubt. Die Wahl soll mit der Queue-Technik aus Spec 002 abgestimmt werden.
- **Push-Kanal**: Für Dashboard und Handy genügt zunächst eine dauerhafte Verbindung bei geöffneter Seite (in der Vision: WebSocket). Benachrichtigungen bei geschlossenem Browser siehe offene Frage in Story 4.
- **Aufbewahrung**: Unquittierte Ausgaben werden 30 Tage pro Gerät aufbewahrt, höchstens 500 je Gerät; danach werden die ältesten verworfen (mit Hinweis, FR-023). Der Verlauf aller Ausgaben fürs Dashboard bleibt davon unberührt.
- **Abrufgröße**: Ein Abruf liefert höchstens 20 Ausgaben, wie im POC.
- **Quittung** bedeutet „beim Gerät angekommen und gespeichert“, nicht „vom Nutzer gelesen“.
- **Erste Antwort gewinnt** bei Auswahl auf mehreren Geräten (FR-022).
- **Standardziel** einer Ausgabe ohne Angabe sind alle aktiven Geräte; Geräte ohne Themen-Angabe abonnieren alles.
- **Kurztext als Rückfall** für jedes Gerät ohne passenden Adapter.
- **Gemeinsames Startprofil** (Entscheidung vom 2026-11-28, siehe Spec 006): Playdate, Even Realities G1 und Web zeigen zuerst dieselbe Darstellung, 400×240 Pixel, 1 Bit, tilemap-basiert. Der erste Adapter ist daher dieses gemeinsame Kartenprofil; HTML-Dashboard und Kurztext folgen. Ein E-Ink-Adapter (Bild) und gerätespezifische Adapter für die G1 bleiben Erweiterungspunkte.
- **Wer die generische Ansicht erzeugt** (Concierge selbst oder Lagebild-Subagent, arc42 Kapitel 13) ist für das Gateway unerheblich; es nimmt Ausgaben vom Agenten über eine Schnittstelle entgegen.
- **Abhängigkeit zu Spec 002**: Der Ingest übergibt an die Eingangs-Queue und quittiert erst danach. Bis Spec 002 umgesetzt ist, bleibt der heutige Weg (Jobs-Tabelle) die Übergabestelle.
- **Abhängigkeit zu Spec 005**: Bestätigungsanfragen des Brokers sind für das Gateway normale Ausgaben im Thema „Bestätigungen“; Rechte und Bestätigungslogik liegen beim Broker.
- **Netz**: Erreichbarkeit nur über HTTPS hinter dem Reverse Proxy bzw. Tailscale (ADR 20); das Gateway öffnet keine weiteren Ports nach außen.

## Offene Fragen

- Registrierung neuer Geräte (FR-004): Befehl auf dem Server, Kopplungscode vom Dashboard oder beides?
- Benachrichtigungen bei geschlossenem Browser aufs Handy (Story 4, Szenario 4): Teil dieser Spec oder spätere Ausbaustufe? Web-Push läuft über die Server des Browser-Anbieters; Inhalte müssten dann knapp oder ohne persönliche Details sein.
- Technikwahl der Verteilung (eingebettet vs. eigener Nachrichtendienst): bewusst im Plan zu entscheiden, gemeinsam mit Spec 002.
- Kann die MentraOS-Miniapp direkt eine dauerhafte Verbindung zum Gateway halten (arc42 Kapitel 13)? Betrifft nur den späteren Brillen-Adapter.

## Betroffene arc42-Kapitel

| Kapitel | Was sich ändert |
| --- | --- |
| 1 Einführung und Ziele | Qualitätsziele 4 (Anpassbar) und 5 (Offline-Robustheit) werden hier konkret; ggf. Messgrößen aus SC-001/SC-006 übernehmen |
| 2 Randbedingungen | Keine Änderung; Playdate ohne Push bleibt Grundlage für den Pull-Weg |
| 3 Kontextabgrenzung | Ggf. Browser-Push-Dienst als externer Nachbar, falls Web-Push in den Scope kommt |
| 5 Bausteinsicht | Device-Gateway intern: Registry, Themen/Fan-out, Zustellspeicher, Push- und Pull-Endpunkte, Adapter; POC-Tabelle „Server“ (Inbox, Card-Service) anpassen |
| 6 Laufzeitsicht | Neues Szenario „Ausgabe an mehrere Geräte mit Offline-Gerät und Quittung“; Szenarien B und C um Geräte-Token und Quittung ergänzen |
| 7 Verteilungssicht | Ob ein zusätzlicher Dienst für die Verteilung läuft (abhängig von der Technikwahl) |
| 8 Querschnittliche Konzepte | Generische Ansicht (Ziel, Themen, Zustände), Anpassbarkeit (neues Gerät), Sicherheit (Token pro Gerät, gehasht, widerrufbar) |
| 9 Architekturentscheidungen | ADR 3 und 11 präzisieren; neue ADR zu Zustellsemantik (mindestens einmal, Quittung) und zur Technikwahl |
| 11 Risiken | Wachsende Rückstände bei lange offline Geräten; Push-Verbindungen hinter Proxy/Tunnel |
| 12 Meilensteine | Ausbaustufe 5 „Queue, Gateway und Lagebild“: Registry und Push als Teilschritte |
| 13 Offene Fragen | Registrierung, Web-Push, Technikwahl der Verteilung |
