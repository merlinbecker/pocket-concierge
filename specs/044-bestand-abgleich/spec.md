# Feature Specification: Geräte gleichen ihren Bestand ab, gelöschte Karten sind 410

**Feature Branch**: `044-bestand-abgleich`

**Created**: 2026-12-02

**Status**: umgesetzt (02.12.)

**Input**: Fehlerbericht (02.12., über den Concierge): Seit dem Nachtrag zu Spec 040 (ADR 79) löscht der Kartenverteiler alte Karten und Fassungen sofort. Die Geräte halten gelöschte Karten aber weiter im lokalen Speicher. Aus der Web-UI kamen vier Quittungen auf Karten, die der Server längst gelöscht hatte; sie landeten als neue Einträge in der Eingangs-Queue des Concierge. Gewünscht: (1) Bei jedem Abruf bzw. Verbindungsaufbau gleicht das Gerät mit dem Bestand des Servers ab und verwirft lokal alles, was der Server nicht mehr hat. (2) Interaktionen auf unbekannte oder gelöschte Karten beantwortet der Server mit 410 Gone; sie gehen weder an die Queue noch an den Concierge. (3) Web, R1 und Playdate setzen beides um, auch für Interaktionen, die in einem lokalen Puffer warten.

Baut auf Spec 023 (Kartenverteiler, `contracts/geraete-api.md`), 024/025 (Eingangs-Queue, Quittung am Gerät), 040 mit Nachtrag 02.12. (Aufbewahrung minimal, Tabelle `abgeloest`) und 042 (Tile-Raster, `contracts/tile-raster.md` § 3) auf. Betroffene arc42-Kapitel: 6 (Laufzeit), 8 (Aufbewahrung), 9 (ADR 80), 15 (Anhang B).

## Überblick

Heute liefern `/inbox` und `/events` nur, was seit dem Cursor `since` neu ist. Ein Gerät erfährt so nie, dass eine Karte, die es schon hat, auf dem Server gelöscht wurde. Das Ereignis `entfernt` (Spec 023) gibt es nur für Rechte-Minderungen im offenen SSE-Strom, kein Client wertet es aus, und Aufräumen (ADR 79) löst es gar nicht aus. Drückt der Nutzer auf einer solchen Karte einen Knopf, antwortet der Kartenverteiler 409 oder 404; auf dem Weg ohne Kartenverteiler (Bestandsweg in pocket-server) geht die Interaktion sogar als „Karte N (nicht mehr vorhanden)“ an Queue bzw. Concierge, und ein Knopf auf einer Quittung, deren Eintrag die Queue nicht kennt, fällt auf den „heutigen Weg“ zurück und wird zur neuen Eingabe. Der Playdate wiederholt jede Interaktion mit 4xx endlos und blockiert damit seinen ganzen Puffer.

Neu:

- **Bestand**: Jede Antwort von `GET /inbox` des Kartenverteilers trägt `bestand`, die aufsteigende Liste der Fassungen (`id` = `seq`), die dieses Gerät gerade zeigen darf. Der SSE-Strom schickt nach dem Aufholen und bei jeder Änderung ein Ereignis `bestand` mit `{"ids": […]}`. Clients behalten nur Karten, deren `id` darin steht.
- **410 Gone**: Interaktion auf eine Karte, die es nicht (mehr) gibt, beantwortet der Server mit 410 und gibt nichts weiter. Clients verwerfen die Karte lokal und wiederholen nicht.

## Annahmen dieser Spec

- **Bestand als Liste von Fassungen, nicht von Schlüsseln.** Clients sortieren nach `id` ein und ersetzen nach `key`; `id` ist in beiden Formaten (Karten-JSON und Hüllen) vorhanden, `key` nicht immer (Statuskarten ohne Schlüssel). Eine ältere Fassung einer noch bestehenden Karte fällt damit lokal auch weg; die neue kommt über den Cursor nach. Begründung: kleinste Änderung an den Clients, ein Vergleich je Karte.
- **Bestand = aktuell zugestellte Fassungen dieses Geräts** (`zustellungen.ergebnis = 'zugestellt'` mit vorhandener Fassung). Seit ADR 79 gibt es je Gerät und Karte nur eine Zustellung, die Liste ist also so lang wie die Zahl der Karten, die das Gerät zeigen darf (meist eine Tageskarte und wenige Fenster). Zurückgehaltene und entfernte Fassungen fehlen; damit ersetzt der Bestand das Ereignis `entfernt` für die Clients. `entfernt` bleibt im Strom für ältere Clients bestehen.
- **Immer mitsenden, nicht nur auf Wunsch.** Die Liste ist klein, und ein eigener Schalter wäre eine zweite Weiche. Alte Clients ignorieren unbekannte Felder und Ereignisse (geprüft: Web, R1 und Playdate werten nur `cards`, `next` und das Ereignis `card` aus).
- **SSE**: `bestand` kommt, sobald der Strom aufgeholt hat (weniger als 20 neue Fassungen in einer Runde) und sich die Liste gegenüber der zuletzt gesendeten geändert hat. Geprüft wird in jeder Runde des Stroms, also bei jeder neuen Fassung und bei jedem Lebenszeichen (15 s). Aufräumen weckt den Strom nicht eigens; die Änderung kommt spätestens mit dem nächsten Lebenszeichen. Begründung: kein neuer Rückruf aus `aufbewahrung`, und 15 s sind für ein verschwundenes Fenster genug. Das Ereignis hat keine `id:` und ändert den Cursor (`Last-Event-ID`) nicht.
- **Der Bestandsweg ohne Kartenverteiler** (pocket-server mit eigener Tabelle `cards`, `PDC_KARTEN_MODE=parallel` mit dem gemeinsamen Token bzw. Browser ohne Gerätecookie) löscht keine Karten und sendet keinen `bestand`. Fehlt das Feld, bleibt am Client alles, wie es ist.
- **Was 410 ist** (Kartenverteiler, `Verteiler.interaction`): Die Fassung ist weder als Fassung noch als abgelöste Fassung (`abgeloest`, Nachtrag 040) bekannt, oder ihre Karte ist gelöscht. Dazu zählt auch eine Nummer, die es nie gab (bisher 404). Code `geloescht`.
- **Was bleibt wie in Spec 040**: Eine ersetzte, aber noch bekannte Fassung einer bestehenden Karte: Abhaken wirkt auf die aktuelle Fassung (`veraltet: true`), Auswahl 409 `veraltet`. Eine bestehende Karte, die diesem Gerät nie zugestellt wurde: 404 `karte` (kein Hinweis auf fremde Karten). Eine Interaktion ohne Kartennummer: 404 wie bisher.
- **pocket-server, Bestandsweg**: `POST /interaction` mit einer Kartennummer, die in der Tabelle `cards` nicht steht, ergibt 410 (bisher Auftrag „nicht mehr vorhanden“). Eine Wiederholung mit derselben Kennung eines schon angelegten Jobs bleibt `already`. Ohne Kartennummer (z. B. Antwort auf eine Erinnerung) wie bisher.
- **Quittungen** (Spec 025, W4): Kennt die Queue den Eintrag zu `eingang-<id>` nicht (404 `unbekannt`), antwortet pocket-server 410 statt auf den heutigen Weg zurückzufallen. Nur echte Nichterreichbarkeit der Queue fällt weiter zurück. Kommt die Antwort über den Kartenverteiler (`/internal/karten/interaktion`), wertet dieser 410 als gescheiterte Weitergabe (`fehler:weitergabe`), wie jeden anderen Fehler.
- **Clients bei 410**: Karte mit dieser `id` lokal verwerfen (samt Vormerkungen), Hinweis „Karte nicht mehr aktuell“, keine Wiederholung. Web und R1 haben keinen Puffer für Interaktionen (nur für Aufnahmen); sie wiederholten 4xx schon bisher nicht. Der Playdate hat einen Puffer (`outbox.lua`): 410 nimmt den Auftrag heraus und verwirft die Karte; andere 4xx außer 408 und 429 nehmen den Auftrag ebenfalls heraus („nicht gesendet“), weil sie sich durch Wiederholen nicht ändern und sonst alle späteren Aufträge und Aufnahmen blockieren. Netzfehler und 5xx bleiben im Puffer.
- **Wartende Interaktionen beim Bestandsabgleich**: Verschwindet eine Karte per Bestand, bleibt ein schon gepufferter Auftrag darauf trotzdem im Puffer. Begründung: Abhaken auf einer ersetzten Fassung wirkt weiter auf die aktuelle (Spec 040); ist die Karte wirklich weg, antwortet der Server 410, und der Auftrag fällt heraus.
- **Playdate-Version 0.5.1** (buildNumber 6): Die App braucht ein neues `.pdx`; Web und R1 bekommt das Gerät mit `pocket-update` vom Server.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Gelöschte Karten verschwinden am Gerät (Priority: P1)

**Acceptance Scenarios**:

1. **Given** ein Gerät zeigt eine beantwortete Frage, **When** der Verteiler sie beim Aufräumen löscht und das Gerät das nächste Mal abruft (Playdate) bzw. der Strom das nächste Lebenszeichen schickt (Web, R1), **Then** ist das Fenster am Gerät weg, auch wenn seit dem Cursor nichts Neues kam.
2. **Given** ein Browser öffnet die Web-UI mit Karten von gestern im lokalen Speicher, **When** der Strom verbunden ist und aufgeholt hat, **Then** bleiben nur Karten, die der Server diesem Gerät gerade zustellt.
3. **Given** ein alter Server ohne `bestand`, **Then** ändert sich am Client nichts.

### User Story 2 – Keine Aufträge aus gelöschten Karten (Priority: P1)

1. **Given** eine gelöschte Karte am Gerät, **When** der Nutzer einen Knopf drückt oder abhakt, **Then** 410; die Interaktion landet weder in der Eingangs-Queue noch beim Concierge noch bei einer anderen Rolle.
2. **Given** eine Quittung, deren Eintrag die Queue nicht kennt, **When** der Nutzer einen Knopf drückt, **Then** 410 und kein neuer Eintrag in der Queue.
3. **Given** eine ersetzte, aber noch bekannte Fassung, **Then** Verhalten wie in Spec 040 (Abhaken wirkt, Auswahl 409).

### User Story 3 – Clients verwerfen bei 410 (Priority: P1)

1. **Given** Web oder R1 bekommen 410, **Then** verschwindet die Karte, keine Wiederholung.
2. **Given** der Playdate hat zwei Aufträge im Puffer, der erste auf eine gelöschte Karte, **When** er sendet, **Then** fällt der erste mit 410 heraus, die Karte verschwindet, der zweite geht raus.

### Edge Cases

- Bestand und neue Karten in derselben Antwort: Clients sortieren erst die Karten ein, dann gleichen sie ab.
- Abruf in Seiten zu 20: Jede Seite trägt den vollen Bestand; noch nicht geholte Fassungen stehen darin und schaden nicht.
- Leerer Bestand (`[]`): Das Gerät verwirft alles und zeigt den Ruhebildschirm.
- Gesperrtes Gerät: wie bisher 401, kein Bestand.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `GET /v1/geraet/inbox` (und damit `/inbox` bzw. `/concierge/api/inbox` über pocket-server) MUSS `bestand` mit den aktuell zugestellten Fassungen des Geräts liefern, in beiden Formaten.
- **FR-002**: Der SSE-Strom MUSS nach dem Aufholen und bei jeder Änderung `event: bestand` mit `{"ids": […]}` senden.
- **FR-003**: Eine Interaktion auf eine unbekannte oder gelöschte Fassung MUSS 410 `geloescht` ergeben und DARF NICHT weitergegeben oder als Interaktion gespeichert werden.
- **FR-004**: pocket-server MUSS auf dem Bestandsweg eine Interaktion mit unbekannter Kartennummer mit 410 beantworten und DARF keinen Job und keine Eingabe anlegen.
- **FR-005**: pocket-server DARF eine Quittungsantwort, deren Eintrag die Queue nicht kennt, NICHT als neue Eingabe ablegen (410).
- **FR-006**: Web, R1 und Playdate MÜSSEN `bestand` aus `/inbox` (alle) und dem Strom (Web, R1) auswerten und alle anderen Karten lokal verwerfen; ohne Feld nichts.
- **FR-007**: Web, R1 und Playdate MÜSSEN bei 410 die Karte verwerfen und nicht wiederholen; der Playdate MUSS den Auftrag aus dem Puffer nehmen und DARF bei anderen dauerhaften 4xx den Puffer nicht blockieren.
- **FR-008**: Verhalten aus Spec 040 für abgelöste Fassungen bestehender Karten (Abhaken auf aktuelle, Auswahl 409) und 404 für nie zugestellte bestehende Karten MÜSSEN bleiben.

## Success Criteria *(mandatory)*

- **SC-001**: Keine Interaktion auf eine gelöschte Karte erreicht Queue, Concierge oder Rolle.
- **SC-002**: Ein Gerät zeigt nach dem nächsten Abruf bzw. spätestens 15 s nach einer Löschung (offener Strom) keine gelöschte Karte mehr.
- **SC-003**: Alte Clients laufen unverändert weiter.
