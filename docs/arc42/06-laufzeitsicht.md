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

Umsetzung von Szenario F im POC ([Spec 007](../../specs/007-web-poc/spec.md)). Seit [Spec 008](../../specs/008-zugang-von-aussen/spec.md) nutzt die Web-UI eigene Pfade mit Sitzungs-Cookie statt `X-Token` (seit [Spec 011](../../specs/011-frontdoor/spec.md) unter `/concierge/api/…`); die Geräte-API bleibt wie gezeigt.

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

## Szenario I: Öffentlicher Eingang nur mit GitHub

[Spec 008](../../specs/008-zugang-von-aussen/spec.md), [Spec 015](../../specs/015-frontdoor-github-login/spec.md) mit Nachtrag vom 2026-11-30: Der Rechner hat kein Tailscale. Öffentlich gibt es nur die Anmeldung über GitHub (Ablauf Szenario N), kein Web-Passwort mehr (`POST /auth/login` antwortet 410). Seit [Spec 011](../../specs/011-frontdoor/spec.md) steht davor die Frontdoor (Szenario K).

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser ohne Tailscale)
    actor A as Angreifer
    participant T as tailscaled (Funnel :8443)
    participant S as pocket-server (öffentlicher Socket :8001)
    N->>T: GET https://<knoten>:8443/
    T->>S: + X-Forwarded-For, Tailscale-Funnel-Request, ohne Identität
    S->>S: Socket-Port = öffentlich → nur Web-UI-Zone, Identitäts-Kopfzeilen entfernt
    alt keine gültigen GitHub-Werte
        S-->>N: 404 für alles außer /login („nicht eingerichtet“), /auth/methods, Login-Skript und Style; /auth/check 401
    else GitHub eingerichtet
        S-->>N: Anmeldeseite „Mit GitHub anmelden“ (Szenario N)
        N->>S: nach dem Rückruf: Cookie __Host-pdc-pub (HttpOnly, Secure, SameSite=Strict, 7 Tage)
    end
    A->>S: POST /auth/login (Passwort raten)
    S-->>A: 410
    A->>S: GET /inbox, /health, /internal/cards (mit gefälschten Kopfzeilen)
    S-->>A: 404
    Note over N,S: Im Tailnet gibt es keine Anmeldung: die Tailscale-Identität aus PDC_ALLOWED_LOGINS reicht
```

## Szenario K: Seite über die Frontdoor

[Spec 011](../../specs/011-frontdoor/spec.md): Eine Rolle hat ihre Web-App mit `base: "/app/"` gebaut und per `pocket-site add app --static …/dist` angemeldet. Der Nutzer öffnet sie aus dem Internet.

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser)
    participant T as tailscaled (Funnel :8443)
    participant F as Frontdoor (nginx, öffentlich :8081)
    participant S as pocket-server (öffentlich :8001)
    participant D as Build-Ordner der Rolle
    N->>T: GET /app/
    T->>F: + X-Forwarded-For, ohne Identität
    F->>S: Unterauftrag GET /auth/check (Cookie, X-Original-Method, X-PDC-Zone: public)
    S-->>F: 401 (keine Sitzung)
    F-->>N: 302 /login?next=/app/
    N->>F: Anmeldung über GitHub (Szenario N)
    F->>S: weiter an :8001
    S-->>N: Set-Cookie __Host-pdc-pub (Path=/, gilt für alle Seiten)
    N->>F: GET /app/ (Cookie)
    F->>S: GET /auth/check
    S-->>F: 204
    F->>D: index.html lesen (alias, keine Symlinks, keine Dotfiles)
    F-->>N: 200, Cache-Control: no-store, HSTS, nosniff, frame-ancestors 'none'
    N->>F: GET /app/assets/x.js (Cookie)
    F->>S: GET /auth/check → 204
    F-->>N: 200, Cache-Control: private, no-cache
    N->>F: GET /internal/cards, /health, /inbox, /<tailnet-only>/
    F-->>N: 404
    Note over N,S: Abmelden (POST /auth/logout) löscht die Sitzung: jede weitere Prüfung ergibt 401, für alle Seiten
```

Im Tailnet entfällt die Anmeldung: `/auth/check` antwortet 204, sobald die Tailscale-Identität in `PDC_ALLOWED_LOGINS` steht. Lokale Dienste (`--upstream http://127.0.0.1:PORT`) laufen gleich, nur leitet die Frontdoor nach der Prüfung an den Dienst weiter, ohne die Sitzungs-Cookies, ungepuffert (SSE) und mit WebSocket-Upgrade; verändernde Anfragen nur aus derselben Herkunft.

## Szenario E: Tool-Aufruf mit Bestätigung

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

Seit [Spec 014](../../specs/014-profil-picpak/spec.md) zeichnet der Server eine Karte im Profil `picpak-400x300` als PNG. Hochladen kann eine Rolle oder ein Dienst über den Rechte-Broker (Spec 005, gebaut), ohne das Token zu sehen; der Upload-Dienst, der das automatisch tut, ist noch offen.

```mermaid
sequenceDiagram
    participant C as Concierge
    participant S as pocket-server
    participant U as Upload (Rolle oder Dienst, pocket-secret)
    participant B as pocket-broker
    participant D as Bilderrahmen-Dienst
    participant R as E-Ink-Rahmen 400×300
    C->>S: pocket-card: Tageskarte (layout day, bis zu 6 Termine und To-dos)
    U->>S: GET /internal/render/picpak?key=heute-<Datum> (localhost, Card-Token)
    S->>S: neueste Karte zum Schlüssel, picpak.py: 9 Listenzeilen, PNG 1 Bit
    S-->>U: image/png 400×300
    U->>B: http <rahmen> PUT /api/push/v1/frames/{frame_id}/image --data-file bild.png
    B->>D: PUT mit Bearer-Token aus OpenBao (nur beim Broker)
    D-->>R: Bild beim nächsten Abruf des Rahmens
```

**Stand:** Broker und `pocket-secret http` sind gebaut und gegen eine Attrappe des Bilderrahmen-Dienstes getestet. Offen ist der kleine Upload-Dienst (`dienst:<unit>`), der das PNG regelmäßig holt und nur bei geänderter Prüfsumme hochlädt. Ist der Tresor versiegelt, endet der Aufruf mit `sealed` (Exit-Code 75), der Dienst merkt sich nur das neueste Bild und lädt es nach dem Entsperren hoch (Szenario P).

Vorschau ohne Rahmen: `/concierge/?profile=picpak` zeigt dieselbe Karte im Browser, pixelgleich.

## Szenario N: Anmeldung über GitHub, eine Adresse auf 443 (Spec 015, gebaut)

[Spec 015](../../specs/015-frontdoor-github-login/spec.md). **Stand:** Der Ablauf ab `/auth/github/start` ist gebaut und seit dem Nachtrag vom 2026-11-30 der einzige Weg öffentlich (ohne gültige Zugangsdaten ist der öffentliche Eingang zu; Modi gibt es nicht mehr); nach dem Rückruf leitet eine kleine Seite der eigenen Herkunft weiter, damit das Cookie mit `SameSite=Strict` mitkommt. Eingang auf 443 und Zone aus Kopfzeilen sind gebaut (Teil B), aber nur mit dem Schalter `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443` aktiv, und nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung; sonst gelten die Listener aus Spec 011. Dann teilen sich Funnel und Serve Port 443; der Verteiler der Frontdoor erkennt die Zone an Kopfzeilen, die nur `tailscaled` setzt. Notzugang: Einmal-Link von `pocket-web-login emergency`, nur lokal über einen SSH-Tunnel. Angemeldet wird über eine OAuth App bei GitHub, zugelassen ist die Konto-ID des Eigentümers mit 2FA (weitere Konten: Spec 017). Im Tailnet antwortet `/auth/check` mit erlaubter Identität gleich 204; das Diagramm zeigt den öffentlichen Fall.

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser)
    participant T as tailscaled :443 (Serve + Funnel)
    participant F as Frontdoor (nginx)
    participant S as pocket-server
    participant G as GitHub
    N->>T: GET https://<maschine>.<tailnet>.ts.net/concierge/
    T->>F: löscht Tailscale-Kopfzeilen, setzt Funnel-Kennung oder Identität
    F->>F: Zone: Funnel-Kennung → öffentlich, sonst Login → Tailnet, sonst öffentlich
    F->>S: auth_request /auth/check (Socket der Zone)
    S-->>F: 401
    F-->>N: 302 /login?next=/concierge/
    N->>S: GET /auth/github/start
    S->>S: state, PKCE-Verifier, next speichern (10 min, Cookie)
    S-->>N: 302 github.com/login/oauth/authorize (client_id, redirect_uri, read:user, state, S256)
    N->>G: bestätigen (beim ersten Mal „Authorize“)
    G-->>N: 302 /auth/github/callback?code&state
    N->>S: GET /auth/github/callback
    S->>G: POST access_token (code, Secret, Verifier)
    S->>G: GET /user
    S->>G: DELETE /applications/{client_id}/token
    S->>S: id = erlaubte ID? two_factor_authentication = true?
    S-->>N: Sitzung der Zone (7 Tage), 302 next
```

Notzugang: `sudo pocket-web-login emergency` erzeugt einen Einmal-Link (10 Minuten, nur lokal über einen SSH-Tunnel, `http://localhost:8000/auth/emergency?t=…`).

## Szenario O: Anfrage und Freigabe eines Geheimnisses (Spec 005, gebaut)

```mermaid
sequenceDiagram
    participant R as Rolle (pocket-secret)
    participant B as pocket-broker
    participant C as Concierge
    actor N as Nutzer (Browser)
    participant O as OpenBao
    participant X as Externer Dienst
    R->>B: request <geheimnis> --zweck "…" --dauer 30d (role.sock)
    B->>B: Rolle aus SO_PEERCRED + cgroup, Anfrage speichern, Protokoll
    B-->>R: Anfrage #n offen
    B->>C: Spool → pocket-inbox: Hinweis ohne Geheimnis
    C-->>N: „Freigabe wartet auf /broker/“
    N->>B: /broker/ (Tailnet, Tailscale-Identität)
    N->>B: freigeben (Rolle, Geheimnis, benutzen, 7 Tage), Step-up über GitHub (Szenario T)
    B->>B: Freigabe speichern, Protokoll
    R->>B: http <geheimnis> PUT <pfad> --data-file datei
    B->>B: Freigabe, Ziel-Bindung, Limits prüfen
    B->>O: Wert lesen (AppRole-Token)
    B->>X: Request mit eingesetztem Token
    X-->>B: Status
    B-->>R: Status, Antwort ohne Token
```

## Szenario P: Tresor nach Neustart entsperren (Spec 005, gebaut)

```mermaid
sequenceDiagram
    participant O as OpenBao (versiegelt)
    participant B as pocket-broker
    participant W as Spool (pocket-broker spool, root)
    participant C as Concierge
    actor N as Nutzer (Browser)
    B->>O: GET sys/seal-status
    O-->>B: sealed
    B->>B: „versiegelt seit …“ (einmal je Boot bzw. Episode), Hinweis in den Spool
    W->>C: pocket-inbox --from broker: „Tresor versiegelt … Karte Broker entsperren“
    C-->>N: Karte „Broker entsperren“
    N->>B: /broker/ (Tailnet), Step-up über GitHub (Szenario T; geht auch versiegelt, die GitHub-Werte liegen bei pocket-server)
    N->>B: Unseal-Schlüssel (POST, CSRF)
    B->>O: POST sys/unseal {key} (durchgereicht, nicht gespeichert)
    O-->>B: sealed=false
    B->>O: AppRole-Login (role_id, secret_id aus systemd-Credential)
    O-->>B: Token (1 h, nur im Speicher)
    W->>C: „Broker entsperrt“ (über den Spool)
```

Rollen bekommen bis dahin sofort `sealed` (Exit-Code 75); mit `--wait` warten sie höchstens 30 Minuten.

## Szenario T: Step-up über GitHub (Nachtrag Spec 015, Erratum Spec 005 und 016, gebaut)

Ändernde Aktionen im Broker (Initialisieren, Entsperren, Geheimnis eintragen oder löschen, Freigeben, Verlängern, Sperre aufheben, privilegierte Aktionen) brauchen eine frische Anmeldung über GitHub statt eines Passkeys. Ansehen, Ablehnen, Entziehen und „Alles sperren“ gehen ohne.

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser im Tailnet)
    participant B as pocket-broker (/broker/)
    participant S as pocket-server
    participant G as GitHub
    N->>B: POST /broker/api/stepup/github
    B-->>N: Kennung (an die Broker-Sitzung gebunden), URL /auth/github/start?stepup=<kennung>&next=/broker/
    N->>S: GET /auth/github/start?stepup=…
    S-->>N: 302 GitHub (state, PKCE)
    N->>G: anmelden bzw. bestätigen
    G-->>N: 302 /auth/github/callback (dieselbe Rückruf-Adresse)
    N->>S: GET /auth/github/callback
    S->>G: Token, /user, Token widerrufen
    S->>S: Eigentümerkonto? two_factor_authentication = true? → Anmeldung zur Kennung vermerken
    S-->>N: Seite mit Rücksprung nach https://<host von PDC_WEB_ORIGIN>/broker/?bestaetigt=github
    N->>B: POST /broker/api/stepup/github/check
    B->>S: GET /internal/github-stepup?nonce=<kennung> (lokal, PKB_SERVER_URL)
    S-->>B: confirmed {Konto, Zeit} (höchstens 5 Minuten alt)
    B->>B: Bestätigung bis 5 Minuten nach der GitHub-Anmeldung, Protokoll „step-up GitHub“
    N->>B: z. B. Freigeben, Entsperren (mehrere Aktionen in diesem Fenster)
```

## Szenario R: Ersteinrichtung des Brokers mit einfacher Bestätigung (Spec 005, mit Erratum, gebaut)

Henne-Ei: Der zweite Faktor ist GitHub, die GitHub-Werte trägt man aber erst im Broker ein. Solange pocket-server ausdrücklich „GitHub nicht eingerichtet“ meldet (`ready=false`; keine Antwort gilt als zu), gibt es im Tailnet eine einfache Bestätigung ohne zweiten Faktor, mit Härtung H1 nur mit Einmal-Code vom Terminal. Sobald GitHub gilt, ist sie automatisch zu.

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser im Tailnet)
    participant F as Frontdoor
    participant B as pocket-broker
    participant S as pocket-server
    participant O as OpenBao (uninitialisiert)
    participant SP as Spool (root)
    N->>F: /broker/ (Tailscale-Login aus Allowlist, keine Web-Sitzung)
    F->>B: web.sock, X-PDC-Zone tailnet
    B->>S: GET /internal/github-stepup
    S-->>B: ready=false
    B-->>N: Status setup_open, Knopf „Einfach bestätigen“
    opt Härtung H1
        N->>N: sudo pocket-broker setup-code (Admin-Kennung, 15 min)
    end
    N->>B: POST /broker/api/stepup/simple (mit H1: Einmal-Code)
    B->>B: Bestätigung 5 min, Protokoll „einfache Bestätigung ohne zweiten Faktor“
    N->>B: OpenBao initialisieren
    B->>O: sys/init (1 von 1), sys/unseal, KV v2, Audit, AppRole, Policy
    B->>O: auth/token/revoke-self (Root-Token weg)
    B->>SP: AppRole → systemd-creds encrypt → /etc/credstore.encrypted/
    B-->>N: Unseal-Schlüssel genau einmal (no-store)
    N->>N: Passwortmanager und Papier; zur Kontrolle erneut einfügen
    N->>B: Dienst-Zugang github-oauth eintragen (Szenario S)
    S->>S: Credential-Datei da → ready=true
    Note over B,S: ab jetzt nur noch Step-up über GitHub (Szenario T); die einfache Bestätigung ist zu
```

## Szenario S: Systemdienst-Freigabe (GitHub-Anmeldung für pocket-server, Spec 005 und Spec 015 Teil B gebaut)

```mermaid
sequenceDiagram
    actor N as Nutzer (Browser)
    participant B as pocket-broker
    participant O as OpenBao
    participant SP as Spool (root)
    participant S as pocket-server
    N->>B: Dienst-Zugang github-oauth (Client-ID, Secret, Konto-ID), in der Ersteinrichtung mit einfacher Bestätigung (Szenario R), später Step-up über GitHub
    B->>O: Felder schreiben
    B->>B: Freigabe „ausliefern“ an dienst:pocket-server (bis Widerruf), Protokoll
    B->>SP: outbox/pocket-server--github-oauth (0600)
    SP->>S: /etc/pocket-concierge/credentials/pocket-server/github-oauth (0600, Dienstnutzer)
    S->>S: FileCredentialSource liest bei Änderung neu (PDC_GITHUB_CREDENTIAL_FILE)
```

Entziehen oder Löschen schreibt eine Entfernen-Marke; der Spool löscht die Datei.

## Szenario Q: Privilegierte Aktion nach Härtung H1 (Spec 016, gebaut, standardmäßig aus)

```mermaid
sequenceDiagram
    participant R as Rolle (ohne sudo)
    participant B as pocket-broker
    participant C as Concierge (Inbox)
    actor N as Nutzer (Browser, /broker/)
    participant H as pocket-privd (root, Socket-Aktivierung)
    R->>B: pocket-priv request apt-install ripgrep --zweck "…" --wait 10m (role.sock, cgroup)
    B->>H: render(Aktion, Parameter)
    H->>H: Katalog, Parameter typisiert prüfen (keine Leerzeichen, keine Shell-Zeichen), argv, kanonische Form, SHA-256
    H-->>B: argv, Hash, Anzeige
    B->>C: Hinweis über den Spool (Befehl, Rolle, Zweck als Daten)
    N->>B: sieht argv wörtlich, Klasse, Hash, Zweck; Step-up über GitHub (Szenario T), Freigabe an Anfrage, Hash, Art, Dauer gebunden
    B->>H: execute(Aktion, Parameter, Hash)
    H->>H: neu rendern, Hash vergleichen, Laufzeitprüfung, systemd-run (execve, feste Umgebung, cwd=/, Zeitlimit)
    H-->>B: Exit-Code, Ausgabe (≤ 64 KB, bereinigt)
    B-->>R: Ergebnis bei --wait bzw. pocket-priv status; Protokoll ohne Ausgabe
```

Zeitspanne (nur Klassen Dienst und Lesen): Eine weitere Anfrage derselben Rolle mit demselben Hash läuft ohne neue Freigabe; jede Abweichung in Aktion oder Parametern ergibt einen anderen Hash und eine neue Anfrage.

## Szenario Q2: `pocket-update` mit Freigabe (Spec 016, gebaut, standardmäßig aus)

```mermaid
sequenceDiagram
    participant R as Bau-Rolle
    participant U as pocket-update (root, per sudo-Allowlist)
    participant G as /opt/pocket-concierge (root-eigener Klon)
    participant B as pocket-broker
    actor N as Nutzer
    participant H as pocket-privd
    R->>U: sudo pocket-update
    U->>G: git fetch; Unterschied HEAD..origin/main
    alt nur docs/, specs/, server/web/, README.md
        U->>G: checkout --detach <neu>; setup-host.sh
    else sonst (z. B. host/)
        U->>B: als Agent: pocket-priv request pocket-update <commit> --wait 15m
        B->>H: render: Commit auf origin/main? Commit-Liste, Diffstat, Pfade außerhalb der Positivliste
        N->>B: Freigabe mit Step-up über GitHub (nur einmalig)
        B->>H: execute(pocket-update, <commit>, Hash)
        H->>G: systemd-run --no-block pocket-update --apply <commit>: genau dieser Commit, dann setup-host.sh
        U-->>R: „freigegeben, läuft als Unit“ bzw. „NICHT eingespielt“ (Zeit abgelaufen, abgelehnt, Broker nicht erreichbar)
    end
```
