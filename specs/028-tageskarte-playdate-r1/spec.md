# Feature Specification: Tageskarte auf Playdate und Rabbit R1

**Feature Branch**: `spec-028a-playdate` (Teil A), `spec-028b-r1` (Teil B)

**Created**: 2026-12-01

**Status**: Teil A gebaut (2026-12-01), nicht auf echter Hardware erprobt; Teil B in Arbeit

**Input**: Wunsch des Nutzers (über den Concierge, 01.12. abends): „Die Tageskarte (layout `day`, Spec 013) auf dem Playdate und auf dem Rabbit R1, über den Kartenverteiler (Spec 023, Geräteschlüssel `pkd_…`). In zwei Schritten mit je eigenem PR, damit schrittweise eingespielt werden kann. Playdate: D-Pad und Kurbel schalten durch die Einträge, A = Aktionsmenü, B = zurück. R1: eigenes Kartenprofil, Scrollrad und Seitentaste, Diktat per langem Druck.“

## Überblick

Zwei Teile, zwei PRs:

- **Teil A – Playdate**: Der Lua-Client bekommt die Bedienung aus Spec 012 (Aktionen-Overlay statt Knöpfen im Inhalt, Abhaken über die Aktionen, B schließt), zeichnet `checklist` (bisher übersprungen, also fehlten die To-dos der Tageskarte ganz) und die Kurbel schaltet mit Rastung durch die Einträge wie ▲ ▼. Er nimmt neue Fassungen einer Karte (gleicher `key`) an deren Stelle. Gekoppelt wird er mit einem eigenen Geräteschlüssel `pkd_…` über den Kartenverteiler; das funktioniert serverseitig schon (Spec 023), es fehlt nur die Anleitung.
- **Teil B – Rabbit R1**: eigenes Kartenprofil `r1-240x282`, R1-Creation als statische Webseite, Zugang nur mit Geräteschlüssel. Details folgen in diesem Dokument mit PR B.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Tageskarte über den Kartenverteiler, Geräteschlüssel `pkd_…`, Matrix Kartentyp × Gerät.
- Playdate: D-Pad und Kurbel schalten den Fokus durch die Einträge, A = Aktionsmenü (Overlay „Aktionen“, Spec 012), B = zurück.
- Zwei Schritte mit je eigenem PR; Playdate zuerst und klein.
- Kein echtes Gerät verfügbar: keine Aussage „funktioniert auf Hardware“ (Verfassung, Prinzip V).

### Annahmen dieser Spec (Teil A)

1. **Tageskarte auf dem Playdate = Rückfall-`elements`.** Der Lua-Renderer kann `layout: "day"` nicht (Meta-Tiles, große Ziffern, Wochenleiste fehlen dort). Der Server liefert für jede Layout-Karte gewöhnliche `elements` mit (`server/cards.py`, `_fallback_elements`: Kopfzeile Wochentag/Datum/Phase, Termine als `list`, To-dos als `checklist`, „+n weitere“). Das reicht für heute. Das volle Layout im Lua-Renderer bleibt offener Punkt (arc42 Kapitel 13).
2. **Kurbel mit Rastung**: 40° je Schritt (9 Schritte je Umdrehung), ein Schritt wirkt wie ▲ bzw. ▼: ohne Overlay auf den Fokus der Checklistenpunkte, mit Overlay auf die Auswahl darin. Bei Richtungswechsel beginnt die Rastung neu. Hat die Karte keine fokussierbaren Einträge und ist kein Overlay offen, scrollt die Kurbel wie bisher stufenlos. Am ersten bzw. letzten Eintrag scrollt ein weiterer Schritt den Inhalt um 20 px (der Rest der Karte, z. B. „+n weitere“, wird sichtbar).
3. **A**: kurz = Aktionen öffnen bzw. im Overlay bestätigen; halten (ab 250 ms) = sprechen, wie bisher. Wird A bei offenem Overlay gedrückt, gibt es keine Aufnahme; Loslassen bestätigt. **B** schließt das Overlay. ◀ ▶ blättern nur bei geschlossenem Overlay.
4. **Abhaken** sendet `POST /interaction` mit `{id, card, action: "check"|"uncheck", item}` (gleiche API wie Web) und zeigt den Punkt sofort als vorgemerkt (Haken im offenen Kasten, Uhr rechts). Der Kartenverteiler liefert danach eine neue Fassung mit demselben `key`; der Client ersetzt die alte Karte und behält den Fokus.
5. **Neue Fassungen ersetzen** wie in der Web-UI: gleicher `key` ersetzt, ein Ergebnis ersetzt die Statuskarten seines Jobs.
6. **Zeichensatz**: Hinweise in der Fußzeile nur mit Zeichen aus Latin-1 (Systemschrift des Playdate), Kürzung mit „...“. Der Hinweis im offenen Overlay lautet „Kreuz/Kurbel wählen · A ok · B zurück“.
7. **Zugang**: Die Geräte-API ist weiterhin nur im Tailnet erreichbar (Spec 023, Annahme 4). Der Playdate braucht also wie bisher einen Weg ins Tailnet bzw. ins LAN des Servers; an diesem Weg ändert Teil A nichts.
8. **Kein Serverteil, kein eigener Eingangsweg**: Server und Kartenverteiler nehmen `pkd_…` am Playdate schon an (`server/main.py`, `require_token`, `karten_target`); Teil A ändert nur den Client und die Doku. Aufnahmen (`/rec/…/done`) und Interaktionen laufen wie bei der Web-UI über pocket-server und damit über `submit_input` und die Weiche `PDC_EINGANG_MODE` in die Eingangs-Queue (Spec 024); Interaktionen mit Geräteschlüssel über den Kartenverteiler, der sie an `/internal/karten/interaktion` und damit an denselben Weg zurückgibt.
9. **App-Name** (Nachtrag des Nutzers, 01.12.): Die Playdate-App heißt „Pocket Concierge“ statt „Claude Client“. `bundleID` `io.github.pocketconcierge.playdate`: umgekehrte Domain wie bisher (`io.github.…`), ohne Konto- oder Personennamen, mit Gerätesuffix, damit spätere Clients eigene IDs bekommen. Eine neue `bundleID` ist auf dem Gerät eine neue App: gespeicherte Karten und die Outbox der alten App werden nicht übernommen; die alte App danach löschen. Version 0.2.
10. **Aufnahmen offline puffern** (Wunsch des Nutzers, 01.12.): Die Outbox des Playdate war schon ein dauerhafter Puffer (datastore, Aufnahme-ID, nummerierte Chunks, Wiederaufnahme über `GET /rec/{id}`, Backoff 2–60 s). Neu: Die Fußzeile zeigt während der Übertragung die Bytes („sende 12/48 KB“) und die wartenden Aufnahmen („2 warten“), ohne Netz „offline, neuer Versuch … · 2 warten“. Gesendet wird weiter im Hintergrund, eine Anfrage je Frame, nie während der Aufnahme. Doppelte Uploads erkennt der Server an der ID (abgeschlossene Aufnahme: `GET /rec/{id}` meldet den Zustand, `done` doppelt wird ignoriert; Teil B schreibt zusätzlich keine Chunks mehr zu abgeschlossenen Aufnahmen).

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Tageskarte durchgehen und abhaken (Priority: P1)

1. **Given** die Tageskarte mit drei To-dos, **Then** zeigt der Playdate Kopfzeile, Termine und die To-dos als Checkliste, der erste To-do ist fokussiert, die Fußzeile zeigt „A Aktionen“.
2. **When** ▼ oder die Kurbel um gut 40° vorwärts, **Then** springt der Fokus auf den nächsten To-do; rückwärts zurück.
3. **When** A, A, **Then** wird `check` für den fokussierten To-do gesendet und der Punkt sofort als vorgemerkt gezeigt.
4. **When** die neue Fassung der Karte kommt, **Then** ersetzt sie die alte, der Fokus bleibt.

### User Story 2 – Aktionen statt Knöpfen (Priority: P1)

1. **Given** eine Karte mit `choices`, **Then** erscheinen keine Knöpfe im Inhalt; A öffnet das Overlay „Aktionen“, ▲ ▼ bzw. Kurbel wählen, A sendet, B schließt.

### User Story 3 – Playdate mit eigenem Geräteschlüssel (Priority: P1)

1. **Given** auf `/karten/` ist ein Gerät „Playdate“ mit Schlüssel angelegt und `token = "pkd_…"` in `config.lua`, **Then** holt der Playdate seine Karten vom Kartenverteiler (Matrix „heute“ an) und Interaktionen gehen über ihn.
2. **When** der Nutzer das Gerät auf `/karten/` sperrt, **Then** bekommt der Playdate binnen 5 s `401`.

### Edge Cases

- Karte ohne Checkliste und ohne `choices` (Statuskarte): A tut nichts, Kurbel scrollt.
- Overlay offen und die Karte verliert ihre Aktionen (neue Fassung): Overlay schließt.
- Kurbel während der Aufnahme: ignoriert.

## Requirements *(mandatory)*

- **FR-A01**: Der Lua-Renderer zeichnet `checklist` mit Kästchen (offen, erledigt, vorgemerkt), Fokus invertiert, erledigt durchgestrichen.
- **FR-A02**: `choices` erscheinen nicht im Inhalt, sondern im Overlay „Aktionen“; Reihenfolge wie `render.js` `actionsFor` (Abhaken des fokussierten Punkts, dann `choices`).
- **FR-A03**: ▲ ▼ und Kurbel (Rastung 40°) bewegen Fokus bzw. Auswahl; ohne Einträge scrollen sie.
- **FR-A04**: A kurz öffnet bzw. bestätigt, A halten spricht, B schließt; ◀ ▶ nur bei geschlossenem Overlay.
- **FR-A05**: Abhaken sendet `check`/`uncheck` mit `item`, idempotente Kennung, sofort vorgemerkt.
- **FR-A06**: Gleicher `key` ersetzt die alte Karte; Ergebnis ersetzt Statuskarten des Jobs.
- **FR-A07**: Anleitung zum Koppeln mit eigenem Schlüssel und zum Sperren des gemeinsamen Tokens.
- **FR-A08**: Aufnahmen bleiben ohne Netz im Puffer; Fußzeile mit gesendeten/gesamten KB und wartenden Aufnahmen.

## Success Criteria

- Lua-Dateien sind syntaktisch gültiges Lua 5.4 (geprüft mit einem Lua-5.4-Interpreter).
- Rauch-Test mit Attrappen der Playdate-API: Fokus wandert mit ▼ und Kurbel (39° kein Schritt, 41° ein Schritt), A öffnet das Overlay, B schließt, A, A legt eine `uncheck`- bzw. `check`-Interaktion in die Outbox.
- Auf echter Hardware: offen (Verfassung, Prinzip V).

## Betroffene arc42-Kapitel

- **Kap. 5**: Playdate-Client (Input, Renderer, Inbox).
- **Kap. 6**: Szenario Abhaken auf dem Playdate (wie Web, Verweis).
- **Kap. 12**: Meilenstein 3 (Playdate-Renderer mit Aktionen).
- **Kap. 13**: Offener Punkt „Playdate-Client“: Aktionen-Overlay erledigt, Layout-Karten im Lua-Renderer bleibt.
