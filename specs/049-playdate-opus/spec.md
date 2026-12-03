# Feature Specification: Opus-Aufnahme im C-Teil der Playdate-App

**Feature Branch**: `049-playdate-opus`

**Created**: 2026-12-03

**Status**: umgesetzt (CI grün: ARM-Build, Linux-Prüfstand, Lua- und Server-Tests), Hand-Probe auf echtem Gerät offen

**Input**: GO des Nutzers (03.12., über den Concierge): Opus-Encoder als C-Teil der Playdate-App (gemischtes Lua- und C-Projekt, SDK 3.1.2), live kodiert während der Aufnahme, Upload in **einer** Anfrage nach dem Ende; der Server dekodiert Opus zu WAV für die Transkription. Nachträge desselben Abends: (1) Opus ist der Standardweg, kein Schalter schaltet ihn ab (nur Narrowband darf wählbar bleiben); der PCM-Rückfall greift nur bei einem echten Fehler und nie still. (2) Ein kleiner C-Netztest misst Aufbau und Übertragung getrennt, damit sich zeigt, ob Lua bremst oder System bzw. WLAN-Modul. (3) Aus Diktaten des Nutzers: Der Pegel ist zu leise bzw. unausgewogen, also automatische Pegelanpassung (AGC) im C-Teil und Normalisierung im PCM-Rückfall; Töne auch beim Ende mit B, unterscheidbar (Start hoch, Ende tief).

Baut auf Spec 028 (Store-and-forward), 037 (Build in der CI), 047 (B halten, Upload am Stück, Fenster „Senden“, Diagnose im `done`) auf; der Endpunkt `PUT /rec/probe` und das Netztest-Menü kommen aus Spec 048 (paralleler Zweig). Betroffene arc42-Kapitel: 5 (Bausteine: C-Teil, `opusdec`), 6 (Laufzeit: Aufnahme), 7 (Verteilung: `libopus0`), 8 (Konzepte: Audioformat), 11 (Risiken: C-Code auf dem Gerät).

## Entscheidungen

- **16 kHz Wideband, 12 kbit/s, SILK.** Whisper arbeitet intern mit 16 kHz; mehr Bandbreite bringt der Erkennung nichts. Wideband (bis 8 kHz) erhält die Zischlaute (s, f, sch), die Schmalband (bis 4 kHz) abschneidet und die im Deutschen Wörter unterscheiden. 12 kbit/s sind für SILK-Sprache gut verständlich. Größe (gemessen im Linux-Prüfstand an 22 s deutscher Sprache aus espeak-ng, mit Kopf und Längen, VBR ≈ 11 kbit/s): 25 s ≈ 33 KB, 2 Minuten ≈ 160 KB, also deutlich unter der 512-KB-Grenze für eine Anfrage (Spec 047). Zum Vergleich PCM aus 0.6: 30 s ≈ 260 KB.
- **Narrowband als Option**: `Config.opusNarrowband = true` (nur über `config.lua`, Entwickler) kodiert Schmalband mit 8 kbit/s (2 Minuten ≈ 117 KB). Kein Schalter schaltet Opus ab.
- **Encoder-Einstellungen**: `OPUS_APPLICATION_VOIP`, Modus SILK erzwungen (`OPUS_SET_FORCE_MODE`, private CTL 11002), `OPUS_SIGNAL_VOICE`, Bandbreite und Höchstbandbreite fest, VBR an, DTX, FEC und Verlustannahme aus, Komplexität 1 (Vorgabe `Config.opusComplexity`, 0..2 auf dem Gerät messen). 20-ms-Rahmen (320 Samples).
- **libopus-Build**: Festkomma (`FIXED_POINT`), ohne float-API (`DISABLE_FLOAT_API`), `-Os`, ohne Mehrkanal und Projektion, Temporäres über `NONTHREADSAFE_PSEUDOSTACK` aus einem Heap-Block (32 000 Bytes) statt VLA/alloca auf dem echten Stack. libopus prüft diesen Block nicht auf Überlauf; deshalb legt der Kern ihn selbst an (`OVERRIDE_OPUS_ALLOC_SCRATCH`), füllt ihn mit einem Muster und misst den Höchststand. Gemessen: 10–11,3 KB (Schmalband 5,4 KB); die CI bricht ab, wenn mehr als die Hälfte genutzt wird.
- **libopus nicht im Repo**: Die CI lädt je Lauf `opus-1.5.2.tar.gz` (downloads.xiph.org, Ersatz GitHub-Release) und prüft SHA-256 `65c1d2f7…a7ce1` (selbst geladen und gegen `SHA256SUMS.txt` von xiph.org geprüft). Lizenz BSD-3-Clause, Hinweis mit vollem Text in `docs/third-party/libopus.md` (Bedingung für Weitergabe als Binärdatei im pdx).
- **Mikrofon** (Inside Playdate with C, SDK 3.1.2, geprüft): `playdate->sound->setMicCallback(callback, context, source)` mit `int callback(void* context, int16_t* data, int len)`, Mono-Samples mit der Rate des Audiosystems (44,1 kHz, `getCurrentTime` zählt „44,100 per second“), aufgerufen „every audio cycle“, also im Audio-Thread (wie die Synth-Callbacks, die „on the audio render thread“ laufen). Rückgabe 1 = weiter, 0 = Ende; `setMicCallback` liefert die Quelle (1 intern, 2 Headset) oder 0 bei Fehler bzw. verweigerter Erlaubnis. In C gibt es keinen pausierenden Erlaubnisdialog: `requestMicAccess` muss vorher klappen. Die Lua-Seite ruft deshalb `playdate.sound.micinput.requestAccess()` im `update`-Kontext (B halten wird schon dort ausgewertet, Spec 047), der C-Teil prüft danach nur noch.
- **Threading**: Der Callback kopiert nur in einen Ring (65 536 Samples = 1,49 s, 128 KB; einfacher Erzeuger/Verbraucher mit `__atomic` acquire/release). Herunterrechnen und Kodieren laufen in `opusrec.update()` aus `playdate.update` mit einem Budget von 8 Rahmen je Aufruf; nichts blockiert. Läuft der Ring über (Hauptschleife steht länger als 1,5 s), zählt `status()` die verworfenen Samples.
- **Herunterrechnen 44,1 → 16 kHz**: FIR-Tiefpass mit 47 Taps (Kaiser-Fenster, Grenze 7,4 kHz, Q15; −3 dB bei 7 kHz, −36 dB bei 9 kHz, unter −75 dB ab 10 kHz), dann lineare Interpolation an den Ausgabestellen (Schritt 441/160, nur Ganzzahlen). Etwa 2 Mio. Multiplikationen je Sekunde Ton.
- **AGC (Nachtrag 3)** im Kern nach dem Herunterrechnen, vor dem Kodieren, je 20-ms-Rahmen: Leistung des Rahmens geglättet (steigt sie, zur Hälfte je Rahmen, also Attack ~40 ms; fällt sie, zu 1/16, Release ~300 ms), Verstärkung auf Ziel −20 dBFS RMS, nach unten sofort, nach oben zu 1/8 je Rahmen (~160 ms), Bereich −12 bis +24 dB (Start +6 dB). Rauschsperre: unter −55 dBFS RMS bleibt die Verstärkung stehen, Stille wird nicht hochgezogen. Innerhalb eines Rahmens wird die Verstärkung linear übergeblendet; danach ein weicher Limiter (linear bis −4,3 dBFS, darüber rational gegen Vollaussteuerung, die nie erreicht wird). Nur Ganzzahlen (Q12, keine 64-Bit-Division je Sample). Der Pegelbalken zeigt die Spitze nach der AGC. Gemessen im Prüfstand (synthetisch): Spitze −30 dBFS → Sprach-RMS −21,5 dBFS, Spitze −0,1 dBFS → −21,5 dBFS bei Spitze −1,4 dBFS, Rauschen −70 dBFS → −67 dBFS. Die CI prüft dasselbe an der espeak-Probe (Ziel ±6 dB, Spitze < 32 700, Stille ≤ −58 dBFS): Spitze −30 dBFS → −25,2 dBFS Sprach-RMS (Spitze −6,7 dBFS), Spitze −0,1 dBFS → −23,9 dBFS (Spitze −4,7 dBFS), Stille −67 dBFS. Dass Sprache etwas unter −20 dBFS landet, liegt an Pausen und leisen Silben im Mittel; auf dem Gerät nachhören (T013). Das Spektralmaß gleicht den Pegelunterschied vor der Distanz aus.
- **Normalisierung im PCM-Rückfall** (Nachtrag 3): Vor dem Herunterrechnen sucht `Recorder.normGain` die Spitze der 8-Bit-Rohdaten und hebt auf etwa −3 dBFS (90 von 127) an, höchstens ×8, nie leiser; angewandt nach dem Mitteln.
- **Dateiformat PDOP v1** (big-endian): `"PDOP"`, Version 1, Rahmenlänge in ms (20), Rate als u32 (16000), 2 Bytes reserviert; je Paket `u16` Länge plus Daten. Bit 15 der Länge kennzeichnet ein Rückfall-Paket mit PCM (signed 8 Bit, 8 kHz), wenn der Encoder während der Aufnahme scheitert. Ein abgeschnittenes letztes Paket (Absturz) überspringt der Decoder. Geschrieben wird über `pd->file` in Blöcken zu 4 KB nach `rec/<id>.raw`; Outbox und Wiederherstellung bleiben damit beim gewohnten Dateinamen.
- **Lua-Schnittstelle** (`opusrec`, registriert in `eventHandler(kEventInitLua)` mit `registerClass(…, isstatic = 1)`): `available()`, `start(path, bitrate, narrowband, complexity)`, `update()`, `stop()`, `level()`, `status()`, `info()`, `nettest(host, port, ssl, path, token, bytes)`, `nettestResult()`.
- **Upload**: unverändert über die Outbox (Spec 047): ein `PUT /rec/{id}/chunk/0`, dann `done` mit `format: "opus"`, `rate: 16000`, `chunks: 1`. Der Server nahm bisher `u8` (Playdate) und `s16le` (Browser bzw. R1) an; `opus` kommt dazu.
- **Server**: `server/opusdec.py` dekodiert per ctypes gegen die System-libopus (`ctypes.util.find_library("opus")`, Debian/Ubuntu `libopus0`; `PDC_LIBOPUS` überschreibt den Pfad) zu 16-Bit-WAV mit 16 kHz mono, bevor ein Provider transkribiert. Fehlt libopus, antwortet `done` mit **415** und einer Zeile im Journal; der Playdate behält die Aufnahme im Puffer und versucht es mit wachsender Pause weiter, bis der Server sie annimmt. `GET /health` zeigt `opus: true|false`. Neue Abhängigkeit `libopus0` (im GO freigegeben): `host/setup-host.sh` installiert sie idempotent mit den übrigen Paketen, wirksam mit `sudo pocket-update`.
- **Höchstdauer 2 Minuten mit Tönen** (Opus): Start mit B hoch (880 Hz, 0,1 s), nach jeder vollen Minute (660 Hz, 0,15 s), Ende mit B tief (440 Hz, 0,2 s), Schlusston bei 2 Minuten tiefer und länger (330 Hz, 0,5 s); dann endet die Aufnahme von selbst und geht in den Puffer. Start- und Endton gelten auch im PCM-Rückfall (Schlusston dort bei 30 s). Der PCM-Rückfall bleibt bei 30 s (sein Puffer liegt ganz im Speicher: 2 Minuten wären 5,3 MB Sample plus dieselbe Menge als Lua-String).
- **Absturzmarke**: Vor `opusrec.start` steht die Aufnahme-ID im Datastore `opusrec` (`active`), nach sauberem Ende nicht mehr. Steht sie beim Start der App noch da, gilt der letzte Lauf als abgestürzt: einmal `/rec/diag` mit `why: "crash"`, `stage: "opus"`, `v` (Version), `b` (buildNumber), offline im Datastore gepuffert (höchstens 8 Berichte), und der C-Encoder bleibt aus, bis sich `version+buildNumber` ändert. Die halb geschriebene Opus-Datei rettet `Recorder.recover()` in den Puffer (`grund: "crash"`). Beenden über das Systemmenü während der Aufnahme schließt die Datei sauber (`gameWillTerminate`), das zählt nicht als Absturz.
- **Systemabsturzbericht nicht lesbar**: Laut SDK-Doku (Lua und C) hat ein Spiel Dateizugriff nur auf seinen Datenordner und sein pdx; `crashlog.txt` des Systems liegt außerhalb. Eine API zum Lesen gibt es nicht. Die Marke ist deshalb der einzige Hinweis am Gerät; den Text des Absturzes liefert nur der Datenträgermodus bzw. der Simulator.
- **C-Netztest** (Nachtrag 2, klein gehalten): `opusrec.nettest(host, port, ssl, "/rec/probe", token, bytes)` öffnet eine TCP-Verbindung über `playdate->network->tcp` (mit TLS, wenn `ssl`), schreibt einen `PUT` mit `X-Token` und `bytes` Nullbytes und liest die Statuszeile. Gemessen werden getrennt: Aufbau (bis der `open`-Callback kommt, inkl. TLS), Senden (bis alles geschrieben und `getSentBytesPending` 0 ist) und Antwort. `Opus.netTest(bytes)` meldet das Ergebnis als `/rec/diag` mit `why: "netztest_c"`, `c_conn`, `c_send`, `c_resp`, `c_kbps`, `c_bytes`, `c_status` bzw. `c_err` (höchstens 8 Schlüssel). Der Endpunkt `PUT /rec/probe` und das Netztest-Menü kommen aus Spec 048; der Netztest ruft ihn als Schritt 9 (128 KB) nach den TCP-Schritten aus Lua auf (T014) und zeigt „C ↑ 128 KB“ in KB/s (das Fenster hat damit 15 Zeilen, die ganze Bildschirmhöhe).
- **Version 0.7.0** (buildNumber 10): neuer Aufnahmeweg mit C-Teil. Ein Release-Tag `playdate-v0.7.0` nur mit Zustimmung des Nutzers.

## Speicher und Rechenzeit (Schätzung, Messung auf dem Gerät offen)

- **Heap**: Encoder-Zustand `opus_encoder_get_size(1)` 24 612 Bytes, Ring 131 072, Kern-Struktur (Rahmen, Schreibpuffer, FIR-Leitung) 5 112, Pseudo-Stack 32 000; zusammen rund 190 KB von 16 MB. Ring und Pseudo-Stack bleiben nach der ersten Aufnahme liegen (der Audio-Thread darf noch einmal in den Ring schreiben; libopus hält den Pseudo-Stack global).
- **Stack**: Die CI meldet den Verbrauch je Funktion (`-fstack-usage`). Größter Rahmen: `silk_encode_frame_FIX` mit 9 480 Bytes, die Kette bis dorthin grob 12 KB. Der Spiel-Stack des Playdate ist laut Beispiel-Makefiles des SDK 61 800 Bytes (auf dem Gerät nicht dokumentiert, Risiko gering).
- **Code**: `pdex.elf` text 126 560, data 296, bss 10 296 Bytes; `pdex.bin` im pdx 101 067 Bytes; pdx gesamt 202 069 Bytes, ZIP 198 671 Bytes (CI-Lauf vom 03.12.).
- **Rechenzeit**: Im Linux-Prüfstand (x86 der CI, `opus_encode` allein) 52 / 64 / 92 µs je 20-ms-Rahmen bei Komplexität 0 / 1 / 2, Schmalband 36 µs. Der Cortex-M7 des Playdate (168 MHz, Festkomma) ist grob 10- bis 20-mal langsamer: geschätzt 1–3 ms je Rahmen, also 5–15 % CPU, dazu der Tiefpass (~2 Mio. MAC/s, etwa 1–2 %). `opusrec.status()` misst auf dem Gerät µs je Rahmen (Mittel und Spitze); danach wird die Komplexität festgelegt.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Längere Aufnahme, kleine Datei (Priority: P1)

1. **Given** die App mit C-Teil, **When** der Nutzer B hält, **Then** startet eine Opus-Aufnahme, ein Ton klingt, das Fenster zeigt „Aufnahme“, Sekunden „/ 120 s“ und den Pegel aus `opusrec.level()`.
2. **Given** eine laufende Aufnahme, **When** eine Minute um ist, **Then** klingt ein Ton; **When** zwei Minuten um sind, **Then** klingt der Schlusston, die Aufnahme endet und das Fenster zeigt das Senden.
3. **Given** eine beendete Opus-Aufnahme, **Then** geht sie in einer Anfrage hoch, `done` trägt `format: "opus"`, `rate: 16000` und `client.codec = "opus"`, und der Server transkribiert das dekodierte WAV.

### User Story 2 – Rückfall nur bei Fehler, nie still (Priority: P1)

1. **Given** der C-Teil fehlt, der Encoder startet nicht, er scheitert während der Aufnahme oder die Absturzmarke ist gesetzt, **Then** nimmt die App auf dem Weg von 0.6 (PCM) bzw. mit PCM-Paketen weiter auf, das `done` trägt `codec: "pcm"` und `grund` (`kein_c`, `init`, `lauf`, `crash`), und nach dem Senden steht „ohne Opus gesendet“ im Fenster und in der Statuszeile.
2. **Given** die App stürzt während einer Opus-Aufnahme ab, **When** sie neu startet, **Then** geht einmal `/rec/diag` mit `why: "crash"`, `stage: "opus"` raus (auch nach einer Offline-Phase), die halbe Aufnahme kommt in den Puffer, und Opus bleibt aus bis zur nächsten Version.

### User Story 3 – Server ohne libopus (Priority: P2)

1. **Given** ein Server ohne `libopus0`, **When** ein `done` mit `format: "opus"` kommt, **Then** antwortet er 415 und schreibt eine Zeile ins Journal; die Aufnahme bleibt am Gerät und geht nach `sudo pocket-update` durch.

### User Story 4 – Netztest in C (Priority: P3)

1. **Given** das Netztest-Menü aus Spec 048, **When** der Schritt „C“ läuft, **Then** steht im Journal ein `/rec/diag` mit `netztest_c`, Aufbau- und Sendezeit getrennt.

### Edge Cases

- Erster Start: Erlaubnisdialog fürs Mikrofon kommt aus Lua (`requestAccess`) vor dem C-Start; verweigert der Nutzer, scheitert auch der Rückfall (wie in 0.6).
- Schreibfehler (Speicher voll) während der Aufnahme: die Aufnahme endet, was in der Datei steht, geht hoch (`grund: "lauf"`).
- Hauptschleife hängt über 1,5 s (z. B. Netz-Callback): Samples gehen verloren; `status()` zählt sie (auf dem Gerät prüfen, ob das je vorkommt).
- Alte Puffer-Einträge (u8 aus 0.5/0.6) laden unverändert; ein RAW ohne Eintrag erkennt `recover()` am Kopf `PDOP`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Die App MUSS mit vorhandenem, nicht gesperrtem C-Teil mit Opus aufnehmen (16 kHz, SILK, Wideband 12 kbit/s, 20-ms-Rahmen); es DARF keinen Schalter geben, der Opus abschaltet (Narrowband 8 kbit/s DARF wählbar sein).
- **FR-002**: Der Mikrofon-Callback DARF nur in den Ring kopieren; Herunterrechnen und Kodieren MÜSSEN aus `playdate.update` laufen und DÜRFEN NICHT blockieren.
- **FR-003**: Die Opus-Aufnahme MUSS nach 2 Minuten enden; Töne MÜSSEN beim Start, nach jeder vollen Minute und zum Schluss klingen.
- **FR-004**: Der PCM-Rückfall DARF nur bei einem echten Fehler greifen (C-Teil fehlt, Init scheitert, Encoder scheitert während der Aufnahme, Absturzmarke). Jedes `done` MUSS im `client` `codec` tragen, bei pcm zusätzlich `grund` aus `kein_c`, `init`, `lauf`, `crash`; insgesamt höchstens 8 Schlüssel aus `[a-z_]`. Nach dem Rebase auf Spec 048 (dort `up_ms`, `kb`, `req`, `fails`, `kbps`, `conn_ms`, `weg`, `post_ms`) entfallen `kb` und `fails`: Die Größe kennt der Server ohnehin (Summe der Chunks, `size` im Eintrag), und jeder Fehlversuch geht schon als eigene Zeile `upload_fail` an `/rec/diag` (mit `try`). Zeit, Durchsatz, Aufbau, Weg und Wartezeit nach dem Ende (`post_ms`) bleiben, weil nur das Gerät sie messen kann. Ergebnis: `codec`, `grund`, `up_ms`, `req`, `kbps`, `conn_ms`, `weg`, `post_ms`.
- **FR-005**: Nach einer pcm-Aufnahme MUSS das Gerät nach dem Senden „ohne Opus gesendet“ zeigen (Fenster und Statuszeile).
- **FR-006**: Scheitert der Encoder während der Aufnahme, DARF die Aufnahme NICHT verloren gehen: der Rest MUSS als PCM-Pakete in derselben Datei landen bzw. bei einem Schreibfehler das Geschriebene hochgehen.
- **FR-007**: Vor dem Start des Encoders MUSS eine Marke im Datastore stehen, nach sauberem Ende DARF sie NICHT mehr stehen; eine Marke beim Start MUSS einmal `/rec/diag` (`crash`, `opus`) auslösen (offline gepuffert) und Opus bis zur nächsten App-Version abschalten.
- **FR-008**: Der Server MUSS `format: "opus"` annehmen, PDOP mit libopus zu 16-kHz-WAV dekodieren und ohne libopus mit 415 und einer Zeile im Journal ablehnen.
- **FR-009**: Die CI MUSS den C-Teil für das Gerät bauen (pdex.bin im pdx, Größen in der Zusammenfassung) und denselben Kern unter Linux an einer deutschen Sprachprobe prüfen (Dauer ±40 ms, Spektralmaß, Rechenzeit, Speicher); libopus MUSS gepinnt und per SHA-256 geprüft sein.
- **FR-011**: Der C-Teil MUSS vor dem Kodieren den Pegel anpassen (Ziel −20 dBFS RMS, höchstens +24 dB, Rauschsperre, weicher Limiter); eine leise Probe (Spitze −30 dBFS) MUSS danach im Zielbereich (±6 dB) liegen, eine laute DARF NICHT clippen, Stille DARF NICHT hochgezogen werden. Der Pegelbalken MUSS den Pegel nach der AGC zeigen. Der PCM-Rückfall MUSS auf etwa −3 dBFS Spitze normalisieren (höchstens ×8).
- **FR-012**: Töne MÜSSEN beim Start mit B, beim Ende mit B, nach jeder Minute und bei der Höchstdauer klingen und unterscheidbar sein (Start hoch, Ende tief).
- **FR-010**: Der C-Netztest MUSS Aufbau und Übertragung getrennt messen und als `/rec/diag` (`netztest_c`) melden.

## Success Criteria *(mandatory)*

- **SC-001**: 25 s Sprache ergeben höchstens 40 KB; 2 Minuten passen in eine Anfrage (unter 512 KB).
- **SC-002**: Linux-Prüfstand: Dauer ±40 ms, Korrelation der Log-Spektren (0,1–7 kHz) ≥ 0,80, Log-Spektral-Distanz ≤ 12 dB, Pseudo-Stack höchstens zur Hälfte genutzt, keine verworfenen Samples. Erreicht (Wideband 12 kbit/s, Komplexität 1): Abweichung +18 ms (aufgefüllter letzter Rahmen), Spektralkorrelation 0,857, Distanz 9,8 dB, Wellenform-Korrelation 0,88 nach 7 ms Verzögerung; Grenzen aus synthetischen Proben (0,91 / 5,4 dB) und dieser Sprachprobe mit Abstand gewählt; Schmalband im Wideband-Maß fällt an der synthetischen Probe durch (0,57 / 39 dB), das Maß trennt also.
- **SC-003**: Auf echter Hardware: Aufnahme von 2 Minuten ohne verworfene Samples, Kodierzeit je Rahmen deutlich unter 20 ms, Transkript so gut wie mit PCM (Hand-Probe, T013).
- **SC-004**: Tests zeigen Opus als Standard, die vier Rückfallgründe samt Meldung, Töne und 2 Minuten, Absturzmarke mit Bericht und Abschalten bis zur neuen Version, `done` mit Opus am Server, 415 ohne libopus.

## Annahmen

- Der Mikrofon-Callback liefert 44,1 kHz (Rate des Audiosystems laut Doku); liefert ein Headset eine andere Rate, stimmt die Tonhöhe nicht (auf dem Gerät prüfen).
- `playdate->system->getElapsedTime` (µs-genau) misst die Kodierzeit; Lua nutzt `resetElapsedTime` nicht.
- `registerClass` mit `isstatic = 1` legt eine globale Tabelle `opusrec` an (laut Doku „plain table“).
- Die C-API für TCP teilt die Netzwerk-Erlaubnis mit Lua; sonst fragt `tcp->requestAccess` einmal nach.
