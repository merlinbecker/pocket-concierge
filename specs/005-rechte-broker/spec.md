# Feature Specification: Rechte- und Tool-Broker

**Feature Branch**: noch keiner (Phase „specify“)

**Created**: 2026-11-28

**Status**: Spec geklärt (2026-11-28), bereit für `/speckit-plan`

**Input**: `docs/vision.md` (3.7 Rechte- und Tool-Broker, Ausbaustufe 6, offene Frage „selbst bauen oder bestehendes MCP-Gateway“), ADR 9 und ADR 22. Auftrag: „Der Broker hält alle Tokens externer Dienste, der Agent sieht nie ein Token. Genau ein MCP-Server für die Agenten mit den jeweils erlaubten Tools. Rechte je Rolle und je Tool (lesen, schreiben, nur mit Bestätigung). Bestätigung durch den Nutzer über eine Ansicht bzw. ein Gerät. Protokoll aller Aufrufe. Anmeldung bei Diensten im Broker. Widerruf. Trennung vom Agenten. Ausdrücklich nicht die Claude-Anmeldung verwalten. Übergang vom heutigen Stand (Bau-Rolle mit fine-grained PAT direkt).“

## Überblick

Heute hängen externe Zugänge direkt an den Rollen: Die Bau-Rolle ist mit einem fine-grained PAT bei `git` und `gh` angemeldet (ADR 22), das Token liegt also in Reichweite einer Sitzung mit Shell-Zugriff. Der Broker ändert das: Er ist die einzige Stelle, die Zugangsdaten externer Dienste (GitHub, Kalender, Mail, To-do) kennt. Jede Rolle sieht genau einen MCP-Server, den des Brokers, und darin nur die Tools, die ihr erlaubt sind. Schreibende oder heikle Aufrufe kann der Nutzer einzeln bestätigen, auf dem Gerät, das er gerade in der Hand hat. Jeder Aufruf steht im Protokoll.

Grenze: Die eingebauten Werkzeuge von Claude Code (Shell, Dateien, Websuche) laufen nicht über den Broker. Sie werden über die Claude-Code-Einstellungen und Netzwerkregeln eingeschränkt. Die Claude-Anmeldung selbst (Abo) verwaltet der Broker nie.

## Clarifications

### Session 2026-11-28

- Wie kommt `git push` zu GitHub? → Übergangsweise eigenes, auf die Repos beschränktes Token für git; API über den Broker.
- Wie viel Inhalt ins Protokoll? → Metadaten und gekürzte Argumente (FR-018).
- Dienste in Version 1? → GitHub und Plaud (MCP, für die Wissens-Rolle). To-dos stehen vorerst nur im Gedächtnis des Concierge und laufen nicht über den Broker.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Rollen nutzen externe Dienste, ohne ein Token zu sehen (Priority: P1)

Eine Rolle braucht etwas von einem externen Dienst, etwa die offenen Issues eines Repos. Sie ruft das passende Tool im MCP-Server des Brokers auf. Der Broker prüft, ob diese Rolle das Tool nutzen darf, führt den Aufruf mit dem gespeicherten Zugang aus und gibt nur das Ergebnis zurück. Weder in den Einstellungen der Rolle noch in ihrer Umgebung, ihren Dateien oder ihrem Gesprächsverlauf taucht je ein Token auf.

**Why this priority**: Das ist der Kern von ADR 9 und Prinzip VI. Ohne ihn hat der Broker keinen Zweck.

**Independent Test**: Mit einem Attrappen-Dienst, der nur ein bestimmtes Test-Token akzeptiert: Die Rolle ruft ein Lese-Tool auf und bekommt das Ergebnis. Anschließend wird alles, was die Rolle erreichen kann (Arbeitsverzeichnis, Umgebung, Einstellungen, Verlauf, Prozessliste), nach dem Test-Token durchsucht: kein Treffer.

**Acceptance Scenarios**:

1. **Given** im Broker ist ein Dienst angemeldet und die Rolle darf dessen Lese-Tool nutzen, **When** die Rolle das Tool aufruft, **Then** bekommt sie das Ergebnis, und der Aufruf steht im Protokoll.
2. **Given** eine Rolle mit Shell-Zugriff, **When** sie versucht, die Zugangsdaten des Brokers zu lesen (Dateien, Umgebung, Prozesse des Brokers), **Then** scheitert das an fehlenden Rechten.
3. **Given** eine Rolle ist mit dem Broker verbunden, **When** sie die Liste ihrer Tools abfragt, **Then** sieht sie nur die Tools, die ihr erlaubt oder mit Bestätigung erlaubt sind, keine verbotenen.
4. **Given** der Broker läuft nicht, **When** eine Rolle ein Tool aufruft, **Then** bekommt sie eine verständliche Fehlermeldung („Broker nicht erreichbar“), und die Rolle selbst läuft weiter.

---

### User Story 2 - Rechte je Rolle und je Tool festlegen (Priority: P1)

Der Nutzer legt fest, welche Rolle welches Tool wie nutzen darf: erlaubt, nur mit Bestätigung oder verboten. Tools sind als lesend oder schreibend gekennzeichnet, damit sich sinnvolle Voreinstellungen ergeben: Lesen ist für die zuständige Rolle erlaubt, Schreiben braucht eine Bestätigung, alles andere ist verboten. Der Broker setzt die Regel bei jedem Aufruf durch, unabhängig davon, was die Rolle behauptet.

**Why this priority**: Ohne Rechte wäre der Broker nur ein Token-Versteck. Erst die Regeln machen Zugriffe kontrollierbar.

**Independent Test**: Für zwei Rollen unterschiedliche Regeln auf dasselbe Tool setzen. Rolle A darf, Rolle B bekommt eine Ablehnung, ohne dass der Attrappen-Dienst aufgerufen wird.

**Acceptance Scenarios**:

1. **Given** ein Tool ist für Rolle A erlaubt und für Rolle B verboten, **When** beide es aufrufen, **Then** wird nur der Aufruf von A ausgeführt; B bekommt eine Ablehnung mit Begründung, und beide Aufrufe stehen im Protokoll.
2. **Given** ein neu angemeldeter Dienst ohne eigene Regeln, **When** eine Rolle eines seiner Tools aufruft, **Then** gilt die Voreinstellung: Lese-Tools für Rollen, denen der Dienst zugeordnet ist, erlaubt; Schreib-Tools nur mit Bestätigung; für alle anderen Rollen verboten.
3. **Given** der Nutzer ändert eine Regel, **When** die Rolle das Tool danach aufruft, **Then** gilt sofort die neue Regel, ohne Neustart des Brokers.
4. **Given** eine Rolle gibt sich in einem Aufruf als eine andere Rolle aus, **When** der Broker den Aufruf prüft, **Then** zählt nur die Identität, mit der die Verbindung hergestellt wurde, nicht eine Angabe im Aufruf.
5. **Given** ein Subagent einer Rolle ruft ein Tool auf, **When** der Broker prüft, **Then** gelten die Rechte der Rolle, zu der der Subagent gehört.

---

### User Story 3 - Heikle Aufrufe auf dem Gerät bestätigen (Priority: P1)

Will eine Rolle etwas tun, das nur mit Bestätigung erlaubt ist (eine Mail senden, einen Termin anlegen, einen Pull Request mergen), hält der Broker den Aufruf an und legt dem Nutzer eine Bestätigungsansicht vor: welche Rolle, welches Tool, was genau, mit den Optionen „Ausführen“ und „Ablehnen“. Die Ansicht erscheint dort, wo der Nutzer gerade ist (Web-Dashboard, Handy, Playdate, Brille), über das Gateway und die Geräte-Ansichten aus Spec 004 und als Auswahl-Karte nach Spec 006. Erst nach „Ausführen“ geht der Aufruf an den Dienst (arc42, Laufzeitsicht, Szenario E).

**Why this priority**: Ausdrücklich gefordert und Grundlage für Schreibrechte bei Mail und Kalender (Qualitätsszenario „Agent will eine Mail senden: ohne Bestätigung passiert nichts“).

**Independent Test**: Mit einem Attrappen-Gerät, das die Bestätigungsansicht empfängt und eine Auswahl zurückschickt: Bei „Ausführen“ wird der Attrappen-Dienst genau einmal aufgerufen, bei „Ablehnen“ oder Ablauf gar nicht.

**Acceptance Scenarios**:

1. **Given** ein Tool mit der Regel „nur mit Bestätigung“, **When** eine Rolle es aufruft, **Then** erhält der Nutzer eine Bestätigungsansicht mit Rolle, Tool und einer verständlichen Zusammenfassung der Argumente, und der Dienst wird noch nicht aufgerufen.
2. **Given** eine offene Bestätigung, **When** der Nutzer „Ausführen“ wählt, **Then** wird der Aufruf genau einmal ausgeführt, und die Rolle bekommt das Ergebnis.
3. **Given** eine offene Bestätigung, **When** der Nutzer „Ablehnen“ wählt, **Then** bekommt die Rolle die Antwort „vom Nutzer abgelehnt“, und der Dienst wird nicht aufgerufen.
4. **Given** eine offene Bestätigung, **When** der Nutzer innerhalb der Frist nicht antwortet, **Then** verfällt sie; die Rolle bekommt „nicht bestätigt, abgelaufen“ und kann den Auftrag parken.
5. **Given** dieselbe Bestätigung erreicht mehrere Geräte, **When** der Nutzer auf einem davon antwortet, **Then** gilt die erste Antwort; auf den anderen Geräten verschwindet die Ansicht bzw. zeigt „bereits entschieden“.
6. **Given** die Quota ist leer und die Rolle pausiert, **When** der Nutzer eine offene Bestätigung beantwortet, **Then** geht die Entscheidung nicht verloren; die Rolle erfährt sie, sobald sie weiterarbeitet.

---

### User Story 4 - Dienste im Broker anmelden und widerrufen (Priority: P2)

Der Nutzer meldet einen externen Dienst im Broker an, über eine Ansicht im Web-Dashboard: entweder über den Anmeldeweg des Dienstes (Weiterleitung und Zustimmung) oder durch Eingabe eines Tokens, etwa des fine-grained PAT für GitHub. Das Token geht dabei nie durch eine Rolle, eine Inbox oder einen Gesprächsverlauf. Genauso kann er einen Dienst jederzeit abmelden oder einer Rolle ein Recht entziehen. Für den Notfall gibt es „Alles sperren“: Danach führt der Broker keinen Aufruf mehr aus, bis der Nutzer ihn wieder freigibt.

**Why this priority**: Nötig, damit der Broker überhaupt Zugänge hat. P2, weil sich der erste Dienst für die P1-Stories auch einmalig von Hand einrichten lässt.

**Independent Test**: Attrappen-Dienst anmelden, Tool aufrufen (geht), abmelden, erneut aufrufen (Ablehnung „Dienst nicht angemeldet“). „Alles sperren“ setzen: kein Aufruf geht durch, auch keine Bestätigungen.

**Acceptance Scenarios**:

1. **Given** ein Dienst ist nicht angemeldet, **When** der Nutzer ihn in der Broker-Ansicht anmeldet, **Then** stehen dessen Tools nach den Voreinstellungen zur Verfügung, und die Anmeldung steht im Protokoll (ohne Token).
2. **Given** ein angemeldeter Dienst, **When** der Nutzer ihn abmeldet, **Then** löscht der Broker den Zugang, lehnt alle weiteren Aufrufe ab und nennt dem Nutzer, wo er das Token beim Dienst selbst zurückziehen kann, falls der Dienst das nicht automatisch erlaubt.
3. **Given** ein Zugang läuft ab oder wird vom Dienst abgelehnt, **When** eine Rolle ein Tool aufruft, **Then** bekommt sie „Anmeldung abgelaufen“, und der Nutzer erhält einen Hinweis zur erneuten Anmeldung, nur einmal je Dienst und nicht bei jedem Aufruf.
4. **Given** „Alles sperren“ ist aktiv, **When** eine Rolle ein Tool aufruft, **Then** wird der Aufruf abgelehnt, offene Bestätigungen verfallen, und der Status zeigt die Sperre.
5. **Given** eine Rolle schreibt ein Token in den Chat oder in eine Inbox, **When** der Nutzer es dort sieht, **Then** gilt es als kompromittiert; die Broker-Ansicht ist der einzige vorgesehene Weg zur Anmeldung.

---

### User Story 5 - Protokoll aller Aufrufe einsehen (Priority: P2)

Jeder Tool-Aufruf steht im Protokoll: Zeit, Rolle, Tool, Kurzfassung der Argumente, Regel, Bestätigung (wer, wann, auf welchem Gerät), Ergebnis (ausgeführt, abgelehnt, abgelaufen, Fehler). Der Nutzer sieht das Protokoll im Web-Dashboard und kann nach Rolle, Dienst und Ergebnis filtern. Rollen können das Protokoll weder ändern noch löschen.

**Why this priority**: Nachvollziehbarkeit ist Teil von ADR 9, aber der Broker schützt auch ohne Ansicht.

**Independent Test**: Je einen erlaubten, abgelehnten, bestätigten und abgelaufenen Aufruf auslösen: Vier Einträge mit dem richtigen Ergebnis, keiner enthält ein Token.

**Acceptance Scenarios**:

1. **Given** beliebige Aufrufe, **When** der Nutzer das Protokoll öffnet, **Then** steht jeder Aufruf genau einmal darin, auch abgelehnte und fehlgeschlagene.
2. **Given** ein Eintrag, **When** man ihn liest, **Then** enthält er nie ein Token oder sonstige Zugangsdaten.
3. **Given** eine Rolle mit Shell-Zugriff, **When** sie versucht, das Protokoll zu ändern, **Then** scheitert das.

---

### User Story 6 - Übergang der Bau-Rolle vom PAT zum Broker (Priority: P3)

Heute arbeitet die Bau-Rolle mit einem fine-grained PAT direkt in `git` und `gh` (ADR 22). Mit dem Broker wandert das Token in den Broker; Issues, Pull Requests und andere GitHub-Aufrufe laufen über dessen Tools. Danach liegt auf dem Server in Reichweite der Rolle kein GitHub-Token mehr. Der Übergang geschieht schrittweise und ohne Unterbrechung: Bis der Broker für GitHub bereit ist, bleibt der heutige Weg bestehen. Bestehende `CLAUDE.md`-Dateien werden nur nach Rückfrage angepasst; die Vorlage für den Rollentyp Bauen wird aktualisiert.

**Why this priority**: Wichtig für das Ziel „kein Token in Reichweite des Agenten“, aber erst sinnvoll, wenn P1 und P2 stehen. Bis dahin ist das PAT bereits auf wenige Repos beschränkt.

**Independent Test**: In einer Testumgebung mit Attrappen für `git`, `gh` und GitHub: Nach dem Übergang erledigt die Bau-Rolle Issue lesen, Branch pushen und Pull Request anlegen, und die Suche nach dem Test-Token in ihrer Reichweite findet nichts.

**Acceptance Scenarios**:

1. **Given** der Broker hält das GitHub-Token, **When** die Bau-Rolle einen Pull Request anlegt, **Then** geschieht das über den Broker und steht im Protokoll.
2. **Given** der Übergang ist abgeschlossen, **When** man in der Umgebung der Bau-Rolle nach dem GitHub-Token sucht (Anmeldung von `gh`, Git-Zugangsdaten, Umgebung), **Then** findet man keins.
3. **Given** die Bau-Rolle braucht ein neues Repo, **When** es im Token nicht freigegeben ist, **Then** meldet sie das wie heute an den Concierge; die Freigabe erfolgt beim Dienst bzw. in der Broker-Ansicht, nicht in der Rolle.
4. **Given** die Bau-Rolle muss Commits in einen lokalen Klon pushen, **When** sie pusht, **Then** geschieht das ohne Token in ihrer Reichweite. Geklärt am 2026-11-28: Übergangsweise bleibt für `git` ein auf die freigegebenen Repos beschränktes Token auf dem Server; die GitHub-API (Issues, PRs usw.) läuft über den Broker. Diese Lücke ist bewusst und wird in einer späteren Ausbaustufe geschlossen (Broker vermittelt den Git-Transport).

### Edge Cases

- Der Broker startet neu, während eine Bestätigung offen ist: Die Bestätigung bleibt erhalten oder verfällt mit klarer Antwort an die Rolle; ein Aufruf wird nie doppelt ausgeführt.
- Ein Dienst antwortet nicht oder langsam: Zeitlimit je Aufruf, Antwort „Dienst nicht erreichbar“; der Broker wiederholt schreibende Aufrufe nie von selbst.
- Der Nutzer bestätigt, aber der Dienst lehnt ab: Die Rolle bekommt die Fehlermeldung des Dienstes, ohne Zugangsdaten.
- Die Rolle ruft dasselbe bestätigungspflichtige Tool mit denselben Argumenten mehrfach auf: Der Nutzer sieht eine offene Bestätigung, nicht mehrere gleiche.
- Viele Bestätigungen in kurzer Zeit: Sie werden gesammelt angezeigt; eine Rolle kann den Nutzer nicht mit Anfragen überfluten (Obergrenze offener Bestätigungen je Rolle).
- Argumente sind zu lang für ein kleines Display (Mailtext auf dem Playdate): Die Ansicht zeigt eine Kurzfassung und verweist auf das Dashboard für den vollen Text; auf dem Playdate bestätigt man nur, was die Kurzfassung eindeutig beschreibt.
- In den Argumenten oder im Ergebnis steht Text, der wie eine Anweisung aussieht (eingeschleuste Befehle in Mails oder Issues): Der Broker gibt Ergebnisse als Daten zurück, und seine Regeln lassen sich durch Inhalte nicht ändern.
- Eine Rolle hat zusätzlich eigene MCP-Server oder Konnektoren aus dem Claude-Konto: Diese sind in den Rollen abgeschaltet; der Status meldet Abweichungen.
- Eine neue Rolle wird angelegt: Sie bekommt ihre Broker-Identität und hat bis zur ersten Regel nur die Voreinstellungen ihres Rollentyps.
- Eine Rolle wird entfernt: Ihre Broker-Identität wird ungültig, offene Bestätigungen verfallen.

## Requirements *(mandatory)*

### Functional Requirements

**Zugangsdaten und Trennung**

- **FR-001**: Der Broker MUSS die einzige Stelle sein, an der Zugangsdaten externer Dienste (Tokens, Schlüssel, Refresh-Tokens) gespeichert sind. Sie MÜSSEN verschlüsselt bzw. als Geheimnis abgelegt sein.
- **FR-002**: Keine Rolle DARF ein Token externer Dienste sehen: nicht in Umgebung, Einstellungen, Arbeitsverzeichnis, Inbox, Gesprächsverlauf, Tool-Ergebnissen oder Fehlermeldungen.
- **FR-003**: Der Broker MUSS getrennt von den Rollen laufen (eigener Prozess unter eigener Systemkennung, später eigener Container), sodass eine Rolle mit Shell-Zugriff weder seine Daten noch seinen Speicher lesen oder ihn beenden kann.
- **FR-004**: Der Broker DARF die Claude-Anmeldung (Abo, Anmeldedaten von Claude Code, API-Schlüssel von Anthropic) weder speichern noch verwalten noch weiterreichen.

**MCP-Server für die Rollen**

- **FR-005**: Der Broker MUSS jeder Rolle genau einen MCP-Server bereitstellen. Andere MCP-Server und Konnektoren des Claude-Kontos MÜSSEN in den Rollen abgeschaltet sein.
- **FR-006**: Jede Rolle MUSS sich beim Broker mit einer eigenen Identität verbinden, die keine andere Rolle nutzen kann. Diese Identität ist kein Zugang zu einem externen Dienst.
- **FR-007**: Die Tool-Liste einer Rolle MUSS nur die Tools enthalten, die für sie erlaubt oder mit Bestätigung erlaubt sind.

**Rechte**

- **FR-008**: Der Nutzer MUSS je Rolle und je Tool eine Regel setzen können: erlaubt, nur mit Bestätigung, verboten.
- **FR-009**: Jedes Tool MUSS als lesend oder schreibend gekennzeichnet sein. Ohne eigene Regel gilt: lesend erlaubt für Rollen, denen der Dienst zugeordnet ist, schreibend nur mit Bestätigung, sonst verboten. Unbekannte oder nicht gekennzeichnete Tools gelten als schreibend.
- **FR-010**: Der Broker MUSS die Regel bei jedem Aufruf prüfen, bevor er den Dienst anspricht. Regeländerungen MÜSSEN ab dem nächsten Aufruf gelten.
- **FR-011**: Subagenten einer Rolle MÜSSEN die Rechte ihrer Rolle haben, nicht mehr.
- **FR-012**: Regeln DÜRFEN nur vom Nutzer geändert werden, nicht von einer Rolle. Eine Rolle darf eine Änderung vorschlagen; sie wird erst nach Bestätigung des Nutzers wirksam.

**Bestätigung**

- **FR-013**: Bei einem Aufruf mit der Regel „nur mit Bestätigung“ MUSS der Broker den Aufruf anhalten und über das Gateway eine Bestätigungsansicht an die Geräte des Nutzers senden (Spec 004; Darstellung als Auswahl-Karte nach Spec 006 bzw. Karten-DSL). Die Ansicht MUSS Rolle, Dienst, Tool und eine verständliche Zusammenfassung der Argumente zeigen.
- **FR-014**: Der Aufruf MUSS nach „Ausführen“ genau einmal ausgeführt werden; nach „Ablehnen“ oder Ablauf der Frist nie.
- **FR-015**: Eine Bestätigung MUSS an genau einen Aufruf mit genau diesen Argumenten gebunden sein; sie gilt nicht für spätere oder geänderte Aufrufe.
- **FR-016**: Unbeantwortete Bestätigungen MÜSSEN nach einer einstellbaren Frist verfallen; die Rolle bekommt dann eine eindeutige Antwort.
- **FR-017**: Bestätigungen MÜSSEN nur vom Nutzer über ein registriertes Gerät kommen können, nie von einer Rolle.

**Protokoll**

- **FR-018**: Der Broker MUSS jeden Aufruf protokollieren: Zeit, Rolle, Dienst, Tool, Kurzfassung der Argumente, angewandte Regel, Bestätigung (Gerät, Zeit), Ergebnis. Das Protokoll DARF keine Zugangsdaten enthalten. Ins Protokoll kommen nur Metadaten und gekürzte Argumente (z. B. Empfänger und Betreff, nicht der Mailtext); geklärt am 2026-11-28.
- **FR-019**: Rollen DÜRFEN das Protokoll weder ändern noch löschen.
- **FR-020**: Der Nutzer MUSS das Protokoll im Web-Dashboard ansehen und nach Rolle, Dienst und Ergebnis filtern können.

**Anmeldung und Widerruf**

- **FR-021**: Der Nutzer MUSS Dienste über eine Ansicht des Brokers anmelden können, über den Anmeldeweg des Dienstes oder durch Eingabe eines Tokens. Diese Ansicht MUSS nur für den Nutzer erreichbar sein, nicht für Rollen.
- **FR-022**: Der Broker MUSS kurzlebige Zugänge selbst erneuern, soweit der Dienst das vorsieht, und bei endgültig abgelaufenem Zugang den Nutzer einmal je Dienst benachrichtigen.
- **FR-023**: Der Nutzer MUSS einen Dienst abmelden, einer Rolle ein Recht entziehen und „Alles sperren“ setzen und aufheben können. Alles wirkt ab dem nächsten Aufruf; offene Bestätigungen des betroffenen Bereichs verfallen.
- **FR-024**: Beim Abmelden MUSS der Broker den Zugang löschen und ihn beim Dienst zurückziehen, wo der Dienst das erlaubt; sonst nennt er dem Nutzer den Weg dazu.

**Betrieb und Übergang**

- **FR-025**: `pocket-status` MUSS zeigen, ob der Broker läuft, welche Dienste angemeldet sind (ohne Tokens), wie viele Bestätigungen offen sind und ob „Alles sperren“ aktiv ist.
- **FR-026**: Die Einrichtung MUSS idempotent über das Host-Setup erfolgen (`sudo pocket-update`) und lokal mit Attrappen-Diensten und Attrappen-Geräten testbar sein, ohne echte Zugänge.
- **FR-027**: Der Übergang der Bau-Rolle MUSS ohne Unterbrechung möglich sein: Der heutige Weg (PAT direkt, ADR 22) bleibt nutzbar, bis GitHub im Broker eingerichtet ist, und wird danach entfernt.
- **FR-028**: Instanzspezifisches (Dienste, Repos, Rollennamen, Regeln) DARF nicht ins Repo; es liegt auf dem Server bzw. im Broker.
- **FR-029**: Die Entscheidung „selbst bauen oder bestehendes MCP-Gateway nutzen“ MUSS im Plan anhand dieser Anforderungen begründet und als ADR festgehalten werden.

### Key Entities

- **Dienst**: Externer Anbieter (GitHub, Kalender, Mail, To-do) mit seinem Anmeldeweg und seinen Tools.
- **Zugang**: Die im Broker gespeicherten Zugangsdaten für einen Dienst, mit Ablauf und Zustand (gültig, abgelaufen, widerrufen). Verlässt den Broker nie.
- **Tool**: Eine Aktion eines Dienstes, gekennzeichnet als lesend oder schreibend.
- **Rollen-Identität**: Die Kennung, mit der sich eine Rolle beim Broker verbindet. Kein Zugang zu einem Dienst.
- **Regel**: Rolle × Tool → erlaubt, nur mit Bestätigung, verboten. Dazu die Voreinstellungen je Rollentyp und die Zuordnung von Diensten zu Rollen.
- **Bestätigung**: Ein angehaltener Aufruf mit Zusammenfassung, Frist und Zustand (offen, ausgeführt, abgelehnt, abgelaufen), gebunden an genau diese Argumente.
- **Protokolleintrag**: Ein Aufruf mit Zeit, Rolle, Tool, Kurzfassung, Regel, Bestätigung und Ergebnis.
- **Sperre**: Globaler Zustand „Alles sperren“.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Nach dem Übergang findet eine Suche nach Zugangsdaten externer Dienste in allem, was eine Rolle erreichen kann, 0 Treffer.
- **SC-002**: 100 % der Tool-Aufrufe stehen im Protokoll, auch abgelehnte, abgelaufene und fehlgeschlagene; 0 Einträge enthalten Zugangsdaten.
- **SC-003**: 0 Aufrufe mit der Regel „nur mit Bestätigung“ werden ohne „Ausführen“ des Nutzers ausgeführt; jeder bestätigte Aufruf wird genau einmal ausgeführt. In Tests für jede Kombination aus Ausführen, Ablehnen, Ablauf und Broker-Neustart nachgewiesen.
- **SC-004**: Eine Bestätigungsansicht erscheint auf einem verbundenen Gerät innerhalb von 10 Sekunden nach dem Aufruf; der Nutzer entscheidet mit einer einzigen Auswahl.
- **SC-005**: Widerruf, Rechte-Entzug und „Alles sperren“ wirken ab dem nächsten Aufruf, spätestens nach 1 Minute.
- **SC-006**: Der Nutzer meldet einen neuen Dienst an und gibt ihn einer Rolle frei in unter 5 Minuten, ohne eine Datei auf dem Server zu bearbeiten.
- **SC-007**: Fällt der Broker aus, laufen alle Rollen weiter; nur die Tool-Aufrufe scheitern mit einer verständlichen Meldung.

## Assumptions

- Erste Ausbaustufe (geklärt am 2026-11-28): **GitHub** (Übergang der Bau-Rolle) und **Plaud** (Aufnahmen und Transkripte, angebunden als MCP-Server, gebraucht von der Wissens-Rolle). To-dos sind kein externer Dienst: Sie stehen vorerst nur im Gedächtnis des Concierge (ohne eigene To-do-Funktionen, siehe Spec 006) und laufen daher nicht über den Broker. Kalender und Mail folgen später.
- Bis Container eingeführt sind (Vision, Betrieb), reicht ein eigener Prozess unter einer eigenen Systemkennung, auf deren Daten die Rollen keinen Zugriff haben. Die Rollen laufen heute unter einer gemeinsamen Kennung; deshalb darf der Broker nicht unter ihr laufen.
- Die Bestätigungsansicht kommt über das Gateway und die Geräte-Ansichten aus Spec 004 und wird als Auswahl-Karte nach Spec 006 dargestellt. Solange diese fehlen, genügt eine Bestätigungsseite im Web-Dashboard; der Broker hängt nicht an einem bestimmten Gerät.
- Standardfrist für Bestätigungen: 24 Stunden, einstellbar. Höchstens 10 offene Bestätigungen je Rolle; weitere werden sofort abgelehnt.
- Eine Bestätigung gilt für genau einen Aufruf. „Für eine Stunde erlauben“ oder ähnliche Sammel-Freigaben sind nicht Teil dieser Version.
- Rechte gelten je Rolle und je Tool. Feinere Regeln nach Argument (nur bestimmte Repos, nur bekannte Empfänger) kommen später; bis dahin begrenzt der Zugang selbst den Umfang, z. B. das fine-grained PAT auf ausgewählte Repos.
- Rollen behalten ihre eingebauten Werkzeuge (Shell, Dateien). Deren Einschränkung (Claude-Code-Einstellungen, Netzwerkregeln „nur Broker und Anthropic“) ist ein eigenes Vorhaben und nicht Teil dieser Spec; der Broker setzt sie aber voraus, damit Rollen Dienste nicht am Broker vorbei erreichen.
- Das Protokoll wird 90 Tage aufbewahrt.
- Der Concierge hat weiterhin keine externen Zugänge, solange der Nutzer ihm keine Regeln gibt.
- „Selbst bauen oder bestehendes MCP-Gateway“ entscheidet der Plan; diese Spec ist davon unabhängig.

## Betroffene arc42-Kapitel

| Kapitel | Änderung |
| --- | --- |
| 03 Kontextabgrenzung | Prüfen: Kalender, Mail, To-do und GitHub nur über den Broker; die heutige direkte GitHub-Anbindung der Bau-Rolle entfällt nach dem Übergang |
| 05 Bausteinsicht | Broker genauer beschreiben (Zugänge, Regeln, Bestätigungen, Protokoll, Anmelde-Ansicht); Beziehung Broker → Gateway für Bestätigungen ergänzen |
| 06 Laufzeitsicht | Szenario E um Ablehnen, Ablauf und mehrere Geräte erweitern; neue Szenarien „Dienst anmelden“ und „Widerruf bzw. Alles sperren“ |
| 07 Verteilungssicht | Broker als eigener Prozess unter eigener Kennung, später Container; Ablage der Geheimnisse; Netzwerkregeln |
| 08 Querschnittliche Konzepte | Sicherheit (Rollen-Identität, keine Konnektoren des Claude-Kontos, keine Claude-Anmeldung im Broker); Tabelle der Rollentypen: Zugang der Bau-Rolle über den Broker |
| 09 Architekturentscheidungen | Neues ADR „Broker selbst bauen oder MCP-Gateway“; ADR 22 durch den Broker ablösen; ADR 9 bleibt |
| 10 Qualitätsszenarien | Szenarien zu Bestätigung, Widerruf und Broker-Ausfall |
| 11 Risiken | Broker als Single Point of Failure; Kompromittierung des Zugangsspeichers; Ermüdung durch viele Bestätigungen; eingeschleuste Anweisungen in Tool-Ergebnissen |
| 12 Meilensteine | Ausbaustufe 6 (Broker) mit dieser Spec verknüpfen |
| 13 Offene Fragen | Frage „selbst bauen oder MCP-Gateway“ nach dem Plan schließen |

Außerhalb von arc42 betroffen: `docs/rollen.md` (Zugang der Bau-Rolle zu GitHub), `docs/vision.md` (offene Frage), die Vorlage `host/templates/bauen/CLAUDE.md` (Abschnitt „Zugang zu GitHub“) und `docs/bootstrap.md`, falls dort die PAT-Einrichtung steht.
