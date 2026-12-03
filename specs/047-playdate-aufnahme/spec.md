# Feature Specification: Playdate-Aufnahme mit B und schneller Upload

**Feature Branch**: `047-playdate-aufnahme`

**Created**: 2026-12-03

**Status**: umgesetzt (03.12.), Hand-Probe auf echtem Gerät offen

**Input**: Zwei Rückmeldungen zum Playdate (03.12., über den Concierge). (B) Der Upload einer Aufnahme dauert viel zu lange: Laut Protokoll der Frontdoor bestand eine Aufnahme aus 27 Chunks zu 8 KB, jeder `PUT` brauchte rund 6 s, zusammen über 3 Minuten. (C) Die Bedienung soll sich ändern: B halten startet die Aufnahme, sie läuft nach dem Loslassen weiter, B noch einmal beendet sie; währenddessen ein Fenster mit Dauer und Pegel; A nur noch zum Abhaken und Wählen.

Baut auf Spec 028 (Store-and-forward, Fortsetzen nach Abbruch), 037 (Kopplung, Einstellungen am Gerät), 042 (Tile-Raster, Tilemap als einziges Medium) und 044 (Puffer blockiert nicht an 4xx) auf. Betroffene arc42-Kapitel: 6 (Laufzeit: Upload), 8 (Konzepte: Playdate-Bedienung), 11 (Risiken: Upload über das WLAN-Modul).

## Befund (Problem B)

- **Das Format ist schon klein.** Die App nimmt 8 Bit mono mit 44,1 kHz auf und behält 8,8 kHz (jedes fünfte Byte). 30 s sind etwa 260 KB, die 27 Chunks also rund 216 KB. Bei 6 s je 8 KB wären das 1,3 KB/s; so langsam ist das WLAN des Playdate nicht.
- **Jede Anfrage baute eine neue Verbindung auf.** `net.lua` erzeugte je Anfrage ein neues `playdate.network.http`-Objekt und schloss es danach. Damit kostete jeder Chunk einen TCP-Aufbau und einen vollständigen TLS-Handshake. Auf dem WLAN-Modul des Playdate (TLS in eigener Firmware, langsame Rechenzeit für den Schlüsselaustausch) ist das vermutlich der größte Teil der 6 s (bestätigt erst die Messung mit `up_ms`).
- **Upload und Abruf teilen sich einen Platz.** `Net` erlaubt eine Anfrage gleichzeitig. Die Inbox fragte alle 5 s nach Karten und bekam dazu jedes Mal eine eigene neue Verbindung; jeder Abruf schob den nächsten Chunk um einen weiteren Handshake hinaus.
- **Schluss**: Der Engpass ist der Aufbau je Anfrage und der geteilte Platz, nicht die Bandbreite. Weniger, größere Chunks über eine offen gehaltene Verbindung lösen das; ein kleineres Audioformat allein nicht.

## Bewertete Alternativen

- **Unverschlüsseltes HTTP statt HTTPS** (verworfen): Spart den Handshake, schickt aber Ton und Geräteschlüssel (`X-Token`) im Klartext durchs Internet; der Playdate erreicht den Server ohne Tailscale nur über den öffentlichen Eingang. Mit Keep-alive fällt der Handshake ohnehin nur einmal je Upload an; der Gewinn gegenüber Keep-alive wäre klein, das Risiko groß. `http://` bleibt nur für den POC im LAN (Spec 037).
- **Streaming während der Aufnahme** (verworfen): Das SDK liefert die Aufnahme erst am Ende (`micinput.recordToSample` mit Callback nach `stopRecording`); es gibt keinen Zugriff auf Teile des Puffers während der Aufnahme. Ein Upload parallel zum Sprechen ginge nur über eigenen C-Code.
- **ADPCM** (später): Würde die Datenmenge auf etwa die Hälfte (4 Bit) drücken, braucht aber einen Encoder (in Lua zu langsam, also C) und einen Decoder am Server. Erst sinnvoll, wenn nach Keep-alive die Übertragung selbst der Engpass ist. Die Diagnose `up_ms` zeigt das.

## Annahmen dieser Spec

- **Keep-alive nach SDK 3.x**: `http:setKeepAlive(true)` setzt `Connection: keep-alive`; `get`/`post`/`query` öffnen die Verbindung nur, wenn sie nicht schon offen ist. `http:close()` schließt die Verbindung (das Objekt bleibt nutzbar). Deshalb ruft die App nach einer erfolgreichen Anfrage **kein** `close()` mehr, sondern schickt die nächste Anfrage über dasselbe Objekt. Verworfen (mit `close()`) wird die Verbindung bei jedem Fehler (Status 0, Abbruch mitten in der Anfrage), wenn der Server sie schließt (`setConnectionClosedCallback`), bei anderer Adresse (Neu koppeln, Server ändern) und nach 20 s ohne Anfrage. Die Frontdoor hält Verbindungen standardmäßig 75 s (nginx `keepalive_timeout`); 20 s liegen sicher darunter. HTTP-Fehlerstatus (4xx, 5xx) lassen die Verbindung stehen.
- **`http.new` nur aus `playdate.update`**: Laut SDK pausiert `http.new` für den Erlaubnisdialog mit `yield` und darf nicht aus Callbacks laufen. Alle Anfragen starten weiterhin aus `update` (Outbox, Inbox, Kopplung).
- **Wächter**: Kommt zu einer Anfrage 60 s lang kein Callback, gilt sie als gescheitert (Status 0, „Zeitüberschreitung“), die Verbindung wird verworfen. Mit offen gehaltenen Verbindungen ist ein hängender Zustand sonst schwer zu erkennen.
- **Chunks zu 32 KB**: Der Server nimmt bis 64 KB (`CHUNK_MAX`), die Frontdoor am öffentlichen Geräte-Eingang ebenfalls (`client_max_body_size 64k`, im Tailnet 10 MB); keine Änderung an Server oder Host. 32 statt 64 KB, damit ein abgebrochener Chunk wenig kostet und `file:read` und der Lua-Speicher klein bleiben. Jeder Eintrag im Puffer merkt sich seine Chunkgröße (`size`); Einträge aus 0.5 (ohne `size`) laden mit 8 KB weiter, auch nach einem Update mitten im Upload.
- **Inbox während des Uploads**: Wartet eine Aufnahme im Puffer, fragt die Inbox höchstens alle 30 s statt alle 5 s; ein erzwungener Abruf (`nextPoll = 0`, z. B. nach der Kopplung) geht immer. Damit der fällige Abruf überhaupt drankommt, fragt `playdate.update` zuerst die Inbox und dann die Outbox (vorher gewann der Upload jeden freien Platz).
- **Downsampling als Mittelwert**: Je 5 aufeinanderfolgende Samples werden gemittelt (Kastenfilter, einfacher Tiefpass) statt nur jedes fünfte zu nehmen; das senkt Aliasing hörbar. Die Ausgabe behält das Format: 8 Bit unsigned (WAV-Spezifikation, Mitte 128) bzw. signed, wenn `Config.signed` gesetzt ist (der Server wertet `signed` im `done` aus wie bisher). Unsigned wird direkt über die Bytes gemittelt (linear), signed über das Zweierkomplement; gerundet zur nächsten ganzen Zahl. Ein unvollständiger Rest am Ende fällt weg (höchstens 4 Samples). Die Arbeit läuft weiter als Coroutine; sie ist etwa fünfmal so groß wie vorher und gibt deshalb öfter ab (alle 2000 statt 8000 Ausgabe-Samples). Wird es auf Hardware zu langsam, wandert es in C (CLAUDE.md).
- **Diagnose**: Das `done` trägt `client` wie beim R1 (`server/main.py`, `client_diag`: höchstens 8 Schlüssel `[a-z_]`, Zahlen oder kurze Texte, keine Wahrheitswerte): `up_ms` (ms vom ersten Upload-Schritt dieses App-Laufs bis zum `done`), `chunks`, `kb`, `chunk_kb`, `fails` (gescheiterte Versuche). Nach einem Neustart der App mitten im Upload zählt `up_ms` ab dem Neustart. pocket-server schreibt die Werte ins Journal.
- **B halten = Aufnahme** (Problem C): B gedrückt seit mindestens 0,4 s startet die Aufnahme. Geprüft wird in `playdate.update`, nicht in einem Timer oder Tasten-Callback, weil `recordToSample` beim ersten Mal nach der Mikrofon-Erlaubnis fragen kann (SDK: `micinput.requestAccess` und der automatische Dialog brauchen den Kontext von `update`). Loslassen ändert nichts (eingerastet); ein erneuter Druck auf B beendet die Aufnahme sofort und stellt sie in den Puffer. B kurz (losgelassen vor 0,4 s, ohne laufende Aufnahme) schließt das oberste Fenster, jetzt beim Loslassen statt beim Drücken. A aktiviert nur noch ein Fokusziel (Tile-Modus) bzw. öffnet und bestätigt das Aktionen-Overlay (Altformat); während der Aufnahme tut A nichts.
- **Fenster „Aufnahme“** nur aus der Tilemap (Spec 042): 30 × 6 Zellen mittig, Rahmen aus `frame-*`, Titelzeile invertiert mit „Aufnahme“ und „s / max s“, Pegelbalken aus `bar-left`, `bar-0` … `bar-8` (Achtel je Zelle, wie `server/tileraster/window.py`), `bar-right`, darunter „B: beenden und senden“. Der Pegel kommt aus `micinput.getLevel()` (0..1); dafür ruft die App während der Aufnahme `micinput.startListening()` und danach `stopListening()` (beides mit `pcall`; ohne Erfolg bleibt der Balken leer). Gezeichnet wird nur bei neuer Sekunde, anderem Balken oder anderem Status. Im Altformat (renderer.lua) liegt dasselbe Fenster über der Karte, sofern die Tilemap geladen ist. Endet die Aufnahme durch die Höchstdauer, verschwindet das Fenster ebenso.
- **Leerlauftext**: „B halten und sprechen“.
- **Version 0.6.0** (buildNumber 8): neue Bedienung, also Minor-Sprung. Ein offener Zweig hebt auf 0.5.2/7; dieser hier liegt darüber. Die App braucht ein neues `.pdx`; ein Release-Tag `playdate-v0.6.0` nur mit Zustimmung des Nutzers.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Aufnahme ist schnell beim Server (Priority: P1)

**Acceptance Scenarios**:

1. **Given** eine Aufnahme von 30 s, **When** sie hochgeladen wird, **Then** gehen 8 statt 27 Anfragen raus, alle über eine Verbindung, und die Inbox fragt in dieser Zeit höchstens alle 30 s.
2. **Given** die Verbindung reißt mitten im Upload ab, **When** die App neu versucht, **Then** baut sie eine neue Verbindung auf und setzt beim ersten fehlenden Chunk fort (wie Spec 028).
3. **Given** ein Eintrag aus 0.5 mit 8-KB-Chunks wartet im Puffer, **When** 0.6 startet, **Then** lädt er mit 8 KB fertig hoch.
4. **Given** der Upload ist fertig, **Then** steht im Journal von pocket-server die Dauer (`up_ms`) samt Chunks und Größe.

### User Story 2 – B halten zum Sprechen (Priority: P1)

1. **Given** die Tageskarte, **When** der Nutzer B 0,4 s hält, **Then** startet die Aufnahme, ein Fenster zeigt „Aufnahme“, Sekunden und den Pegel.
2. **When** er B loslässt, **Then** läuft die Aufnahme weiter; **When** er B noch einmal drückt, **Then** endet sie, das Fenster schließt, die Aufnahme geht in den Puffer.
3. **Given** ein Fenster liegt oben, **When** der Nutzer B kurz drückt, **Then** schließt das Fenster, keine Aufnahme.
4. **When** der Nutzer A hält, **Then** passiert keine Aufnahme; A kurz aktiviert wie bisher.
5. **Given** die Aufnahme läuft 30 s, **Then** endet sie von selbst und das Fenster schließt.

### Edge Cases

- Erlaubnisdialog für das Mikrofon beim ersten Halten: erscheint aus `update`, die Aufnahme beginnt danach.
- Server schließt die Verbindung zwischen zwei Anfragen (z. B. direkt gegen uvicorn im LAN, dort 5 s): die App merkt es über den Callback und baut beim nächsten Mal neu auf; kommt der Callback nicht, liefert die nächste Anfrage einen Fehler, der Puffer versucht es erneut mit neuer Verbindung.
- Neu koppeln während eines Uploads: Verbindung wird verworfen, der Puffer geht an den neuen Server (wie Spec 037).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Die App MUSS aufeinanderfolgende Anfragen an denselben Server über eine Verbindung mit Keep-alive schicken und DARF sie nach Erfolg NICHT schließen.
- **FR-002**: Die App MUSS die Verbindung bei Fehler, Schließen durch den Server, Adresswechsel und nach 20 s Leerlauf verwerfen; die nächste Anfrage baut neu auf.
- **FR-003**: Neue Aufnahmen MÜSSEN in Chunks zu 32 KB hochgehen; die Chunkgröße MUSS je Eintrag gespeichert sein, ohne Angabe gelten 8 KB.
- **FR-004**: Solange eine Aufnahme im Puffer wartet, DARF die Inbox höchstens alle 30 s abfragen (außer einem erzwungenen Abruf).
- **FR-005**: Das Downsampling MUSS je `step` Samples mitteln und das Ausgabeformat (8 Bit, Vorzeichen nach `Config.signed`) beibehalten.
- **FR-006**: Das `done` MUSS eine Diagnose `client` mit `up_ms`, `chunks`, `kb`, `chunk_kb`, `fails` tragen, gültig nach `client_diag`.
- **FR-007**: B halten (≥ 0,4 s) MUSS die Aufnahme starten, Loslassen DARF sie NICHT beenden, B erneut MUSS sie beenden und in den Puffer stellen; B kurz ohne Aufnahme MUSS das oberste Fenster schließen; A DARF NICHT aufnehmen.
- **FR-008**: Während der Aufnahme MUSS ein Fenster nur aus Tiles der Tilemap „Aufnahme“, Sekunden/Höchstdauer und einen Pegelbalken zeigen; es MUSS mit dem Ende der Aufnahme verschwinden, auch bei Höchstdauer.

## Success Criteria *(mandatory)*

- **SC-001**: Eine Aufnahme von 30 s ist auf echter Hardware in deutlich unter 30 s beim Server (Ziel: unter 15 s; gemessen mit `up_ms`).
- **SC-002**: Tests zeigen: eine Verbindung für mehrere Anfragen, neue nach Fehler; 32-KB-Chunks und alter 8-KB-Eintrag; Inbox-Pause; gemittelte Ausgabe; Bedienung mit B samt Fenster.
- **SC-003**: Server, Frontdoor und andere Clients bleiben unverändert.
