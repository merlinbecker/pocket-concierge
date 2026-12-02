# Feature Specification: Eingangs-Queue

> **Status:** ersetzt durch Spec 024 · Stand 2026-12-01  
> Die Anforderungen leben im eigenen Dienst mit Triage aus [Spec 024](../024-eingangs-queue-triage/spec.md) weiter (`prepared` heißt dort `triaged`).

**Feature Branch**: `002-eingangs-queue` (Branch wählt der Nutzer; Spec-Ordner und Branch sind unabhängig)

**Created**: 2026-11-28

**Status**: Spec geklärt (2026-11-28); umgesetzt als eigener Dienst mit Triage in [Spec 024](../024-eingangs-queue-triage/spec.md) (2026-11-30, `prepared` heißt dort `triaged`)

**Input**: `docs/vision.md` Abschnitt 3.3 „Eingangs-Queue“ und Backlog-Eintrag „Eingangs-Queue: dauerhaftes Ablegen, Zustände, Batches“. Auftrag: Jede Eingabe wird dauerhaft abgelegt, bevor ein Modell beteiligt ist. Quittung „abgelegt“ sofort. Zustandsmodell `received → transcribed → prepared → queued → in_progress → done/parked/error` mit Verlauf. Abarbeitung in Batches, nach Projekt bzw. Thema gruppiert. Idempotenz. Wiederaufnahme nach Neustart. Schnittstellen zu Quota-Management (Spec 003) und Device-Gateway (Spec 004), Bezug zum heutigen Inbox-Mechanismus der Rollen.

## Ausgangslage

Der heutige Server hält Aufträge in einer einfachen Tabelle `jobs` mit den Zuständen `uploading`, `transcribing`, `queued`, `running`, `done` und `error`. Ein einzelner Worker holt immer genau einen Auftrag, den ältesten, und arbeitet ihn ab. Nach einem Neustart werden laufende Aufträge wieder auf `queued` gesetzt. Es gibt keinen Verlauf der Zustandswechsel, keine Batches, keine Gruppierung, keinen Zustand für Wartendes (`parked`) und keine Priorität. Ein erneut eingereichter Text überschreibt einen bestehenden Eintrag mit gleicher ID, statt ihn zu erkennen.

Zwischen den Rollen läuft die Arbeit über Inbox-Dateien (`docs/rollen.md`, Inbox-Protokoll) mit Absender, Empfänger, Priorität, `reply_to` und den Ordnern `done/` und `parked/`. Das Protokoll sieht vor, dass die Eingangs-Queue diese Dateien später ersetzt, ohne die Felder zu ändern.

## Clarifications

### Session 2026-11-28

- Ersetzt die Queue auch die Inboxen zwischen den Rollen? → Nein. In diesem Feature nur der Eingang von Geräten bis zum Concierge; die Rollen-Inboxen bleiben Dateien (FR-023).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ablegen geht immer, Quittung sofort (Priority: P1)

Der Nutzer spricht oder tippt unterwegs eine Idee. Das Gerät bekommt sofort die Quittung „abgelegt“, egal ob der Agent gerade arbeitet, die Quota leer ist, die Transkription noch läuft oder der Agent gar nicht läuft. Die Eingabe ist ab diesem Moment sicher gespeichert und geht auch bei einem Absturz nicht mehr verloren.

**Why this priority**: Das ist das Versprechen „Ideen abladen, später abarbeiten“. Ohne sicheres Ablegen ist alles andere wertlos.

**Independent Test**: Agent abschalten bzw. mit leerer Quota simulieren, eine Text- und eine Spracheingabe einreichen, Server sofort danach hart beenden und neu starten. Beide Einträge sind vorhanden, beide Geräte haben „abgelegt“ erhalten.

**Acceptance Scenarios**:

1. **Given** der Agent läuft nicht, **When** ein Gerät einen Text einreicht, **Then** bekommt es innerhalb von 1 Sekunde die Quittung „abgelegt“ mit der Eintrags-ID, und der Eintrag steht im Zustand `prepared` oder `queued`.
2. **Given** eine fertig hochgeladene Aufnahme, **When** das Gerät den Upload abschließt, **Then** steht der Eintrag im Zustand `received` und das Gerät hat „abgelegt“ erhalten, bevor die Transkription beginnt.
3. **Given** ein Eintrag wurde quittiert, **When** der Server unmittelbar danach abstürzt, **Then** ist der Eintrag nach dem Neustart unverändert vorhanden.
4. **Given** die Quota ist leer, **When** neue Eingaben kommen, **Then** werden sie normal abgelegt und quittiert; die Quittung darf den Hinweis „wird nach dem Reset bearbeitet“ tragen.

---

### User Story 2 - Nachvollziehbarer Zustand und Verlauf (Priority: P1)

Jeder Eintrag durchläuft feste Zustände: `received → transcribed → prepared → queued → in_progress → done`, oder er landet in `parked` (wartet auf Rückfrage, Bestätigung oder Quota-Reset) bzw. `error`. Jeder Wechsel wird mit Zeitpunkt, Grund und Auslöser festgehalten. Gerät, Concierge und Dashboard können den aktuellen Zustand und den Verlauf eines Eintrags abfragen. Erledigte Einträge bleiben erhalten.

**Why this priority**: Ohne sauberes Zustandsmodell sind Wiederaufnahme, Parken bei leerer Quota und Nachtwartung nicht umsetzbar. Der Verlauf ist die Grundlage für Dashboard und Tagesrückblick.

**Independent Test**: Einen Eintrag mit dem Echo-Agenten vollständig durchlaufen lassen und den Verlauf abfragen: alle Zustände in richtiger Reihenfolge mit Zeitpunkten. Einen unerlaubten Wechsel (z. B. `done → in_progress`) versuchen: wird abgelehnt.

**Acceptance Scenarios**:

1. **Given** eine Spracheingabe, **When** sie vollständig bearbeitet ist, **Then** enthält ihr Verlauf `received`, `transcribed`, `prepared`, `queued`, `in_progress`, `done` mit aufsteigenden Zeitpunkten.
2. **Given** eine Texteingabe, **When** sie abgelegt wird, **Then** überspringt sie `transcribed` und beginnt mit `received → prepared`.
3. **Given** ein Eintrag in `in_progress`, **When** der Agent eine Rückfrage an den Nutzer stellt, **Then** geht der Eintrag nach `parked` mit dem Grund „Rückfrage“; kommt die Antwort, geht er nach `queued`.
4. **Given** ein Eintrag in `done`, **When** jemand ihn erneut auf `in_progress` setzen will, **Then** wird das abgelehnt; erneute Bearbeitung geht nur als neuer Eintrag mit Bezug auf den alten.
5. **Given** ein Eintrag in `error`, **When** der Concierge oder die automatische Wiederholung ihn neu einreiht, **Then** geht er nach `queued`, und der Verlauf zeigt Fehler und Wiederholung.

---

### User Story 3 - Idempotent: Doppeltes Senden schadet nicht (Priority: P1)

Geräte mit schlechtem Netz senden dieselbe Eingabe oft mehrmals, weil die Quittung nicht ankam. Jede Eingabe trägt eine vom Gerät vergebene ID. Kommt dieselbe ID erneut, entsteht kein zweiter Eintrag und keine zweite Bearbeitung; das Gerät bekommt die Quittung mit dem aktuellen Zustand.

**Why this priority**: Store-and-forward ist Grundprinzip (Verfassung, Prinzip III). Doppelte Bearbeitung kostet Quota und erzeugt doppelte To-dos oder Mails.

**Independent Test**: Dieselbe Eingabe fünfmal mit gleicher ID senden, auch nachdem sie schon `done` ist: genau ein Eintrag, genau eine Bearbeitung, jede Antwort nennt denselben Eintrag und seinen aktuellen Zustand.

**Acceptance Scenarios**:

1. **Given** ein Eintrag mit ID X existiert, **When** ein Gerät erneut eine Eingabe mit ID X sendet, **Then** bleibt der bestehende Eintrag unverändert und das Gerät bekommt „abgelegt“ mit dem aktuellen Zustand.
2. **Given** ein Eintrag mit ID X existiert, **When** unter ID X ein abweichender Inhalt kommt, **Then** wird die Eingabe abgelehnt und protokolliert, der bestehende Eintrag bleibt unverändert.
3. **Given** der Upload-Abschluss einer Aufnahme kommt doppelt, **When** die Transkription bereits läuft oder fertig ist, **Then** wird keine zweite Transkription gestartet.

---

### User Story 4 - Wiederaufnahme nach Neustart (Priority: P1)

Nach einem Absturz, einem Neustart des Dienstes oder einem Reboot im Wartungsfenster läuft die Queue dort weiter, wo sie war. Unterbrochene Schritte (Transkription, Aufbereitung, Bearbeitung) werden wieder aufgenommen, ohne dass Einträge verloren gehen oder hängen bleiben.

**Why this priority**: Der Server startet planmäßig nachts neu (Spec 001). Ohne Wiederaufnahme ginge dabei Arbeit verloren.

**Independent Test**: Je einen Eintrag in `received`, `transcribed`, `prepared`, `queued` und `in_progress` anlegen, Dienst hart beenden und neu starten. Alle laufen bis `done` durch; der vorher unterbrochene Eintrag ist im Verlauf als „wieder aufgenommen“ markiert.

**Acceptance Scenarios**:

1. **Given** ein Eintrag stand beim Absturz in `in_progress`, **When** der Dienst neu startet, **Then** geht er nach `queued` mit dem Grund „Wiederaufnahme nach Neustart“, und der Versuchszähler steigt.
2. **Given** ein Eintrag stand in `received` (Transkription unterbrochen), **When** der Dienst neu startet, **Then** wird die Transkription erneut gestartet.
3. **Given** ein Eintrag wurde schon dreimal durch Neustarts unterbrochen, **When** er erneut unterbrochen wird, **Then** geht er nach `error` mit dem Grund „wiederholt unterbrochen“, statt endlos zu laufen.
4. **Given** Einträge in `parked` oder `done`, **When** der Dienst neu startet, **Then** bleiben sie unverändert.

---

### User Story 5 - Batches nach Projekt und Thema (Priority: P2)

Statt jeden Eintrag einzeln zu bearbeiten, holt sich der Concierge (Main-Agent) mehrere wartende Einträge auf einmal, nach Projekt bzw. Thema gruppiert, und bearbeitet zusammengehörige Einträge in einem Durchgang. Dringende Einträge werden vor dem nächsten Batch gezogen. Kurz nacheinander gesprochene Ideen werden gesammelt, statt jede sofort einen eigenen Durchgang auszulösen.

**Why this priority**: Spart Kontext und Quota, ist aber erst sinnvoll, wenn Ablegen, Zustände und Wiederaufnahme stehen. Bis dahin bleibt die heutige Einzelbearbeitung ein gültiger Sonderfall (Batch-Größe 1).

**Independent Test**: Mit dem Echo-Agenten sechs Einträge zu zwei Themen innerhalb weniger Sekunden ablegen: Der Agent erhält einen Batch mit zwei Gruppen statt sechs Einzelaufrufen. Einen dringenden Eintrag zusätzlich ablegen: Er kommt im nächsten Batch zuerst bzw. allein, auch wenn ältere Einträge warten.

**Acceptance Scenarios**:

1. **Given** fünf Einträge zum Thema „To-dos“ und drei zum Projekt „Pocket Concierge“ warten, **When** ein Batch gezogen wird, **Then** enthält er höchstens die maximale Batch-Größe an Einträgen, nach Gruppe geordnet, innerhalb einer Gruppe nach Eingangszeit.
2. **Given** ein dringender Eintrag kommt, **When** gerade kein Batch läuft, **Then** startet die Bearbeitung ohne Sammelfenster.
3. **Given** ein dringender Eintrag kommt, **When** gerade ein Batch läuft, **Then** wird er vor allen nicht dringenden Einträgen in den nächsten Batch gezogen.
4. **Given** ein Eintrag ohne erkanntes Projekt oder Thema, **When** ein Batch gezogen wird, **Then** landet er in der Gruppe „Allgemein“ und wird nicht zurückgehalten.
5. **Given** ein Batch mit mehreren Einträgen, **When** einer davon scheitert, **Then** geht nur dieser nach `error` bzw. `parked`; die anderen werden einzeln auf `done` gesetzt.

---

### User Story 6 - Parken bei leerer Quota, weiter nach dem Reset (Priority: P2)

Ist die Quota leer, bricht der Concierge nicht mit Fehlern ab. Laufende und gezogene, noch nicht erledigte Einträge gehen nach `parked` mit dem Grund „Quota“. Neue Einträge werden weiter abgelegt, aber nicht gezogen. Meldet das Quota-Management (Spec 003) den Reset, gehen alle wegen Quota geparkten Einträge zurück nach `queued`, dringende zuerst.

**Why this priority**: Kernregel aus den Betriebsmodi („Quota leer“), hängt aber von Spec 003 ab.

**Independent Test**: Mit einer Attrappe für das Quota-Signal „leer“ melden: laufender Batch wird geparkt, keine Bearbeitung startet, neue Eingaben werden quittiert. „Reset“ melden: Geparkte laufen in richtiger Reihenfolge durch.

**Acceptance Scenarios**:

1. **Given** ein Batch mit vier Einträgen läuft, zwei sind `done`, **When** die Quota leer gemeldet wird, **Then** gehen die beiden offenen nach `parked` (Grund „Quota“), die erledigten bleiben `done`.
2. **Given** die Quota ist leer, **When** neue Einträge kommen, **Then** bleiben sie in `queued`, und es wird kein Batch gezogen und keine Sitzung geweckt.
3. **Given** wegen Quota geparkte und wegen Rückfrage geparkte Einträge, **When** der Reset gemeldet wird, **Then** gehen nur die Quota-geparkten nach `queued`; die mit Rückfrage warten weiter.

---

### User Story 7 - Überblick für Concierge und Dashboard (Priority: P3)

Der Concierge und später das Dashboard sehen auf einen Blick, wie viele Einträge in welchem Zustand sind, was geparkt ist und warum, was fehlgeschlagen ist und was heute erledigt wurde. Die Nachtwartung liest daraus den Tagesverlauf. Der Concierge kann geparkte oder fehlgeschlagene Einträge per Befehl neu einreihen.

**Why this priority**: Komfort und Grundlage für Lagebild und Nachtwartung, nicht für den Kernablauf nötig.

**Independent Test**: Einträge in verschiedenen Zuständen anlegen, Übersicht abrufen: Anzahl je Zustand, Gründe für `parked` und `error`, Liste der heute erledigten Einträge stimmen.

**Acceptance Scenarios**:

1. **Given** Einträge in allen Zuständen, **When** der Concierge die Übersicht abruft, **Then** sieht er die Anzahl je Zustand und je Gruppe sowie Grund und Alter jedes geparkten und fehlgeschlagenen Eintrags.
2. **Given** ein Eintrag in `error`, **When** der Concierge ihn neu einreiht, **Then** geht er nach `queued`, und der Verlauf nennt den Concierge als Auslöser.
3. **Given** die Nachtwartung läuft, **When** sie den Tagesverlauf abfragt, **Then** erhält sie alle Einträge, die seit der letzten Nachtwartung einen Zustand gewechselt haben.

### Edge Cases

- **Leere oder unverständliche Aufnahme**: Transkription liefert nichts. Eintrag geht nach `error` mit Grund „nichts verstanden“, das Gerät bekommt eine entsprechende Rückmeldung. Die Aufnahme bleibt erhalten, damit sie mit einem anderen Provider erneut transkribiert werden kann.
- **Transkription schlägt fehl** (Provider nicht erreichbar): Eintrag bleibt in `received`, Wiederholung mit wachsendem Abstand; nach der letzten Wiederholung `error`.
- **Aufbereitung scheitert**: Eintrag bleibt `transcribed`, wird wiederholt; als Rückfall geht der unbereinigte Text als `prepared` in die Gruppe „Allgemein“, damit nichts hängen bleibt.
- **Unvollständiger Upload**: Ein Upload, der nie abgeschlossen wird, ist noch kein Eintrag der Queue. Er gehört zum Ingest des Gateways (Spec 004) und wird dort aufgeräumt.
- **Agent-Ausgabe ungültig**: Der Eintrag gilt trotzdem als bearbeitet (`done`), die Ausgabe wird als Textkarte zugestellt (Verfassung, Prinzip III). Nur ein Abbruch ohne Ergebnis führt zu `error`.
- **Interaktion auf einen alten Eintrag** (Auswahl auf einer Karte): Sie wird ein neuer Eintrag mit Bezug auf den ursprünglichen. Ist der ursprüngliche wegen Rückfrage geparkt, löst die Antwort dessen Rückkehr nach `queued` aus.
- **Sehr viele wartende Einträge** (z. B. nach mehreren Tagen leerer Quota): Abarbeitung strikt in Batches, dringende zuerst, keine Sammelaufrufe über die maximale Batch-Größe hinaus.
- **Uhrzeit springt** (Zeitumstellung, Uhrkorrektur): Reihenfolge innerhalb der Queue richtet sich nach Eingangsreihenfolge, nicht allein nach der Uhrzeit.
- **Speicher voll**: Ablegen schlägt fehl. Das Gerät bekommt keine Quittung „abgelegt“, sondern einen Fehler, und behält die Eingabe in seiner Outbox. Lieber kein „abgelegt“ als ein falsches.
- **Bearbeitung hängt**: Ein Eintrag ist länger als die maximale Bearbeitungszeit in `in_progress`. Er geht nach `error` mit Grund „Zeitüberschreitung“ und wird nach den normalen Regeln wiederholt.
- **Wartungsfenster**: Ein Neustart der Rolle oder ein Reboot (Spec 001) wird wie ein Absturz behandelt (User Story 4). Die Queue muss dafür nicht gesondert benachrichtigt werden.

## Requirements *(mandatory)*

### Functional Requirements

**Ablegen und Quittung**

- **FR-001**: Das System MUSS jede Eingabe (Sprache, Text, Interaktion) dauerhaft speichern, bevor ein Modell (Transkription, Aufbereitung, Agent) daran beteiligt ist.
- **FR-002**: Das System MUSS dem einreichenden Gerät die Quittung „abgelegt“ mit Eintrags-ID und Zustand erst dann geben, wenn die Eingabe dauerhaft gespeichert ist, und unabhängig davon, ob Agent, Transkription oder Quota verfügbar sind.
- **FR-003**: Das System MUSS je Eintrag mindestens festhalten: ID, Art (Sprache, Text, Interaktion), Herkunft (Gerät bzw. Absender), Eingangszeit, Rohinhalt bzw. Verweis auf die Aufnahme, Priorität (normal, dringend), Zuständigkeit (Empfänger), Antwortziel, Projekt bzw. Thema, optionalen Bezug auf einen anderen Eintrag, aktuellen Zustand und Versuchszähler.

**Zustände und Verlauf**

- **FR-004**: Das System MUSS die Zustände `received`, `transcribed`, `prepared`, `queued`, `in_progress`, `done`, `parked` und `error` kennen und nur die Übergänge aus `docs/arc42/05-bausteinsicht.md` („Zustände eines Queue-Eintrags“) zulassen. Zusätzlich erlaubt: `received → error` und `transcribed → error` (Transkription bzw. Aufbereitung endgültig gescheitert), `queued → parked` (Quota leer, bevor der Eintrag gezogen wurde, wenn Spec 003 das verlangt) und `parked → error` bzw. Abbruch durch den Concierge.
- **FR-005**: Das System MUSS jeden Zustandswechsel mit Zeitpunkt, vorherigem und neuem Zustand, Grund und Auslöser (Gerät, Intake, Agent, Quota-Management, Concierge, Neustart) unveränderlich im Verlauf festhalten.
- **FR-006**: Geparkte Einträge MÜSSEN einen Grund tragen: „Rückfrage“, „Bestätigung“ oder „Quota“. Nur das passende Ereignis (Antwort, Bestätigung, Quota-Reset) oder der Concierge DARF sie nach `queued` zurückholen.
- **FR-007**: Erledigte und fehlgeschlagene Einträge MÜSSEN samt Verlauf erhalten bleiben; eine Löschung oder Bereinigung ist nicht Teil dieses Features.

**Idempotenz**

- **FR-008**: Das System MUSS eine erneut gesendete Eingabe mit bereits bekannter ID als Wiederholung erkennen: kein neuer Eintrag, keine erneute Bearbeitung, Antwort mit dem aktuellen Zustand.
- **FR-009**: Das System MUSS eine Eingabe mit bekannter ID, aber abweichendem Inhalt ablehnen und den bestehenden Eintrag unverändert lassen.
- **FR-010**: Jeder Verarbeitungsschritt (Transkription, Aufbereitung, Bearbeitung) MUSS für denselben Eintrag mehrfach ausgelöst werden können, ohne dass ein Ergebnis doppelt entsteht oder ein späterer Zustand zurückgesetzt wird.

**Abarbeitung in Batches**

- **FR-011**: Das System MUSS dem Agenten wartende Einträge (`queued`) als Batch übergeben: höchstens die maximale Batch-Größe, gruppiert nach Projekt bzw. Thema, innerhalb einer Gruppe in Eingangsreihenfolge. Einträge ohne Gruppe kommen in „Allgemein“.
- **FR-012**: Das System MUSS nach einem neuen nicht dringenden Eintrag ein Sammelfenster abwarten, bevor es einen Batch zieht; jeder weitere Eintrag im Fenster verlängert es nicht über eine Höchstdauer hinaus.
- **FR-013**: Dringende Einträge MÜSSEN vor allen nicht dringenden in den nächsten Batch gezogen werden und DÜRFEN das Sammelfenster überspringen.
- **FR-014**: Das System MUSS den Ausgang jedes Eintrags eines Batches einzeln festhalten (`done`, `parked`, `error`); ein Fehler eines Eintrags DARF die anderen nicht zurücksetzen.
- **FR-015**: Es DARF zu jedem Zeitpunkt höchstens ein Batch für denselben Empfänger in Bearbeitung sein; ein Eintrag DARF nie in zwei Batches gleichzeitig stehen.
- **FR-016**: Das System MUSS bei leerer Queue ohne Modellaufruf und ohne Wecken einer Sitzung auskommen (Betriebsmodus „Leerlauf“).

**Fehler und Wiederaufnahme**

- **FR-017**: Das System MUSS nach einem Neustart alle Einträge in `in_progress` mit Grund „Wiederaufnahme nach Neustart“ nach `queued` zurücksetzen und unterbrochene Transkriptionen und Aufbereitungen (`received`, `transcribed`) erneut anstoßen.
- **FR-018**: Fehlgeschlagene Schritte MÜSSEN automatisch mit wachsendem Abstand wiederholt werden, bis zur Höchstzahl an Versuchen; danach bleibt der Eintrag in `error` und ist in der Übersicht sichtbar. Unterbrechungen durch Neustart zählen als Versuch.
- **FR-019**: Ein Eintrag, der länger als die maximale Bearbeitungszeit in `in_progress` steht, MUSS als Zeitüberschreitung nach `error` gehen.

**Schnittstellen**

- **FR-020** (Quota-Management, Spec 003): Die Queue MUSS ein Signal „Quota leer“ annehmen und dann keine Batches mehr ziehen, offene Einträge des laufenden Batches nach `parked` (Grund „Quota“) setzen und keine Sitzung wecken. Beim Signal „Quota-Reset“ MUSS sie die Quota-geparkten Einträge nach `queued` holen, dringende zuerst. Wie Quota-Stand und Reset-Zeit ermittelt werden, regelt Spec 003.
- **FR-021** (Device-Gateway, Spec 004): Die Queue MUSS dem Gateway eine Operation „ablegen“ bieten, die eine fertige Eingabe mit Geräte-ID annimmt und Quittung bzw. Fehler liefert, sowie eine Abfrage des Zustands eines Eintrags. Chunked Upload, Gerätetoken, Registry und Zustellung von Ausgaben bleiben im Gateway.
- **FR-022** (Intake): Transkription und Aufbereitung MÜSSEN ihre Ergebnisse in den Eintrag zurückschreiben (Transkript, bereinigte Anweisung, Projekt bzw. Thema, Dringlichkeit) und den Zustand weiterschalten. Sie haben keinen anderen Zugriff als auf die Queue.
- **FR-023** (Inbox der Rollen): Die Felder eines Eintrags MÜSSEN sich verlustfrei auf das Inbox-Protokoll der Rollen abbilden lassen (`id`, `from`, `to`, `created`, `priority`, `reply_to`, Inhalt) und umgekehrt; `inbox/done/` entspricht `done`, `inbox/parked/` entspricht `parked`. Umfang (geklärt am 2026-11-28): Die Queue übernimmt in diesem Feature nur den Eingang von Geräten bis zum Concierge. Die Inboxen zwischen den Rollen bleiben Dateien; die Abbildung oben stellt sicher, dass sie später ohne Verlust übernommen werden können.

**Überblick und Bedienung**

- **FR-024**: Concierge und Dashboard MÜSSEN eine Übersicht abrufen können: Anzahl je Zustand und Gruppe, geparkte und fehlgeschlagene Einträge mit Grund und Alter, erledigte Einträge eines Zeitraums.
- **FR-025**: Der Concierge MUSS geparkte und fehlgeschlagene Einträge per Befehl neu einreihen oder abbrechen können; der Verlauf nennt ihn als Auslöser.
- **FR-026**: Die Nachtwartung MUSS alle Einträge abfragen können, die seit einem Zeitpunkt den Zustand gewechselt haben.

**Betrieb und Test**

- **FR-027**: Batch-Größe, Sammelfenster, Höchstdauer des Sammelfensters, Höchstzahl der Versuche und maximale Bearbeitungszeit MÜSSEN über die Instanz-Konfiguration einstellbar sein und vernünftige Standardwerte haben (siehe Annahmen).
- **FR-028**: Die Queue MUSS hinter einer kleinen, festen Schnittstelle liegen (ablegen, Zustand wechseln, Batch ziehen, abfragen), sodass die Speichertechnik später ohne Änderung an Gateway, Intake oder Agent getauscht werden kann.
- **FR-029**: Der gesamte Ablauf MUSS lokal ohne echten Agenten, ohne echte Transkription und ohne echte Quota-Erkennung testbar sein (Echo-Agent und Attrappen, Verfassung Prinzip V), einschließlich harter Abbrüche zur Prüfung der Wiederaufnahme.
- **FR-030**: Bestehende Clients (Web-Kartensimulator, Playdate-Prototyp, `tools/fake_playdate.py`) MÜSSEN ohne Änderung weiter funktionieren; vorhandene Einträge der heutigen Tabelle MÜSSEN übernommen werden (`uploading` bleibt Sache des Ingest, `transcribing` → `received`, `running` → `queued`, sonst gleichnamig).

### Key Entities

- **Eintrag**: Eine Eingabe von Gerät, Nutzer oder Rolle. Trägt ID (vom Absender vergeben, eindeutig), Art, Herkunft, Empfänger, Antwortziel, Priorität, Eingangszeit und -reihenfolge, Rohinhalt bzw. Verweis auf die Aufnahme, Transkript, aufbereitete Anweisung, Projekt bzw. Thema, Bezug auf einen anderen Eintrag, Zustand, Park-Grund, Versuchszähler und Verweis auf das Ergebnis (z. B. erzeugte Karten).
- **Zustandswechsel (Verlauf)**: Unveränderlicher Eintrag je Wechsel: Eintrag, Zeitpunkt, alter und neuer Zustand, Grund, Auslöser.
- **Batch**: Eine Menge von Einträgen, die zusammen an den Agenten gehen. Hat eine eigene ID, Startzeit, Empfänger und die enthaltenen Einträge in Gruppen. Ein Eintrag gehört zu höchstens einem laufenden Batch.
- **Gruppe**: Projekt oder Thema, nach dem Einträge im Batch zusammengefasst werden; „Allgemein“ für Einträge ohne Zuordnung.
- **Quota-Zustand**: Von Spec 003 gelieferter Zustand „verfügbar“ oder „leer bis Reset“. Die Queue liest ihn nur.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 99 % der Eingaben erhalten die Quittung „abgelegt“ innerhalb von 1 Sekunde nach vollständigem Eingang, auch bei leerer Quota oder gestopptem Agenten.
- **SC-002**: In Tests mit harten Abbrüchen an jeder Stelle des Ablaufs geht keine quittierte Eingabe verloren (0 Verluste), und kein Eintrag bleibt dauerhaft in einem Zwischenzustand hängen.
- **SC-003**: Eine bis zu zehnmal wiederholt gesendete Eingabe führt zu genau einem Eintrag und genau einer Bearbeitung.
- **SC-004**: Bei sechs nicht dringenden Einträgen zu zwei Themen innerhalb von 30 Sekunden ruft der Agent höchstens einmal auf (statt sechsmal).
- **SC-005**: Ein dringender Eintrag wird spätestens im nächsten Batch bearbeitet; liegt kein Batch an, beginnt die Bearbeitung innerhalb von 10 Sekunden.
- **SC-006**: Bei leerer Quota entstehen 0 Modellaufrufe und 0 Weckrufe aus der Queue; nach dem Reset sind alle Quota-geparkten Einträge ohne Eingriff wieder in Bearbeitung.
- **SC-007**: Für jeden Eintrag lässt sich der vollständige Weg vom Eingang bis zum Ergebnis mit Zeitpunkten nachvollziehen; die Übersicht beantwortet „Was wartet und warum?“ mit einem einzigen Abruf.

## Assumptions

- **Speicher zum Start**: Eine lokale, eingebettete Datenbank auf dem Server (wie im POC: SQLite) mit Zustandsmodell und Verlauf hinter der Schnittstelle aus FR-028. Ein Wechsel auf NATS JetStream oder Redis Streams ist nicht Teil dieses Features; er lohnt sich erst, wenn mehrere Verbraucher (Fan-out), Container-Trennung von Gateway, Intake und Agent oder Replays über Dienstgrenzen gebraucht werden. Kafka ist ausgeschlossen. Das schließt die offene Frage „Queue-Technik“ für Ausbaustufe 5 vorläufig.
- **Batch-Größe und Takt** (offene Frage aus `vision.md`), Standardwerte:
  - maximale Batch-Größe 10 Einträge,
  - Sammelfenster 60 Sekunden nach dem letzten neuen Eintrag, höchstens 5 Minuten nach dem ersten wartenden Eintrag,
  - dringende Einträge ohne Sammelfenster,
  - Höchstzahl der Versuche 3, Abstände 1, 5 und 15 Minuten,
  - maximale Bearbeitungszeit eines Batches 30 Minuten.
- **Ein Verbraucher**: Zum Start zieht nur der Concierge Batches. Projekt-Subagenten bekommen Arbeit vom Concierge, nicht direkt aus der Queue.
- **Gruppierung**: Projekt bzw. Thema setzt die Aufbereitung (Intake bzw. Concierge, vgl. ADR 15). Fehlt es, gilt „Allgemein“. Die Queue selbst interpretiert keine Inhalte.
- **Zustellsemantik**: Mindestens einmal (at-least-once). Ein nach Neustart wieder aufgenommener Eintrag kann teilweise bearbeitet sein; er wird dem Agenten deshalb als „wieder aufgenommen“ gekennzeichnet übergeben, damit dieser vor Nebenwirkungen den Stand prüft.
- **Ingest**: Chunked Upload, Wiederaufnahme von Uploads und Gerätetoken bleiben im Gateway (heute Ingest-API, später Spec 004). Ein Eintrag entsteht erst mit dem Upload-Abschluss.
- **Quota-Signal**: Spec 003 liefert „leer“ und „Reset“. Bis Spec 003 umgesetzt ist, genügt eine einfache Markierung, die der Watcher heute schon setzt bzw. setzen kann.
- **Aufbewahrung**: Einträge, Aufnahmen und Verlauf bleiben unbegrenzt auf dem Server; Bereinigung ist ein späteres Vorhaben. Bei einer Person und wenigen Eingaben am Tag ist der Platzbedarf gering.
- **Privatheit**: Queue-Inhalte sind private Daten der Instanz, liegen nur auf dem Server und nie im Repo, in Logs von GitHub-Workflows oder in Testdaten mit echten Inhalten.
- **Inbox-Ablösung (vorläufiger Standard bis zur Klärung von FR-023)**: Dieses Feature deckt den Eingang von Geräten zum Concierge ab. Die Inbox-Dateien der Rollen bleiben vorerst, ihr Protokoll wird aber schon abbildbar gehalten.

## Betroffene arc42-Kapitel

| Kapitel | Was sich ändert |
| --- | --- |
| [5 Bausteinsicht](../../docs/arc42/05-bausteinsicht.md) | „Zustände eines Queue-Eintrags“ um die zusätzlichen Übergänge (FR-004), Park-Gründe und Verlauf ergänzen; POC-Bausteine „Queue“ und „Agent-Worker“ auf Batch-Abholung, Gruppen und Queue-Schnittstelle umstellen |
| [6 Laufzeitsicht](../../docs/arc42/06-laufzeitsicht.md) | Szenario B (Quittung vor der Transkription, Batch statt Einzelauftrag) und Szenario D (Parken mit Grund „Quota“, Rückkehr beim Reset) anpassen; neues Szenario „Wiederaufnahme nach Neustart“ |
| [8 Querschnittliche Konzepte](../../docs/arc42/08-querschnittliche-konzepte.md) | Idempotenz über Absender-IDs, mindestens-einmal-Zustellung, Verlauf als Grundlage für Dashboard und Nachtwartung |
| [9 Architekturentscheidungen](../../docs/arc42/09-architekturentscheidungen.md) | ADR 10 präzisieren; neue ADR: eingebettete Datenbank hinter Queue-Schnittstelle zum Start, Wechsel auf NATS JetStream oder Redis Streams erst bei Fan-out |
| [10 Qualitätsszenarien](../../docs/arc42/10-qualitaetsszenarien.md) | Szenario „Server neu gestartet“ mit messbaren Zielen aus SC-001 bis SC-003 |
| [11 Risiken](../../docs/arc42/11-risiken.md) | Doppelte Nebenwirkungen durch Wiederaufnahme (mindestens einmal); Rückstau nach langer Quota-Pause |
| [12 Meilensteine](../../docs/arc42/12-meilensteine.md) | Ausbaustufe 5 (Queue, Gateway, Lagebild): Queue als erster Teil |
| [13 Offene Fragen](../../docs/arc42/13-offene-fragen.md) | „Queue-Technik“ vorläufig beantworten; Batch-Größe und Takt als Standardwerte festhalten; Ablösung der Rollen-Inboxen als offene Frage, falls FR-023 nicht in diesem Feature geklärt wird |

Außerhalb von arc42 betroffen: `docs/rollen.md` (Inbox-Protokoll, Abschnitt Quota) und `docs/vision.md` (Offene Fragen, 3.3 Technikwahl).
