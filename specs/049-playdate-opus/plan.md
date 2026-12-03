# Implementation Plan: Opus-Aufnahme im C-Teil der Playdate-App

**Branch**: `049-playdate-opus` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

## Summary

Ein C-Teil (`playdate/c/`) erweitert die Lua-Laufzeit um `opusrec`: Mikrofon-Callback in einen Ring, in `playdate.update` Tiefpass, 16 kHz und Opus (SILK) in eine PDOP-Datei. `recorder.lua` nutzt ihn als Standard (2 Minuten, Töne) und fällt nur bei Fehlern auf PCM zurück, immer mit `codec`/`grund` im `done`. `opus.lua` führt die Absturzmarke und schickt Berichte an `/rec/diag`. pocket-server dekodiert PDOP per ctypes mit `libopus0`. Die CI baut den C-Teil für das Gerät und prüft denselben Kern unter Linux an einer Sprachprobe.

## Technical Context

C99 (gnu11) für `arm-none-eabi-gcc` (Cortex-M7, hard float, `common.mk` des SDK 3.1.2) und für gcc unter Linux; libopus 1.5.2 (Festkomma, Pseudo-Stack); Lua 5.4 (SDK 3.x); Python 3.11 mit ctypes. API gegen „Inside Playdate with C“ 3.1.2 geprüft: `setMicCallback`, `requestMicAccess`, `lua->registerClass`, `file->open/write/close`, `network->tcp` (`requestAccess`, `newConnection`, `open`, `write`, `getSentBytesPending`, `read`), `system->getElapsedTime`. Tests: `pytest -q playdate/tests` (lupa, Attrappe für `opusrec`), `pytest -q server/tests/test_opus.py` (mit libopus0), CI-Job „Opus unter Linux“.

## Constitution Check

- I Generisch: keine Adressen, Schlüssel oder Namen; der Netztest bekommt Adresse und Schlüssel zur Laufzeit aus `Config`. ✔
- II Dünner Client: Neu am Gerät ist nur die Kodierung (Transport), keine Logik; Rendern unverändert über Tiles. ✔
- III Robust: Store-and-forward unverändert; Rückfall auf PCM bei jedem Fehler, Absturzmarke, Rettung halber Dateien, 415 hält die Aufnahme am Gerät. ✔
- IV Host: neue Abhängigkeit `libopus0` (im GO freigegeben) in `setup-host.sh`, wirksam mit `sudo pocket-update`. ✔
- V Testbar: Kern plattformunabhängig, Linux-Prüfstand in der CI; Lua mit Attrappe; Server-Rundreise mit ctypes. ✔
- VI Sparsam: ~8-mal kleinere Uploads als PCM bei 4-facher Länge. ✔
- VII/VIII: Spec mit Entscheidungen und Annahmen; arc42 und Devlog macht der Koordinator. ✔

## Entscheidungen

1. **Kern** `opusrec_core.c`: `orc_push` (Audio-Thread, Ring mit `__atomic`), `orc_pump` (FIR 47 Taps aus `fir_taps.h`, lineare Interpolation, Rahmen zu 320, `opus_encode`, Pakete in 4-KB-Puffer, Senke als Funktionszeiger), `orc_finish`, `orc_level`. Encoder-Fehler → PCM-Pakete (Bit 15). Pseudo-Stack über `OVERRIDE_OPUS_ALLOC_SCRATCH` (`opusrec_alloc.h`, per `-include` vor jede libopus-Datei) mit Höchststand-Messung.
2. **Gerät** `main.c`: `registerClass("opusrec", …, isstatic = 1)` in `kEventInitLua`; Ring einmal mit `pd->system->realloc`, bleibt; `kEventTerminate` schließt die Datei. C-Netztest als kleine Zustandsmaschine über `tcp`, ohne stdio (newlib-printf vermeiden).
3. **Build**: `playdate/c/Makefile` bindet `opus.mk` (Quellen aus den `.mk`-Listen des Tarballs, Optionen) und `common.mk` ein, Ziel `device-elf`, `-Os`, `-fstack-usage`. Linux: `playdate/c/test/Makefile` mit denselben Optionen.
4. **Lua** `opus.lua`: `Opus.load` (Marke → Bericht, Abschalten je `version+buildNumber`), `Opus.usable`, `Opus.mark/unmark`, `Opus.update` (Berichte senden, Netztest pumpen), `Opus.netTest`. `recorder.lua`: `startOpus` mit `micinput.requestAccess`, `updateOpus` (Töne, 2 Minuten, Fehler → `lauf`), `finishOpus`, `Recorder.maxSeconds`, `Recorder.isOpusFile` für `recover`; PCM-Weg bekommt `codec`/`grund`. `outbox.lua` (klein, wegen Zweig 048): `addRecording(…, extra)`, `format` im `done`, `codec`/`grund` in der Diagnose, Statuszeile „ohne Opus gesendet“. `main.lua`: `import "opus"`, `Opus.load` vor `recover`, `Opus.update`, Fenster „/ 120 s“ und „ohne Opus gesendet“, `gameWillTerminate`.
5. **Server**: `opusdec.py` (parse, decode mit Verlustverdeckung bei kaputtem Paket, PCM-Pakete linear verdoppelt, Grenze 15 Minuten; `encode` für Tests), `main.py`: `format: "opus"` im `done`, 415 ohne libopus, `raw_to_wav` → `opusdec.to_wav`, Fehler beim Lesen als Fehlerkarte; `/health` mit `opus`.
6. **CI**: `pdx-build.yml`: ARM-Toolchain, libopus gepinnt, `make device-elf`, `pdex.elf` in `source/`, Prüfung `pdex.bin` im pdx und im ZIP, Größen und Stack in der Zusammenfassung; Job `opus-linux` mit `ci-check.sh` (espeak-ng, vier Einstellungen, `quality.py`, `stats_report.py`). `server.yml`: `libopus0`.
7. **Version**: `pdxinfo` 0.7.0, buildNumber 10; Test in `test_tiles.py`.
