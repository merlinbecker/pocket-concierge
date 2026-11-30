# Backlog

Beschriebene Vorhaben, die die Bau-Rolle plant und umsetzt. Ältere Vorhaben als eigene Datei, neue direkt als Spec unter `specs/` (Status: Spec → Plan → Umsetzung → erledigt). Die Bau-Rolle darf daraus GitHub-Issues machen (`gh issue create --body-file …`) und verschiebt erledigte Dateien nach `erledigt/`.

| Datei | Vorhaben | Status |
| --- | --- | --- |
| [`erledigt/wartungsfenster.md`](erledigt/wartungsfenster.md) | Nächtliches Wartungsfenster: Claude-Code-Updates und Neustarts | erledigt |
| [`specs/002-eingangs-queue/`](../../specs/002-eingangs-queue/spec.md) | Eingangs-Queue: dauerhaftes Ablegen, Zustände, Batches | Spec geklärt |
| [`specs/003-quota-management/`](../../specs/003-quota-management/spec.md) | Quota-Management: Reset-Zeit, Vorrang, Weitermachen nach dem Limit, Statistik, Quota-Karte | umgesetzt (Betrieb prüfen) |
| [`specs/004-device-gateway-push/`](../../specs/004-device-gateway-push/spec.md) | Device-Gateway: Registry, Push/Pub-Sub und Pull für Geräte | Spec geklärt |
| [`specs/005-rechte-broker/`](../../specs/005-rechte-broker/spec.md) | Rechte-Broker vor OpenBao: Geheimnisse, Freigaben, stellvertretende Nutzung, Entsperren, Protokoll, Systemdienst-Freigaben ([Anleitung](../anleitung-broker.md)) | MVP umgesetzt (Betrieb prüfen); seit 2026-11-30 Step-up über GitHub statt Passkeys, Ersteinrichtung mit einfacher Bestätigung; offen: Upload-Dienst Bilderrahmen, „übergeben“, GitHub-PAT, MCP |
| [`specs/006-kartenlogik/`](../../specs/006-kartenlogik/spec.md) | Kartenlogik: Erzeugen, Validieren, Interaktion, Adapter | Spec geklärt |
| [`specs/007-web-poc/`](../../specs/007-web-poc/spec.md) | Web-UI als erster Geräte-POC: Karten 400×240, Voxtral, Concierge, Push | umgesetzt (Betrieb prüfen) |
| [`specs/008-zugang-von-aussen/`](../../specs/008-zugang-von-aussen/spec.md) | Zugang von außen: Funnel nur für die Web-UI, Passwort-Login | umgesetzt (Betrieb prüfen) |
| [`specs/009-erinnerungen/`](../../specs/009-erinnerungen/spec.md) | Erinnerungen: Concierge erinnert rechtzeitig über Timer und Inbox | umgesetzt (Betrieb prüfen) |
| [`specs/010-tilemap-und-schrift/`](../../specs/010-tilemap-und-schrift/spec.md) | Tilemap und Bitmapschrift als Dateien (Playdate-Format), Werkzeuge zum Zeichnen | umgesetzt (Betrieb prüfen) |
| [`specs/011-frontdoor/`](../../specs/011-frontdoor/spec.md) | Frontdoor: mehrere Webseiten unter Unterpfaden mit gemeinsamem Login (nginx, `pocket-site`) | umgesetzt (Betrieb prüfen) |
| [`specs/012-kartendarstellung/`](../../specs/012-kartendarstellung/spec.md) | Kartendarstellung: bildschirmfüllend und scharf, dezenter Rahmen, Aktionen-Overlay statt Knöpfen | umgesetzt (Gerätetest offen) |
| [`specs/013-karte-heute/`](../../specs/013-karte-heute/spec.md) | Karte „Heute“ als festes Layout und Ergebniskarte am Abend (Karten-DSL 1.3, neue Tiles) | umgesetzt (Ansicht im Browser offen) |
| [`specs/014-profil-picpak/`](../../specs/014-profil-picpak/spec.md) | Kartenprofil `picpak-400x300` für einen E-Ink-Bilderrahmen: PNG 1 Bit vom Server, Vorschau im Web, Karten-DSL 1.4 | umgesetzt (Upload-Dienst über den Broker offen) |
| [`specs/015-frontdoor-github-login/`](../../specs/015-frontdoor-github-login/spec.md) | Frontdoor-Anmeldung über GitHub, eine Adresse auf 443 für Tailnet und Internet, Notzugang ([Anleitung](../anleitung-github-login.md)) | umgesetzt; Nachtrag 2026-11-30: Tailnet ohne Anmeldung, öffentlich nur GitHub, kein Web-Passwort; offen: GitHub-Werte eintragen, Probe-Anmeldung, Schalter für 443 auf dem Server; Folgeschritt `tailscale serve` auf Unix-Socket |
| [`specs/016-haertung-h1/`](../../specs/016-haertung-h1/spec.md) | Härtung H1: Rollen ohne allgemeines sudo, eigene Admin-Kennung, privilegierte Aktionen über den Broker, `pocket-update` mit Freigabe ([Anleitung](../anleitung-haertung.md)) | umgesetzt (standardmäßig aus); Vorbedingung jetzt „Broker bestätigt über GitHub“; offen: Einschalten durch den Nutzer, H1b (pocket-server unter eigener Kennung), **vor dem Einschalten:** Step-up über GitHub ist mit H1 von Rollen fälschbar, solange pocket-server unter der Agenten-Kennung läuft (Abhilfe: Broker tauscht den OAuth-Code selbst, PKCE-Verifier beim Broker, Client-Secret als systemd-Credential des Brokers) |
| [`specs/017-web-konten/`](../../specs/017-web-konten/spec.md) | Weitere GitHub-Konten für die Webseite, Seiten je Konto, `/broker/` nur für den Eigentümer | in Arbeit: Server-Teil gebaut (Kontenliste `github-accounts`, Seitenrechte in `/auth/check`); offen: Broker-UI, Frontdoor-Kopfzeile `X-PDC-Site`, Doku |
