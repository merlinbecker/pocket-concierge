# Implementation Plan: Diktat am R1 über die Sprachbrücke von rabbitOS

**Branch**: `046-r1-sprachbruecke` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

## Summary

Die R1-Creation nutzt für das Diktat die Sprachbrücke `CreationVoiceHandler` von rabbitOS statt `getUserMedia`: `start`/`stop` beim langen Druck, der erkannte Text aus `onPluginMessage` geht an `POST /task-text`. Ein kleines Fenster aus der Tilemap zeigt den Zustand. pocket-server liefert den Schalter `PDC_R1_STT` unter `/r1/config.json`. Ohne Brücke bleibt der bisherige Ton-Weg.

## Technical Context

JavaScript ohne Build (R1-Creation, `server/web/tiles.js`); Python 3.11, FastAPI (pocket-server). Tests: `node --test clients/r1/test/app.test.js server/web/test/*.test.js`, `pytest -q server/tests/test_r1.py`.

## Constitution Check

- I Generisch: keine Namen, Hosts oder Geräte; Testtexte fiktiv. ✔
- II Dünner Client: Erkennung im System des Geräts, Logik auf dem Server; die Creation reicht Text weiter wie eine Eingabe. Das Fenster ist lokal aus Glyphs der Tilemap gebaut (wie Leerlauf und Statusfeld), keine Systemschrift. ✔
- III Robust: Brücke fehlt → Rückfall; Wächter 12 s; kaputte Nachrichten ignoriert; doppeltes Ende ignoriert. Text wird nicht gepuffert (Annahme in der Spec). ✔
- IV Host: neue Variable `PDC_R1_STT` in server.env, Standard ohne Eintrag; keine Änderung an `host/`. `pocket-update` spielt Server und Creation ein. ✔
- V Testbar: Attrappe der Brücke im Test-Harness, kein Gerät nötig. ✔
- VI Sparsam: eine Abfrage von `config.json` je Anmeldung. ✔
- Spracherkennung beim Drittanbieter: Rabbit; abschaltbar mit `PDC_R1_STT=aus` (siehe Annahmen der Spec). ✔
- VII/VIII: arc42 6, 9, 11 und `specs/README.md` übernimmt die Koordination. ✔

## Entscheidungen

1. **`bridge()`** in `clients/r1/app.js` prüft `CreationVoiceHandler.postMessage`; `dictateStart`/`dictateEnd` verteilen langen Druck und Leertaste auf Schalter `aus`, Brücke (`voiceStart`/`voiceStop`) oder Rückfall (`startRecording`/`releaseRecording`).
2. **Zustand** `state.voice = {t0, t1, phase, started, timer, guard}`; `voiceEnd` räumt auf. `window.onPluginMessage = onPlugin`, Nachricht über `pluginMessage` normalisiert.
3. **Text** über `sendText` wie in der Web-UI (`withRetry`, 4 Versuche), danach `awaitAck(job)`.
4. **Fenster**: neue Funktion `Tiles.panel(profil, zeilen, breite)` in `server/web/tiles.js` (Rahmen `frame-*`, Zeilen mittig, erste fett). `drawTiles` zeigt es statt des obersten Fensters, solange `state.voice` läuft; im Altformat steht der Zustand in der Fußzeile.
5. **Schalter**: `R1_STT` in `server/main.py`, `r1_file` beantwortet `config.json` mit JSON (`Cache-Control: no-store`). Die Creation lädt ihn in `useKey`.
