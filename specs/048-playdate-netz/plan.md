# Implementation Plan: Playdate-Netz (Lesezeit, Netztest, Upload über TCP)

**Branch**: `048-playdate-netz` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

## Summary

`net.lua` setzt die Lesezeit auf 30 s, sammelt Antworten während des Empfangs, weckt das WLAN vor neuen Versuchen, hält die Verbindung nach dem Leeren des Puffers 60 s und wärmt sie während der Aufnahme vor. `outbox.lua` legt den Rest alter Einträge in einen Chunk zusammen, sendet die neueste Aufnahme zuerst, deckelt die Pause bei 20 s, misst je Anfrage und meldet Fehler an `/rec/diag`. Neu: `nettcp.lua` (HTTP/1.1 über die TCP-API mit echtem Fortschritt) und `netztest.lua` (Systemmenü). Server: `/rec/probe` hoch und herunter. Frontdoor: Keep-alive 90 s für `/rec`.

## Technical Context

Lua 5.4 (Playdate SDK 3.x). API gegen Inside Playdate geprüft (03.12.): `http:setReadTimeout(seconds)` (Vorgabe 1 s), `http:setRequestCallback`, `http:read` (höchstens 64 KB), `setRequestCompleteCallback` („all data has arrived or the request times out“), `tcp.new(server, port, [usessl], [reason])`, `tcp:open(cb(ok, err))`, `tcp:write` (true bzw. false, Fehler), `tcp:getSentBytesPending()`, `tcp:getBytesAvailable()`, `tcp:read` (höchstens 64 KB), `tcp:setConnectionClosedCallback`, `network.setEnabled(flag, cb)` (WLAN aus nach 30 s Leerlauf, Aufbau „upwards of 10 seconds“), Systemmenü höchstens drei eigene Einträge. Server Python/FastAPI, Frontdoor nginx-Generator.

## Constitution Check

- I Generisch: keine Adressen, Schlüssel oder Namen; Tests mit `example.invalid` und Platzhaltern. ✔
- II Dünner Client: neu sind nur Transport, Messung und ein festes Fenster aus der Tilemap; keine Logik der Karten. ✔
- III Robust: Store-and-forward unverändert (IDs, Fortsetzen, idempotentes `done`, Löschen erst nach 2xx); `plan` im Puffer überlebt Neustarts; Rückfall von TCP auf HTTP. ✔
- IV Host: Frontdoor-Location `/rec` bekommt `keepalive_timeout 90s`, wirksam mit `sudo pocket-update`; Server-Endpunkte ebenso. Neues `.pdx` 0.6.1 nötig. ✔
- V Testbar: Attrappen für HTTP, TCP, Systemmenü, Dateien und Uhr (lupa), Server- und Generator-Tests. ✔
- VI Sparsam: eine Verbindung für alle Aufnahmen, kein Abruf während des Uploads, Fehler-Diagnose höchstens je Minute. ✔
- VII/VIII: Befund, Messplan, Entscheidungsregel und Bewertung in der Spec; arc42 6, 8, 11 macht der Koordinator. ✔

## Entscheidungen

1. **Net**: `READ_TIMEOUT_S = 30`; `drain()` liest nur verfügbare Bytes (höchstens 64 Runden), auch aus `setRequestCallback`. `Net.wake()` ruft `setEnabled(true)` höchstens alle 5 s. `Net.stale(t)`: 20 s Leerlauf, nach `Net.hold()` bis 60 s; `Net.update()` schließt aktiv. `Net.keepWarm()`: `GET /rec/probe?n=0`, wenn der Platz frei ist und die Verbindung fehlt oder 20 s unbenutzt ist.
2. **Outbox**: `Outbox.next()` wählt die erste Interaktion, sonst die letzte Aufnahme der Liste (neueste). `span(item, n)` liest die Lage aus `plan` oder aus `size`; `replan(item, keep, piece)` baut `plan` neu (Rest alter Einträge mit 512 KB, nach 413 mit 32 KB). `mergeLegacy` nach dem Abgleich, nicht bei `small`, `beyond` oder nur einem Rest. Messung `upload[id]` (req, upBytes, upMs, connMs, weg, fails), `ended[id]` für `post_ms`. Fehler-Diagnose in `Outbox.diag`, gesendet erst bei `backoff == 2`. `Outbox.uploading()` für die Inbox. Nach dem letzten bestätigten `done` `Net.hold()`.
3. **NetTcp**: Zustände `open` → `send` → `wait`; Kopf aus `NetTcp.head`, Antwort aus `NetTcp.parse`; `NetTcp.update()` je Frame (schreiben, lesen, Zeiten); `NetTcp.progress()` aus geschriebenen minus ausstehenden Bytes. Teilt `Net.busy`. `info = {stage, conn_ms, send_ms}` im Callback.
4. **Netztest**: Schritte als Tabelle (WLAN, HTTP-Aufbau mit `Net.drop`, PUT 8/32/128, GET 64 KB, TCP 32/128); `Netztest.derive()` rechnet die Werte; zwei Diagnose-Zeilen; Fenster über `View.recRaster` mit `lines` (Höhe 4 + Zeilen). Während des Tests ruhen Inbox und Outbox.
5. **Main**: Menüeintrag „Netztest“; A schaltet im Ergebnis `Settings.setUploadTcp`, B schließt bzw. bricht ab; `NetTcp.update()` und `Netztest.update()` je Frame; Vorwärmen während Aufnahme und Herunterrechnen; Fenster „Senden“ mit TCP-Fortschritt.
6. **Server**: `PUT /rec/probe` liest den Strom bis 512 KB, `GET /rec/probe?n=` liefert Null-Bytes; beide vor `/rec/{rec_id}` registriert. `client_diag` mit Ziffern in Schlüsseln. `rec_diag` schreibt „Netz-Diagnose“ für `netztest`/`upload_fail`.
7. **Frontdoor**: `DEVICE_KEEPALIVE_S = 90` in der Location `^/rec(/|$)`; Test prüft, dass `/rec/probe` dort landet und der Wert über 60 s liegt.
8. **Version** 0.6.1, buildNumber 9; Test in `test_tiles.py`.
