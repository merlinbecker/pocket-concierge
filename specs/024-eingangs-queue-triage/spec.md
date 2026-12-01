# Feature Specification: Eingangs-Queue mit Triage und Ausgang

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt und hat Vorrang: Eingänge gehen zuerst in die Queue. Das Umschalten der Geräte-Eingänge auf `queue` macht der Nutzer; Rollen-Inboxen (T025) sind offen.

**Feature Branch**: `main` (Spec-Ordner `specs/024-eingangs-queue-triage`, gebaut im Worktree, gepusht nach `main`)

**Created**: 2026-11-30

**Status**: Spec, Klärung (Annahmen), Plan, Aufgaben und MVP umgesetzt (2026-11-30). Das Umleiten der echten Geräte-Eingänge ist nur ein Schalter, Standard „inbox“ (heutiger Weg); umgestellt wird erst nach Okay des Nutzers. Plan: [plan.md](plan.md), Recherche: [research.md](research.md), Datenmodell: [data-model.md](data-model.md), Schnittstellen: [contracts/](contracts/), Kurzanleitung: [quickstart.md](quickstart.md), Aufgaben: [tasks.md](tasks.md).

**Input**: Wunsch des Nutzers vom 2026-11-30 („Eingangs-Queue mit Triage“). Eigene Komponente **vor** dem Concierge: Alle Eingaben von Geräten (Text, Sprache, Interaktionen) landen sofort und dauerhaft dort, Quittung „abgelegt“ in unter 1 s, auch ohne Quota. Ein Triage-Agent (Haiku) ordnet jede Eingabe ein (Thema bzw. Projekt, Art, Dringlichkeit, Ziel-Rolle) und schickt sofort eine kurze Karte („abgelegt unter Thema X, Platz 3“); er erledigt nichts selbst. Die Queue ist nach Themen sortiert und gereiht; der Concierge zieht seriell bzw. in Themen-Batches, nur mit Quota. Concierge und Nutzer können umordnen, priorisieren, zusammenlegen und parken. Zweite Queue „Ausgang“ für Rückmeldungen und Fragen der Rollen an den Nutzer. UI `/eingang/` hinter dem Login. Grundlage: [Spec 002](../002-eingangs-queue/spec.md) (Queue, geklärt), [003](../003-quota-management/spec.md) (Quota), [004](../004-device-gateway-push/spec.md) und [006](../006-kartenlogik/spec.md) (bisherige Eingänge), [005](../005-rechte-broker/spec.md) (Broker), [023](../023-kartenverteiler/spec.md) (Kartenverteiler).

## Ausgangslage

Heute legt pocket-server jede Eingabe als Job in seine Tabelle `jobs` und reicht sie sofort per `pocket-inbox` an den Concierge weiter (`PDC_AGENT=concierge`). Der Concierge bearbeitet jede Eingabe einzeln, sobald er geweckt wird, ohne Einordnung, ohne Reihenfolge nach Themen und ohne Überblick für den Nutzer. Bei leerer Quota hält der Watcher (Spec 003) die Inbox zurück; eine Rückmeldung, wo die Eingabe steht, gibt es nicht. Rückmeldungen der Rollen an den Nutzer sammelt der Concierge in einer eigenen Datei in seinem privaten Repo; der Nutzer sieht sie nur im Gespräch.

Spec 002 hat Zustandsmodell, Idempotenz, Batches und Quota-Verhalten der Queue geklärt, aber noch als Teil von pocket-server und mit einer Aufbereitung ohne Modell. Diese Spec baut die Queue als **eigene Komponente** mit Triage durch ein kleines Modell, einer Schnittstelle für den Concierge, einer Seite für den Nutzer und einer Ausgangs-Queue. Sie übernimmt die Anforderungen aus Spec 002, soweit unten nichts anderes steht (Abschnitt „Verhältnis zu Spec 002“).

## Clarifications

### Session 2026-11-30 (Annahmen, autonom getroffen; die Empfehlung gilt als Standard und bleibt änderbar)

- Eigener Prozess oder Modul in pocket-server? → **Eigener Dienst `pocket-eingang`** mit eigener SQLite, Unix-Sockets für Rollen und Web-UI (wie Broker und Kartenverteiler). pocket-server bleibt Ingest (Upload, Transkription) und reicht nur weiter. Grund: Wunsch „eigene Komponente vor dem Concierge“, Triage und Benachrichtigung brauchen einen eigenen Takt, die Identität des Aufrufers kommt aus der cgroup.
- Wer transkribiert? → **pocket-server wie heute** (`stt.py`, Voxtral bzw. lokaler Provider); er legt die Sprachaufnahme sofort als `received` ab, transkribiert danach und meldet das Transkript nach. Grund: Der Schlüssel des Providers bleibt, wo er ist (`server.env`), kein zweiter Ort für Geheimnisse.
- Zustände? → `received → transcribed → triaged → queued → in_progress → done | parked | error` (Wunsch des Nutzers; `triaged` ersetzt `prepared` aus Spec 002). Text überspringt `transcribed`.
- Wie wird der Triage-Agent aufgerufen? → `claude -p` mit festem System-Prompt, Modell `claude-haiku-5-5` (einstellbar), ohne Werkzeuge (`--tools ""`), ohne MCP, ohne gespeicherte Sitzung, JSON-Schema für die Ausgabe, Eingabe per stdin (nicht in der Prozessliste). Die Ausgabe wird immer geprüft; kaputtes oder unvollständiges JSON ergibt eine **Rückfall-Einordnung** (Thema „Allgemein“, Art aus einfachen Regeln, Ziel Concierge).
- Getrennte Kosten? → Jede Triage schreibt ihren Verbrauch (Token, Modell, Kosten laut Ausgabe) in eine eigene Datei; `pocket-quota stats` zeigt ihn als eigene Zeile „triage“ (Auftragsart „Eingangs-Triage“). Die Triage läuft nur im Quota-Modus `normal` und `save`, bei Pause nicht; die Quittung kommt trotzdem sofort.
- Welche Eingaben bekommen eine Modell-Triage? → Text und Sprache. **Interaktionen** (Abhaken, Auswahl) werden ohne Modell eingeordnet (Thema aus dem Kartenbezug, Art „aufgabe“), bekommen keine eigene Karte (das Gerät zeigt die Vormerkung schon) und kosten keine Quota.
- Was passiert mit Server-Interaktionen (Erinnerungs-Knöpfe)? → Der Server führt sie sofort aus wie heute; in die Queue kommt nur ein **Nachtrag** (Art „nachtrag“, Thema „Erinnerungen“, ohne Triage, ohne Karte), damit der Concierge `todos.md` nachziehen kann.
- Wie zieht der Concierge? → Über `pocket-queue claim`: dringende Einträge zuerst (über alle Themen), sonst das erste Thema mit wartenden Einträgen als Batch (höchstens 10). Bei Quota-Pause verweigert `claim` mit eigenem Exit-Code, im Sparbetrieb nur dringende. Er wird per `pocket-inbox` benachrichtigt (Sammelfenster 60 s, höchstens 5 min, dringend sofort; keine Benachrichtigung bei Pause oder solange ein Batch offen ist).
- Laufende Batches nach einem Neustart des Dienstes? → Bleiben `in_progress`; der Concierge ist ein eigener Prozess und arbeitet weiter. Nach der maximalen Bearbeitungszeit (Standard 4 h) gehen sie zurück nach `queued` (Versuch +1), nach 3 Versuchen nach `error`.
- Eingriffe von außen (UI über die Frontdoor, Zone `public`)? → Lesen und Ändern (umordnen, priorisieren, zusammenlegen, parken, Ausgang-Status) **nach den Regeln der Frontdoor**: GitHub-Login mit Seitenrecht `eingang` (Spec 017), gleiche Herkunft (Frontdoor) und eigenes CSRF-Cookie der Seite. Kein eigener Step-up: Die Eingriffe sind umkehrbar und geben nichts preis, was die Seite nicht ohnehin zeigt. Ein Step-up wie beim Broker ist offene Frage 2.
- Geheimnisse in Eingaben? → Bekannte Token-Muster (wie beim Kartenverteiler) werden **vor dem Speichern maskiert** (`[maskiert: github]`), die Quittung warnt, der Concierge sieht nur die Maske. Der Rohwert wird nie gespeichert, nie geloggt und nie an die Triage geschickt.
- Aufbewahrung? → Erledigte (`done`) und fehlgeschlagene (`error`) Einträge samt Verlauf, Transkript und Aufnahme werden nach **90 Tagen** gelöscht, besprochene und entschiedene Ausgangs-Einträge ebenso; geparkte und offene nie automatisch. Einstellbar (`PQE_AUFBEWAHRUNG_TAGE`). Ersetzt die Annahme „unbegrenzt“ aus Spec 002.
- Was zieht der Schalter um? → `PDC_EINGANG_MODE=inbox` (Standard, heutiger Weg) oder `queue` (Geräte-Eingaben gehen in die Queue). Umstellen nur durch den Nutzer: `sudo pocket-eingang-mode queue|inbox|status`, nie durch `pocket-update`. Ist die Queue im Modus `queue` nicht erreichbar, nimmt pocket-server den heutigen Weg (Rückfall, Warnung im Journal), damit nie eine Eingabe verloren geht.
- Ausgang: was ist die bisherige Datei? → Im öffentlichen Repo generisch: „Meldungsdatei des Concierge“ (Markdown-Liste). `pocket-ausgang import <datei>` übernimmt sie (Probelauf als Standard, `--ausfuehren` schreibt, idempotent über einen Hash des Textes).
- Direkter Chat (Remote Control)? → Bleibt außerhalb der Queue. Der Concierge kann Wünsche aus dem Chat mit `pocket-queue add` selbst einreihen (Herkunft `chat`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ablegen mit Quittung in unter 1 s, auch ohne Quota (Priority: P1)

Der Nutzer tippt oder spricht unterwegs eine Idee. Das Gerät bekommt sofort „abgelegt“, egal ob Quota da ist, die Triage läuft oder der Concierge schläft. Die Eingabe ist ab diesem Moment sicher gespeichert.

**Why this priority**: Das Versprechen „abladen, später abarbeiten“. Ohne sicheres Ablegen ist alles andere wertlos.

**Independent Test**: Schalter auf `queue`, Quota-Attrappe „paused“, Triage-Attrappe blockiert. Text und Sprache einreichen: Antwort ≤ 1 s mit Eintrags-ID und Zustand, Statuskarte „Abgelegt“ beim Gerät; Dienst hart beenden und neu starten, Einträge sind da.

**Acceptance Scenarios**:

1. **Given** Modus `queue`, **When** ein Gerät Text sendet, **Then** antwortet pocket-server binnen 1 s mit `job` und `eingang.zustand = received`, und eine Karte „Abgelegt“ (Schlüssel `eingang-<id>`) erscheint.
2. **Given** eine fertig hochgeladene Aufnahme, **When** `rec/<id>/done` kommt, **Then** steht der Eintrag in `received` mit Verweis auf die Aufnahme, bevor die Transkription beginnt; nach der Transkription in `transcribed`.
3. **Given** Quota-Pause, **When** Eingaben kommen, **Then** werden sie abgelegt und quittiert, aber nicht triagiert und nicht gemeldet.
4. **Given** dieselbe Eingabe kommt erneut mit derselben ID, **Then** entsteht kein zweiter Eintrag; mit anderem Inhalt wird sie abgelehnt (Spec 002, FR-008/009).
5. **Given** Modus `queue`, aber der Dienst `pocket-eingang` ist nicht erreichbar, **When** ein Gerät Text sendet, **Then** nimmt pocket-server den heutigen Weg (Job und `pocket-inbox`) und protokolliert eine Warnung; die Eingabe geht nicht verloren.

---

### User Story 2 - Triage ordnet ein und sagt dem Nutzer, wo es liegt (Priority: P1)

Kurz nach dem Ablegen ordnet ein kleines Modell die Eingabe ein: Thema bzw. Projekt, Art (Idee, Aufgabe, Termin, Frage), Dringlichkeit, Ziel-Rolle und eine Kurzfassung. Der Nutzer bekommt eine kurze Karte: „Abgelegt unter *Thema X*, Platz 3 · Idee · für bauen“. Die Triage erledigt nichts selbst.

**Why this priority**: Macht die Queue sichtbar und ordnet sie; Grundlage für Themen-Batches.

**Independent Test**: Triage-Attrappe liefert gültiges JSON: Eintrag `triaged` → `queued`, Karte mit Thema und Platz; Attrappe liefert Unsinn: Rückfall-Einordnung „Allgemein“, Karte trotzdem; Verbrauch steht in der Triage-Statistik.

**Acceptance Scenarios**:

1. **Given** ein Eintrag in `transcribed` bzw. Text in `received` und Quota normal, **When** die Triage läuft, **Then** speichert sie Thema, Art, Dringlichkeit, Ziel-Rolle und Kurzfassung, der Eintrag geht nach `triaged` und sofort nach `queued`, und eine Karte mit Thema und Platz geht an die Geräte (Schlüssel `eingang-<id>` ersetzt „Abgelegt“).
2. **Given** die Triage liefert kaputtes JSON, unbekannte Werte oder bricht ab, **Then** gilt die Rückfall-Einordnung (bzw. je Feld der Standardwert), der Verlauf nennt „Rückfall“, und nichts hängt.
3. **Given** ein unbekanntes Thema, **Then** wird es angelegt und hinten an die Themenliste gehängt; bekannte Themen werden wiederverwendet.
4. **Given** eine Interaktion (Abhaken, Auswahl), **Then** wird sie ohne Modell eingeordnet (Thema aus dem Kartenbezug) und ohne Karte eingereiht.
5. **Given** Quota-Pause, **Then** läuft keine Triage; nach dem Ende der Pause holt sie alles in Eingangsreihenfolge nach.

---

### User Story 3 - Concierge zieht in Themen-Batches, nur mit Quota (Priority: P1)

Der Concierge wird kurz benachrichtigt („Eingang: 3 neue Einträge, Thema X: 2, Y: 1“) und zieht mit `pocket-queue claim` einen Batch: dringende zuerst, sonst ein Thema nach dem anderen. Erledigt meldet er mit `pocket-queue done`, Rückfragen mit `park --grund rueckfrage`.

**Why this priority**: Kern der Abarbeitung; spart Kontext und Quota.

**Independent Test**: Sechs Einträge zu zwei Themen ablegen: genau eine Benachrichtigung nach dem Sammelfenster, `claim` liefert die Einträge des ersten Themas, `done` setzt sie einzeln; Quota-Attrappe „paused“: `claim` verweigert mit Exit 75, keine Benachrichtigung.

**Acceptance Scenarios**:

1. **Given** wartende Einträge in zwei Themen und kein offener Batch, **When** das Sammelfenster abläuft, **Then** bekommt der Concierge genau eine Benachrichtigung per `pocket-inbox` mit Anzahl je Thema.
2. **Given** ein dringender Eintrag, **Then** wird sofort benachrichtigt (Priorität dringend), und `claim` liefert ihn vor allen anderen.
3. **Given** Quota-Pause, **When** `claim` aufgerufen wird, **Then** wird nichts gezogen (Exit 75, Meldung mit Ende der Pause); im Sparbetrieb nur dringende.
4. **Given** ein Batch mit vier Einträgen, **When** zwei `done`, einer `park` und einer `error` gemeldet werden, **Then** gilt jeder Ausgang einzeln (Spec 002, FR-014).
5. **Given** ein Eintrag steht länger als die maximale Bearbeitungszeit in `in_progress`, **Then** geht er zurück nach `queued` (Versuch +1), nach dem dritten Mal nach `error`.

---

### User Story 4 - Nutzer und Concierge greifen ein (Priority: P2)

Auf `/eingang/` (und per CLI) lassen sich Einträge umordnen (Ziehen bzw. Knöpfe), priorisieren (dringend), einem anderen Thema zuordnen, zusammenlegen und parken; Themen lassen sich umordnen. Jede Änderung steht im Verlauf mit Akteur.

**Independent Test**: Über die UI-API einen Eintrag ans Ende eines anderen Themas schieben, zwei Einträge zusammenlegen, einen parken: Reihenfolge, Zustände und Verlauf stimmen; ohne CSRF-Token 403.

**Acceptance Scenarios**:

1. **Given** drei wartende Einträge im Thema X, **When** der dritte vor den ersten geschoben wird, **Then** liefert `next` ihn zuerst, und „Platz“ stimmt in der Übersicht.
2. **Given** Einträge A und B, **When** B in A zusammengelegt wird, **Then** enthält A beide Texte, B ist `done` mit Grund „zusammengelegt in A“.
3. **Given** ein geparkter Eintrag, **When** er wieder eingereiht wird, **Then** steht er in `queued` an seiner alten Stelle im Thema.
4. **Given** die Seite von außen (Zone `public`), **Then** sind Lesen und Ändern nach den Regeln der Frontdoor möglich; ohne gültiges CSRF-Cookie bzw. von fremder Herkunft 403.

---

### User Story 5 - Ausgang: Rückmeldungen und offene Fragen an einem Ort (Priority: P2)

Rollen legen Rückmeldungen und Fragen an den Nutzer mit `pocket-ausgang add --art meldung|frage` ab. Der Concierge erwähnt nur kurz, was im Ausgang steht („Ausgang: 2 Meldungen, 1 offene Frage“) und bespricht es erst, wenn der Nutzer darauf eingeht. Die UI zeigt Themen und Fragen mit Rolle, Datum und Status (offen, besprochen, entschieden).

**Independent Test**: Als Rolle „bauen“ eine Meldung und eine Frage ablegen: Rolle aus der Identität, nicht aus der Angabe; `pocket-ausgang kurz` liefert eine Zeile; Status über CLI und UI änderbar; Import einer Beispieldatei im Probelauf und echt, zweiter Import ohne Doppel.

**Acceptance Scenarios**:

1. **Given** eine Rolle ruft `pocket-ausgang add` auf, **Then** steht ihr Name aus der Prozess-Identität am Eintrag; `--rolle` zählt nur für Concierge und Admin.
2. **Given** offene Meldungen und Fragen, **When** der Concierge `pocket-ausgang kurz` aufruft, **Then** bekommt er eine einzige Zeile mit Anzahl und Rollen.
3. **Given** eine Frage, **When** der Nutzer sie auf der Seite als „entschieden“ markiert (mit Notiz), **Then** zeigt `pocket-ausgang list` den neuen Status mit Notiz.
4. **Given** die bisherige Meldungsdatei, **When** `pocket-ausgang import <datei>` läuft, **Then** zeigt der Probelauf die erkannten Einträge; mit `--ausfuehren` werden sie übernommen, ein zweiter Lauf legt nichts doppelt an.

---

### User Story 6 - Umleiten nur per Schalter, mit Rückweg (Priority: P2)

Nach `pocket-update` läuft die Queue, aber die Geräte-Eingänge gehen weiter den heutigen Weg. Erst `sudo pocket-eingang-mode queue` leitet sie um (mit Probe vorher), `sudo pocket-eingang-mode inbox` führt zurück. Einträge, die schon in der Queue liegen, bleiben dort und werden normal abgearbeitet.

**Independent Test**: Host-Test mit Attrappen: `status` zeigt `inbox`; `queue` ohne erreichbaren Dienst bricht ab und ändert nichts; mit Dienst schreibt es den Schalter und startet pocket-server neu; `inbox` setzt zurück; `pocket-update` (setup-host.sh) lässt den Schalter unverändert.

**Acceptance Scenarios**:

1. **Given** frische Installation, **Then** ist der Modus `inbox`, und der Alltag ändert sich nicht.
2. **Given** `pocket-eingang-mode queue`, **When** die Probe scheitert, **Then** bleibt `inbox`, mit Hinweis.
3. **Given** Modus `queue`, **When** `pocket-eingang-mode inbox`, **Then** gehen neue Eingaben wieder den heutigen Weg; offene Queue-Einträge bleiben abrufbar.

### Edge Cases

- **Leere Aufnahme oder Transkription gescheitert**: pocket-server meldet den Fehler; drei Versuche (auch nach Neustart von pocket-server), dann `error` mit Grund; die Aufnahme bleibt bis zur Aufbewahrungsfrist.
- **Triage hängt**: Zeitgrenze (Standard 60 s), dann Rückfall-Einordnung.
- **Sehr viele Einträge nach langer Pause**: Triage arbeitet in Eingangsreihenfolge, höchstens eine gleichzeitig; Benachrichtigung genau einmal.
- **Zusammenlegen mit laufendem Eintrag**: abgelehnt (nur wartende, geparkte und triagierte).
- **Eintrag auf `done` erneut ändern**: abgelehnt; erneute Bearbeitung nur als neuer Eintrag mit Bezug.
- **Geheimnis in der Sprache** (vorgelesenes Token): wird im Transkript genauso maskiert.
- **Rolle ohne Rechte ruft `pocket-queue claim`**: 403, nur der Concierge, Admin und der Nutzer am Terminal steuern die Queue.
- **Speicher voll bzw. Datenbank gesperrt**: keine Quittung „abgelegt“; pocket-server fällt auf den heutigen Weg zurück, sonst Fehler an das Gerät.
- **Uhrzeit springt**: Reihenfolge über die Eingangsnummer, nicht über die Uhrzeit.

## Requirements *(mandatory)*

### Functional Requirements

**Ablegen und Quittung**

- **FR-001**: Der Dienst MUSS jede Eingabe (Text, Sprache, Interaktion, Nachtrag, Chat) dauerhaft speichern (SQLite, WAL), bevor ein Modell beteiligt ist, und erst danach quittieren.
- **FR-002**: Die Quittung MUSS Eintrags-ID, Zustand und ggf. Warnung (Geheimnis maskiert) enthalten und binnen 1 s gegeben werden, unabhängig von Quota, Triage und Concierge.
- **FR-003**: Ein Eintrag MUSS mindestens festhalten: ID (vom Absender, sonst vergeben), Eingangsnummer, Art, Herkunft (Gerät bzw. Quelle), Eingangszeit, Text bzw. Transkript, Verweis auf die Aufnahme, Kartenbezug, Triage-Ergebnis (Thema, Art, Dringlichkeit, Ziel-Rolle, Kurzfassung, Quelle der Einordnung), Priorität, Position, Zustand, Park-Grund, Versuche, Batch, Bezug (zusammengelegt in).
- **FR-004**: Idempotenz wie Spec 002 FR-008/009: gleiche ID und gleicher Inhalt → bestehender Eintrag; gleiche ID, anderer Inhalt → 409.
- **FR-005**: Bekannte Token-Muster MÜSSEN vor dem Speichern maskiert werden (Text, Transkript, Notizen, Ausgang); gemeldet wird nur die Art.

**Zustände**

- **FR-006**: Zustände `received`, `transcribed`, `triaged`, `queued`, `in_progress`, `done`, `parked`, `error`; nur die Übergänge aus [data-model.md](data-model.md). Jeder Wechsel MUSS mit Zeit, altem und neuem Zustand, Grund und Akteur im Verlauf stehen.
- **FR-007**: Park-Gründe: `rueckfrage`, `bestaetigung`, `quota`, `spaeter`; zurück nach `queued` nur per `requeue` (Concierge, Nutzer).

**Triage**

- **FR-008**: Die Triage MUSS Text- und Spracheinträge in Eingangsreihenfolge einordnen: Thema (bestehend oder neu), Projekt (optional), Art (`idee`, `aufgabe`, `termin`, `frage`), Dringlichkeit (`normal`, `dringend`), Ziel-Rolle (aus den Rollen der Instanz, sonst Concierge), Kurzfassung (≤ 80 Zeichen).
- **FR-009**: Aufruf `claude -p` mit festem Prompt, Modell aus `PQE_TRIAGE_MODEL` (Standard `claude-haiku-5-5`), ohne Werkzeuge, MCP und gespeicherte Sitzung, Eingabe per stdin, Zeitgrenze; Ausgabe MUSS gegen das Schema geprüft werden, sonst Rückfall-Einordnung.
- **FR-010**: Die Triage DARF nur im Quota-Modus `normal` oder `save` laufen (einstellbar), nie bei Pause; ihr Verbrauch MUSS getrennt erfasst und in `pocket-quota stats` als „triage“ ausgewiesen werden.
- **FR-011**: Nach der Triage MUSS der Dienst eine kurze Karte an die Geräte schicken (heute `pocket-card`, Schlüssel `eingang-<id>`), mit Thema, Platz im Thema, Art, Ziel-Rolle und ggf. Warnung. Interaktionen und Nachträge bekommen keine Karte.
- **FR-012**: Interaktionen und Nachträge MÜSSEN ohne Modell eingeordnet werden (Regeln).

**Ordnung und Abarbeitung**

- **FR-013**: Die Queue MUSS nach Themen geordnet sein (Themenreihenfolge änderbar, neue Themen hinten), innerhalb eines Themas nach Position (änderbar), dann Eingangsnummer. Dringende Einträge gehen beim Ziehen allen anderen vor.
- **FR-014**: `claim` MUSS atomar einen Batch bilden (dringende zuerst, sonst das erste Thema mit wartenden Einträgen, höchstens `PQE_BATCH_MAX`, Standard 10) und die Einträge nach `in_progress` setzen; bei Quota-Pause nichts ziehen (Exit 75), im Sparbetrieb nur dringende.
- **FR-015**: Der Ausgang jedes Eintrags MUSS einzeln gemeldet werden können (`done`, `park`, `error`, `requeue`).
- **FR-016**: Einträge, die länger als `PQE_MAX_BEARBEITUNG_S` (Standard 4 h) in `in_progress` stehen, MÜSSEN nach `queued` zurück (Versuch +1), nach `PQE_MAX_VERSUCHE` (3) nach `error`.
- **FR-017**: Der Dienst MUSS den Concierge per `pocket-inbox` benachrichtigen, wenn Einträge warten: nach Sammelfenster (60 s seit dem letzten neuen, höchstens 5 min seit dem ersten), dringend sofort; nicht bei Quota-Pause, nicht solange ein Batch offen ist, höchstens einmal je neuem Stand (Erinnerung nach 1 h, wenn nichts gezogen wurde).

**Eingriffe**

- **FR-018**: Concierge (CLI) und Nutzer (UI, CLI am Terminal) MÜSSEN umordnen (vor/nach Eintrag, Platz, anderes Thema), Themen umordnen, priorisieren, zusammenlegen, parken, wieder einreihen und Notizen setzen können.
- **FR-019**: Nur `rolle:concierge`, `admin` und `nutzer:*` (Terminal) DÜRFEN die Queue steuern und lesen; `dienst:pocket-server` nur ablegen und Transkripte melden; andere Rollen nur den Ausgang.

**Ausgang**

- **FR-020**: Rollen MÜSSEN Meldungen und Fragen ablegen können (`pocket-ausgang add --art meldung|frage [--thema] [--bezug]`); die Rolle kommt aus der Identität (Concierge und Admin dürfen `--rolle` angeben).
- **FR-021**: Status `offen`, `besprochen`, `entschieden` mit Notiz; `pocket-ausgang kurz` liefert eine Zeile zum Erwähnen.
- **FR-022**: `pocket-ausgang import <datei>` MUSS eine Markdown-Meldungsdatei übernehmen (Probelauf Standard, idempotent).

**UI `/eingang/`**

- **FR-023**: Die Seite MUSS Einträge nach Thema mit Zustand, Herkunft, Text bzw. Transkript, Triage-Ergebnis und Verlauf zeigen, Umordnen per Ziehen und per Knöpfen, Priorisieren, Zusammenlegen, Parken, die Quota (Stand, Pause, Triage-Anteil) und den Ausgang (Themen, offene Fragen mit Rolle, Datum, Status).
- **FR-024**: Erreichbar über die Frontdoor unter `/eingang/` (Zone `public`, Seitenrecht `eingang`), verändernde Anfragen nur mit CSRF-Cookie der Seite und gleicher Herkunft.

**Umleiten, Betrieb, Datenschutz**

- **FR-025**: pocket-server MUSS einen Schalter `PDC_EINGANG_MODE` (`inbox` Standard, `queue`) haben; im Modus `queue` gehen `/task-text`, `/rec/*/done` und `/interaction` (Gerät und Web-UI) in die Queue, Erinnerungs-Knöpfe als Nachtrag; ist die Queue nicht erreichbar, der heutige Weg.
- **FR-026**: Umstellen nur per `sudo pocket-eingang-mode queue|inbox|status` mit Probe; `pocket-update` DARF den Schalter nie ändern.
- **FR-027**: Erledigte und fehlgeschlagene Einträge, Verlauf, Transkript, Aufnahme und abgeschlossene Ausgangs-Einträge MÜSSEN nach `PQE_AUFBEWAHRUNG_TAGE` (90) gelöscht werden; Daten liegen nur auf dem Server.
- **FR-028**: Alles MUSS mit Attrappen für `claude`, STT, `pocket-card`, `pocket-inbox` und `pocket-quota` testbar sein.
- **FR-029**: Der direkte Chat bleibt außerhalb; `pocket-queue add` reiht Wünsche aus dem Chat ein (Herkunft `chat`).

### Key Entities

- **Eintrag**: siehe FR-003, Tabelle `eintraege`.
- **Verlauf**: unveränderliche Zustandswechsel und Eingriffe.
- **Thema**: Name, Titel, Position; „Allgemein“ und „Erinnerungen“ gibt es immer.
- **Batch**: vom Concierge gezogene Menge mit ID, Zeit, Akteur.
- **Ausgangs-Eintrag**: Rolle, Art, Thema, Text, Bezug, Status, Notiz, Zeiten.
- **Triage-Verbrauch**: Zeit, Modell, Token, Kosten (Datei für `pocket-quota`).

## Success Criteria *(mandatory)*

- **SC-001**: 99 % der Eingaben haben ihre Quittung binnen 1 s (Test: 50 Eingaben mit blockierter Triage, alle < 1 s).
- **SC-002**: Keine quittierte Eingabe geht bei hartem Abbruch verloren (0 Verluste im Test).
- **SC-003**: Bei 6 Einträgen zu 2 Themen binnen 30 s genau eine Benachrichtigung des Concierge.
- **SC-004**: Bei Quota-Pause 0 Triage-Aufrufe, 0 Benachrichtigungen, `claim` zieht nichts; die Quittung kommt trotzdem.
- **SC-005**: Kaputte Triage-Ausgabe führt in 100 % der Fälle zur Rückfall-Einordnung, nie zu einem hängenden Eintrag.
- **SC-006**: Eine Triage-Karte erscheint bei laufender Quota im Mittel binnen 15 s nach dem Ablegen (Haiku), gemessen auf dem Server.
- **SC-007**: Nach `pocket-update` ändert sich am Weg der Geräte-Eingaben nichts, solange der Schalter `inbox` ist.

## Verhältnis zu Spec 002

| Spec 002 | Hier |
| --- | --- |
| Zustand `prepared` (Aufbereitung ohne Modell) | `triaged` (Triage mit Haiku, Rückfall ohne Modell) |
| Queue in pocket-server, Agent im selben Prozess | eigener Dienst; der Concierge zieht per CLI; kein Rücksetzen bei Neustart des Dienstes, stattdessen Zeitgrenze |
| Aufbewahrung unbegrenzt | 90 Tage für Erledigtes (Wunsch des Nutzers) |
| Batches mit Gruppen in einem Agentenaufruf | Themen-Batches über `claim`, Benachrichtigung per `pocket-inbox` |
| übrige FR (Idempotenz, Verlauf, Park-Gründe, Quota-Verhalten, Übersicht) | übernommen |

Spec 002 bleibt als Grundlage gültig und wird in ihrem Status auf „aufgegangen in Spec 024“ gesetzt.

## Schnittstelle zu 023

Abgestimmt mit [Spec 023](../023-kartenverteiler/spec.md) (Stand `origin/main`, Phase 1a gebaut, Weiche in pocket-server noch offen):

| Punkt | 023 heute | Diese Spec | Wunsch an 023 |
| --- | --- | --- | --- |
| Quittungs- und Triage-Karten | Rollen und Dienste liefern per `pocket-card` | Dienst `pocket-eingang` ruft `pocket-card --job <id>` mit Schlüssel `eingang-<id>`; Typ `eingang`, Quelle `dienst:pocket-eingang` | **W1** (erledigt, [Spec 025](../025-quittung-am-geraet/spec.md)): Karten mit Schlüssel `eingang-*` bzw. Typ `eingang` nur an das Gerät zustellen, von dem die Eingabe kam (offene Frage 5 in 023), und den Typ `eingang` beim Anlegen für interaktive Geräte AN statt AUS. Umgesetzt mit `pocket-card --typ eingang --an-geraet <id>`. |
| Vertraulichkeit | `dienst:*` startet `vertraulich` | Quittungen enthalten Kurzfassungen persönlicher Eingaben | keiner; `vertraulich` passt (Playdate und Web haben die Freigabe, PicPak nicht) |
| Interaktionen auf Karten des Concierge | Kartenverteiler → `POST /internal/karten/interaktion` → `handle_interaction` (gemeinsam mit `/interaction`), Nutzlast mit `geraet` | `handle_interaction` legt über `submit_input` an, das den Schalter `PDC_EINGANG_MODE` beachtet; `geraet` aus der Nutzlast | **W2** (beim Bau von 023 schon so umgesetzt, erledigt): beide Wege nutzen dieselbe Funktion und geben das Gerät mit. |
| Herkunftsgerät bei Text und Sprache | Geräte-Schlüssel `pkd_…`, `POST /v1/intern/pruefen` liefert `geraet`, `name`; `karten_key_ok` gibt nur ja/nein zurück | pocket-server gibt `device_of(request)` an die Queue: `scope["pdc_geraet"]`, sonst „web“ bzw. „geraet“ | **W3** (erledigt, [Spec 025](../025-quittung-am-geraet/spec.md)): Name aus `pruefen` im Request-Scope ablegen (`scope["pdc_geraet"] = name`, dazu `pdc_geraet_id`), dann zeigt `/eingang/` das echte Gerät auch bei Text und Sprache. |
| Interaktionen auf Karten von `dienst:pocket-eingang` | Antwort an Quelle `dienst:*` geht an den Concierge | Quittungskarten haben Knöpfe je Zustand | **W4** (erledigt, [Spec 025](../025-quittung-am-geraet/spec.md)): Antworten auf Karten der Quelle `dienst:pocket-eingang` an `pocket-eingang` (`POST /v1/karten/antwort`) statt an den Concierge (Knöpfe „Dringend“, „Parken“, „Zurückziehen“ direkt am Gerät). |
| `pocket-card` | T014 ergänzt `--typ`, `--vertraulich`, `--thema` | ruft `pocket-card` ohne neue Optionen (läuft vor und nach T014) | nach T014: `--typ eingang --thema <thema>` nutzen (eine Zeile in `config.py`) |

## Assumptions

- Eine Person, wenige Eingaben am Tag (bis etwa 100), Queue im Rahmen hunderter Einträge.
- Der Dienst läuft unter der Pocket-Kennung (wie pocket-server); unter H0 kann jede Rolle die Datenbank lesen (Restrisiko wie bei pocket-server, arc42 Kapitel 11). Gesteuert wird über die Identität am Socket.
- `claude` ist für die Pocket-Kennung angemeldet (wie für die Rollen); die Triage nutzt dasselbe Abo.
- Rollen der Instanz kommen aus `POCKET_CONCIERGE_ROLES`; Projekte kennt die Triage nur aus bestehenden Themen und optional `PQE_PROJEKTE`.
- Die Seite `/eingang/` hat die Zone `public`; weitere GitHub-Konten sehen sie nur mit Seitenrecht `eingang` (Spec 017).
- Keine neuen Abhängigkeiten (FastAPI, uvicorn aus der Venv von pocket-server; CLI nur Standardbibliothek).

## Offene Fragen (mit getroffener Annahme)

| # | Frage | Annahme (Standard) | Änderbar über |
| --- | --- | --- | --- |
| 1 | Quittung nur an das fragende Gerät? | ja, seit [Spec 025](../025-quittung-am-geraet/spec.md) (Typ `eingang`); ohne bekanntes Gerät an alle Geräte mit Typ `eingang` AN | Kartenverteiler-Matrix |
| 2 | Step-up für Eingriffe von außen? | nein, Regeln der Frontdoor plus CSRF genügen (umkehrbar, nichts Neues preisgegeben) | `PQE_UI_PUBLIC_WRITE=0` schaltet Ändern von außen ab; Step-up als Folgeschritt |
| 3 | Aufbewahrung | 90 Tage für Erledigtes, Geparktes nie automatisch | `PQE_AUFBEWAHRUNG_TAGE` |
| 4 | Triage auch im Sparbetrieb? | ja (Haiku ist billig), nie bei Pause | `PQE_TRIAGE_MODI` |
| 5 | Schattenbetrieb (Geräte gehen den heutigen Weg und zusätzlich in die Queue)? | nein, nur `inbox` oder `queue` (doppelte Karten und doppelte Kosten) | neue Stufe bei Bedarf |

## Betroffene arc42-Kapitel

| Kapitel | Was sich ändert |
| --- | --- |
| [5 Bausteinsicht](../../docs/arc42/05-bausteinsicht.md) | neuer Container „Eingangs-Queue“ (`pocket-eingang`) mit Komponenten Ablage, Triage, Ordnung, Benachrichtigung, Ausgang, UI; Zustände mit `triaged` |
| [6 Laufzeitsicht](../../docs/arc42/06-laufzeitsicht.md) | Sequenzen „Eingabe bis Quittung“ und „Concierge zieht Batch“ |
| [7 Verteilungssicht](../../docs/arc42/07-verteilungssicht.md) | Unit `pocket-eingang.service`, Sockets, Seite `/eingang/`, Schalter |
| [8 Querschnittliche Konzepte](../../docs/arc42/08-querschnittliche-konzepte.md) | Triage mit kleinem Modell und Rückfall, getrennte Quota-Erfassung, Maskierung von Geheimnissen, Aufbewahrung |
| [9 Architekturentscheidungen](../../docs/arc42/09-architekturentscheidungen.md) | neue ADR „Eingangs-Queue als eigener Dienst mit Haiku-Triage“; ADR 10 präzisiert |
| [11 Risiken](../../docs/arc42/11-risiken.md) | Fehl-Einordnung, Prompt-Injektion in der Triage, Datenbank unter Pocket-Kennung, Rückfall bei nicht erreichbarer Queue |
| [12 Meilensteine](../../docs/arc42/12-meilensteine.md) | Ausbaustufe 5: Queue gebaut, Umleiten offen |
| [13 Offene Fragen](../../docs/arc42/13-offene-fragen.md) | Fragen oben |

Außerhalb von arc42: `docs/rollen.md` (Queue und Ausgang), Vorlage der Concierge-Rolle, `docs/anleitung-eingang.md`, Devlog, Backlog.


## Nachtrag 2026-12-01: Durchstich, Transkriptionsfehler sichtbar

Befund beim ersten Durchstich (Sprache, Mistral antwortete HTTP 402 ohne Guthaben): Die Aufnahme lag korrekt in der Queue (`received`, Audio erhalten), aber (a) `pocket-queue status` und `/eingang/` zählten `received`/`transcribed` nicht, (b) bei einem wiederholbaren Fehler bekam das Gerät keine Karte und zeigte dauerhaft „wird transkribiert …“, (c) ein dauerhafter Fehler wurde wie ein vorübergehender wiederholt.

- **FR-N1**: Dauerhafte Fehler der Transkription (HTTP 4xx außer 429) setzen den Eintrag sofort auf `error` (Grund im Verlauf); vorübergehende (Netz, 5xx, 429, Tresor) wie bisher bis `PQE_MAX_VERSUCHE`.
- **FR-N2**: Das Gerät bekommt immer eine Rückmeldung mit demselben Schlüssel wie die Quittung (`eingang-<id>`): „Transkription wiederholt … Neuer Versuch in 2 Minuten“ bzw. eine Fehlerkarte „Aufnahme bleibt in der Eingangs-Queue; erneut über ‚wieder einreihen‘“.
- **FR-N3**: `requeue` auf einen Spracheintrag im Fehler ohne Text, aber mit Audio, setzt ihn auf `received` (Versuche 0); pocket-server transkribiert ihn spätestens nach 2 Minuten erneut. Audio bleibt bis zur Aufbewahrungsfrist erhalten.
- **FR-N4**: `pocket-queue status` und `/eingang/` zeigen „vor der Einordnung“ (`received` + `transcribed`) und Fehler.
