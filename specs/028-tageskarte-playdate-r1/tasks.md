# Tasks: Tageskarte auf Playdate und Rabbit R1

**Input**: `specs/028-tageskarte-playdate-r1/` (spec.md, plan.md)

## Teil A – Playdate

- [x] T001 [US1] `playdate/source/renderer.lua`: `checklist` mit Kästchen und Fokus, Aktionen (`Renderer.actionsFor`), Overlay „Aktionen“, Fußzeilenhinweis, `choices` nicht mehr im Inhalt
- [x] T002 [US1] `playdate/source/main.lua`: Fokus, Overlay, A/B, Kurbel mit Rastung 40°, Vormerkungen je Karte, Fokus bleibt bei neuer Fassung
- [x] T003 [US1] `playdate/source/outbox.lua`: `Outbox.addCheck` (`check`/`uncheck` mit `item`)
- [x] T004 [US1] `playdate/source/inbox.lua`: `Inbox.add` ersetzt gleiche `key` und Statuskarten des Jobs
- [x] T005 [P] Syntaxprüfung Lua 5.4 und Rauch-Test mit Attrappen (lokal, ohne SDK)
- [x] T008 App umbenannt in „Pocket Concierge“ (`pdxinfo`, `bundleID` `io.github.pocketconcierge.playdate`)
- [x] T009 Aufnahmen offline puffern: Fußzeile mit KB und „n warten“ (`Outbox.progress`, `Outbox.waiting`)
- [x] T006 [US3] Doku: `docs/anleitung-karten.md` (Playdate mit eigenem Schlüssel), `docs/karten-dsl.md` (Bedienung Playdate), `config.example.lua`, arc42 5, 12, 13, Devlog
- [ ] T007 Auf echter Hardware prüfen (Nutzer): Kurbel, Overlay, Abhaken, Systemschrift

## Teil B – Rabbit R1

Folgt mit PR B.
