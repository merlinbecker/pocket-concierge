# 8. Querschnittliche Konzepte

> Teil der [Architektur nach arc42](README.md).

## Generische Ansicht

Der Agent beschreibt Ausgaben geräteunabhängig: Titel, eine Kernaussage, optionale Details, auswählbare nächste Schritte, Tagesthemen. Jedes Gerät meldet bei der Registrierung seine Fähigkeiten (Eingabe: Sprache, Text, Auswahl; Ausgabe: HTML, 1-Bit-Karte, Kurztext, Bild). Der passende Adapter kürzt und rendert. Der Playdate nutzt dafür die [Karten-DSL](../karten-dsl.md).

Im POC prüft und kürzt ein Adapter jede Karte nach den Grenzen der DSL (`server/cards.py`); gezeichnet wird in **Kartenprofilen** (Spec 014, ADR 36):

| Profil | Gerät | Darstellung |
| --- | --- | --- |
| `playdate-400x240` | Web-UI, Playdate, später G1 | 1 Bit, bedienbar (Aktionen, Fokus, Overlay); Client zeichnet |
| `picpak-400x300` | E-Ink-Bilderrahmen (PicPak bzw. open-picpak) | 1 Bit, reine Darstellung; der Server zeichnet ein PNG (`server/picpak.py`), die Web-UI zeigt eine Vorschau |

Ein Profil legt Größe, Bedienung und die Zahl der Listenzeilen in Layout-Karten fest; die Karte und ihre Daten sind für alle Profile gleich. Der Server behält deshalb so viele Einträge, wie das größte Profil zeigt (6 je Liste), und jedes Profil zählt, was es nicht zeigt, zu „+n weitere“. Zwei Renderer zeichnen dasselbe Profil (Web für die Vorschau, Python für das Bild); sie bleiben pixelgleich, weil beide in der CI dieselben Referenzbilder treffen müssen (`server/tests/fixtures/picpak/`). Weitere Adapter (Kurztext für die Brille, HTML für das Dashboard) und die Herabstufung je Geräteversion folgen mit Spec 004 und 006.

Antwort-Vorlagen: Jede Karte trägt nächste Schritte passend zum Kontext als `choices` (z. B. „Erinnere mich morgen“, „Erledigt“, „Später“), To-dos als `checklist`. Auswahl und Abhaken gehen als Interaktion an den Concierge zurück; Abhaken erscheint sofort als „vorgemerkt“.

Darstellung (Spec 012, ADR 34): Die Karte gehört dem Inhalt. `choices` und das Abhaken des fokussierten Checklisten-Eintrags sind **Aktionen**, die erst A als Overlay im 1-Bit-Stil einblendet (↑↓ wählen, A bestätigen, B schließen). Die Web-UI skaliert die Karte auf die größte freie 5:3-Fläche, ganzzahlig, wenn das höchstens 15 % Größe kostet, sonst stufenlos mit nächstem Nachbarn; der Rahmen ist ein dünner grauer Ring mit Schatten.

Layout-Karten (Spec 013, ADR 35, DSL 1.3): Für wiederkehrende Karten mit fester Gestalt (Tageskarte „Heute“, Ergebniskarte am Abend) liefert der Agent nur Daten (`layout` + `day`), der Server kürzt sie und rechnet den Kalender, der Renderer gestaltet. Damit sieht die Tageskarte immer gleich aus und der Agent muss keinen Platz planen. Ältere Clients bekommen dieselbe Karte mit Rückfall-`elements`; `v` bleibt 1.

## Tilemap und Schrift als Assets

Grafik ist Daten, nicht Code (Spec 010). Tiles und Schrift liegen als Dateien im Playdate-Format unter `assets/`: Bildtabellen `<name>-table-<b>-<h>.png` (1 Bit, Zelle n ab 1, links nach rechts, oben nach unten) und für Schriften eine `.fnt`-Textdatei mit Zeichen und Breiten in Zellreihenfolge. Dieselben Dateien sollen Web-UI, Playdate (nativ über `imagetable` und `font`) und später die Brille nutzen.

- **Quelle der Wahrheit** ist die PNG; geändert wird im Pixel-Editor, geprüft mit `tools/tilemap/check.py` (auch in der CI), angesehen mit `preview.py`.
- **Farben**: gesetzt = deckend schwarz; weiß oder durchsichtig = leer. Die erzeugten Dateien sind 1-Bit-Graustufen mit durchsichtigem Weiß, damit der Playdate sie ohne Kasten über jeden Grund zeichnet.
- **Web**: Der Renderer lädt die Dateien nach der Anmeldung von `/concierge/gfx/…`, macht daraus Bitmasken und je Farbe einen Atlas und kopiert Zellen pixelgenau. Neue Versionen sind nach dem Neuladen sichtbar (ETag, `no-cache`), ohne Neustart des Servers.
- **Meta-Tiles**: Gruppen benachbarter Zellen, die zusammen gezeichnet werden, z. B. große Ziffern 2×3 Zellen (24×48 aus der fetten Schrift) und die Schrägkante des Datumsblocks 1×4 (Spec 013); beschrieben in `std.json` unter `meta`.
- **Invertieren** heißt immer Umfärben beim Zeichnen (Atlas je Farbe), nie eine eigene invertierte Schrift oder Tile-Kopie; so bleibt die Schrift bei zwei Varianten (normal, fett).
- **Text**: Monospace 8×16, Zeilenhöhe 18; `*fett*` = fette Variante, `_kursiv_` = unterstrichen; unbekannte Zeichen ohne Akzent oder als Ersatzzeichen.
- **Lizenz**: Startschrift aus Terminus Font (SIL OFL 1.1) mit eigenem Namen `pocket-8x16`, weil „Terminus Font“ ein reservierter Name ist; Lizenztext liegt neben den Dateien.

## Anpassbarkeit

| Erweiterungspunkt | Wo | Beispiel |
| --- | --- | --- |
| Neues Gerät | Ausgabe-Adapter im Gateway, Eintrag in der Registry | E-Ink-Display, andere Brille |
| Neues Tool | Im Broker anmelden, Regel setzen | Kalender, To-do-Dienst |
| Neuer Anwendungsfall | Subagent oder Skill im privaten Agent-Workspace | Haushaltsbuch, Lernplan |
| Neue Icons oder Glyphen | PNG unter `assets/` im Pixel-Editor ändern, `tools/tilemap/check.py` | eigenes Icon in Zelle 23 |
| Andere Transkription | Provider-Konfiguration (`PDC_STT`, `server/stt.py`) | Whisper lokal, Voxtral |
| Weitere Instanz | Pulumi-Stack mit eigenen Parametern | getrennte Instanzen |

## Rollen und Sitzungen

Der Agent läuft als mehrere Rollen in getrennten Claude-Code-Sitzungen, jede mit eigenem Arbeitsverzeichnis, eigener `CLAUDE.md` und eigener Inbox. Rollen kommunizieren nur über Inboxen. systemd und tmux halten die Sitzungen am Laufen und setzen sie nach einem Neustart fort. Details: [`rollen.md`](../rollen.md).

| Rollentyp | Aufgabe | Zugänge |
| --- | --- | --- |
| Concierge | Annehmen, ordnen, verteilen, Lagebild, Ausgaben für Geräte | keine externen |
| Bauen | Software-Projekte in Git-Repos, mehrere gleichzeitig; baut auch Pocket Concierge weiter | `git`/`gh` mit fine-grained PAT für freigegebene Repos |
| Wissen | Notizen aufnehmen, verknüpfen, verdichten, wiederfinden | Git-Zugang zum Notiz-Repo |
| Allgemein | frei beschreibbar | nach Bedarf |

Rollennamen wählt jede Instanz selbst (`POCKET_CONCIERGE_ROLES`), den Typ legt `POCKET_CONCIERGE_ROLE_TYPES` fest. Der Nutzer spricht unterwegs mit dem Concierge und für gezielte Arbeit direkt mit einer Rolle.

```mermaid
flowchart LR
    N[Nutzer] -->|unterwegs| C[Concierge]
    N -.->|gezielte Arbeit| B
    C -->|inbox| B[Bau-Rolle]
    C -->|inbox| W[Wissens-Rolle]
    B & W -->|inbox| C
    B -.->|Frage| W
    B --> GH[(GitHub-Repos)]
    W --> NR[(Notiz-Repo)]
```

## Gedächtnis

Jede Rolle hält ihr Wissen in Dateien in ihrem Arbeitsverzeichnis, nicht nur im Gesprächsverlauf. Der Concierge führt `ich.md` (über den Nutzer), `todos.md`, `lagebild.md` und ein Tagebuch. Sein Verzeichnis ist ein **eigenes privates Git-Repo**, das er selbst committet und pusht – nach größeren Änderungen und spätestens in der Nachtwartung. So gibt es Verlauf und eine Sicherung außerhalb des Servers. Was nur lokal bleiben soll, liegt in `lokal/` und wird nie committet. Persönliche Inhalte liegen nie im öffentlichen Pocket-Concierge-Repo.

**To-dos und Erinnerungen** (Spec 005, Spec 009): `todos.md` ist die einzige Quelle der Wahrheit für Vorhaben, es gibt keine To-do-App und keinen To-do-Dienst. Eine Erinnerung ist nur der Wecker dazu (Zeitpunkt, kurzer Text, optional Verweis auf das To-do), weil das Modell nicht von selbst aufwacht. Ein Timer außerhalb des Modells legt fällige Erinnerungen als dringenden Auftrag in die Inbox; bei Quota-Pause oder ohne Übernahme nach 10 Minuten schickt er selbst eine Karte. Antworten auf Erinnerungskarten wirken ohne Modell; der Concierge zieht `todos.md` danach nach.

## Zeitzone

Der Server läuft in UTC, der Nutzer denkt in Ortszeit. Alle Zeitangaben des Nutzers und der Rollen (Erinnerungen) gelten in `POCKET_CONCIERGE_TZ` (Standard `Europe/Berlin`); gespeichert wird ein eindeutiger Zeitpunkt (Epoch) plus die geplante Ortszeit, damit Wiederholungen über Sommerzeit-Umstellungen bei derselben Uhrzeit bleiben. Zeitangaben in einer Sommerzeit-Lücke gelten um die Länge der Lücke später. Die Uhrzeiten des Wartungsfensters (Spec 001) sind weiterhin Serverzeit.

## Audioformat (Playdate)

- Aufnahme: 44,1 kHz, 8 Bit mono im Playdate-Sample.
- Upload: jedes 5. Sample, also ca. 8,8 kHz, 8 Bit unsigned, roh (ca. 8,8 KB/s).
- Chunkgröße: 8 KB.
- Server: wandelt zu 16-Bit-WAV, Whisper rechnet auf 16 kHz um.
- Später optional: Tiefpass vor dem Downsampling und IMA-ADPCM in C.

## Agent-Anweisung

Der System-Prompt liegt nicht im Repo, sondern in einer Datei, auf die `PDC_AGENT_PROMPT` zeigt. Eine Beispielanweisung liegt in `server/agent_prompt.example.md`.

## Sicherheit

- Gerätetoken im Header `X-Token`, pro Gerät widerrufbar (im POC ein Token für alle Geräte).
- POC-Zugang: Server nur an 127.0.0.1. Ins Tailnet per `tailscale serve` (privater Socket); Login aus `Tailscale-User-Login` muss in `PDC_ALLOWED_LOGINS` stehen, leere Liste sperrt alles. Die Kopfzeile ist vertrauenswürdig, weil `tailscale serve` sie selbst setzt und gefälschte Werte entfernt und niemand außer Prozessen auf dem Host den Server direkt erreicht.
- **Drei Zonen** ([Spec 008](../../specs/008-zugang-von-aussen/spec.md)): Web-UI (Startseite, `/login`, `/auth/*`, `/concierge/*`; bis Spec 011 `/web/*`), Geräte-API (Gerätetoken, nur Tailnet), Intern (`/health`, `/internal/*`, nur localhost). Der öffentliche Eingang (Funnel) erreicht nur die Web-UI; alles andere antwortet 404. Welcher Eingang es war, entscheidet der **lokale Socket-Port**, den kein Client setzen kann, nicht eine Kopfzeile; `Tailscale-Funnel-Request` zählt zusätzlich als „öffentlich“. Im öffentlichen Eingang werden `Tailscale-User-*` entfernt; dort gilt nur die Anmeldung über GitHub.
- **Zugang je Zone** (Nachtrag zu [Spec 015](../../specs/015-frontdoor-github-login/spec.md) vom 2026-11-30, ADR 45): **Tailnet** ohne Anmeldung, die Tailscale-Identität aus `PDC_ALLOWED_LOGINS` reicht für alle Seiten der Frontdoor einschließlich `/broker/` (`/auth/check` 204 ohne Web-Sitzung). **Öffentlich** nur GitHub-OAuth; ohne gültige GitHub-Werte ist der Eingang zu (404 außer `/login` mit „nicht eingerichtet“, `/auth/methods`, Login-Skript und Style; `/auth/check` 401). Ein Web-Passwort gibt es nicht mehr: `PDC_WEB_PASSWORD_HASH` und `PDC_WEB_LOGIN_MODE` werden ignoriert, alte Passwort-Sitzungen gelöscht, `POST /auth/login` antwortet 410 (früher Passwort-Login mit argon2id, ADR 29, abgelöst). Zugang bzw. Sitzung ersetzen in der Web-UI das Gerätetoken.
- **Sitzung** (öffentlich, lokal): Cookie `__Host-pdc-pub` bzw. `__Host-pdc-local` (HttpOnly, Secure, SameSite=Strict), serverseitig in SQLite nur als SHA-256, nach GitHub-Anmeldung 7 Tage fest, an die Konto-ID gebunden; Abmelden und `pocket-web-login logout-all` widerrufen. **CSRF**: `Sec-Fetch-Site`/`Origin` müssen passen, dazu die Kopfzeile `X-PDC-CSRF` mit einem Token, das aus der Sitzung abgeleitet bzw. im Tailnet per HMAC (Schlüssel in SQLite) an die Tailscale-Identität gebunden ist. Die Web-UI sendet `no-store`, `X-Frame-Options: DENY` und eine strenge CSP.
- **Bremse**: je Quelle (öffentlich die von Tailscale gemeldete Absenderadresse aus `X-Forwarded-For`, IPv6 je /64) für Fehlversuche bei Rückruf und Notzugang, Sperre verdoppelt bis 24 h. Seit es kein Passwort mehr gibt, ist sie nur noch zweite Linie; das Raten übernimmt GitHub. Protokoll ohne Code, Token oder Cookie.
- **Frontdoor mit gemeinsamem Zugang** ([Spec 011](../../specs/011-frontdoor/spec.md)): Alle Webseiten liegen unter Unterpfaden einer Adresse hinter nginx. Vor jeder Seite fragt nginx per `auth_request` `/auth/check`; ohne 2xx wird nichts ausgeliefert (fail-closed, auch wenn pocket-server nicht läuft). Ein Cookie mit `Path=/` gilt für alle Seiten der Zone, Abmelden für alle. Die **Zone hängt am Listener**: Der öffentliche Eingang der Frontdoor spricht nur mit dem öffentlichen Socket von pocket-server, der Tailnet-Eingang nur mit dem privaten; die Kopfzeile `X-PDC-Zone` setzt die Frontdoor selbst (überschreibt Werte von außen) und kann höchstens herabstufen. Öffentlich entfernt sie `Tailscale-User-*`. Lokale Dienste bekommen die Sitzungs-Cookies nicht; verändernde Anfragen an sie nur aus derselben Herkunft. Statische Seiten: nur GET/HEAD, ohne Verzeichnisliste, ohne Dotfiles, ohne Symlinks unterhalb des Ordners, Ziel nur unterhalb des Homes des Pocket-Benutzers und nicht in versteckten Ordnern; `Cache-Control: private, no-cache`, `index.html` `no-store`. Kopfzeilen: `nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`/`frame-ancestors 'none'`, öffentlich HSTS. Protokoll ohne Query-String, Cookies und Adressen. Alle Seiten teilen sich eine Herkunft (siehe Risiken).
- Karten des Concierge kommen über `pocket-card` mit eigenem Karten-Token, nur von localhost.
- Erinnerungstexte stehen nur in den Zustandsdateien, im Auftrag an den Concierge und auf Karten, nie im Systemjournal (dort nur Kennung und Zeitpunkte) und nie im Repo. Werte `remind:…` aus Interaktionen prüft der Server per regulärem Ausdruck und übergibt sie ohne Shell an `pocket-remind`.
- Keys von Drittanbietern (Mistral) nur in `/etc/pocket-concierge/server.env` (root), nie in Logs, Karten oder Fehlermeldungen. Audio geht nur an Mistral, wenn `PDC_STT=voxtral` gesetzt ist.
- V2 nur über HTTPS, Port 443, Rate-Limit am Reverse Proxy. Für die öffentliche Web-UI gilt nur die Anmeldung über GitHub (ADR 45; früher Passwort-Login nach ADR 29, abgelöst).
- Externe Tokens nur im Broker; die Werte liegen in OpenBao hinter dem Broker (gebaut, siehe unten). Der Agent bzw. Agent-Container enthält keine Zugangsdaten.
- Eingebaute Werkzeuge von Claude Code (Shell, Dateien) laufen nicht über den Broker; sie werden über `settings.json` und Netzwerkregeln eingeschränkt.
- Instanzen strikt trennen. Keine dienstlichen Daten in einer privaten Instanz.

### Rechte-Broker und OpenBao (MVP gebaut), GitHub-Login und Härtung H1 (gebaut, standardmäßig aus)

Quellen: [Spec 005](../../specs/005-rechte-broker/spec.md) mit [research.md](../../specs/005-rechte-broker/research.md), [Spec 015](../../specs/015-frontdoor-github-login/spec.md), [Spec 016](../../specs/016-haertung-h1/spec.md).

- **Bedrohungsmodell ehrlich:** Standard (H0) laufen alle Rollen unter dem Admin-Nutzer mit `sudo NOPASSWD:ALL`. Der Broker schützt dann gegen Versehen, Prompt-Injection, Angreifer aus dem Internet und Abzug von Platte oder Snapshot, **nicht** gegen eine kompromittierte Rolle mit Shell. Erst mit H1 (Rollen ohne allgemeines sudo, eigene Admin-Kennung; gebaut, Schalter `POCKET_CONCIERGE_HARDENING=1`) wird die eigene Kennung des Brokers zur Grenze. H2 (eigener Unix-Nutzer je Rolle) ist nicht geplant. root auf dem laufenden Host bleibt außerhalb des Schutzes.
- **Geheimnisse nur benutzen, nicht sehen:** Rollen fragen mit Zweck an, der Nutzer gibt je Rolle, Geheimnis, Nutzungsart und Dauer frei; der Broker führt HTTP-Requests selbst aus (Ziel-Bindung an Host, Methode, Pfad; keine Weiterleitungen; Token aus Antworten entfernt). Protokoll verkettet, ohne Werte.
- **Tresor (gebaut):** OpenBao unter eigener Kennung, nur Unix-Socket für den Broker, nach jedem Neustart versiegelt (Shamir 1 von 1, Schlüssel nur beim Nutzer). Einrichtung auf `/broker/`: Schlüssel genau einmal angezeigt, Root-Token nur einmal benutzt und widerrufen, Broker per AppRole mit minimaler Policy (Credential verschlüsselt per `systemd-creds`). Entsperren auf `/broker/` nach Step-up über GitHub (geht auch versiegelt, weil die GitHub-Werte als Credential-Datei bei pocket-server liegen); der Wert wird nur durchgereicht, Bremse 5 Versuche je 15 Minuten. Versiegelt heißt: Nutzung scheitert sofort mit `sealed` (Exit-Code 75), Hinweis an den Concierge einmal je Boot bzw. Episode, Karte „Broker entsperren“. Installation nur mit gültiger GPG-Signatur und festgelegter SHA-256.
- **Step-up über GitHub (gebaut, ADR 46):** Ändernde Aktionen (OpenBao initialisieren, Entsperren, Geheimnis eintragen oder löschen, Freigeben, Verlängern, Sperre aufheben, privilegierte Aktionen) brauchen eine frische GitHub-Anmeldung über pocket-server: Kennung vom Broker, `/auth/github/start?stepup=…`, Rückfrage des Brokers über `GET /internal/github-stepup` (lokal). Nur das Eigentümerkonto, `two_factor_authentication` muss `true` sein (auch bei `PDC_GITHUB_REQUIRE_2FA=0`), höchstens 5 Minuten alt; die Bestätigung gilt bis 5 Minuten nach der Anmeldung für mehrere Aktionen. Ansehen, Ablehnen, Entziehen und „Alles sperren“ schränken nur ein und brauchen keinen Step-up. Passkeys (WebAuthn) entfallen; die Tabelle wird beim Start gelöscht (Protokoll „passkeys-entfallen“).
- **Ersteinrichtung (Henne-Ei, gebaut):** Solange pocket-server ausdrücklich keine gültigen GitHub-Werte meldet (`ready=false`; keine Antwort gilt als zu), gibt es im Tailnet eine einfache Bestätigung ohne zweiten Faktor, im Protokoll vermerkt; mit H1 nur zusätzlich mit Einmal-Code `sudo pocket-broker setup-code` (Admin-Kennung, 15 min). Sobald GitHub gilt, ist sie automatisch zu. Status: `github_ready`, `setup_open`.
- **Systemdienst-Freigaben (gebaut):** Einziger Weg, auf dem Klartext den Broker verlässt: als Credential-Datei 0600 für genau einen Dienstnutzer aus `PKB_DELIVER_TARGETS`, zugestellt vom root-Spool. Nie an Rollen.
- **Grenze ohne H1:** Rollen-Kennung mit sudo kann Broker-Daten, AppRole, ausgelieferte Dateien und den Speicher des entsperrten Tresors lesen; die Sockets sind 0666 und die Frontdoor-Kopfzeilen lokal fälschbar. Mit dem Wegfall der Passkeys gibt es keinen Faktor mehr, den eine Rolle mit Shell sicher nicht fälschen kann: pocket-server, der die GitHub-Bestätigung vermerkt, läuft unter der Kennung der Rollen (Kapitel 11).
- **Mit H1:** Die Frontdoor läuft unter eigener Kennung (Rollen können nginx weder beenden noch seinen Port übernehmen und so keine Broker-Seite vortäuschen); der Web-Socket des Brokers nimmt nur Verbindungen aus der cgroup der Frontdoor an; die einfache Bestätigung der Ersteinrichtung braucht einen Einmal-Code vom Terminal der Admin-Kennung; Admin-Endpunkte des Rollen-Sockets (außer „Alles sperren“) nur für root außerhalb einer Rolle. Gefälschte Frontdoor-Kopfzeilen über `127.0.0.1:8080` erlauben einer Rolle weiter das **Lesen** von `/broker/`. Eine Freigabe bräuchte zusätzlich eine gefälschte GitHub-Bestätigung; da pocket-server auch mit H1 unter der Agenten-Kennung läuft, ist das nicht ausgeschlossen (Kapitel 11, Kapitel 13).
- **Faktoren und ihre Aufgaben** (ADR 45, 46): Tailscale-Identität mit Allowlist im Tailnet (einziger Zugang dort, `/broker/` gibt es nur dort), GitHub-Anmeldung öffentlich (hält das Internet fern) und frische GitHub-Anmeldung als Step-up im Broker (Eigentümerkonto mit 2FA, höchstens 5 Minuten). GitHub ist damit der einzige zweite Faktor; ein übernommenes GitHub-Konto samt Tailnet-Gerät reicht für Freigaben. Ablehnen, Entziehen und „Alles sperren“ brauchen keinen Step-up. (Früher: Frontdoor-Login mit Passwort oder GitHub plus Passkey-Step-up, abgelöst.)
- **Zonen auf einem Port:** Mit Funnel auf 443 bedient ein Handler Tailnet und Internet. Die Zone kommt aus `Tailscale-Funnel-Request` bzw. `Tailscale-User-Login`, die `tailscaled` eingehend immer löscht (auch mit `_`) und selbst setzt; ohne eindeutige Tailnet-Identität gilt „öffentlich“. Die Frontdoor proxyt je Zone an den passenden Socket von pocket-server, dessen Port-Prüfung als zweite Linie bleibt.
- **GitHub-Login (gebaut):** OAuth App, `read:user`, `state` und PKCE (`S256`), Vergleich der numerischen Konto-ID, `two_factor_authentication` muss `true` sein (fehlt das Feld: immer abgelehnt), Token sofort widerrufen, nie gespeichert oder protokolliert; `redirect_uri` aus `PDC_WEB_ORIGIN`, nie aus `Host`; Rücksprungziele nur eigene Pfade; Sitzung 7 Tage, gebunden an die Konto-ID. Einziger Weg öffentlich; ohne gültige Zugangsdaten ist der öffentliche Eingang zu, Funnel bleibt trotzdem auf 8443 (stabile Rückruf-Adresse). Zugangsdaten über eine austauschbare Quelle (Credential-Datei vom Broker, daneben die Kontenliste `github-accounts` aus Spec 017), nie per SSH oder in der Umgebung. Notzugang: Einmal-Link vom Terminal (nur als SHA-256 gespeichert, 10 min, einmal), nur lokal über einen SSH-Tunnel. Öffentlicher Eingang auf 443 nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung (dauerhaft in pocket-server, `/health` `web.github.probed`); Funnel auf die Frontdoor nur, wenn deren aktive Konfiguration den Verteiler mit Zonenerkennung hat (`funnel_risky`).
- **Härtungsstufen:** H0 (Standard), H1 (gebaut, standardmäßig aus: Rollen ohne allgemeines sudo, Admin-Kennung für den Menschen, Aktivierung nur nach bestätigtem Login der Admin-Kennung, Rückweg `pocket-hardening off`), H2 (eigener Unix-Nutzer je Rolle, nicht geplant).
- **Privilegierte Aktionen mit H1 (gebaut):** Allowlist weniger Befehle per sudoers mit festen Argumenten (keine `*`, `""` für „keine Argumente“, einzige Ausnahme der prüfende Wrapper `pocket-site`); alles andere als Anfrage an den Broker. Der Katalog liegt nur im root-Helfer, der argv selbst baut und die kanonische Form hasht; der Broker zeigt sie wörtlich. Freigabe mit **Step-up über GitHub** (Freigabe an Anfrage, Hash, Art und Dauer gebunden), Zeitspanne nur für exakt dieselbe Aktion derselben Rolle und nur für Dienste und Lesen; Pakete, Netz, Firewall, System, Update und freie Befehle nur einmalig. Ausführung per `systemd-run` ohne Shell, feste Umgebung, `cwd=/`, Zeitlimit, Ausgabe ≤ 64 KB ohne Steuerzeichen und bekannte Token-Muster; Parameter nur aus `[A-Za-z0-9@%+=:,./_-]`.
- **`pocket-update` mit H1:** Positivliste ohne Rückfrage (`docs/`, `specs/`, `server/web/`, `README.md`: nichts davon führt root aus oder installiert es); sonst Freigabe gebunden an den Commit-Hash, eingespielt aus dem root-eigenen Klon als eigene Unit. Die Admin-Kennung spielt ohne Freigabe ein.

## Quota

Alle Rollen teilen sich eine Abo-Quota (Spec 003). Grundsätze:

- **Nur passiv lesen.** Quellen sind der Limit-Eintrag im Gesprächsverlauf (Reset-Zeit, Art), die Limit-Meldung im Terminal nach dem Wecken und die Statuszeile von Claude Code (`rate_limits`). Es wird nie etwas in Sitzungen getippt, um Verbrauch abzufragen; der Watcher tippt nur, um zu wecken.
- **Pause** bis zur echten Reset-Zeit plus Sicherheitsabstand, sonst pauschal; nur verlängern, von Hand aufheben (`pocket-quota resume`). Übersteht Neustarts.
- **Weitermachen:** Nach dem Reset nacheinander wecken, dringend zuerst; unterbrochene Rollen (Limit als letzter Verlaufseintrag) bekommen einen Anstoß. Aufträge bleiben Dateien; nur `park_reason: quota` kommt von selbst aus `parked/` zurück.
- **Stufen:** Warnung ab 80 %, Sparbetrieb ab 95 % der Woche, nur mit echten Werten aus der Statuszeile; ohne Daten keine Stufe.
- **Schätzungen kennzeichnen:** Anteile je Rolle, Auftragsart (`kind` im Auftragskopf) und Tag aus Token-Zahlen sind immer als Schätzung markiert; echte Werte nennen ihre Quelle. Fehlen Daten, steht „nicht verfügbar“.
- **Keine Inhalte:** Statistik, Journal, Warnungen und Karten enthalten nur Zahlen, Rollen, Auftragsarten und Zeiten.
