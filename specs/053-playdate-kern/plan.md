# Implementation Plan: Gemeinsamer Kern der Playdate-App

**Branch**: `053-playdate-kern` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

## Summary

`playdate/c/` zieht nach `playdate/kern/c/` (mit `git mv`, die Geschichte bleibt), `main.c` wird `opusrec_pd.c`. Die generischen Lua-Module ziehen nach `playdate/kern/lua/`; neu sind `kern.lua` (Konfiguration mit Vorgaben) und in der App `kernsetup.lua`. Konstanten mit Bezug zu Pocket Concierge werden Konfiguration. Die App bindet den Kern über einen symbolischen Link `source/kern` ein. Workflow, Tests und Doku folgen den neuen Pfaden.

## Technical Context

Lua 5.4 (Playdate SDK 3.1.2), C mit `arm-none-eabi-gcc` und `C_API/buildsupport/common.mk`, Linux-Prüfstand mit gcc und espeak-ng, Tests mit lupa. `pdc` folgt symbolischen Links (lokal geprüft: `import "kern/a"` über einen Link landet in `main.pdz`, im `.pdx` bleibt ein leerer Ordner `kern/`, genau wie bei einer Kopie).

## Constitution Check

- I Generisch: keine Adressen, Schlüssel oder Namen; die zweite App wird nicht benannt. ✔
- II Dünner Client: unverändert, nur Struktur. ✔
- III Robust: Store-and-forward, Absturzmarke und Rückfälle unverändert. ✔
- IV Host: nichts am Server; kein neues `.pdx` nötig (gleiches Verhalten). ✔
- V Testbar: alle Lua-Tests, Linux-Prüfstand, neuer Test für eine zweite Konfiguration. ✔
- VI Sparsam: keine neuen Anfragen. ✔
- VII/VIII: arc42 5 und 8 macht der Koordinator. ✔

## Entscheidungen

1. **`Kern.setup(opts)`** übernimmt bekannte Schlüssel in `Kern.config` (unbekannte Schlüssel: Fehler, damit Tippfehler auffallen). `Kern.reset()` stellt die Vorgaben wieder her (Tests).
2. **Schlüssel**: `appName`, `netReason`, `micReason`, `userAgent`, `version` (Text oder Funktion; ohne: `pdxinfo` version+buildNumber), `settingsStore`, `outboxStore`, `opusStore`, `recPath`, `probePath`, `diagPath`, `interactionPath`, `pairPath`, `pairPollPath`, `pairArt`, `pairName`, `pairTitle`, `pairAddressHint`, `pairKeyboardHint`, `pairConfirmHint`, `drawScreen(spec)`, `onInteractionGone(cardId)`.
3. **Module** lesen `Kern.config` beim Aufruf; Vorwärmen nutzt `probePath .. "?n=0"`, Upload `recPath .. "/" .. id …`.
4. **C**: `opusrec_pd.c` mit `kern_opusrec_event`; `eventHandler` nur ohne `KERN_APP_EVENTHANDLER`. Makefile: `PRODUCT ?=`, `APP_SRC`, `HEAP_SIZE`/`STACK_SIZE` mit `?=`.
5. **Workflow**: Pfade `playdate/kern/c`, `cp -RL` im Overlay-Build, Prüfstand findet `server/opusdec.py` über `OPUSDEC_DIR` bzw. die Suche nach oben.
6. **Tests**: Ladehilfe `lua_file(name)` (erst `source/`, dann `kern/lua/`); Fixtures laden `kern` und `kernsetup` zuerst; Grep- und Kompilierprüfungen auch über `kern/lua/`. Neu `test_kern.py`.
7. **Submodul** (Spec-Entscheidung 6): `git rm -r playdate/kern`, `git submodule add https://github.com/merlinbecker/playdate-kern.git playdate/kern`, fest auf den Commit von `main` in playdate-kern, dessen `lua/` und C-Quellen gleich dem bisherigen Ordner sind. `pdx-build.yml` (Jobs „pdc build“ und „Opus unter Linux“; „Artefakt prüfen“ und „Release-Anhang“ arbeiten nur mit dem Artefakt) und `docs.yml` checken mit `submodules: true` aus; Pfade bleiben, weil das Submodul am alten Ort liegt. Doku: `playdate/README.md` und `CLAUDE.md` (Klonen, Anheben), arc42 7, Devlog.
