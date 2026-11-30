# 6. Laufzeitsicht

> Teil der [Architektur nach arc42](README.md).

## Szenario A: Sprechen ohne Netz (Playdate)

```mermaid
sequenceDiagram
    actor N as Nutzer
    participant R as Recorder
    participant O as Outbox
    N->>R: A halten
    R->>R: in Sample aufnehmen
    N->>R: A loslassen
    R->>R: WAV speichern, auf 8,8 kHz herunterrechnen
    R->>O: Aufnahme rec/{id} eintragen
    O-->>N: Status „wartet auf Netz“
    Note over O: Upload startet, sobald WLAN da ist und die App läuft
```

## Szenario B: Upload und Ausführung

```mermaid
sequenceDiagram
    participant O as Outbox (Playdate)
    participant G as Gateway
    participant Q as Queue
    participant T as Intake
    participant A as Main-Agent
    participant I as Inbox (Playdate)
    O->>G: GET /rec/{id}
    G-->>O: vorhandene Chunks
    loop fehlende Chunks
        O->>G: PUT /rec/{id}/chunk/{n}
    end
    O->>G: POST /rec/{id}/done
    G->>Q: Eintrag „received“
    G-->>O: Quittung „abgelegt“
    T->>Q: transkribieren und aufbereiten
    A->>Q: Batch holen
    A->>A: Claude Code verarbeitet
    A->>G: generische Ansicht
    I->>G: GET /inbox?since=
    G-->>I: Karten
```

## Szenario C: Bedienen ohne Sprache

Seit [Spec 012](../../specs/012-kartendarstellung/spec.md) stehen die Auswahlen nicht mehr auf der Karte, sondern erscheinen erst nach A (bzw. „Aktionen“) als Overlay; B schließt es.

```mermaid
sequenceDiagram
    actor N as Nutzer
    participant D as Gerät (Playdate oder Brille)
    participant G as Gateway
    participant A as Main-Agent
    G-->>D: Ansicht mit Auswahl „Erledigt / Verschieben / Details“
    N->>D: A: Aktionen öffnen (Overlay)
    N->>D: ▼, A: wählt „Verschieben“
    D->>G: POST /interaction
    G->>A: neuer Eintrag in derselben Session
    A->>G: Folgeansicht
    G-->>D: Folgeansicht
```

## Szenario D: Asynchrone Abarbeitung und leere Quota

```mermaid
sequenceDiagram
    participant G as Gateway
    participant Q as Queue
    participant A as Main-Agent
    participant S as Scheduler
    G->>Q: Idee 1 ablegen
    G->>Q: Idee 2 ablegen
    A->>Q: Batch holen
    Q-->>A: Idee 1, Idee 2
    A->>A: nach Projekt gruppieren und bearbeiten
    alt Quota reicht
        A->>Q: beide „done“
        A->>G: Ansichten und Lagebild
    else Quota aufgebraucht
        A->>Q: Rest „parked“
        Note over A: pausiert bis zum Reset
        G->>Q: neue Ideen werden weiter abgelegt
    end
    S->>A: nachts Wartung starten
    A->>Q: Tagesverlauf lesen
    A->>A: Zusammenfassen, Gedächtnis pflegen, nächsten Tag planen
```

### Szenario D2: Limit, Pause bis zum Reset, geordnet weitermachen (Spec 003, umgesetzt)

```mermaid
sequenceDiagram
    participant R1 as Rolle A (arbeitet)
    participant V as Verlauf (jsonl)
    participant Q as pocket-quota
    participant W as pocket-watch
    participant R2 as Rolle B (dringender Auftrag)
    R1->>V: Limit-Eintrag (usage_limit_reached, resetsAt, five_hour)
    W->>Q: scan (jeder Durchlauf)
    Q->>Q: Pause bis resetsAt + 2 min, Rolle A unterbrochen
    Note over W: keine Weckversuche bis zum Reset
    W->>Q: ack-paused (Auftrag vom Gerät)
    Q-->>W: Karte „abgelegt, nach dem Reset“
    Note over W: Reset erreicht (wartet gezielt bis zum Pausenende)
    W->>Q: wake-plan --after-pause
    Q-->>W: B dringend, A unterbrochen
    W->>R2: Nachricht „Aufträge in deiner Inbox“
    W->>Q: scan --pane (neue Limit-Meldung?)
    alt neues Limit
        Q->>Q: Pause verlängern
        Note over W: Reihe abgebrochen
    else weiter
        W->>R1: Anstoß „Das Limit ist zurückgesetzt, bitte mach weiter“
    end
```

Ohne Reset-Zeit im Verlauf liest `pocket-quota` die Meldung im Terminal (`resets 8am (UTC)`), sonst gilt eine pauschale Pause. Im Sparbetrieb (Woche ≥ 95 % laut Statuszeile) weckt der Watcher nur Rollen mit dringenden Aufträgen.

### Szenario D3: Warnung vor dem Wochenlimit (Spec 003)

`pocket-quota statusline` speichert bei jeder Antwort einer Rolle die Prozentwerte aus der Statuszeile. `pocket-quota.timer` sieht alle 5 Minuten nach: Ab 80 % der Woche legt er einmal je Woche einen Auftrag „Quota-Warnung“ beim Concierge ab (Stand, Reset der Woche, größte Verbraucher als Schätzung), ab 95 % dringend mit Sparbetrieb. Der Concierge informiert den Nutzer und schickt auf Wunsch die Quota-Karte. Dieselbe Karte hält der Timer mit Schlüssel `quota` aktuell.

## Szenario F: To-do per Sprache, Karte für den Tag

Der Nutzer spricht „Ich muss noch die Spülmaschine ausräumen“. Der Concierge erkennt das Thema To-dos, trägt den Punkt ein und zeigt die Tageskarte mit allen offenen To-dos zum Abhaken. Auf Nachfrage gibt es stattdessen die Tagesübersicht mit Datum, Terminen und To-dos.

```mermaid
sequenceDiagram
    actor N as Nutzer
    participant W as Web-Kartensimulator (400×240)
    participant G as Server
    participant C as Concierge
    N->>W: Taste halten, sprechen
    W->>G: Audio hochladen
    G->>C: Transkript „Spülmaschine ausräumen“
    C->>C: Thema erkennen: To-dos
    C->>C: To-do in die Tagesliste eintragen
    C->>G: Karte „Heute: To-dos“ mit Häkchen-Liste
    G-->>W: Karte
    N->>W: Punkt fokussieren, A (Aktionen), A („Abhaken“)
    W->>W: sofort „vorgemerkt“
    W->>G: Interaktion
    G->>C: „erledigt: Spülmaschine“
    C->>G: aktualisierte Karte
    G-->>W: Karte
```

## Szenario H: Web-POC – Sprache → Voxtral → Concierge → Karte

Umsetzung von Szenario F im POC ([Spec 007](../../specs/007-web-poc/spec.md)). Seit [Spec 008](../../specs/008-zugang-von-aussen/spec.md) nutzt die Web-UI eigene Pfade statt `X-Token` (seit [Spec 011](../../specs/011-frontdoor/spec.md) unter `/concierge/api/…`): im Tailnet allein mit der Tailscale-Identität, öffentlich mit GitHub-Sitzung (Szenario T und N); die Geräte-API bleibt wie gezeigt.

```mermaid
sequenceDiagram
    actor N as Nutzer
    participant W as Web-UI (400×240)
    participant TS as tailscale serve
    participant S as pocket-server
    participant M as Mistral (Voxtral)
    participant I as Inbox des Concierge
    participant C as Concierge
    N->>W: Leertaste halten, sprechen
    W->>W: MediaRecorder → 16 kHz PCM
    loop Stücke à 32 KB
        W->>TS: PUT /rec/{id}/chunk/{n} (HTTPS, X-Token)
        TS->>S: + Tailscale-User-Login
        S->>S: Login in der Allowlist?
    end
    W->>S: POST /rec/{id}/done (format s16le)
    S->>M: WAV, nur bei PDC_STT=voxtral
    M-->>S: Text
    S-->>W: Karte „Verstanden“ (SSE)
    S->>I: pocket-inbox --to concierge --from web (Job-ID, Text, Anleitung)
    S-->>W: Karte „An Concierge übergeben“
    Note over I,C: Watcher weckt den Concierge, respektiert die Quota-Pause
    C->>C: Thema erkennen, todos.md pflegen
    C->>S: pocket-card --job {id} (localhost, Karten-Token)
    S->>S: prüfen, reparieren, sonst Textkarte
    S-->>W: Karte „Heute: To-dos“ mit Checkliste und Vorlagen (SSE)
    N->>W: Eintrag abhaken
    W->>W: sofort „vorgemerkt“
    W->>S: POST /interaction (check, Eintrag)
    S->>I: Auftrag mit Kartenkontext
    C->>S: pocket-card mit gleichem key
    S-->>W: aktualisierte Karte ersetzt die alte
```

## Szenario E: Tool-Aufruf mit Bestätigung

**Zielbild, nicht gebaut:** Der Broker ist heute kein MCP-Server; gebaut sind Anfragen, Freigaben und stellvertretende HTTP-Requests (Szenario O). Bestätigung je Aufruf über Geräte-Karten ist ein späterer Schritt (Kapitel 12).

```mermaid
sequenceDiagram
    participant A as Main-Agent
    participant B as Tool-Broker
    participant G as Gateway
    actor N as Nutzer
    participant X as Mail-Dienst
    A->>B: send_mail(...)
    B->>B: Regel: nur nach Bestätigung
    B->>G: Ansicht „Mail an X senden?“
    G-->>N: auf Dashboard, Playdate oder Brille
    N->>G: „Senden“
    G->>B: bestätigt
    B->>X: mit gespeichertem Token
    B->>B: protokollieren
    B-->>A: Ergebnis
```

## Szenario G: Nächtliches Wartungsfenster

```mermaid
sequenceDiagram
    participant T as systemd-Timer
    participant M as pocket-maintenance
    participant C as Claude Code
    participant R as Rollen-Sitzung
    T->>M: 03:00 nightly
    M->>R: Auftrag „Nachtwartung“ in die Inbox des Concierge
    T->>M: 04:30 run
    alt Verschiebung aktiv
        M->>M: nur protokollieren
    else normaler Plan
        M->>C: claude update
        M->>M: installierte mit laufender Version je Rolle vergleichen
        loop veraltete Rollen, bis zu 6 Versuche
            alt Rolle arbeitet gerade
                M->>M: 10 min warten
            else frei
                M->>R: systemctl restart (setzt mit --continue fort)
            end
        end
    end
    T->>M: 05:00 reboot
    M->>M: Reboot nötig, keine Verschiebung, alle Rollen frei?
    M->>M: systemctl reboot
```

Details und Befehle: [`rollen.md`](../rollen.md#nächtliches-wartungsfenster).

## Szenario J: Erinnerung fällig

```mermaid
sequenceDiagram
    participant T as pocket-remind.timer
    participant P as pocket-remind tick
    participant I as Inbox Concierge
    participant W as Watcher
    participant C as Concierge
    participant S as Server
    participant U as Web-UI
    T->>P: jede Minute
    P->>P: fällige Erinnerungen (r3, 09:00)
    P->>I: ein Auftrag, priority dringend, mit fertiger Karte
    P->>P: Zustand „zugestellt“ (erst nach dem Auftrag)
    alt Quota-Pause aktiv
        P->>S: sofort Rückfallkarte (pocket-card, key remind-r3)
    else keine Pause
        W->>C: wecken
        C->>S: Karte mit key remind-r3 (pocket-card)
        S->>P: pocket-remind ack r3 (übernommen)
        Note over P: ohne Übernahme nach 10 min: Rückfallkarte
    end
    S-->>U: Karte „Erinnerung“ mit Erledigt / In 1 Stunde / Morgen
    U->>S: Auswahl remind:r3:1:1h
    S->>P: pocket-remind answer (ohne Modell)
    S-->>U: Bestätigung mit key remind-r3 ersetzt die Karte
    S->>I: Interaktion „vom Server schon ausgeführt“
    C->>C: später: todos.md nachziehen
```

Die Rückfallkarte und die Karte des Concierge tragen denselben Schlüssel, deshalb ist je Erinnerung nur eine Karte sichtbar. Nach einem Ausfall holt der erste Lauf alles Fällige nach und markiert es als verspätet. Details: [Spec 009](../../specs/009-erinnerungen/spec.md), [`rollen.md`](../rollen.md#erinnerungen).

## Szenario L: Tageskarte und Ergebniskarte

Seit [Spec 013](../../specs/013-karte-heute/spec.md) schickt der Concierge für den Tag nur Daten; der Server prüft und ergänzt sie, der Renderer gestaltet.

```mermaid
sequenceDiagram
    participant C as Concierge
    participant S as pocket-server
    participant W as Web-UI
    participant P as Playdate (später)
    C->>S: pocket-card: {"layout":"day","day":{date, phase, daytype, theme, week, events, todos, more}}
    S->>S: kürzen (je 6, Rest in more), day.cal, key heute-<Datum>, Rückfall-elements (je 3)
    S-->>W: Karte (SSE bzw. /inbox)
    W->>W: festes Layout „Heute“
    S-->>P: dieselbe Karte, zeigt bis zur Umsetzung die elements
    W->>S: POST /interaction check t1
    S->>C: Auftrag „Eintrag abgehakt“
    C->>S: aktualisierte Tageskarte (gleicher key)
    C->>S: abends {"layout":"day-summary","day":{theme, done, postponed}} → key abend-<Datum>
```

## Szenario M: Tageskarte als Bild für den Bilderrahmen

Seit [Spec 014](../../specs/014-profil-picpak/spec.md) zeichnet der Server eine Karte im Profil `picpak-400x300` als PNG; seit [Spec 020](../../specs/020-bilderrahmen-upload/spec.md) lädt der Dienst `pocket-frame-push` sie von selbst über den Rechte-Broker hoch (standardmäßig aus). **Auswahlregel:** Rahmentag T = Datum von „jetzt minus 05:30“ (Ortszeit der Instanz); es gilt die neueste Karte mit Schlüssel `heute-T` oder `abend-T`; gibt es keine, bleibt das Bild.

```mermaid
sequenceDiagram
    participant C as Concierge
    participant S as pocket-server (pdc.db)
    participant F as pocket-frame-push (dienst:pocket-frame-push)
    participant B as pocket-broker
    participant D as Bilderrahmen-Dienst
    participant R as E-Ink-Rahmen 400×300
    C->>S: pocket-card: Tageskarte heute-<T> (später Abendkarte abend-<T>)
    loop alle 5 s
        F->>S: SELECT neueste Karte heute-T / abend-T (nur lesend)
    end
    F->>F: neue seq → picpak.render_png, SHA-256; gleich wie letzter Erfolg → nichts
    F->>F: ≥ 60 s seit letztem Erfolg und keine Sperrfrist? sonst warten (neuester Stand gewinnt)
    F->>B: pocket-secret http <zugang> PUT …/frames/{frame_id}/image?dither=none -v (role.sock)
    B->>B: Identität aus cgroup system.slice/pocket-frame-push.service, Freigabe, Ziel-Bindung
    B->>D: PUT mit Bearer-Token aus OpenBao (nur beim Broker)
    D-->>B: 200 {etag, applied_at, next_poll_eta} bzw. 429 Retry-After
    B-->>F: Status, bereinigte Antwort
    alt 200
        F->>F: Hash, Zeit, Ergebnis in frame-push.json
    else 429
        F->>F: Sperrfrist = Retry-After
    else 5xx, Netz, Broker fehlt
        F->>F: Backoff 1, 2, 4 … 30 min
    else versiegelt (75) bzw. keine Freigabe (77)
        F->>B: bei no_grant einmal: pocket-secret request <zugang> --dauer unbefristet
        F->>C: einmal pocket-inbox „Bilderrahmen wartet …“ (bis zum nächsten Erfolg nicht erneut)
    end
    D-->>R: Bild beim nächsten Abruf des Rahmens
```

Um 05:30 wechselt der Rahmentag: Eine Tageskarte, die schon in der Nacht kam, erscheint dann; bis dahin bleibt die Abendkarte des Vortags. Nach dem Entsperren des Tresors (Szenario P) lädt der Dienst beim nächsten Versuch (höchstens 5 Minuten) nur das neueste Bild hoch.

Vorschau ohne Rahmen: `/concierge/?profile=picpak` zeigt dieselbe Karte im Browser, pixelgleich.

## Zugang und Rechte

Die folgenden Szenarien zeigen das Zugangs- und Rechtekonzept aus [Kapitel 8](08-querschnittliche-konzepte.md#zugang-und-rechte), Stand 2026-11-30 (spät). Frühere Abläufe mit Web-Passwort, Passkey oder Step-up über pocket-server gibt es nicht mehr (ADR 47, 49, 50); von außen gibt es seit Spec 018 einen Step-up, den der Broker selbst prüft (Szenario V, ADR 52).

| Szenario | Inhalt | Stand |
| --- | --- | --- |
| T | Anmeldung im Tailnet | gebaut |
| I | Öffentlicher Eingang, zu oder offen | gebaut |
| N | Anmeldung öffentlich über GitHub-OAuth | gebaut |
| K | Seite über die Frontdoor, mit Seitenrechten | gebaut |
| U | Weiteres GitHub-Konto zulassen | gebaut |
| V | Broker von außen: ansehen und Step-up über GitHub | gebaut (Spec 018) |
| R | Ersteinrichtung des Brokers | gebaut |
| S | Dienst-Zugang für pocket-server | gebaut |
| O | Anfrage, Freigabe und Nutzung eines Geheimnisses | gebaut |
| P | Tresor nach Neustart entsperren | gebaut |
| Q | Privilegierte Aktion (H1) | gebaut, H1 standardmäßig aus |
| Q2 | `pocket-update` mit Freigabe (H1) | gebaut, H1 standardmäßig aus |

### Szenario T: Anmeldung im Tailnet

Es gibt keine Web-Anmeldung. Die Tailscale-Identität aus der Allowlist reicht für alle Seiten und für `/broker/` mit vollen Rechten (ADR 45, 47). Gezeigt mit getrennten Eingängen; beim gemeinsamen Eingang bestimmt der Verteiler die Zone aus denselben Kopfzeilen (Kapitel 8).

```mermaid
sequenceDiagram
    actor N as Nutzer (Gerät im Tailnet)
    participant T as tailscaled (serve :443)
    participant F as Frontdoor (Tailnet-Block :8080)
    participant S as pocket-server (:8000)
    participant B as pocket-broker (web.sock)
    N->>T: GET https://<maschine>.<tailnet>.ts.net/concierge/ (WireGuard)
    T->>T: Tailscale-* von außen löschen
    T->>F: + Tailscale-User-Login: <login>
    F->>S: auth_request /auth/check (X-PDC-Zone: tailnet, X-PDC-Site, X-Original-URI, X-Original-Method)
    S->>S: Zone tailnet? Login in PDC_ALLOWED_LOGINS?
    alt Login erlaubt
        S-->>F: 204 (ohne Web-Sitzung)
        F->>S: /concierge/ ausliefern
        S-->>N: Web-UI, CSRF-Token = HMAC(Schlüssel, Identität)
    else fremder Login
        S-->>F: 403
        F-->>N: 403
    end
    N->>F: GET /broker/
    F->>S: /auth/check (X-PDC-Site: broker) → 204
    F->>B: web.sock (X-PDC-Zone: tailnet, Tailscale-User-Login)
    B->>B: Zone tailnet? Login in PKB_ALLOWED_LOGINS? Broker-Sitzung nur für CSRF
    B-->>N: Broker-Seite, alle Aktionen erlaubt, Akteur tailnet:<login>
    Note over F,S: Grenze: Ein lokaler Prozess kann dieselben Kopfzeilen über 127.0.0.1:8080 setzen (Kapitel 8, ADR 48)
```

### Szenario I: Öffentlicher Eingang, zu oder offen

[Spec 008](../../specs/008-zugang-von-aussen/spec.md), [Spec 015](../../specs/015-frontdoor-github-login/spec.md) mit Nachtrag: Der Rechner hat kein Tailscale. Öffentlich gibt es nur die Anmeldung über GitHub; ohne gültige GitHub-Werte ist der Eingang zu.

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser ohne Tailscale)
    actor A as Angreifer
    participant T as tailscaled (Funnel :8443)
    participant F as Frontdoor (öffentlicher Block :8081)
    participant S as pocket-server (öffentlicher Socket :8001)
    N->>T: GET https://<maschine>.<tailnet>.ts.net:8443/
    T->>F: + X-Forwarded-For, Tailscale-Funnel-Request, ohne Identität
    F->>S: X-PDC-Zone: public, Tailscale-User-* entfernt
    S->>S: Socket-Port öffentlich → Zone public, nur Web-UI-Pfade
    alt keine gültigen GitHub-Werte
        S-->>N: 404 für alles außer /login („nicht eingerichtet“), /auth/methods, Skript, Stil, /auth/check 401
    else GitHub eingerichtet
        S-->>N: Anmeldeseite „Mit GitHub anmelden“ (Szenario N)
    end
    A->>F: POST /auth/login (Passwort raten)
    F->>S: weiter
    S-->>A: 410 (kein Passwort mehr)
    A->>F: GET /inbox, /health, /internal/cards, /broker/, /auth/emergency (mit gefälschten Tailscale-Kopfzeilen)
    F-->>A: 404 (Kopfzeilen gelöscht, Pfade gibt es öffentlich nicht)
```

### Szenario N: Anmeldung öffentlich über GitHub-OAuth

[Spec 015](../../specs/015-frontdoor-github-login/spec.md), [Spec 017](../../specs/017-web-konten/spec.md). Gezeigt mit gemeinsamem Eingang auf 443 (Schalter, nur nach Probe-Anmeldung); mit getrennten Eingängen läuft es gleich über `:8443` und den öffentlichen Block.

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser)
    participant T as tailscaled :443 (Serve + Funnel)
    participant F as Frontdoor (Verteiler, Zonen-Blöcke)
    participant S as pocket-server
    participant G as GitHub
    N->>T: GET https://<maschine>.<tailnet>.ts.net/concierge/
    T->>F: löscht Tailscale-*, setzt Tailscale-Funnel-Request
    F->>F: Funnel-Kennung → Zone public → public.sock
    F->>S: auth_request /auth/check
    S-->>F: 401
    F-->>N: 302 /login?next=/concierge/
    N->>S: GET /auth/github/start
    S->>S: state, PKCE-Verifier, next speichern (Cookie __Host-pdc-oauth, 10 min, einmal, an die Zone)
    S-->>N: 302 github.com/login/oauth/authorize (client_id, redirect_uri aus PDC_WEB_ORIGIN, read:user, state, S256)
    N->>G: anmelden, beim ersten Mal „Authorize“
    G-->>N: 302 /auth/github/callback?code&state
    N->>S: GET /auth/github/callback
    S->>S: state und Zone prüfen
    S->>G: POST access_token (code, Client-Secret, Verifier)
    S->>G: GET /user
    S->>G: DELETE /applications/{client_id}/token (Token sofort widerrufen)
    S->>S: Konto-ID in der Kontenliste? two_factor_authentication = true?
    alt erlaubt
        S->>S: Sitzung (SHA-256 in SQLite, Kennzeichen github:<id>, 7 Tage), Probe-Anmeldung vermerken
        S-->>N: Seite der eigenen Herkunft → 302 next (Cookie __Host-pdc-pub kommt mit SameSite=Strict mit)
    else fremdes Konto oder ohne 2FA
        S-->>N: Hinweis, keine Sitzung, Bremse je Quelle
    end
```

Notzugang ohne GitHub: `sudo pocket-web-login emergency` erzeugt einen Einmal-Link (10 Minuten, einmal), nur lokal über einen SSH-Tunnel auf pocket-server; die Sitzung gilt 12 Stunden. Über die Frontdoor ist `/auth/emergency` immer 404.

### Szenario K: Seite über die Frontdoor

[Spec 011](../../specs/011-frontdoor/spec.md), [Spec 017](../../specs/017-web-konten/spec.md): Eine Rolle hat ihre Web-App mit `base: "/app/"` gebaut und per `pocket-site add app --static …/dist` angemeldet. Ein Gast mit eigenem GitHub-Konto darf nur diese Seite öffnen.

```mermaid
sequenceDiagram
    actor N as Gast (Browser, GitHub-Sitzung)
    participant F as Frontdoor (öffentlich)
    participant S as pocket-server
    participant D as Build-Ordner der Rolle
    N->>F: GET /app/ (Cookie)
    F->>S: /auth/check (X-PDC-Site: app, X-Original-URI: /app/, X-PDC-Zone: public)
    S->>S: Sitzung gültig? Konto noch in der Liste? „app“ für das Konto erlaubt (aus beiden Quellen)?
    S-->>F: 204
    F->>D: index.html lesen (alias, keine Symlinks, keine Dotfiles)
    F-->>N: 200, Cache-Control: no-store, HSTS, nosniff, frame-ancestors 'none'
    N->>F: GET /concierge/
    F->>S: /auth/check (X-PDC-Site: concierge)
    S-->>F: 403 (Seite für dieses Konto nicht freigegeben)
    F-->>N: 403
    N->>F: GET /internal/cards, /health, /inbox, /<nur-tailnet>/
    F-->>N: 404
    N->>F: GET /broker/ bzw. /<owner-only>/
    F->>S: /auth/check (X-PDC-Site: broker, X-PDC-Site-Zone: owner-only)
    S-->>F: 403 (nur Eigentümer)
    F-->>N: 403
    N->>F: GET / (Startseite)
    F->>S: weiter an pocket-server
    S-->>N: nur erlaubte Seiten; tailnet-only grau „nur im Tailnet“ ohne Link; kein Broker
    Note over N,S: Abmelden (POST /auth/logout) löscht die Sitzung: jede weitere Prüfung ergibt 401, für alle Seiten
```

Lokale Dienste (`--upstream http://127.0.0.1:PORT`) laufen gleich, nur leitet die Frontdoor nach der Prüfung an den Dienst weiter, ohne die Sitzungs-Cookies, ungepuffert (SSE) und mit WebSocket-Upgrade; verändernde Anfragen nur aus derselben Herkunft.

### Szenario U: Weiteres GitHub-Konto zulassen (Spec 017)

**Stand:** gebaut (pocket-server liest die Kontenliste und prüft Seitenrechte; Abschnitt „Webseite: GitHub-Konten“ im Broker; `$pdc_site` in der Frontdoor).

```mermaid
sequenceDiagram
    actor N as Eigentümer (Browser im Tailnet)
    participant B as pocket-broker (/broker/)
    participant GA as api.github.com
    participant SP as Spool (root)
    participant S as pocket-server
    actor X as Gast
    N->>B: Login <gast> auflösen
    B->>GA: GET /users/<gast> (ohne Token, 10 s)
    GA-->>B: id, login
    N->>B: hinzufügen, Seiten: palast (Tailnet reicht, kein Step-up)
    B->>B: web_accounts speichern, Protokoll webkonto-hinzugefügt (tailnet:<login>), Hinweis an den Concierge
    B->>SP: outbox: github-accounts (JSON)
    SP->>S: /etc/pocket-concierge/credentials/pocket-server/github-accounts (0600)
    S->>S: Datei geändert → neu einlesen, ohne Neustart
    X->>S: Anmeldung über GitHub (Szenario N), Konto-ID jetzt erlaubt, 2FA Pflicht
    N->>B: später: Konto entfernen
    B->>SP: neue Liste
    S->>S: Sitzungen mit Kennzeichen github:<id des Gasts> sofort ungültig
```

Eigentümer und letztes Konto lassen sich nicht entfernen; der Eigentümer lässt sich auf ein anderes Konto übertragen.

### Szenario V: Broker von außen, Step-up über GitHub (Spec 018)

**Stand:** gebaut. Der Eigentümer ist unterwegs ohne Tailscale, mit GitHub angemeldet (Szenario N), und will eine Anfrage freigeben.

```mermaid
sequenceDiagram
    actor E as Eigentümer (Browser im Internet)
    participant F as Frontdoor (öffentlich)
    participant S as pocket-server
    participant B as pocket-broker
    participant G as GitHub
    E->>F: GET /broker/api/state (Cookie __Host-pdc-pub)
    F->>S: /auth/check (X-PDC-Site: broker, X-PDC-Site-Zone: owner-only)
    S-->>F: 204 (Sitzung des Eigentümerkontos)
    F->>B: X-PDC-Zone: public, Tailscale-Kopfzeilen leer
    B-->>E: Zustand, CSRF, stepup 0 („Nur ansehen“)
    E->>B: POST requests/7/approve
    B-->>E: 403 stepup (ready, start); die Seite schickt das gar nicht erst ab, sondern bietet den Knopf an und merkt sich das Formular ohne geheime Werte
    E->>B: POST stepup/github (CSRF)
    B->>B: state, PKCE-Verifier, Ablauf an Broker-Sitzung gebunden
    B-->>E: Adresse bei GitHub, Cookie __Host-pkb-flow (Lax, 10 min)
    E->>G: authorize (client_id, redirect_uri …/auth/github/callback, state brk.…, code_challenge, prompt=select_account)
    G-->>E: Zustimmung bzw. Anmeldung mit 2FA, Rücksprung mit code, state
    E->>F: GET /auth/github/callback?code&state=brk.… (Cookie __Host-pkb-flow)
    F->>B: state beginnt mit brk.: intern /broker/api/stepup/callback (ohne auth_request); sonst an pocket-server
    B->>B: Ablauf-Cookie und state passen? einmalig, ≤ 10 min
    B->>G: Code tauschen (Client-Secret aus eigener Kopie, code_verifier)
    G-->>B: Token
    B->>G: GET /user
    G-->>B: id, login, two_factor_authentication
    B->>G: Token widerrufen
    B->>B: id = Eigentümer der eigenen Kontenliste? 2FA true? → Step-up 5 min, Protokoll step-up (github:<login>)
    B-->>E: kleine Seite, gleich-sitzige Weiterleitung zu /broker/?bestaetigt=1
    E->>B: POST requests/7/approve (innerhalb von 5 min)
    B-->>E: 200, Protokoll freigabe (github:<login>)
    Note over E,B: Nach 5 Minuten wieder 403 stepup. Falsches Konto, ohne 2FA, fremder state, fehlendes Ablauf-Cookie oder zweites Einlösen: abgelehnt und protokolliert.
```

Im Tailnet gibt es den Step-up nicht (`stepup/*` 404); dort gilt Szenario O mit `tailnet:<login>`.

### Szenario R: Ersteinrichtung des Brokers

Kein Henne-Ei mehr: Das Tailnet reicht (ADR 47). GitHub-Werte sind nur für den öffentlichen Eingang nötig.

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser im Tailnet)
    participant F as Frontdoor
    participant B as pocket-broker
    participant O as OpenBao (uninitialisiert)
    participant SP as Spool (root)
    N->>N: sudo pocket-update (installiert OpenBao mit Signatur- und Prüfsummenprüfung, Broker, Spool)
    N->>F: /broker/ (Tailscale-Login aus der Allowlist)
    F->>B: web.sock, X-PDC-Zone: tailnet
    B-->>N: „Tresor nicht eingerichtet“
    N->>B: OpenBao initialisieren (POST, CSRF)
    B->>O: sys/init (1 von 1), sys/unseal
    B->>O: KV v2 pocket/, Audit-Gerät, AppRole, Policy nur auf pocket/ (mit Root-Token)
    B->>O: auth/token/revoke-self (Root-Token weg)
    B->>SP: AppRole → systemd-creds encrypt → /etc/credstore.encrypted/
    B-->>N: Unseal-Schlüssel genau einmal (no-store)
    N->>N: Passwortmanager und Papier, zur Kontrolle erneut einfügen (Vergleich nur im Browser)
    opt öffentlicher Zugang gewünscht
        N->>B: Dienst-Zugang github-oauth eintragen (Szenario S)
        N->>N: Probe-Anmeldung über :8443, auf Wunsch Schalter für 443
    end
```

### Szenario S: Dienst-Zugang für pocket-server (GitHub-Anmeldung)

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser im Tailnet)
    participant B as pocket-broker
    participant O as OpenBao
    participant SP as Spool (root)
    participant S as pocket-server
    N->>B: Dienst-Zugang github-oauth (Client-ID, Client-Secret, Konto-ID des Eigentümers)
    B->>O: Felder schreiben (KV v2)
    B->>B: Freigabe „ausliefern“ an dienst:pocket-server (bis Widerruf), Protokoll
    B->>SP: outbox/pocket-server--github-oauth (0600)
    SP->>S: /etc/pocket-concierge/credentials/pocket-server/github-oauth (0600, Dienstnutzer, nur Ziele aus PKB_DELIVER_TARGETS)
    S->>S: FileCredentialSource liest bei Änderung neu (PDC_GITHUB_CREDENTIAL_FILE), öffentlicher Eingang öffnet sich
```

Entziehen oder Löschen schreibt eine Entfernen-Marke; der Spool löscht die Datei, und der öffentliche Eingang ist wieder zu. Die Datei bleibt bei versiegeltem Tresor erhalten.

### Szenario O: Anfrage, Freigabe und Nutzung eines Geheimnisses

```mermaid
sequenceDiagram
    participant R as Rolle (pocket-secret)
    participant B as pocket-broker
    participant SP as Spool (root)
    participant C as Concierge
    actor N as Nutzer (Browser im Tailnet)
    participant O as OpenBao
    participant X as Externer Dienst
    R->>B: request bilderrahmen --zweck "Tagesbild hochladen" --dauer 30d (role.sock)
    B->>B: Identität rolle:<rolle> aus SO_PEERCRED + cgroup, höchstens 10 offen, Protokoll
    B-->>R: Anfrage #n offen (Exit-Code 0)
    B->>SP: notify: Hinweis ohne Geheimnis, Zweck als Angabe der Rolle
    SP->>C: pocket-inbox --from broker
    C-->>N: „Freigabe wartet auf /broker/“
    N->>B: /broker/: Freigeben (Rolle, Geheimnis, benutzen, 7 Tage) – Tailnet reicht
    B->>B: Freigabe speichern, Protokoll (tailnet:<login>)
    R->>B: http bilderrahmen PUT /api/push/v1/frames/{frame_id}/image --data-file bild.png
    B->>B: Freigabe gültig? keine Sperre? Methode und Pfad im Muster? Größe, Rate?
    B->>O: Wert lesen (AppRole-Token, nur im Speicher)
    B->>X: PUT https://<dienst>/… mit Authorization: Bearer <wert>, keine Weiterleitungen
    X-->>B: Status, Antwort
    B->>B: Wert, Kodierungen und Token-Präfix aus der Antwort entfernen, Protokoll mit Ziel und Ergebnis, ohne Wert
    B-->>R: Status, bereinigte Antwort
    N->>B: später: Entziehen oder „Alles sperren“
    R->>B: http …
    B-->>R: abgelehnt (Exit-Code 77), nichts gesendet
```

### Szenario P: Tresor nach Neustart entsperren

```mermaid
sequenceDiagram
    participant O as OpenBao (versiegelt)
    participant B as pocket-broker
    participant SP as Spool (root)
    participant C as Concierge
    participant R as Rolle
    actor N as Nutzer (Browser im Tailnet)
    B->>O: GET sys/seal-status
    O-->>B: sealed
    B->>SP: Hinweis „versiegelt seit …“ (einmal je Boot bzw. Episode)
    SP->>C: pocket-inbox --from broker
    C-->>N: Karte „Broker entsperren“
    R->>B: pocket-secret http …
    B-->>R: sealed (Exit-Code 75), mit --wait bis zu 30 min warten
    N->>B: /broker/ (Tailnet reicht), Unseal-Schlüssel aus dem Passwortmanager (POST, CSRF)
    B->>O: POST sys/unseal {key} (durchgereicht, nicht gespeichert, nicht protokolliert)
    alt richtiger Schlüssel
        O-->>B: sealed=false
        B->>O: AppRole-Login (role_id, secret_id aus dem systemd-Credential)
        O-->>B: Token (1 h, nur im Speicher)
        B->>SP: „Broker entsperrt“ → Concierge
    else 5 Fehlversuche in 15 min
        B->>B: Entsperren 15 min pausiert, Hinweis an den Concierge
    end
```

Am Terminal geht es auch: `sudo env BAO_ADDR=unix:///run/openbao/openbao.sock bao operator unseal`.

### Szenario Q: Privilegierte Aktion nach Härtung H1 (Spec 016)

```mermaid
sequenceDiagram
    participant R as Rolle (ohne sudo)
    participant B as pocket-broker
    participant H as pocket-privd (root, Socket-Aktivierung)
    participant SP as Spool (root)
    participant C as Concierge
    actor N as Nutzer (Browser im Tailnet)
    R->>B: pocket-priv request apt-install ripgrep --zweck "…" --wait 10m (role.sock, cgroup)
    B->>H: render(Aktion, Parameter)
    H->>H: Katalog, Parameter typisiert prüfen, argv bauen, kanonische Form, SHA-256
    H-->>B: argv, Klasse, Hash, Anzeige
    alt Zeitspanne für dieselbe Rolle und denselben Hash (nur dienst, lesen)
        B->>H: execute ohne neue Freigabe
    else
        B->>SP: Hinweis (Befehl, Rolle, Zweck als Daten) → Concierge
        C-->>N: „Privilegierte Aktion wartet“
        N->>B: sieht argv wörtlich, Klasse, Hash, Zweck, Freigabe einmalig oder Zeitspanne (Tailnet reicht)
        B->>H: execute(Aktion, Parameter, Hash)
    end
    H->>H: neu rendern, Hash vergleichen, Programme und Units root-eigen?
    H->>H: systemd-run (execve ohne Shell, feste Umgebung, cwd=/, Zeitlimit), Unit pocket-priv-*
    H-->>B: Exit-Code, Ausgabe (≤ 64 KB, bereinigt)
    B-->>R: Ergebnis bei --wait bzw. pocket-priv status, Protokoll ohne Ausgabe
```

Jede Abweichung in Aktion oder Parametern ergibt einen anderen Hash und damit eine neue Anfrage. Pakete, Netz, Firewall, System, Update und `raw` gibt es nur einmalig.

### Szenario Q2: `pocket-update` mit Freigabe (Spec 016)

```mermaid
sequenceDiagram
    participant R as Bau-Rolle
    participant U as pocket-update (root, per sudo-Allowlist)
    participant G as /opt/pocket-concierge (root-eigener Klon)
    participant B as pocket-broker
    actor N as Nutzer (Browser im Tailnet)
    participant H as pocket-privd
    R->>U: sudo pocket-update
    U->>G: git fetch, Unterschied HEAD..origin/main
    alt nur docs/, specs/, server/web/, README.md
        U->>G: checkout --detach <neu>, setup-host.sh
    else sonst (z. B. host/, server/*.py)
        U->>B: als Agent: pocket-priv request pocket-update <commit> --wait 15m
        B->>H: render: Commit auf origin/main? Commit-Liste, Diffstat, Pfade außerhalb der Positivliste, Hash
        N->>B: Commit-Liste und Diffstat lesen, Freigabe (nur einmalig)
        B->>H: execute(pocket-update, <commit>, Hash)
        H->>G: systemd-run --no-block: pocket-update --apply <commit> als Unit pocket-update-<commit>, dann setup-host.sh
        U-->>R: „freigegeben, läuft als Unit“ bzw. „NICHT eingespielt“ (abgelehnt, abgelaufen, Broker nicht erreichbar)
    end
```

Die Admin-Kennung spielt ohne Freigabe ein.
