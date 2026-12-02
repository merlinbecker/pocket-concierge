# Feature Specification: Kartenlogik

> **Status:** teilweise umgesetzt, teils ersetzt durch Spec 023 und 042 · Stand 2026-12-01  
> Prüfung, Reparatur und Textkarte gelten. Geräteadapter liegen beim Kartenverteiler; gezeichnet wird künftig nur aus dem Tile-Raster (Spec 042).

> **Teilweise ersetzt durch [Spec 023 (Kartenverteiler)](../023-kartenverteiler/spec.md):** Geräteunabhängigkeit, Adapter und Geräteprofil (FR-018–020) liegen jetzt beim Kartenverteiler. Prüfung, Reparatur, Textkarte und Versionierung (FR-001–011, 021–026) gelten weiter und werden vom Kartenverteiler aufgerufen.

**Feature Branch**: `006-kartenlogik` (nur Spec, noch kein eigener Branch)

**Created**: 2026-11-28

**Status**: Spec geklärt (2026-11-28), bereit für `/speckit-plan`

**Input**: Backlog-Eintrag „Kartenlogik: Erzeugen, Validieren, Interaktion, Adapter“ (`docs/backlog/README.md`) und Auftrag: „Wie der Agent aus Eingaben Karten erzeugt, wie sie validiert, ausgewählt und auf Geräten dargestellt und bedient werden. Kartentypen und Themen der DSL; Karten passend zum Thema (z. B. To-do-Tageskarte aus ‚Ich muss noch die Spülmaschine ausräumen‘); strikte Validierung, Fallback auf Textkarte, nie ein Absturz; Versionierung der DSL; Interaktionen (abhaken, Auswahl, nächste Schritte) fließen als Eingaben zurück; Zustand einer Karte bleibt erhalten; geräteunabhängig erzeugt, von Adaptern pro Gerät gekürzt (Bezug zu Spec 004); Web-Kartensimulator in Playdate-Größe als Referenz-Renderer und Test; neue Darstellungen ohne Client-Update.“

## Überblick

Karten sind die einzige Ausgabe, die der Nutzer auf eingeschränkten Geräten sieht. Heute schreibt der Agent Karten direkt in der Playdate-Karten-DSL (`docs/karten-dsl.md`), der Server prüft sie grob und legt sie in eine Inbox, aus der der Playdate sie abholt. Diese Spec beschreibt die vollständige Kartenlogik: vom erkannten Thema einer Eingabe über eine geräteunabhängige Karte, ihre strenge Prüfung und ihren Zustand bis zur Darstellung pro Gerät und der Rückmeldung von Interaktionen. Sie ersetzt keinen Teil der Spec 004 (Device-Gateway), sondern liefert ihr den Inhalt, den die Adapter ausliefern.

## Clarifications

### Session 2026-11-28

- Offener Punkt aus dem Web-POC: Das Tileset `std` ist seit Spec 007 (FR-032) eine echte 16×16-Bitmap-Tilemap. Die Schrift ist noch eine Systemschrift mit Schwellwert und wirkt dadurch unruhig; für ein echtes Tilemap-Profil braucht es eine Bitmap-Schrift (z. B. 8×16-Glyphen als Tiles), identisch auf Web, Playdate und Brille. Im Plan dieser Spec festlegen. → Erledigt durch [Spec 010](../010-tilemap-und-schrift/spec.md): Tileset `std` und Bitmapschrift `pocket-8x16` (8×16, normal und fett, aus Terminus, OFL) liegen als Dateien im Playdate-Format unter `assets/`; die Web-UI zeichnet allen Text damit.
- Darstellung beim Abhaken? → Sofort „vorgemerkt“, bestätigt mit der Server-Karte (FR-016).
- Ausgabeformat des Agenten? → Generische Ansicht mit Adaptern; zum Start ein gemeinsames Profil für Playdate, G1 und Web: 400×240, 1 Bit, tilemap-basiert (FR-018).

### Nachtrag 2026-11-29 (Spec 012, Feedback des Nutzers)

- Wo stehen die Auswahlen? → Nicht mehr auf der Karte. `choices` erscheinen als **Aktionen** in einem Overlay, das A öffnet (↑↓ wählen, A bestätigen, B schließen); Format unverändert, Karten-DSL 1.2 ([Spec 012](../012-kartendarstellung/spec.md)).
- Wie wird abgehakt? → Ebenfalls über die Aktionen: Eintrag mit ↑↓ fokussieren, A öffnet die Aktionen mit „Abhaken“ bzw. „Wieder offen“ vorgewählt, A bestätigt. „Vorgemerkt“ (FR-016) bleibt unverändert.
- Offener Punkt: Der Playdate-Client (Lua) zeigt `choices` noch als Knöpfe und kennt `checklist` nicht; Umstellung auf die Aktionen (A kurz, B, ▲▼) mit SDK und Hardware (arc42 Kapitel 13).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Karten kommen immer an, auch wenn der Agent Unsinn ausgibt (Priority: P1)

Was der Agent ausgibt, wird geprüft, bevor es ein Gerät erreicht. Eine gültige Karte wird ausgeliefert, eine teilweise kaputte wird repariert (ungültige Teile entfernt, Überlanges gekürzt), und eine völlig unbrauchbare Ausgabe wird zur lesbaren Textkarte. Server und Client stürzen nie ab, und der Nutzer sieht nie rohe Steuerzeichen oder JSON-Reste.

**Why this priority**: Prinzip III der Verfassung ist nicht verhandelbar und Voraussetzung für alles andere. Eine Karte, die einen Client einfriert, macht das ganze Gerät unbrauchbar.

**Independent Test**: Ein Katalog absichtlich kaputter Agent-Ausgaben (kein JSON, abgeschnittenes JSON, falsche Feldtypen, unbekannte Elemente, zu lange Texte, zu viele Auswahlmöglichkeiten, unbekannte Version, leere Ausgabe) wird mit der Agent-Attrappe durchgespielt. Für jeden Fall entsteht genau eine darstellbare Karte, der Referenz-Renderer zeigt sie ohne Fehler, und der Server läuft weiter.

**Acceptance Scenarios**:

1. **Given** der Agent gibt eine gültige Karte aus, **When** sie geprüft wird, **Then** wird sie unverändert (bis auf die vom Server ergänzten Felder) ausgeliefert.
2. **Given** eine Karte mit einem unbekannten Elementtyp und sonst gültigem Inhalt, **When** sie geprüft wird, **Then** wird nur das unbekannte Element entfernt, der Rest ausgeliefert und die Reparatur protokolliert.
3. **Given** eine Karte mit einem Titel von 60 Zeichen und einer Liste mit zehn Einträgen, **When** sie geprüft wird, **Then** wird der Titel auf die erlaubte Länge gekürzt, die Liste auf die erlaubte Zahl Einträge gekürzt und das Kürzen sichtbar gemacht (z. B. „… und 4 weitere“).
4. **Given** der Agent gibt nur Fließtext oder abgeschnittenes JSON aus, **When** er geprüft wird, **Then** entsteht eine Textkarte mit dem lesbaren Teil der Antwort, ohne JSON-Reste, und mit mindestens einer Auswahl („Details“, „Nochmal“).
5. **Given** ein Feld hat einen falschen Typ (z. B. Auswahl als Text statt Liste, Fortschritt als Wort statt Zahl), **When** die Karte geprüft wird, **Then** wird das Feld verworfen oder auf einen gültigen Wert gesetzt, und der Auftrag endet nicht mit einem Fehler.
6. **Given** die Agent-Ausgabe ist leer oder der Agent bricht ab, **When** das Ergebnis geprüft wird, **Then** sieht der Nutzer eine Fehlerkarte mit verständlichem Text und der Auswahl „Nochmal“.

---

### User Story 2 - To-do per Sprache, Tageskarte zum Abhaken (Priority: P1)

Der Nutzer sagt „Ich muss noch die Spülmaschine ausräumen“. Der Concierge erkennt das Thema To-dos, trägt den Punkt ein und zeigt die Tageskarte „Heute: To-dos“ mit allen offenen Punkten. Ein Punkt lässt sich direkt auf der Karte abhaken; die Karte zeigt danach den neuen Stand. Das entspricht Szenario F in arc42 Kapitel 6.

**Why this priority**: Das ist der erste echte Anwendungsfall für den Web-Kartensimulator (Meilenstein 2) und zeigt, dass Karten mehr sind als Text: Thema erkennen, passende Kartenart wählen, Zustand halten, Interaktion zurückführen.

**Independent Test**: Im Web-Kartensimulator mit der Agent-Attrappe eine Texteingabe „Spülmaschine ausräumen“ senden: Es erscheint die Tageskarte mit dem Punkt. Punkt abhaken: Die Karte erscheint aktualisiert mit dem Punkt als erledigt; eine zweite To-do-Eingabe ergänzt dieselbe Tageskarte, statt eine zweite anzulegen.

**Acceptance Scenarios**:

1. **Given** keine To-dos für heute, **When** der Nutzer „Ich muss noch die Spülmaschine ausräumen“ sagt, **Then** zeigt das Gerät die Tageskarte „Heute: To-dos“ mit dem offenen Punkt „Spülmaschine ausräumen“.
2. **Given** die Tageskarte mit drei offenen Punkten, **When** der Nutzer einen Punkt abhakt, **Then** fließt das als Eingabe an den Concierge zurück, und das Gerät zeigt danach die Tageskarte mit diesem Punkt als erledigt.
3. **Given** die Tageskarte existiert schon, **When** der Nutzer ein weiteres To-do spricht, **Then** wird die bestehende Tageskarte ersetzt (neuer Stand), und auf dem Gerät gibt es weiterhin genau eine aktuelle Tageskarte.
4. **Given** der Nutzer fragt „Was steht heute an?“, **When** der Concierge antwortet, **Then** zeigt er die Tagesübersicht mit Datum, Terminen und To-dos statt der reinen To-do-Karte.
5. **Given** ein Punkt wurde abgehakt, **When** das Gerät neu startet oder die Karte später erneut abruft, **Then** ist der Punkt weiterhin erledigt.

---

### User Story 3 - Bedienen ohne Sprache über Auswahl und nächste Schritte (Priority: P1)

Jede Karte bietet auswählbare nächste Schritte (z. B. „Erledigt / Verschieben / Details“). Die Auswahl wird zur Eingabe in derselben Agent-Sitzung, mit Bezug auf Karte und Thema. Rückfragen kommen immer als Fragekarte mit Auswahl, damit der Nutzer ohne Sprechen antworten kann (Szenario C, Qualitätsziel 2).

**Why this priority**: Qualitätsziel 2 („Bedienbar ohne Sprache“) gilt für jede Ausgabe. Ohne zuverlässige Rückführung ist der Playdate nur ein Anzeigegerät.

**Independent Test**: Mit der Agent-Attrappe eine Fragekarte mit drei Auswahlmöglichkeiten erzeugen, im Simulator eine wählen: Beim Agenten kommt eine Eingabe an, die Karte, Thema und gewählten Wert eindeutig benennt. Dieselbe Auswahl zweimal senden (Netzabbruch): Es entsteht nur eine Eingabe.

**Acceptance Scenarios**:

1. **Given** eine Fragekarte mit „Deployen / Später“, **When** der Nutzer „Später“ wählt, **Then** erhält der Agent eine Eingabe, aus der hervorgeht, welche Karte, welches Thema und welcher Wert gewählt wurde.
2. **Given** eine Auswahl wurde gesendet, die Bestätigung des Servers ging aber verloren, **When** das Gerät sie erneut sendet, **Then** entsteht keine zweite Eingabe.
3. **Given** der Agent gibt eine Karte ohne Auswahl aus, **When** sie geprüft wird, **Then** ergänzt der Server mindestens einen Standard-Schritt (z. B. „OK“ oder „Details“), damit die Karte bedienbar bleibt.
4. **Given** der Agent stellt eine Rückfrage als Text ohne Auswahl, **When** die Ausgabe geprüft wird, **Then** wird sie als Fragekarte mit mindestens „Ja / Nein“ oder „Antworten per Sprache“ ausgeliefert.
5. **Given** der Nutzer wählt einen Schritt auf einer veralteten Karte (inzwischen ersetzt), **When** die Eingabe ankommt, **Then** erkennt der Agent, dass sich die Karte auf einen älteren Stand bezieht, und antwortet mit dem aktuellen Stand.

---

### User Story 4 - Web-Kartensimulator als Referenz-Renderer und Test (Priority: P2)

Ein Web-Kartensimulator zeigt Karten genau so, wie der Playdate sie zeigt: 400×240 Pixel, 1 Bit, dieselben Schriften, Abstände und Bedienlogik (Auswahl, Abhaken, Blättern, Scrollen). Er ist die verbindliche Referenz dafür, wie eine Karte aussieht, und dient als automatisierter Test: Ein Katalog von Beispielkarten wird gerendert und mit gespeicherten Referenzbildern verglichen.

**Why this priority**: ADR 19 und Meilenstein 2 stellen den Simulator vor den Playdate. Ohne Referenz lässt sich nicht prüfen, ob eine Karte „passt“ (Länge, Lesbarkeit), und Änderungen an der DSL würden den Playdate unbemerkt brechen.

**Independent Test**: Den Beispielkatalog im Simulator rendern lassen: Jede Karte passt ohne horizontalen Überlauf in das Display, und die Bilder stimmen mit den Referenzbildern überein. Eine absichtlich zu lange Karte wird als Verstoß gemeldet.

**Acceptance Scenarios**:

1. **Given** der Beispielkatalog, **When** der Simulator ihn rendert, **Then** gibt es für jede Karte ein Bild in 400×240 Pixeln, 1 Bit, und alle Bilder stimmen mit den Referenzbildern überein.
2. **Given** eine Karte, deren Inhalt höher ist als das Display, **When** der Simulator sie rendert, **Then** ist sie wie auf dem Playdate scrollbar, und der Test meldet, ob die Kernaussage ohne Scrollen sichtbar ist.
3. **Given** eine Karte rendert im Simulator und auf dem Playdate, **When** beide verglichen werden, **Then** stimmen Inhalt, Reihenfolge, Umbrüche und Auswahl überein (Abweichungen nur bei Schrift-Antialiasing, die es in 1 Bit nicht gibt).
4. **Given** ein Elementtyp ist dem Simulator unbekannt, **When** er eine Karte damit rendert, **Then** überspringt er das Element wie der Playdate und zeigt den Rest.

---

### User Story 5 - Geräteunabhängige Karten, pro Gerät gekürzt (Priority: P2)

Der Agent beschreibt eine Karte einmal, geräteunabhängig: Thema, Titel, Kernaussage, Details, Einträge, nächste Schritte. Der Adapter des Zielgeräts (Spec 004) macht daraus die passende Darstellung: auf dem Playdate eine DSL-Karte, in der Brille wenige Zeilen Text, im Web die volle Ansicht, auf E-Ink ein Bild. Was nicht passt, kürzt der Adapter nach festen Regeln, ohne die Kernaussage oder die nächsten Schritte zu verlieren.

**Why this priority**: Vision und ADR 11 verlangen viele Geräte ohne Logik im Client. Für Meilenstein 2 und 3 reicht ein Gerät (Playdate-Größe); die Trennung muss aber jetzt angelegt werden, damit weitere Geräte keinen Umbau erzwingen.

**Independent Test**: Dieselbe Tageskarte für ein Gerät mit Playdate-Fähigkeiten und für ein Gerät „nur drei Zeilen Text“ ausgeben: Beide zeigen Titel und Kernaussage; das Kurztext-Gerät zeigt die ersten offenen Punkte und „+N weitere“, und beide bieten dieselben nächsten Schritte, soweit das Gerät Auswahl kann.

**Acceptance Scenarios**:

1. **Given** eine Karte mit zehn Einträgen, **When** sie an ein Playdate-Gerät geht, **Then** zeigt sie die erlaubte Höchstzahl Einträge und einen Hinweis auf den Rest mit der Auswahl „Mehr“.
2. **Given** eine Karte für ein Gerät, das nur Text kann, **When** der Adapter sie umsetzt, **Then** bleiben Titel, Kernaussage und die Zahl offener Einträge erhalten; Icons und Balken werden zu Text.
3. **Given** ein Gerät meldet, dass es keine Auswahl kann (E-Ink), **When** eine Fragekarte ansteht, **Then** zeigt es die Frage mit dem Hinweis, auf einem anderen Gerät zu antworten.

---

### User Story 6 - Neue Darstellungen ohne Client-Update, mit Versionierung (Priority: P3)

Neue Kartenarten und Themen entstehen auf dem Server, nicht im Client. Die DSL hat eine Versionsnummer; erweitert wird sie nach festen Regeln. Ein Gerät meldet, welche DSL-Version es kann, und bekommt nur Karten, die es darstellen kann. Ältere Geräte bekommen eine herabgestufte, aber lesbare Fassung.

**Why this priority**: Prinzip II der Verfassung und ADR 4. Wichtig für die Langlebigkeit, aber erst relevant, sobald die DSL nach Version 1 wächst.

**Independent Test**: Ein neues Element (z. B. die abhakbare Liste) an einen Client schicken, der nur Version 1 meldet: Er bekommt stattdessen eine Liste mit Häkchen-Zeichen und stürzt nicht ab. Ein neues Thema (z. B. „Einkaufsliste“) nur über die Agent-Anweisung und Kartenvorlagen anlegen, ohne den Client zu ändern: Es erscheint korrekt im Simulator.

**Acceptance Scenarios**:

1. **Given** ein Gerät meldet DSL-Version 1, **When** eine Karte ein Element einer späteren Version enthält, **Then** liefert der Adapter eine Fassung nur mit Version-1-Elementen, die denselben Inhalt lesbar zeigt.
2. **Given** eine Karte gibt eine Version an, die der Server nicht kennt, **When** sie geprüft wird, **Then** wird sie als ungültig behandelt und als Textkarte ausgeliefert.
3. **Given** ein neues Thema wird eingeführt, **When** der Agent dafür Karten erzeugt, **Then** sind weder ein Client-Update noch eine Änderung am Renderer nötig, solange nur vorhandene Elementtypen verwendet werden.

### Edge Cases

- Der Agent gibt mehrere Karten in einer Antwort aus, eine davon ist kaputt: Die gültigen werden ausgeliefert, die kaputte wird repariert oder fällt weg; es entsteht keine zusätzliche Textkarte mit der ganzen Antwort, solange mindestens eine gültige Karte existiert.
- Der Agent gibt mehr als die erlaubte Zahl Karten in einer Antwort aus (Textwand in Kartenform): Der Server liefert höchstens die Höchstzahl (Annahme: 5) und hängt eine Auswahl „Mehr“ an die letzte.
- Eine Interaktion kommt für eine Karte an, die es auf dem Server nicht mehr gibt (gelöscht, ältere Instanz): Der Agent bekommt den gewählten Wert ohne Kartenbezug und einen Hinweis darauf; der Nutzer sieht eine aktuelle Karte.
- Der Nutzer hakt offline mehrere Punkte nacheinander ab: Die Interaktionen gehen in Reihenfolge und einzeln idempotent raus, sobald Netz da ist; der Endstand stimmt.
- Zwei Geräte haken denselben Punkt gleichzeitig ab: Abhaken ist idempotent; der Punkt ist einmal erledigt, beide Geräte bekommen denselben neuen Stand.
- Der Nutzer nimmt ein Abhaken zurück: Das ist eine eigene Interaktion („wieder offen“), kein Sonderfall.
- Ein Text enthält Steuerzeichen, Emojis oder Zeichen, die die Playdate-Schrift nicht kennt: Sie werden ersetzt oder entfernt, die Karte bleibt darstellbar.
- Ein Text enthält unpaarige Formatierungszeichen (`*`, `_`): Die Formatierung wird verworfen, der Text bleibt lesbar.
- Ein Bild- oder Tileset-Verweis zeigt auf ein fehlendes Asset: Das Element wird durch einen Platzhalter oder das Standard-Icon ersetzt.
- Zwischenkarten („Verstanden“, „Arbeite daran“) für einen Auftrag: Sie werden durch das Ergebnis des Auftrags ersetzt, damit der Nutzer nicht durch veraltete Statuskarten blättern muss.
- Tageswechsel: Die Tageskarte des Vortags wird zu einer abgeschlossenen Karte; offene Punkte erscheinen auf der neuen Tageskarte (Übergabe macht der Concierge, z. B. in der Nachtwartung).
- Quota leer: Interaktionen werden angenommen und quittiert („abgelegt“), die aktualisierte Karte kommt nach dem Reset (Spec 003). Die Karte zeigt bis dahin den alten Stand mit dem Hinweis „wartet“.

## Requirements *(mandatory)*

### Functional Requirements

**Themen und Kartenarten**

- **FR-001**: Das System MUSS einen festen, erweiterbaren Katalog von Kartenarten (Vorlagen) führen. Version 1 umfasst mindestens: Status/Fortschritt, Ergebnis, Frage/Bestätigung, Fehler, Notiz abgelegt, To-do-Tageskarte, Tagesübersicht (Datum, Termine, To-dos).
- **FR-002**: Jede Karte MUSS ein Thema tragen (z. B. To-dos, Kalender, Notizen, Code-Projekt, System), damit Geräte und Adapter Karten gruppieren, ersetzen und gezielt anzeigen können.
- **FR-003**: Der Agent MUSS zu jeder Eingabe das Thema bestimmen und eine dazu passende Kartenart wählen. Die Zuordnung Thema → Kartenart steht in der Agent-Anweisung, nicht im Client.
- **FR-004**: Für Themen mit dauerhaftem Inhalt (To-do-Tageskarte, Tagesübersicht) MUSS eine Karte einen stabilen Schlüssel haben. Eine neue Karte mit demselben Schlüssel ersetzt die alte auf allen Geräten; es gibt je Schlüssel genau einen aktuellen Stand.
- **FR-005**: Die DSL MUSS ein Element für abhakbare Einträge bieten, bei dem jeder Eintrag eine eigene Kennung, einen Text und einen Zustand (offen/erledigt) hat und einzeln bedienbar ist.

**Validierung und Fallback**

- **FR-006**: Jede Agent-Ausgabe MUSS vor der Auslieferung gegen die Regeln der angegebenen DSL-Version geprüft werden: Pflichtfelder, erlaubte Werte für Kartenart, bekannte Elementtypen der Version, Feldtypen und Wertebereiche, Höchstlängen und Höchstzahlen (Titel 30 Zeichen, Zeilen 40 Zeichen, Listen 6 Einträge, Auswahl 4, Karten pro Antwort 5).
- **FR-007**: Die Prüfung MUSS reparieren statt verwerfen, wo das ohne Sinnverlust geht: ungültige Elemente entfernen, Überlanges kürzen (mit sichtbarem Hinweis), fehlende optionale Felder mit Standardwerten belegen.
- **FR-008**: Ist eine Ausgabe nicht als Karte verwertbar, MUSS sie als Textkarte ausgeliefert werden: der lesbare Text ohne JSON- oder Steuerreste, gekürzt nach den Regeln der DSL, mit mindestens einer Auswahl.
- **FR-009**: Keine Agent-Ausgabe, so fehlerhaft sie ist, DARF den Server-Prozess, den Auftrag oder einen Client zum Absturz oder Hängen bringen. Fehler bei der Prüfung selbst führen zur Textkarte bzw. Fehlerkarte.
- **FR-010**: Jede Reparatur und jeder Fallback MUSS protokolliert werden (Art der Abweichung, Auftrag), damit die Agent-Anweisung gezielt verbessert werden kann.
- **FR-011**: Jede ausgelieferte Karte MUSS mindestens einen auswählbaren nächsten Schritt haben, sofern das Zielgerät Auswahl kann (Qualitätsziel 2). Fehlt er, ergänzt das System einen Standard-Schritt passend zur Kartenart.

**Interaktion und Zustand**

- **FR-012**: Auswahl, Abhaken (und Zurücknehmen), Blättern zu „Mehr“ und das Wählen nächster Schritte MÜSSEN als Eingabe in derselben Agent-Sitzung ankommen, mit Bezug auf Kartenschlüssel bzw. Karte, Stand der Karte, Thema, Eintrag (falls vorhanden) und gewählten Wert.
- **FR-013**: Jede Interaktion MUSS eine vom Gerät vergebene Kennung tragen und idempotent sein: Wiederholtes Senden erzeugt genau eine Eingabe.
- **FR-014**: Der Zustand einer Karte (z. B. erledigte To-dos) MUSS über Neustarts von Server, Agent und Gerät erhalten bleiben und beim nächsten Abruf wieder so erscheinen.
- **FR-015**: Das Gerät MUSS eine gesendete Interaktion sofort sichtbar quittieren (z. B. „gesendet“, „wartet“), bevor die aktualisierte Karte da ist.
- **FR-016**: Der Abhak-Zustand MUSS sofort auf dem Gerät als „vorgemerkt“ dargestellt werden (auch offline, z. B. durchgestrichen mit Markierung) und wird erst mit der aktualisierten Karte vom Server zu „erledigt“; meldet der Server etwas anderes, gilt der Server (geklärt am 2026-11-28).
- **FR-017**: Zwischenkarten eines Auftrags (Verstanden, Arbeite daran) MÜSSEN durch dessen Ergebnis ersetzt werden.

**Geräteunabhängigkeit und Adapter**

- **FR-018**: Karten MÜSSEN geräteunabhängig vorliegen und erst durch den Adapter des Zielgeräts (Spec 004) in dessen Darstellung übersetzt werden. Geklärt am 2026-11-28: Der Agent gibt eine geräteunabhängige generische Ansicht aus; Adapter erzeugen daraus die Gerätedarstellung, die Karten-DSL wird das Format des ersten Adapters. Zum Start laufen **Playdate, Even Realities G1 und Web gleich**: ein gemeinsames Profil mit 400×240 Pixeln, 1 Bit, tilemap-basiert. Gerätespezifische Adapter (andere Auflösungen, Farben, Kurztext) folgen später.
- **FR-019**: Adapter MÜSSEN nach festen Regeln kürzen, mit dieser Rangfolge: Titel und Kernaussage bleiben immer, dann nächste Schritte, dann offene Einträge, dann Details. Gekürztes wird als „+N weitere“ bzw. Auswahl „Mehr“ angezeigt.
- **FR-020**: Ein Gerät MUSS die höchste DSL-Version melden, die es darstellen kann; der Adapter MUSS Karten auf diese Version herabstufen (z. B. abhakbare Liste → Liste mit Häkchen-Zeichen), statt sie zu verwerfen.

**Versionierung**

- **FR-021**: Jede Karte MUSS ihre DSL-Version angeben. Das System MUSS die Version prüfen und darf sie nicht stillschweigend überschreiben.
- **FR-022**: Erweiterungen innerhalb einer Hauptversion MÜSSEN abwärtskompatibel sein (nur neue optionale Felder und Elementtypen, die alte Clients überspringen können). Inkompatible Änderungen erfordern eine neue Version und eine Herabstufungsregel im Adapter.
- **FR-023**: `docs/karten-dsl.md` MUSS je Version die Felder, Elemente, Grenzen und eine Änderungsliste führen.

**Referenz-Renderer und Test**

- **FR-024**: Der Web-Kartensimulator MUSS Karten in 400×240 Pixeln, 1 Bit, mit derselben Aufteilung (Kopf, Inhalt, Auswahl, Fuß), denselben Grenzen und derselben Bedienlogik wie der Playdate-Client darstellen und gilt als Referenz bei Abweichungen.
- **FR-025**: Es MUSS einen Beispielkatalog geben: je Kartenart mindestens eine gültige Karte sowie die kaputten Fälle aus User Story 1. Der Katalog MUSS im Simulator automatisiert rendern und gegen Referenzbilder geprüft werden können, ohne echten Agenten und ohne Playdate.
- **FR-026**: Neue Kartenarten und Themen MÜSSEN ohne Client-Update auskommen, solange sie nur vorhandene Elementtypen nutzen; neue Elementtypen kommen zuerst in den Simulator und die DSL-Doku, dann in den Playdate-Client.

### Key Entities

- **Thema**: Bereich, zu dem eine Eingabe gehört (To-dos, Kalender, Notizen, Code-Projekt, System …). Bestimmt die Kartenart und die Gruppierung auf dem Gerät.
- **Kartenart (Vorlage)**: Feste Form einer Karte für einen Zweck (Tageskarte, Frage, Ergebnis …) mit Pflichtinhalten und Standard-Schritten.
- **Karte**: Eine Ausgabe des Agenten; hat Version, Thema, Kartenart, Titel, Kernaussage, Elemente, nächste Schritte, optional einen Kartenschlüssel und einen Stand (fortlaufend). Der Server ergänzt Kennung, Auftrag und Zeitpunkt.
- **Kartenschlüssel**: Stabile Kennung für Karten mit dauerhaftem Inhalt (z. B. „To-dos für einen Tag“); verbindet alle Stände derselben Karte.
- **Eintrag**: Einzelner bedienbarer Punkt einer Karte (z. B. ein To-do) mit eigener Kennung und Zustand.
- **Interaktion**: Bedienung auf dem Gerät (Auswahl, Abhaken, Zurücknehmen, Mehr) mit eigener Kennung, Bezug auf Karte, Stand und Eintrag; wird zur Eingabe für den Agenten.
- **Geräteprofil**: Fähigkeiten eines Geräts aus der Registry (Spec 004): Ausgabeart, Bildschirmgröße, unterstützte DSL-Version, Auswahl ja/nein.
- **Prüfbericht**: Protokolleintrag zu Reparaturen und Fallbacks je Karte.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Für 100 % der Fälle im Katalog kaputter Ausgaben entsteht eine darstellbare Karte; es gibt 0 Abstürze von Server oder Client und 0 Aufträge, die wegen einer Karte im Zustand Fehler enden.
- **SC-002**: Vom Sprechen „Ich muss noch die Spülmaschine ausräumen“ bis zur aktualisierten Tageskarte sind für den Nutzer genau eine Eingabe und null weitere Schritte nötig; Abhaken eines Punkts braucht höchstens drei Tasten- bzw. Kurbelaktionen.
- **SC-003**: Jede ausgelieferte Karte auf einem auswahlfähigen Gerät bietet mindestens einen nächsten Schritt (100 % im Katalog und in einer Woche Echtbetrieb).
- **SC-004**: Ein abgehakter Punkt ist nach Neustart von Server und Gerät in 100 % der Tests weiter erledigt.
- **SC-005**: Doppelt gesendete Interaktionen erzeugen in 100 % der Tests genau eine Eingabe.
- **SC-006**: Der Anteil der Agent-Ausgaben, die als Textkarte-Fallback enden, liegt nach Abstimmung der Agent-Anweisung unter 5 % (gemessen über den Prüfbericht).
- **SC-007**: Alle Karten des Beispielkatalogs rendern im Simulator ohne Abweichung von den Referenzbildern; die Kernaussage ist bei jeder Katalogkarte ohne Scrollen sichtbar.
- **SC-008**: Mindestens eine neue Kartenart (z. B. Einkaufsliste) lässt sich ohne Änderung am Playdate-Client und am Simulator einführen.

## Assumptions

- Grenzwerte aus `docs/karten-dsl.md` gelten weiter: Titel 30 Zeichen, sechs Zeilen à 40 Zeichen, Listen 6 Einträge, Auswahl 4. Neu als Annahme: höchstens 5 Karten pro Antwort; Kürzen wird immer sichtbar gemacht.
- Quelle der Wahrheit für Inhalte wie To-dos ist das Gedächtnis des Concierge (`todos.md`, arc42 Kap. 8). Der Kartenzustand auf dem Server ist der zuletzt ausgelieferte Stand, den Geräte offline anzeigen; eine Interaktion ändert den Inhalt erst über den Concierge.
- Die Zuordnung Thema → Kartenart und der Katalog der Kartenarten liegen in der Agent-Anweisung (Beispiel im Repo, echte Fassung über `PDC_AGENT_PROMPT`) und in Kartenvorlagen auf dem Server, nie im Client.
- Tageswechsel ist Mitternacht in der Zeitzone der Instanz; offene To-dos übernimmt der Concierge auf die neue Tageskarte, erledigte bleiben auf der Karte des Vortags.
- Die Agent-Attrappe (`PDC_AGENT=echo`) wird so erweitert, dass sie Katalogkarten und kaputte Ausgaben liefern kann (Prinzip V); Tests brauchen weder echten Agenten noch Hardware.
- Zum Start gilt ein gemeinsames Geräteprofil „400×240, 1 Bit, tilemap-basiert, DSL-Version 1, Auswahl ja“ für Web-Simulator, Playdate und Even Realities G1, die dieselbe Darstellung zeigen. Risiko: Die G1 hat ein eigenes natives Displayformat; im Plan ist gegen die aktuelle MentraOS-Doku zu prüfen, wie das 400×240-Bild dort eingepasst wird (skalieren, Rand oder Ausschnitt).
- Elemente `image` und `anim` (DSL „ab V2“) und absolute Positionierung sind nicht Teil dieses Vorhabens; sie bleiben in der DSL beschrieben und werden vom Referenz-Renderer übersprungen.
- Abhängigkeiten: Spec 002 (Eingangs-Queue) für Interaktionen als Einträge, Spec 003 (Quota) für das Verhalten bei leerer Quota, Spec 004 (Device-Gateway) für Registry, Geräteprofile, Adapter und Auslieferung.

## Befunde: Ist-Stand und Karten-DSL

Abgleich von `docs/karten-dsl.md` und `server/agent_prompt.example.md` mit `server/main.py` und `playdate/source/` (Stand 2026-11-28):

1. **Version wird überschrieben statt geprüft**: Die Prüfung setzt jede Karte auf Version 1, egal was der Agent angibt. Eine Versionsprüfung findet nicht statt (betrifft FR-021).
2. **Prüfung nur grob**: Geprüft wird nur, ob es Elemente gibt und ob jedes Element einen Typ hat. Nicht geprüft werden Kartenart (`kind`), bekannte Elementtypen, Feldtypen und Wertebereiche, Zeilenlänge (40 Zeichen), Zeilenzahl (6) und Listenlänge (6; kürzt nur der Playdate-Client beim Zeichnen). Der Titel ist kein Pflichtfeld, sondern wird mit „Antwort“ belegt.
3. **Grenze nicht aus der DSL**: Der Server kürzt auf 12 Elemente; diese Grenze steht nicht in der DSL.
4. **Auswahl ohne Wert möglich**: Auswahlmöglichkeiten ohne `value` werden durchgelassen; der Client sendet dann einen leeren Wert.
5. **Möglicher Auftragsfehler durch falschen Feldtyp**: Ist `choices` eine Zahl statt einer Liste, wirft die Prüfung einen Fehler; der Auftrag endet als Fehlerkarte „Fehler“ statt als reparierte Karte. Kein Server-Absturz, aber gegen den Geist von Prinzip III.
6. **Kaputte Karten verschwinden still**: Eine `CARD:`-Zeile mit kaputtem JSON oder unbrauchbarem Inhalt wird ohne Protokoll verworfen. Gibt es keine gültige Karte, wird die gesamte Antwort zur Textkarte, einschließlich der rohen `CARD:`-Zeilen mit JSON-Resten. Die Textkarte hat keine Auswahl.
7. **Kein Thema, kein Kartenschlüssel, kein Zustand**: Die DSL kennt weder Thema noch stabilen Schlüssel; die Tabelle `cards` speichert nur Auftrag, Inhalt und Zeitpunkt. Eine aktualisierte Tageskarte ist eine neue Karte im Strom; die alte bleibt im Cache des Playdate (bis zu 30 Karten) stehen.
8. **Kein Abhaken**: Die DSL hat kein Element für abhakbare Einträge; Szenario F (arc42 Kap. 6) ist damit nicht darstellbar. Der Playdate kann nur eine Auswahl pro Karte senden, keinen Bezug auf einen Eintrag.
9. **Interaktion ohne Kontext**: Der Server gibt dem Agenten nur „Der Nutzer hat auf Karte N gewählt: Wert“; N ist die laufende Nummer in der Inbox, die der Agent nicht kennt. Titel, Thema und Inhalt der Karte fehlen.
10. **Zwischenkarten bleiben stehen**: „Verstanden“ und „Arbeite daran“ werden als eigene Karten abgelegt und nie durch das Ergebnis ersetzt.
11. **Karten sind Playdate-spezifisch**: Agent-Anweisung und Karten sind auf 400×240 und die Playdate-DSL zugeschnitten; eine generische Ansicht und Adapter (arc42 Kap. 5 und 8, ADR 11) gibt es noch nicht.
12. **DSL-Funktionen ohne Umsetzung**: `tileset`, absolute Positionierung mit `x`/`y` (laut DSL schon in Version 1) und die V2-Elemente `image`, `anim` setzt der Renderer nicht um. Der Asset-Endpunkt existiert, wird aber vom Client nicht genutzt. Icons zeichnet der Client als Zeichen im Rahmen (in der DSL so dokumentiert).
13. **Keine Fähigkeitsmeldung**: Der Client meldet keine DSL-Version; der Server kann nicht herabstufen.
14. **Übereinstimmungen**: Server ergänzt `id`, `job`, `ts` wie in der DSL beschrieben; Titel wird auf 30 Zeichen, Auswahl auf 4 gekürzt; der Client überspringt unbekannte Elementtypen und ordnet `kind` dem Kopf-Icon zu; Interaktionen tragen eine Kennung vom Gerät und werden serverseitig idempotent behandelt.

## Betroffene arc42-Kapitel

- **Kap. 1 (Einführung und Ziele)**: Qualitätsziel 2 „Bedienbar ohne Sprache“ wird über FR-011 messbar gemacht; Anwendungsfall To-dos.
- **Kap. 5 (Bausteinsicht)**: Card-Service erweitert um Themen, Kartenvorlagen, Kartenschlüssel und Zustand, strenge Prüfung mit Prüfbericht; Interaction-API mit Kartenbezug; Playdate-Renderer und Web-Kartensimulator als Referenz-Renderer; Adapter im Gateway.
- **Kap. 6 (Laufzeitsicht)**: Szenario C (Auswahl mit Kartenbezug, Idempotenz) und Szenario F (Tageskarte ersetzen statt neu anlegen, Abhaken eines Eintrags) präzisieren; neues Szenario „Kaputte Agent-Ausgabe wird zur Textkarte“.
- **Kap. 8 (Querschnittliche Konzepte)**: Generische Ansicht (Kürzungsregeln, Geräteprofil, DSL-Version) und Agent-Anweisung (Themen, Kartenarten, Regeln) ergänzen; Gedächtnis als Quelle der Wahrheit für Karteninhalte.
- **Kap. 9 (Architekturentscheidungen)**: ADR 4 um Versionierungs- und Herabstufungsregel ergänzen; ADR 19 um die Rolle des Simulators als Referenz-Renderer und Test; ggf. neue ADR zur Antwort auf FR-018.
- **Kap. 10 (Qualitätsszenarien)**: Szenario „kaputte Ausgabe → Textkarte, kein Absturz“ und „Karte passt ohne Scrollen“.
- **Kap. 11 (Risiken)**: Agent hält sich nicht an das Format (Fallback-Quote), Abweichungen zwischen Simulator und Playdate.
- **Kap. 12 (Meilensteine)**: Meilenstein 2 (Web-Kartensimulator) und 3 (Renderer für `text`, `list`, `icon`, `bar`, `choices`, dazu abhakbare Liste).
- **Kap. 13 (Offene Fragen)**: Die offene Frage, ob der Concierge Geräte-Ausgaben selbst oder über Subagenten erzeugt, hängt mit FR-018 zusammen.
- **Außerhalb arc42**: `docs/karten-dsl.md` (Version, Thema, Schlüssel, abhakbare Liste, Änderungsliste), `server/agent_prompt.example.md`.
