# Feature Specification: Web-UI als erster Geräte-POC

> **Status:** umgesetzt, teils ersetzt durch Spec 033 und 042 · Stand 2026-12-01  
> Die Web-UI als Gerät gilt. Sie zeigt nur noch eine Ansicht mit Fenster ([Spec 033](../033-eine-ansicht/spec.md)) und zeichnet künftig nur das Tile-Raster (Spec 042); den Zugang regeln Spec 011, 015 und 034.

**Feature Branch**: `main` (kein eigener Branch, wie Spec 001)

**Created**: 2026-11-28

**Status**: Umgesetzt (2026-11-28); im Betrieb zu prüfen: HTTPS im Tailnet, Mikrofon, Antwortzeit

**Input**: Auftrag des Nutzers: „Erst eine Web-UI bauen, die das Karten-Dashboard erprobt, und den Ablauf Spracheingabe → Transkription mit Voxtral (ein Mistral-API-Key wird hinterlegt) → Bearbeitung durch den Concierge → Ausgabe von Karten und Antwort-Vorlagen für den Nutzer, die je nach Kontext sind.“ Eine Android-App für die Even Realities G1 kommt später. Die koordinierende Bau-Rolle hat Darstellung, Agent-Format, Vorlagen, Transkription, Concierge-Anbindung, Push, Betrieb und Tests vorab entschieden (siehe Clarifications).

## Überblick

Die Web-UI ist der erste echte Geräte-Client von Pocket Concierge und der Referenz-Renderer der Karten-DSL (Meilenstein 2, ADR 19). Sie zeigt Karten in genau dem Startprofil, das Playdate, G1 und Web teilen: 400×240 Pixel, 1 Bit, tilemap-basiert. Daneben liegt eine Steuerleiste: Aufnahme, Texteingabe, Auswahl per Klick und Tastatur, Liste der letzten Karten. Eine Eingabe läuft vom Browser über den Server (Transkription mit Voxtral) in die Inbox des laufenden Concierge. Der Concierge antwortet mit Karten, die passende Antwort-Vorlagen tragen. Der Server prüft sie und schiebt sie ohne Neuladen in die Web-UI.

## Clarifications

### Session 2026-11-28 (Vorgaben der koordinierenden Bau-Rolle)

- Darstellung? → Gemeinsames Startprofil 400×240, 1 Bit, Tiles 16×16 aus `std`; Web-UI als Referenz-Renderer der Karten-DSL v1 in genau dieser Größe (Canvas mit Pixel-Skalierung) plus Steuerleiste (FR-001 bis FR-006).
- Agent-Format? → Generische Ansicht mit Adaptern (Spec 006, FR-018); für den POC nur der Adapter „Kartenprofil 400×240“, alles Weitere später (FR-020).
- Antwort-Vorlagen? → Karten tragen kontextabhängige Choices; ein Klick wird zur Interaktion über `/interaction`; Abhaken erscheint sofort als „vorgemerkt“ (FR-010 bis FR-013).
- Transkription? → Neuer Provider `voxtral` über die Mistral-API; Key nur aus der Umgebung; Audio nur zu Mistral, wenn ausdrücklich konfiguriert (FR-007 bis FR-009).
- Wer bearbeitet? → Der laufende Concierge über seine Inbox, kein eigenes `claude -p` mehr; Antwort mit `pocket-card` an einen nur lokal erreichbaren Endpunkt mit eigenem Token (FR-014 bis FR-018).
- Push? → Neue Karten ohne Neuladen, fortsetzbar über den since-Cursor (FR-019).
- Betrieb? → systemd-Dienst `pocket-server`, nur an 127.0.0.1, Zugriff aus dem Tailnet per `tailscale serve`, Rückfall ohne HTTPS: Texteingabe geht, Mikrofon nicht (FR-021 bis FR-025).

### Session 2026-11-28 (Zusatzanforderung des Nutzers zum Zugang)

- Wer darf die Web-UI erreichen? → Nur der Nutzer, in drei Schichten: (1) Netzwerk: nur 127.0.0.1 und `tailscale serve`, nie `tailscale funnel` oder ein offener Port; (2) Identität: `Tailscale-User-Login` muss in der Allowlist `PDC_ALLOWED_LOGINS` stehen, leere Allowlist = alles gesperrt; (3) zusätzlich das Geräte-Token (FR-026 bis FR-030).
- OAuth (z. B. GitHub)? → Nicht Teil dieses Features; späterer Weg, nur falls die UI je öffentlich erreichbar wird (research.md, Punkt 10).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Text eingeben, Karte vom Concierge sehen (Priority: P1)

Der Nutzer öffnet die Web-UI im Browser, gibt einmal das Geräte-Token ein und tippt „Ich muss noch die Spülmaschine ausräumen“. Die UI zeigt sofort „gesendet“, dann eine Statuskarte „An Concierge übergeben“. Der Concierge bekommt einen Auftrag in seine Inbox, trägt das To-do ein und antwortet mit der Karte „Heute: To-dos“. Die Karte erscheint ohne Neuladen in der UI und ersetzt die Statuskarte.

**Why this priority**: Das ist der Kern des POC und funktioniert auch ohne HTTPS und ohne Mistral-Key. Alles Weitere baut darauf auf.

**Independent Test**: Server mit `PDC_AGENT=concierge` und einer Attrappe für `pocket-inbox` starten, Text senden: In der Attrappe liegt ein Auftrag mit Job-ID, Text und Anleitung. Mit `pocket-card --job <id>` eine Karte schicken: Sie erscheint über den Push-Kanal und `/inbox?since=`.

**Acceptance Scenarios**:

1. **Given** die Web-UI ohne gespeichertes Token, **When** der Nutzer sie öffnet, **Then** fragt sie einmal nach dem Token und merkt es sich im Browser.
2. **Given** ein gültiges Token, **When** der Nutzer Text sendet, **Then** legt der Server einen Auftrag mit Job-ID, Gerät, Text und Antwort-Anleitung in die Inbox des Concierge und zeigt eine Statuskarte.
3. **Given** ein offener Auftrag, **When** der Concierge mit `pocket-card` eine gültige Karte zu dessen Job schickt, **Then** erscheint sie in höchstens zwei Sekunden in der offenen Web-UI, ohne Neuladen.
4. **Given** die Ergebniskarte eines Auftrags ist da, **When** die UI sie zeigt, **Then** sind die Statuskarten desselben Auftrags aus der Liste der letzten Karten verschwunden.
5. **Given** ein falsches Token, **When** die UI etwas sendet, **Then** zeigt sie „Token ungültig“ und fragt erneut.

---

### User Story 2 - Karten werden immer darstellbar geprüft (Priority: P1)

Was der Concierge über `pocket-card` schickt, prüft der Server: gültige Karten gehen durch, teilweise kaputte werden repariert, Unbrauchbares wird zur Textkarte. Der Server stürzt nie ab, und der Nutzer sieht keine JSON-Reste.

**Why this priority**: Verfassung III; ohne Prüfung bringt ein Tippfehler des Concierge die UI aus dem Tritt.

**Independent Test**: Katalog kaputter Eingaben an den Karten-Endpunkt (kein JSON, abgeschnittenes JSON, falsche Typen, unbekannte Elemente, zu lange Texte, zu viele Auswahlen, unbekannte Version, leer): Für jede Eingabe entsteht mindestens eine darstellbare Karte, der Server antwortet mit 200.

**Acceptance Scenarios**:

1. **Given** eine gültige Karte, **When** sie ankommt, **Then** wird sie bis auf die Server-Felder unverändert ausgeliefert.
2. **Given** eine Karte mit unbekanntem Elementtyp, **When** sie ankommt, **Then** fehlt nur dieses Element, und die Reparatur steht im Protokoll.
3. **Given** ein Titel mit 60 Zeichen und eine Liste mit zehn Einträgen, **When** sie ankommen, **Then** ist der Titel auf 30 Zeichen gekürzt und die Liste zeigt sechs Einträge, der letzte als „… und 5 weitere“.
4. **Given** Fließtext oder abgeschnittenes JSON, **When** es ankommt, **Then** entsteht eine Textkarte mit dem lesbaren Text und der Auswahl „OK“.
5. **Given** mehr als fünf Karten in einer Sendung, **When** sie ankommen, **Then** werden höchstens fünf ausgeliefert.

---

### User Story 3 - Sprechen statt tippen, mit Voxtral (Priority: P1)

Der Nutzer hält den Aufnahme-Knopf (oder die Leertaste) und spricht. Beim Loslassen lädt die UI die Aufnahme in nummerierten Stücken hoch. Der Server transkribiert mit Voxtral, zeigt „Verstanden: …“ und gibt den Text an den Concierge weiter.

**Why this priority**: Sprache ist der eigentliche Zweck des Systems. Sie hängt aber an HTTPS und am Key, deshalb muss User Story 1 auch ohne sie funktionieren.

**Independent Test**: Server mit `PDC_STT=voxtral` und einer HTTP-Attrappe für die Mistral-API: Chunks einer Aufnahme hochladen, `done` melden: Die Attrappe bekommt eine WAV-Datei, Modell und Sprache; der Server erzeugt die Karte „Verstanden“ und den Auftrag an den Concierge.

**Acceptance Scenarios**:

1. **Given** `PDC_STT=voxtral` und ein Key in der Umgebung, **When** eine Aufnahme vollständig hochgeladen ist, **Then** schickt der Server sie an die Transkription von Mistral und der erkannte Text geht an den Concierge.
2. **Given** `PDC_STT` ist nicht `voxtral`, **When** eine Aufnahme ankommt, **Then** geht kein Audio an Mistral.
3. **Given** `PDC_STT=voxtral` ohne Key, **When** eine Aufnahme ankommt, **Then** zeigt die UI eine Fehlerkarte „Spracherkennung nicht eingerichtet“, ohne Key oder Details in der Meldung.
4. **Given** Mistral antwortet mit Fehler oder Zeitüberschreitung, **When** die Transkription scheitert, **Then** erscheint eine Fehlerkarte mit „Nochmal“, und weder Key noch Antworttext von Mistral stehen in Karte oder Protokoll.
5. **Given** die Seite läuft ohne HTTPS, **When** der Nutzer aufnehmen will, **Then** erklärt die UI, dass das Mikrofon HTTPS braucht, und die Texteingabe bleibt nutzbar.
6. **Given** der Upload bricht nach einigen Stücken ab, **When** die UI es erneut versucht, **Then** lädt sie nur die fehlenden Stücke nach.

---

### User Story 4 - Antwort-Vorlagen und Abhaken (Priority: P2)

Karten tragen Auswahlen passend zum Kontext, z. B. bei einem Vorhaben „Erinnere mich morgen“, „Erledigt“, „Später“, bei einer To-do-Karte abhakbare Einträge. Ein Klick, Enter oder die Pfeiltasten (wie die Playdate-Tasten) wählen aus. Abhaken erscheint sofort als „vorgemerkt“, bis die aktualisierte Karte vom Concierge kommt.

**Why this priority**: Bedienen ohne Sprache (Qualitätsziel 2) und Szenario F; setzt User Story 1 voraus.

**Independent Test**: Mit `PDC_AGENT=echo` eine Karte mit Checkliste und Auswahl erzeugen, einen Eintrag abhaken: Die UI zeigt ihn sofort als vorgemerkt, beim Server kommt genau eine Interaktion mit Karte, Eintrag und Aktion an, auch wenn sie zweimal gesendet wird; die Antwortkarte zeigt den Eintrag als erledigt.

**Acceptance Scenarios**:

1. **Given** eine Karte mit Auswahl, **When** der Nutzer eine Auswahl anklickt oder mit ↑/↓ und Enter wählt, **Then** geht eine Interaktion mit eigener Kennung, Kartenbezug und Wert an den Server, und die UI zeigt „gesendet“.
2. **Given** eine Interaktion wurde gesendet, die Antwort ging verloren, **When** die UI sie mit derselben Kennung erneut sendet, **Then** entsteht keine zweite Eingabe.
3. **Given** eine Karte mit abhakbaren Einträgen, **When** der Nutzer einen Eintrag abhakt, **Then** zeigt die UI ihn sofort als „vorgemerkt“ und sendet eine Interaktion mit Eintrag und Aktion.
4. **Given** ein vorgemerkter Eintrag, **When** eine neue Karte mit demselben Kartenschlüssel ankommt, **Then** gilt der Stand dieser Karte.
5. **Given** eine Interaktion im Modus `concierge`, **When** sie ankommt, **Then** steht im Auftrag an den Concierge, welche Karte (Titel, Schlüssel, Thema), welcher Eintrag und welcher Wert gemeint ist.

---

### User Story 5 - Betrieb auf dem Host (Priority: P2)

`sudo pocket-update` richtet den Server als systemd-Dienst ein, erzeugt Python-Umgebung, Konfigurationsdatei und Karten-Token, und macht die Web-UI im Tailnet erreichbar, mit HTTPS, sobald es im Tailnet aktiviert ist. Der Nutzer trägt nur noch den Mistral-Key ein.

**Why this priority**: Ohne Betrieb bleibt der POC ein lokales Experiment; die Funktion selbst ist aber schon mit User Story 1 bis 4 prüfbar.

**Independent Test**: `shellcheck` sauber; `setup-host.sh` zweimal hintereinander verändert nichts Weiteres; ohne HTTPS-Zertifikate erscheint eine verständliche Warnung und die UI ist per HTTP im Tailnet erreichbar.

**Acceptance Scenarios**:

1. **Given** ein frischer Host, **When** `setup-host.sh` läuft, **Then** gibt es `pocket-server.service` (an 127.0.0.1, Port einstellbar), `server.env` mit zufälligem Geräte-Token (nur root lesbar) und `card.env` mit zufälligem Karten-Token (für den Pocket-Benutzer lesbar).
2. **Given** ein eingerichteter Host, **When** `setup-host.sh` erneut läuft, **Then** bleiben Tokens und Key erhalten, und die Python-Pakete werden nur neu installiert, wenn sich die Anforderungen geändert haben.
3. **Given** HTTPS-Zertifikate sind im Tailnet nicht aktiviert, **When** `setup-host.sh` läuft, **Then** warnt es mit dem Weg zur Aktivierung und stellt die UI per HTTP im Tailnet bereit.
4. **Given** HTTPS ist aktiviert, **When** `setup-host.sh` läuft, **Then** ist die UI unter `https://<gerät>.<tailnet>/` erreichbar.

### User Story 6 - Nur der Nutzer kommt an die Web-UI (Priority: P1)

Die Web-UI und alle Geräte-Endpunkte sind nur aus dem Tailnet über `tailscale serve` erreichbar, und nur für Tailscale-Konten, die in der Allowlist stehen. Andere Mitglieder des Tailnets, geteilte Geräte anderer Nutzer, getaggte Geräte und das Internet bekommen 403 bzw. gar keine Verbindung. Das Geräte-Token gilt zusätzlich.

**Why this priority**: Die UI führt zum Concierge, der Gedächtnis, To-dos und Rollen steuert. Ein falscher Zugriff wäre schlimmer als ein fehlendes Feature.

**Independent Test**: Mit dem TestClient Anfragen mit und ohne `Tailscale-User-Login`, mit erlaubtem und fremdem Login, mit leerer Allowlist und von localhost ohne Kopfzeilen an UI, Geräte-Endpunkte und internen Endpunkt schicken.

**Acceptance Scenarios**:

1. **Given** `PDC_ALLOWED_LOGINS` enthält das Konto des Nutzers, **When** eine Anfrage mit diesem `Tailscale-User-Login` und gültigem Token kommt, **Then** wird sie bearbeitet.
2. **Given** ein Login, der nicht in der Allowlist steht, **When** er die UI oder einen Geräte-Endpunkt aufruft, **Then** antwortet der Server mit 403, auch mit gültigem Token.
3. **Given** eine Anfrage ohne `Tailscale-User-Login` (z. B. von einem getaggten Gerät oder direkt an den Port), **When** sie die UI oder einen Geräte-Endpunkt aufruft, **Then** antwortet der Server mit 403.
4. **Given** eine leere Allowlist, **When** irgendeine Anfrage an UI oder Geräte-Endpunkte kommt, **Then** antwortet der Server mit 403, schreibt beim Start eine klare Warnung ins Protokoll, und `pocket-status` zeigt „Zugang gesperrt: PDC_ALLOWED_LOGINS leer“.
5. **Given** eine Anfrage von localhost ohne Tailscale-Kopfzeilen, **When** sie `/internal/cards` oder `/health` aufruft, **Then** wird sie (mit Karten-Token bzw. ohne für `/health`) angenommen; an UI und Geräte-Endpunkten gilt die Ausnahme nicht.
6. **Given** für den Port des Servers ist `tailscale funnel` aktiv, **When** `setup-host.sh` läuft, **Then** hält es den Dienst an, richtet nichts ein und meldet das deutlich.

### Edge Cases

- Der Concierge antwortet nicht (Quota-Pause, Sitzung aus): Die UI zeigt weiter „An Concierge übergeben“; nichts geht verloren, die Antwort kommt später.
- `pocket-card` mit unbekannter Job-ID oder ohne Job: Die Karte wird trotzdem ausgeliefert (z. B. eine Erinnerung des Concierge von sich aus).
- Der Karten-Endpunkt wird über `tailscale serve` von außen angesprochen: Er lehnt Anfragen mit Weiterleitungs-Kopfzeilen ab; ohne Karten-Token ohnehin.
- Verbindung zum Push-Kanal reißt ab: Die UI verbindet sich neu ab dem letzten since-Wert; scheitert das wiederholt, fragt sie alle paar Sekunden `/inbox?since=` ab. Keine Karte doppelt, keine fehlt.
- Aufnahme ist leer oder kürzer als eine halbe Sekunde: kein Upload, Hinweis in der UI.
- Browser kann das Aufnahmeformat nicht dekodieren: Fehlermeldung in der UI, Texteingabe bleibt.
- Sehr lange Aufnahme: Die UI begrenzt auf 60 Sekunden.
- Zwei Browser offen: Beide bekommen dieselben Karten.
- Login mit Großbuchstaben oder Leerzeichen in der Allowlist: Vergleich ohne Groß-/Kleinschreibung, Leerzeichen um Einträge werden ignoriert.
- Lokale Entwicklung und SSH-Weiterleitung kommen ohne Tailscale-Kopfzeilen: nur mit ausdrücklich gesetztem `PDC_ALLOW_LOCAL=1` (nicht auf dem Host gesetzt).
- `pocket-inbox` fehlt oder scheitert: Fehlerkarte „Concierge nicht erreichbar“, Auftrag bleibt im Zustand Fehler.

## Requirements *(mandatory)*

### Functional Requirements

**Web-UI (Referenz-Renderer und Steuerleiste)**

- **FR-001**: Die Web-UI MUSS Karten der DSL v1 in einer Zeichenfläche von genau 400×240 Pixeln, 1 Bit (nur Schwarz und Weiß), mit ganzzahliger Pixel-Skalierung darstellen, mit derselben Aufteilung wie der Playdate-Client: Kopf (24 px, Icon, Titel, Position), Inhalt (scrollbar), Auswahl, Fuß (20 px, Status).
- **FR-002**: Sie MUSS die Elementtypen `text`, `list`, `icon`, `bar`, `kv`, `sep` und das neue `checklist` darstellen und unbekannte Elemente überspringen. Icons kommen aus dem Tileset `std` (16×16).
- **FR-003**: Sie MUSS bedienbar sein wie der Playdate: ←/→ blättern, ↑/↓ Auswahl bzw. Eintrag, Enter = A (wählen, abhaken), Leertaste halten = sprechen, Bild↑/Bild↓ und Mausrad = Kurbel (scrollen); dazu Klick auf Auswahl und Einträge.
- **FR-004**: Sie MUSS eine Steuerleiste mit Aufnahme-Knopf (halten), Texteingabe, Liste der letzten Karten (höchstens 30, anklickbar) und Statuszeile haben.
- **FR-005**: Das Geräte-Token MUSS einmal eingegeben und im Browser gespeichert werden; es geht nur im Header `X-Token`, nie in einer URL.
- **FR-006**: Neue Karten mit demselben Kartenschlüssel (`key`) MÜSSEN ältere in der Liste ersetzen; die Ergebniskarte eines Auftrags MUSS dessen Statuskarten ersetzen (Spec 006, FR-004, FR-017).

**Transkription**

- **FR-007**: Der Server MUSS den Provider `PDC_STT=voxtral` anbieten, der eine Aufnahme als WAV an den Transkriptions-Endpunkt der Mistral-API schickt. Endpunkt, Modell und Sprache sind einstellbar (`PDC_VOXTRAL_URL`, `PDC_VOXTRAL_MODEL`, `PDC_LANG`).
- **FR-008**: Der Key MUSS aus `MISTRAL_API_KEY` in der Umgebung kommen und DARF weder im Repo noch in Protokollen, Karten oder Fehlermeldungen erscheinen.
- **FR-009**: Audio DARF nur an Mistral gehen, wenn `PDC_STT=voxtral` gesetzt ist. Die vom Host erzeugte Konfiguration setzt `PDC_STT=none`.
- **FR-010**: Die Browser-Aufnahme MUSS über den bestehenden Chunk-Upload laufen (idempotent, fortsetzbar). Neu ist das Format `s16le` (16 Bit, mono, Abtastrate in den Metadaten); das bestehende 8-Bit-Format des Playdate bleibt Standard.

**Antwort-Vorlagen und Interaktion**

- **FR-011**: Karten MÜSSEN kontextabhängige Auswahlen (`choices`) tragen können; jede ausgelieferte Karte außer Statuskarten hat mindestens eine Auswahl (Spec 006, FR-011).
- **FR-012**: Die DSL MUSS ein Element `checklist` mit Einträgen (`id`, `s`, `done`) bekommen, dazu optionale Kartenfelder `key` (Kartenschlüssel) und `topic` (Thema). Ältere Clients überspringen das Element (abwärtskompatibel, Spec 006, FR-022).
- **FR-013**: Auswahl und Abhaken MÜSSEN über `POST /interaction` mit vom Gerät vergebener Kennung zurückgehen, idempotent, mit Bezug auf Karte, Eintrag und Aktion (`choose`, `check`, `uncheck`). Der Server ergänzt Titel, Schlüssel und Thema der Karte für den Agenten.
- **FR-014**: Abhaken MUSS sofort als „vorgemerkt“ dargestellt werden; der nächste Stand vom Server gilt (Spec 006, FR-016).

**Bearbeitung durch den Concierge**

- **FR-015**: Der Server MUSS einen Agent-Modus `PDC_AGENT=concierge` haben, der jede Eingabe (Text, Transkript, Interaktion) per `pocket-inbox --to concierge` als Auftrag ablegt, mit Job-ID, Gerät, Art der Eingabe, Inhalt und kurzer Antwort-Anleitung. Er ruft kein `claude` auf.
- **FR-016**: Es MUSS ein Hilfsprogramm `pocket-card` geben, mit dem der Concierge eine Karte, mehrere Karten oder Text zu einer Job-ID an den lokalen Server schickt.
- **FR-017**: Der Karten-Endpunkt MUSS ein eigenes Token (`PDC_CARD_TOKEN`) verlangen, nur Anfragen von 127.0.0.1/::1 ohne Weiterleitungs-Kopfzeilen annehmen und ohne gesetztes Token abgeschaltet sein.
- **FR-018**: Jede Sendung MUSS validiert werden (Spec 006, FR-006 bis FR-009 in der Tiefe dieses POC); kaputte Sendungen werden zur Textkarte, nie zu einem Absturz; Reparaturen werden protokolliert.
- **FR-019**: `echo` MUSS als Testmodus bleiben (inklusive Checkliste und Rückmeldung auf Abhaken), `claude` darf bleiben; Standard ist `echo`, auf dem Host `concierge`.

**Push und Betrieb**

- **FR-020**: Neue Karten MÜSSEN ohne Neuladen in der UI erscheinen: über einen Server-Sent-Events-Strom `GET /events?since=`, der ab dem Cursor fortsetzt, mit Rückfall auf Polling von `/inbox?since=`.
- **FR-021**: Für diesen POC MUSS es genau einen Adapter „Kartenprofil 400×240“ geben (Validierung und Kürzung nach DSL v1); weitere Adapter (G1-Kurztext, E-Ink, Web-HTML) sind spätere Schritte.
- **FR-022**: `setup-host.sh` MUSS idempotent einrichten: Python-Umgebung `server/.venv`, `pocket-server.service` (Benutzer des Hosts, nur 127.0.0.1, Port `POCKET_CONCIERGE_SERVER_PORT`, Standard 8000), `/etc/pocket-concierge/server.env` (nur einmal erzeugt) und `card.env` (Token bleibt erhalten).
- **FR-023**: `faster-whisper` MUSS optional sein (eigene Anforderungsdatei), installiert nur, wenn `PDC_STT=faster-whisper` konfiguriert ist.
- **FR-024**: `setup-host.sh` MUSS die UI per `tailscale serve` im Tailnet bereitstellen, mit HTTPS, wenn Zertifikate aktiviert sind, sonst per HTTP mit verständlicher Warnung; abschaltbar mit `POCKET_CONCIERGE_SERVER_SERVE=none`, den ganzen Dienst mit `POCKET_CONCIERGE_SERVER=0`.
- **FR-025**: Die Web-UI MUSS ohne Build-Schritt und ohne externe Bibliotheken auskommen und vom Server selbst ausgeliefert werden.

**Zugang (Zusatzanforderung des Nutzers)**

- **FR-026**: Der Server DARF nur an 127.0.0.1 lauschen; von außen erreichbar ist er nur über `tailscale serve`. `setup-host.sh` DARF nie `tailscale funnel` einrichten und MUSS den Dienst anhalten und nichts veröffentlichen, wenn für seinen Port Funnel aktiv ist.
- **FR-027**: UI und alle Geräte-Endpunkte MÜSSEN `Tailscale-User-Login` gegen `PDC_ALLOWED_LOGINS` (kommagetrennt, ohne Groß-/Kleinschreibung) prüfen; fehlt der Header oder passt er nicht, antwortet der Server mit 403.
- **FR-028**: Ist die Allowlist leer, MUSS alles außer den lokalen Ausnahmen gesperrt sein (fail-closed), mit Warnung im Protokoll beim Start und in `pocket-status`.
- **FR-029**: Ausnahme: Anfragen von 127.0.0.1/::1 ohne Tailscale-Kopfzeilen dürfen nur `/internal/cards` (mit Karten-Token) und `/health` erreichen. `PDC_ALLOW_LOCAL=1` erweitert das für lokale Entwicklung auf alle Endpunkte; der Host setzt es nicht.
- **FR-030**: Das Geräte-Token (`PDC_TOKEN`) MUSS zusätzlich zur Allowlist gelten (FR-005). OAuth ist nicht Teil dieses Features.
- **FR-031** (Nachtrag 2026-11-28, Wunsch des Nutzers): Die Web-UI MUSS auf jedem Bildschirm (Handy hoch und quer, Laptop) ohne Scrollen der Seite passen. Das Display skaliert auf die größte 5:3-Fläche, die frei ist, möglichst ganzzahlig; nur die Liste der letzten Karten darf in sich scrollen. Nachtrag 2026-11-29 ([Spec 012](../012-kartendarstellung/spec.md)): Hochformat Karte oben in voller Breite, Querformat in voller Höhe mit schmaler Bedienleiste; ohne Kopfzeile; die Liste der letzten Karten liegt im Menü (scrollt in sich).
- **FR-032** (Nachtrag 2026-11-28, Wunsch des Nutzers: „Die Karte wirkt verwaschen“): Das Display MUSS scharf sein. Gezeichnet wird in einen 400×240-Framebuffer und ohne Glättung (nächster Nachbar) vergrößert, auf normalen Bildschirmen ganzzahlig. Icons und Kästchen sind echte 16×16-Bitmaps des Tilesets `std` statt Vektorlinien. Die Schrift ist noch eine Systemschrift mit Schwellwert; eine Bitmap-Schrift ist ein offener Punkt für Spec 006. Nachtrag: Tileset und Bitmapschrift sind seit [Spec 010](../010-tilemap-und-schrift/spec.md) Dateien unter `assets/`. Nachtrag 2026-11-29 ([Spec 012](../012-kartendarstellung/spec.md)): „ganzzahlig“ gilt, wenn es höchstens 15 % Größe kostet, sonst stufenlos mit nächstem Nachbarn (bisher: ganzzahlig nur bei Pixelverhältnis unter 2, mit bis zu 50 % Verlust); Rahmen dünn und grau statt 6 px schwarz.

### Key Entities

- **Auftrag (Job)**: Eingabe mit Kennung, Art (`text`, `voice`, `interaction`), Inhalt und Zustand (`uploading`, `transcribing`, `queued`, `running`, `waiting`, `done`, `error`).
- **Karte**: DSL-v1-Karte mit Server-Feldern `id` (since-Cursor), `job`, `ts`; neu optional `key`, `topic`, Element `checklist`.
- **Interaktion**: Bedienung mit Kennung vom Gerät, Kartenbezug, optionalem Eintrag, Aktion und Wert.
- **Karten-Token**: Geheimnis zwischen `pocket-card` und Server, getrennt vom Geräte-Token.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Vom Absenden eines Texts bis zur Statuskarte in der UI vergehen höchstens zwei Sekunden; von `pocket-card` bis zur Karte in der offenen UI ebenfalls.
- **SC-002**: 100 % der Fälle im Katalog kaputter Sendungen ergeben eine darstellbare Karte; 0 Abstürze.
- **SC-003**: Doppelt gesendete Interaktionen erzeugen in 100 % der Tests genau einen Auftrag.
- **SC-004**: Der Key erscheint in 0 Protokollzeilen, Karten oder Antworten (geprüft im Test mit einer Attrappe, die den Key zurückspiegelt).
- **SC-005**: Alle Server-Tests laufen ohne Netz, ohne Mistral, ohne Claude und ohne Concierge.
- **SC-007**: In 100 % der Zugriffstests (fremder Login, fehlender Header, leere Allowlist) antwortet der Server mit 403.
- **SC-006**: Ein zweiter Lauf von `setup-host.sh` ändert keine Tokens und installiert keine Pakete neu.

## Assumptions

- Mistral-Doku (Stand 2026-11-28): `POST https://api.mistral.ai/v1/audio/transcriptions`, `Authorization: Bearer <Key>`, Multipart mit `model`, `file`, optional `language`; Antwort enthält `text`. Modell in den aktuellen Beispielen: `voxtral-mini-transcribe-3`. Unterstützte Formate nennt die Doku nicht ausdrücklich; sie empfiehlt bei Problemen WAV. Deshalb wandelt der Browser die Aufnahme in 16-kHz-PCM um und der Server schickt WAV.
- Das Mikrofon im Browser geht nur in einem sicheren Kontext (HTTPS oder localhost). Auf dem Host sind HTTPS-Zertifikate im Tailnet derzeit nicht aktiviert; bis dahin geht nur die Texteingabe.
- Der Watcher weckt den Concierge bei neuen Aufträgen mit seiner üblichen Verzögerung (ca. 20 s Sammeln); das bestimmt die Antwortzeit, nicht der Server.
- Ein Gerät, ein Token (`PDC_TOKEN`); die Geräte-Registry folgt mit Spec 004.
- Die Outbox des Browsers lebt nur, solange die Seite offen ist (keine Speicherung von Aufnahmen über ein Neuladen hinaus).
- Die Validierung deckt die Grenzen der DSL v1 ab (Titel 30, Listen 6, Auswahl 4, Karten 5, Text 120 Zeichen je Element, Steuerzeichen entfernt). Volle Spec 006 (Themenkatalog, Herabstufung je Geräteversion, Prüfbericht als Daten, Referenzbilder) bleibt dort.
- Der Concierge pflegt To-dos weiter in `todos.md`; der Kartenstand auf dem Server ist nur der zuletzt ausgelieferte Stand.
- Tailscale-Doku (Stand 2026-11-28): `tailscale serve` setzt für Anfragen aus dem Tailnet `Tailscale-User-Login`, `Tailscale-User-Name` und `Tailscale-User-Profile-Pic`, entfernt gleichnamige Kopfzeilen des Clients und setzt sie nicht für getaggte Geräte und Funnel-Verkehr. Nutzer müssen die UI also von einem persönlichen, nicht getaggten Gerät öffnen.
- Folge der Zugangsregel: Geräte ohne Tailscale-Identität (Playdate im WLAN) erreichen den Server nicht mehr direkt, nur noch von localhost mit `PDC_ALLOW_LOCAL=1`. Ihr Zugang kommt mit dem Device-Gateway (Spec 004).
- Betroffene arc42-Kapitel: 5, 6, 7, 8, 9, 11, 12, 13.
