# Implementation Plan: Tageskarte auf Playdate und Rabbit R1

**Branch**: `spec-028a-playdate` (Teil A) | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary (Teil A)

Der Playdate-Client (`playdate/source/`) übernimmt die Bedienung der Web-UI (Spec 012): `renderer.lua` zeichnet `checklist`, sammelt Fokusziele, berechnet die Aktionen wie `render.js` und zeichnet Overlay und Fußzeilenhinweis. `main.lua` führt Fokus, Overlay und Vormerkungen, die Kurbel rastet alle 40°. `outbox.lua` sendet `check`/`uncheck`, `inbox.lua` ersetzt Fassungen mit gleichem `key`. Server und Kartenverteiler bleiben unverändert.

## Constitution Check

- Dünner Client: Der Playdate zeigt die Rückfall-`elements` des Servers, keine eigene Tageslogik. ✔
- Testbar ohne echte Abhängigkeiten: Syntaxprüfung mit Lua 5.4 und Rauch-Test mit Attrappen; Hardware ausdrücklich offen. ✔
- Generisch: Schlüssel nur in `config.lua` (nicht eingecheckt), Beispiel mit Platzhalter. ✔
- arc42 im selben Commit: Kap. 5, 12, 13. ✔

## Entscheidungen

1. **Rückfall statt Layout im Lua-Renderer.** Das Layout „Heute“ braucht Meta-Tiles und Bitmapschrift aus `assets/`, die der Playdate-Client noch nicht lädt (offener Punkt seit Spec 010). Die Rückfall-`elements` zeigen dieselben Daten (3 + 3) und sind heute verfügbar. Verworfen: Layout jetzt nachbauen (ohne Hardware nicht prüfbar, zu groß für heute Abend).
2. **Rastung 40° mit eigenem Zähler** über `playdate.getCrankChange()` statt `playdate.getCrankTicks()` (CoreLibs/crank): Die Kurbel muss je nach Lage zwischen Rastung (Fokus) und stufenlosem Scrollen wechseln; ein eigener Zähler liest die Änderung genau einmal je Frame und setzt bei Richtungswechsel zurück. 40° (9 Schritte je Umdrehung) liegt in der gewünschten Spanne 30–45° und lässt zwei Einträge pro Vierteldrehung zu.
3. **A-Druck im Overlay nimmt nicht auf.** Sonst könnte ein langes Bestätigen eine Aufnahme starten.
4. **Fokus bleibt bei neuer Fassung.** Nach dem Abhaken kommt die Karte neu (gleicher `key`); ohne diese Regel spränge der Fokus auf den ersten Eintrag zurück und mehrere To-dos nacheinander abzuhaken wäre mühsam.

## Betroffene Dateien (Teil A)

`playdate/source/main.lua`, `renderer.lua`, `inbox.lua`, `outbox.lua`, `config.example.lua`, `docs/anleitung-karten.md`, `docs/karten-dsl.md`, arc42 5, 12, 13, Devlog.
