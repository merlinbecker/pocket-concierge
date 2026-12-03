# Implementation Plan: Playdate-Aufnahme mit B und schneller Upload

**Branch**: `047-playdate-aufnahme` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

## Summary

`net.lua` hält eine Verbindung je Server offen (Keep-alive) und verwirft sie nur bei Fehlern, Schließen, Adresswechsel oder Leerlauf. `outbox.lua` lädt in 32-KB-Chunks mit gespeicherter Chunkgröße je Eintrag und schickt eine Diagnose im `done`. `inbox.lua` fragt während eines Uploads nur alle 30 s. `recorder.lua` mittelt beim Downsampling und liefert den Pegel. `main.lua` und `view.lua` stellen die Aufnahme auf B halten um und zeigen ein Fenster „Aufnahme“ aus Tiles.

## Technical Context

Lua 5.4 (Playdate SDK 3.x, `playdate.network.http`, `playdate.sound.micinput`). API gegen Inside Playdate (SDK 3.1.2) geprüft: `setKeepAlive`, `close` (schließt die Verbindung, Objekt bleibt nutzbar), `get`/`post`/`query` öffnen nur bei Bedarf, `http.new` und `recordToSample` nur aus dem `update`-Kontext, `micinput.startListening`/`getLevel`. Tests: `pytest -q playdate/tests` (lupa), `pytest -q host/tests/test_frontdoor_generator.py`.

## Constitution Check

- I Generisch: keine Adressen oder Schlüssel; Tests mit `example.invalid` und Platzhalter-Schlüssel. ✔
- II Dünner Client: Die Logik bleibt am Server; neu am Client sind nur Transport, Bedienung und ein festes Statusfenster aus der Tilemap (wie Leerlauf und Kopplung). ✔
- III Robust: Store-and-forward unverändert (IDs, Fortsetzen, idempotentes `done`); alte Puffer-Einträge laden weiter; Wächter gegen hängende Anfragen. ✔
- IV Host: keine Änderung an `host/`, Server oder Frontdoor (Limits reichen). Neues `.pdx` nötig. ✔
- V Testbar: Attrappen für HTTP, Dateien, Mikrofon und Uhr im Testordner. ✔
- VI Sparsam: weniger Anfragen und Handshakes, seltener Abruf während des Uploads. ✔
- VII/VIII: Spec mit Befund und Alternativen; arc42 6, 8, 11 macht der Koordinator. ✔

## Entscheidungen

1. **Net**: Modulvariable `cached = {conn, key, lastUsed}` mit `key = server|port|ssl`; `connection()` verwirft bei anderem Schlüssel oder > 20 s Leerlauf. Je Anfrage ein Token `req`; Callbacks einer älteren Anfrage laufen ins Leere. Nach Erfolg `lastUsed` setzen, kein `close()`; Status 0 oder Abbruch → `Net.drop()`. `Net.update()` als Wächter (60 s). `Net.drop()` auch in `repair()` (Systemmenü). Zähler `Net.opened` für Tests.
2. **Outbox**: `CHUNK = 32 KB`, Feld `size` im Eintrag, `chunkSize(item)` mit 8 KB als Vorgabe in `readChunk`, `progress` und Diagnose. Startzeit und Fehlversuche je Aufnahme nur im Speicher (`upload[id]`), weil `getCurrentTimeMilliseconds` nach einem Neustart neu zählt. `Outbox.hasRecording()` für die Inbox.
3. **Inbox**: `Inbox.lastPoll`; mit wartender Aufnahme und ohne erzwungenen Abruf höchstens alle 30 s. In `playdate.update` erst `Inbox.update`, dann `Outbox.update`.
4. **Recorder**: `Recorder.downsample(data, first, step, signed, emit, yield)` als testbare Funktion; schneller Weg für `step = 5` unsigned über `string.byte(data, i, i + 4)`. `Recorder.level()` mit `pcall` um `getLevel`; `startListening` nach `recordToSample`, `stopListening` in `finish`.
5. **Bedienung**: `bDownAt`/`bStarted` in `main.lua`, `buttonHold()` aus `update` (0,4 s); `BButtonDown` beendet eine laufende Aufnahme, `BButtonUp` schließt bei kurzem Druck das Fenster. `AButtonDown` entfällt, `AButtonUp` aktiviert. Kein `playdate.timer` mehr für die Aufnahme.
6. **Fenster**: `View.recRaster(rec)` baut das Raster aus `Tiles.glyph(name)` (neu in `tiles.lua`, liest `glyphs` aus `pocket.json`) und Schrift; `View.update(status, rec)` zeichnet es zuletzt und vergleicht einen Schlüssel aus Status, Sekunde und Balken-Achteln. Altformat: `View.drawRecording(rec)` nach `Renderer.draw`.
7. **Werkzeug**: `tools/fake_playdate.py` lädt in 32-KB-Chunks und mittelt wie der Playdate.
8. **Frontdoor**: unverändert (`client_max_body_size 64k` am öffentlichen Geräte-Eingang); ein Test hält die Grenze fest.
9. **Version**: `pdxinfo` 0.6.0, buildNumber 8; Test in `test_tiles.py`.
