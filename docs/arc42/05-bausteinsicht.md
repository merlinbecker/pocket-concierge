# 5. Bausteinsicht

> Teil der [Architektur nach arc42](README.md).

## Ebene 2: Container

```mermaid
C4Container
    title Container von Pocket Concierge

    Person(user, "Nutzer")

    System_Boundary(devices, "Geräte") {
        Container(web, "Web-Dashboard", "HTML, auch mobil", "Alles: Lagebild, Projekte, Verlauf, Terminal")
        Container(pd, "Playdate-Client", "Lua", "Sprache, Auswahl, 1-Bit-Karten")
        Container(glass, "G1-Miniapp", "MentraOS", "Sprache und Tasten, kurze Ansichten in der Brille")
        Container(eink, "E-Ink-Display", "generisch", "Passives Mini-Dashboard")
    }

    System_Boundary(vm, "Pocket-Concierge-Instanz, eigener Server") {
        Container(gw, "Device-Gateway", "Python, FastAPI", "Registry, Ingest, Push, Ausgabe-Adapter")
        ContainerDb(q, "Eingangs-Queue", "SQLite", "Einträge mit Zustand und Verlauf")
        Container(intake, "Intake-Agent", "Python", "Transkription und Aufbereitung")
        Container(ar, "Main-Agent", "Claude Code CLI", "Concierge, Rollen, Projekt- und Lagebild-Subagenten")
        Container(br, "Rechte- und Tool-Broker", "MCP-Server", "Tokens, Rechte, Protokoll")
        Container(sched, "Scheduler", "systemd-Timer", "Nachtwartung, Erinnerungen")
    }

    System_Ext(anthropic, "Anthropic")
    System_Ext(ext, "Kalender, Mail, To-do, GitHub")

    Rel(user, web, "nutzt")
    Rel(user, pd, "spricht, wählt")
    Rel(user, glass, "spricht, tippt")
    Rel(web, gw, "Eingaben, Push", "HTTPS, WebSocket")
    Rel(pd, gw, "Chunks, Inbox", "HTTPS, Pull")
    Rel(glass, gw, "Text, Auswahl", "HTTPS")
    Rel(eink, gw, "holt Bild", "HTTPS, Pull")
    Rel(gw, q, "legt ab")
    Rel(intake, q, "bereitet auf")
    Rel(ar, q, "holt Batches")
    Rel(ar, gw, "generische Ansichten")
    Rel(ar, br, "Tool-Aufrufe", "MCP")
    Rel(br, ext, "mit gespeicherten Tokens")
    Rel(ar, anthropic, "Modellaufrufe")
    Rel(sched, ar, "startet")

    UpdateLayoutConfig($c4ShapeInRow="4", $c4BoundaryInRow="1")
```

| Container | Verantwortung |
| --- | --- |
| Device-Gateway | Einziger Eingang. Geräte-Registry mit Token und Fähigkeiten, Ingest (chunked, idempotent), Push bzw. Pull, Ausgabe-Adapter |
| Eingangs-Queue | Speichert jede Eingabe dauerhaft, bevor ein Modell beteiligt ist. Zustände und Verlauf |
| Intake-Agent | Transkribiert, bereinigt, erkennt Bezug und Dringlichkeit. Kein Tool-Zugriff außer der Queue |
| Main-Agent | Claude Code mit fortgesetzter Session. Holt Batches, ordnet Projekten zu, delegiert an Subagenten |
| Rechte- und Tool-Broker | Hält alle externen Tokens (Werte in OpenBao), Rollen fragen an und nutzen Geheimnisse nur über ihn; später MCP-Server mit den erlaubten Tools. MVP gebaut (Spec 005): siehe „Rechte-Broker“ unten |
| Scheduler | Startet Nachtwartung und zeitgesteuerte Erinnerungen außerhalb des Agenten. Umgesetzt als systemd-Timer: Wartungsfenster (Spec 001) und Erinnerungen (`pocket-remind.timer`, Spec 009) |

## Ebene 3: Main-Agent intern

```mermaid
flowchart LR
    Q[(Eingangs-Queue)] --> M[Main-Agent<br/>Batch holen, zuordnen]
    M --> T[Subagent To-dos<br/>und Erinnerungen]
    M --> K[Subagent Kalender<br/>und Mail]
    M --> C[Subagent Code-Projekte]
    M --> N[Subagent Notizen<br/>und Wissen]
    T & K & C & N --> L[Lagebild-Subagent<br/>Cheat Sheet, nächste Schritte,<br/>Tagesthemen]
    L --> V[Generische Ansicht]
    T & K & C & N -.->|MCP| B[Tool-Broker]
```

Welche Subagenten es gibt, ist Konfiguration im privaten Agent-Workspace, nicht Teil des Repos. Die vier oben sind die Vorlage für den persönlichen Einsatz.

Stand POC: „To-dos und Erinnerungen“ ist der Concierge selbst mit `todos.md` in seinem Gedächtnis; neu ist nur der Wecker `pocket-remind` außerhalb des Modells (Spec 005, Spec 009).

## Ebene 3: Device-Gateway intern

```mermaid
flowchart LR
    V[Generische Ansicht<br/>Titel, Kernaussage, Details,<br/>Auswahl, Tagesthemen] --> R{Registry:<br/>Gerät online?<br/>Fähigkeiten?}
    R --> A1[Adapter Web<br/>HTML, alles]
    R --> A2[Adapter Playdate<br/>Karten-DSL, 1 Bit]
    R --> A3[Adapter Brille<br/>wenige Zeilen Text]
    R --> A4[Adapter E-Ink<br/>gerendertes Bild]
    A1 -->|Push| W[Dashboard]
    A2 -->|Inbox| P[Playdate]
    A3 -->|Push| G[G1-Miniapp]
    A4 -->|Abruf| E[E-Ink]
```

## Zustände eines Queue-Eintrags

```mermaid
stateDiagram-v2
    [*] --> received: Gerät liefert
    received --> transcribed: Audio transkribiert
    received --> prepared: Text-Eingabe
    transcribed --> prepared: Intake-Agent bereitet auf
    prepared --> queued
    queued --> in_progress: Main-Agent holt Batch
    in_progress --> done
    in_progress --> parked: Rückfrage, Bestätigung oder Quota leer (park_reason: quota)
    parked --> queued: Antwort da oder Quota-Reset (nur park_reason: quota, Spec 003)
    in_progress --> error
    error --> queued: erneuter Versuch
    done --> [*]
```

## POC-Bausteine

### Playdate-Client

| Baustein | Aufgabe |
| --- | --- |
| Recorder | Mikrofon → Sample → WAV; Downsampling auf ca. 8,8 kHz / 8 Bit |
| Outbox | Offene Aufnahmen und Interaktionen; Chunking, Retry mit Backoff, Fortschritt |
| Inbox | Polling `/inbox?since=`, lokaler Karten-Cache für Offline-Ansicht |
| Renderer | Interpretiert die Karten-DSL |
| Asset-Cache | Tilesets und Bitmaps nach Hash |
| Input | A halten = sprechen, A kurz = auswählen, Kurbel = scrollen, Steuerkreuz = Auswahl. Ziel laut [Karten-DSL 1.2](../karten-dsl.md#darstellung-und-bedienung-ab-12): A kurz öffnet bzw. bestätigt das Overlay „Aktionen“, B schließt (noch nicht umgesetzt, Kapitel 13) |

### Web-UI (Spec 007)

| Baustein | Aufgabe |
| --- | --- |
| Renderer (`server/web/render.js`) | Referenz-Renderer der Karten-DSL: Canvas 400×240, echtes 1 Bit, Checkliste mit „vorgemerkt“. Seit Spec 012 ohne Auswahlknöpfe im Inhalt: berechnet die Aktionen einer Karte (Abhaken des fokussierten Eintrags, dann `choices`), zeigt „A Aktionen“ in der Fußzeile und zeichnet das Overlay „Aktionen“ samt Trefferflächen; `fitScale` wählt die Skalierung (ganzzahlig, wenn höchstens 15 % kleiner). Lädt beim Start Tileset `std` und Bitmapschrift `pocket-8x16` (normal, fett) von `gfx/…` (relativ zu `/concierge/`), zeichnet Icons, Kästchen und allen Text aus diesen Bitmaps (Spec 010). Layout-Karten (Spec 013) zeichnet er im festen Layout „Heute“ bzw. „Abend“ statt Kopf und Elementen; To-dos sind darin Fokusziele wie Checklisten-Einträge. Seit Spec 014 mit Kartenprofilen: `playdate-400x240` (Standard) und `picpak-400x300` (E-Ink-Bilderrahmen: reine Darstellung ohne Aktionen, Fokus und Overlay, 9 Listenzeilen in Layout-Karten); `Render.size(profil)`, `draw(…, profil)` |
| Steuerleiste (`server/web/app.js`) | Mit `?profile=picpak` Vorschau im Profil `picpak-400x300` (Framebuffer 400×300, ohne Aktionen; Spec 014). Karte auf der größten freien Fläche im Seitenverhältnis des Profils, Bedienleiste (hoch: unten, quer: schmal daneben), Menü mit letzten Karten, Status und Abmelden (Spec 012); Aufnahme (MediaRecorder → 16 kHz PCM → Chunk-Upload), Texteingabe, Tasten wie am Playdate (A Aktionen, B zurück); Endpunkte unter `/concierge/api/…` (relativ) mit Sitzungs-Cookie und CSRF-Kopfzeile, Abmelden, Entwurf bei abgelaufener Sitzung sichern |
| Anmeldeseite (`server/web/login.html`, `login.js`) | Gemeinsame Anmeldung der Frontdoor unter `/login`: öffentlich nur „Mit GitHub anmelden“ (`/auth/methods`), danach zurück zu `?next=` (nur eigene Pfade); ohne gültige GitHub-Werte Hinweis „nicht eingerichtet“; im Tailnet nicht nötig (Spec 008, 011, 015 mit Nachtrag) |
| Startseite (`/`, `server/web/home.js`) | Liste der Seiten der Zone (Web-UI und Seiten aus `sites.json`), nur die für das Konto erlaubten (Spec 017), Abmelden für alle Seiten (Spec 011) |
| Push-Empfang | `GET /concierge/api/events` per `fetch`-Stream, Fortsetzen über den since-Cursor, Rückfall auf Abfrage von `/concierge/api/inbox` |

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
| Zugang | ASGI-Middleware (`entrance_of`): Eingang am Socket-Port (öffentlich, auch bei `Tailscale-Funnel-Request` oder `X-PDC-Zone: public`), Tailnet (`Tailscale-User-Login` gegen `PDC_ALLOWED_LOGINS`, fail-closed) oder lokal; Zonen Web-UI, Geräte-API, Intern; öffentlich nur Web-UI, sonst 404, Identitäts-Kopfzeilen entfernt; Sicherheits-Kopfzeilen der Web-UI |
| Sitzungen (`webauth.py`) | Kein Web-Passwort mehr (Nachtrag Spec 015; `PDC_WEB_PASSWORD_HASH` wird ignoriert, alte Passwort-Sitzungen gelöscht). Tailnet: Tailscale-Identität aus `PDC_ALLOWED_LOGINS` ohne Web-Sitzung, CSRF-Token per HMAC an die Identität gebunden (Schlüssel in SQLite). Öffentlich bzw. lokal: Sitzungen in SQLite (nur SHA-256 des Geheimnisses, je Eingang), CSRF-Token aus der Sitzung, GitHub-Sitzungen je Konto gebunden (`SHA-256("github:<id>")`, beim Neu-Einlesen der Kontenliste werden Sitzungen entfernter Konten gelöscht), Bremse je Quelle und gesamt, Widerruf über `PDC_WEB_SESSIONS_NOT_BEFORE`; Einmalwerte für den Notzugang. Der Step-up für den Broker über pocket-server ist entfernt (ADR 47, Tabelle `web_stepup` wird gelöscht); von außen prüft der Broker seinen Step-up selbst (Spec 018) |
| Anmeldung über GitHub (`ghauth.py`, Teil von `webauth.py`/`main.py`) | OAuth App, Scope `read:user`, `state` und PKCE (`S256`) serverseitig an ein Cookie `__Host-pdc-oauth` gebunden (10 min, einmal, an die Zone), Vergleich der numerischen Konto-ID, `two_factor_authentication` muss `true` sein (fehlt es: immer abgelehnt), Token sofort widerrufen; einziger Weg öffentlich (Modi gibt es nicht mehr, `PDC_WEB_LOGIN_MODE` wird ignoriert); Zugangsdaten über die austauschbare Schnittstelle `CredentialSource` aus der Credential-Datei des Brokers, daneben Kontenliste `github-accounts` (Spec 017: `AccountsFile`, Neu-Einlesen bei Änderung, kaputt oder zu offen lesbar = GitHub-Anmeldung aus, ohne Datei Rückfall auf `PDC_GITHUB_ALLOWED_ID`); Sitzung 7 Tage, an die Konto-ID gebunden; `/auth/methods`, `/auth/github/start`, `/auth/github/callback`; Probe-Anmeldung dauerhaft vermerkt (`/health` `web.github.probed`) |
| Web-UI-Endpunkte | `POST /auth/login` (410, entfallen), `POST /auth/logout`, `GET /auth/session` und dieselben Handler wie die Geräte-API unter `/concierge/api/…` mit Sitzung statt Geräte-Token; Web-UI unter `/concierge/`; alte Pfade (`/web/…`, `/index.html`) leiten mit 308 weiter (Spec 011) |
| Prüfstelle (`GET /auth/check`) | Für die Frontdoor (`auth_request`): Tailnet 204 mit erlaubter Identität (ohne Sitzung), öffentlich 204 mit GitHub-Sitzung, 401 ohne, 403 bei fremdem Login im Tailnet, bei verändernder Anfrage fremder Herkunft (`X-Original-Method`) oder wenn die Seite für das Konto nicht freigegeben ist (Spec 017: Name aus `X-PDC-Site` und aus `X-Original-URI`, beide müssen erlaubt sein; `broker` nur Eigentümer; Spec 018: `X-PDC-Site-Zone: owner-only` nur Eigentümer) |
| Startseite (`GET /`) | Spec 018: alle Seiten aus `sites.json`, die das Konto öffnen darf, mit Etikett „auch von außen (GitHub-Login)“, „auch von außen (nur Eigentümer)“ bzw. „nur im Tailnet“; von außen `tailnet-only` grau ohne Link |
| Ingest-API | `PUT /rec/{id}/chunk/{n}`, `GET /rec/{id}`, `POST /rec/{id}/done` (Formate `u8` vom Playdate, `s16le` vom Browser) |
| Transkription (`stt.py`) | Provider wählbar: `none`, faster-whisper/whisper.cpp lokal oder `voxtral` (Mistral-API), Sprache `de` |
| Queue | SQLite-Tabelle `jobs` mit den Zuständen oben, dazu `waiting` (beim Concierge) |
| Agent-Worker | Ein Thread, arbeitet Jobs nacheinander ab. Modus `concierge`: Auftrag per `pocket-inbox` an den laufenden Concierge (Standard auf dem Host); `echo` für Tests; `claude` mit eigener Session |
| Card-Service (`cards.py`) | Adapter „Kartenprofil 400×240“: validiert und repariert Karten, Fallback auf Textkarte, protokolliert Reparaturen. Seit Spec 013 auch Layout-Karten (`layout: "day"`, `"day-summary"`): kürzt die Tagesdaten (seit Spec 014 je bis zu 6 Einträge, Rest in `more`), rechnet den Kalender (`day.cal`) und erzeugt Rückfall-`elements` für Clients ohne Layout (je 3 Einträge, Rest in „+n weitere“). Die Prüfung gilt für alle Kartenprofile |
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
| Frontdoor (`pocket-frontdoor.service`, Spec 011) | Eigene nginx-Instanz als Pocket-Benutzer (nur lesend, `ProtectSystem=strict`), zwei Eingänge an 127.0.0.1: Tailnet 8080 → pocket-server 8000, öffentlich 8081 → 8001. Vor jeder Seite `auth_request` an `/auth/check`, mit Seitenname `$pdc_site` je `location` als `X-PDC-Site` (Spec 017); statische Seiten direkt aus dem Build-Ordner, lokale Dienste per Proxy (SSE, WebSocket); `/internal/*`, `/health` nie, Geräte-API nur im Tailnet |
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
| `tailscale serve` | Einziger Weg ins Tailnet (443 → Frontdoor 8080, im Rückfall direkt 8000), löscht und setzt die Identitäts-Kopfzeilen. Ziel für H1: Unix-Socket der Frontdoor statt TCP (ADR 48, nicht gebaut) |
| `tailscale funnel` | Nur auf Wunsch: öffentlicher Eingang (8443 → Frontdoor 8081, im Rückfall 8001), nur öffentliche Seiten mit GitHub-Anmeldung, ohne Identität; ohne gültige GitHub-Werte hält pocket-server ihn zu |

### Rechte-Broker und OpenBao (Spec 005, MVP gebaut)

Quellen: [Spec 005](../../specs/005-rechte-broker/spec.md), [plan.md](../../specs/005-rechte-broker/plan.md), Verträge unter [contracts/](../../specs/005-rechte-broker/contracts/). Anleitung: [anleitung-broker.md](../anleitung-broker.md).

| Baustein | Aufgabe |
| --- | --- |
| `pocket-broker` (Dienst `broker/pocket_broker/`, Kennung `pocket-broker`) | `core`: Regeln (Anfragen ≤ 10 offen, 7 Tage; Freigaben je Identität, Geheimnis, Dauer; Entziehen; „Alles sperren“; Rate-Limit; Siegel-Episoden). `store`: SQLite ohne Werte, verkettetes Protokoll. `vault`: OpenBao über Unix-Socket (Init, Entsperren, AppRole, KV v2). `proxy`: Ziel-Bindung, Header-Schablone, keine Weiterleitungen, Grenzen, Bereinigung (Wert, Kodierungen, Token-Präfix). `peer`: `SO_PEERCRED` + cgroup. `web`: Seite `/broker/`; mit `X-PDC-Zone: tailnet` und Login aus `PKB_ALLOWED_LOGINS` volle Rechte ohne Step-up, Akteur `tailnet:<login>` (ADR 47); mit `X-PDC-Zone: public` (Spec 018) Lesen, Ändern nur nach Step-up, Akteur `github:<login>`; eigene Sitzung `__Host-pkb` für CSRF und Step-up. `stepup` (Spec 018): eigener OAuth-Ablauf (state, PKCE, Ablauf-Cookie `__Host-pkb-flow`), Code-Tausch, Prüfung Konto-ID des Eigentümers und 2FA, Kopie der OAuth-Werte (Credential `pocket-broker.github-oauth`). `roleapi`: Rollen-Socket. `priv`: privilegierte Aktionen (H1). Konten der Webseite: `webaccounts` (Spec 017) |
| Seite `/broker/` (`broker/pocket_broker/static/`, ohne Bibliotheken) | Einrichtung (OpenBao initialisieren, Schlüssel einmal zeigen und zur Kontrolle einfügen), Entsperren, Geheimnisse (nur schreibend; HTTP-Zugang, Dienst-Zugang mit Vorlage GitHub-Anmeldung), Anfragen, Freigaben, privilegierte Anfragen (H1), Sperre, Protokoll mit Prüfung der Kette; „Webseite: GitHub-Konten“ (Spec 017). Im Tailnet alles ohne zusätzliche Bestätigung; von außen Knopf „Mit GitHub bestätigen“ und Restzeit (Spec 018) |
| OpenBao (Kennung `openbao`) | Tresor für Werte (KV v2 `pocket/`), nur `/run/openbao/openbao.sock`, `pebbledb`, `disable_clustering`, keine UI, Shamir 1 von 1, Audit-Gerät `file`; Broker per AppRole mit Policy nur auf `pocket/` |
| `pocket-secret` (`host/bin`, `host/lib/pocket_secret.py`) | Rollen und Dienste: `request`, `list`, `status`, `http` (`--data-file`, `--header`, `-o`, `--wait`); Exit-Codes 0, 1, 2, 69, 75, 77 |
| `pocket-broker` (`host/bin`) | `status`, root: `lock`, `seal`, `reset-vault --yes`, `spool`; `setup-code` und `passkey-reset` entfallen (Meldung, Exit-Code 2) |
| Spool (`pocket-broker-spool.path` → `pocket-broker spool`, root) | Hinweise an den Concierge per `pocket-inbox`; AppRole und (Spec 018) Kopie der OAuth-Werte des Brokers als `systemd-creds`; Credential-Dateien für Dienste aus `PKB_DELIVER_TARGETS` (0600, Dienstnutzer), darunter `github-oauth` und `github-accounts` für pocket-server |
| `host/lib/broker.sh` | Download und Prüfung von OpenBao (GPG-Signatur, Fingerabdruck, SHA-256), Konfiguration, `broker.env`, Nutzer, Venv, Start, Statuszeile für `pocket-status` |
| Frontdoor | `/broker/` im Tailnet-Block und (Spec 018, `POCKET_FRONTDOOR_BROKER_PUBLIC`, Standard an) im öffentlichen Block mit `X-PDC-Site-Zone owner-only` an den Web-Socket (Body nur im Speicher); öffentlich zusätzlich in `= /auth/github/callback` eine Weiche: `state=brk.…` intern (`/_pdc_broker_stepup`, nur GET, ohne `auth_request`) an `/broker/api/stepup/callback`, sonst an pocket-server; Eintrag „Rechte-Broker“ (Zone `owner-only`) auf der Startseite. Seitenzonen `public`, `owner-only`, `tailnet-only`, `pocket-site zone` |

### Gebaut: Anmeldung über GitHub, Teil B (Spec 015)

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
| `pocket-frame-push.service` (`server/framepush.py`, Pocket-Benutzer, Python der Server-Venv) | Dauerläufer: alle 5 s neueste gültige Karte aus `pdc.db` (nur lesend; Rahmentag mit Wechsel 05:30 in `POCKET_CONCIERGE_TZ`, neueste von `heute-T`/`abend-T`), rendert sie bei neuer `seq` mit `picpak.render_png`, vergleicht SHA-256 je Rahmen, lädt höchstens einmal je 60 s per `pocket-secret http <zugang> PUT …?dither=none -v` hoch; Sperrfristen aus `Retry-After` bzw. Backoff; bei 75/77 ein Hinweis per `pocket-inbox`, bei `no_grant` einmal eigene Anfrage. Broker-Identität `dienst:pocket-frame-push`. Zustand `~/.local/state/pocket-concierge/frame-push.json`; `framepush.py status` für `pocket-status` |
| `host/lib/framepush.sh` | `frame_push_apply` (setup-host.sh: ein nur mit `POCKET_CONCIERGE_FRAME_PUSH`, sonst `disable --now`), `frame_push_status` (pocket-status) |

