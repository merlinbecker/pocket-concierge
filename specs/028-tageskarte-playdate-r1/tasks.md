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

- [x] T010 Recherche Creations SDK (Ereignisse, Mikrofon, QR-Format) → `research.md`
- [x] T011 [US4] `server/web/render.js`: Profil `r1-240x282` (`W` je Profil, `r1Head`, Zeilenregel 7/5/4, schmales Overlay, „Zurück“, Hinweise); Tests in `server/web/test/render.test.js`
- [x] T012 [US4] `clients/r1/`: Creation (Karten per SSE, Aktionen, Abhaken, Rad/Taste/langer Druck, Tastatur, Touch, Diktat 16 kHz `s16le` mit IndexedDB); Tests `clients/r1/test/app.test.js`
- [x] T013 [US5] Schlüssel aus dem Fragment bzw. Eingabe, `creationStorage.secure`, 401 → Eingabe
- [x] T014 [US6] `server/main.py`: `/r1/`, `/r1/gfx/…`, `PDC_PUBLIC_DEVICES`, öffentlich nur `pkd_…`; `server/tests/test_r1.py`
- [x] T015 [US6] `host/lib/frontdoor.py`/`.sh`: `POCKET_FRONTDOOR_GERAETE_PUBLIC`, `limit_req`, `r1` reserviert; Generator-Tests, `nginx -t`
- [x] T016 [US5] Kartenverteiler: Art `r1` (Kern, `/karten/`)
- [x] T017 [US5] `tools/r1_qr.py` (JSON wie Creations SDK, `qrencode`), Test
- [x] T018 CI: `clients/**` im Workflow Server, node-Tests der Creation
- [x] T021 [US4] Diktat offline puffern: Hintergrund-Upload mit Backoff und `online`, Fußzeile KB und „n warten“, Server ignoriert Chunks abgeschlossener Aufnahmen (`already`); Tests
- [x] T019 Doku: `docs/anleitung-r1.md`, `docs/anleitung-karten.md`, `docs/karten-dsl.md`, `CLAUDE.md`, arc42 5–9, 11–14, Devlog
- [ ] T020 Auf echtem R1 prüfen (Nutzer): Mikrofon, Ereignisse, SSE, `creationStorage`, Darstellung
