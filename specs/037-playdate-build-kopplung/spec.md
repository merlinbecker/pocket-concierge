# Feature Specification: Playdate-App aus der CI, Kopplung am Gerät

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt; die Kopplung am echten Playdate ist offen.

**Feature Branch**: `037-playdate-build-kopplung`

**Created**: 2026-12-01

**Status**: Umgesetzt (2026-12-01), Test am echten Gerät offen

**Input**: Auftrag des Nutzers (01.12.): „Die Playdate-App per GitHub Action bauen, koppeln am Gerät. Ich will nicht selbst mit dem SDK bauen.“

## Überblick

Bisher musste der Nutzer die App „Pocket Concierge“ (`playdate/source/`) selbst mit dem Playdate-SDK bauen und dabei Serveradresse und Geräteschlüssel in `config.lua` eintragen (Spec 028 A). Ab jetzt baut eine GitHub Action die App bei jedem Push, der `playdate/` betrifft, und legt sie als sideload-fähiges ZIP ab. Weil das Repo öffentlich ist, sind es auch die Artefakte: Im Build steht weder eine Serveradresse noch ein Schlüssel. Beides kommt erst am Gerät dazu: Die App fragt beim ersten Start nach der Serveradresse (Bildschirmtastatur), holt sich per Gerätecode-Kopplung (Spec 023) einen eigenen Schlüssel und speichert beides im Datenspeicher des Spiels.

Damit der Playdate, der kein Tailscale kann, die Kopplung erreicht, gibt es die Kopplungs-Endpunkte mit dem bestehenden Schalter für die Geräte-API von außen (Spec 028 B) auch öffentlich, mit eigener Bremse.

Ergänzt Spec 023 (Kopplung), Spec 028 A (Playdate-Client) und Spec 028 B (Geräte von außen, ADR 66). Betroffene arc42-Kapitel: 5 (Bausteine), 6 (Laufzeit: Kopplung), 7 (Verteilung, CI), 8 (Konzepte: Geräte von außen), 9 (ADR 72), 11 (Risiken), 13 (Offene Fragen).

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Workflow `.github/workflows/pdx-build.yml` nach dem Muster eines bewährten Playdate-Workflows: SDK 3.1.2 je Lauf von `download.panic.com`, gepinnt per SHA-256; kein `actions/cache`; das SDK landet nie im Artefakt; PRs aus Forks bauen nicht; Actions per SHA gepinnt.
- Artefakt `PocketConcierge-<sha7>.pdx.zip` mit genau dem Ordner `Pocket Concierge.pdx/`; bei Tags `playdate-v*` zusätzlich als Anhang am Release.
- Workflow nur für Änderungen an `playdate/**` und der Workflow-Datei.
- Keine Geheimnisse und keine Serveradresse im Build; `config.lua` ist nur noch optional für Entwickler.
- Kopplung mit dem vorhandenen Ablauf aus Spec 023: `POST /geraet/v1/kopplung` mit `{art:"playdate", name}` → `{kopplung, code, ablauf, intervall}`; Bestätigung auf `/karten/` („Gerät anmelden → Gerät zeigt einen Code“); `POST /geraet/v1/kopplung/abholen` mit `{kopplung}` alle `intervall` Sekunden: 202 offen, 200 `{schluessel, geraet, name}`, 410 abgelaufen (dann neuer Code).
- Adresse und Schlüssel in `playdate.datastore`; Menüpunkte im Systemmenü „Neu koppeln“ und „Server ändern“ löschen die Daten.
- Nichts öffentlich ohne Schalter; Standard bleibt aus.
- Die alte App „Claude Client“ war nie installiert: Umzugsschritte entfallen.

### Annahmen dieser Spec

- **Tag-Schema `playdate-v<version>`** (z. B. `playdate-v0.3`): Das Repo hat noch keine Tags; der Präfix hält Platz für spätere Tags anderer Teile (Server, Host) frei.
- **Adresseingabe als Text** `[http://]host[:port]`: Standard ist `https` auf Port 443. `http://` davor schaltet auf unverschlüsselt (POC im LAN, z. B. `http://192.168.1.20:8000`), dann Standardport 80. Ein eigener Schalter wäre ein weiterer Bildschirm; die Bildschirmtastatur des Playdate hat `:` und `/`. Akzeptiert werden nur Hostnamen und IPv4-Adressen aus `[A-Za-z0-9.-]` und Ports 1–65535; ein Pfad wird abgelehnt (die Geräte-API liegt immer an der Wurzel).
- **Ablage**: eine Datastore-Datei `settings` mit `host`, `port`, `ssl`, `token`, `geraet`, `name`. Der Schlüssel liegt damit im Klartext im Spielspeicher des Geräts, wie vorher in `config.lua`; wer das Gerät per USB ausliest, kann ihn lesen. Gegenmittel bleibt das Sperren auf `/karten/` (wirkt binnen 5 s).
- **Neu koppeln** löscht Schlüssel und Kartenspeicher (`inbox`), behält die Adresse und startet sofort einen neuen Code. **Server ändern** löscht zusätzlich die Adresse und öffnet die Tastatur. Der Puffer mit noch nicht gesendeten Aufnahmen (`outbox`) bleibt in beiden Fällen und geht an den neu gekoppelten Server.
- **Entwickler-Overlay**: Liegt beim Bauen eine `config.lua` in `playdate/source/`, kompiliert `pdc` sie (nicht importiert) zu einer eigenen `config.pdz`. Die App lädt sie mit `playdate.file.run` in einer eigenen Umgebung und `pcall`; ihre Werte gehen vor. `import "config"` entfällt, weil `pdc` bei einer fehlenden importierten Datei abbricht. Die CI prüft das Overlay in einem Wegwerf-Build (`config.pdz` entsteht), das Artefakt enthält nie eine `config.pdz`. Die Vorlage liegt deshalb außerhalb des Quellordners unter `playdate/config.example.lua`.
- **Netzwerk-Berechtigung**: `playdate.network.http.new(server, port, ssl, reason)` pausiert das Spiel und fragt den Nutzer beim ersten Zugriff je Server; wird abgelehnt, liefert es `nil` und einen Fehler. Die App zeigt dann „Netzwerk nicht erlaubt“ mit dem Hinweis auf die Einstellungen des Geräts und versucht es auf A erneut. `playdate.network.setEnabled(true, cb)` schaltet das WLAN beim Start früh an; ein Fehler dort erscheint als „kein Netz“. Grundlage: Inside Playdate (SDK 3.x), Abschnitte Network, Keyboard, Datastore, Files, System Menu.
- **Erreichbarkeit**: Der Playdate kann kein Tailscale. Auf einem Server im Netz (Standardfall, Hetzner) erreicht er die Geräte-API nur über den öffentlichen Eingang mit `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` und `PDC_PUBLIC_DEVICES=1`. Bisher blieb die Kopplung dort ausdrücklich zu (ADR 66). Ohne sie wäre der Schlüssel wieder von Hand ins Gerät zu bringen, was ein Build ohne `config.lua` nicht kann.
- **Kopplung öffentlich nur mit demselben Schalter**: Es werden genau die zwei Pfade `/geraet/v1/kopplung` und `/geraet/v1/kopplung/abholen` geöffnet, sonst nichts unter `/geraet/` und weiterhin keine Assets. Begründung, warum das vertretbar ist:
  - Bestätigen kann nur der Eigentümer auf `/karten/` (Zone `owner-only`); wer von außen eine Kopplung startet, bekommt ohne diese Bestätigung nie einen Schlüssel.
  - Der Code (8 Zeichen) wird nur gehasht gespeichert und gilt 10 Minuten; abholen geht nur mit dem 32-Byte-Geheimnis der Kopplung, nicht mit dem Code.
  - Bremsen bestehen schon im Kartenverteiler (höchstens 5 offene Kopplungen, höchstens 10 je Stunde) und kommen in der Frontdoor dazu: eigene Zone `pdc_kopplung` mit 6 Anfragen je Minute für den Start (hinter Funnel für alle zusammen), 4 KB Körper; Abholen läuft über die Geräte-Bremse (20/s).
  - Restrisiko: Jemand von außen kann die Kopplungen einer Stunde aufbrauchen; dann muss der Nutzer bis zu einer Stunde warten (`429`). Das ist Verfügbarkeit, keine Rechteausweitung.
  Ein eigener dritter Schalter wäre feiner, aber jeder Playdate im Netz braucht beides zugleich; der Schalter bleibt der Entscheidung des Nutzers.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – App ohne SDK aufs Gerät (Priority: P1)

Der Nutzer lädt das ZIP aus der Action bzw. dem Release, lädt es auf play.date/account/sideload hoch und installiert es am Gerät.

**Acceptance Scenarios**:

1. **Given** ein Push mit Änderungen unter `playdate/`, **When** die Action läuft, **Then** gibt es ein Artefakt `PocketConcierge-<sha7>.pdx.zip`, das nur `Pocket Concierge.pdx/` mit `main.pdz` und `pdxinfo` enthält, ohne SDK-Dateien und ohne `config.pdz`.
2. **Given** ein Push ohne Änderungen unter `playdate/` und an der Workflow-Datei, **Then** läuft die Action nicht.
3. **Given** ein Tag `playdate-v0.3`, **Then** hängt das ZIP zusätzlich am Release zum Tag.
4. **Given** ein PR aus einem Fork, **Then** wird kein SDK geladen.

### User Story 2 – Koppeln am Gerät (Priority: P1)

Beim ersten Start fragt die App nach der Serveradresse, zeigt danach groß einen Code, der Nutzer bestätigt ihn auf `/karten/`, die App holt den Schlüssel und zeigt die Karten.

**Acceptance Scenarios**:

1. **Given** keine gespeicherte Adresse, **When** die App startet, **Then** erscheint „Serveradresse“ mit „A: eingeben“, A öffnet die Tastatur.
2. **Given** eine gültige Adresse, **Then** ruft die App `POST /geraet/v1/kopplung` mit `{"art":"playdate","name":"Playdate"}` und zeigt den Code groß mit Restzeit.
3. **Given** der Code ist offen (202), **Then** fragt die App alle `intervall` Sekunden erneut.
4. **Given** der Nutzer bestätigt auf `/karten/` (200), **Then** speichert die App Schlüssel, Geräte-ID und Namen und wechselt in die Kartenansicht.
5. **Given** der Code ist abgelaufen (410), **Then** holt die App einen neuen Code.
6. **Given** der Server ist nicht erreichbar oder antwortet mit Fehler (z. B. 404, weil die Kopplung von außen nicht freigeschaltet ist, oder 429), **Then** zeigt die App die Ursache und versucht es auf A erneut.
7. **Given** die Netzwerk-Berechtigung wurde abgelehnt, **Then** zeigt die App „Netzwerk nicht erlaubt“ statt abzustürzen.

### User Story 3 – Neu koppeln, Server ändern (Priority: P2)

1. **Given** ein gekoppeltes Gerät, **When** Systemmenü „Neu koppeln“, **Then** sind Schlüssel und Kartenspeicher gelöscht und ein neuer Code erscheint.
2. **When** „Server ändern“, **Then** ist auch die Adresse gelöscht, die Tastatur öffnet sich mit leerem Feld.
3. **Given** der Server antwortet im Betrieb mit 401 (Gerät gesperrt oder gelöscht), **Then** zeigt die Fußzeile „Schlüssel ungültig: Menü → Neu koppeln“.

### User Story 4 – Entwickler mit `config.lua` (Priority: P3)

1. **Given** `playdate/source/config.lua` liegt beim lokalen Bauen vor, **Then** gelten ihre Werte (`server`, `port`, `ssl`, `token`, Abstände) vor dem Datenspeicher und die Kopplung entfällt, wenn ein Token gesetzt ist.
2. **Given** keine `config.lua`, **Then** baut und startet die App ohne Fehler.

### Edge Cases

- Adresse mit Pfad, Leerzeichen oder unzulässigem Port: Fehlermeldung, Tastatur erneut.
- Kopplung läuft, Nutzer wählt „Server ändern“: laufende Kopplung wird verworfen.
- App wird während der Kopplung beendet: Beim nächsten Start beginnt sie mit einem neuen Code (das Geheimnis der Kopplung wird nicht gespeichert).

## Requirements *(mandatory)*

- **FR-001**: Workflow `pdx-build.yml` baut mit `pdc` und SDK 3.1.2 (SHA-256 geprüft) und lädt `PocketConcierge-<sha7>.pdx.zip` hoch; Prüfjob kontrolliert den Inhalt (nur `Pocket Concierge.pdx/`, keine SDK-Pfade, keine `config.pdz`).
- **FR-002**: Der Build braucht keine `config.lua`; ein Wegwerf-Build mit `config.example.lua` als `config.lua` erzeugt eine `config.pdz` (Prüfung des Overlays).
- **FR-003**: Release-Anhang nur bei `refs/tags/playdate-v*`, mit `contents: write` nur in diesem Job.
- **FR-004**: Die App speichert Adresse und Schlüssel nur im Datastore `settings`; im Repo und im Build steht keines von beiden.
- **FR-005**: Kopplung nach Spec 023 mit Anzeige des Codes, Abfrage im vom Server genannten Intervall, Neustart bei 410.
- **FR-006**: Systemmenü mit „Neu koppeln“ und „Server ändern“.
- **FR-007**: Mit `PDC_PUBLIC_DEVICES=1` lässt pocket-server von außen `POST /geraet/v1/kopplung` und `/geraet/v1/kopplung/abholen` zu, alles andere unter `/geraet/` und `/assets/` bleibt 404; ohne Schalter ändert sich nichts.
- **FR-008**: Mit `--devices-public 1` leitet die Frontdoor genau diese zwei Pfade öffentlich weiter, den Start mit eigener Bremse `pdc_kopplung` (6/min), beide mit 4 KB Körper.
- **FR-009**: `docs/anleitung-karten.md` Abschnitt 6 beschreibt Sideload in drei Schritten ohne Umzug von der alten App.

## Success Criteria *(mandatory)*

- **SC-001**: CI „Playdate build“ grün auf dem PR: `pdc` ohne `config.lua`, Inhalt geprüft, Overlay geprüft.
- **SC-002**: `pytest -q server/tests` und `pytest -q host/tests` grün, mit neuen Tests für FR-007 und FR-008.
- **SC-003**: Koppeln am echten Playdate über den öffentlichen Eingang (offen, erst mit Gerät bestätigt).
