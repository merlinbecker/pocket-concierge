# 12. Meilensteine

> Teil der [Architektur nach arc42](README.md). Stand: Gesamtdurchgang 2026-11-30.

Legende: [x] gebaut (im Repo, wirksam nach `sudo pocket-update`); [ ] offen. **Schalter (Nutzer)** heißt: gebaut, wirkt erst, wenn der Nutzer umschaltet ([Kapitel 7](07-verteilungssicht.md#schalter-und-standardwerte)). **Im Betrieb prüfen** heißt: gebaut und getestet, aber noch nicht im echten Betrieb bestätigt.

## Überblick

| Nr. | Meilenstein | Stand |
| --- | --- | --- |
| 1 | Bootstrap in der Cloud | erreicht; der Agent baut am eigenen Repo weiter |
| 2 | Web-Kartensimulator | gebaut; Betriebsprüfungen offen |
| 3 | POC Playdate | Server-Teil gebaut, Client nicht auf Hardware erprobt |
| 4 | Dashboard und Scheduler | Wartungsfenster und Erinnerungen gebaut; Lagebild offen |
| 5 | Queue, Gerätewege und Lagebild | Quota, Kartenverteiler, Eingangs-Queue gebaut; Umschalten durch den Nutzer offen |
| 6 | Broker und Zugang | gebaut; GitHub-Werte, GitHub-Umstellung, Zonenbindung und H1 offen |
| 7 | Weitere Geräte | PicPak gebaut; G1, E-Ink mit Abruf, Rabbit R1 offen |
| 8 | Architektur-Seite und Diagramm-Regel | gebaut; andere Repos und GitHub-Status offen |

## 1. Bootstrap in der Cloud

[`bootstrap.md`](../bootstrap.md), [`infra/README.md`](../../infra/README.md)

- [x] Claude Code installiert und in jeder Rolle mit dem Abo angemeldet
- [x] Concierge und Rollen laufen als systemd-Dienste mit Remote Control, Watcher aktiv
- [x] Erste echte Aufgabe: Der Agent baut am eigenen Repo weiter
- [ ] Im Betrieb bestätigen (Nutzer): Server per Pulumi über den GitHub-Workflow angelegt, Zugang nur über Tailscale; Bedienung vom Handy mit Diktat, Trusted Devices an

## 2. Web-Kartensimulator

[Spec 007](../../specs/007-web-poc/spec.md) und Folgende

- [x] Webseite in Playdate-Größe (400×240, 1 Bit), Sprachaufnahme, Upload, Transkription (Voxtral oder lokal)
- [x] Concierge bekommt Eingaben über seine Inbox und antwortet mit Karten (`pocket-card`, [Karten-DSL](../karten-dsl.md))
- [x] Interaktion wie auf dem Playdate: Auswahl, Abhaken (sofort vorgemerkt), Blättern
- [x] Zugang im Tailnet mit Allowlist; von außen zuerst Passwort ([Spec 008](../../specs/008-zugang-von-aussen/spec.md)), seit 2026-11-30 nur GitHub (ADR 45)
- [x] Tileset und Bitmapschrift im Playdate-Format ([Spec 010](../../specs/010-tilemap-und-schrift/spec.md))
- [x] Frontdoor für mehrere Webseiten unter Unterpfaden ([Spec 011](../../specs/011-frontdoor/spec.md))
- [x] Karte bildschirmfüllend, Aktionen-Overlay statt Knöpfen ([Spec 012](../../specs/012-kartendarstellung/spec.md))
- [x] Karte „Heute“ und Ergebniskarte am Abend, DSL 1.3 ([Spec 013](../../specs/013-karte-heute/spec.md))
- [ ] Im Betrieb prüfen: Frontdoor im Tailnet und über Funnel, erste Seite einer Rolle, HTTPS im Tailnet, Mikrofon auf Handy und Laptop, Antwortzeit des Concierge, Tageskarte im Einsatz durch den Concierge
- [ ] Später: Beispielkatalog mit Referenzbildern, Android-App für die G1

## 3. POC Playdate

Server und Karten aus Meilenstein 2 werden weiterverwendet.

- [x] Chunk-Ingest und Transkription auf dem Server; `tools/fake_playdate.py` für Tests ohne Hardware
- [x] Playdate-Client mit Aktionen-Overlay, Checkliste, Abhaken und Kurbel-Rastung, eigener Geräteschlüssel über den Kartenverteiler ([Spec 028](../../specs/028-tageskarte-playdate-r1/spec.md) A, ohne Hardware geprüft)
- [ ] Playdate auf echter Hardware: Aufnahme mit A, Downsampling, Outbox mit Chunks und Retry, Bedienung aus Spec 028 A
- [x] Rabbit R1: Creation unter `/r1/`, Profil `r1-240x282`, Diktat, Zugang von außen nur mit Geräteschlüssel ([Spec 028](../../specs/028-tageskarte-playdate-r1/spec.md) B, ohne Hardware geprüft)
- [ ] Rabbit R1 am Gerät: Mikrofon, Rad, Seitentaste, Push
- [ ] Inbox-Abruf und Renderer mit Tileset und Schrift aus `assets/`; Aktionen-Overlay (DSL 1.2); Layout-Karten (DSL 1.3, bis dahin Rückfall-Elemente)
- [ ] Kopplung mit eigenem Geräteschlüssel (Spec 023)
- [ ] Messung: Zeit vom Loslassen bis zur ersten Karte

## 4. Dashboard und Scheduler

- [x] Nächtliches Wartungsfenster ([Spec 001](../../specs/001-wartungsfenster/), [`backlog/erledigt/wartungsfenster.md`](../backlog/erledigt/wartungsfenster.md))
- [x] Erinnerungen: Timer, dringender Auftrag, Rückfallkarte, Antworten ohne Modell ([Spec 009](../../specs/009-erinnerungen/spec.md)); im Betrieb prüfen
- [ ] Lagebild und Terminal im Web-Dashboard, Lagebild-Subagent

## 5. Queue, Gerätewege und Lagebild

- [x] Quota-Management: Pause bis zum echten Reset, geordnetes Wecken, Warnung und Sparbetrieb, Statistik, Quota-Karte ([Spec 003](../../specs/003-quota-management/spec.md)); im Betrieb prüfen (Statuszeilen-Daten, echtes Wochenlimit)
- [x] Kartenverteiler: Matrix, Vertraulichkeit, Geräteschlüssel mit Kopplung, Abgleich beim Abhaken, Präsenz und Zeitplan, `/karten/` ([Spec 023](../../specs/023-kartenverteiler/spec.md), ersetzt Spec 004)
- [x] Eingangs-Queue mit Triage, Themen-Batches, Ausgang, `/eingang/` ([Spec 024](../../specs/024-eingangs-queue-triage/spec.md), setzt Spec 002 um)
- [x] Quittung nur am Herkunftsgerät mit Knöpfen, Rückkanal zur Queue ([Spec 025](../../specs/025-quittung-am-geraet/spec.md), ADR 63)
- [x] PicPak-Tageskarte mit 8 Listenzeilen und Schwerpunkt `day.focus` ([Spec 026](../../specs/026-picpak-acht-zeilen/spec.md), ADR 64; abgelöst durch Spec 032)
- [x] Tageskarte fest 3 + 3 mit „Gerade dran“ (`day.now`) auf Bilderrahmen, R1 und Playdate ([Spec 032](../../specs/032-tageskarte-gerade-dran/spec.md), ADR 69)
- [x] Bilderrahmen zu drei festen Zeiten, Phase aus der Uploadzeit ([Spec 027](../../specs/027-picpak-feste-zeiten/spec.md), ADR 65)
- [x] Bilderrahmen stündlich mit Start und Abschluss ([Spec 030](../../specs/030-picpak-stuendlich/spec.md), ADR 68)
- [x] Nur noch die Tageskarte, Abschluss am Abend als Phase `abend` mit Erledigt/Verschoben, DSL 1.9 ([Spec 041](../../specs/041-nur-heute/spec.md), ADR 77)
- [ ] Schalter (Nutzer): Geräte neu koppeln, `PDC_KARTEN_MODE=karten`, `POCKET_CONCIERGE_KARTEN_PICPAK=upload`
- [ ] Schalter (Nutzer): `sudo pocket-eingang-mode queue`; danach Import der bisherigen Meldungsdatei in den Ausgang
- [ ] Step-up von außen für `/karten/` und `/eingang/`
- [ ] Adapter für E-Ink mit Abruf, G1 und Rabbit R1 (braucht eine Entscheidung zur öffentlichen Geräte-API, Kapitel 13)

## 6. Broker und Zugang

[Spec 005](../../specs/005-rechte-broker/spec.md) und Folgende. Entschieden und gebaut am 2026-11-30.

- [x] `pocket-broker` vor OpenBao: Einrichtung und Entsperren per Webseite, Anfragen, Freigaben, stellvertretender HTTP-Request, Dienst-Zugänge, verkettetes Protokoll; Ende-zu-Ende gegen eine Attrappe des Bilderrahmen-Dienstes
- [x] Anmeldung über GitHub (Spec 015 Teil A und B), Notzugang lokal, gemeinsamer Eingang auf 443 hinter Schalter
- [x] Tailnet ohne Web-Anmeldung, öffentlich nur GitHub, kein Passwort, keine Passkeys (ADR 45, 49, 50); im Tailnet volle Rechte im Broker (ADR 47)
- [x] Weitere GitHub-Konten mit Seitenrechten ([Spec 017](../../specs/017-web-konten/spec.md))
- [x] Broker von außen nur für den Eigentümer (bis 2026-12-01 mit eigenem Step-up, seitdem ohne, [Spec 034](../../specs/034-broker-ohne-stepup/spec.md)); Seitenzonen; Grundsatz „keine Seite ohne Anmeldung“ im Test ([Spec 018](../../specs/018-broker-oeffentlich/spec.md))
- [x] Bilderrahmen-Upload als eigene Unit ([Spec 020](../../specs/020-bilderrahmen-upload/spec.md), Standard aus)
- [x] Härtung H1 ([Spec 016](../../specs/016-haertung-h1/spec.md), Standard aus; [Anleitung](../anleitung-haertung.md))
- [x] GitHub über den Broker ([Spec 022](../../specs/022-github-ueber-broker/spec.md), ADR 58)
- [ ] Nutzer: GitHub-Werte im Broker, Probe-Anmeldung, auf Wunsch Schalter für 443
- [ ] Nutzer: echtes Token für den Bilderrahmen, Freigabe, Upload einschalten (`pocket-frame-push` oder PicPak-Adapter)
- [ ] Nutzer: GitHub umstellen (PAT im Broker, Repo-Listen, Probe, `pocket-github-mode broker`), danach Rotation ([Anleitung](../anleitung-github-broker.md))
- [ ] Bauen: nicht fälschbare Tailnet-Zone, `tailscale serve` auf einen Unix-Socket (ADR 48); erst danach H1 einschaltbar
- [ ] Später: GitHub App als Token-Quelle (Spec 022, Phase 7), MCP-Server Dritter, Bestätigung je Aufruf über Geräte-Karten, eigene Kennung für pocket-server (H1b)

## 7. Weitere Geräte

- [x] Kartenprofil `picpak-400x300` mit eigenem Layout und vier Farben, Vorschau im Web ([Spec 014](../../specs/014-profil-picpak/spec.md), [Spec 021](../../specs/021-picpak-farbe/spec.md)); erster Test auf dem echten Rahmen hat Spec 021 ausgelöst
- [ ] Even Realities G1 über MentraOS, E-Ink-Mini-Dashboard
- [ ] Erinnerungen auch auf diesen Geräten

## 8. Architektur-Seite und Diagramm-Regel

[Spec 019](../../specs/019-architektur-ui/spec.md)

- [x] Verfassung 1.2.0 mit Prinzip VIII, Vorlage der Bau-Rolle (ADR 56)
- [x] Werkzeugkette `tools/plantuml/`, CI „Docs“; alle Mermaid-Diagramme umgestellt, Abläufe verdichtet
- [x] Architektur-Seite `/architektur/` mit Generator, Timer, Paketen und Jar (ADR 55)
- [x] arc42-Gesamtdurchgang 2026-11-30 (ADRs strukturiert, Gesamtbild, Schalter, Lesepfad)
- [ ] Diagramm-Regel in den anderen Repos der Bau-Rolle (je eigene kleine Spec)
- [ ] Status aus GitHub über den Broker: Profil „nur lesen“ für `dienst:pocket-architektur` (Spec 022, Phase 6; ADR 57, 58)
