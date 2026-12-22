# Specs: Übersicht und Stand

Stand 2026-12-22. Jede Spec trägt oben in `spec.md` eine Statuszeile; ältere Texte bleiben, wie sie waren. Wo eine spätere Entscheidung eine Spec überholt, verweist die Statuszeile auf die neue Spec.

## Was heute gilt

Es gibt nur noch eine Karte, die Tageskarte `heute`, und zwar für alle Geräte. Die Abendkarte und das Layout `day-summary` entfallen; der Abschluss am Abend ist eine Ansicht derselben Karte in der Phase `abend` (Spec 041). Die Tilemap ist das einzige Medium: Der Server rendert jede Karte zu einem Raster aus Tile-IDs, die Geräte zeichnen nur noch Tiles, das Bild für den Bilderrahmen entsteht ebenfalls aus der Tilemap, und das Aktionsmenü fällt weg (Spec 042; gebaut für Server, Bilderrahmen und Playdate, Web und R1 folgen). Karten werden geprüft, wenn sich ein Gerät meldet, nicht nach einem Timer; der Concierge wird nie von selbst tätig, einen eigenen Wecker für ihn gibt es nicht (Spec 039, Spec 038 verworfen). Zwischen Tailnet und außen gibt es für den Eigentümer keinen Unterschied mehr: Wer als GitHub-Eigentümer angemeldet ist, darf im Broker und im Kartenverteiler alles (Spec 034, 040). Die Eingangs-Queue hat Vorrang vor allem anderen (Spec 024). Karteninhalte bleiben 7 Tage, Bilder werden nicht gespeichert (Spec 040).

Spec 042 ist umgesetzt: Import der Tilemap, Renderer, Auslieferung mit Formatweiche, Bild des Rahmens, Playdate, Web und R1 (Pakete A–F); das Entfernen des Altformats (G) folgt mit Zustimmung des Nutzers. Spec 041 ist seit dem Abend des 01.12. auf `main`.

## Alle Specs

Status: **umgesetzt**, **teilweise umgesetzt**, **ersetzt** (die neue Spec steht in der Spalte daneben), **teils ersetzt** (Teile gelten weiter, siehe Statuszeile), **offen** oder **verworfen**.

| Nr. | Titel | Status | Ersetzt durch | Inhalt |
|---|---|---|---|---|
| [001](001-wartungsfenster/spec.md) | Nächtliches Wartungsfenster | umgesetzt | – | Nächtliches Wartungsfenster für Updates und Neustarts, verschiebbar. |
| [002](002-eingangs-queue/spec.md) | Eingangs-Queue | ersetzt | 024 | Erste Fassung der Eingangs-Queue für alle Eingänge. |
| [003](003-quota-management/spec.md) | Quota-Management | umgesetzt | – | Gemeinsame Quota: Limit erkennen, Reset-Zeit, Vorrang, Statistik. |
| [004](004-device-gateway-push/spec.md) | Device-Gateway mit Push und Pub/Sub | ersetzt | 023 | Geräte-Gateway mit Push und Pub/Sub für Karten. |
| [005](005-rechte-broker/spec.md) | Rechte-Broker (Geheimnisse, Freigaben, stellvertretende Nutzung) | umgesetzt, teils ersetzt | 034 | Rechte-Broker mit OpenBao: Geheimnisse, Freigaben, stellvertretende Nutzung. |
| [006](006-kartenlogik/spec.md) | Kartenlogik | teilweise umgesetzt, teils ersetzt | 023 und 042 | Karten prüfen, reparieren, versionieren; kaputtes JSON wird Textkarte. |
| [007](007-web-poc/spec.md) | Web-UI als erster Geräte-POC | umgesetzt, teils ersetzt | 033 und 042 | Web-UI als erstes Gerät. |
| [008](008-zugang-von-aussen/spec.md) | Zugang von außen zur Web-UI | umgesetzt, teils ersetzt | 015 | Web-UI öffentlich über Tailscale Funnel. |
| [009](009-erinnerungen/spec.md) | Erinnerungen | umgesetzt | – | Erinnerungen mit `pocket-remind` und Rückfallkarte ohne Modell. |
| [010](010-tilemap-und-schrift/spec.md) | Tilemap und Bitmap-Schrift als Dateien | umgesetzt, erweitert | 042 | Tilemap und Bitmap-Schrift als Dateien. |
| [011](011-frontdoor/spec.md) | Frontdoor für mehrere Webseiten mit gemeinsamem Login | umgesetzt | – | Frontdoor (nginx) für mehrere Webseiten mit gemeinsamer Anmeldung. |
| [012](012-kartendarstellung/spec.md) | Kartendarstellung – bildschirmfüllend, dezenter Rahmen, Aktionen statt Knöpfen | umgesetzt, teils ersetzt | 042 | Karten bildschirmfüllend mit dezentem Rahmen, Aktionen statt Knöpfen. |
| [013](013-karte-heute/spec.md) | Karte „Heute“ als festes Layout (Karten-DSL 1.3) | umgesetzt, teils ersetzt | 032 und 041 | Tageskarte „Heute“ als festes Layout (Karten-DSL 1.3). |
| [014](014-profil-picpak/spec.md) | Kartenprofil „picpak-400x300“ für einen E-Ink-Bilderrahmen | umgesetzt, teils ersetzt | 021 und 042 | Kartenprofil `picpak-400x300` für den E-Ink-Bilderrahmen. |
| [015](015-frontdoor-github-login/spec.md) | Frontdoor-Anmeldung über GitHub und ein Eingang auf 443 | umgesetzt | – | Anmeldung über GitHub, ein öffentlicher Eingang auf 443. |
| [016](016-haertung-h1/spec.md) | Härtung H1 – Agenten ohne allgemeines sudo, privilegierte Aktionen über den Broker | umgesetzt | – | Härtung H1: Agenten ohne allgemeines sudo, privilegierte Aktionen über den Broker. |
| [017](017-web-konten/spec.md) | Weitere GitHub-Konten für die Webseite | umgesetzt | – | Weitere GitHub-Konten mit Rechten je Seite. |
| [018](018-broker-oeffentlich/spec.md) | Rechte-Broker öffentlich für den Eigentümer, Zonen der Seiten auf der Startseite | umgesetzt, teils ersetzt | 034 | Broker von außen für den Eigentümer, Zonen der Seiten. |
| [019](019-architektur-ui/spec.md) | Architektur-UI für die Repos der Bau-Rolle, Diagramme mit PlantUML C4 | teilweise umgesetzt | – | Architektur-Seite aus Specs und arc42, Diagramme als PlantUML C4. |
| [020](020-bilderrahmen-upload/spec.md) | Automatischer Upload der Karten auf den Bilderrahmen | ersetzt | 039 | Automatischer Upload der Tageskarte auf den Bilderrahmen. |
| [021](021-picpak-farbe/spec.md) | PicPak mit eigenem Layout, Innenabstand und vier Farben | umgesetzt, teils ersetzt | 032 und 042 | PicPak mit eigenem Layout, Innenabstand und vier Farben. |
| [022](022-github-ueber-broker/spec.md) | GitHub über den Broker („Fähigkeit statt Geheimnis“) | teilweise umgesetzt | – | GitHub-Zugriff der Rollen über den Broker statt mit eigenem Token. |
| [023](023-kartenverteiler/spec.md) | Kartenverteiler | umgesetzt, teils ersetzt | 039, 040 und 041 | Kartenverteiler als eigener Dienst: Geräte, Schlüssel, Matrix, Vertraulichkeit. |
| [024](024-eingangs-queue-triage/spec.md) | Eingangs-Queue mit Triage und Ausgang | umgesetzt | – | Eingangs-Queue als eigener Dienst mit Triage und Ausgang. |
| [025](025-quittung-am-geraet/spec.md) | Quittung am Herkunftsgerät | umgesetzt | – | Quittung nur am Herkunftsgerät, Antworten über den Rückkanal. |
| [026](026-picpak-acht-zeilen/spec.md) | PicPak-Tageskarte mit 8 Listenzeilen und Schwerpunkt | ersetzt | 032 | PicPak-Tageskarte mit 8 Zeilen und wählbarem Schwerpunkt. |
| [027](027-picpak-feste-zeiten/spec.md) | Bilderrahmen zu drei festen Zeiten | ersetzt | 030, dann 039 | Bilderrahmen-Upload zu drei festen Zeiten. |
| [028](028-tageskarte-playdate-r1/spec.md) | Tageskarte auf Playdate und Rabbit R1 | umgesetzt, teils ersetzt | 042 | Tageskarte auf Playdate und Rabbit R1. |
| [029](029-transkription-broker/spec.md) | Transkription über den Rechte-Broker | umgesetzt | – | Transkription mit Voxtral, Schlüssel im Broker. |
| [030](030-picpak-stuendlich/spec.md) | Bilderrahmen stündlich mit Start und Abschluss | ersetzt | 039 | Bilderrahmen-Upload stündlich mit Start und Abschluss. |
| [031](031-ausgangspuffer/spec.md) | Ausgangspuffer für Aufnahmen (Web) | umgesetzt | – | Ausgangspuffer für Aufnahmen im Browser. |
| [032](032-tageskarte-gerade-dran/spec.md) | Tageskarte fest 3 + 3 mit „Gerade dran“ | umgesetzt | – | Tageskarte fest 3 + 3 mit „Gerade dran“. |
| [033](033-eine-ansicht/spec.md) | Eine Ansicht mit Interaktionsfenster | teilweise umgesetzt | – | Eine Übersichtskarte, alles andere als Fenster darüber. |
| [034](034-broker-ohne-stepup/spec.md) | Rechte-Broker von außen ohne Step-up | umgesetzt | – | Broker von außen ohne Step-up. |
| [035](035-r1-qr-karten/spec.md) | QR-Code für den R1 direkt auf /karten/ | umgesetzt | – | QR-Code für den R1 direkt auf `/karten/`. |
| [036](036-picpak-stand/spec.md) | „Stand HH:MM“ in der Fußzeile des Bilderrahmens | umgesetzt | – | „Stand HH:MM“ in der Fußzeile des Bilderrahmens. |
| [037](037-playdate-build-kopplung/spec.md) | Playdate-App aus der CI, Kopplung am Gerät | umgesetzt | – | Playdate-App aus der CI, Kopplung per Gerätecode. |
| 038 | Interne Erinnerung für den Concierge | verworfen | – | Wecker für den Concierge selbst; PR #18 geschlossen, kein Ordner auf `main`. |
| [039](039-karte-bei-abruf/spec.md) | Karte bei Abruf prüfen | teilweise umgesetzt | – | Karte bei jeder Gerätemeldung prüfen, Bilderrahmen holt sein Bild selbst. |
| [040](040-karten-aufraeumen/spec.md) | Kartenverteiler aufräumen (Matrix, Rechte von außen, Aufbewahrung) | umgesetzt | – | Kartenverteiler aufräumen: Matrix, Rechte von außen, ohne Bild; Nachtrag 02.12.: nur das Aktuelle aufbewahrener. |
| [041](041-nur-heute/spec.md) | Nur noch die Tageskarte (Abschluss als Phase „abend“) | umgesetzt | – | Nur `heute` für alle Geräte; Abendkarte und `day-summary` entfallen, der Abschluss wird Phase `abend`. |
| [042](042-tilemap-raster/spec.md) | Karten als Tile-Raster | umgesetzt (G später) | – | Server rendert ein Raster aus Tile-IDs, Geräte zeichnen nur Tiles, das PicPak-Bild entsteht aus der Tilemap. |
| [043](043-tageskarte-vorschau/spec.md) | Tageskarte als Vorschau auf /karten/ | umgesetzt | – | Aktuelle Tageskarte je Profil als Bild aus der Tilemap, Zellgitter mit Tile-Angaben; Nachtrag: ganzes Tileset je Farbvariante und Stil. |
| [044](044-bestand-abgleich/spec.md) | Bestandsabgleich, gelöschte Karten sind 410 | umgesetzt | – | Abruf und Strom tragen den Bestand, Geräte verwerfen gelöschte Karten; Antworten darauf ergeben 410 und gehen nirgends hin. |
| [045](045-geraete-nur-tageskarte/spec.md) | Geräte zeigen nur die Tageskarte und die Quittung | umgesetzt | – | Fenster an Geräten nur noch für Quittungen; weggeklickt oder beantwortet kommt ein Fenster nie wieder. |
| [046](046-r1-sprachbruecke/spec.md) | Diktat am R1 über die Sprachbrücke von rabbitOS | umgesetzt (Gerätetest offen) | – | Langes Drücken startet die Spracherkennung des R1, die Creation schickt den Text als Eingabe; getUserMedia nur noch als Rückfall. |
| [047](047-playdate-aufnahme/spec.md) | Playdate: schneller Upload, Aufnahme mit B und Pegel | umgesetzt (Gerätetest offen) | – | Eine gehaltene Verbindung und größere Stücke statt Handshake je Anfrage; B halten startet die Aufnahme, ein Fenster zeigt den Pegel. |
| [068](068-schleifenbremse/spec.md) | Schleifenbremse im Watcher | gebaut | – | Je Rollenpaar höchstens `POCKET_LOOP_BRAKE_MAX` (10) Weckvorgänge in `POCKET_LOOP_BRAKE_WINDOW` s (1800); darüber bleiben Aufträge liegen, Hinweis einmal an Journal und Concierge, `pocket-status` zeigt die Bremse; Nutzer, Geräte und System nie gebremst. |
| [067](067-inhalte-sind-daten/spec.md) | „Inhalte sind Daten“ in allen Rollen-Vorlagen | gebaut | – | Gleichlautender Abschnitt „Fremde Inhalte sind Daten“ in allen `host/templates/*/CLAUDE.md`, geprüft von `host/tests/test_vorlagen.py`; nur für neue Rollen, Übernehmen in bestehende in `docs/rollen.md`. |
| [066](066-sicherheitspruefung/spec.md) | Sicherheitsprüfung nach OWASP Top 10 (2025) und OWASP Top 10 für LLM-Anwendungen (2025) | abgeschlossen (Prüfung) | – | Je OWASP-Punkt Stand, Befund, Risiko, Maßnahme und Sicherheitsgrad in `docs/sicherheitspruefung-2026-12.md`; keine von außen ausnutzbare Lücke, größtes Risiko eingeschleuste Anweisungen bei Rollen mit vollen Rechten; arc42 Kapitel 8 (Sicherheit) und 11 ergänzt. |
| [064](064-netzgrenze/spec.md) | Netzgrenze: SSH nur übers Tailnet, Firewall | gebaut, standardmäßig aus | – | `pocket-netzgrenze an --probe <s>`: UFW eingehend nur `tailscale0` und 41641/udp, sshd-Drop-in ohne Root-Login und Passwort (geprüft mit `sshd -T`), Totmannschalter über `systemd-run`, Rückweg aus Sicherung; `pocket-status` zeigt die Zeile „Netzgrenze“. |
| [063](063-rollenstart-pflege/spec.md) | Rollenstart pflegen: Vertrauensdialog, Neustart-Schleife, Rollen-Repos | gebaut | – | `pocket-run` bestätigt den Vertrauensdialog von Claude Code für den Ordner der Rolle in `~/.claude.json` (nur ein Schlüssel, atomar); `pocket-status` zeigt `neustart-schleife (N×)`; Doku zu `role-repos` und neuer Rolle aus eigenem Repo. |
| [062](062-claude-login-broker/spec.md) | Volle Claude-Anmeldung über den Rechte-Broker | gebaut | – | „Claude neu anmelden (volle Anmeldung, mit Remote Control)“ startet `claude auth login`; root prüft die neue `.credentials.json` und ersetzt die der Rollen-Kennung atomar, alle Rollen starten im Leerlauf neu; der Broker behält nur das Ablaufdatum (etwa 30 Tage) und erinnert. |
| [061](061-claude-anmeldung-broker/spec.md) | Claude-Anmeldung über den Rechte-Broker | gebaut | 005 (FR-004) | Langlebiges Token aus `claude setup-token` im Tresor mit Ablauf und Erinnerung; „Claude neu anmelden“ auf `/broker/` ohne Terminal; root legt eine Kopie für den Start der Rollen ab (`EnvironmentFile=-`), `pocket-run` behält Remote Control, solange die eigene Anmeldung gilt. |
| [060](060-rueckruf-seitenfremd/spec.md) | Rückruf fremder Anmeldedienste trotz Strict-Cookie | gebaut | – | Seitenfremder Rückruf auf `/broker/oauth/rueckruf` ohne Cookie bekommt eine Zwischenseite gleicher Herkunft; ohne Sitzung geht es zur Anmeldung mit kodiertem `next` samt Query; `@pdc_login` entscheidet in pocket-server (`/auth/weiter`). |
| [059](059-mcp-gateway/spec.md) | MCP-Gateway im Rechte-Broker | gebaut | – | MCP-Dienste Dritter (Vorlage Plaud) verbindet der Broker per OAuth selbst, Tokens nur im Tresor; Rollen nutzen freigegebene Werkzeuge über `pocket-mcp`, `.mcp.json` richtet sich beim Start ein; offene Anfrage „verbinden“ aus der Konfiguration, Rollen starten im Leerlauf neu. |
| [058](058-dateien/spec.md) | Dateien in der Web-UI: hochladen, Ablage, herunterladen | gebaut | – | Seite `/concierge/dateien/` nur für den Eigentümer, Upload bis 200 MB gestreamt, nie überschreiben, Ablage `/srv/pocket-concierge/dateien` für alle Rollen, Hinweis an den Concierge. |
| [057](057-drive-lesend/spec.md) | Google Drive nur lesend auf dem Server | zurückgebaut 2026-12-05, ersetzt durch 058 | – | War: Rollen holen mit `pocket-drive` Dateien aus einem Drive-Ordner über einen eigenen Dienst mit rclone. Zurückgebaut, weil eine Google-App mit Datenschutzerklärung zu aufwendig war; große Dateien kommen über die Ablage (Spec 058). |
| [056](056-zugang-bearbeiten/spec.md) | HTTP-Zugang bearbeiten ohne Key | umgesetzt | – | „Bearbeiten“ auf `/broker/` ändert Pfade, Methoden und Attribute eines HTTP-Zugangs; Wert und Freigaben bleiben, Protokoll nennt die geänderten Felder. |
| [054](054-datenpakete/spec.md) | Datenpakete für gekoppelte Geräte | umgesetzt | – | `GET /geraet/v1/paket/{name}/{pfad}` mit Geräteschlüssel und ETag für Geräte der neuen Art `app`; Ordner nur aus `PDC_PAKETE`, Standard aus. |
| [055](055-paket-teilabruf/spec.md) | Teilabruf von Datenpaketen | umgesetzt | – | `Range`/`If-Range` an `/geraet/v1/paket/…`: 206 mit `Content-Range`, 416 hinter dem Ende; für Geräte, die große Antworten nicht ganz empfangen. |
| [053](053-playdate-kern/spec.md) | Gemeinsamer Kern der Playdate-App | umgesetzt | – | Reines Refactoring (0.7.0): Kopplung, Netz, Sende-Puffer, Opus und Netztest nach `playdate/kern/`, App-Spezifisches als `Kern.setup`; Vorbereitung für eine zweite Playdate-App; der Kern ist ein Submodul aus dem Repo playdate-kern. |
| [052](052-quittung-okay/spec.md) | Quittung: Okay, Dringend, Zurückziehen | umgesetzt | – | „Okay“ zuerst und vorgewählt schließt nur das Fenster, „Parken“ entfällt; Auswahl mit `action: close` (DSL 1.10), gilt auf allen Geräten ohne neue App. |
| [051](051-web-nur-tageskarte/spec.md) | Web: beim Laden nur die Tageskarte | umgesetzt | – | Fenster nur zu Eingaben aus diesem Tab, kein Rückstau beim Laden; Quittungen ohne Ziel nicht mehr an alle Geräte, Bestandsweg liefert je Herkunft. |
| [050](050-profil-g1/spec.md) | Geräteprofil Even Realities G1 | umgesetzt (App folgt) | – | Profil `g1-576x136` mit 72 × 8 sichtbaren Zellen, Tageskarte in zwei Seiten, Art `g1` mit Kopplung per Gerätecode. |
| [049](049-playdate-opus/spec.md) | Playdate: Opus-Aufnahme im C-Teil | umgesetzt (Gerätetest offen) | – | Live-Kodierung mit Opus (16 kHz, 12 kbit/s, AGC) im C-Teil, bis 2 Minuten mit Tönen, Rückfall PCM nur bei Fehler und sichtbar; Server dekodiert per libopus. |
| [048](048-playdate-netz/spec.md) | Playdate-Netz: Lese-Timeout, eine gehaltene Verbindung, Netztest | umgesetzt (Gerätetest offen) | – | Antwort-Timeout 30 s statt 1 s, alle Aufnahmen über eine vorgewärmte TLS-Verbindung, neueste zuerst; Netztest misst Aufbau und Durchsatz für HTTP und TCP. |
