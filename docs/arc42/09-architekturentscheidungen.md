# 9. Architekturentscheidungen

> Teil der [Architektur nach arc42](README.md). Stand: Gesamtdurchgang 2026-11-30.

Jede Entscheidung steht als ADR mit Datum, Kontext, Entscheidung, Begründung und verworfenen Alternativen. Ersetzte oder geänderte ADRs bleiben stehen, damit der Weg nachvollziehbar ist; ihr Status nennt die Nachfolger. Gilt nur ein Teil weiter, steht das im Status.

**Statuswerte:** *gilt* (entschieden und umgesetzt bzw. nicht umsetzungsbedürftig), *gebaut, standardmäßig aus* (Code da, wirkt erst nach einem Schalter des Nutzers), *entschieden, nicht gebaut*, *geändert durch …* (Kern gilt, Teile nicht mehr), *ersetzt durch …* (gilt nicht mehr), *abgelöst nach Umstellung* (gilt bis zu einem Schalter des Nutzers).

## Nummerierung

Die Nummern 1–63 sind lückenlos und einfach vergeben. Bereinigt im Gesamtdurchgang 2026-11-30:

| Stelle | Problem | Bereinigt |
| --- | --- | --- |
| Spec 019, `plan.md` und `spec.md` | Arbeitsnummern ADR 53, 54, 55 (bzw. 56) aus der Zeit, als Spec 020 parallel ADR 53 und Spec 021 ADR 54 belegte | endgültig ADR 55 (Architektur-Seite), 56 (Diagramme), 57 (Status ohne Token); in der Spec als „heute ADR …“ vermerkt |
| Spec 022, `research.md` | „ADR 55 bzw. 56“ für das verworfene Lese-Token | ADR 57 |

Ältere Specs verweisen auf die damals geltende Fassung einer ADR; maßgeblich ist der Status hier.

## Übersicht

| ADR | Titel | Datum | Status |
| --- | --- | --- | --- |
| [1](#adr-1--transkription-lokal-als-standard) | Transkription lokal als Standard | 2026-11-26 | gilt |
| [2](#adr-2--chunked-upload-statt-streaming) | Chunked Upload statt Streaming | 2026-11-26 | gilt |
| [3](#adr-3--polling-für-geräte-ohne-push-kanal) | Polling für Geräte ohne Push-Kanal | 2026-11-26 | gilt |
| [4](#adr-4--deklarative-karten-dsl) | Deklarative Karten-DSL | 2026-11-26 | gilt |
| [5](#adr-5--zuerst-bootstrap-in-der-cloud) | Zuerst Bootstrap in der Cloud | 2026-11-28 | gilt |
| [6](#adr-6--downsampling-in-lua-im-poc) | Downsampling in Lua im POC | 2026-11-26 | gilt |
| [7](#adr-7--transkription-als-austauschbarer-provider) | Transkription als austauschbarer Provider | 2026-11-28 | gilt |
| [8](#adr-8--eigener-linux-server-mit-pulumi) | Eigener Linux-Server mit Pulumi | 2026-11-28 | gilt |
| [9](#adr-9--externe-tools-nur-über-einen-broker) | Externe Tools nur über einen Broker | 2026-11-28 | gilt, präzisiert durch 37, 38, 58 |
| [10](#adr-10--eingangs-queue-vor-dem-agenten) | Eingangs-Queue vor dem Agenten | 2026-11-28 | gilt, präzisiert durch 62 |
| [11](#adr-11--generische-ansicht-plus-geräte-adapter) | Generische Ansicht plus Geräte-Adapter | 2026-11-28 | gilt, präzisiert durch 59 |
| [12](#adr-12--claude-code-mit-abo) | Claude Code mit Abo | 2026-11-28 | gilt |
| [13](#adr-13--remote-control-als-admin-zugang) | Remote Control als Admin-Zugang | 2026-11-28 | gilt |
| [14](#adr-14--rollen-als-getrennte-sitzungen) | Rollen als getrennte Sitzungen | 2026-11-28 | gilt |
| [15](#adr-15--concierge-als-einziger-gesprächspartner) | Concierge als einziger Gesprächspartner | 2026-11-28 | gilt |
| [16](#adr-16--wiederanlauf-über-systemd) | Wiederanlauf über systemd | 2026-11-28 | gilt |
| [17](#adr-17--persönliche-werte-nur-in-github-secrets) | Persönliche Werte nur in GitHub-Secrets | 2026-11-28 | gilt |
| [18](#adr-18--server-nicht-neu-bauen-updates-per-pocket-update) | Server nicht neu bauen, Updates per `pocket-update` | 2026-11-28 | gilt |
| [19](#adr-19--web-kartensimulator-vor-dem-playdate) | Web-Kartensimulator vor dem Playdate | 2026-11-28 | gilt |
| [20](#adr-20--zugang-nur-über-tailscale) | Zugang nur über Tailscale | 2026-11-28 | gilt |
| [21](#adr-21--rollentypen-mit-vorlagen) | Rollentypen mit Vorlagen | 2026-11-28 | gilt |
| [22](#adr-22--bau-rolle-mit-fine-grained-pat) | Bau-Rolle mit fine-grained PAT | 2026-11-28 | abgelöst nach Umstellung durch 58 |
| [23](#adr-23--gedächtnis-des-concierge-als-privates-repo) | Gedächtnis des Concierge als privates Repo | 2026-11-28 | gilt |
| [24](#adr-24--nächtliches-wartungsfenster) | Nächtliches Wartungsfenster | 2026-11-28 | gilt |
| [25](#adr-25--geräte-eingaben-über-die-inbox-des-concierge) | Geräte-Eingaben über die Inbox des Concierge | 2026-11-28 | gilt, ergänzt durch 62 |
| [26](#adr-26--voxtral-als-provider) | Voxtral als Provider | 2026-11-28 | gilt |
| [27](#adr-27--push-an-die-web-ui-per-sse) | Push an die Web-UI per SSE | 2026-11-28 | gilt |
| [28](#adr-28--web-ui-nur-über-tailscale-serve-mit-allowlist) | Web-UI nur über `tailscale serve` mit Allowlist | 2026-11-28 | geändert durch 45 |
| [29](#adr-29--passwort-login-und-funnel-für-die-web-ui) | Passwort-Login und Funnel für die Web-UI | 2026-11-28 | ersetzt durch 39, 45, 50 |
| [30](#adr-30--erinnerungen-ohne-to-do-dienst) | Erinnerungen ohne To-do-Dienst | 2026-11-28 | gilt |
| [31](#adr-31--tiles-und-schrift-im-playdate-format) | Tiles und Schrift im Playdate-Format | 2026-11-28 | gilt (Pfad geändert durch 32) |
| [32](#adr-32--frontdoor-als-eigene-nginx-instanz) | Frontdoor als eigene nginx-Instanz | 2026-11-29 | geändert durch 40, 45 |
| [33](#adr-33--quota-passiv-aus-drei-quellen) | Quota passiv aus drei Quellen | 2026-11-29 | gilt |
| [34](#adr-34--aktionen-overlay-statt-knöpfen) | Aktionen-Overlay statt Knöpfen | 2026-11-29 | gilt |
| [35](#adr-35--feste-layouts-als-dsl-form) | Feste Layouts als DSL-Form | 2026-11-30 | gilt; `day-summary` seit 77 nur Altlast |
| [36](#adr-36--kartenprofil-picpak-400x300) | Kartenprofil `picpak-400x300` | 2026-11-30 | geändert durch 54 |
| [37](#adr-37--rechte-broker-vor-openbao) | Rechte-Broker vor OpenBao | 2026-11-30 | gilt |
| [38](#adr-38--shamir-1-von-1-versiegelt-nach-neustart) | Shamir 1 von 1, versiegelt nach Neustart | 2026-11-30 | gilt; Entsperren geändert durch 47 |
| [39](#adr-39--anmeldung-über-github-oauth) | Anmeldung über GitHub-OAuth | 2026-11-30 | geändert durch 45, 47, 51 |
| [40](#adr-40--ein-eingang-auf-443-zone-aus-kopfzeilen) | Ein Eingang auf 443, Zone aus Kopfzeilen | 2026-11-30 | gebaut, standardmäßig aus; geändert durch 45 |
| [41](#adr-41--härtung-h1) | Härtung H1 | 2026-11-30 | gebaut, standardmäßig aus; geändert durch 47, 48 |
| [42](#adr-42--ersteinrichtung-von-openbao-im-browser) | Ersteinrichtung von OpenBao im Browser | 2026-11-30 | gilt; Passkey-Teil ersetzt durch 47, 49 |
| [43](#adr-43--spool-mit-root-helfer) | Spool mit root-Helfer | 2026-11-30 | gilt |
| [44](#adr-44--privilegierte-aktionen-mit-katalog-und-hash) | Privilegierte Aktionen mit Katalog und Hash | 2026-11-30 | gebaut, nur mit H1; geändert durch 47 |
| [45](#adr-45--tailnet-ohne-web-anmeldung-öffentlich-nur-github) | Tailnet ohne Web-Anmeldung, öffentlich nur GitHub | 2026-11-30 | gilt |
| [46](#adr-46--step-up-über-github-bestätigt-von-pocket-server) | Step-up über GitHub, bestätigt von pocket-server | 2026-11-30 | ersetzt durch 47 |
| [47](#adr-47--im-tailnet-volle-rechte-ohne-step-up) | Im Tailnet volle Rechte ohne Step-up | 2026-11-30 | gilt; von außen ergänzt durch 52 |
| [48](#adr-48--nicht-fälschbare-tailnet-zone-als-vorbedingung-für-h1) | Nicht fälschbare Tailnet-Zone als Vorbedingung für H1 | 2026-11-30 | entschieden; Prüfung gebaut, Umsetzung nicht gebaut |
| [49](#adr-49--keine-passkeys) | Keine Passkeys | 2026-11-30 | gilt |
| [50](#adr-50--kein-web--bzw-master-passwort) | Kein Web- bzw. Master-Passwort | 2026-11-30 | gilt |
| [51](#adr-51--konten-allowlist-im-broker) | Konten-Allowlist im Broker | 2026-11-30 | gilt; geändert durch 52 |
| [52](#adr-52--seitenzonen-und-broker-von-außen-mit-eigenem-step-up) | Seitenzonen und Broker von außen mit eigenem Step-up | 2026-11-30 | gilt; Step-up-Teil ersetzt durch 70 |
| [53](#adr-53--bilderrahmen-upload-als-eigene-unit) | Bilderrahmen-Upload als eigene Unit | 2026-11-30 | gebaut, standardmäßig aus; abgelöst nach Umstellung durch 59 |
| [54](#adr-54--picpak-mit-eigenem-layout-und-vier-farben) | PicPak mit eigenem Layout und vier Farben | 2026-11-30 | gilt |
| [55](#adr-55--architektur-seite-aus-eigenem-generator) | Architektur-Seite aus eigenem Generator | 2026-11-30 | gilt |
| [56](#adr-56--diagramme-nur-als-plantuml-c4-lokal-gerendert) | Diagramme nur als PlantUML C4, lokal gerendert | 2026-11-30 | gilt |
| [57](#adr-57--status-der-architektur-seite-ohne-token) | Status der Architektur-Seite ohne Token | 2026-11-30 | gilt; GitHub-Teil offen (Spec 022, Phase 6) |
| [58](#adr-58--github-nur-über-den-broker) | GitHub nur über den Broker | 2026-11-30 | gebaut, Umstellung durch den Nutzer |
| [59](#adr-59--kartenverteiler-als-eigener-dienst) | Kartenverteiler als eigener Dienst | 2026-11-30 | gebaut, parallel zum Bestand |
| [60](#adr-60--matrix-vertraulichkeit-und-geräteschlüssel) | Matrix, Vertraulichkeit und Geräteschlüssel | 2026-11-30 | gebaut; Ausnahme Typ `eingang` durch 63 |
| [61](#adr-61--rechte-auf-karten) | Rechte auf `/karten/` | 2026-11-30 | gebaut; Teil „von außen nur mindern“ ersetzt durch 75 (gilt nur noch mit H1) |
| [62](#adr-62--eingangs-queue-als-eigener-dienst-mit-triage) | Eingangs-Queue als eigener Dienst mit Triage | 2026-11-30 | gebaut, Umleiten durch den Nutzer; ergänzt durch 63 |
| [63](#adr-63--quittung-nur-am-herkunftsgerät-rückkanal-zur-queue) | Quittung nur am Herkunftsgerät, Rückkanal zur Queue | 2026-11-30 | gebaut, wirkt mit `queue` bzw. gekoppelten Geräten |
| [70](#adr-70--kein-step-up-für-den-broker) | Kein Step-up für den Broker | 2026-12-01 | gebaut; ersetzt den Step-up-Teil von 52 |
| [72](#adr-72--playdate-app-aus-der-ci-kopplung-am-gerät) | Playdate-App aus der CI, Kopplung am Gerät | 2026-12-01 | gebaut; Kopplung von außen nur mit Schaltern, ändert 66 |
| [74](#adr-74--matrix-nur-für-die-tageskarten-alles-andere-overlay) | Matrix nur für die Tageskarten, alles andere Overlay | 2026-12-01 | gebaut; `abend` entfällt mit 77 |
| [75](#adr-75--eigentümer-darf-auf-karten-auch-von-außen-alles) | Eigentümer darf auf `/karten/` auch von außen alles | 2026-12-01 | gebaut; ersetzt Teil von 61 |
| [76](#adr-76--karteninhalte-7-tage-keine-bilder) | Karteninhalte 7 Tage, keine Bilder | 2026-12-01 | gebaut |
| [77](#adr-77--nur-noch-die-tageskarte-abschluss-als-phase-abend) | Nur noch die Tageskarte, Abschluss als Phase „abend“ | 2026-12-01 | gebaut; ändert 35, 68, 73, 74 |

## Grundlagen (ADR 1–21)

### ADR 1 – Transkription lokal als Standard

*2026-11-26 · gilt*

- **Kontext:** Sprachaufnahmen enthalten Privates.
- **Entscheidung:** Standard ist eine lokale Spracherkennung (faster-whisper bzw. whisper.cpp).
- **Begründung:** Datenschutz; Audio verlässt den Server nur, wenn die Instanz es ausdrücklich konfiguriert (ADR 7, 26).
- **Verworfen:** Cloud-Transkription als Standard.

### ADR 2 – Chunked Upload statt Streaming

*2026-11-26 · gilt*

- **Kontext:** Das Netz des Playdate ist unzuverlässig, die App hat nur im Vordergrund Netz.
- **Entscheidung:** Aufnahmen mit ID in nummerierten Stücken, idempotent, fortsetzbar.
- **Begründung:** Wiederaufnahme nach Abbruch ohne Duplikate (Qualitätsziel 5).
- **Verworfen:** Audio-Streaming (bricht bei jedem Abriss).

### ADR 3 – Polling für Geräte ohne Push-Kanal

*2026-11-26 · gilt*

- **Kontext:** Playdate und E-Ink können keinen Push empfangen.
- **Entscheidung:** Diese Geräte fragen ab (`/inbox?since=`); Web und Brille bekommen Push.
- **Begründung:** Einfachster Weg je Geräteklasse; der Kartenverteiler kennt beide Zustellwege (ADR 59).

### ADR 4 – Deklarative Karten-DSL

*2026-11-26 · gilt*

- **Kontext:** Clients wie der Playdate lassen sich nur mühsam aktualisieren.
- **Entscheidung:** Ausgaben als JSON-Karten nach einer DSL ([`karten-dsl.md`](../karten-dsl.md)), der Client rendert nur.
- **Begründung:** Neue Darstellungen ohne Client-Update; der Server prüft jede Karte.

### ADR 5 – Zuerst Bootstrap in der Cloud

*2026-11-28 (ersetzt die Fassung vom 2026-11-26 „erst lokaler POC“) · gilt*

- **Kontext:** Der Agent kann sich selbst weiterbauen, sobald er läuft.
- **Entscheidung:** Zuerst ein Server in der Cloud mit Claude Code und Remote Control ([`bootstrap.md`](../bootstrap.md)), danach baut der laufende Agent den Rest.
- **Begründung:** Remote Control braucht keine eingehenden Ports; der Rest entsteht mit dem Agenten.
- **Verworfen:** zuerst ein lokaler POC auf dem eigenen Rechner.

### ADR 6 – Downsampling in Lua im POC

*2026-11-26 · gilt*

- **Entscheidung:** Downsampling auf ca. 8,8 kHz in Lua; C nur, wenn zu langsam.
- **Begründung:** Schnell umsetzbar; Messung entscheidet.

### ADR 7 – Transkription als austauschbarer Provider

*2026-11-28 · gilt*

- **Entscheidung:** `PDC_STT` wählt den Provider (`none`, lokal, `voxtral`).
- **Begründung:** Voxtral ist günstig und gut, lokal bleibt Standard (ADR 1).

### ADR 8 – Eigener Linux-Server mit Pulumi

*2026-11-28 · gilt*

- **Entscheidung:** Eigener Linux-Server, Standard Hetzner Cloud, provisioniert mit Pulumi über einen GitHub-Workflow; der Anbieter ist in `infra/` austauschbar, der Host-Teil läuft auf jedem Ubuntu.
- **Begründung:** Rund ein Viertel der Kosten einer Azure-VM, einfache Bedienung.
- **Verworfen:** Azure-VM (ursprünglicher Plan).

### ADR 9 – Externe Tools nur über einen Broker

*2026-11-28 · gilt; präzisiert durch ADR 37, 38 (Broker vor OpenBao) und 58 (GitHub als Fähigkeit)*

- **Kontext:** Ein Agent mit Shell liest alles, was in seiner Reichweite liegt, und kann durch eingeschleuste Anweisungen verführt werden.
- **Entscheidung:** Tokens externer Dienste liegen nie beim Agenten, sondern in einem Rechte- und Tool-Broker.
- **Begründung:** Granulare Rechte, Freigaben, Widerruf und Protokoll an einer Stelle.
- **Verworfen:** Tools (MCP-Server, CLIs mit Token) direkt am Agenten.

### ADR 10 – Eingangs-Queue vor dem Agenten

*2026-11-28 · gilt; präzisiert durch ADR 62 (eigener Dienst mit Triage)*

- **Entscheidung:** Jede Eingabe landet zuerst in einer dauerhaften Queue, der Agent arbeitet asynchron in Batches.
- **Begründung:** Ablegen geht immer (Qualitätsziel 1), Quota wird geschont.

### ADR 11 – Generische Ansicht plus Geräte-Adapter

*2026-11-28 · gilt; die Adapter liegen seit ADR 59 im Kartenverteiler*

- **Entscheidung:** Der Agent beschreibt Ausgaben geräteunabhängig, Adapter rendern je Gerät.
- **Begründung:** Sehr unterschiedliche Geräte ohne Logik im Client.

### ADR 12 – Claude Code mit Abo

*2026-11-28 · gilt*

- **Entscheidung:** Claude Code mit dem Abo des Nutzers, keine Überlauf-Abrechnung.
- **Begründung:** Kosten planbar; Quota leer heißt warten bis zum Reset (ADR 33).
- **Verworfen:** API-Schlüssel mit Abrechnung je Token.

### ADR 13 – Remote Control als Admin-Zugang

*2026-11-28 · gilt*

- **Entscheidung:** Remote Control von Claude Code bleibt als Admin- und Notfallzugang.
- **Begründung:** Funktioniert unabhängig von Frontdoor und pocket-server, auch wenn eigene Teile kaputt sind.

### ADR 14 – Rollen als getrennte Sitzungen

*2026-11-28 · gilt*

- **Entscheidung:** Jede Rolle ist eine eigene Claude-Code-Sitzung mit Arbeitsverzeichnis, `CLAUDE.md` und Inbox.
- **Begründung:** Saubere Trennung von Kontext, Skills und Regeln; Rollen sind einzeln ansprechbar.
- **Verworfen:** Rollenwechsel innerhalb einer Sitzung.

### ADR 15 – Concierge als einziger Gesprächspartner

*2026-11-28 · gilt*

- **Entscheidung:** Unterwegs spricht der Nutzer nur mit dem Concierge; er ordnet und verteilt.
- **Begründung:** Eine Stelle für Sprache, Ordnen und Verteilen; entspricht dem Intake-Agenten der Vision.

### ADR 16 – Wiederanlauf über systemd

*2026-11-28 · gilt*

- **Entscheidung:** Rollen laufen als systemd-Dienste in tmux und setzen mit `--continue` fort.
- **Begründung:** Nach jedem Neustart sind alle Rollen wieder da.
- **Verworfen:** Herdr als Pflicht (nur optionale Admin-Ansicht).

### ADR 17 – Persönliche Werte nur in GitHub-Secrets

*2026-11-28 · gilt*

- **Entscheidung:** Persönliche Werte nur als GitHub-Secrets und -Variablen, in Pulumi als Secret markiert.
- **Begründung:** Repo und Workflow-Logs sind öffentlich.

### ADR 18 – Server nicht neu bauen, Updates per `pocket-update`

*2026-11-28 · gilt*

- **Entscheidung:** Der Server wird nach dem Anlegen nie über Pulumi neu gebaut; Host-Änderungen kommen mit `sudo pocket-update`.
- **Begründung:** Anmeldungen, Sitzungen, Inboxen und der versiegelte Tresor bleiben erhalten.

### ADR 19 – Web-Kartensimulator vor dem Playdate

*2026-11-28 · gilt*

- **Entscheidung:** Erst eine Web-UI in Playdate-Größe, dann der Playdate-Client.
- **Begründung:** Karten und Ablauf schneller iterieren; Server und DSL bleiben für den Playdate.

### ADR 20 – Zugang nur über Tailscale

*2026-11-28 · gilt*

- **Entscheidung:** Kein SSH von außen, keine SSH-Schlüssel, keine offenen Ports; Zugang nur über Tailscale.
- **Begründung:** Keine IP-Pflege bei wechselnden Anschlüssen, Zugriff von allen eigenen Geräten; Notfall über die Konsole des Hosters.

### ADR 21 – Rollentypen mit Vorlagen

*2026-11-28 · gilt*

- **Entscheidung:** Rollentypen (Bauen, Wissen, Allgemein, dazu der Concierge) mit Vorlagen im Repo; Namen nur auf dem Server.
- **Begründung:** Wiederverwendbare Rollen im öffentlichen Repo, persönliche Namen und Inhalte bleiben privat.

## Betrieb, Geräte und Karten (ADR 22–36)

### ADR 22 – Bau-Rolle mit fine-grained PAT

*2026-11-28 · abgelöst durch ADR 58, sobald der Nutzer `sudo pocket-github-mode broker` ausgeführt hat; bis dahin gilt sie*

- **Entscheidung:** Die Bau-Rolle arbeitet mit lokalem Klon, `git` und `gh`, angemeldet mit einem fine-grained PAT für ausgewählte Repos.
- **Begründung:** Lokaler Klon für Tests und Commits; PAT auf freigegebene Repos beschränkt.
- **Verworfen:** GitHub-MCP (erst mit dem Broker sinnvoll).
- **Preis:** Das PAT liegt im gemeinsamen Home aller Rollen und ist für jede Rolle lesbar (Grund für ADR 58).

### ADR 23 – Gedächtnis des Concierge als privates Repo

*2026-11-28 · gilt*

- **Entscheidung:** Das Arbeitsverzeichnis des Concierge ist ein eigenes privates Repo, das er selbst committet und pusht.
- **Begründung:** Häufige kleine Änderungen ohne Umweg über die Bau-Rolle; Verlauf und Sicherung außerhalb des Servers.

### ADR 24 – Nächtliches Wartungsfenster

*2026-11-28 · gilt ([Spec 001](../../specs/001-wartungsfenster/spec.md))*

- **Kontext:** Claude Code und das System sollen aktuell bleiben, ohne laufende Arbeit abzubrechen.
- **Entscheidung:** systemd-Timer (03:00 Nachtwartung, 04:30 Update, 05:00 Reboot); eine Rolle wird nur bei neuer Claude-Code-Version und nur im Leerlauf neu gestartet; den Reboot macht die Wartung statt `unattended-upgrades`; der Concierge kann alles verschieben.
- **Begründung:** Updates wirken ohne Unterbrechung am Tag; eine Verschiebung gilt für Update, Neustarts und Reboot gleichermaßen.
- **Verworfen:** Reboot durch `unattended-upgrades` (unabhängig von laufender Arbeit).

### ADR 25 – Geräte-Eingaben über die Inbox des Concierge

*2026-11-28 · gilt; mit `PDC_EINGANG_MODE=queue` liegt die Eingangs-Queue davor (ADR 62)*

- **Entscheidung:** Geräte-Eingaben bearbeitet der laufende Concierge über seine Inbox (`PDC_AGENT=concierge`), Antwort mit `pocket-card` an einen lokalen Endpunkt.
- **Begründung:** Ein Gesprächspartner mit Gedächtnis und Lagebild; Watcher und Quota-Pause gelten auch für Geräte; das Inbox-Protokoll bleibt das einzige zwischen Komponenten ([Spec 007](../../specs/007-web-poc/research.md)).
- **Verworfen:** eigenes `claude -p` je Eingabe im Server.

### ADR 26 – Voxtral als Provider

*2026-11-28 · gilt*

- **Entscheidung:** Voxtral über die Mistral-API als Provider `voxtral`; der Browser liefert 16-kHz-PCM über den Chunk-Upload.
- **Begründung:** Günstig und gut; WAV ist ohne `ffmpeg` das sicherste Format; ein Ingest-Weg für alle Geräte.

### ADR 27 – Push an die Web-UI per SSE

*2026-11-28 · gilt*

- **Entscheidung:** Server-Sent Events mit since-Cursor, gelesen per `fetch`, Rückfall auf Abfrage.
- **Begründung:** Eine Richtung reicht, kein Zusatzpaket, Token bleibt im Header, Fortsetzen ist trivial.
- **Verworfen:** WebSocket (mehr Aufwand ohne Nutzen).

### ADR 28 – Web-UI nur über `tailscale serve` mit Allowlist

*2026-11-28 · geändert durch ADR 45 (im Tailnet reicht die Identität auch für die Web-UI, ohne Gerätetoken)*

- **Entscheidung:** Web-UI nur über `tailscale serve`, Login-Allowlist `PDC_ALLOWED_LOGINS` aus `Tailscale-User-Login`, fail-closed.
- **Begründung:** Tailscale liefert die Identität schon; OAuth erst, wenn eine UI öffentlich wird.

### ADR 29 – Passwort-Login und Funnel für die Web-UI

*2026-11-28 · ersetzt durch ADR 39 (GitHub), 45 und 50 (kein Passwort mehr)*

- **Kontext:** Der Nutzer hat am Rechner kein Tailscale.
- **Entscheidung (damals):** Funnel nur für die Web-UI auf einem eigenen Socket (8443 → 8001), Passwort mit argon2id, Sitzung in SQLite, CSRF, Bremse.
- **Was davon bleibt:** eigener öffentlicher Socket, Zone am Socket-Port, Sitzungen, CSRF und Bremse ([Spec 008](../../specs/008-zugang-von-aussen/research.md)).

### ADR 30 – Erinnerungen ohne To-do-Dienst

*2026-11-28 · gilt ([Spec 009](../../specs/009-erinnerungen/research.md))*

- **Kontext:** Das Modell wacht nicht von selbst auf; eine Erinnerung nach dem Quota-Reset ist wertlos.
- **Entscheidung:** `todos.md` bleibt die Quelle, `pocket-remind` ist nur der Wecker (systemd-Timer, Zustellung als dringender Auftrag). Rückfallkarte ohne Modell bei Quota-Pause sofort, sonst nach 10 Minuten; Antworten (`remind:<id>:<n>:<aktion>`) führt der Server ohne Modell aus.
- **Begründung:** Pünktlich auch in der Pause; Zustand in Dateien übersteht Neustarts.
- **Verworfen:** externer To-do-Dienst; Modell pollt selbst.

### ADR 31 – Tiles und Schrift im Playdate-Format

*2026-11-28 · gilt; Pfad seit ADR 32 `/concierge/gfx/` ([Spec 010](../../specs/010-tilemap-und-schrift/research.md))*

- **Entscheidung:** Bildtabelle `std-table-16-16.png` und Schrift `.fnt` + Tabelle im Playdate-Format; Startschrift aus Terminus (SIL OFL 1.1) als `pocket-8x16`.
- **Begründung:** Der Nutzer zeichnet im Pixel-Editor, der Playdate lädt das Format ohne Umwandlung; Terminus deckt Deutsch in 8×16 ab.

### ADR 32 – Frontdoor als eigene nginx-Instanz

*2026-11-29 · geändert durch ADR 40 (Zone beim gemeinsamen Eingang aus Kopfzeilen) und 45 (kein Passwort, im Tailnet keine Anmeldung) ([Spec 011](../../specs/011-frontdoor/research.md))*

- **Kontext:** Rollen bekommen eigene Webseiten; alle sollen hinter einem gemeinsamen Zugang liegen.
- **Entscheidung:** Eigene nginx-Instanz (Ubuntu-Paket) vor pocket-server; Seiten unter Unterpfaden (`/concierge/`, `/<name>/`); `auth_request` an `/auth/check`; zwei Listener (8080 Tailnet → 8000, 8081 öffentlich → 8001); Seiten per `sites.d` und `pocket-site`, Konfiguration erzeugt und mit `nginx -t` geprüft.
- **Begründung:** nginx ist erprobt für statische Dateien, SSE und WebSocket und bekommt Sicherheitsupdates; die Anmelde-Logik bleibt an einer Stelle.
- **Verworfen:** Caddy (nicht im Hauptarchiv), Reverse-Proxy in Python (viel eigener Sicherheitscode), systemweites nginx (`www-data`, Standardseite auf Port 80).

### ADR 33 – Quota passiv aus drei Quellen

*2026-11-29 · gilt ([Spec 003](../../specs/003-quota-management/research.md))*

- **Kontext:** Es gibt keine dokumentierte Verbrauchs-Schnittstelle; pauschales Warten verschenkt Quota oder erzeugt Fehlversuche.
- **Entscheidung:** Limit-Eintrag im Verlauf (`resetsAt`) für Pause und Reset, Terminal-Meldung als Rückfall, Statuszeile (`rate_limits`) für echte Prozente; Token-Zahlen nur als gekennzeichnete Schätzung. Logik in `pocket-quota`; der Watcher bleibt die einzige Stelle, die in Sitzungen tippt.
- **Begründung:** Genau, wo möglich, mit Rückfall, wo undokumentiert; die Statuszeile kostet keine Token.
- **Verworfen:** `/usage` in Sitzungen tippen (stört), pauschale Pausen.

### ADR 34 – Aktionen-Overlay statt Knöpfen

*2026-11-29 · gilt ([Spec 012](../../specs/012-kartendarstellung/plan.md))*

- **Entscheidung:** `choices` und Abhaken erscheinen erst nach A als Overlay; A bestätigt, B schließt. Web-UI skaliert ganzzahlig, wenn das höchstens 15 % Größe kostet.
- **Begründung:** Wunsch des Nutzers (Karte zu klein, Knöpfe nehmen Platz); A hat überall eine Bedeutung.
- **Verworfen:** immer ganzzahlig skalieren (bis zu 50 % kleiner).

### ADR 35 – Feste Layouts als DSL-Form

*2026-11-30 · gilt ([Spec 013](../../specs/013-karte-heute/plan.md)); `day-summary` seit ADR 77 nur noch als Altlast angenommen*

- **Kontext:** Die Tageskarte „Heute“ soll immer gleich und dicht aussehen.
- **Entscheidung:** `layout` (`day`, `day-summary`) mit Datenobjekt `day`; der Server kürzt, rechnet den Kalender und erzeugt Rückfall-`elements`; `v` bleibt 1 (DSL 1.3).
- **Begründung:** Der Agent plant kein Layout; ältere Clients bleiben lesbar.
- **Verworfen:** neue Elementtypen; neue DSL-Version (ältere Clients zeigten nur Text).

### ADR 36 – Kartenprofil `picpak-400x300`

*2026-11-30 · geändert durch ADR 54 (eigenes Layout, vier Farben) ([Spec 014](../../specs/014-profil-picpak/research.md))*

- **Kontext:** Ein E-Ink-Bilderrahmen rendert nichts selbst, er holt ein Bild.
- **Entscheidung:** Kartenprofil `picpak-400x300`; der Server zeichnet das PNG mit einem Python-Nachbau des Web-Renderers, Parität über Referenzbilder.
- **Begründung:** `render.js` headless bräuchte `node-canvas` oder einen Browser; das Profil nutzt nur Rechtecke und Bitmaps und ist exakt nachbaubar.
- **Verworfen:** node bzw. Browser auf dem Server.

## Zugang und Rechte (ADR 37–52)

Die Entscheidungen dieses Blocks fielen alle am 2026-11-30, teils in mehreren Korrekturen am selben Tag. Gültiger Stand in einem Satz: **Im Tailnet reicht die Tailscale-Identität für alles (ADR 45, 47); von außen nur GitHub-OAuth mit 2FA (ADR 45, 50), den Broker nur für den Eigentümer, seit 2026-12-01 ohne Step-up (ADR 52, 70; mit H1 von außen nur ansehen); kein Passwort, keine Passkeys (ADR 49, 50); H1 erst mit nicht fälschbarer Tailnet-Zone (ADR 48).** Zusammenhängend erklärt in [Kapitel 8](08-querschnittliche-konzepte.md#zugang-und-rechte).

### ADR 37 – Rechte-Broker vor OpenBao

*2026-11-30 · gilt, gebaut ([Spec 005](../../specs/005-rechte-broker/research.md))*

- **Kontext:** Rollen brauchen Dienste mit Geheimnis (zuerst den Bilderrahmen-Dienst), sollen den Wert aber nie sehen. Die Schutzgrenze soll mit Härtung H1 auch gegen eine kompromittierte Rolle tragen.
- **Entscheidung:** Eigener Dienst `pocket-broker` unter eigener Kennung vor **OpenBao** (Kennung `openbao`, nur Unix-Socket, kein TCP, keine UI, `pebbledb`, `disable_clustering`; Binärdatei mit geprüfter GPG-Signatur und SHA-256). Rollen sprechen nur per Unix-Socket mit dem Broker; er führt HTTP-Requests stellvertretend aus („benutzen“). Werte nur in OpenBao, Freigaben und Protokoll im Broker; Anmeldung per AppRole mit Policy nur auf `pocket/`, Root-Token nach der Einrichtung widerrufen.
- **Begründung:** Einzige Variante, die mit H1 ohne Umbau auch gegen eine kompromittierte Rolle schützt; OpenBao bringt Siegel, Audit und Policies, statt eigene Kryptografie zu bauen; MPL-2.0.
- **Verworfen:** Modul in pocket-server (nach H1 keine Grenze); systemd-creds, age oder pass als Hauptweg (keine Freigaben, kein Widerruf, kein Audit); eigene Verschlüsselung mit Schutzklassen; externer Secret Manager (Secret Zero ohne KMS).

### ADR 38 – Shamir 1 von 1, versiegelt nach Neustart

*2026-11-30 · gilt; Entsperren im Tailnet seit ADR 47 ohne Passkey und ohne Step-up*

- **Kontext:** Ein gestohlenes Laufwerk oder ein Snapshot soll nichts verraten.
- **Entscheidung:** Shamir-Siegel 1 von 1, nach jedem Start versiegelt; Entsperren auf `/broker/` (Schlüssel wird an `sys/unseal` durchgereicht, nie gespeichert oder protokolliert) oder am Terminal. Bei versiegeltem Tresor scheitert die Nutzung sofort (`sealed`, Exit-Code 75) oder wartet mit `--wait`; Hinweis an den Concierge. Empfehlung: Schlüssel im Passwortmanager plus Offline-Kopie.
- **Begründung:** Der Schlüssel liegt nie auf dem Server. Ein einzelner Nutzer hält ohnehin alle Anteile. Neustarts sind selten (ADR 24).
- **Verworfen:** Shamir 2 von 3 (doppelte Eingabe ohne echte Trennung; später per `bao operator rotate-keys` möglich); Auto-Unseal (nur auf späteren Wunsch); Entsperren nach Passkey-Step-up (ursprüngliche Fassung, ADR 49).

### ADR 39 – Anmeldung über GitHub-OAuth

*2026-11-30 · gilt; geändert durch ADR 45 (einziger Weg öffentlich, keine Modi, Notzugang nur lokal), ADR 47 (kein Step-up im Broker) und ADR 51 (Kontenliste statt einer Konto-ID) ([Spec 015](../../specs/015-frontdoor-github-login/research.md))*

- **Kontext:** Von außen braucht es eine Anmeldung ohne eigenes Geheimnis auf dem Server.
- **Entscheidung:** OAuth App mit `read:user`, `state` und PKCE (S256), Vergleich der numerischen Konto-ID, `two_factor_authentication` muss `true` sein, Token sofort widerrufen. Zugangsdaten als Credential-Datei vom Broker (`PDC_GITHUB_CREDENTIAL_FILE`, Umplanung 2026-11-30 statt `github-oauth.env` per `LoadCredential=`).
- **Begründung:** Wunsch des Nutzers; ein Faktor, den er ohnehin pflegt; der Server kennt kein Passwort.
- **Verworfen:** GitHub App (2FA-Feld nur für OAuth-Tokens mit `read:user` dokumentiert; vertagt, nicht ausgeschlossen); eigener GitHub-Login im Broker (damals); Passwort als lokaler Notzugang (ADR 50).

### ADR 40 – Ein Eingang auf 443, Zone aus Kopfzeilen

*2026-11-30 · gebaut, standardmäßig aus (`POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443`); geändert durch ADR 45 (nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung)*

- **Kontext:** Funnel kann nur 443, 8443 und 10000, ein Port hat nur einen Handler. Der Nutzer will eine Adresse ohne Port.
- **Entscheidung:** Serve und Funnel teilen 443 und einen Verteiler der Frontdoor; die Zone kommt aus `Tailscale-Funnel-Request` bzw. `Tailscale-User-Login` (von `tailscaled` gelöscht und selbst gesetzt), ohne eindeutige Tailnet-Identität „öffentlich“; der Verteiler gibt an die unveränderten Zonen-Blöcke an Unix-Sockets weiter.
- **Begründung:** Eine Rückruf-Adresse ohne Port; die Port-Prüfung in pocket-server bleibt zweite Linie.
- **Verworfen:** Tailnet auf eigenem Port (keine stärkere Trennung); Tailscale Services (mehr Einrichtung, Funnel dort nicht dokumentiert); ein nginx-Block mit Variablen.

### ADR 41 – Härtung H1

*2026-11-30 · gebaut, standardmäßig aus (`POCKET_CONCIERGE_HARDENING=1`); geändert durch ADR 47 (Freigaben im Tailnet ohne Step-up) und ADR 48 (Vorbedingung nicht fälschbare Tailnet-Zone statt Passkey) ([Spec 016](../../specs/016-haertung-h1/spec.md))*

- **Kontext:** Ohne H1 hat jede Rolle `sudo NOPASSWD:ALL`; kein Broker schützt Geheimnisse vor ihr.
- **Entscheidung:** Rollen ohne allgemeines sudo, eigene Admin-Kennung für den Menschen; Rollen behalten ihre Kennung (kein Umzug von Claude-Anmeldung, Remote Control, Gedächtnis). Allowlist weniger Befehle mit festen Argumenten; alles andere als privilegierte Aktion über den Broker (ADR 44); `pocket-update` mit Freigabe außerhalb einer Positivliste, gebunden an den Commit. Einschalten nur nach bestätigtem Login der Admin-Kennung, mit root-eigenem Klon und nicht fälschbarer Zone; Rückweg `pocket-hardening off`, nie automatisch.
- **Begründung:** Erste Stufe, ab der der Broker auch gegen eine kompromittierte Rolle schützt.
- **Verworfen:** Pflicht-Reviews bei GitHub (scheitern am einen Konto), signierte Commits (scheitern an „web-flow“), eigener Unix-Nutzer je Rolle (H2, nicht geplant).

### ADR 42 – Ersteinrichtung von OpenBao im Browser

*2026-11-30 · gilt; erster Passkey, einfache Bestätigung und Einrichtungscode ersetzt durch ADR 47 und 49*

- **Kontext:** Vorgabe des Nutzers: alles im Browser, ohne SSH.
- **Entscheidung:** Einrichtung auf `/broker/`: `sys/init` 1 von 1, Schlüssel genau einmal in der Antwort (`no-store`), Root-Token nur im Speicher für KV, Audit, AppRole und Policy, danach widerrufen. Heute reicht dafür die Tailnet-Identität.
- **Begründung:** Kein Terminal nötig; kein Henne-Ei mehr seit ADR 47.
- **Verworfen:** `sudo pocket-broker init`, Einmal-Link vom Terminal, erster Passkey im Einrichtungsmodus, `pocket-broker setup-code`.

### ADR 43 – Spool mit root-Helfer

*2026-11-30 · gilt ([Spec 005](../../specs/005-rechte-broker/research.md), Abschnitt 17)*

- **Kontext:** Der Broker soll keine Rechte an Inboxen und fremden Dateien haben, aber Hinweise zustellen und Dienste mit Zugangsdaten versorgen.
- **Entscheidung:** Der Broker schreibt nur in seinen Spool (`outbox/`, `notify/`); ein root-Helfer (`pocket-broker-spool.path`) stellt Hinweise per `pocket-inbox` zu, verschlüsselt das AppRole-Credential mit `systemd-creds` und schreibt Credential-Dateien für freigegebene Systemdienste (0600, nur Ziele aus `PKB_DELIVER_TARGETS`). Klartext verlässt den Broker nur so und nie an Rollen.
- **Begründung:** Ein kleiner, prüfbarer root-Schritt statt Broker als root.
- **Verworfen:** Broker in der Gruppe der Rollen; eigene AppRole je Dienst (mit H1 neu bewerten).

### ADR 44 – Privilegierte Aktionen mit Katalog und Hash

*2026-11-30 · gebaut, wirkt nur mit H1; geändert durch ADR 47 (Freigabe im Tailnet ohne Passkey) ([Spec 016](../../specs/016-haertung-h1/research.md), R6–R11)*

- **Kontext:** Mit H1 brauchen Rollen weiter root-Arbeit (Pakete, Dienste), aber nie freie Hand.
- **Entscheidung:** Katalog nur im root-Helfer `pocket-privd` (Socket-Aktivierung, Socket nur für die Broker-Kennung); er rendert jede Anfrage zu argv, kanonischer Form und SHA-256; der Broker zeigt sie wörtlich; die Freigabe ist an Anfrage, Hash, Art und Dauer gebunden; Ausführung per `systemd-run` als kurzlebige Unit ohne Shell. Mit H1 außerdem Frontdoor unter eigener Kennung und Web-Socket des Brokers nur aus deren cgroup.
- **Begründung:** Freigegeben wird nur, was angezeigt wurde; eine Rolle beeinflusst weder Katalog noch Anzeige noch Freigabe.
- **Verworfen:** Katalog im Broker (der Broker ist nicht root und soll nicht bestimmen, was root ausführt); Ausführung im Helfer-Prozess (Kindprozesse und Zeitlimit unsicher); Socket 0660 mit Gruppe statt Peer-Prüfung; Step-up-Fenster für Freigaben (gestohlene Sitzung gäbe 15 Minuten root).

### ADR 45 – Tailnet ohne Web-Anmeldung, öffentlich nur GitHub

*2026-11-30 · gilt (Nachtrag zu Spec 015, Erratum zu Spec 005 und 016); Restrisiko verschärft durch ADR 47, Gegenmittel ADR 48*

- **Kontext:** Ein zweiter Login im Tailnet brachte wenig, weil Tailscale die Identität schon liefert; ein Passwort war ein eigenes Geheimnis mit Bremse und Pflege.
- **Entscheidung:** Im Tailnet reicht eine Tailscale-Identität aus `PDC_ALLOWED_LOGINS` für alle Seiten einschließlich `/broker/` (`/auth/check` 204 ohne Sitzung, CSRF per HMAC an die Identität). Öffentlich nur GitHub-OAuth; ohne gültige GitHub-Werte ist der öffentliche Eingang zu, Funnel bleibt auf 8443 (stabile Rückruf-Adresse). 443 nur mit gültigen Werten und vermerkter Probe-Anmeldung. Notzugang nur lokal über SSH-Tunnel (Einmal-Link). Zonen-Erkennung unverändert.
- **Begründung:** Weniger Geheimnisse, ein Weg je Zone.
- **Verworfen:** Anmeldemodi `password|both|github`; Passwort neben GitHub.
- **Preis:** Ein lokaler Prozess kann Tailscale-Kopfzeilen über `127.0.0.1` nachahmen (Kapitel 11).

### ADR 46 – Step-up über GitHub, bestätigt von pocket-server

*2026-11-30 · **ersetzt durch ADR 47** am selben Tag; Code entfernt. Bestehen bleibt nur das Ende der Passkeys (ADR 49)*

- **Entscheidung (damals):** Ändernde Aktionen im Broker nur nach einer frischen GitHub-Anmeldung (≤ 5 Minuten alt, Eigentümerkonto, 2FA), bestätigt über `GET /internal/github-stepup` bei pocket-server; einfache Bestätigung der Ersteinrichtung, mit H1 per Einmal-Code.
- **Warum ersetzt:** Der Tailscale-Login läuft selbst über GitHub; ein zweiter Durchlauf im selben Browser bringt wenig, solange eine GitHub-Sitzung genügt. Die Bestätigung kam von pocket-server, dessen Kennung die Rollen teilen, war mit H1 also fälschbar.

### ADR 47 – Im Tailnet volle Rechte ohne Step-up

*2026-11-30 (spät, Korrektur des Nutzers zu Spec 005, 015 N6 und 016) · gilt; ersetzt ADR 46; ändert 38, 41, 42, 44, 45; von außen ergänzt durch ADR 52*

- **Kontext:** Step-up und Passkeys sperrten den Nutzer aus bzw. brachten im Tailnet keinen echten zweiten Faktor.
- **Entscheidung:** Im Tailnet darf ein Login aus der Allowlist im Broker alles: ansehen, OpenBao einrichten, entsperren, Geheimnisse eintragen und löschen, freigeben, verlängern, Sperre aufheben, privilegierte Aktionen freigeben, Konten verwalten. Akteur `tailnet:<login>`.
- **Begründung:** Kein Henne-Ei mehr bei der Ersteinrichtung; der Tailscale-Login ist selbst durch GitHub mit 2FA geschützt.
- **Verworfen:** Step-up über GitHub via pocket-server (ADR 46); Passkey-Step-up (ADR 49); Code-Tausch im Broker für das Tailnet (gegenstandslos); einfache Bestätigung mit Einmal-Code.
- **Preis:** Wer ein Tailnet-Gerät mit erlaubtem Login hat, darf alles; ein lokaler Prozess, der Tailnet-Kopfzeilen nachahmt, ebenfalls (ADR 48).

### ADR 48 – Nicht fälschbare Tailnet-Zone als Vorbedingung für H1

*2026-11-30 (spät) · entschieden; Prüfung gebaut, Umsetzung **nicht gebaut**; ändert ADR 41*

- **Kontext:** Seit ADR 47 ist die Tailnet-Zone der einzige Schutz der Broker-Seite. Über TCP an `127.0.0.1` kann jeder lokale Prozess die Kopfzeilen von `tailscaled` setzen.
- **Entscheidung:** `tailscale serve` zeigt auf einen Unix-Socket der Frontdoor (`unix:/pfad`), den nur `tailscaled` und nginx öffnen dürfen. `hardening_zone_problems` (`pocket-hardening check`) meldet jeden Tailnet-Handler, der nicht auf `unix:` zeigt; bis dahin lässt sich H1 nicht einschalten.
- **Begründung:** An einem Unix-Socket entscheiden Dateirechte, wer verbinden darf.
- **Verworfen:** Step-up als Ausgleich (ADR 47); H1 trotz fälschbarer Zone (eine Rolle hätte über `/broker/` die Rechte des Nutzers).
- **Offen:** ob `tailscale serve` an Unix-Socket-Ziele dieselben Kopfzeilen setzt; Rechte und Ort des Sockets (Kapitel 13).

### ADR 49 – Keine Passkeys

*2026-11-30 · gilt (Entscheidung, etwas nicht zu tun)*

- **Kontext:** Passkeys waren als Step-up im Broker gebaut (ADR 38, 39, 42, 44), wurden auf dem Server nie eingerichtet und sperrten den Nutzer aus.
- **Entscheidung:** Keine Passkeys (WebAuthn), weder als Anmeldung noch als Step-up, auch nicht optional. Code und `py_webauthn` entfernt; die Tabelle `passkeys` wird beim Start gelöscht; `pocket-broker passkey-reset` entfällt.
- **Begründung:** Tailnet und GitHub decken die Zonen ab.
- **Preis:** Es gibt keinen Faktor mehr, den eine Rolle mit Shell sicher nicht fälschen kann; den soll die Zonenbindung liefern (ADR 48).

### ADR 50 – Kein Web- bzw. Master-Passwort

*2026-11-30 · gilt (Nachtrag N2 zu Spec 015)*

- **Entscheidung:** Kein Passwort für die Frontdoor, auch nicht als lokaler Notzugang: `POST /auth/login` 410, `PDC_WEB_PASSWORD_HASH` und `PDC_WEB_LOGIN_MODE` ignoriert, alte Passwort-Sitzungen gelöscht, argon2-cffi entfernt, `pocket-web-password` abgekündigt. Notzugang per Einmal-Link vom Terminal, nur lokal.
- **Begründung:** Ein Passwort ist ein eigenes Geheimnis auf dem Server mit Bremse und Pflege; als Angriffsfläche zum Raten fällt es weg.
- **Preis:** Fällt GitHub aus, gibt es öffentlich keine neue Anmeldung (Kapitel 11).

### ADR 51 – Konten-Allowlist im Broker

*2026-11-30 · gilt ([Spec 017](../../specs/017-web-konten/plan.md)); `/broker/` auch von außen nur für den Eigentümer seit ADR 52*

- **Kontext:** Gäste mit eigenem GitHub-Konto sollen einzelne Seiten sehen.
- **Entscheidung:** Liste im Broker („Webseite: GitHub-Konten“) mit numerischer Konto-ID als Schlüssel, Login nur Anzeige (aufgelöst über `api.github.com/users/<login>` ohne Token); genau ein Eigentümer (alle Seiten, nicht entfernbar, übertragbar, allein für `/broker/`); Seiten je Konto; 2FA für alle. Auslieferung als eigene Credential-Datei `github-accounts` über den Spool; Sitzungen je Konto gebunden. Seitenrechte in `/auth/check` aus `X-PDC-Site` **und** `X-Original-URI`. Rückfall ohne Liste: `PDC_GITHUB_ALLOWED_ID`.
- **Begründung:** Die Liste ist kein Geheimnis und soll auch bei versiegeltem Tresor gelten. Zwei Quellen für den Seitennamen: Eine gefälschte Kopfzeile kann nur verbieten, nie erlauben.
- **Verworfen:** IDs als Feld im Dienst-Zugang `github-oauth` (jede Änderung bräuchte den entsperrten Tresor); Login als Schlüssel (umbenennbar); Seitenname aus nur einer Quelle.

### ADR 52 – Seitenzonen und Broker von außen mit eigenem Step-up

*2026-11-30 · gilt ([Spec 018](../../specs/018-broker-oeffentlich/spec.md)); ändert ADR 47 (Broker nicht mehr nur im Tailnet) und 51; **Step-up-Teil in (b) ersetzt durch ADR 70** (2026-12-01)*

- **Kontext:** Der Nutzer will den Broker unterwegs ohne Tailscale nutzen und alle Seiten auf der Startseite sehen. Ein Step-up über pocket-server wäre mit H1 fälschbar (ADR 46).
- **Entscheidung:**
  - (a) **Zone je Seite** als bewusst gesetztes Attribut: `public` (Standard), `owner-only`, `tailnet-only` (`pocket-site … --zone`). Startseite von außen zeigt alle Seiten, die das Konto öffnen darf; `tailnet-only` grau ohne Link. Grundsatz: keine Seite und kein Asset ohne Anmeldung. **Nachtrag 2026-11-30:** Alle Seiten sind für den angemeldeten Nutzer auch von außen hinter dem GitHub-Login erreichbar; `tailnet-only` nur als bewusste Ausnahme. Öffentlich immer 404: Geräte-API, `/internal/*`, `/health`, `/inbox`.
  - (b) **`/broker/` von außen nur für den Eigentümer** (`owner-only`, abschaltbar mit `POCKET_FRONTDOOR_BROKER_PUBLIC=0`): Ansehen mit der GitHub-Sitzung; jede Änderung nur nach einem **Step-up, den der Broker selbst prüft**: eigener OAuth-Ablauf (state, PKCE-Verifier im Broker, Ablauf-Cookie), Rückruf über **dieselbe einzige Callback-URL** `/auth/github/callback`, die Frontdoor leitet `state=brk.…` an den Broker; Code-Tausch mit eigener Kopie des Client-Secrets; Eigentümer-ID und `two_factor_authentication: true`; gilt 5 Minuten; Akteur `github:<login>`.
- **Begründung:** Der eigene Tausch macht die Prüfung unabhängig von pocket-server; ein Code für das Eigentümerkonto entsteht nur mit dessen Zustimmung, ein fremder Code passt nicht zum Verifier.
- **Verworfen:** jede Seite außer der Geräte-API automatisch öffentlich (Upstream-Dienste können APIs ohne eigene Anmeldung sein); Tailnet-only-Seiten von außen verstecken (der Nutzer will die Übersicht); verlinken und 404 (irreführend); Step-up über pocket-server (ADR 46); `/broker/` weiter nur im Tailnet; rechte-mindernde Aktionen ohne Step-up (einfacher: ein Akteur aus einer Quelle); eigener Rückruf-Unterpfad `/auth/github/callback/broker` (GitHub nimmt Unterpfade nur mit *wildcard matching* der App an).
- **Preis:** Von außen ist das GitHub-Konto mit 2FA der einzige Faktor, und GitHub fragt bei erlaubter App nicht erneut nach dem Passwort; größere Angriffsfläche (Kapitel 11).

## Neue Dienste und Doku (ADR 53–63)

### ADR 53 – Bilderrahmen-Upload als eigene Unit

*2026-11-30 · gebaut, standardmäßig aus (`POCKET_CONCIERGE_FRAME_PUSH`); abgelöst durch den PicPak-Adapter des Kartenverteilers (ADR 59), sobald der Nutzer `POCKET_CONCIERGE_KARTEN_PICPAK=upload` setzt ([Spec 020](../../specs/020-bilderrahmen-upload/spec.md))*

- **Kontext:** Die Tageskarte soll automatisch auf den Rahmen; der Upload braucht ein Token beim Rahmen-Dienst.
- **Entscheidung:** Eigene Unit `pocket-frame-push.service` mit Broker-Identität `dienst:pocket-frame-push` und eigener Freigabe; Dauerläufer mit 5-s-Abfrage von `pdc.db` (nur lesend); Rahmentag mit Wechsel 05:30 in `POCKET_CONCIERGE_TZ`; höchstens ein Upload je 60 s und Rahmen, nur bei geändertem SHA-256; `Retry-After`, Backoff, je ein Hinweis bei 75/77.
- **Begründung:** Eine Rollen-Freigabe hätte der Rolle beliebige Uploads erlaubt; die Unit-Identität ist einzeln entziehbar und im Protokoll eindeutig. Dauerläufer, damit Sperrfristen sekundengenau gelten.
- **Verworfen:** Upload aus einer Rolle; Timer jede Minute; Hook in pocket-server; eigener Timer für 05:30.

### ADR 54 – PicPak mit eigenem Layout und vier Farben

*2026-11-30 · gilt ([Spec 021](../../specs/021-picpak-farbe/spec.md)); präzisiert ADR 36*

- **Kontext:** Auf dem echten Rahmen schnitt die Blende Wochentage, Stempel und „+n weitere“ ab, und der Rahmen kann Farbe.
- **Entscheidung:** Eigenes Layout mit 16 px weißem Rand (Nutzfläche 368×268), Listen 7 Zeilen (ADR 64: 8, seit ADR 69 fest 3 + 3 und „Gerade dran“); genau Schwarz, Weiß, Rot, Gelb als Paletten-PNG (`dither=none`); Schrift nur in lesbaren Kombinationen (geprüft); Themes `rot` (Standard) und `gelb` (`PDC_PICPAK_THEME`); eigener Zeichenweg `drawPicpak` in `render.js`, Parität über Referenzbilder je Theme.
- **Begründung:** Eigenes Layout hält Playdate und Web unverändert.
- **Verworfen:** Layout 400×240 verschieben und verkleinern; RGB-PNG; Farben per Dithering; nur ein Farbschema.

### ADR 55 – Architektur-Seite aus eigenem Generator

*2026-11-30 · gilt, standardmäßig an ([Spec 019](../../specs/019-architektur-ui/research.md)); in Spec 019 als Arbeitsnummer ADR 53*

- **Kontext:** Der Nutzer will Specs (mit Phase und offenen Fragen) und arc42 aller Repos lesen, hinter der Anmeldung.
- **Entscheidung:** Statische Seite `/architektur/` aus einem Python-Generator mit `markdown-it-py` (Distributionspaket), nur aus dem committeten Stand, ohne Netz, Timer jede Minute, Neubau nur bei neuem Commit.
- **Begründung:** Die besonderen Teile (Repos automatisch, Spec-Phasen, Diagramm-Prüfung) wären ohnehin eigener Code; ein Paket, volle Kontrolle über Sicherheit und Datenschutz.
- **Verworfen:** MkDocs Material (rund 25 pip-Pakete, ein Projekt je Repo, rohes HTML schwer abzuschalten); Docusaurus (Node mit Hunderten Paketen); dynamisch in pocket-server (mehr Code an der Anmeldestelle).

### ADR 56 – Diagramme nur als PlantUML C4, lokal gerendert

*2026-11-30 · gilt (Regel des Nutzers für alle Repos, Verfassung 1.2.0 Prinzip VIII); in Spec 019 als Arbeitsnummer ADR 54*

- **Entscheidung:** Diagramme nur als ```` ```plantuml ````-Block mit C4-PlantUML im Markdown, keine Bilddateien; gerendert nur lokal (CI „Docs“, Architektur-Seite) mit `plantuml.jar` (MIT, SHA-256 festgelegt), C4-PlantUML v2.14.0 als Kopie, Profil `ALLOWLIST`; A4 hochkant (≤ 800 × 1200 px), Fokus auf das Warum.
- **Begründung:** Einheitliche, druckbare Diagramme ohne fremden Dienst.
- **Verworfen:** Mermaid (C4 dort experimentell, Layout kaum steuerbar); eingecheckte SVGs (vom Nutzer abgelehnt); PlantUML-Server als Dienst; öffentlicher Renderer (private Repos); C4 aus der Standardbibliothek der Jar.
- **Preis:** Java und Graphviz (etwa 250 MB) auf Server und CI; auf GitHub erscheint nur der Quelltext.

### ADR 57 – Status der Architektur-Seite ohne Token

*2026-11-30 · gilt für den lokalen Teil; GitHub-Teil offen (Spec 022, Phase 6); in Spec 019 als Arbeitsnummer ADR 55/56*

- **Entscheidung:** „Laufend“ und „Freigaben nötig“ zeigen nur lokale Quellen (laufendes `pocket-update`, Zahlen aus `/run/pocket-broker/status.json`); GitHub erscheint als „Status folgt“.
- **Begründung:** Der Nutzer will GitHub-Zugriffe nur über den Broker (ADR 58).
- **Verworfen:** eigenes Lese-Token im Broker für einen Sammler; `gh` mit dem PAT der Bau-Rolle; Browser fragt GitHub.

### ADR 58 – GitHub nur über den Broker

*2026-11-30 · gebaut; wirkt erst nach `sudo pocket-github-mode broker` durch den Nutzer (Standard „direkt“); löst dann ADR 22 ab, präzisiert ADR 9 ([Spec 022](../../specs/022-github-ueber-broker/spec.md))*

- **Kontext:** Das PAT lag im gemeinsamen Home, war für jede Rolle und jede eingeschleuste Anweisung lesbar und galt für alles, was es darf.
- **Entscheidung:** **Fähigkeit statt Geheimnis.** Das PAT liegt nur in OpenBao (Token-Quelle austauschbar). `gh` spricht über `http_unix_socket` mit `/run/pocket-broker/gh.sock`, `git` über `url.<gateway>.insteadOf` mit einem Smart-HTTP-Gateway auf `127.0.0.1:7380`; die Identität kommt aus `SO_PEERCRED` bzw. per `sock_diag` aus der cgroup. Jeder Aufruf wird zu einer kanonischen Aktion (Repo, Operation, Klasse, Bindung) und gegen Repo-Liste und Regeln geprüft; Push mit Quarantäne neben einem Spiegel; Kritisches nur mit einmaliger, gebundener Freigabe; Protokoll mit Hash-Kette. Umstellung mit Probe, Sicherung und Rückweg (`pocket-github-mode`), danach Rotation. `pocket-update` stellt nichts um.
- **Begründung:** Die Rolle kennt weder Token noch Rechteumfang; Unumkehrbares geht nur mit dem Nutzer.
- **Verworfen:** PAT bei den Agenten lassen; fine-grained Token je Rolle (alle Rollen teilen ein Home); Credential-Helper über den Broker (gibt das Token mit `git credential fill` heraus); `GH_HOST` auf einen Proxy, TLS-Aufbruch, eigener Wrapper statt `gh`; Zwischen-Ref auf GitHub statt Quarantäne; eigenes Lese-Token (ADR 57); GitHub App als Token-Quelle **vertagt** (Phase 7, Bot-Identität).
- **Preis:** Mehr Code im Broker, `git` und `graphql-core` im Broker, Spiegel auf der Platte; bis H1 und für root bleibt das Token lesbar.

### ADR 59 – Kartenverteiler als eigener Dienst

*2026-11-30 · gebaut, parallel zum Bestand (`PDC_KARTEN_MODE=parallel`) ([Spec 023](../../specs/023-kartenverteiler/spec.md)); ersetzt die Ausgabeseite des Device-Gateways aus Spec 004 und, nach `POCKET_CONCIERGE_KARTEN_PICPAK=upload`, ADR 53*

- **Kontext:** Jedes Gerät mit dem gemeinsamen Token sah jede Karte; Auswahl, Rendern und Abgleich lagen verteilt.
- **Entscheidung:** `pocket-karten.service` mit eigener SQLite und Sockets `rolle.sock` und `web.sock` unter `/run/pocket-karten/` zwischen Rollen und Geräten: Einliefern mit Quelle aus `SO_PEERCRED` und cgroup, Prüfung mit `cards.py`, Auswahl, Rendern je Profil, Zustellen per Abruf, SSE oder Upload über den Broker (`dienst:pocket-karten`), Abgleich beim Abhaken, Präsenz und Aktualisierungsprofile. Geräte sprechen weiter nur mit pocket-server, der über `PDC_KARTEN_MODE` weiterreicht.
- **Begründung:** Eine Stelle für Auswahl und Abgleich mit eigener Broker-Identität.
- **Verworfen:** Modul in pocket-server (kein eigener Zustand, keine eigene Broker-Identität); Nachrichtendienst (zu groß); PicPak weiter als eigener Prozess (zwei Stellen für Auswahl und Abgleich); Device-Gateway mit Themen-Abos aus Spec 004.

### ADR 60 – Matrix, Vertraulichkeit und Geräteschlüssel

*2026-11-30 · gebaut ([Spec 023](../../specs/023-kartenverteiler/spec.md))*

- **Entscheidung:** Schalter je (Kartentyp, Gerät), neue Typen und Geräte zunächst AUS; Vertraulichkeit `offen`/`vertraulich` mit Vorgabe je Quelle (Concierge `offen`, sonst `vertraulich`), die Karte verschärft nur; maximale Vertraulichkeit je Gerät. Schlüssel `pkd_<id>_<256 Bit>` nur als SHA-256, sperrbar; Kopplung per Gerätecode (nach RFC 8628), Browser per `HttpOnly`-Cookie; das gemeinsame `PDC_TOKEN` lebt als sperrbares Gerät „Playdate (Bestand)“ weiter. Abhaken wird sofort auf allen Geräten vorgemerkt, die Quell-Rolle bestätigt.
- **Nachtrag 2026-12-01 (Vorgabe des Nutzers):** PicPak-Geräte bekommen nur den Typ `heute` (keine anderen Karten, keine Rotation); vorhandene Geräte einmalig umgestellt. `pocket-frame-push` lädt ebenso nur die Tageskarte (Spec 020, FR-014).
- **Begründung:** Vertrauliches erreicht nie ein Gerät über seiner Freigabe; Geräte einzeln sperrbar.
- **Verworfen:** Themen-Abos (kein Begriff von Vertraulichkeit); Schwärzen statt Zurückhalten; harter Schnitt beim gemeinsamen Token; nur lokales „vorgemerkt“.

### ADR 61 – Rechte auf `/karten/`

*2026-11-30 · gebaut ([Spec 023](../../specs/023-kartenverteiler/spec.md)); der Teil „von außen nur ansehen und mindern“ gilt seit ADR 75 nur noch mit H1*

- **Entscheidung:** Seite `owner-only`; im Tailnet alles (Akteur `tailnet:<login>`); von außen nur ansehen und rechte-mindernd ändern (sperren, ausschalten, Freigabe senken); rechte-erweiternde Änderungen (koppeln, einschalten, Freigabe erhöhen) nur im Tailnet. Jede Änderung im verketteten Protokoll.
- **Begründung:** Eine gestohlene Sitzung darf kein Gerät koppeln und keine vertraulichen Karten abziehen.
- **Verworfen:** alles von außen mit Sitzung; Step-up über pocket-server (mit H1 fälschbar). Eigener Step-up wie beim Broker ist vorbereitet, aber nicht gebaut.

### ADR 62 – Eingangs-Queue als eigener Dienst mit Triage

*2026-11-30 · gebaut; Geräte-Eingänge erst nach `sudo pocket-eingang-mode queue` durch den Nutzer (Standard `inbox`); präzisiert ADR 10, setzt Spec 002 um ([Spec 024](../../specs/024-eingangs-queue-triage/spec.md))*

- **Kontext:** Der Nutzer will Eingaben sofort sicher ablegen und sehen, wo sie liegen, unabhängig von der Quota, und eine Stelle für alles, was an ihn zurückgeht.
- **Entscheidung:** `pocket-eingang` mit eigener SQLite, Sockets `rolle.sock` (Rechte je Prozess-Identität) und `web.sock` (`/eingang/`, Zone `public`). pocket-server legt ab und transkribiert weiter selbst. Triage per `claude -p` mit Haiku ohne Werkzeuge, MCP und gespeicherte Sitzung, festes JSON-Schema, Prüfung je Feld, Rückfall nach Regeln; Verbrauch als Rolle `triage` in `pocket-quota`; nie bei Quota-Pause. Concierge zieht Themen-Batches (`pocket-queue claim`); Ausgangs-Queue im selben Dienst; Zustand `triaged` statt `prepared`; Aufbewahrung 90 Tage.
- **Begründung:** Ablegen hängt an nichts, was ausfällt oder Quota kostet; die Triage sagt sofort, wo etwas liegt.
- **Verworfen:** Tabelle in `pdc.db` (keine Identität für CLI-Aufrufe, Triage im Webprozess); Concierge ordnet selbst ein (teuer, wartet auf Quota); reine Regeln (schlechte Themen, bleiben Rückfall); Anthropic-API direkt (eigener Schlüssel außerhalb des Abos); Transkription im neuen Dienst (zweiter Ort für den STT-Schlüssel); Schattenbetrieb (doppelte Karten und Kosten).
- **Preis:** Ein weiterer Dienst, Haiku-Aufrufe je Eingabe, Fehl-Einordnungen möglich.

### ADR 63 – Quittung nur am Herkunftsgerät, Rückkanal zur Queue

*2026-11-30 · gebaut ([Spec 025](../../specs/025-quittung-am-geraet/spec.md)); ohne Außenwirkung, solange `PDC_KARTEN_MODE=parallel` und `PDC_EINGANG_MODE=inbox` gelten; ergänzt ADR 60 und 62*

- **Kontext:** Die Quittung der Eingangs-Queue ging an alle Geräte mit Typ `antwort`, das Herkunftsgerät war unbekannt, und Knöpfe auf der Quittung wären beim Concierge gelandet (Wünsche W1, W3, W4 aus Spec 024).
- **Entscheidung:** (1) **Zielgerät:** Ausgewählte Dienste (`PKK_ZIEL_QUELLEN`, Standard `dienst:pocket-eingang`, `dienst:pocket-server`) dürfen eine Karte an genau ein Gerät richten (`an_geraet`, Geräte-ID); das Ziel schränkt nur ein, Matrix, Sperre und Freigabe gelten weiter, und es gilt für alle weiteren Fassungen. Rollen dürfen es nicht. (2) **Typ `eingang`**, bei interaktiven Geräten von Anfang an AN (Ausnahme von „neue Typen zunächst AUS“), bei Anzeige-Geräten AUS. (3) **Rückkanal:** Antworten auf Karten von Quellen aus `PKK_ANTWORT_ZIELE` gehen an deren Socket (`POST /v1/karten/antwort`) statt an den Concierge, einmal je Fassung. (4) pocket-server legt Name und ID des Geräts in den Request-Scope, die Queue speichert sie.
- **Begründung:** Die Quittung ist die einzige Rückmeldung auf eine eigene Eingabe und gehört nur auf das Gerät, von dem sie kam; die Regel „zunächst AUS“ schützt vor Rollen, die Geräte fluten, nicht vor der eigenen Quittung. Knöpfe wie „Parken“ sind Sache der Queue und sollen weder Auftrag noch Quota kosten.
- **Verworfen:** Zielgerät per Name (nicht eindeutig, änderbar); Zielgerät für Rollen (sollen nach Matrix verteilen); Antworten über den Concierge (kostet Quota, wartet bei Pause); Typ `eingang` zunächst AUS (nach dem Umschalten sähe der Nutzer keine Quittung mehr).
- **Preis:** Ohne bekanntes Gerät (Bestandstoken, Browser ohne Gerätecookie) geht die Quittung weiter an alle Geräte mit Typ `eingang` AN.

### ADR 64 – PicPak mit 8 Listenzeilen und Schwerpunkt

*2026-12-01 · ersetzt durch ADR 69 ([Spec 026](../../specs/026-picpak-acht-zeilen/spec.md)); präzisierte ADR 54*

- **Kontext:** Auf dem Rahmen blieben unter der 7. Zeile 16 px frei; der Nutzer will an manchen Tagen mehr Termine, an anderen mehr To-dos sehen.
- **Entscheidung:** 8 Zeilen zusammen. Optionales Feld `day.focus` (`termine`/`todos`, abends `erledigt`/`verschoben`): die gewählte Liste zuerst bis zu 5, die andere bis zu 3, freie Zeilen zuerst an die gewählte, je höchstens 7; ohne Feld je 3 und Vorrang oben. Platz: erster Abschnitt 1 px höher (y 81), Abstand zwischen den Listen 2 statt 4 px. Server behält 7 je Liste.
- **Begründung:** Der Concierge kennt den Tag und wählt den Schwerpunkt; der Renderer bleibt dumm und rechnet nur die Regel. Playdate und Web ignorieren das Feld.
- **Verworfen:** Zeilenhöhe 17 px (alles gedrängter, 16-px-Kästchen stoßen aneinander); feste Verteilung 4 + 4; Verteilung nach Anzahl ohne Wahl des Concierge.

### ADR 65 – Bilderrahmen zu drei festen Zeiten

*2026-12-01 · gebaut ([Spec 027](../../specs/027-picpak-feste-zeiten/spec.md)); präzisiert ADR 53 und 60*

- **Kontext:** Der Rahmen bekam jede Änderung der Tageskarte (höchstens 1/min). Der Nutzer will genau drei Bilder am Tag, passend zur Tageszeit.
- **Entscheidung:** Uploadzeiten (Standard 05:30, 12:00, 17:00; `POCKET_CONCIERGE_FRAME_PUSH_TIMES` bzw. Profil im Kartenverteiler) öffnen je ein Fenster bis zur nächsten Zeit; darin höchstens ein erfolgreicher Upload der neuesten Tageskarte, Nachholen mit Backoff höchstens bis zum Fensterende. Hat die Karte keine eigene Phase (`day.phase_auto`, vom Server gesetzt), kommt sie aus der Uploadzeit. Standardprofil PicPak im Kartenverteiler: Zeitplan mit diesen Zeiten, ohne „sofort beim Abhaken“.
- **Begründung:** Ein Fenster übersteht Neustart, Tresorpause und eine spät kommende Tageskarte, ohne dass zwischen den Zeiten Bilder wechseln. Der Marker unterscheidet eine bewusst gewählte Phase von einer geschätzten.
- **Verworfen:** Exakter Zeitpunkt ohne Nachholen (bis zu 7 Stunden altes Bild); Phase immer aus der Uploadzeit (überstimmt den Agenten).

### ADR 66 – R1-Creation im Repo, Zugang von außen nur mit Geräteschlüssel

*2026-12-01 · gebaut, Standard aus ([Spec 028](../../specs/028-tageskarte-playdate-r1/spec.md) B); beantwortet die offene Frage „Öffentliche Geräte-API?“, präzisiert ADR 60; Kopplung von außen seit ADR 72 mit denselben Schaltern*

- **Kontext:** Der Rabbit R1 soll die Tageskarte zeigen. Seine Apps („Creations“) sind Webseiten in einer WebView, installiert per QR-Code; der R1 ist nicht im Tailnet und kann sich nicht über GitHub anmelden. Die Geräte-API war nur im Tailnet.
- **Entscheidung:** Die Creation liegt im Repo pocket-concierge unter `clients/r1/` und wird von pocket-server unter `/r1/` ausgeliefert (statisch, ohne Anmeldung, nur Code). Sie nutzt `render.js` (Profil `r1-240x282`), die Assets und die Geräte-API unverändert. Von außen sind `/r1/` und die Geräte-API (`/inbox`, `/events`, `/interaction`, `/task-text`, `/rec/…`) nur erreichbar, wenn der Nutzer beide Schalter setzt: `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` (Frontdoor, gebremst mit `limit_req`) und `PDC_PUBLIC_DEVICES=1` (pocket-server). Dort gilt nur ein Geräteschlüssel `pkd_…`; das gemeinsame Token, Web-Sitzungen, die Kopplung (`/geraet/…`) und `/assets/` bleiben von außen zu. Der Schlüssel kommt im URL-Fragment des QR-Codes auf das Gerät. Eingaben laufen über dieselben Wege wie Web und Playdate (`submit_input`, Weiche `PDC_EINGANG_MODE`).
- **Begründung:** Seite und API mit derselben Herkunft (kein CORS, CSP `connect-src 'self'`), gleiche Version wie Renderer und Server, ein `pocket-update`. Der Geräteschlüssel ist je Gerät, gehasht und sperrbar und damit der passende einzige Nachweis für ein Gerät ohne Anmeldung; zwei Schalter verhindern, dass ein Fehler an einer Stelle die API öffnet.
- **Verworfen:** Eigenes Repo bzw. GitHub Pages (zweite Herkunft, CORS, Kopien von Renderer und Assets); Seite per `pocket-site` (immer mit Anmeldung); gemeinsames Token von außen; Gerätecode-Kopplung von außen (anonyme Anfragen); Schlüssel im Query-String (Protokolle).

### ADR 67 – Voxtral-Key im Rechte-Broker, pocket-server als Dienst-Identität

*2026-12-01 · gebaut ([Spec 029](../../specs/029-transkription-broker/spec.md)), wirkt mit `PDC_VOXTRAL_ZUGANG`; ergänzt ADR 7*

- **Kontext:** Der Mistral-Key lag im Klartext in `server.env` und in der Umgebung von pocket-server, also für jeden Prozess unter derselben Kennung lesbar. Alle anderen externen Tokens liegen schon im Broker.
- **Entscheidung:** Der Key ist ein HTTP-Zugang im Broker (Bindung `POST https://api.mistral.ai/v1/audio/transcriptions`). pocket-server, wo allein transkribiert wird, baut den Multipart-Request selbst und schickt ihn per `pocket-secret http` an den Broker; Identität `dienst:pocket-server` aus der cgroup, eigene Freigabe. Weg über `PDC_VOXTRAL_ZUGANG` am Provider `voxtral`, ohne die Variable bleibt der alte Weg. Fehlerwege wie `pocket-frame-push`: einmal Anfrage, einmal Hinweis, Karten nur mit eigenen Texten. Der Broker bleibt unverändert; Multipart ist für ihn nur ein Body mit `Content-Type`.
- **Begründung:** Ein Ort für Geheimnisse mit Freigabe, Protokoll und Sperre. Die enge Bindung macht den Key selbst bei übernommenem pocket-server nur zum Transkribieren nutzbar. Ein Opt-in-Wort (`voxtral`) für „Audio an Mistral“ bleibt.
- **Verworfen:** Eigener Provider `voxtral-broker` (doppelte Einstellungen, zweites Opt-in-Wort); eigener Transkriptionsdienst mit Unit (Audio müsste zwischen Diensten wandern); Transkription in `pocket-eingang` (bekommt nur Text); Dienst-Zugang mit Credential-Datei (Key läge wieder beim Dienst); Rollen-Socket direkt aus Python (zweite Implementierung von Exit-Codes und Warten).
- **Preis:** Ein Unterprozess je Aufnahme; Grenzen des Brokers gelten (20 MB, 60 s, 60 Aufrufe je Minute). Bei versiegeltem Tresor scheitert die Transkription statt zu warten.

### ADR 68 – Bilderrahmen stündlich mit Start und Abschluss

*2026-12-01 · gebaut ([Spec 030](../../specs/030-picpak-stuendlich/spec.md)); ersetzt die Zeiten aus ADR 65, lockert den Nachtrag „nur Tageskarte“ zu ADR 60; Abschluss seit ADR 77 = Tageskarte in Phase abend statt Abendkarte*

- **Kontext:** Drei Bilder am Tag waren dem Nutzer zu wenig; der Tag soll mit einem Start beginnen und mit einem Abschluss (erledigt/verschoben) enden.
- **Entscheidung:** Uploadzeiten Start 05:30, stündlich 06:00–18:00, Abschluss 19:00 (`POCKET_CONCIERGE_FRAME_PUSH_TIMES` mit Reihen, Profil im Kartenverteiler). Ansicht aus der Position in der Zeitliste (erste morgen, letzte abend, sonst mittag); zur letzten Zeit die Abendkarte (Profilfeld `abschluss`), sonst nie. Fensterregel und Hash-Regel aus ADR 65 bleiben.
- **Begründung:** Stündlich reicht für einen Rahmen an der Wand, der Hash verhindert Uploads ohne neues Bild; die Position macht den Abschluss unabhängig von der Uhrzeit.
- **Verworfen:** Ansicht aus der Uhrzeit; Rotation heute/abend; Upload bei jeder Änderung.

### ADR 69 – Tageskarte fest 3 + 3 mit „Gerade dran“

*2026-12-01 · gebaut ([Spec 032](../../specs/032-tageskarte-gerade-dran/spec.md)); ersetzt ADR 64*

- **Kontext:** Die Verteilung von 8 Zeilen nach Anzahl und Schwerpunkt (ADR 64) ließ das Bild auf dem Rahmen ständig seine Aufteilung ändern. Der Nutzer will einen festen Überblick und in den freien Zeilen sehen, was er mit dem Concierge gerade tut oder bespricht.
- **Entscheidung:** Alle Profile zeigen je Liste fest bis zu 3 Einträge (Tages- und Abendkarte). Neues Feld `day.now` (höchstens 2 × 40 Zeichen, nur Tageskarte) erscheint als dritter Abschnitt GERADE DRAN mit eigenem Icon (Tile 23, Sprechblase): Bilderrahmen bis zu 2 Zeilen, R1 1, Web 400×240 keine, Playdate als letzte Zeile der Rückfall-`elements`. Mit diesem Abschnitt rücken die Zeilen von 18 auf 16 px zusammen, sonst bleibt die Karte wie bisher. `day.focus` wird angenommen und still verworfen. Der Server behält weiter 7 Einträge je Liste.
- **Begründung:** Ein fester Aufbau ist auf einen Blick lesbar und für den Concierge einfacher. „Gerade dran“ ist eine Lage, kein To-do, und gehört deshalb in einen eigenen Abschnitt ohne Kästchen. Drei Köpfe und 8 Zeilen à 18 px passen nicht über die Fußzeile (202 statt 183 px); 16 px entspricht der Höhe der Schrift.
- **Verworfen:** Fußzeile weglassen (der Hinweis „+n weitere“ ist bei 3 + 3 häufig); immer 16 px (die übliche Karte würde ohne Grund gedrängter); `now` auch auf der Abendkarte (Rückblick, kein „gerade“); `focus` mit Hinweis ablehnen (alte Karten des Concierge erzeugten Lärm im Prüfbericht).
- **Preis:** Zwei Zeilenhöhen je nach Inhalt; mehr als 3 Einträge je Liste sieht man nur noch als „+n weitere“.

### ADR 70 – Kein Step-up für den Broker

*2026-12-01 · gebaut ([Spec 034](../../specs/034-broker-ohne-stepup/spec.md)); Entscheidung des Nutzers; ersetzt den Step-up-Teil von ADR 52 (b) und die Regel „frische GitHub-Bestätigung für Änderungen von außen“*

- **Kontext:** Von außen verlangte der Broker für jede Änderung einen eigenen OAuth-Ablauf (ADR 52): Knopf, Sprung zu GitHub, Rückruf über `state=brk.…`, 5 Minuten gültig. GitHub fragt bei einer schon erlaubten App nicht erneut nach dem Passwort; der zweite Durchlauf im selben Browser bewies also wenig und kostete bei jeder Freigabe unterwegs Zeit, Formularentwürfe und eine Kopie des Client-Secrets im Broker.
- **Entscheidung:** Kein Step-up mehr. Wer die Prüfung der Frontdoor besteht (`owner-only`: GitHub-Sitzung des Eigentümers, Login mit 2FA) bzw. im Tailnet die Tailscale-Identität hat, darf auf `/broker/` direkt ändern und freigeben. CSRF-Token, Broker-Sitzung und Herkunftsprüfung bleiben. Akteur von außen ist `github:<login>` des Eigentümers aus der eigenen Kontenliste des Brokers (sonst `github:eigentuemer`); keine Kopfzeile bestimmt ihn. `/auth/github/callback` gehört wieder allein pocket-server; Code, Weiche und die Kopie `pocket-broker.github-oauth` sind entfernt. **Mit H1** bleibt es von außen beim Ansehen (403 `tailnet_only`).
- **Begründung:** Ein Klick statt zweier Durchläufe; weniger Code, ein Geheimnis weniger im Broker. Die eigene Kontenliste ist die Quelle, aus der pocket-server die Konten bezieht; durch `owner-only` kommt nur der Eigentümer. Mit H1 stellt pocket-server unter der Kennung der Rollen die Sitzung aus; ohne Step-up wäre sie dort ein fälschbarer einziger Faktor (ADR 48).
- **Verworfen:** Akteur über eine Kopfzeile `X-PDC-Actor` aus der Antwort von `/auth/check` (per `auth_request_set`, nur in der Broker-location gesetzt): gleich sicher, aber Änderungen an pocket-server, Frontdoor und Broker und eine weitere Kopfzeile, die die Frontdoor leeren muss, ohne anderen Login als die eigene Liste. Step-up nur für rechte-erweiternde Aktionen (wie `/karten/`, ADR 61): vom Nutzer nicht gewollt. Step-up beibehalten und nur bequemer machen.
- **Preis:** Von außen genügt die Web-Sitzung des Eigentümers (bis 7 Tage) für alles im Broker; wer sie aus dem Browser stiehlt, darf freigeben, ohne dass GitHub noch einmal gefragt wird (Kapitel 11). Gegenmittel: abmelden, `POCKET_FRONTDOOR_BROKER_PUBLIC=0`, Sitzungen widerrufen (`PDC_WEB_SESSIONS_NOT_BEFORE`).

### ADR 71 – QR-Code des R1 im Browser auf /karten/

*2026-12-01 · gebaut ([Spec 035](../../specs/035-r1-qr-karten/spec.md)); ergänzt ADR 66*

- **Kontext:** Der QR-Code für die R1-Creation enthält den Geräteschlüssel. Bisher musste der Nutzer den einmal angezeigten Schlüssel kopieren und auf seinem Rechner `tools/r1_qr.py` mit `qrencode` aufrufen; der Schlüssel ging dabei durch Zwischenablage und Terminal und, wenn ein Agent half, durch dessen Sitzung.
- **Entscheidung:** `/karten/` zeichnet beim Anlegen eines `r1` den QR-Code selbst, im Browser, mit `qrcode-generator` 2.0.4 (MIT) als unveränderter Datei unter `karten/pocket_karten/static/vendor/` (Herkunft und SHA-256 daneben). Inhalt wie `r1_qr.py`, Adresse aus `location`, im Feld anpassbar (Port des öffentlichen Eingangs). SVG über das DOM, CSP unverändert. `r1_qr.py` bleibt als zweiter Weg.
- **Begründung:** Der Schlüssel entsteht im Browser und bleibt dort; nichts muss kopiert werden. Eine verbreitete Bibliothek in einer Datei ist weniger eigener, ungeprüfter Code als ein eigener Encoder; der Test dekodiert ihr Muster unabhängig und vergleicht den Inhalt mit `r1_qr.py`.
- **Verworfen:** Bibliothek per CDN (fremder Dienst, CSP lockern); Online-Generator (Schlüssel bei Dritten); eigener Encoder (mehr Code); QR-Bild vom Server (Schlüssel in einer weiteren Antwort, kein Gewinn); Adresse fest aus `location` (Tailnet-Adresse passt nicht, solange der öffentliche Eingang auf `:8443` liegt).
- **Preis:** 56 KB Fremdcode im Repo, Aktualisierung von Hand nach `vendor/README.md`.

### ADR 72 – Playdate-App aus der CI, Kopplung am Gerät

*2026-12-01 · gebaut ([Spec 037](../../specs/037-playdate-build-kopplung/spec.md)), Kopplung von außen nur mit den Schaltern aus ADR 66; ändert den Punkt „keine Kopplung von außen“ von ADR 66*

- **Kontext:** Der Nutzer soll die Playdate-App nicht selbst mit dem SDK bauen. Das Repo ist öffentlich, also auch alle Artefakte einer Action; bisher standen Serveradresse und Schlüssel aber in einer `config.lua`, die beim Bauen dabei sein musste. Der Playdate kann kein Tailscale; ein Server im Netz ist für ihn nur über den öffentlichen Eingang erreichbar, und dort war die Gerätecode-Kopplung bewusst zu (ADR 66).
- **Entscheidung:** (1) Workflow `pdx-build.yml` baut die App je Push unter `playdate/**` (SDK 3.1.2 je Lauf mit SHA-256, kein Cache, Fork-Sperre, Actions per SHA), Artefakt `PocketConcierge-<sha7>.pdx.zip`, Release-Anhang bei Tags `playdate-v*`. (2) Der Build enthält weder Adresse noch Schlüssel: Die App fragt beim ersten Start nach der Adresse (`[http://]host[:port]`, Standard https), koppelt sich per Gerätecode (Spec 023) und speichert beides im Datastore; Systemmenü „Neu koppeln“, „Server ändern“. `config.lua` bleibt nur als optionales Overlay für Entwickler (eigene `config.pdz`, mit `pcall` geladen; `import` entfällt, weil `pdc` bei fehlenden Imports abbricht). (3) Mit `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` und `PDC_PUBLIC_DEVICES=1` sind von außen zusätzlich genau `POST /geraet/v1/kopplung` (Frontdoor-Bremse 6/min) und `/geraet/v1/kopplung/abholen` (Geräte-Bremse) erreichbar, beide mit 4 KB Körper; übrige `/geraet/…` und `/assets/…` bleiben 404.
- **Begründung:** Ein Geheimnis im Build wäre öffentlich; ein Build je Nutzer bräuchte SDK oder private Secrets. Der Gerätecode ist der vorhandene, geprüfte Weg für Geräte ohne Anmeldung, und der Playdate kann weder QR-Codes lesen noch lange Schlüssel bequem tippen. Die Kopplung von außen gibt keinen Zugang ohne den Eigentümer: Einen Schlüssel gibt es nur, wenn er den Code auf `/karten/` (owner-only) bestätigt, und nur mit dem 32-Byte-Geheimnis der Kopplung, nie mit dem Code. Anonyme Anfragen können höchstens Kopplungen einer Stunde aufbrauchen (Verfügbarkeit, keine Rechte). Derselbe Schalter, weil jeder Playdate im Netz beides zugleich braucht.
- **Verworfen:** Schlüssel oder Adresse als GitHub-Secret in den Build (öffentliches Artefakt); privater Build je Nutzer (SDK-Lizenz, Aufwand); Schlüssel am Gerät eintippen (64 Zeichen mit der Kurbel); eigener dritter Schalter nur für die Kopplung (immer gemeinsam nötig, mehr Zustände); `import "config"` mit leerer Platzhalterdatei im Repo (verführt zum Einchecken echter Werte).
- **Preis:** Kopplung ist von außen anonym erreichbar, sobald der Nutzer Geräte von außen erlaubt; ein Angreifer kann sie bis zu einer Stunde blockieren. Der Schlüssel liegt im Klartext im Spielspeicher des Playdate (wie vorher in `config.lua`); Gegenmittel ist das Sperren auf `/karten/`.

### ADR 73 – Karte bei Abruf prüfen, Bilderrahmen holt sein Bild selbst

*2026-12-01 · gebaut ([Spec 039](../../specs/039-karte-bei-abruf/spec.md), [Vertrag](../../specs/039-karte-bei-abruf/contracts/picpak-pull.md)); Entscheidung des Nutzers; ersetzt das Aktivieren aus Spec 023 (FR-040) und, nach `POCKET_CONCIERGE_KARTEN_PICPAK=pull`, die festen Uploadzeiten aus ADR 65 und 68*

- **Kontext:** Zwischen zwei Lieferungen des Concierge veraltete die Tageskarte: Die Phase blieb „Morgen“, ein vergangener Termin stand oben, bis eine neue Karte kam. Der Bilderrahmen bekam sein Bild nach einem festen Zeitplan, unabhängig davon, wann er wirklich aufwacht. Der Nutzer hat entschieden: Der Concierge wird nie von selbst oder nach Uhrzeit tätig; Auslöser ist immer, dass sich ein Gerät meldet.
- **Entscheidung:** (1) `Verteiler.check` läuft bei jeder Meldung eines Geräts (`/inbox` immer, `/events` beim Verbinden und danach höchstens alle 5 min, Bild-Abruf). Er frischt die Tageskarte deterministisch auf (Phase bei `phase_auto`, vergangene Termine aus `time` `HH:MM` bzw. `HH:MM-HH:MM`, ohne Ende 60 min, vor 05:30 = nach Mitternacht; `day.now` nach 2 h) als abgeleitete Fassung, höchstens eine je Minute, und fordert nur fehlenden Inhalt beim Concierge an: Tageskarte und (ab 19:00) Abendkarte je einmal am Tag, „Termine nachfüllen“ höchstens stündlich. Kein Timer. (2) Der PikPakFeeder ruft beim Kontakt eines Rahmens synchron `GET /geraet/v1/picpak/bild` auf (Abruf-Schlüssel `pkd_…` nur für die Art `picpak`, `If-None-Match`, nächste Weckzeit) und bekommt PNG, 304 oder 204; ETag ohne Stempel. Die Ansicht folgt der Abrufzeit, der Abschluss kommt ab der letzten Profilzeit oder, wenn die nächste Weckzeit nach dem Tageswechsel liegt, schon in der Phase „abend“. Erreichbar nur mit den Schaltern aus ADR 66, eigene Frontdoor-Bremse. (3) Neuer Schalterwert `pull`: kein Upload, `pocket-frame-push` aus; Standard bleibt `schatten`.
- **Begründung:** Der Server weiß beim Abruf alles, was er für Phase und vergangene Termine braucht; dafür muss kein Modell geweckt werden. Was nur der Concierge kann, fragt er einmal je Anlass an, also wird er nicht öfter geweckt als vorher, sondern seltener (kein 30-Minuten-Wiederholen). Der Rahmen zeigt den Stand seiner Weckzeit statt den eines fremden Zeitplans. Eingehend prüfen wir einen Geräteschlüssel wie bei R1 und Playdate; ausgehend braucht es kein Token mehr im Broker.
- **Verworfen:** Timer oder Prüfung im Hintergrund (Vorgabe des Nutzers); Feeder holt per Cron vorab (Shared Hosting ohne Hintergrundprozesse, wäre wieder zeitgesteuert); wir pushen bei jeder Meldung per Webhook (zwei Richtungen, Bild käme erst beim nächsten Kontakt); Rendern je Gerät statt abgeleiteter Fassung (Vorschau und Verlauf zeigten anderes als das Gerät); neues DSL-Feld `end` (`HH:MM-HH:MM` reicht); Broker im Pull (verwahrt Geheimnisse für ausgehende Zugriffe, eingehend kein Gewinn); Alterskriterium „Karte älter als 3 h“ (weckte den Concierge bei stündlichem Rahmen bis zu 14-mal am Tag).
- **Preis:** Ein weiterer öffentlicher `GET`-Pfad nach den Schaltern; der Abruf-Schlüssel liegt (verschlüsselt) beim Feeder; der Rahmenkontakt im Feeder wartet bis zu 4 s auf uns. Termine ohne erkennbare Uhrzeit bleiben stehen, bis der Concierge liefert.

### ADR 74 – Matrix nur für die Tageskarten, alles andere Overlay

*2026-12-01 · gebaut ([Spec 040](../../specs/040-karten-aufraeumen/spec.md)); Entscheidung des Nutzers; ersetzt die Regel „neue Typen zunächst AUS“ aus ADR 61 bzw. Spec 023 und die Ausnahme für `eingang` (Spec 025); `abend` entfällt mit ADR 77*

- **Kontext:** Die Matrix hatte acht Typen und wuchs mit jedem neuen Typ einer Rolle. Seit Spec 033 zeigen Web, Playdate und R1 eine Übersicht (Tages- oder Abendkarte) und alles andere als Fenster darüber; ob eine Antwort erscheint, war damit faktisch keine Einstellung mehr, ein vergessener Schalter verschluckte sie aber still.
- **Entscheidung:** Schaltbar sind nur `heute` und `abend` (neue Geräte: beide an, Vorlage überträgt nur sie). Jeder andere Typ ist Overlay: an interaktiven Geräten immer an, an nicht-interaktiven (Bilderrahmen) immer aus; `is_on` fragt dafür nur die Art des Geräts, `set_matrix` lehnt mit 400 `typ_fest` ab. Bestand einmalig per Meta `matrix_nur_tageskarten`: interaktive Geräte bekommen `heute`, `abend` und die Overlays an, PicPak nur `heute` und `abend`. Vertraulichkeit, Sperre und Zielgerät gelten unverändert.
- **Begründung:** Die Matrix beschreibt, was die Geräte tatsächlich unterscheidet: welche Übersicht sie zeigen. Eine Rolle konnte schon bisher über `antwort` jede Karte an alle interaktiven Geräte geben; die Sperre für neue Typen schützte also wenig.
- **Verworfen:** Overlays als eingeklappte Schalter weiter schaltbar (Nutzer will es nicht); neue Typen weiter zunächst aus (ohne Schalter nie sichtbar); `quota` und `test` gar nicht mehr zustellen (die Quota-Karte ist eine Antwort, die Testkarte kommt ohnehin an der Matrix vorbei).
- **Preis:** Ein interaktives Gerät lässt sich nicht mehr von einzelnen Arten ausnehmen, nur sperren oder über die Freigabe begrenzen.

### ADR 75 – Eigentümer darf auf /karten/ auch von außen alles

*2026-12-01 · gebaut ([Spec 040](../../specs/040-karten-aufraeumen/spec.md)); Entscheidung des Nutzers; Vorbild ADR 70; ersetzt den Teil „von außen nur mindern“ von ADR 61*

- **Kontext:** Auf `/karten/` durfte der Eigentümer von außen nur ansehen und Rechte mindern; koppeln, einschalten, Freigabe erhöhen, entsperren und Testkarten gingen nur im Tailnet. Der Playdate koppelt sich seit Spec 037 aber gerade von außen, und den Broker darf der Eigentümer seit ADR 70 von außen ganz bedienen.
- **Entscheidung:** Kein Unterschied mehr nach Zone: Wer die Prüfung `owner-only` der Frontdoor besteht, darf alles, Akteur `github:eigentuemer`. CSRF und Herkunft bleiben. **Mit H1** bleibt es von außen bei „ansehen und mindern“ (403 `tailnet_only`), der Verteiler liest dazu `POCKET_CONCIERGE_HARDENING`. Geräteschlüssel-Endpunkte bleiben hinter ihren Schaltern (ADR 66, 72). Eingangs-Queue und Web-UI unterschieden für den Eigentümer schon vorher nicht; dort ändert sich nichts.
- **Begründung:** Ein Faktor je Zone gilt seit ADR 70 ohnehin für den Broker, der mehr schützt als die Karten; eine strengere Regel nur hier brachte Umwege (Koppeln am Rechner im Tailnet) ohne echten Gewinn. Mit H1 wäre die Sitzung, die pocket-server unter der Kennung der Rollen ausstellt, ein fälschbarer einziger Faktor (ADR 48).
- **Verworfen:** Step-up für rechte-erweiternde Aktionen (wie ADR 70 abgelehnt); eigener Abschalter (bei Bedarf später, Kapitel 13).
- **Preis:** Wer die GitHub-Anmeldung übernimmt, kann ein eigenes Gerät koppeln und vertrauliche Karten mitlesen (Kapitel 11). Gegenmittel: 2FA mit Hardware-Schlüssel, Sitzungen widerrufen, Gerät sperren, H1.

### ADR 76 – Karteninhalte 7 Tage, keine Bilder

*2026-12-01 · gebaut ([Spec 040](../../specs/040-karten-aufraeumen/spec.md)); Entscheidung des Nutzers; ersetzt die 30 Tage für Fassungen und Zustellungen aus Spec 023*

- **Kontext:** Der Verteiler bewahrte jede Fassung, jede Zustellung und jedes gerenderte PNG des Bilderrahmens 30 Tage auf. Die Bilder lassen sich jederzeit aus der Fassung neu rendern; die Karteninhalte braucht nach einer Woche niemand mehr, ein Archiv der Tageskarten führt der Concierge.
- **Entscheidung:** Keine PNGs in der Datenbank: Tabelle `bilder` einmalig entfernt (`VACUUM`), `zustellungen.bild` hält nur den Hash, das zuletzt gelieferte Bild je Gerät liegt im Speicher (Vorschau auf `/karten/`), alles andere wird bei Bedarf gerendert. Fassungen und Zustellungen werden nach 7 Tagen gelöscht, beim Start und alle 6 Stunden; es bleibt, was an Geräten hängt (je Gerät die letzte zugestellte Tages- und Abendkarte, die Fassung, die ein Rahmen zeigt). Karten ohne Fassung fallen weg. Das Protokoll kürzt weiter nur `prune_audit` mit Anker (90 Tage), jeder Lauf mit Löschungen schreibt `aufgeraeumt` mit Zahlen.
- **Begründung:** Weniger personenbezogene Inhalte auf der Platte, die Datenbank wächst nicht mehr mit Bildern. Der Takt beim Start und alle 6 Stunden gibt es schon; ein Nachttermin wäre eine zweite Uhr ohne Gewinn, und nach dem Einspielen wirkt die Regel sofort.
- **Verworfen:** Nachtwartung als Auslöser (zweite Uhr); letztes Bild je Gerät in der Datenbank (Vorgabe: keine Bilder dauerhaft); Archiv im Verteiler (führt der Concierge).
- **Preis:** Verlauf und Vorschau reichen nur 7 Tage zurück; nach einem Neustart zeigt die Vorschau des Rahmens das neu gerenderte Bild ohne „Stand HH:MM“.

### ADR 77 – Nur noch die Tageskarte, Abschluss als Phase „abend“

*2026-12-01 · gebaut ([Spec 041](../../specs/041-nur-heute/spec.md)); Entscheidung des Nutzers; ändert ADR 35 (`day-summary`), 68 (Abschluss mit Abendkarte), 73 (Auftrag für `abend-T`) und 74 (Matrix `heute`/`abend`)*

- **Kontext:** Abends gab es eine zweite Übersichtskarte, die Abendkarte (`day-summary`, Typ `abend`, `abend-T`). Sie brauchte einen eigenen Schalter in der Matrix, einen Abschluss-Typ im Profil des Rahmens, einen eigenen Auftrag an den Concierge und eine eigene Auswahlregel in Upload, Adapter und Abruf. Inhaltlich war sie nur eine andere Ansicht desselben Tages; Termine und „Gerade dran“ fehlten ihr.
- **Entscheidung:** Es gibt nur die Tageskarte `heute-T`. In Phase `abend` und mit `day.done`/`day.postponed` (DSL 1.9) zeigen alle Geräte statt der To-dos den nächsten Termin, ERLEDIGT, VERSCHOBEN und GERADE DRAN; eine Regel (`cards.is_closing`, Spiegel in `render.js`). Der Bilderrahmen zeigt zum Abschluss die Tageskarte mit erzwungener Phase `abend`. Ab 19:00 fordert der Verteiler einmal je Tag „Abschluss für heute-T“ an (Regel `abschluss` in `PKK_AUFFRISCHEN`). Typ `abend` ist stillgelegt: einmalige Migration `nur_heute` (Matrix-Zeilen und Typ weg, Profil-Abschluss `heute`, zugestellte Abendkarten zurückgenommen), alte Karten bleiben bis zur Frist aus ADR 76. `day-summary` und `--typ abend` nimmt der Server weiter an und macht daraus `heute-T` in Phase `abend` (Hinweis).
- **Begründung:** Eine Karte je Tag ist einfacher für Concierge, Verteiler und Geräte; der Abschluss behält Termine und „Gerade dran“. „Geliefert“ als Bedingung verhindert, dass ab 17 Uhr die To-dos verschwinden, bevor der Abschluss da ist. Altlieferungen umzubiegen statt abzulehnen hält einen Concierge mit alter Vorlage lauffähig.
- **Verworfen:** Abschluss allein an der Phase (ab 17 Uhr leere Listen); Abendkarte als Overlay (wäre auf dem Rahmen nie sichtbar); alte Abendkarten sofort löschen (unumkehrbar, ohne Gewinn); `day-summary` ablehnen (alte Vorlage bräche); drei Listen mit je 3 Zeilen (passt nicht auf 400×240).
- **Preis:** Im Abschluss nur der nächste Termin und je 2 bzw. 3 Einträge; den Abschluss abends ausschalten geht nur zusammen mit der Tageskarte.

## Verworfene Ansätze im Überblick

Sortiert nach Datum. „Vertagt“ heißt: nicht jetzt, später möglich.

| Ansatz | Verworfen am | Warum | ADR |
| --- | --- | --- | --- |
| Lokaler POC vor der Cloud | 2026-11-28 | Der laufende Agent baut den Rest selbst | 5 |
| Azure-VM | 2026-11-28 | rund das Vierfache der Kosten | 8 |
| GitHub-MCP für die Bau-Rolle | 2026-11-28 | erst mit Broker sinnvoll; inzwischen GitHub über den Broker | 22, 58 |
| Eigenes `claude -p` je Geräte-Eingabe im Server | 2026-11-28 | kein Gedächtnis, keine Quota-Pause | 25 |
| Caddy, Reverse-Proxy in Python, systemweites nginx | 2026-11-29 | nicht im Hauptarchiv bzw. viel eigener Sicherheitscode bzw. `www-data` und Port 80 | 32 |
| `/usage` in Sitzungen tippen | 2026-11-29 | stört laufende Arbeit | 33 |
| Node bzw. Browser auf dem Server für PNGs | 2026-11-30 | native Abhängigkeit, pocket-server hinge an node | 36 |
| Externer Secret Manager (KMS, Cloud-Tresor) | 2026-11-30 | „Secret Zero“ läge wieder auf dem Server; Abhängigkeit, Kosten, Ausfallpunkt ([research.md 005](../../specs/005-rechte-broker/research.md), Abschnitt 6) | 37 |
| Broker als Modul in pocket-server; systemd-creds, age oder pass als Hauptweg; eigene Verschlüsselung | 2026-11-30 | keine Grenze nach H1 bzw. keine Freigaben, kein Widerruf, kein Audit | 37 |
| Shamir 2 von 3 | 2026-11-30 | ein Nutzer hält alle Anteile; doppelte Eingabe ohne Trennung; später per `rotate-keys` möglich | 38 |
| Auto-Unseal | 2026-11-30 (vertagt) | Schlüssel läge auf dem Server; nur auf späteren Wunsch | 38 |
| GitHub App statt OAuth App für die Anmeldung | 2026-11-30 (vertagt) | `two_factor_authentication` nur für OAuth-Tokens mit `read:user` dokumentiert | 39 |
| Tailnet auf eigenem Port beim gemeinsamen Eingang; Tailscale Services | 2026-11-30 | keine stärkere Trennung bzw. mehr Einrichtung, Funnel dort nicht dokumentiert | 40 |
| Pflicht-Reviews und signierte Commits als Schutz vor `pocket-update` | 2026-11-30 | scheitern am einen Konto bzw. an „web-flow“ | 41 |
| Katalog privilegierter Aktionen im Broker; Ausführung im Helfer-Prozess; Step-up-Fenster für Freigaben | 2026-11-30 | Broker ist nicht root; Kindprozesse unsicher; gestohlene Sitzung gäbe 15 Minuten root | 44 |
| Anmeldemodi `password`, `both`, `github` | 2026-11-30 | ein Weg je Zone | 45 |
| Step-up über GitHub, bestätigt von pocket-server | 2026-11-30 (am selben Tag gebaut und entfernt) | Tailnet reicht; Bestätigung über eine Kennung, die Rollen teilen | 46, 47 |
| Einfache Bestätigung und Einrichtungscode (`setup-code`) | 2026-11-30 | mit ADR 47 überflüssig | 47 |
| Passkeys (WebAuthn) als Anmeldung oder Step-up | 2026-11-30 | nie eingerichtet, sperrten aus; Tailnet und GitHub reichen | 49 |
| Web- bzw. Master-Passwort, auch als lokaler Notzugang | 2026-11-30 | eigenes Geheimnis mit Pflege und Bremse; ersetzt durch Tailscale-Identität, GitHub und Einmal-Link | 45, 50 |
| Konto-IDs im Dienst-Zugang `github-oauth`; Login als Schlüssel | 2026-11-30 | bräuchte entsperrten Tresor bzw. umbenennbar | 51 |
| Jede Seite außer der Geräte-API automatisch öffentlich; Tailnet-only-Seiten von außen verstecken | 2026-11-30 | Upstream-Dienste ohne eigene Anmeldung; der Nutzer will die Übersicht | 52 |
| Eigene Callback-URL `/auth/github/callback/broker` | 2026-11-30 | GitHub nimmt Unterpfade nur mit *wildcard matching*; stattdessen `state=brk.…` (selbst entfallen mit ADR 70) | 52 |
| Upload aus einer Rolle; Minutentimer; Hook in pocket-server | 2026-11-30 | Rolle dürfte beliebig hochladen; Sperrfristen ungenau | 53 |
| RGB-PNG und Dithering für den Rahmen | 2026-11-30 | Farben nicht exakt, Text unruhig | 54 |
| MkDocs Material, Docusaurus für die Architektur-Seite | 2026-11-30 | viele Pakete, Spec-Stand trotzdem eigener Code | 55 |
| Mermaid; eingecheckte SVGs; PlantUML-Server; öffentlicher Renderer | 2026-11-30 | Regel des Nutzers: nur PlantUML C4 im Markdown, nur lokal gerendert | 56 |
| Separates Lese-Token für die Architektur-Seite | 2026-11-30 | weiteres Geheimnis für einen Dienst; Profil „nur lesen“ im Broker reicht | 57, 58 |
| PAT bei den Agenten lassen; fine-grained Token je Rolle | 2026-11-30 | für jede Rolle und Prompt-Injection lesbar, kein Protokoll, keine Freigabe | 58 |
| Credential-Helper über den Broker für `git` | 2026-11-30 | gibt der Rolle das Token mit `git credential fill` | 58 |
| `GH_HOST` auf einen lokalen Proxy, TLS-Aufbruch, eigener Wrapper statt `gh` | 2026-11-30 | lokale CA, umgeschriebene Pfade, verlorener Funktionsumfang | 58 |
| Zwischen-Ref auf GitHub statt Quarantäne | 2026-11-30 | Objekte lägen vor der Entscheidung auf GitHub | 58 |
| GitHub App als Token-Quelle für den Broker | 2026-11-30 (vertagt, Spec 022 Phase 7) | PAT reicht für einen Nutzer; App bringt später eine Bot-Identität | 58 |
| Device-Gateway mit Themen-Abos (Spec 004); Kartenverteilung in pocket-server | 2026-11-30 | kein Begriff von Vertraulichkeit; kein eigener Zustand, keine Broker-Identität | 59, 60 |
| Gemeinsames Geräte-Token hart abschalten | 2026-11-30 | Playdate fiele bis zum Neukoppeln aus | 60 |
| Rechte-erweiternde Änderungen auf `/karten/` von außen mit normaler Sitzung | 2026-11-30 | gestohlene Sitzung könnte koppeln und vertrauliche Karten abziehen | 61 |
| Queue als Tabelle in `pdc.db`; Concierge ordnet selbst ein; Anthropic-API direkt; Schattenbetrieb | 2026-11-30 | keine Identität für CLI-Aufrufe; teuer; eigener Schlüssel; doppelte Karten | 62 |
| Zielgerät per Name; Zielgerät für Rollen; Knöpfe der Quittung über den Concierge | 2026-11-30 | nicht eindeutig; Rollen verteilen nach Matrix; kostet Quota | 63 |
| R1-Creation in eigenem Repo oder auf GitHub Pages; gemeinsames Token oder Gerätecode-Kopplung von außen; Schlüssel im Query-String | 2026-12-01 | zweite Herkunft und Kopien; altes Geheimnis bzw. anonyme Anfragen im Internet; Protokolle | 66 |
| Adresse oder Schlüssel als Secret im Playdate-Build; Schlüssel am Gerät tippen; eigener Schalter nur für die Kopplung | 2026-12-01 | öffentliches Artefakt; 64 Zeichen mit der Kurbel; immer gemeinsam nötig | 72 |
| Mistral-Key in `server.env`; Provider `voxtral-broker`; eigener Transkriptionsdienst | 2026-12-01 | Key für alle Prozesse der Kennung lesbar; doppelte Einstellungen; Audio zwischen Diensten | 67 |
| Schwerpunkt `day.focus` mit 8 Zeilen; Fußzeile weglassen; `now` auf der Abendkarte | 2026-12-01 | wechselnde Aufteilung; „+n weitere“ ist häufig; Rückblick hat kein „gerade“ | 69 |
| QR-Bibliothek per CDN; eigener QR-Encoder; QR-Bild vom Server | 2026-12-01 | fremder Dienst und lockere CSP; mehr eigener Code; Schlüssel in weiterer Antwort | 71 |
| Eigener GitHub-Step-up des Brokers von außen (5 Minuten, Rückruf `state=brk.…`); Akteur über Kopfzeile `X-PDC-Actor` | 2026-12-01 | zweiter Durchlauf im selben Browser ohne neue Passworteingabe; Kontenliste des Brokers reicht für den Akteur | 52, 70 |
| Eigene Abendkarte; Abschluss allein an der Phase; alte Abendkarten sofort löschen; `day-summary` ablehnen | 2026-12-01 | zweite Karte für denselben Tag; leere Listen ab 17 Uhr; unumkehrbar; alte Vorlage bräche | 77 |
