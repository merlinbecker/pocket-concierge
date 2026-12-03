# Feature Specification: Playdate-Aufnahme mit B und schneller Upload

**Feature Branch**: `047-playdate-aufnahme`

**Created**: 2026-12-03

**Status**: umgesetzt (03.12., Nachtrag abends: Senden am Stück, Fenster „Senden“), Hand-Probe auf echtem Gerät offen

**Input**: Zwei Rückmeldungen zum Playdate (03.12., über den Concierge). (B) Der Upload einer Aufnahme dauert viel zu lange: Laut Protokoll der Frontdoor bestand eine Aufnahme aus 27 Chunks zu 8 KB, jeder `PUT` brauchte rund 6 s, zusammen über 3 Minuten. (C) Die Bedienung soll sich ändern: B halten startet die Aufnahme, sie läuft nach dem Loslassen weiter, B noch einmal beendet sie; währenddessen ein Fenster mit Dauer und Pegel; A nur noch zum Abhaken und Wählen.

**Nachtrag (03.12. abends, Vorgabe des Nutzers)**: (1) Die Aufnahme geht am Stück in **einer** Anfrage statt in 32-KB-Chunks. (2) Während des Sendens zeigt dasselbe Fenster den Fortschritt, ehrlich: echter Balken nur, wenn das SDK einen Upload-Fortschritt liefert. Es bleibt offen, bis das Senden fertig ist oder scheitert; B schließt es jederzeit. (3) Die Aufnahme bleibt lokal gespeichert, bis der Server sie bestätigt, auch über einen Neustart.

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
- **Am Stück (Nachtrag)**: Eine Aufnahme geht als ein `PUT /rec/{id}/chunk/0` mit allen Daten, danach `POST /done` mit `chunks = 1`; das Protokoll bleibt, nur die Chunkgröße ist die ganze Datei (höchstens 512 KB). Typisch sind bis 265 KB (30 s × 8820 Hz). Dafür steigt `CHUNK_MAX` in pocket-server auf 512 KB, und die Frontdoor bekommt am öffentlichen Geräte-Eingang eine eigene Location `^/rec(/|$)` mit `client_max_body_size 512k`; `r1`, `task-text`, `interaction`, `inbox` und `events` bleiben bei 64k (im Tailnet gilt ohnehin 10 MB). `/rec` teilen sich Playdate und R1; der R1 schickt weiter seine eigenen Chunks. Begründung: Mit gehaltener Verbindung kostet jede weitere Anfrage zwar keinen Handshake mehr, aber jede wartet auf ihre Antwort (eine Runde übers Netz); eine Anfrage ist die kürzeste Form. Nachteil: Reißt die Verbindung ab, geht die ganze Aufnahme noch einmal; bei 265 KB ist das vertretbar.
- **Alte Einträge**: Jeder Eintrag im Puffer merkt sich seine Chunkgröße (`size`); Einträge aus 0.5 (ohne `size`, 8 KB) und aus dem ersten Stand dieses Zweigs (32 KB) laden unverändert weiter. Antwortet ein Server oder eine Frontdoor mit dem alten Limit 413, teilt die App den Eintrag in 32-KB-Chunks und gleicht neu ab; ein neuer Playdate läuft so auch gegen einen noch nicht aktualisierten Server.
- **Lokal speichern bis bestätigt (Nachtrag)**: `rec/<id>.raw` und der Puffer-Eintrag werden erst nach einem `done` mit 2xx gelöscht. Jeder andere Ausgang (Netzfehler, 5xx, auch 4xx außer 409) lässt beides liegen; `update` versucht es mit wachsender Pause (2 s bis 60 s) erneut. 409 (Server fehlt ein Chunk) gleicht neu ab. Der Puffer steht im `datastore`; nach einem Neustart fragt die App für jede Aufnahme zuerst den Stand beim Server ab (`next = nil`). Zwei Lücken sind geschlossen: (a) Das WAV fällt erst weg, nachdem der Puffer-Eintrag geschrieben ist; `Recorder.recover()` beim Start verarbeitet ein liegengebliebenes WAV neu, stellt ein RAW ohne Eintrag in den Puffer und räumt ein WAV neben einem schon gepufferten RAW weg. (b) Fehlt das RAW eines Eintrags, fällt der Eintrag heraus („Aufnahme fehlt“), statt den Puffer für immer zu blockieren oder einen leeren Körper zu senden.
- **Fortschritt beim Senden, Befund SDK (Nachtrag)**: Laut Inside Playdate (SDK 3.1.2) liefert `http:getProgress()` „the number of bytes already read from the connection and the total bytes the server plans to send“, zählt also nur die **Antwort**; einen Upload-Fortschritt beschreibt die Doku nicht (auch die C-API `getProgress(conn, &read, &total)` nicht). Die App zeigt deshalb Phasen: „verbinde …“ (Abgleich `GET /rec/{id}`), „sende 220 KB … 4 s“ mit einem laufenden Block im Balken (Zeichen, dass es weitergeht, kein Prozentwert), „warte auf Bestätigung …“ (`done`), „bestätigt“ (2 s, dann zu) bzw. „wird später gesendet“ (3 s, dann zu; der Puffer versucht es weiter). Meldet `getProgress` während des Sendens doch einen Wert über 0 mit der Größe des Körpers als Gesamt (und noch keinen Antwortstatus), nutzt die App ihn als echten Balken („sende 110/220 KB“). Ob das so ist, zeigt erst die Hardware.
- **Fenster „Senden“ (Nachtrag)**: Nach dem Ende der Aufnahme (B oder Höchstdauer) bleibt das Fenster offen, Titel „Senden“, rechts die Größe, gleicher Rahmen und Balken. Es schließt von selbst nach „bestätigt“ bzw. „wird später gesendet“. B schließt es jederzeit; der Upload läuft im Hintergrund weiter, die Fußzeile zeigt wie bisher den Puffer.
- **Inbox während des Uploads**: Wartet eine Aufnahme im Puffer, fragt die Inbox höchstens alle 30 s statt alle 5 s; ein erzwungener Abruf (`nextPoll = 0`, z. B. nach der Kopplung) geht immer. Damit der fällige Abruf überhaupt drankommt, fragt `playdate.update` zuerst die Inbox und dann die Outbox (vorher gewann der Upload jeden freien Platz).
- **Downsampling als Mittelwert**: Je 5 aufeinanderfolgende Samples werden gemittelt (Kastenfilter, einfacher Tiefpass) statt nur jedes fünfte zu nehmen; das senkt Aliasing hörbar. Die Ausgabe behält das Format: 8 Bit unsigned (WAV-Spezifikation, Mitte 128) bzw. signed, wenn `Config.signed` gesetzt ist (der Server wertet `signed` im `done` aus wie bisher). Unsigned wird direkt über die Bytes gemittelt (linear), signed über das Zweierkomplement; gerundet zur nächsten ganzen Zahl. Ein unvollständiger Rest am Ende fällt weg (höchstens 4 Samples). Die Arbeit läuft weiter als Coroutine; sie ist etwa fünfmal so groß wie vorher und gibt deshalb öfter ab (alle 2000 statt 8000 Ausgabe-Samples). Wird es auf Hardware zu langsam, wandert es in C (CLAUDE.md).
- **Diagnose**: Das `done` trägt `client` wie beim R1 (`server/main.py`, `client_diag`: höchstens 8 Schlüssel `[a-z_]`, Zahlen oder kurze Texte, keine Wahrheitswerte): `up_ms` (ms vom ersten Upload-Schritt dieses App-Laufs bis zum `done`), `chunks`, `kb`, `chunk_kb`, `fails` (gescheiterte Versuche). Nach einem Neustart der App mitten im Upload zählt `up_ms` ab dem Neustart. pocket-server schreibt die Werte ins Journal.
- **B halten = Aufnahme** (Problem C): B gedrückt seit mindestens 0,4 s startet die Aufnahme. Geprüft wird in `playdate.update`, nicht in einem Timer oder Tasten-Callback, weil `recordToSample` beim ersten Mal nach der Mikrofon-Erlaubnis fragen kann (SDK: `micinput.requestAccess` und der automatische Dialog brauchen den Kontext von `update`). Loslassen ändert nichts (eingerastet); ein erneuter Druck auf B beendet die Aufnahme sofort und stellt sie in den Puffer. B kurz (losgelassen vor 0,4 s, ohne laufende Aufnahme) schließt das oberste Fenster, jetzt beim Loslassen statt beim Drücken. A aktiviert nur noch ein Fokusziel (Tile-Modus) bzw. öffnet und bestätigt das Aktionen-Overlay (Altformat); während der Aufnahme tut A nichts.
- **Fenster „Aufnahme“** nur aus der Tilemap (Spec 042): 30 × 6 Zellen mittig, Rahmen aus `frame-*`, Titelzeile invertiert mit „Aufnahme“ und „s / max s“, Pegelbalken aus `bar-left`, `bar-0` … `bar-8` (Achtel je Zelle, wie `server/tileraster/window.py`), `bar-right`, darunter „B: beenden und senden“. Der Pegel kommt aus `micinput.getLevel()` (0..1); dafür ruft die App während der Aufnahme `micinput.startListening()` und danach `stopListening()` (beides mit `pcall`; ohne Erfolg bleibt der Balken leer). Gezeichnet wird nur bei neuer Sekunde, anderem Balken oder anderem Status. Im Altformat (renderer.lua) liegt dasselbe Fenster über der Karte, sofern die Tilemap geladen ist. Endet die Aufnahme (B oder Höchstdauer), zeigt das Fenster das Senden (Nachtrag).
- **Leerlauftext**: „B halten und sprechen“.
- **Version 0.6.0** (buildNumber 8): neue Bedienung, also Minor-Sprung. Ein offener Zweig hebt auf 0.5.2/7; dieser hier liegt darüber. Die App braucht ein neues `.pdx`; ein Release-Tag `playdate-v0.6.0` nur mit Zustimmung des Nutzers.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Aufnahme ist schnell beim Server (Priority: P1)

**Acceptance Scenarios**:

1. **Given** eine Aufnahme von 30 s, **When** sie hochgeladen wird, **Then** gehen drei Anfragen raus (`GET /rec/{id}`, ein `PUT` mit allen Daten, `done`) statt 28, alle über eine Verbindung, und die Inbox fragt in dieser Zeit höchstens alle 30 s.
2. **Given** die Verbindung reißt mitten im Upload ab, **When** die App neu versucht, **Then** baut sie eine neue Verbindung auf und sendet erneut (wie Spec 028); Datei und Eintrag bleiben, bis der Server das `done` bestätigt, auch über einen Neustart.
3. **Given** ein Eintrag aus 0.5 mit 8-KB-Chunks wartet im Puffer, **When** 0.6 startet, **Then** lädt er mit 8 KB fertig hoch (ebenso 32-KB-Einträge).
5. **Given** ein alter Server mit 64-KB-Grenze, **When** er auf das `PUT` mit 413 antwortet, **Then** teilt die App in 32-KB-Chunks.
6. **Given** eine Aufnahme ist beendet, **Then** zeigt das Fenster „verbinde …“, „sende … KB … s“, „warte auf Bestätigung …“ und „bestätigt“; scheitert es, „wird später gesendet“. B schließt das Fenster, gesendet wird trotzdem.
4. **Given** der Upload ist fertig, **Then** steht im Journal von pocket-server die Dauer (`up_ms`) samt Chunks und Größe.

### User Story 2 – B halten zum Sprechen (Priority: P1)

1. **Given** die Tageskarte, **When** der Nutzer B 0,4 s hält, **Then** startet die Aufnahme, ein Fenster zeigt „Aufnahme“, Sekunden und den Pegel.
2. **When** er B loslässt, **Then** läuft die Aufnahme weiter; **When** er B noch einmal drückt, **Then** endet sie, die Aufnahme geht in den Puffer, das Fenster zeigt das Senden.
3. **Given** ein Fenster liegt oben, **When** der Nutzer B kurz drückt, **Then** schließt das Fenster, keine Aufnahme.
4. **When** der Nutzer A hält, **Then** passiert keine Aufnahme; A kurz aktiviert wie bisher.
5. **Given** die Aufnahme läuft 30 s, **Then** endet sie von selbst und das Fenster zeigt das Senden.

### Edge Cases

- Erlaubnisdialog für das Mikrofon beim ersten Halten: erscheint aus `update`, die Aufnahme beginnt danach.
- Server schließt die Verbindung zwischen zwei Anfragen (z. B. direkt gegen uvicorn im LAN, dort 5 s): die App merkt es über den Callback und baut beim nächsten Mal neu auf; kommt der Callback nicht, liefert die nächste Anfrage einen Fehler, der Puffer versucht es erneut mit neuer Verbindung.
- Neu koppeln während eines Uploads: Verbindung wird verworfen, der Puffer geht an den neuen Server (wie Spec 037).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Die App MUSS aufeinanderfolgende Anfragen an denselben Server über eine Verbindung mit Keep-alive schicken und DARF sie nach Erfolg NICHT schließen.
- **FR-002**: Die App MUSS die Verbindung bei Fehler, Schließen durch den Server, Adresswechsel und nach 20 s Leerlauf verwerfen; die nächste Anfrage baut neu auf.
- **FR-003**: Neue Aufnahmen MÜSSEN am Stück in einer Anfrage (`chunk/0`, `chunks = 1`, bis 512 KB) hochgehen; die Chunkgröße MUSS je Eintrag gespeichert sein, ohne Angabe gelten 8 KB; auf 413 MUSS die App in 32-KB-Chunks teilen. Server (`CHUNK_MAX`) und Frontdoor (`/rec` am öffentlichen Geräte-Eingang) MÜSSEN 512 KB annehmen.
- **FR-003a**: RAW-Datei und Puffer-Eintrag DÜRFEN erst nach einem `done` mit 2xx gelöscht werden; Fehlschläge MÜSSEN mit wachsender Pause wiederholt werden, auch nach einem Neustart; liegengebliebene WAV/RAW MÜSSEN beim Start wieder in den Puffer.
- **FR-008a**: Nach der Aufnahme MUSS das Fenster die Phasen des Sendens zeigen und DARF einen Prozentwert nur aus einem echten Upload-Fortschritt ableiten; B MUSS es jederzeit schließen, ohne den Upload anzuhalten.
- **FR-004**: Solange eine Aufnahme im Puffer wartet, DARF die Inbox höchstens alle 30 s abfragen (außer einem erzwungenen Abruf).
- **FR-005**: Das Downsampling MUSS je `step` Samples mitteln und das Ausgabeformat (8 Bit, Vorzeichen nach `Config.signed`) beibehalten.
- **FR-006**: Das `done` MUSS eine Diagnose `client` mit `up_ms`, `chunks`, `kb`, `chunk_kb`, `fails` tragen, gültig nach `client_diag`.
- **FR-007**: B halten (≥ 0,4 s) MUSS die Aufnahme starten, Loslassen DARF sie NICHT beenden, B erneut MUSS sie beenden und in den Puffer stellen; B kurz ohne Aufnahme MUSS das oberste Fenster schließen; A DARF NICHT aufnehmen.
- **FR-008**: Während der Aufnahme MUSS ein Fenster nur aus Tiles der Tilemap „Aufnahme“, Sekunden/Höchstdauer und einen Pegelbalken zeigen; mit dem Ende der Aufnahme (auch bei Höchstdauer) MUSS es zum Fenster „Senden“ werden.

## Success Criteria *(mandatory)*

- **SC-001**: Eine Aufnahme von 30 s ist auf echter Hardware in deutlich unter 30 s beim Server (Ziel: unter 15 s; gemessen mit `up_ms`).
- **SC-002**: Tests zeigen: eine Verbindung für mehrere Anfragen, neue nach Fehler; Senden am Stück, alte 8- und 32-KB-Einträge, 413-Rückfall; Löschen erst nach bestätigtem `done`, Wiederholung mit Pause und nach Neustart, Rettung nach Absturz; Inbox-Pause; gemittelte Ausgabe; Bedienung mit B samt Fenster „Aufnahme“ und „Senden“ (Phasen, echter Balken nur mit Upload-Fortschritt).
- **SC-003**: Andere Clients bleiben unverändert; Server und Frontdoor ändern nur die Grenze für `/rec` (512 KB), die übrigen Geräte-Pfade bleiben bei 64 KB.
