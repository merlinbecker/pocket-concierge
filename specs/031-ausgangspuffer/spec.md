# Feature Specification: Ausgangspuffer für Aufnahmen (Web)

> **Status:** umgesetzt · Stand 2026-12-01  
> Der Ausgangspuffer im Web gilt; Playdate und R1 haben ihn mit Spec 028.

**Feature Branch**: `web-ausgangspuffer`

**Created**: 2026-12-01

**Status**: Gebaut (Web-Ansicht); Playdate und R1 folgen in Spec 028 (Teile A und B)

**Input**: Anforderung des Nutzers (über den Concierge, 01.12.) für alle interaktiven Geräte mit Sprache (Web, Playdate-App „Pocket Concierge“, R1): „Aufnahmen offline puffern. Kein Internet → Aufnahme bleibt im Ausgangspuffer des Clients und geht raus, sobald es wieder geht; lässt sich die Verbindung nicht vorher prüfen, wandert sie beim ersten erfolglosen Senden in den Puffer, dann Neuversuche mit Backoff. Übertragung immer im Hintergrund, nie blockierend. Bytes während der Übertragung und wartende Aufnahmen anzeigen. Server muss doppelte Uploads erkennen (Idempotenz-ID je Aufnahme).“

## Annahmen

- **Jede Aufnahme kommt zuerst in den Puffer** (statt erst beim Fehlschlag): Das ist einfacher und deckt beide Fälle (kein Netz, Abbruch mittendrin) ab. Speicher im Browser: IndexedDB (`pdc-ausgang`), überdauert Neuladen und Schließen; ohne IndexedDB (privater Modus) nur im Speicher der Seite.
- **Idempotenz**: Die Aufnahme-ID entsteht beim Aufnehmen und bleibt; der Server hat schon alles Nötige (Store-and-forward, Spec 001/007): Chunks sind idempotent, `GET /rec/{id}` liefert die vorhandenen, ein doppeltes `done` wird mit `already` ignoriert – in beiden Weichen (`inbox`, `queue`). Ein Test sichert „dieselbe Aufnahme zweimal ganz gesendet = ein Auftrag“.
- **Neuversuche**: Backoff 2 s, verdoppelt bis 5 min; sofort beim Ereignis `online` und beim Start der Sitzung. HTTP 4xx außer 409/429 → Aufnahme verworfen mit Hinweis (sonst endlose Schleife); 401 → Anmeldung, Puffer bleibt.
- **Anzeige** in der Fußzeile: „↑ 12/48 KB · 2 warten“. Aufnehmen und Bedienen gehen während der Übertragung weiter.
- **Reihenfolge**: älteste Aufnahme zuerst, eine nach der anderen.

## Requirements

- **FR-001**: Aufnahme → PCM → Puffer → Upload im Hintergrund, nie blockierend.
- **FR-002**: Neuversuche mit Backoff, sofort bei `online`, nach Neuladen weiter.
- **FR-003**: Anzeige von Bytes und wartenden Aufnahmen.
- **FR-004**: Server erkennt doppelte Uploads (vorhanden, mit Test).

## Success Criteria

- **SC-001**: pytest `server/tests/test_stt.py` grün (Doppel-Upload = ein Auftrag); `node --check` und `node --test` grün.
- **SC-002**: Hand-Probe: Netz im Browser abschalten (DevTools offline), sprechen, Fußzeile „1 wartet“; Netz an → Upload, Karte.
