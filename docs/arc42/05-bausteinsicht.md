# 5. Bausteinsicht

> Teil der [Architektur nach arc42](README.md).

## Ebene 1

Den Kontext (Nutzer, Geräte, Tailscale, GitHub, Anthropic, externe Dienste) zeigt [Kapitel 3](03-kontextabgrenzung.md).

## Ebene 2: Container (Stand 2026-11-30)

Das Bild zeigt, warum es viele kleine Dienste statt eines großen gibt: Jeder hält genau einen Zustand und eine Verantwortung (Anmeldung, Ablage, Verteilung, Geheimnisse, root), spricht mit den anderen nur über Unix-Sockets mit Prozess-Identität und lässt sich einzeln abschalten. Die Rollen (Claude Code) erreichen Geheimnisse nur über den Broker und Geräte nur über den Kartenverteiler.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(n, "Nutzer", "Browser, Geräte")
System_Boundary(s, "Server") {
  Container(fd, "Frontdoor", "nginx", "Prüfung vor jeder Seite")
  Container(ps, "pocket-server", "FastAPI", "Anmeldung, Geräte, STT")
  Container(br, "Rechte-Broker", "", "Freigaben, GitHub, Dienste")
  Container(eq, "Eingangs-Queue", "", "ablegen, Triage")
  Container(kv, "Kartenverteiler", "", "wer sieht was")
  ContainerDb(ob, "OpenBao", "", "Werte")
  Container(ro, "Rollen", "Claude Code", "Concierge u. a.")
  Container(tm, "Timer, Watcher", "systemd", "")
  Container(pv, "pocket-privd", "root, H1", "")
  Container(ar, "Architektur-Seite", "Timer", "")
  Container(fp, "frame-push", "Standard aus", "")
}
Rel_D(n, fd, "Tailscale")
Rel_D(fd, ps, "")
Rel_R(fd, br, "/broker/")
Rel_D(ps, eq, "ablegen")
Rel_D(ps, kv, "Karten")
Rel_D(eq, ro, "Batch")
Rel_U(ro, kv, "Karte")
Rel_R(ro, br, "nutzen")
Rel_U(tm, ro, "weckt")
Rel_D(br, ob, "")
Rel_D(br, pv, "")
Rel_U(fp, br, "")
Lay_R(ar, fp)
Lay_D(ro, tm)
Lay_D(tm, ar)
@enduml
```

Externe Partner (GitHub, Anthropic, Mistral, Rahmen-Dienst) stehen in Kapitel 3; Kennungen, Sockets und Ports in [Kapitel 7](07-verteilungssicht.md#gesamtbild-dienste-kennungen-sockets).

| Container | Unit (Code) | Verantwortung | Stand |
| --- | --- | --- | --- |
| Frontdoor | `pocket-frontdoor.service` (nginx, `host/lib/frontdoor.py`) | Ein Eingang für alle Webseiten; `auth_request` vor jeder Seite und jedem Asset; Zone aus Listener bzw. Kopfzeilen (Spec 011, 015, 018) | gebaut, an |
| pocket-server | `pocket-server.service` (`server/`) | Anmeldung (Tailnet-Identität, GitHub-OAuth), Prüfstelle `/auth/check`, Web-UI `/concierge/`, Geräte-API, Chunk-Ingest, Transkription, Weichen zu Eingangs-Queue und Kartenverteiler | gebaut, an |
| Eingangs-Queue | `pocket-eingang.service` (`eingang/`) | Ablegen und quittieren, Triage mit Haiku, Themen-Batches für den Concierge, Ausgang, Seite `/eingang/` (Spec 024) | gebaut, an; Geräte erst nach `pocket-eingang-mode queue` |
| Kartenverteiler | `pocket-karten.service` (`karten/`) | Karten von Rollen annehmen, je Gerät auswählen (Matrix, Vertraulichkeit), je Profil rendern, zustellen, Abgleich beim Abhaken, Präsenz, Seite `/karten/` (Spec 023) | gebaut, an, parallel zum Bestand |
| Rollen | `pocket-role@<rolle>.service` (Claude Code in tmux) | Concierge (annehmen, ordnen, verteilen) und Arbeitsrollen (Bauen, Wissen, Allgemein); reden nur über Inboxen | gebaut |
| Timer und Watcher | `pocket-watch`, `pocket-remind.timer`, `pocket-quota.timer`, Wartungs-Timer | Wecken unter Beachtung der Quota (Spec 003), Erinnerungen ohne Modell (Spec 009), Nachtwartung (Spec 001) | gebaut |
| Rechte-Broker | `pocket-broker.service` (`broker/`) | Geheimnisse nur benutzen, nie sehen: Anfragen, Freigaben, stellvertretende Requests, Dienst-Zugänge, Konten der Webseite, GitHub als Fähigkeit, privilegierte Aktionen, Protokoll mit Hash-Kette (Spec 005, 017, 018, 022) | gebaut, an; GitHub-Weg erst nach `pocket-github-mode broker` |
| OpenBao | `openbao.service` | Tresor für Werte, nur Unix-Socket, versiegelt nach jedem Start (ADR 37, 38) | gebaut, an |
| pocket-privd | `pocket-privd.socket` (`host/lib/pocket_privd.py`) | root-Helfer mit Katalog, baut und führt freigegebene Befehle aus (Spec 016) | gebaut, wirkt nur mit H1 (Standard aus) |
| pocket-frame-push | `pocket-frame-push.service` (`server/framepush.py`) | Tageskarte zu festen Zeiten (Start, stündlich, Abschluss in Phase abend, Spec 041) als PNG auf den Bilderrahmen, über den Broker (Spec 020) | gebaut, Standard aus; abgelöst durch den PicPak-Adapter nach `KARTEN_PICPAK=upload` |
| Architektur-Seite | `pocket-architektur.timer` (`host/lib/archsite/`) | Statische Seite `/architektur/` aus dem committeten Stand aller Bau-Repos (Spec 019) | gebaut, an |

**Begriffe der Vision und was heute gebaut ist** (die Vision in [`vision.md`](../vision.md) nennt die Bausteine nach ihrer Aufgabe):

| Vision | Heute |
| --- | --- |
| Device-Gateway (Ingest, Registry, Adapter) | Ingest und Geräte-API in pocket-server; Registry, Auswahl und Ausgabe-Adapter im Kartenverteiler (Spec 023 ersetzt Spec 004) |
| Eingangs-Queue | `pocket-eingang` (Spec 024, setzt Spec 002 um) |
| Intake-Agent | Transkription in pocket-server (`stt.py`), Einordnung durch die Triage in `pocket-eingang`; ohne Werkzeuge, erledigt nichts |
| Main-Agent | Concierge und Rollen als getrennte Claude-Code-Sitzungen (ADR 14, 15) |
| Rechte- und Tool-Broker | `pocket-broker` vor OpenBao; MCP-Server Dritter und Bestätigung je Aufruf über Karten sind noch nicht gebaut |
| Scheduler | systemd-Timer (Wartung, Erinnerungen, Quota, Architektur-Seite) |
| Lagebild-Subagent | noch nicht gebaut; Lagebild führt der Concierge in `lagebild.md` |

## Ebene 3: Rollen (Agent) intern

Das Bild zeigt, warum der Concierge nur verteilt: Fachliche Arbeit machen Subagenten mit eigenem Kontext, das Lagebild führt ihre Ergebnisse zu einer Ansicht zusammen, und externe Dienste gibt es nur über den Broker.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
ContainerDb(q, "Eingangs-Queue", "bzw. Inbox")
Container_Boundary(agent, "Rollen") {
  Component(m, "Concierge", "Claude Code", "Batch holen, zuordnen")
  Component(t, "To-dos", "Subagent", "mit Erinnerungen")
  Component(k, "Kalender", "Subagent", "und Mail")
  Component(c, "Code", "Subagent", "Projekte")
  Component(n, "Notizen", "Subagent", "und Wissen")
  Component(l, "Lagebild", "Subagent", "Cheat Sheet, nächste Schritte, Tagesthemen")
}
Container(v, "Karten", "an den Kartenverteiler")
Container(br, "Rechte-Broker", "", "einziger Weg zu Geheimnissen")
Rel_D(q, m, "Batch")
Rel_D(m, t, "")
Rel_D(m, k, "")
Rel_D(m, c, "")
Rel_D(m, n, "")
Rel_D(t, l, "")
Rel_D(k, l, "")
Rel_D(c, l, "")
Rel_D(n, l, "")
Rel_D(l, v, "")
Rel_D(n, br, "Tools (alle Subagenten)")
Lay_R(v, br)
@enduml
```

Welche Subagenten es gibt, ist Konfiguration im privaten Agent-Workspace, nicht Teil des Repos. Die vier oben sind die Vorlage für den persönlichen Einsatz; heute sind es eigene Rollen (Concierge, Bauen, Wissen, Allgemein, Kapitel 8), Subagenten nutzt jede Rolle nach Bedarf.

Stand POC: „To-dos und Erinnerungen“ ist der Concierge selbst mit `todos.md` in seinem Gedächtnis; neu ist nur der Wecker `pocket-remind` außerhalb des Modells (Spec 005, Spec 009).

## Ebene 3: Bausteine je Dienst

Die Abschnitte folgen dem Weg einer Eingabe: Geräte, pocket-server, Host-Werkzeuge, dann Broker, Kartenverteiler, Eingangs-Queue und Architektur-Seite. „Gebaut“ heißt: im Repo und auf dem Server nach `sudo pocket-update`; „standardmäßig aus“ heißt: wirkt erst nach einem Schalter des Nutzers ([Übersicht in Kapitel 7](07-verteilungssicht.md#schalter-und-standardwerte)).

### Playdate-Client (Lua, nicht auf echter Hardware erprobt)

App „Pocket Concierge“ (`playdate/source/pdxinfo`, `bundleID` `io.github.pocketconcierge.playdate`, seit Spec 028 A). Gebaut nur in der CI (`pdx-build.yml`, Spec 037); im Build stehen weder Serveradresse noch Schlüssel ([ADR 72](09-architekturentscheidungen.md#adr-72--playdate-app-aus-der-ci-kopplung-am-gerät)).

| Baustein | Aufgabe |
| --- | --- |
| Settings | Vorgaben im Code, Serveradresse und Geräteschlüssel im Datastore `settings`; Adresse `[http://]host[:port]` prüfen (Standard https); optionale `config.pdz` eines Entwicklers geht vor (`playdate.file.run` in eigener Umgebung, `pcall`) (Spec 037) |
| Pairing | Adresse per Bildschirmtastatur, Gerätecode-Kopplung (`/geraet/v1/kopplung`, Abholen im Intervall, neuer Code bei 410), Code groß als skalierte Systemschrift; Systemmenü „Neu koppeln“ und „Server ändern“ (Spec 037) |
| Net | Eine HTTP-Anfrage gleichzeitig; Netzwerk-Erlaubnis des Geräts (abgelehnt → Fehlertext statt Absturz), `X-Token` nur mit Schlüssel, `401` → „Schlüssel ungültig“ |
| Recorder | Mikrofon → Sample → WAV; Downsampling auf ca. 8,8 kHz / 8 Bit |
| Outbox | Offene Aufnahmen und Interaktionen als dauerhafter Puffer (datastore); Chunking, Retry mit Backoff 2–60 s ohne Netz, Fortschritt in der Fußzeile „sende 12/48 KB · 2 warten“ (Spec 028 A) |
| Inbox | Polling `/inbox?since=`, lokaler Karten-Cache für Offline-Ansicht; gleicher `key` ersetzt die alte Fassung (Spec 028 A) |
| Renderer | Interpretiert die Karten-DSL mit Systemschrift: `checklist` mit Kästchen und Fokus, `choices` nur im Overlay „Aktionen“ (Reihenfolge wie `render.js`), Layout-Karten über ihre Rückfall-`elements` (Spec 028 A) |
| Asset-Cache | Tilesets und Bitmaps nach Hash |
| Input | A halten = sprechen, A kurz = Aktionen öffnen bzw. im Overlay bestätigen, B = Overlay schließen, ▲ ▼ und Kurbel (Rastung 40°) = Fokus über die Checklistenpunkte bzw. Auswahl im Overlay, ohne Einträge scrollt die Kurbel, ◀ ▶ = blättern ([Karten-DSL 1.2](../karten-dsl.md#darstellung-und-bedienung-ab-12), Spec 028 A) |

### Web-UI (Spec 007)

| Baustein | Aufgabe |
| --- | --- |
| Renderer (`server/web/render.js`) | Referenz-Renderer der Karten-DSL: Canvas 400×240, echtes 1 Bit, Checkliste mit „vorgemerkt“. Seit Spec 012 ohne Auswahlknöpfe im Inhalt: berechnet die Aktionen einer Karte (Abhaken des fokussierten Eintrags, dann `choices`), zeigt „A Aktionen“ in der Fußzeile und zeichnet das Overlay „Aktionen“ samt Trefferflächen; `fitScale` wählt die Skalierung (ganzzahlig, wenn höchstens 15 % kleiner). Lädt beim Start Tileset `std` und Bitmapschrift `pocket-8x16` (normal, fett) von `gfx/…` (relativ zu `/concierge/`), zeichnet Icons, Kästchen und allen Text aus diesen Bitmaps (Spec 010). Layout-Karten (Spec 013) zeichnet er im festen Layout „Heute“ bzw. „Abend“ statt Kopf und Elementen; To-dos sind darin Fokusziele wie Checklisten-Einträge. Seit Spec 014 mit Kartenprofilen: `playdate-400x240` (Standard) und `picpak-400x300` (E-Ink-Bilderrahmen: reine Darstellung ohne Aktionen, Fokus und Overlay; Layout-Karten 3 + 3 und bis zu 2 Zeilen „Gerade dran“, Spec 032); `Render.size(profil)`, `draw(…, profil)`. Seit Spec 028 B auch `r1-240x282` (Rabbit R1, hochkant: Breite je Profil, schmaler Kopf mit Woche als Zeile, 3 + 3 Einträge und 1 Zeile „Gerade dran“, schmales Overlay mit „Zurück“, eigene Hinweise) |
| Steuerleiste (`server/web/app.js`) | Mit `?profile=picpak` Vorschau im Profil `picpak-400x300` (Framebuffer 400×300, ohne Aktionen; Spec 014). Karte auf der größten freien Fläche im Seitenverhältnis des Profils, Bedienleiste (hoch: unten, quer: schmal daneben), Menü mit letzten Karten, Status und Abmelden (Spec 012); Aufnahme (MediaRecorder → 16 kHz PCM → Chunk-Upload), Texteingabe, Tasten wie am Playdate (A Aktionen, B zurück); Endpunkte unter `/concierge/api/…` (relativ) mit Sitzungs-Cookie und CSRF-Kopfzeile, Abmelden, Entwurf bei abgelaufener Sitzung sichern |
| Anmeldeseite (`server/web/login.html`, `login.js`) | Gemeinsame Anmeldung der Frontdoor unter `/login`: öffentlich nur „Mit GitHub anmelden“ (`/auth/methods`), danach zurück zu `?next=` (nur eigene Pfade); ohne gültige GitHub-Werte Hinweis „nicht eingerichtet“; im Tailnet nicht nötig (Spec 008, 011, 015 mit Nachtrag) |
| Startseite (`/`, `server/web/home.js`) | Liste der Seiten der Zone (Web-UI und Seiten aus `sites.json`), nur die für das Konto erlaubten (Spec 017), Abmelden für alle Seiten (Spec 011) |
| Push-Empfang | `GET /concierge/api/events` per `fetch`-Stream, Fortsetzen über den since-Cursor, Rückfall auf Abfrage von `/concierge/api/inbox` |

### R1-Creation (Spec 028 B, nicht auf echter Hardware erprobt)

Statische Webseite für die WebView des Rabbit R1 (`clients/r1/`, ohne Build und Bibliotheken), ausgeliefert von pocket-server unter `/r1/` (ohne Anmeldung: nur Code, keine Daten; `render.js` aus `server/web/`, Tiles und Schrift unter `/r1/gfx/`, eigene CSP mit `connect-src 'self'`).

| Baustein | Aufgabe |
| --- | --- |
| Anzeige (`clients/r1/app.js`) | Zeichnet mit dem Referenz-Renderer im Profil `r1-240x282` direkt ins Canvas (am Rechner ganzzahlig vergrößert); Karten wie die Web-UI einsortieren (gleicher `key` ersetzt, Fokus bleibt) |
| Schlüssel | Geräteschlüssel `pkd_…` aus dem URL-Fragment `#k=` (QR-Code) oder einmal eingegeben, in `creationStorage.secure` (sonst `localStorage`); nur als `X-Token`; bei 401 wieder die Eingabe |
| Eingaben | Ereignisse des R1: `scrollUp`/`scrollDown` (Fokus, Auswahl, am Rand blättern), `sideClick` (Aktionen, entprellt), `longPressStart`/`longPressEnd` (Diktat); Tastatur und Touch als Ersatz; Interaktionen über `/interaction` wie Web und Playdate |
| Diktat | `getUserMedia`, PCM aus dem AudioContext → 16 kHz `s16le`, zuerst in den Puffer (IndexedDB), Chunk-Upload über `/rec/…` im Hintergrund (fortsetzbar, Backoff 2 s bis 5 min, sofort bei `online`), Fußzeile „sende x/y KB · n warten“ |
| Push-Empfang | `GET /events` per `fetch`-Stream mit `X-Token`, Rückfall auf Abfrage von `/inbox` |

### Grafik-Assets und Werkzeuge (Spec 010)

| Baustein | Aufgabe |
| --- | --- |
| `assets/tilemap/` | Tileset `std` als Playdate-Bildtabelle `std-table-16-16.png` (Quelle der Wahrheit, 8×12 Zellen) und `std.json` (Zellen, Namen, Meta-Tiles); ab Zelle 14 Tiles der Tageskarte (Spec 013) |
| `assets/fonts/` | Bitmapschrift `pocket-8x16` und `pocket-8x16-bold` als `.fnt` + `…-table-8-16.png`, Lizenz (OFL) und Herkunft |
| `tools/tilemap/` | `psf2fnt.py` (PSF-Konsolenschrift → Playdate-Schrift), `build_std.py` (einmalig: alte Bitmaps → PNG), `day_tiles.py` (Tiles der Tageskarte eintragen, Spec 013), `preview.py` (Übersicht mit Raster und Nummern), `check.py` (Prüfung nach dem Zeichnen, auch in der CI), `pngio.py` (PNG und `.fnt` ohne Abhängigkeiten) |

### Server

| Baustein | Aufgabe |
| --- | --- |
| Eingänge (`serve.py`) | Zwei Sockets an 127.0.0.1: privat (8000, hinter `tailscale serve`) und, wenn Funnel an ist, öffentlich (8001, hinter `tailscale funnel`) |
| Zugang | ASGI-Middleware (`entrance_of`): Eingang am Socket-Port (öffentlich, auch bei `Tailscale-Funnel-Request` oder `X-PDC-Zone: public`), Tailnet (`Tailscale-User-Login` gegen `PDC_ALLOWED_LOGINS`, fail-closed) oder lokal; Zonen Web-UI, Geräte-API, Intern; öffentlich nur Web-UI, sonst 404, Identitäts-Kopfzeilen entfernt; Sicherheits-Kopfzeilen der Web-UI. Mit `PDC_PUBLIC_DEVICES=1` (Spec 028 B, ADR 66) öffentlich zusätzlich `/r1/` und die Geräte-API (ohne `/geraet/`, `/assets/`), dort nur mit Geräteschlüssel `pkd_…` |
| Sitzungen (`webauth.py`) | Kein Web-Passwort mehr (Nachtrag Spec 015; `PDC_WEB_PASSWORD_HASH` wird ignoriert, alte Passwort-Sitzungen gelöscht). Tailnet: Tailscale-Identität aus `PDC_ALLOWED_LOGINS` ohne Web-Sitzung, CSRF-Token per HMAC an die Identität gebunden (Schlüssel in SQLite). Öffentlich bzw. lokal: Sitzungen in SQLite (nur SHA-256 des Geheimnisses, je Eingang), CSRF-Token aus der Sitzung, GitHub-Sitzungen je Konto gebunden (`SHA-256("github:<id>")`, beim Neu-Einlesen der Kontenliste werden Sitzungen entfernter Konten gelöscht), Bremse je Quelle und gesamt, Widerruf über `PDC_WEB_SESSIONS_NOT_BEFORE`; Einmalwerte für den Notzugang. Der Step-up für den Broker über pocket-server ist entfernt (ADR 47, Tabelle `web_stepup` wird gelöscht); einen eigenen Step-up des Brokers gibt es seit Spec 034 auch nicht mehr (ADR 70) |
| Anmeldung über GitHub (`ghauth.py`, Teil von `webauth.py`/`main.py`) | OAuth App, Scope `read:user`, `state` und PKCE (`S256`) serverseitig an ein Cookie `__Host-pdc-oauth` gebunden (10 min, einmal, an die Zone), Vergleich der numerischen Konto-ID, `two_factor_authentication` muss `true` sein (fehlt es: immer abgelehnt), Token sofort widerrufen; einziger Weg öffentlich (Modi gibt es nicht mehr, `PDC_WEB_LOGIN_MODE` wird ignoriert); Zugangsdaten über die austauschbare Schnittstelle `CredentialSource` aus der Credential-Datei des Brokers, daneben Kontenliste `github-accounts` (Spec 017: `AccountsFile`, Neu-Einlesen bei Änderung, kaputt oder zu offen lesbar = GitHub-Anmeldung aus, ohne Datei Rückfall auf `PDC_GITHUB_ALLOWED_ID`); Sitzung 7 Tage, an die Konto-ID gebunden; `/auth/methods`, `/auth/github/start`, `/auth/github/callback`; Probe-Anmeldung dauerhaft vermerkt (`/health` `web.github.probed`) |
| Web-UI-Endpunkte | `POST /auth/login` (410, entfallen), `POST /auth/logout`, `GET /auth/session` und dieselben Handler wie die Geräte-API unter `/concierge/api/…` mit Sitzung statt Geräte-Token; Web-UI unter `/concierge/`; alte Pfade (`/web/…`, `/index.html`) leiten mit 308 weiter (Spec 011) |
| Prüfstelle (`GET /auth/check`) | Für die Frontdoor (`auth_request`): Tailnet 204 mit erlaubter Identität (ohne Sitzung), öffentlich 204 mit GitHub-Sitzung, 401 ohne, 403 bei fremdem Login im Tailnet, bei verändernder Anfrage fremder Herkunft (`X-Original-Method`) oder wenn die Seite für das Konto nicht freigegeben ist (Spec 017: Name aus `X-PDC-Site` und aus `X-Original-URI`, beide müssen erlaubt sein; `broker` nur Eigentümer; Spec 018: `X-PDC-Site-Zone: owner-only` nur Eigentümer) |
| Startseite (`GET /`) | Spec 018: alle Seiten aus `sites.json`, die das Konto öffnen darf, mit Etikett „auch von außen (GitHub-Login)“, „auch von außen (nur Eigentümer)“ bzw. „nur im Tailnet“; von außen `tailnet-only` grau ohne Link |
| Ingest-API | `PUT /rec/{id}/chunk/{n}`, `GET /rec/{id}`, `POST /rec/{id}/done` (Formate `u8` vom Playdate, `s16le` vom Browser und R1); idempotent je Aufnahme-ID: Chunks überschreiben sich, `done` doppelt wird ignoriert, Chunks zu einer abgeschlossenen Aufnahme werden nicht mehr geschrieben (`already`, Spec 028) |
| Transkription (`stt.py`) | Provider wählbar: `none`, faster-whisper/whisper.cpp lokal oder `voxtral` (Mistral-API), Sprache `de`. Mit `PDC_VOXTRAL_ZUGANG` geht `voxtral` über den Rechte-Broker (Spec 029): Multipart-Body selbst gebaut, `pocket-secret http` als `dienst:pocket-server`, Key nur im Broker; einmal Anfrage und Hinweis bei fehlender Freigabe bzw. versiegeltem Tresor (`stt-broker.json`), Weg in `/health` als `stt_route` (Ablauf 14) |
| Auftragsschlange | SQLite-Tabelle `jobs` in `pdc.db` (`queued`, `running`, `waiting` beim Concierge, `done`, `error`); nicht die Eingangs-Queue, sondern der heutige Weg zum Concierge (`PDC_EINGANG_MODE=inbox`) |
| Agent-Worker | Ein Thread, arbeitet Jobs nacheinander ab. Modus `concierge`: Auftrag per `pocket-inbox` an den laufenden Concierge (Standard auf dem Host); `echo` für Tests; `claude` mit eigener Session |
| Card-Service (`cards.py`) | Adapter „Kartenprofil 400×240“: validiert und repariert Karten, Fallback auf Textkarte, protokolliert Reparaturen. Seit Spec 013 auch Layout-Karten (`layout: "day"`; `"day-summary"` seit Spec 041 nur noch als `day` in Phase `abend` angenommen, Abschluss-Ansicht mit `done`/`postponed` über `is_closing`): kürzt die Tagesdaten (seit Spec 014 je bis zu 6 Einträge, Rest in `more`), rechnet den Kalender (`day.cal`) und erzeugt Rückfall-`elements` für Clients ohne Layout (je 3 Einträge, Rest in „+n weitere“). Die Prüfung gilt für alle Kartenprofile |
| Server-Renderer (`picpak.py`, Spec 014, 021) | Zeichnet eine geprüfte Karte im Profil `picpak-400x300` als Paletten-PNG 400×300 mit vier Farben (Schwarz, Weiß, Rot, Gelb), eigenes Layout mit 16 px Rand, Themes `rot` und `gelb` (Standard `PDC_PICPAK_THEME`); Gegenstück zu `drawPicpak` in `render.js`, Tileset und Schrift aus `assets/`, Pillow nur zum Laden und Schreiben. CLI `picpak.py --card <datei\|-> [--theme …] -o out.png`, `--update-fixtures` schreibt die Referenzbilder je Theme |
| Bild-Endpunkt | `GET /internal/render/picpak?key=<Schlüssel>&theme=<rot\|gelb>` (auch `picpak-400x300`): neueste Karte zum Schlüssel als PNG, ohne `key` `heute-<Datum>`, ohne `theme` der Standard; nur localhost, Card-Token; 503, wenn Pillow fehlt (Spec 014) |
| Karten-Endpunkt | `POST /internal/cards`: nimmt Karten von `pocket-card` an (nur localhost, eigenes Token) |
| Push | `GET /events` (Server-Sent Events, Cursor = `seq`), `GET /inbox?since=` für Geräte ohne Push |
| Asset-Service | `GET /assets/{hash}` |
| Grafik-Assets (Spec 010) | `GET /concierge/gfx/{tilemap\|fonts}/{datei}`: Tiles und Schriften aus `PDC_ASSETS_DIR` (Standard `assets/` im Repo), nur mit Sitzung, festes Namensmuster, `ETag` mit `Cache-Control: private, no-cache` |
| Interaction-API | `POST /interaction` mit `action` (`choose`, `check`, `uncheck`) und `item` → neuer Job mit Kartenkontext |
| Erinnerungs-Antworten (Spec 009) | Werte `remind:<id>:<n>:<done\|1h\|tomorrow>` führt der Server sofort ohne Modell aus (`pocket-remind answer`), ersetzt die Karte über den Schlüssel `remind-<id>` durch eine Bestätigung und gibt die Interaktion ohne Antwortpflicht an den Concierge; Karten des Concierge mit diesem Schlüssel quittieren die Erinnerung (`pocket-remind ack`) |

### Host

| Baustein | Aufgabe |
| --- | --- |
| `pocket-server.service` | Startet den Server (`serve.py`) als Pocket-Benutzer an 127.0.0.1 |
| Frontdoor (`pocket-frontdoor.service`, Spec 011) | Eigene nginx-Instanz als Pocket-Benutzer (nur lesend, `ProtectSystem=strict`), zwei Eingänge an 127.0.0.1: Tailnet 8080 → pocket-server 8000, öffentlich 8081 → 8001. Vor jeder Seite `auth_request` an `/auth/check`, mit Seitenname `$pdc_site` je `location` als `X-PDC-Site` (Spec 017); statische Seiten direkt aus dem Build-Ordner, lokale Dienste per Proxy (SSE, WebSocket); `/internal/*`, `/health` nie, Geräte-API nur im Tailnet; mit `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` öffentlich `/r1/` und die Geräte-API an pocket-server, gebremst mit `limit_req` (Spec 028 B) |
| `host/lib/frontdoor.py`, `frontdoor.sh` | Generator: prüft `sites.d/*.conf` streng (Namen, Wurzel, Dotordner, Symlinks, Ports) und erzeugt `frontdoor/nginx.conf` und `sites.json`; Anwenden mit `nginx -t`, atomar, Reload, sonst alte Konfiguration behalten |
| `pocket-site` | Seiten anmelden (`add --static` bzw. `--upstream`), `list`, `remove`, `check`; nur root |
| `pocket-web-password` | Abgekündigt: nur noch `--status` und `--logout-all`, leitet an `pocket-web-login` weiter |
| `host/lib/funnel.sh` | Prüfungen und Einrichtung des öffentlichen Eingangs für `setup-host.sh` und `pocket-status` |
| `pocket-card` | Concierge schickt Karten zu einer Job-ID an den Server |
| `pocket-remind` | Erinnerungen anlegen, auflisten, verschieben, löschen, quittieren (Concierge, ohne sudo); `tick` stellt fällige zu: dringender Auftrag an den Concierge, Rückfallkarte per `pocket-card` bei Quota-Pause oder nach der Frist; Zustand als JSON-Dateien im Zustandsordner (Spec 009) |
| `pocket-remind.timer` | Scheduler für Erinnerungen, Takt eine Minute |
| `pocket-frame-push.service` | Bilderrahmen-Upload (Spec 020, Standard aus), siehe unten |
| `pocket-watch` | Watcher: weckt Rollen bei Aufträgen per tmux (einzige Stelle, die in Sitzungen tippt); fragt `pocket-quota` nach Pause, Stufe und Weck-Reihenfolge; nach dem Reset nacheinander mit Abbruch bei neuem Limit, Anstoß für unterbrochene Rollen; quittiert Geräte-Aufträge während der Pause (Spec 003) |
| `pocket-quota` (`host/lib/quota.py`) | Quota-Zustand und Auswertung (Spec 003): liest Verläufe inkrementell (Limit-Einträge, Token je Antwort), Terminaltext vom Watcher und die Statuszeile (`pocket-quota statusline`); Pause, unterbrochene Rollen, Stufen, Warnungen, Budget der Nachtwartung; `status`, `stats`, `card`, `pause`, `resume` für den Concierge ohne sudo; Zustand unter `~/.local/state/pocket-concierge/quota/` |
| `pocket-quota.timer` | Quota-Takt alle 5 Minuten: Limits nachlesen, Warnstufen, Budget der Nachtwartung, feste Quota-Karte (nur bei Änderung) |
| `tailscale serve` | Einziger Weg ins Tailnet (443 → Frontdoor 8080, im Rückfall direkt 8000), löscht und setzt die Identitäts-Kopfzeilen. Ziel für H1: Unix-Socket der Frontdoor statt TCP (ADR 48, **nicht gebaut**) |
| `tailscale funnel` | Nur auf Wunsch: öffentlicher Eingang (8443 → Frontdoor 8081, im Rückfall 8001), nur öffentliche Seiten mit GitHub-Anmeldung, ohne Identität; ohne gültige GitHub-Werte hält pocket-server ihn zu |

### Rechte-Broker und OpenBao (Spec 005, MVP gebaut)

Quellen: [Spec 005](../../specs/005-rechte-broker/spec.md), [plan.md](../../specs/005-rechte-broker/plan.md), Verträge unter [contracts/](../../specs/005-rechte-broker/contracts/). Anleitung: [anleitung-broker.md](../anleitung-broker.md).

| Baustein | Aufgabe |
| --- | --- |
| `pocket-broker` (Dienst `broker/pocket_broker/`, Kennung `pocket-broker`) | `core`: Regeln (Anfragen ≤ 10 offen, 7 Tage; Freigaben je Identität, Geheimnis, Dauer; Entziehen; „Alles sperren“; Rate-Limit; Siegel-Episoden). `store`: SQLite ohne Werte, verkettetes Protokoll. `vault`: OpenBao über Unix-Socket (Init, Entsperren, AppRole, KV v2). `proxy`: Ziel-Bindung, Header-Schablone, keine Weiterleitungen, Grenzen, Bereinigung (Wert, Kodierungen, Token-Präfix). `peer`: `SO_PEERCRED` + cgroup. `web`: Seite `/broker/`; mit `X-PDC-Zone: tailnet` und Login aus `PKB_ALLOWED_LOGINS` volle Rechte ohne Step-up, Akteur `tailnet:<login>` (ADR 47); mit `X-PDC-Zone: public` (Spec 018, 034) ebenfalls alles ohne Step-up, mit H1 nur Lesen, Akteur `github:<login>` des Eigentümers aus der eigenen Kontenliste; eigene Sitzung `__Host-pkb` für CSRF. `roleapi`: Rollen-Socket. `priv`: privilegierte Aktionen (H1). Konten der Webseite: `webaccounts` (Spec 017) |
| Seite `/broker/` (`broker/pocket_broker/static/`, ohne Bibliotheken) | Einrichtung (OpenBao initialisieren, Schlüssel einmal zeigen und zur Kontrolle einfügen), Entsperren, Geheimnisse (nur schreibend; HTTP-Zugang, Dienst-Zugang mit Vorlage GitHub-Anmeldung), Anfragen, Freigaben, privilegierte Anfragen (H1), Sperre, Protokoll mit Prüfung der Kette; „Webseite: GitHub-Konten“ (Spec 017). Im Tailnet und von außen (Eigentümer) alles ohne zusätzliche Bestätigung (Spec 034); Statuszeile zeigt Zone und Akteur |
| OpenBao (Kennung `openbao`) | Tresor für Werte (KV v2 `pocket/`), nur `/run/openbao/openbao.sock`, `pebbledb`, `disable_clustering`, keine UI, Shamir 1 von 1, Audit-Gerät `file`; Broker per AppRole mit Policy nur auf `pocket/` |
| `pocket-secret` (`host/bin`, `host/lib/pocket_secret.py`) | Rollen und Dienste: `request`, `list`, `status`, `http` (`--data-file`, `--header`, `-o`, `--wait`); Exit-Codes 0, 1, 2, 69, 75, 77 |
| `pocket-broker` (`host/bin`) | `status`, root: `lock`, `seal`, `reset-vault --yes`, `spool`; `setup-code` und `passkey-reset` entfallen (Meldung, Exit-Code 2) |
| Spool (`pocket-broker-spool.path` → `pocket-broker spool`, root) | Hinweise an den Concierge per `pocket-inbox`; AppRole und (Spec 018) Kopie der OAuth-Werte des Brokers als `systemd-creds`; Credential-Dateien für Dienste aus `PKB_DELIVER_TARGETS` (0600, Dienstnutzer), darunter `github-oauth` und `github-accounts` für pocket-server |
| `host/lib/broker.sh` | Download und Prüfung von OpenBao (GPG-Signatur, Fingerabdruck, SHA-256), Konfiguration, `broker.env`, Nutzer, Venv, Start, Statuszeile für `pocket-status` |
| Frontdoor | `/broker/` im Tailnet-Block und (Spec 018, `POCKET_FRONTDOOR_BROKER_PUBLIC`, Standard an) im öffentlichen Block mit `X-PDC-Site-Zone owner-only` an den Web-Socket (Body nur im Speicher); `/auth/github/callback` geht allein an pocket-server (die Weiche `state=brk.…` für den Step-up ist seit Spec 034 entfernt); Eintrag „Rechte-Broker“ (Zone `owner-only`) auf der Startseite. Seitenzonen `public`, `owner-only`, `tailnet-only`, `pocket-site zone` |

### GitHub über den Broker (Spec 022, gebaut; Umstellung durch den Nutzer)

Quellen: [Spec 022](../../specs/022-github-ueber-broker/spec.md), [plan.md](../../specs/022-github-ueber-broker/plan.md), [Vertrag](../../specs/022-github-ueber-broker/contracts/github-broker.md). Anleitung: [anleitung-github-broker.md](../anleitung-github-broker.md).

Das Bild zeigt, warum es zwei Eingänge, aber nur ein Regelwerk gibt: `gh` und `git` bleiben die Werkzeuge der Rollen, doch beide enden im Broker, der jeden Aufruf einer kanonischen Aktion zuordnet und erst nach der Prüfung das Token einsetzt.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Container(r, "Rolle", "gh, git, pocket-github", "kein Token")
Container_Boundary(b, "pocket-broker") {
  Component(api, "gh.sock", "api.py, graphql.py", "Klartext-HTTP von gh")
  Component(gw, "Git-Gateway", "gateway.py, peer_tcp.py", "Smart HTTP, 127.0.0.1")
  Component(m, "Spiegel und Quarantäne", "mirror.py", "Fast-Forward, Workflow-Pfade")
  Component(s, "Regeln und Freigaben", "rules.py, service.py", "Repo-Liste, Klasse, Bindung")
  Component(t, "Token-Quelle", "token.py", "PAT heute, App später")
}
System_Ext(gh, "GitHub", "api.github.com, github.com")
Rel_D(r, api, "http_unix_socket")
Rel_D(r, gw, "insteadOf")
Rel_D(api, s, "Aktion")
Rel_D(gw, s, "Ref-Befehle")
Rel_R(gw, m, "Pack")
Rel_D(s, t, "erst nach frei")
Rel_D(t, gh, "mit Token")
@enduml
```

| Baustein | Aufgabe |
| --- | --- |
| `github/rules.py` | Kanonische Aktion (Repo, Operation, Klasse, Bindung als SHA-256), Regeltabelle REST, Push-Operationen (neu, Fast-Forward, Default-Branch, Force, Löschen, Tag, Workflow-Pfade); Klassen `lesen`, `arbeiten`, `freigabe`; Überschreibung je Operation ohne Code, Force-Push und Löschen fest |
| `github/service.py` | Repo-Listen je Identität (Profil, `default_rule`, `workflow_rule`), Entscheidung, Freigabe-Anfragen (einmalig, 60 min, ≤ 10 offen), Arbeitskontext (Zweck, 4 h), Protokoll `github` mit Hash-Kette (Lesen je Minute zusammengefasst), Hinweise an den Concierge, Default-Branch und Knoten-IDs über die API, Probe-Ergebnis, Status |
| `github/api.py`, `github/graphql.py` | `gh.sock`: Klartext-HTTP von `gh`; Token nur für `api.github.com` und `uploads.github.com`, Inhalts-Hosts nur lesend ohne Token, Weiterleitungen nicht folgen, Antworten bereinigt, Rechteangaben des Tokens entfernt; GraphQL mit `graphql-core` (Mutationen nach Name, Aliase und Fragmente aufgelöst, Repo aus `repository(owner:, name:)` und Knoten-IDs) |
| `github/gateway.py`, `github/peer_tcp.py`, `github/mirror.py` | Git-Gateway: Identität per `sock_diag` aus der cgroup des Client-Sockets, nur `info/refs`, `git-upload-pack`, `git-receive-pack`; Push mit Quarantäne neben dem Spiegel, Entscheidung für den ganzen Push, eigener `report-status`; nach oben Basic-Auth mit Token |
| `github/token.py`, `github/upstream.py`, `github/httpio.py` | Token-Quelle (PAT aus OpenBao, höchstens 60 s im Speicher), Ziel-Hosts, Body lesen (auch chunked), Kopfzeilen filtern, Bereinigung (bei Git mit gleicher Länge) |
| Rollen-API `/v1/github/*`, Bereich „GitHub“ auf `/broker/` | Status, Repo-Anfragen, Arbeitskontext, Anfragen, Warten, Probe; Seite: Token, Repo-Listen mit Regeln, Vorschläge aus dem PAT, Freigaben, Regeln je Operation, Rotation |
| `pocket-github` (`host/lib/pocket_github.py`) | Rollen: `status`, `repos`, `repo anfragen`, `zweck`, `anfragen`, `warte`, `probe` (isolierte Konfiguration), `inventur` (Fundorte, nie Werte) |
| `pocket-github-mode` (`host/lib/githubmode.sh`, root) | `status`, `broker` (nur nach grüner Probe, Sicherung 0600), `direkt` (Rückweg), `bestaetige-rotation`; Statuszeile für `pocket-status` |

### Anmeldung über GitHub, Teil B (Spec 015, gebaut)

| Baustein | Aufgabe | Stand |
| --- | --- | --- |
| Login (`webauth.py` + GitHub) | Zugangsdaten der OAuth App aus der Credential-Datei, die der Broker liefert (`PDC_GITHUB_CREDENTIAL_FILE` in der Unit, bei Änderung neu gelesen); Rückruf-Adresse `PDC_WEB_ORIGIN` aus `web-origin.env`; Notzugang `/auth/emergency` (Einmal-Link, seit dem Nachtrag nur lokal über SSH-Tunnel, 12 h); Start über anderen Port derselben Maschine wird auf die Rückruf-Adresse umgeleitet | gebaut 2026-11-30 |
| `pocket-web-login` (`host/bin`, `host/lib/weblogin.sh`) | `status`, `check`, `emergency`, `logout-all` (root); `switch` und Modi entfallen (Nachtrag) | gebaut 2026-11-30 |
| Frontdoor mit gemeinsamem Eingang (`frontdoor.py --entrance shared`) | Verteiler an 8080: Zone aus Tailscale-Kopfzeilen (fail-safe öffentlich), Weitergabe an die unveränderten Zonen-Blöcke an Unix-Sockets; Kennzeichen `# pdc-entry: shared`; hinter dem Schalter `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443`, nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung | gebaut 2026-11-30, Standard aus |
| `host/lib/funnel.sh` | `funnel_risky` (Stopp bei Funnel auf pocket-server oder auf 8080 ohne Kennzeichen), Abbau alter Funnel-Einträge, `serve_tailnet` ohne Flattern | gebaut 2026-11-30 |

### Härtung H1 (Spec 016, gebaut, standardmäßig aus)

Quellen: [Spec 016](../../specs/016-haertung-h1/spec.md), [plan.md](../../specs/016-haertung-h1/plan.md), [research.md](../../specs/016-haertung-h1/research.md), Verträge unter [contracts/](../../specs/016-haertung-h1/contracts/). Anleitung: [anleitung-haertung.md](../anleitung-haertung.md). Alles hinter `POCKET_CONCIERGE_HARDENING=1`.

| Baustein | Aufgabe |
| --- | --- |
| `host/lib/hardening.sh` | Vorbedingungen (bestätigte Admin-Kennung, root-eigener Klon, nicht fälschbare Tailnet-Zone: `hardening_zone_problems` verlangt, dass `tailscale serve` im Tailnet nur auf `unix:`-Ziele zeigt; ADR 48, noch nicht erfüllbar), Allowlist erzeugen und mit `visudo -c` installieren, allgemeines sudo der Agenten-Kennung auskommentieren (Sicherung), Gruppen entfernen, Rückweg; Positivliste von `pocket-update`; Statuszeile |
| `pocket-hardening` (`host/bin`, root) | `status`, `check`, `prepare [--admin]` (Kennung, sudoers, SSH-Schlüssel einmalig), `confirm-admin` (nur als Admin-Kennung am Terminal), `on`, `off` |
| `pocket-restart` (`host/bin`) | Wrapper statt `systemctl restart pocket-*`: `role <name>` (nur konfigurierte Rollen), `server`, `watch`, `frontdoor` (nur `reload`) |
| `pocket-update` (`host/bin`) | Mit H1: Positivliste (`docs/`, `specs/`, `server/web/`, `README.md`) ohne Rückfrage, sonst Anfrage `pocket-update <commit>` über `pocket-priv` und Warten; `--apply <commit>` nur für den root-Helfer; Admin-Kennung ohne Freigabe |
| `pocket-priv` (`host/bin`, `host/lib/pocket_priv.py`) | Rollen: `request <aktion> [param …] --zweck … [--wait]`, `status`, `list`, `katalog`; Exit-Codes 0, 1, 2, 69, 75, 77 |
| `pocket-privd` (`host/lib/pocket_privd.py`, root, `pocket-privd.socket` + `pocket-privd@.service`) | Katalog mit typisierten Parametern, kanonische Form und SHA-256, Laufzeitprüfung (Programme und Units root-eigen), Ausführung per `systemd-run` ohne Shell mit fester Umgebung und Zeitlimit, Ausgabe ≤ 64 KB bereinigt; nur Standardbibliothek |
| Broker `priv` (`broker/pocket_broker/priv.py`) | Anfragen (gerendert vom Helfer), Freigaben einmalig oder Zeitspanne (nur gleicher Hash und gleiche Rolle), Ausführung im Hintergrund, Ablauf nach 24 h, Protokoll, Hinweise an den Concierge; Web: Freigabe im Tailnet ohne Step-up (ADR 47), gebunden an Anfrage, Hash, Art und Dauer; Rollen-Socket `/v1/priv/*`; Wächter am Web-Socket (`serve.guarded_http`, mit H1 nur cgroup der Frontdoor) |

### Konten der Webseite (Spec 017, gebaut)

Quellen: [Spec 017](../../specs/017-web-konten/spec.md), [plan.md](../../specs/017-web-konten/plan.md), Vertrag [github-accounts](../../specs/017-web-konten/contracts/github-accounts.md).

| Baustein | Aufgabe | Stand |
| --- | --- | --- |
| Broker `webaccounts` (Tabelle `web_accounts`) | Liste der GitHub-Konten: numerische ID, Login (Anzeige, Auflösen über `api.github.com/users/<login>`), Eigentümer (genau einer, alle Seiten, nicht entfernbar, übertragbar), Seiten je Konto; letztes Konto nicht entfernbar; Übernahme von `PDC_GITHUB_ALLOWED_ID` aus `github-oauth`; Protokoll und Hinweis an den Concierge; Auslieferung `github-accounts` über den Spool | gebaut |
| pocket-server (`ghauth.AccountsFile`, `/auth/check`, Startseite) | Liste lesen und bei Änderung neu einlesen, Sitzungen je Konto, Seitenrechte, gefilterte Startseite | gebaut |
| Frontdoor (`frontdoor.py`) | `set $pdc_site <name>` je `location`, `X-PDC-Site` an `/_pdc_auth` | gebaut |

### Bilderrahmen-Upload (Spec 020, gebaut, standardmäßig aus)

Quellen: [Spec 020](../../specs/020-bilderrahmen-upload/spec.md), [plan.md](../../specs/020-bilderrahmen-upload/plan.md), Vertrag [frame-push](../../specs/020-bilderrahmen-upload/contracts/frame-push.md); Vorarbeit [Spec 005](../../specs/005-rechte-broker/research.md) Abschnitt 13.

| Baustein | Aufgabe |
| --- | --- |
| `pocket-frame-push.service` (`server/framepush.py`, Pocket-Benutzer, Python der Server-Venv) | Dauerläufer: alle 5 s neueste gültige Karte aus `pdc.db` (nur lesend; Rahmentag mit Wechsel 05:30 in `POCKET_CONCIERGE_TZ`, neueste von `heute-T`, zum Abschluss in Phase abend (Spec 041); nur in Zeitfenstern ab den Uploadzeiten 05:30, 06:00–18:00, 19:00, Spec 027, 030), rendert sie bei neuer `seq` mit `picpak.render_png`, vergleicht SHA-256 je Rahmen, lädt höchstens einmal je 60 s per `pocket-secret http <zugang> PUT …?dither=none -v` hoch; Sperrfristen aus `Retry-After` bzw. Backoff; bei 75/77 ein Hinweis per `pocket-inbox`, bei `no_grant` einmal eigene Anfrage. Broker-Identität `dienst:pocket-frame-push`. Zustand `~/.local/state/pocket-concierge/frame-push.json`; `framepush.py status` für `pocket-status` |
| `host/lib/framepush.sh` | `frame_push_apply` (setup-host.sh: ein nur mit `POCKET_CONCIERGE_FRAME_PUSH`, sonst `disable --now`), `frame_push_status` (pocket-status) |

### Kartenverteiler (Spec 023, gebaut, parallel zum Bestand)

Quellen: [Spec 023](../../specs/023-kartenverteiler/spec.md), [plan.md](../../specs/023-kartenverteiler/plan.md), Verträge unter [contracts/](../../specs/023-kartenverteiler/contracts/), [Anleitung](../anleitung-karten.md). Ersetzt die Ausgabeseite des Device-Gateways (Ebene 3 oben, Spec 004) und nach dem Umschalten `pocket-frame-push`.

Das Bild zeigt, warum eine Karte nur einmal geprüft und je Profil nur einmal gerendert wird: Auswahl (Matrix, Vertraulichkeit) und Rendern sind getrennt, und jeder Zustellweg ist ein austauschbarer Adapter.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Container(rolle, "Rolle", "", "pocket-card")
Container(ps, "pocket-server", "", "Weiche, Ingest")
Container_Boundary(kv, "Kartenverteiler") {
  Component(ein, "Einlieferung", "rolle.sock", "Quelle, Typ, Geheimnis-Prüfung")
  Component(wahl, "Auswahl", "", "Matrix, Vertraulichkeit")
  Component(render, "Profile", "", "DSL-JSON, PNG")
  Component(wege, "Zustellwege", "", "Abruf, SSE, Broker-Upload")
  Component(abgl, "Abgleich", "", "Vormerkung, Antwort")
  Component(ui, "UI", "/karten/", "Geräte, Matrix, Verlauf")
}
Container(br, "Broker", "", "PicPak-Upload")
Rel_D(rolle, ein, "Karte")
Rel_D(ein, wahl, "Fassung")
Rel_D(wahl, render, "je Profil")
Rel_D(render, wege, "")
Rel_D(wege, br, "PNG")
Rel_U(ps, wege, "Geräte")
Rel_U(ps, abgl, "Interaktion")
Rel_R(abgl, render, "neue Fassung")
Rel_U(ui, wahl, "")
@enduml
```

| Baustein | Aufgabe |
| --- | --- |
| `pocket-karten.service` (`karten/pocket_karten/`, Pocket-Benutzer, Python der Server-Venv) | `core`: Einliefern (Quelle aus `SO_PEERCRED`/cgroup, Typ-Ableitung, Vertraulichkeit = max(Vorgabe, Angabe), Geheimnis-Prüfung, Fassungen je Schlüssel), Auswahl je Gerät mit Grund, Geräte und Schlüssel (`pkd_…`, nur SHA-256), Kopplung, Abruf und SSE (`card`, `entfernt`), Interaktion mit Vormerkung, Präsenz und Prüfung beim Abruf (`check`, Spec 039: Tageskarte auffrischen, fehlende Karten je Anlass höchstens einmal bei der Quelle anfordern), Bestandsübernahme, Protokoll mit Hash-Kette; `typen`: Matrix nur `heute` (Spec 041: `abend` stillgelegt, einmalige Migration `nur_heute`), alles andere Overlay nach Art des Geräts (Spec 040); `aufbewahrung`: 7 Tage, keine PNGs, Schutz dessen, was Geräte zeigen (Spec 040); Zielgerät `an_geraet` je Karte für ausgewählte Dienste und Rückkanal je Quelle (Spec 025). `frische`: reine Funktionen der Auffrischung (Phase, vergangene Termine, „Gerade dran“ nach 2 h; Spec 039). `picpak_adapter`: Regeln aus Spec 020, Zeitplan und Rotation, Schatten oder Upload; seit Spec 039 auch der Bild-Abruf `pull` (Ansicht aus Abrufzeit und nächster Weckzeit, ETag ohne Stempel, 30 s Speicher). `app`: Rollen-Socket (Geräte-Pfade nur für `dienst:pocket-server`) und UI (`static/`, ohne Build; beim Anlegen eines R1 zeichnet `r1qr.js` mit der unveränderten Bibliothek `vendor/qrcode.js` den QR-Code der Creation im Browser, Spec 035). `cli`: `status`, `geraet`, `matrix`, `pruefen` |
| Weiche in pocket-server (`PDC_KARTEN_MODE`) | `parallel` (Standard): `PDC_TOKEN` und ungekoppelte Browser wie bisher, `pkd_…`-Schlüssel und Gerätecookie `__Host-pdc-geraet` an den Kartenverteiler; `karten`: alles dorthin. Weiterleitung von `/inbox`, `/events`, `/interaction`, `/geraet/v1/kopplung*` und `GET /geraet/v1/picpak/bild` (Spec 039, `Authorization: Bearer` → `X-PKK-Schluessel`, Antwort binär durchgereicht); Schlüsselprüfung für Ingest (5 s, Name und ID des Geräts im Request-Scope, Spec 025); `/internal/karten/interaktion` für Antworten an den Concierge |
| `pocket-card` | liefert zusätzlich an `rolle.sock` (`--typ`, `--vertraulich`, `--thema`, `--an-geraet`) |
| `host/lib/karten.sh` | Unit an/aus (`POCKET_CONCIERGE_KARTEN`), PicPak-Übergabe (`POCKET_CONCIERGE_KARTEN_PICPAK=upload` bzw. `pull` schaltet `pocket-frame-push` ab), Status (mit letztem Bild-Abruf je Rahmen und Warnung nach 3 h) |
| Frontdoor | `/karten/` (`owner-only`, Web-Socket), `/geraet/` in der Geräte-Zone (öffentlich 404; mit den Schaltern aus ADR 66 nur Kopplung und Bild-Abruf, Spec 037, 039) |

### Eingangs-Queue (Spec 024, gebaut; Umleiten per Schalter)

Quellen: [Spec 024](../../specs/024-eingangs-queue-triage/spec.md), [plan.md](../../specs/024-eingangs-queue-triage/plan.md), [data-model.md](../../specs/024-eingangs-queue-triage/data-model.md), Verträge unter [contracts/](../../specs/024-eingangs-queue-triage/contracts/), [Anleitung](../anleitung-eingang.md). Setzt Spec 002 um (mit `triaged` statt `prepared`).

Das Bild zeigt, warum Ablegen nie auf ein Modell wartet: Ablage und Quittung sind eine Transaktion, Triage, Benachrichtigung und Aufräumen laufen getrennt im Takt, und gesteuert wird nur mit der Identität am Socket. Seit Spec 025 geht die Karte nur an das Herkunftsgerät, und ihre Knöpfe kommen über den Kartenverteiler direkt zur Ordnung zurück, nicht über den Concierge.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Container(ps, "pocket-server", "", "Ingest, STT, Weiche")
Container(con, "Concierge", "", "pocket-queue")
Container(rollen, "Rollen", "", "pocket-ausgang")
Container_Boundary(eq, "Eingangs-Queue") {
  Component(ablage, "Ablage", "rolle.sock", "Idempotenz, Maskierung, Verlauf")
  Component(triage, "Triage", "claude -p, Haiku", "geprüftes JSON, Rückfall")
  Component(ordnung, "Ordnung", "", "Themen, Platz, Batches, Eingriffe")
  Component(takt, "Takt", "", "Karte, Hinweis, Zeitgrenze, 90 Tage")
  Component(aus, "Ausgang", "", "Meldungen, Fragen")
  Component(ui, "UI", "/eingang/", "Ziehen, Knöpfe, Quota")
}
Rel_D(ps, ablage, "ablegen, Transkript")
Rel_D(ablage, triage, "")
Rel_D(triage, ordnung, "Thema")
Rel_R(takt, ordnung, "")
Rel_U(con, ordnung, "claim, done")
Rel_U(rollen, aus, "add")
Rel_U(ui, ordnung, "")
@enduml
```

| Baustein | Aufgabe |
| --- | --- |
| `pocket-eingang.service` (`eingang/pocket_eingang/`, Pocket-Benutzer, Python der Server-Venv, SQLite `eingang.db`) | `core`: Ablegen (Idempotenz über ID und Inhalt-Hash, Maskierung von Token-Mustern), Übergänge mit Verlauf, Themen und Positionen, Platz, Claim (dringend zuerst, sonst ein Thema, Quota-Modus), Eingriffe (umordnen, Thema, Priorität, parken, zusammenlegen, Notiz), Zeitgrenze, Aufbewahrung 90 Tage, Benachrichtigung mit Sammelfenster. `triage`: Aufruf, Prüfung, Rückfall, Regeln für Interaktionen, Verbrauch in `eingang-triage.jsonl`. `ausgang`: Meldungen, Fragen, Status, Zeile, Import. `worker`: Takt, Quota-Modus aus `pocket-quota`. `app`: Rollen-Socket mit Rechten je Identität, Web-API mit Zone und CSRF |
| Weiche in pocket-server (`PDC_EINGANG_MODE`, `server/eingang_client.py`) | `inbox` (Standard): wie bisher. `queue`: `submit_input` für Text, Sprache (sofort ablegen, dann transkribieren, Ergebnis nachmelden, Wiederaufnahme nach 2 min), Interaktionen (auch vom Kartenverteiler) und Erinnerungs-Nachträge; Statuskarte „Abgelegt“ mit Schlüssel `eingang-<id>`; Rückfall auf den heutigen Weg, wenn die Queue fehlt |
| `pocket-queue`, `pocket-ausgang` (`client.py`, Standardbibliothek) | CLI über den Rollen-Socket, Exit 75 bei Quota-Pause |
| Quittung am Gerät ([Spec 025](../../specs/025-quittung-am-geraet/spec.md)) | Queue speichert `meta.geraet_id`, schickt die Karte mit `--typ eingang --an-geraet` und Knöpfen je Zustand; `POST /v1/karten/antwort` (nur `dienst:pocket-karten`, `dienst:pocket-server`) führt den Knopf aus und schickt die Karte neu |
| `host/lib/eingang.sh`, `pocket-eingang-mode` | Unit an/aus (`POCKET_CONCIERGE_EINGANG`), Schalter mit Probe und Rückweg (`eingang-mode.env`), Status |
| `host/lib/quota.py` | zählt den Triage-Verbrauch als Rolle `triage`, Auftragsart `eingang` |
| Frontdoor | `/eingang/` (Zone `public`, Seitenrecht `eingang`, Web-Socket) |

#### Zustände eines Eintrags

Das Bild zeigt, warum nichts verloren geht und ein Quota-Ende nichts kaputt macht: Jeder Eintrag landet in genau einem Zustand, geparkte und fehlerhafte Einträge kommen in die Warteschlange zurück.

```plantuml
@startuml
!include stil.puml
hide empty description
[*] --> received : Gerät liefert
received --> transcribed : Audio transkribiert
received --> triaged : Text-Eingabe
transcribed --> triaged : Triage (Haiku)\noder Regel
triaged --> queued : Thema, Platz
queued --> in_progress : Concierge holt Batch
in_progress --> done
in_progress --> parked : Rückfrage, Bestätigung\noder Quota leer
parked --> queued : Antwort da oder\nQuota-Reset (Spec 003)
in_progress --> error
error --> queued : erneuter Versuch
done --> [*]
@enduml
```

Spec 024 hat `prepared` durch `triaged` ersetzt. Zusätzlich erlaubt: `queued → done` (ohne Batch erledigt, zusammengelegt), `queued → parked`, `in_progress → queued` (wieder eingereiht, Zeitgrenze), `parked → done | error`, `received`/`transcribed → error` (Transkription endgültig gescheitert). Geparkt wird mit Grund (`park_reason`); automatisch zurück in die Warteschlange kommen nur Einträge mit `park_reason: quota` nach dem Quota-Reset (Spec 003), die übrigen erst, wenn die Antwort da ist.

### Architektur-Seite (Spec 019, gebaut, standardmäßig an)

Quellen: [Spec 019](../../specs/019-architektur-ui/spec.md), [plan.md](../../specs/019-architektur-ui/plan.md), [Anleitung](../anleitung-architektur.md). Warum ein eigener Generator statt eines fertigen Doku-Werkzeugs: ADR 55.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Person(nutzer, "Nutzer", "liest und entscheidet")
Container(fd, "Frontdoor", "nginx", "Anmeldung, /architektur/")
Container_Boundary(arch, "Architektur-Seite (ohne Netz)") {
  ComponentDb(out, "Statische Seite", "HTML, JSON", "Suche und Status im Browser")
  Component(gen, "Generator", "Python", "Specs, arc42, Plaketten")
  Component(status, "Lokaler Status", "Python", "pocket-update, Broker-Zahlen")
  Component(puml, "pumldoc", "PlantUML lokal", "Diagramme, A4-Prüfung")
}
System_Ext(repos, "Repos der Bau-Rollen", "nur committeter Stand")
Rel_D(nutzer, fd, "öffnet", "Login")
Rel_D(fd, out, "liefert aus")
Rel_U(gen, out, "schreibt bei neuem Commit")
Rel_U(status, out, "jede Minute")
Rel_R(gen, puml, "Diagramme")
Rel_D(gen, repos, "liest HEAD", "git")
@enduml
```

Das Bild zeigt, warum die Seite sicher bleibt: Der Generator liest nur Git, schreibt nur eine statische Ausgabe, und nur die Frontdoor spricht mit dem Browser.

| Baustein | Aufgabe |
| --- | --- |
| `host/lib/archsite/` (`discover`, `gitread`, `specs`, `markdown`, `build`, `status`, `cli`) | Repos der Rollen vom Typ `bauen` finden (eine Ebene tief, echte Checkouts, optional `architektur.conf`), nur `HEAD` lesen (`git ls-tree`, `git cat-file --batch`, Markdown unter `docs/arc42/` mit Unterordnern bis zwei Ebenen, z. B. `adr/`, und `specs/`), Phase und offene Fragen je Spec ableiten, Markdown ohne rohes HTML rendern (Links umgeschrieben bzw. zu Text), relative Links gegen den Stand an `HEAD` prüfen (Seite „Kaputte Links“, `pocket-architektur links <repo>`, ohne Netz), Seiten, Menü, Suchindex, Plaketten; Ausgabe datei­weise abgleichen (keine Symlinks, weil die Frontdoor ihnen nicht folgt); `status.json` aus lokalen Quellen |
| `host/lib/archsite/static/` | CSS hell und dunkel, ein Skript für Menü, Suche (`suche.json`) und Status (`status.json`), ohne Bibliothek; CSP ohne Inline-Skript und -Stil |
| `host/bin/pocket-architektur` | `build [--force]`, `status`, `check` |
| `tools/plantuml/` | `pumldoc.py` (Blöcke finden, Includes prüfen, rendern in einem JVM-Aufruf mit `ALLOWLIST`, Größe ≤ 800 × 1200, Cache nach Prüfsumme), `stil.puml`, C4-PlantUML v2.14.0 als Kopie (MIT), `plantuml.lock` |
| `host/lib/architektur.sh` | Pakete, `plantuml.jar` mit SHA-256, Ordner, Seite `architektur` (Zone beim ersten Mal `public`, danach erhalten), Timer; Statuszeile |
| CI „Docs“ (`.github/workflows/docs.yml`) | rendert alle Diagramme mit Java, Graphviz und derselben Jar, prüft A4 und „kein Mermaid“, Tests von Werkzeug und Generator |

