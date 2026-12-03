# Feature Specification: Geräte zeigen nur die Tageskarte und die Quittung

**Feature Branch**: `045-geraete-nur-tageskarte`

**Created**: 2026-12-03

**Status**: umgesetzt (03.12.)

**Input**: Wunsch des Nutzers (03.12., über den Concierge): Beim Start der Playdate-App (0.5.1) musste er viele Fenster wegklicken: die Quota-Karte, Eingangs-Quittungen mit Dringend/Parken/Zurückziehen, eine Antwortkarte. Gewünscht: (1) Auf den Geräten gibt es vorerst nur die Tageskarte `heute`; die Quota-Karte geht nicht mehr an Geräte. (2) Einzige Ausnahme ist die Quittung nach einer Aufnahme. Sie verschwindet, sobald sie bestätigt oder weggeklickt ist, und kommt nie wieder, auch nicht nach einem Neustart der App. Klären, warum weggeklickte Karten wiederkommen. (3) Alte, lokal gespeicherte Karten beim nächsten Abgleich entfernen.

Baut auf Spec 023 (Kartenverteiler, `contracts/geraete-api.md`), 025 (Quittung am Gerät), 033 (Fenster), 040 (Overlays), 042 (`contracts/tile-raster.md` § 2) und 044 (Bestand) auf. Betroffene arc42-Kapitel: 6, 8, 15 (ADR 81).

## Befund: Warum weggeklickte Fenster wiederkamen

Schließen (B, „Zurück“) war auf allen Geräten rein lokal: Der Client nahm die Karte aus seinem Stapel, der Kartenverteiler hielt sie weiter für zugestellt. Sie kam deshalb zurück, sobald

- eine neue Fassung derselben Karte entstand (die Quota-Karte alle fünf Minuten bei geändertem Stand, Quittungen bei jedem Zustandswechsel in der Queue, Spec 025: neue Fassung mit neuen Knöpfen nach jeder Antwort),
- der Client von vorn abrief (Formatwechsel beim Start, solange die Tilemap noch nicht geladen ist, neues Koppeln) oder sein Cursor über dem höchsten Bestand lag (dann liefert `/inbox` die letzten Karten erneut, Spec 044).

Der Bestandsabgleich aus Spec 044 greift: Er entfernt, was der Server nicht mehr zustellt. Weggeklickte Fenster standen aber weiter im Bestand.

## Annahmen dieser Spec

- **Welche Fenster Geräte bekommen** regelt `PKK_GERAETE_FENSTER` im Kartenverteiler (Liste von Typen, Standard `eingang test`, `*` = alle wie bis Spec 044). `test` bleibt, weil die Testkarte nur auf ausdrücklichen Knopfdruck auf `/karten/` entsteht. Alle anderen Fenstertypen (`quota`, `antwort`, `frage`, `erinnerung`, neue Typen) gelten an Geräten als „typ-aus“; sie werden weiter angenommen und gespeichert (Verlauf auf `/karten/`), aber nicht zugestellt. Begründung: „vorerst“; ein Schalter statt Löschen von Code macht den Rückweg leicht.
- **Quota-Takt bleibt an.** `pocket-quota.timer` erledigt auch Warnstufen und das Budget der Nachtwartung; nur die Karte geht nicht mehr an Geräte. Aufräumen (ADR 79) hält von ihr ohnehin nur die letzte Fassung.
- **Alte Karten am Gerät**: Beim Start nimmt der Verteiler an allen Geräten zurück, was nach der Einstellung nicht mehr zusteht (`_withdraw` je Gerät). Damit fehlt es im Bestand, und Web, R1 und Playdate ab 0.5.1 verwerfen es beim nächsten Abruf (Spec 044). Kein neues Release nötig.
- **Schließen meldet der Client**: neue Aktion `close` an `POST /interaction` (`{"id", "card", "action": "close"}`). Der Verteiler merkt sich je Gerät und Karte „geschlossen“ (Tabelle `geschlossen`), setzt die Zustellungen der Karte dort auf `entfernt` (Grund `geschlossen`) und stellt keine spätere Fassung dieser Karte mehr an dieses Gerät zu. Nichts geht an Queue oder Concierge. Andere Geräte sind nicht betroffen.
- **Eine Auswahl schließt mit**: `choose` auf einem Fenster schließt es am Server genauso (auch wenn die Auswahl als „schon beantwortet“ gilt). Clients senden nach einer Auswahl kein extra `close`. Das ersetzt für Fenster die Regel aus Spec 025, nach der eine Quittung nach jeder Antwort mit neuen Knöpfen wiederkam; der Nutzer will sie nach dem Bestätigen nicht mehr sehen. Die Antwort geht weiter wie bisher an die Queue.
- **Die Tageskarte lässt sich nicht schließen**: `close` auf `heute` ergibt 400 `basis`. Unbekannte oder gelöschte Karten: 410 wie in Spec 044, der Playdate nimmt den Auftrag dann aus dem Puffer.
- **Bestandsweg ohne Kartenverteiler** (pocket-server): `close` ergibt 200 `{"geschlossen": true}` und legt nichts an; der Bestandsweg merkt sich nichts je Gerät.
- **Aufräumen**: Zeilen in `geschlossen` fallen mit ihrer Karte weg (ADR 79). Eine neue Aufnahme bringt eine neue Quittung mit neuem Schlüssel und erscheint deshalb wieder.
- **Clients**: Web und R1 melden `close` ohne Hinweis und ohne Wiederholung (sie kommen mit `pocket-update`). Der Playdate legt `close` in seinen Puffer (offline sicher, überlebt Neustarts) und braucht dafür **0.5.2** (buildNumber 7). Bis dahin wirkt am Playdate schon alles außer dem Wegklicken mit B ohne Auswahl.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Nur die Tageskarte (Priority: P1)

Nach dem Start der App sieht der Nutzer die Tageskarte und keine alten Fenster.

**Acceptance**: Quota-, Antwort- und Fragekarten gehen an kein Gerät; schon zugestellte fallen nach dem Neustart des Verteilers aus dem Bestand.

### User Story 2 – Quittung kommt nie wieder (Priority: P1)

Nach einer Aufnahme erscheint die Quittung. Wählt er „Dringend“ oder klickt sie weg, ist sie weg, auch wenn die Queue sie danach aktualisiert oder die App neu startet.

**Acceptance**: Nach `choose` oder `close` fehlt die Karte im Bestand dieses Geräts, neue Fassungen gehen nicht mehr an dieses Gerät; eine neue Aufnahme bringt eine neue Quittung.

### Edge Cases

- `close` doppelt (Puffer wiederholt): `already`.
- `close` auf eine Karte, die es nicht mehr gibt: 410, Puffer verwirft.
- Zwei Geräte: Schließen am einen lässt das Fenster am anderen.

## Requirements *(mandatory)*

- **FR-001**: Der Kartenverteiler MUSS an interaktive Geräte nur Fenster der Typen aus `PKK_GERAETE_FENSTER` (Standard `eingang test`) zustellen; `*` stellt alle zu.
- **FR-002**: Beim Start MUSS er an allen Geräten zurücknehmen, was danach nicht mehr zusteht.
- **FR-003**: `POST /interaction` MUSS `action: close` annehmen, das Fenster für dieses Gerät schließen, nichts weitergeben und spätere Fassungen dieser Karte dort zurückhalten.
- **FR-004**: `choose` auf einem Fenster MUSS es für dieses Gerät ebenso schließen.
- **FR-005**: `close` auf die Tageskarte MUSS 400 ergeben, auf unbekannte oder gelöschte Karten 410.
- **FR-006**: Web, R1 und Playdate MÜSSEN beim Schließen ohne Auswahl `close` senden; der Playdate über seinen Puffer.
- **FR-007**: pocket-server MUSS `close` auf dem Bestandsweg mit 200 beantworten und nichts anlegen.

## Success Criteria *(mandatory)*

- **SC-001**: Nach `pocket-update` zeigt der Playdate beim Start nur die Tageskarte (bzw. eine offene Quittung).
- **SC-002**: Eine weggeklickte oder beantwortete Quittung erscheint auf diesem Gerät nie wieder.
