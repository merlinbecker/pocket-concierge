# Feature Specification: Web zeigt beim Öffnen nur die Tageskarte

**Feature Branch**: `051-web-nur-tageskarte`

**Created**: 2026-12-04

**Status**: umgesetzt (04.12.)

**Input**: Wunsch des Nutzers (04.12., über den Concierge): Nach dem Öffnen der Web-UI (`/concierge/`) musste er viele Fenster wegklicken. Gewünscht: (1) Beim Laden zeigt die Seite nur die Tageskarte. (2) Fenster (Quittung, Antwort, Frage, Fehler, Auswahl) erscheinen nur als direkte Folge einer Eingabe in diesem Browser-Tab, z. B. die Quittung nach der eigenen Aufnahme oder Texteingabe, oder die Antwort auf eine Frage von hier, soweit sie sich zuordnen lässt. (3) Nie ein Rückstau beim Laden. (4) Wie bei Spec 045 für den Playdate: Was weggeklickt ist, gilt als erledigt und kommt nicht wieder.

Baut auf Spec 023 (Kartenverteiler), 024/025 (Eingangs-Queue, Quittung am Herkunftsgerät), 033 (Fenster), 042 (Hüllen), 044 (Bestand) und 045 (Geräte nur Tageskarte, `close`) auf. Betroffene arc42-Kapitel: 6, 8 (Empfehlung an den Koordinator).

## Befund: Warum die Web-UI viele Fenster zeigte

1. **Bestandsweg ohne Filter.** Im Standardmodus `PDC_KARTEN_MODE=parallel` liest ein Browser ohne Gerätecookie (`__Host-pdc-geraet`) nicht beim Kartenverteiler, sondern direkt aus der Tabelle `cards` von pocket-server. Dort steht jede Karte, die je erzeugt wurde: Quittungen aller Geräte (auch Playdate und R1), „Verstanden“, Fehler, Antworten und Fragen des Concierge. Der Filter aus Spec 045 (`PKK_GERAETE_FENSTER`) gilt dort nicht, und `close` ist auf diesem Weg ein No-op (Spec 045, FR-007). Ein neuer Browser oder ein geleerter Speicher fragt mit `since=0` und bekommt den ganzen Rückstau als Fenster.
2. **Lokaler Speicher.** `app.js` legt alle Hüllen in `localStorage` (`pdc.t.cards` bzw. `pdc.cards`, bis zu 30 offene Fenster) und zeigt sie beim nächsten Laden wieder, auch wenn sie längst erledigt sind.
3. **Alter Cursor.** Mit gespeichertem `since` kommen beim Laden alle Karten, die seit dem letzten Besuch entstanden sind, als Fenster nach, auch solche, die mit diesem Tab nichts zu tun haben.
4. **Quittungen ohne Zielgerät.** Kennt pocket-server das Herkunftsgerät nicht (gemeinsames Token des Playdate im Modus `parallel`, Browser ohne Gerätecookie), geht die Quittung ohne `an_geraet` an den Kartenverteiler, der sie an alle interaktiven Geräte verteilt; ebenso die Fassungen der Triage aus der Eingangs-Queue. Gekoppelte Browser und R1 bekamen so fremde Quittungen, im Bestandsweg bekam der Browser die des Playdate.

Geprüft und in Ordnung: Ein gekoppelter Browser (Art `web` im Kartenverteiler) ist interaktiv; `PKK_GERAETE_FENSTER` und `close` aus Spec 045 gelten für ihn wie für Playdate und R1. `close` aus der Web-UI geht über `/concierge/api/interaction` → `karten_target` → `/v1/geraet/interaktion` an den Kartenverteiler, der die Karte für dieses Gerät schließt (Tabelle `geschlossen`, Bestand ohne sie, keine spätere Fassung mehr).

## Annahmen dieser Spec

- **Sitzung = Seitenaufruf.** „Diese Browser-Sitzung“ ist der geladene Tab. Die Liste eigener Eingaben liegt nur im Speicher; nach einem Neuladen gibt es keine.
- **Zuordnung über Kennungen, die der Client kennt**: die ID jeder Aufnahme (vom Client vergeben, auch für Aufnahmen aus dem Puffer früherer Besuche, die dieser Tab sendet), die ID jeder Interaktion (vom Client vergeben) und den `job` aus der Antwort von `/task-text`. Ein Fenster gehört zur Sitzung, wenn sein `job` eine dieser Kennungen ist oder sein Schlüssel `eingang-<Kennung>` lautet. Damit passen Quittung, Triage-Fassung, „Verstanden“, Fehler zur Aufnahme und Antworten des Concierge, die er mit `--job <Kennung>` schickt. Antworten ohne Job (z. B. aus einem Batch der Queue) lassen sich nicht zuordnen und erscheinen nicht als Fenster; was wichtig ist, landet ohnehin in der Tageskarte.
- **Wettlauf bei `/task-text`**: Die Quittung kann per Push ankommen, bevor die Antwort mit dem `job` da ist. Fenster ohne Zuordnung, die während der Sitzung ankommen, hält der Client deshalb im Speicher (höchstens 50) und zeigt sie, sobald eine passende Kennung dazukommt. Was nie zugeordnet wird, sieht der Nutzer nie.
- **Testkarte**: Die Testkarte von `/karten/` hat keinen Job; sie erscheint in der Web-UI nicht mehr. Für Playdate und R1 bleibt sie (Spec 045).
- **Beim Laden kein `close` für verworfene Fenster.** Entscheidung: Der Client verwirft den Rückstau nur lokal. Gründe: (a) Der Filter wirkt deterministisch im Client, auf beiden Wegen; ein `close` je Altfenster wäre bei jedem Laden ein Schwall von Anfragen; (b) der Bestandsweg kann `close` nicht speichern; (c) eine Quittung, die ein anderes Gerät zeigen soll, ist ohnehin nur dort zugestellt; (d) im Kartenverteiler räumt die Aufbewahrung Fenster nach 24 h auf (ADR 79). Eine serverseitige Regel „nur Fenster neuer als der Sitzungsbeginn“ wäre ungenauer (Uhrzeit statt Herkunft) und hilft im Bestandsweg nicht. Weggeklickte Fenster meldet der Client wie bisher mit `close` (Spec 045).
- **Speicher**: `localStorage` hält nur noch die Tageskarte und den Cursor `since`. Alte Einträge mit Fenstern werden beim Laden bereinigt.
- **Server, Kartenverteiler**: Eine Quittung (Typ `eingang`) ohne Zielgerät geht nur noch an Bestandsgeräte („Playdate (Bestand)“, „Web (Bestand)“), deren Herkunft pocket-server nicht kennen kann, nie an gekoppelte Geräte. Grund `anderes-geraet`. Spec 045 bleibt unberührt: Mit Zielgerät geht sie wie bisher nur dorthin.
- **Server, Bestandsweg**: pocket-server merkt sich je Auftrag das Herkunftsgerät (`jobs.herkunft`: `web`, `geraet` für das gemeinsame Token, Gerätename für Interaktionen gekoppelter Geräte). `/inbox` und `/events` des Bestandswegs liefern Karten eines Auftrags nur an Anfragen derselben Herkunft; Karten ohne Auftrag oder ohne Herkunft (Tageskarte, Altbestand) an alle.
- **R1** nutzt den Code nicht (eigenes `clients/r1/app.js`), liest immer beim Kartenverteiler mit Geräteschlüssel und ist damit schon nach Spec 045 gefiltert. Keine Änderung.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Nur die Tageskarte beim Öffnen (Priority: P1)

Der Nutzer öffnet `/concierge/` und sieht nur die Tageskarte, egal was im Speicher oder auf dem Server liegt.

**Acceptance**: Liefern Speicher und erster Abruf Fenster, zeigt die Seite trotzdem nur die Tageskarte; `localStorage` enthält danach keine Fenster.

### User Story 2 – Quittung nach eigener Eingabe (Priority: P1)

Der Nutzer tippt einen Text oder nimmt auf. Die Quittung dazu erscheint als Fenster. Fenster anderer Geräte oder älterer Eingaben erscheinen nicht.

**Acceptance**: Fenster mit `job` bzw. Schlüssel `eingang-<id>` einer Eingabe aus diesem Tab erscheinen, auch wenn sie vor der Antwort von `/task-text` ankommen; fremde nicht.

### User Story 3 – Weggeklickt ist erledigt (Priority: P1)

Klickt der Nutzer ein Fenster weg, meldet die Seite `close`; der Kartenverteiler nimmt es aus dem Bestand dieses Browsers und liefert keine spätere Fassung mehr.

### Edge Cases

- Altes `localStorage` mit 30 Fenstern: beim Laden bereinigt.
- Formatwechsel (alt/tiles): Auch der Speicher des anderen Formats liefert nur die Tageskarte.
- Quittung einer Playdate-Aufnahme ohne bekanntes Zielgerät: nicht an gekoppelte Browser, nicht an Browser im Bestandsweg.

## Requirements *(mandatory)*

- **FR-001**: Die Web-UI MUSS beim Laden alle Fenster aus `localStorage` und aus dem ersten Abruf verwerfen und nur die Tageskarte zeigen.
- **FR-002**: Sie MUSS die Kennungen eigener Eingaben der Sitzung (Aufnahme, Interaktion, `job` von `/task-text`) führen und nur Fenster zeigen, deren `job` oder Schlüssel `eingang-<Kennung>` dazu passt.
- **FR-003**: Fenster ohne Zuordnung, die während der Sitzung ankommen, MUSS sie zurückhalten und zeigen, sobald eine passende Kennung dazukommt.
- **FR-004**: `localStorage` DARF keine Fenster mehr halten.
- **FR-005**: Der Kartenverteiler MUSS Karten vom Typ `eingang` ohne Zielgerät nur an Bestandsgeräte zustellen.
- **FR-006**: pocket-server MUSS im Bestandsweg Karten eines Auftrags nur an Anfragen derselben Herkunft liefern.
- **FR-007**: `close` aus der Web-UI MUSS beim Kartenverteiler das Fenster für dieses Gerät schließen (Spec 045, nachgewiesen per Test über pocket-server).

## Success Criteria *(mandatory)*

- **SC-001**: Nach `pocket-update` zeigt `/concierge/` beim Öffnen nur die Tageskarte.
- **SC-002**: Quittungen von Playdate-Aufnahmen erscheinen nie in der Web-UI.
