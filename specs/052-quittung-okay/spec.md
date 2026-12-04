# Feature Specification: Quittung mit „Okay“

**Feature Branch**: `052-quittung-okay`

**Created**: 2026-12-04

**Status**: umgesetzt (04.12.)

**Input**: Wunsch des Nutzers (04.12., am R1 diktiert): Das Fenster nach einem Diktat (Quittung mit dem Transkript) ist gut, die Knöpfe sollen sich ändern. Zuerst „Okay“ statt „Zurück“: schließt nur das Fenster, der Eintrag bleibt in der Queue. Dann „Dringend“, dann „Zurückziehen“. „Parken“ entfällt. Fokus auf „Okay“. Gilt auf allen Geräten mit derselben Quittung: R1, Web, Playdate und Profil G1.

Baut auf Spec 024/025 (Quittung, Antworten), 042 (`contracts/tile-raster.md`) und 045 (`close`) auf. Betroffene arc42-Kapitel: 6, 8.

## Annahmen dieser Spec

- **„Okay“ ist eine Auswahl mit Aktion `close`**: `choices` in der Karten-DSL bekommen das optionale Feld `action` mit dem einzigen Wert `close` (`{"label": "Okay", "value": "close", "action": "close"}`). Der Validator (`server/cards.py`) behält es, andere Werte fallen weg. Die Quittung bleibt so eine gewöhnliche Karte, und andere Karten können später ebenfalls ein „Okay“ tragen.
- **Tile-Raster**: Der Renderer macht aus einer solchen Auswahl ein Fokusziel `close: true` (wie die Zeile „Zurück“), gezeichnet wie die anderen Auswahlen als `→ Okay`. Das Format des Vertrags ändert sich nicht: Web, R1, Playdate und G1 schließen das Fenster bei `close` schon heute lokal und melden `close` (Spec 045). **Kein neuer Client-Build nötig**, auch nicht für den Playdate.
- **Kein doppeltes Zurück**: Hat eine Karte eine Auswahl mit `close`, entfällt die Zeile „Zurück“ der Profile mit `back` (R1, G1).
- **Fokus**: Clients setzen den Fokus eines neuen Fensters auf das erste Fokusziel. Die Quittung hat keine To-dos und „Okay“ steht vorn, also liegt der Fokus darauf.
- **Knöpfe der Quittung** (`eingang/pocket_eingang/worker.py`): wartend (`triaged`, `queued`) „Okay“, „Dringend“ (bzw. „Normal“, wenn schon dringend), „Zurückziehen“; geparkt oder mit Fehler „Okay“, „Einreihen“, „Zurückziehen“; sonst keine.
- **„Parken“** steht auf keiner neuen Quittung mehr. Die Queue nimmt `eingang:parken` weiter an, weil noch alte Quittungen draußen sein können. Parken geht weiter auf `/eingang/`.
- **Altformat** (Web und R1 ohne `tiles-1`, `render.js`): Eine Auswahl mit `close` schließt das Fenster wie „Zurück“; der zusätzliche Eintrag „Zurück“ im Overlay entfällt dann. Alte Playdate-Builds ohne Tile-Raster senden dafür `choose` mit `value: "close"`: Der Kartenverteiler behandelt `choose` auf eine Auswahl mit `action: close` wie `close` und gibt nichts an die Queue weiter.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Quittung bestätigen (Priority: P1)

Nach einem Diktat erscheint die Quittung, der Fokus steht auf „Okay“. Ein Druck schließt sie, der Eintrag bleibt in der Queue.

**Acceptance**: Erstes Fokusziel der Quittung ist `close: true` mit „Okay“, danach `choose` mit `eingang:dringend` und `eingang:zurueckziehen`; keine Zeile „Zurück“, kein „Parken“.

### User Story 2 – Dringend oder Zurückziehen (Priority: P2)

Wie bisher: „Dringend“ bzw. „Zurückziehen“ ändert den Eintrag und schließt das Fenster.

### Edge Cases

- Eintrag schon dringend: an zweiter Stelle „Normal“.
- Alte Quittung mit „Parken“: Die Antwort wirkt weiter.
- `choose` mit `value: "close"` auf eine Auswahl mit `action: close` (altes Gerät): schließt, nichts geht an die Queue.

## Requirements *(mandatory)*

- **FR-001**: Die Quittung MUSS in `triaged`/`queued` die Knöpfe „Okay“, „Dringend“/„Normal“, „Zurückziehen“ zeigen, in `parked`/`error` „Okay“, „Einreihen“, „Zurückziehen“.
- **FR-002**: Der Validator MUSS `action: close` an einer Auswahl behalten.
- **FR-003**: Der Tile-Renderer MUSS eine Auswahl mit `action: close` als Fokusziel `close: true` ausgeben und dann keine Zeile „Zurück“ anfügen.
- **FR-004**: `render.js` MUSS eine solche Auswahl als Schließen behandeln.
- **FR-005**: Der Kartenverteiler MUSS `choose` auf eine Auswahl mit `action: close` wie `close` behandeln.
- **FR-006**: Die Queue MUSS `eingang:parken` weiter annehmen.

## Success Criteria *(mandatory)*

- **SC-001**: Nach `pocket-update` zeigt jede neue Quittung auf R1, Web, Playdate und G1 „Okay“ zuerst und mit Fokus.
