# Feature Specification: Diktat am R1 über die Sprachbrücke von rabbitOS

**Feature Branch**: `046-r1-sprachbruecke`

**Created**: 2026-12-03

**Status**: umgesetzt (03.12.), am Gerät noch nicht erprobt

**Input**: Fehlerbericht des Nutzers (03.12., über den Concierge): Das Diktat am Rabbit R1 funktioniert nie. Beim langen Druck zeigt das R1-System seine eigene Anzeige „Mikrofon bereit“, die Creation bleibt bei „Mikrofon öffnet …“ stehen. Die Diagnose aus #44 im Journal von pocket-server lautet bei jedem Versuch `stage gum`, `why timeout`, `gum_ms 0`: `getUserMedia` kehrt nie zurück. Die Fixes aus #43 (Einrasten) und #44 (Wächter, `resume()` begrenzt) behandeln nur Folgen; die Ursache ist, dass das System das Mikrofon während des langen Drucks für seine eigene Sprachaufnahme (Push-to-talk) hält.

Baut auf Spec 028 B (R1-Creation, `clients/r1/`), 024 (Eingangs-Queue, Quittung am Gerät) und 042 (Tile-Raster, `server/web/tiles.js`) auf. Betroffene arc42-Kapitel: 6 (Laufzeit, Ablauf „Diktat am R1“), 9 (Entscheidung Sprachbrücke statt eigenem Ton), 11 (Risiko undokumentierte Schnittstelle).

## Überblick

Die WebView von rabbitOS stellt Creations ein Objekt `CreationVoiceHandler` bereit. Es ist im Creations SDK nicht dokumentiert, wird aber in mehreren Community-Projekten genutzt und dort als funktionierend beschrieben (r1-ui-kit, r1-skywave, R1-create.js). `CreationVoiceHandler.postMessage("start")` startet die Spracherkennung des Systems, `postMessage("stop")` beendet sie. Das Ergebnis kommt als Text über `window.onPluginMessage` mit `{type: "sttEnded", transcript: "…"}`; vorher meldet das System `{type: "sttStarted"}`.

Neu:

- **Langer Druck mit Brücke**: `longPressStart` schickt `start`, `longPressEnd` (oder ein Klick bzw. Zurück) schickt `stop`. Der Text aus `sttEnded` geht wie eine getippte Eingabe an `POST /task-text`; die Quittung `eingang-<job>` kommt als Karte wie bisher. Kein `getUserMedia`, kein Ton-Upload.
- **Fenster aus der Tilemap**: Zwischen `start` und dem Ergebnis zeigt die Creation ein kleines Fenster „Ich höre zu …“ mit den vergangenen Sekunden, nach `stop` „verarbeite …“. Kein Pegel (die Brücke liefert keinen Ton).
- **Wächter**: Kommt binnen 12 s nach `stop` kein `sttEnded`, meldet die Creation „Keine Antwort von der Spracherkennung“ und schickt eine Diagnose `why: stt_timeout` an `POST /rec/diag`.
- **Schalter** `PDC_R1_STT` (server.env): `rabbit` (Standard) oder `aus`. Die Creation liest ihn aus `GET /r1/config.json`. Mit `aus` zeigt ein langer Druck „Diktat am R1 aus“ und nimmt nichts auf.
- **Rückfall**: Ohne Brücke (Browser am Rechner, Tests) bleibt der bisherige Weg mit `getUserMedia`, PCM-Upload und Einrasten (#43, #44) unverändert.

## Annahmen dieser Spec

- **Die Brücke ist undokumentiert.** Namen, Nachrichten und Ablauf stammen aus Community-Code, nicht aus dem Creations SDK. Ein Update von rabbitOS kann sie ändern oder entfernen. Fehlt sie, fällt die Creation auf `getUserMedia` zurück (das am R1 dann wieder hängt, aber mit Meldung nach 5 s, #44). Die Creation prüft nur, ob `CreationVoiceHandler.postMessage` eine Funktion ist.
- **Nachrichten defensiv lesen**: `onPluginMessage` bekommt je nach Version ein Objekt oder einen JSON-Text; die Felder stehen direkt darin oder in `data` (wieder Objekt oder JSON-Text). Als Start gelten `sttStarted`, `sttStart` und `recordingStarted`; als Ende nur `sttEnded`. Unbekanntes und Kaputtes wird ignoriert.
- **Die Spracherkennung läuft in der Cloud von Rabbit.** Die Verfassung verlangt, dass Audio nur an Drittanbieter geht, wenn die Instanz das ausdrücklich konfiguriert. Hier geht der Ton nicht über unsere Instanz, sondern direkt vom Gerät an Rabbit; das tut das R1-System beim langen Druck ohnehin (die Systemaufnahme, die das Mikrofon hält). Deshalb ist `rabbit` der Standard, und `PDC_R1_STT=aus` schaltet das Diktat am R1 ganz ab. Ein Abschalten der Systemaufnahme selbst ist aus der Creation nicht möglich.
- **Text statt Ton**: Pocket Concierge bekommt nur den erkannten Text. Die eigene Spracherkennung (Provider, Spec 029) wird am R1 nicht genutzt. Der Text geht über denselben Weg wie getippte Eingaben der Web-UI (`/task-text`, Gerät per Geräteschlüssel, Quittung am Herkunftsgerät).
- **Kein Puffer für den Text**: Scheitert `/task-text` nach vier Versuchen (Netz), zeigt die Creation „nicht gesendet (…)“ und der Text ist weg. Begründung: kleine Änderung; der Text ist am Gerät nur Sekunden alt und lässt sich neu sprechen. Store-and-forward gilt weiter für Ton im Rückfall.
- **Kein Einrasten mit der Brücke**: Start bei `longPressStart`, Stop bei `longPressEnd`. Die Einrast-Logik (`LATCH_MS`, `releaseRecording`) gilt nur für den Rückfall. Ein Klick oder Zurück während des Zuhörens schickt ebenfalls `stop`, falls `longPressEnd` ausbleibt.
- **Ein Diktat zur Zeit**: Ein langer Druck, während die Creation noch auf den Text wartet, wird ignoriert (höchstens 12 s). Ein `sttEnded` ohne laufendes Diktat (doppelt, zu spät nach dem Wächter) wird verworfen.
- **Leerer Text** (nur Leerzeichen): Hinweis „Nichts verstanden“, nichts gesendet.
- **Schalter über eine statische Datei**: `GET /r1/config.json` liefert `{"stt": "rabbit"|"aus"}` ohne Anmeldung, weil die Creation den Wert vor jeder Geräte-API braucht und er nichts Vertrauliches enthält. Er gilt für die ganze Instanz, nicht je Gerät. Unbekannte Werte gelten als `rabbit`. Von außen erreichbar wie `/r1/` (beide Schalter aus ADR 66). Ohne Antwort bleibt die Creation bei `rabbit`.
- **Schalter am Rechner**: `aus` gilt auch für die Leertaste im Browser (ein Weg für beide Eingaben).
- **Diagnose** (Nachtrag 03.12. abends, Wunsch des Nutzers): Jede Runde über die Brücke schreibt eine Zeile „Diktat-Diagnose“ ins Journal: `why` = `stt_ok`, `stt_leer` oder `stt_timeout`, dazu `weg: bruecke`, `stage`, `ms`, `held_ms`, `started` (0/1) und bei Ergebnis `chars` (Länge des Texts, nie der Text). Der Rückfall trägt `weg: mikrofon`, in der Startdiagnose (#44) und im `client` von `/done`. So zeigt das Journal, welcher Weg genutzt wurde.
- **Rückfall bleibt** (Nutzer 03.12.): Ein früherer Test mit eigener Aufnahme hatte am R1 schon funktioniert. Der Weg über `getUserMedia` bleibt deshalb vollständig erhalten und greift, sobald die Brücke fehlt.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Diktat am R1 funktioniert (Priority: P1)

**Acceptance Scenarios**:

1. **Given** die Creation am R1 mit Brücke, **When** der Nutzer die Seitentaste hält, spricht und loslässt, **Then** zeigt sie „Ich höre zu …“ mit Sekunden, dann „verarbeite …“, und der erkannte Text geht als Eingabe an den Server; die Quittung kommt als Karte.
2. **Given** das System meldet einen leeren Text, **Then** „Nichts verstanden“, nichts gesendet.
3. **Given** `sttEnded` kommt zweimal, **Then** geht der Text nur einmal raus.
4. **Given** nach `stop` kommt 12 s nichts, **Then** „Keine Antwort von der Spracherkennung“, Diagnose `stt_timeout` an den Server, der nächste lange Druck startet neu.

### User Story 2 – Diktat am R1 abschalten (Priority: P2)

1. **Given** `PDC_R1_STT=aus`, **When** der Nutzer die Seitentaste hält, **Then** zeigt die Creation „Diktat am R1 aus“ und nimmt nichts auf.

### User Story 3 – Browser am Rechner wie bisher (Priority: P3)

1. **Given** keine Brücke, **When** Leertaste gehalten wird, **Then** nimmt die Creation per `getUserMedia` auf und lädt Ton hoch wie bisher.

### Edge Cases

- `longPressEnd` kommt nicht: Klick oder Zurück beendet das Zuhören.
- `postMessage("start")` wirft: „Spracherkennung nicht erreichbar“, kein Diktat.
- Kein Geräteschlüssel: „Diktat: kein Geräteschlüssel“.
- `sttEnded` kommt schon während des Haltens (System beendet selbst): wird angenommen.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Mit vorhandener Brücke MUSS die Creation bei `longPressStart` `CreationVoiceHandler.postMessage("start")` und bei `longPressEnd`, Klick oder Zurück während des Zuhörens `postMessage("stop")` senden und DARF `getUserMedia` NICHT aufrufen.
- **FR-002**: Die Creation MUSS `sttEnded` mit nicht leerem Text genau einmal als `POST /task-text` (Klartext, Geräteschlüssel in `X-Token`) senden und auf die Quittung `eingang-<job>` warten wie beim Diktat.
- **FR-003**: Die Creation MUSS während des Zuhörens ein Fenster aus der Tilemap zeigen („Ich höre zu …“ mit Sekunden, danach „verarbeite …“).
- **FR-004**: Ohne `sttEnded` binnen 12 s nach `stop` MUSS die Creation abbrechen, „Keine Antwort von der Spracherkennung“ zeigen und `POST /rec/diag` mit `why: stt_timeout` senden.
- **FR-005**: pocket-server MUSS `GET /r1/config.json` mit `{"stt": …}` aus `PDC_R1_STT` liefern (`rabbit` Standard, `aus`); mit `aus` DARF die Creation nichts aufnehmen.
- **FR-006**: Ohne Brücke MUSS der bisherige Weg (getUserMedia, Einrasten, Puffer, Upload) unverändert bleiben.

## Success Criteria *(mandatory)*

- **SC-001**: Ein Diktat am R1 kommt als Text beim Concierge an (Test am Gerät steht aus).
- **SC-002**: Kein langer Druck bleibt ohne sichtbare Antwort länger als 12 s nach dem Loslassen.
- **SC-003**: Alle bisherigen Tests der Creation laufen unverändert.
