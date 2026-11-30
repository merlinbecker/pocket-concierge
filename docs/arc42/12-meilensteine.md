# 12. Meilensteine

> Teil der [Architektur nach arc42](README.md).

1. **Bootstrap in der Cloud** ([`bootstrap.md`](../bootstrap.md), [`infra/README.md`](../../infra/README.md))
   - [ ] Hetzner-Server per Pulumi über den GitHub-Workflow, Zugang nur über Tailscale
   - [ ] Claude Code installiert und in jeder Rolle mit dem Abo angemeldet
   - [ ] Concierge und Rollen laufen als systemd-Dienste mit Remote Control, Watcher aktiv
   - [ ] Bedienung vom Handy inklusive Diktat; Trusted Devices an
   - [ ] Erste echte Aufgabe: Der Agent baut am eigenen Repo weiter
2. **Web-Kartensimulator** (wird mit dem laufenden Agenten gebaut, [Spec 007](../../specs/007-web-poc/spec.md))
   - [x] Webseite mit einem Display in Playdate-Größe: 400×240 Pixel, 1 Bit
   - [x] Sprachaufnahme im Browser, Upload an den Server, Transkription (Voxtral)
   - [x] Concierge bekommt Eingaben über seine Inbox und antwortet mit Karten nach der [Karten-DSL](../karten-dsl.md) (`pocket-card`)
   - [x] Interaktion wie auf dem Playdate: Auswahl, Abhaken (sofort vorgemerkt), Blättern
   - [x] Betrieb als `pocket-server` hinter `tailscale serve`, Zugang nur für freigegebene Logins
   - [x] Zugang von außen: Funnel nur für die Web-UI, zuerst mit Passwort-Login ([Spec 008](../../specs/008-zugang-von-aussen/spec.md)), seit 2026-11-30 nur GitHub (ADR 45)
   - [x] Tileset und Bitmapschrift als Dateien im Playdate-Format, Werkzeuge zum Zeichnen und Prüfen ([Spec 010](../../specs/010-tilemap-und-schrift/spec.md))
   - [x] Frontdoor: mehrere Webseiten unter Unterpfaden mit gemeinsamem Zugang, Web-UI unter `/concierge/`, Seiten der Rollen per `pocket-site` ([Spec 011](../../specs/011-frontdoor/spec.md))
   - [x] Darstellung: Karte bildschirmfüllend und scharf, dezenter Rahmen, Aktionen-Overlay statt Knöpfen ([Spec 012](../../specs/012-kartendarstellung/spec.md)); Gerätetest am Handy hoch und quer und am Laptop offen
   - [x] Karte „Heute“ als festes Layout und Ergebniskarte am Abend, Karten-DSL 1.3 ([Spec 013](../../specs/013-karte-heute/spec.md)); Ansicht im Browser und Einsatz durch den Concierge offen
   - [ ] Im Betrieb prüfen: Frontdoor im Tailnet und über Funnel, erste Seite einer Rolle
   - [ ] Im Betrieb prüfen: HTTPS im Tailnet, Funnel vom Rechner ohne Tailscale, Mikrofon auf Handy und Laptop, Antwortzeit des Concierge
   - [ ] Schritt für Schritt iterieren, bis Karten und Ablauf überzeugen (siehe Szenario F und H)
   - [ ] Später: Beispielkatalog mit Referenzbildern, weitere Adapter (G1-Kurztext, E-Ink, Web-HTML), Android-App für die G1
3. **POC Playdate** (Server und Karten aus Meilenstein 2 werden weiterverwendet)
   - [ ] Chunk-Ingest und Transkription auf dem Server
   - [ ] `tools/fake_playdate.py` für Tests ohne Hardware
   - [ ] Playdate: Aufnahme mit A, Downsampling, Outbox mit Chunks und Retry
   - [ ] Inbox-Polling und Renderer für `text`, `list`, `icon`, `bar`, `checklist`, mit Tileset und Schrift aus `assets/` (`imagetable`, `font`); `choices` und Abhaken als Aktionen-Overlay (A, B) wie in der Web-UI (Spec 012)
   - [ ] Layout-Karten `day` und `day-summary` im Lua-Renderer (Spec 013); bis dahin zeigt der Playdate die Rückfall-Elemente
   - [ ] Messung: Zeit vom Loslassen bis zur ersten Karte
4. **Web-Dashboard:** Lagebild und Terminal, Nachtwartung über den Scheduler. Das nächtliche Wartungsfenster ist umgesetzt ([`backlog/erledigt/wartungsfenster.md`](../backlog/erledigt/wartungsfenster.md), Spec unter [`specs/001-wartungsfenster/`](../../specs/001-wartungsfenster/)). Als zweiter Teil des Schedulers sind Erinnerungen umgesetzt ([Spec 009](../../specs/009-erinnerungen/spec.md)): Timer, dringender Auftrag, Rückfallkarte, Antworten ohne Modell; im Betrieb prüfen.
5. **Queue, Gateway und Lagebild:** Quota-Management ist umgesetzt ([Spec 003](../../specs/003-quota-management/spec.md)): Pause bis zum echten Reset, geordnetes Wecken mit Anstoß für unterbrochene Rollen, Warnung und Sparbetrieb, Statistik und Quota-Karte; im Betrieb prüfen (Statuszeilen-Daten, echtes Wochenlimit). Asynchroner Eingang, Registry, generische Ansicht, Lagebild-Subagent. Die Registry und die Verteilung an Geräte übernimmt der Kartenverteiler ([Spec 023](../../specs/023-kartenverteiler/spec.md), gebaut 2026-11-30, parallel zum Bestand): Matrix und Vertraulichkeit, eigene Geräteschlüssel mit Kopplung, Abgleich beim Abhaken, Präsenz und Zeitplan, Seite `/karten/`. Offen: Neukoppeln der Geräte und Umschalten (`PDC_KARTEN_MODE=karten`, `POCKET_CONCIERGE_KARTEN_PICPAK=upload`) durch den Nutzer, Kopplung im Playdate-Client, Adapter für E-Ink mit Abruf, G1 und Rabbit R1. Die Eingangs-Queue mit Triage, Themen-Batches, Ausgang und Seite `/eingang/` ist gebaut ([Spec 024](../../specs/024-eingangs-queue-triage/spec.md), 2026-11-30, setzt Spec 002 um); Quittung nur am Herkunftsgerät mit Knöpfen (dringend, parken, zurückziehen) ist gebaut ([Spec 025](../../specs/025-quittung-am-geraet/spec.md)); offen: Umleiten der Geräte-Eingänge (`sudo pocket-eingang-mode queue`) durch den Nutzer, Import der bisherigen Meldungsdatei, Step-up von außen. Specs: [`002-eingangs-queue`](../../specs/002-eingangs-queue/spec.md), [`024-eingangs-queue-triage`](../../specs/024-eingangs-queue-triage/spec.md), [`003-quota-management`](../../specs/003-quota-management/spec.md), [`004-device-gateway-push`](../../specs/004-device-gateway-push/spec.md), [`006-kartenlogik`](../../specs/006-kartenlogik/spec.md).
6. **Broker:** To-dos, Kalender, Mail und GitHub nur über den Broker, Bestätigungen per Ansicht. Spec: [`005-rechte-broker`](../../specs/005-rechte-broker/spec.md). Entschieden am 2026-11-30, MVP gebaut am 2026-11-30:
   - [x] MVP: `pocket-broker` vor OpenBao (Einrichtung und Entsperren per Webseite, im Tailnet ohne weitere Bestätigung, versiegelt nach Neustart), Anfragen und Freigaben, stellvertretender HTTP-Request, verkettetes Protokoll, Systemdienst-Freigaben; Ende-zu-Ende gegen eine Attrappe des Bilderrahmen-Dienstes getestet
   - [x] Upload-Dienst für den Bilderrahmen: `pocket-frame-push` mit eigener Identität `dienst:pocket-frame-push`, nur bei geänderter Prüfsumme, höchstens 1/min ([Spec 020](../../specs/020-bilderrahmen-upload/spec.md), standardmäßig aus)
   - [ ] Echtes Token im Broker, Freigabe für `dienst:pocket-frame-push`, Einschalten auf dem Server
   - [x] Anmeldung über GitHub im Server: OAuth-Ablauf, Tests ([Spec 015](../../specs/015-frontdoor-github-login/spec.md), Teil A)
   - [x] GitHub-Zugangsdaten aus dem Broker an pocket-server angeschlossen, `pocket-web-login`, Notzugang, gemeinsamer Eingang auf 443 hinter einem Schalter (Spec 015, Teil B)
   - [x] Nachtrag zu Spec 015 (2026-11-30): Tailnet ohne Web-Anmeldung, öffentlich nur GitHub, kein Web-Passwort, keine Passkeys (ADR 45, 49, 50)
   - [x] Korrektur (2026-11-30, spät): im Tailnet volle Rechte im Broker ohne Step-up, Step-up über GitHub, einfache Bestätigung und `setup-code` entfernt (ADR 47)
   - [x] Weitere GitHub-Konten, Kontenliste `github-accounts`, Seitenrechte in `/auth/check` ([Spec 017](../../specs/017-web-konten/spec.md), Serverseite)
   - [x] Broker-Seite „Webseite: GitHub-Konten“ und Seitenname `$pdc_site` aus der Frontdoor (Spec 017)
   - [x] Broker von außen für den Eigentümer, Ändern mit eigenem GitHub-Step-up des Brokers; Seitenzonen `public`/`owner-only`/`tailnet-only` mit verständlichen Etiketten auf der Startseite, Grundsatz „keine Seite ohne Anmeldung“ im Test ([Spec 018](../../specs/018-broker-oeffentlich/spec.md), ADR 52; gebaut 2026-11-30, wirksam nach `sudo pocket-update`)
   - [ ] GitHub-Werte im Broker, Probe-Anmeldung, Schalter für 443 auf dem Server (Nutzer)
   - [x] Härtung H1: Rollen ohne allgemeines sudo, eigene Admin-Kennung, privilegierte Aktionen über den Broker, `pocket-update` mit Freigabe ([Spec 016](../../specs/016-haertung-h1/spec.md), gebaut 2026-11-30, standardmäßig aus; Einschalten durch den Nutzer: [Anleitung](../anleitung-haertung.md), erst nach dem nächsten Punkt möglich)
   - [ ] Nicht fälschbare Tailnet-Zone: `tailscale serve` auf einen Unix-Socket der Frontdoor, Vorbedingung für H1 (ADR 48)
   - [x] GitHub über den Broker: `gh.sock`, Git-Gateway, Regeln, Freigaben, Probe, `pocket-github-mode` ([Spec 022](../../specs/022-github-ueber-broker/spec.md), ADR 58, gebaut 2026-11-30)
   - [ ] GitHub umstellen: PAT im Broker, Repo-Listen, Probe, `pocket-github-mode broker` (Nutzer, [Anleitung](../anleitung-github-broker.md))
   - [ ] GitHub-Rotation: neues PAT im Broker, altes widerrufen, Sicherung löschen (Nutzer)
   - [ ] Später: GitHub App als Token-Quelle (Spec 022, Phase 7), MCP-Server Dritter, Bestätigung je Aufruf über Geräte-Karten
7. **Weitere Geräte:** E-Ink-Mini-Dashboard, Even Realities G1 über MentraOS. Kartenprofil `picpak-400x300` für einen E-Ink-Bilderrahmen ist umgesetzt ([Spec 014](../../specs/014-profil-picpak/spec.md)): PNG 1 Bit vom Server, Vorschau im Web; offen sind der Upload über den Broker und der Test auf dem echten Rahmen. Wiedervorlagen: Erinnerungen aus Spec 009 als erster Teil, später auch auf diesen Geräten.

**Architektur-Seite und Diagramm-Regel (Spec 019):**

- [x] Verfassung 1.2.0 mit Prinzip VIII, Vorlage der Bau-Rolle (ADR 56)
- [x] Werkzeugkette `tools/plantuml/`, CI „Docs“; alle Mermaid-Diagramme umgestellt, Abläufe verdichtet
- [x] Architektur-Seite `/architektur/` mit Generator, Timer, Paketen und Jar (ADR 55); wirksam nach `sudo pocket-update`
- [ ] Diagramm-Regel in den anderen Repos der Bau-Rolle (je eigene kleine Spec)
- [ ] Status aus GitHub über den Broker: Profil „nur lesen“ für `dienst:pocket-architektur` (Spec 022 gebaut, Phase 6 offen, ADR 57 und 58)

