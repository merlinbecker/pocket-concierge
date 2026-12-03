# Feature Specification: Tageskarte auf Playdate und Rabbit R1

> **Status:** umgesetzt, teils ersetzt durch Spec 042 · Stand 2026-12-01  
> Die Tageskarte auf Playdate und R1 gilt, Tests auf echter Hardware sind offen. Das Menü „Aktionen“ und die Systemschrift am Playdate entfallen mit dem Tile-Raster (Spec 042).

**Feature Branch**: `spec-028a-playdate` (Teil A), `spec-028b-r1` (Teil B)

**Created**: 2026-12-01

**Status**: Teil A und B gebaut (2026-12-01), beide nicht auf echter Hardware erprobt; Teil B mit Außenwirkung erst nach zwei Schaltern des Nutzers

**Input**: Wunsch des Nutzers (über den Concierge, 01.12. abends): „Die Tageskarte (layout `day`, Spec 013) auf dem Playdate und auf dem Rabbit R1, über den Kartenverteiler (Spec 023, Geräteschlüssel `pkd_…`). In zwei Schritten mit je eigenem PR, damit schrittweise eingespielt werden kann. Playdate: D-Pad und Kurbel schalten durch die Einträge, A = Aktionsmenü, B = zurück. R1: eigenes Kartenprofil, Scrollrad und Seitentaste, Diktat per langem Druck.“

## Überblick

Zwei Teile, zwei PRs:

- **Teil A – Playdate**: Der Lua-Client bekommt die Bedienung aus Spec 012 (Aktionen-Overlay statt Knöpfen im Inhalt, Abhaken über die Aktionen, B schließt), zeichnet `checklist` (bisher übersprungen, also fehlten die To-dos der Tageskarte ganz) und die Kurbel schaltet mit Rastung durch die Einträge wie ▲ ▼. Er nimmt neue Fassungen einer Karte (gleicher `key`) an deren Stelle. Gekoppelt wird er mit einem eigenen Geräteschlüssel `pkd_…` über den Kartenverteiler; das funktioniert serverseitig schon (Spec 023), es fehlt nur die Anleitung.
- **Teil B – Rabbit R1**: eigenes Kartenprofil `r1-240x282` im Referenz-Renderer (Tageskarte hochkant mit 7 Listenzeilen), R1-Creation als statische Webseite unter `/r1/` (`clients/r1/`), Geräteart `r1` im Kartenverteiler, Diktat über die bestehende Aufnahme-API, Zugang von außen nur mit Geräteschlüssel hinter zwei Schaltern (ADR 66). Recherche zum Creations SDK: [research.md](research.md).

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
11. **Diktat am R1 rastet ein** (Fix 03.12.): Jeder lange Druck zeigt sofort „● Diktat: Mikrofon öffnet ...“. Kommt `longPressEnd`, bevor das Mikrofon offen ist oder nach weniger als 1 s, wird das Diktat nicht verworfen, sondern rastet ein („· Klick beendet“) und läuft, bis ein Klick, Zurück oder ein weiterer langer Druck es beendet (höchstens 60 s). Anlass: Das R1-System öffnet das Mikrofon mit eigener Anzeige („Mikrofon bereit“) und schickt das Loslassen dabei offenbar früh; die Aufnahme wurde dann als „zu kurz“ bzw. „kaum Ton“ verworfen, ohne Upload. Ein Start, dessen Mikrofon nach 6 s nicht kam, blockiert den nächsten langen Druck nicht mehr; ein Fehler beim Zeichnen bricht keinen Tastendruck mehr ab. Die Diagnose in `meta.json` nennt zusätzlich `gum_ms` (Zeit bis zum offenen Mikrofon) und `latch`.
12. **Mikrofon-Hänger sichtbar und gemeldet** (Fix 03.12., zweiter Teil): Nach #43 blieb am R1 „Mikrofon öffnet ...“ stehen, ohne Meldung nach 5 s. Ursache nach Code-Lage: Der Wächter prüfte nur, ob `getUserMedia` zurückkam; danach wartete die App ohne Grenze auf `AudioContext.resume()`, das in der Web-Ansicht des R1 ohne Nutzergeste offenbar nie zurückkehrt. Jetzt wartet sie höchstens 500 ms auf `resume()` und nimmt dann trotzdem auf; der Wächter gilt bis die Aufnahme wirklich läuft (Stufen `gum`, `ctx`, `resume`, `graph`, `ready`) und meldet am Gerät „Mikrofon antwortet nicht“ bzw. „Mikrofon liefert keinen Ton“. Jeder gescheiterte Start schickt eine kleine Diagnose an `POST /rec/diag` (Stufe, Zeiten, Zustand des AudioContext, Fehlername; bereinigt wie `client_diag`, nur ins Journal von pocket-server, ohne Ton).


### Annahmen dieser Spec (Teil B)

1. **Creation = Webseite** in der WebView des R1, 240×282 px, Hardware-Ereignisse `sideClick`, `longPressStart`/`longPressEnd`, `scrollUp`/`scrollDown` (research.md, Abschnitt 2).
2. **Mikrofon über `getUserMedia`**: Das SDK nennt dafür „standard mobile web technologies“ und hat keine eigene Audio- oder Sprach-API (research.md, Abschnitt 3). PCM aus dem AudioContext, 16 kHz mono `s16le`, Upload wie die Web-UI über `PUT /rec/{id}/chunk/{n}` und `POST /rec/{id}/done`; Ablage in IndexedDB bis zum erfolgreichen Upload (store-and-forward). Die Antwort kommt als Karte.
   Abgelöst am R1 durch [Spec 046](../046-r1-sprachbruecke/spec.md) (03.12.): Das R1-System hält das Mikrofon beim langen Druck selbst, `getUserMedia` kehrt dort nie zurück. Mit der (undokumentierten) Sprachbrücke `CreationVoiceHandler` erkennt rabbitOS die Sprache, die Creation schickt nur den Text an `/task-text`; abschaltbar mit `PDC_R1_STT=aus`. `getUserMedia` bleibt nur der Rückfall ohne Brücke (Browser).
3. **Repo-Ort**: im Repo pocket-concierge unter `clients/r1/` (ADR 66). Die Creation nutzt `server/web/render.js`, die Assets aus `assets/` und die Geräte-API unverändert; sie muss mit ihnen zusammen versioniert und eingespielt werden. pocket-server liefert sie unter `/r1/` aus (`render.js` direkt aus `server/web/`, Tiles und Schrift unter `/r1/gfx/`).
4. **Zugang ohne GitHub-Login**: Der R1 ist nicht im Tailnet. Öffentlich erreichbar werden nur `/r1/` (statische Dateien ohne Daten) und die Geräte-API (`/inbox`, `/events`, `/interaction`, `/task-text`, `/rec/…`), nur mit Geräteschlüssel `pkd_…` in `X-Token`, nie mit dem gemeinsamen Token, nie Kopplung (`/geraet/…`) oder `/assets/`. Zwei Schalter, beide Standard aus: `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` (Frontdoor, `pocket-concierge.env`) und `PDC_PUBLIC_DEVICES=1` (pocket-server, `server.env`). Die Frontdoor bremst die öffentlichen Geräte-Pfade (20 Anfragen/s, Spitze 40, gesamt).
5. **Schlüssel auf dem Gerät**: aus dem URL-Fragment `#k=…` des QR-Codes oder einmal eingegeben; gespeichert in `creationStorage.secure` (sonst `localStorage`); nie im Query-String; sperrbar auf `/karten/` (wirkt binnen 5 s, die Creation zeigt dann wieder die Eingabe).
6. **Geräteart `r1`** im Kartenverteiler: Profil `r1-240x282`, interaktiv, Zustellweg `push-sse` (wie Web), Aktualisierung `live`; die Vorschau auf `/karten/` zeichnet im Profil des Geräts. Neue Typen sind wie immer aus; `eingang` ist bei interaktiven Geräten an.
7. **Bedienung**: Rad = ▲ ▼ (Fokus über die To-dos, im Overlay die Auswahl); ist kein weiterer Eintrag da, scrollt es den Rest der Karte und blättert am Rand zur vorigen (oben, älter) bzw. nächsten Karte (unten, neuer). Seitentaste kurz = A; „Zurück“ als letzter Eintrag im Overlay; Seitentaste lang = Diktat. Am Rechner: ↑ ↓, ← →, Enter, Escape, Leertaste halten. Touch: Eintrag antippen = Fokus und Aktionen.
8. **Profil `r1-240x282`**: Kopf wie 400×240 (Datumsblock, Schrägkante), rechts daneben Stempel, Phase, Thema; die Woche als eine Zeile darunter (Buchstabe und Tag, heute invertiert, Termine als Punkte); Schraffur; Listen mit zusammen 7 Zeilen, je bis zu 5, freie Zeilen zuerst an die obere bzw. an `day.focus` (4 Zeilen), wie die Regel aus Spec 026. Andere Karten generisch auf 240 px Breite. Fußzeile „Taste: Aktionen“ bzw. „Rad wählen · Taste ok“.
9. **QR-Code**: Inhalt wie der Generator des Creations SDK (JSON mit `title`, `url`, `description`, `iconUrl`, `themeColor`), erzeugt lokal mit `tools/r1_qr.py` und `qrencode`; persönliche URL und Schlüssel nur zur Laufzeit, nie im Repo.
10. **Diktat offline puffern** (Wunsch des Nutzers, 01.12.): Jede Aufnahme kommt zuerst in den Puffer (IndexedDB, ID je Aufnahme) und wird im Hintergrund gesendet; scheitert ein Versuch (kein Netz lässt sich in der WebView nicht sicher vorab prüfen), bleibt sie dort, Neuversuch mit Backoff 2 s bis 5 min und sofort beim Ereignis `online`. Die Fußzeile zeigt „sende 12/48 KB · 2 warten“. Doppelte Uploads erkennt der Server an der ID: `GET /rec/{id}` liefert `have` und `status`; ist die Aufnahme schon abgeschlossen, löscht die Creation sie aus dem Puffer; Chunks zu einer abgeschlossenen Aufnahme schreibt der Server nicht mehr (`already`), `done` ist idempotent.

### Offene Fragen an den Nutzer (Teil B)

- **Öffentliche Geräte-API einschalten?** Nötig für den R1. Empfehlung: ja, nach dem Koppeln; beide Schalter setzen, `sudo pocket-update`, danach `pocket-status`. Die Angriffsfläche ist ein 256-Bit-Schlüssel je Gerät, sperrbar, gebremst; das gemeinsame Token gilt von außen nie.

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

### User Story 4 – Tageskarte auf dem R1 (Priority: P1)

1. **Given** ein R1 mit gekoppelter Creation und Matrix „heute“ an, **Then** zeigt er die Tageskarte hochkant: Datum, Woche, Termine und To-dos, zusammen bis zu 7 Zeilen.
2. **When** das Rad dreht, **Then** wandert der Fokus durch die To-dos; Seitentaste, Seitentaste hakt ab (sofort vorgemerkt); „Zurück“ im Overlay schließt.
3. **When** die Seitentaste gehalten wird, **Then** nimmt die Creation auf; beim Loslassen lädt sie das Diktat hoch, die Antwort kommt als Karte.

### User Story 5 – Koppeln per QR-Code (Priority: P1)

1. **Given** ein Gerät „R1“ (Art `r1`) mit Schlüssel auf `/karten/`, **When** der Nutzer den mit `tools/r1_qr.py` erzeugten QR-Code mit dem R1 scannt, **Then** öffnet sich die Creation, übernimmt den Schlüssel und zeigt die Karten; die Adresse enthält danach keinen Schlüssel mehr.
2. **When** das Gerät auf `/karten/` gesperrt wird, **Then** zeigt die Creation binnen Sekunden wieder die Schlüsseleingabe.

### User Story 6 – Von außen nur mit Schlüssel (Priority: P1)

1. **Given** beide Schalter aus (Standard), **Then** antworten `/r1/` und die Geräte-API von außen mit 404 wie bisher.
2. **Given** beide Schalter an, **Then** liefert `/r1/` die Seite; `/inbox` ohne Schlüssel, mit dem gemeinsamen Token oder mit falschem Schlüssel gibt 401; `/geraet/…` und `/assets/…` bleiben 404.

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
- **FR-B01**: Kartenprofil `r1-240x282` im Referenz-Renderer mit Tageskarte hochkant (7 Zeilen, je bis zu 5, `day.focus`), generischen Karten auf 240 px, schmalem Overlay mit „Zurück“, eigenen Hinweisen.
- **FR-B02**: R1-Creation unter `/r1/` (`clients/r1/`): Karten per SSE (Rückfall Abfrage), Aktionen und Abhaken über `/interaction`, Diktat 16 kHz `s16le` über `/rec/…` mit Ablage in IndexedDB, Bedienung über die R1-Ereignisse und Tastatur.
- **FR-B03**: Geräteschlüssel nur in `X-Token`, aus dem Fragment oder der Eingabe, im Gerätespeicher; bei 401 wieder die Eingabe.
- **FR-B04**: pocket-server liefert `/r1/` und `/r1/gfx/…` ohne Anmeldung, mit eigener CSP; öffentlich nur mit `PDC_PUBLIC_DEVICES=1`, dort Geräte-API nur mit `pkd_…`.
- **FR-B05**: Frontdoor mit `POCKET_FRONTDOOR_GERAETE_PUBLIC=1`: öffentlich `/r1/` und Geräte-API an pocket-server, gebremst; Kopplung und Assets 404; `r1` als Seitenname reserviert.
- **FR-B06**: Kartenverteiler kennt die Art `r1` (Profil `r1-240x282`, interaktiv, `push-sse`).
- **FR-B07**: `tools/r1_qr.py` erzeugt den QR-Inhalt im Format des Creations SDK; Anleitung `docs/anleitung-r1.md`.
- **FR-B08**: Diktate offline puffern, Hintergrund-Upload mit Backoff, Fußzeile mit KB und wartenden Aufnahmen; Server ignoriert Chunks abgeschlossener Aufnahmen.

## Success Criteria

- Lua-Dateien sind syntaktisch gültiges Lua 5.4 (geprüft mit einem Lua-5.4-Interpreter).
- Rauch-Test mit Attrappen der Playdate-API: Fokus wandert mit ▼ und Kurbel (39° kein Schritt, 41° ein Schritt), A öffnet das Overlay, B schließt, A, A legt eine `uncheck`- bzw. `check`-Interaktion in die Outbox.
- Auf echter Hardware: offen (Verfassung, Prinzip V).
- Teil B: Renderer-Tests im Profil `r1-240x282` (alles innerhalb 240×282, Zeilenregel, Overlay mit „Zurück“), Tests der Creation mit Attrappen (Schlüssel nur in der Kopfzeile und aus dem Fragment entfernt, Abhaken mit zwei Klicks, Rad, Tastatur, 401), pytest für `/r1/`, beide Schalter und den QR-Inhalt, Generator-Tests der Frontdoor und `nginx -t` der erzeugten Konfiguration.

## Betroffene arc42-Kapitel

- **Kap. 5**: Playdate-Client (Input, Renderer, Inbox); Teil B: R1-Creation, Renderer (Profil), Zugangsschicht, Frontdoor, Kartenverteiler (Art `r1`).
- **Kap. 6**: Szenario Abhaken auf dem Playdate (wie Web, Verweis); Teil B: Ablauf „R1 koppeln, Karte, Diktat“.
- **Kap. 7**: Schalter `PDC_PUBLIC_DEVICES` und `POCKET_FRONTDOOR_GERAETE_PUBLIC`.
- **Kap. 8**: Kartenprofile (`r1-240x282`).
- **Kap. 9**: ADR 66 (Repo-Ort der Creation, Zugang ohne GitHub-Login nur mit Geräteschlüssel).
- **Kap. 11**: Risiken öffentliche Geräte-API, Schlüssel im QR-Code, Mikrofon in der WebView.
- **Kap. 12**: Meilenstein 3 (Playdate-Renderer mit Aktionen), R1.
- **Kap. 13**: Offener Punkt „Playdate-Client“: Aktionen-Overlay erledigt, Layout-Karten im Lua-Renderer bleibt; „Öffentliche Geräte-API?“ entschieden (ADR 66).
- **Kap. 14**: Glossar Creation, R1, öffentliche Geräte-API.
