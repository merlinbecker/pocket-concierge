# Feature Specification: Rechte-Broker (Geheimnisse, Freigaben, stellvertretende Nutzung)

**Feature Branch**: `005-broker-design`

**Created**: 2026-11-28 · **Neufassung**: 2026-11-30

**Status**: Neufassung mit Architektur-Optionen, **wartet auf Entscheidung des Nutzers** (Abschnitt „Offene Entscheidungen“). Danach `/speckit-clarify` bzw. `/speckit-plan`.

**Input**: `docs/vision.md` (3.7), ADR 9 und 22, Fassung dieser Spec vom 2026-11-28 und Wunsch des Nutzers vom 2026-11-30: „Der Broker wird der sichere Ort für Geheimnisse und Rechte. Anmeldung auf einer Frontdoor-Seite `/broker/` mit dem gemeinsamen Login. Dort hinterlege ich Tokens und Passwörter, später auch das GitHub-PAT und Zugangsdaten für MCP-Server Dritter. Rollen melden an, welche Geheimnisse oder Rechte sie brauchen, mit Zweck. Ich gebe frei oder lehne ab: welche Rolle, welches Geheimnis, lesen oder nur benutzen, wie lange. Jederzeit entziehbar. Geheimnisse erscheinen nie in Chats, Logs oder Inboxen; am besten nutzt die Rolle sie nur indirekt. Audit-Log für alles. Verschlüsselung im Ruhezustand, Verhalten nach Reboot durchdacht. Bedrohungsmodell ehrlich. Erster Anwendungsfall: Bilder an einen externen Bilderrahmen-Dienst hochladen, ohne das Token zu sehen.“

Architektur-Optionen, Bedrohungsmodell, Schlüsselverwaltung und Empfehlung: [research.md](research.md).

## Überblick

Heute liegen Zugangsdaten dort, wo sie gebraucht werden: Das GitHub-Token der Bau-Rolle steht in der Anmeldung von `gh` im Home der Rollen-Kennung, ein neues Token für einen externen Dienst landete bisher in einer Umgebungsdatei oder im Chat. Jeder Agent und jede eingeschleuste Anweisung (Prompt-Injection) kann es dort lesen, und was einmal in einer Ausgabe steht, steht im Verlauf der Sitzung, der über Remote Control auch außerhalb des Servers sichtbar ist.

Der Broker ändert das. Er ist die einzige Stelle, an der Geheimnisse liegen, verschlüsselt. Der Nutzer gibt sie auf einer eigenen, geschützten Seite der Frontdoor ein; sie gehen nie durch eine Rolle. Rollen bitten um Zugang, mit Zweck, und der Nutzer entscheidet fein abgestuft. Am liebsten führt der Broker die Arbeit selbst aus, etwa einen HTTP-Request mit eingesetztem Token, sodass die Rolle das Geheimnis nie in die Hand bekommt. Alles steht im Protokoll.

```mermaid
flowchart LR
    U[Nutzer<br/>Browser] -->|"/broker/ (Login, GitHub-OAuth,<br/>Passkey-Step-up)"| FD[Frontdoor]
    FD --> BW
    subgraph B[Broker, eigener Dienst und eigene Kennung]
        BW[Webseite:<br/>Geheimnisse, Anfragen,<br/>Freigaben, Protokoll]
        BR[Rollen-Schnittstelle]
        DB[(verschlüsselte Ablage<br/>+ Audit-Protokoll)]
        BW --- DB
        BR --- DB
    end
    R[Rolle<br/>pocket-secret] -->|"Anfrage mit Zweck,<br/>Request ohne Token"| BR
    BR -->|"Request mit Token"| X[Externer Dienst<br/>z. B. Bilderrahmen]
    R -.->|Hinweis ohne Geheimnis| C[Inbox des Concierge]
```

**Abgrenzung zur Fassung vom 2026-11-28:** Dort stand der MCP-Server mit Regeln je Tool und Bestätigung je Aufruf im Mittelpunkt. Die Neufassung stellt das Fundament davor: sichere Ablage, Anfragen und Freigaben, stellvertretende Nutzung, Protokoll. MCP-Server Dritter, das GitHub-PAT und die Bestätigung einzelner Aufrufe über Geräte bauen darauf auf und sind als spätere Ausbaustufen beschrieben (User Stories 7 und 8).

## Clarifications

### Session 2026-11-28 (Fassung 1)

- Wie kommt `git push` zu GitHub? → Übergangsweise eigenes, auf die Repos beschränktes Token für git; API über den Broker. *Gilt weiter für Ausbaustufe GitHub (User Story 7).*
- Wie viel Inhalt ins Protokoll? → Metadaten und gekürzte Argumente. *Gilt weiter (FR-030).*
- Dienste in Version 1? → GitHub und Plaud. *Abgelöst am 2026-11-30: Erster Anwendungsfall ist der Bilderrahmen-Upload; GitHub und MCP-Server Dritter folgen.*

### Session 2026-11-30 (Vorgaben des Nutzers, nicht neu zu fragen)

- Ort und Anmeldung? → Eigene Seite der Frontdoor unter `/broker/`, gemeinsamer Login (Spec 008, 011).
- Was wird abgelegt? → Tokens und Passwörter; später GitHub-PAT und Zugangsdaten für MCP-Server Dritter.
- Wie bekommen Rollen Zugang? → Anfrage mit Zweck; Freigabe durch den Nutzer je Rolle, je Geheimnis, je Nutzungsart, mit Dauer; jederzeit entziehbar.
- Wie nutzen Rollen ein Geheimnis? → Bevorzugt indirekt: Der Broker führt aus (Proxy). Alternativ Übergabe nur für einen einzelnen Befehl.
- Klartext? → Nie in Chats, Logs, Inboxen.
- Audit? → Protokoll für alles.
- Ruhezustand? → Verschlüsselt; Schlüsselverwaltung und Reboot sind zu bewerten (research.md, Abschnitt 6).
- Eingabe aus dem Internet? → Nur mit zweitem Faktor bzw. nur aus dem Tailnet.
- MVP? → Upload eines Bildes an einen externen Bilderrahmen-Dienst mit Bearer-Token je Rahmen, ohne dass die Rolle das Token sieht.
- Abhängigkeiten? → Sparsam, vorhandene bevorzugen (FastAPI, SQLite, argon2, nginx-Frontdoor, Bash). Pillow auf dem Server ist erlaubt.

### Session 2026-11-30, Nachtrag (weitere Vorgaben des Nutzers über die koordinierende Rolle)

- Login zur Broker-Seite? → **GitHub-OAuth mit genau einem erlaubten Konto** (konfigurierbar, im Repo nur Platzhalter). Recherche: Die 2FA-Angabe von `GET /user` gibt es schon mit der Scope `read:user`, die breite Scope `user` ist nicht nötig (research.md, Abschnitt 7).
- Zweiter Schritt für Eintragen und Freigeben? → **Passkey (WebAuthn) als Step-up**; Bibliothek py_webauthn bewertet (research.md, Abschnitt 7).
- Speicherort ohne KMS beim Anbieter? → Bewertet: lokal mit systemd-creds, lokal versiegelt mit Entsperren per Passphrase oder Passkey-PRF, externer Secret Manager. Empfehlung **gestuft**: normale Geheimnisse automatisch nach dem Reboot, kritische versiegelt bis zum Entsperren (research.md, Abschnitt 6).
- MVP? → Der Bilderrahmen wird per Push-Upload mit einem Token je Rahmen bespielt (Token mit festem Präfix).

## Architektur-Optionen (Kurzfassung)

Ausführlich mit Bewertung in [research.md](research.md), Abschnitt 3.

| | Option 1: Modul in pocket-server | **Option 2: eigener Dienst unter eigener Kennung (empfohlen)** | Option 3: systemd-creds, age/sops oder pass mit dünner UI |
| --- | --- | --- | --- |
| Kern | Tabellen und Webseite in pocket-server, Socket für Rollen | Dienst `pocket-broker` mit eigenem Systemnutzer, Rollen-Socket und Web-Socket hinter der Frontdoor, führt Requests stellvertretend aus | verschlüsselte Credentials je Dienst, Spool-Dienste, root-Helfer für Eingabe |
| Schutz heute (Rollen mit sudo) | vor Versehen, Prompt-Injection, Internet, Datenträger-Abzug (begrenzt) | gleich | gleich |
| Schutz nach Härtung H1 (Rollen ohne allgemeines sudo) | **keiner** gegen eine kompromittierte Rolle | **ja** (außer Rolle-gegen-Rolle) | für feste Dienste ja, für Rollen-Freigaben kaum |
| Aufwand MVP | gering | mittel | gering für einen Fall, danach hoch |
| Bedienung | Webseite | Webseite, Login über GitHub, Freigabe per Passkey | Terminal und Neustarts |
| Nach Reboot | automatisch | gestuft: normal automatisch, kritisch versiegelt bis zum Entsperren | automatisch |
| Freigaben, Widerruf, Audit, Wachstum zu MCP | ja | ja | nur mit Zusatzbau |
| MVP Bilderrahmen | ja | ja | ja |

**Empfehlung:** Option 2; Broker-Login per GitHub-OAuth (`read:user`, genau ein Konto, 2FA-Prüfung) hinter dem Frontdoor-Login; Passkey-Step-up für Eingabe und Freigabe; gestufte Schlüssel (normal per systemd-creds automatisch, versiegelt per Passkey-PRF oder Passphrase; im MVP nur „normal“); im MVP nur die Nutzungsart „benutzen“ (Proxy). Begründung und MVP-Umfang: research.md, Abschnitt 9.

## Bedrohungsmodell (Kurzfassung)

Ausführlich in research.md, Abschnitt 2.

- **Alle Rollen laufen unter derselben Unix-Kennung, und diese hat heute sudo ohne Passwort.** Gegen eine kompromittierte Rolle mit Shell schützt deshalb heute keine Variante; das ist so festgehalten und kein verdeckter Mangel.
- **Was der Broker heute leistet:** Geheimnisse liegen nicht mehr im Klartext in Reichweite der Agenten, erscheinen nicht in Verläufen und werden nur an ihr freigegebenes Ziel geschickt. Das schützt vor Versehen, vor Prompt-Injection, vor Angreifern aus dem Internet und (begrenzt) vor dem Abzug von Platte oder Sicherung.
- **Härtung H1** (Rollen ohne allgemeines sudo, `main` geschützt oder Update mit Bestätigung, eigene Admin-Kennung für den Menschen) macht den eigenen Broker-Nutzer zur echten Grenze. **H2** (eigener Unix-Nutzer je Rolle) trennt auch Rollen voneinander, kostet aber viel; nicht jetzt.
- **„Übergeben für einen Befehl“ ist für eine kompromittierte Rolle gleichbedeutend mit „lesen“.** Nur „benutzen“ (Broker führt aus) hält das Geheimnis auch dann fern.
- **root auf dem laufenden Host** ist außerhalb des Schutzes.

## Offene Entscheidungen für den Nutzer

Diese Fragen bestimmen Architektur und Umfang und lassen sich nicht aus dem Repo ableiten. Empfehlung jeweils zuerst.

- **E1 Architektur und Härtung:** Option 2 umsetzen und Härtung H1 als eigenes, nachfolgendes Vorhaben einplanen (empfohlen)? Oder Option 2 mit H1 zusammen? Oder Option 1 als schneller Einstieg mit späterem Umzug?
- **E2 Anmeldung:** GitHub-OAuth als Broker-Login zusätzlich zum Frontdoor-Login, mit `read:user` und Ablehnung ohne eingerichtete 2FA, plus Passkey-Step-up (empfohlen)? Oder nur Frontdoor-Login plus Passkey (eine Abhängigkeit von GitHub weniger, keine zwei OAuth-Apps für die zwei Eingänge)?
- **E3 Schlüssel nach Reboot:** Gestuft (empfohlen): normale Geheimnisse automatisch, kritische versiegelt bis zum Entsperren per Passkey-PRF oder Passphrase; „versiegelt“ erst mit dem GitHub-PAT bauen oder schon im MVP? Oder alles automatisch bzw. alles versiegelt (nach jedem nächtlichen Reboot ein Handgriff)?
- **E4 Nutzungsart „lesen“:** Gar nicht anbieten (empfohlen; nur „benutzen“ im MVP, „übergeben“ mit dem GitHub-PAT später) oder als ausdrücklich gekennzeichnete Ausnahme zulassen?

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Geheimnis auf der Broker-Seite hinterlegen (Priority: P1)

Der Nutzer öffnet `/broker/`, angemeldet mit dem gemeinsamen Login und am Broker über GitHub, und bestätigt sich per Passkey (Step-up). Er legt ein Geheimnis an: Name (z. B. `bilderrahmen-wohnzimmer`), Typ „HTTP-Zugang“, Wert (das Token), Ziel (Basis-URL, erlaubte Methoden und Pfade), die Art, wie es eingesetzt wird (Kopfzeile `Authorization: Bearer …`), und nicht geheime Attribute (Rahmen-ID). Nach dem Speichern zeigt die Seite den Wert nie wieder, nur Name, Ziel, Attribute und die letzten vier Zeichen. Er kann den Wert ersetzen oder das Geheimnis löschen.

**Why this priority**: Ohne hinterlegtes Geheimnis gibt es nichts freizugeben. Der Weg über die Seite ist der einzige vorgesehene; damit geht kein Token mehr durch Chat oder Inbox.

**Independent Test**: Geheimnis mit einem Test-Token anlegen. Danach enthalten weder die Antworten der Seite noch die Datenbank im Klartext, noch Protokoll, Journal, Inboxen oder das Home der Rollen-Kennung das Test-Token.

**Acceptance Scenarios**:

1. **Given** angemeldet mit gültigem Step-up, **When** der Nutzer ein Geheimnis anlegt, **Then** ist es verschlüsselt abgelegt, das Protokoll vermerkt „angelegt“ ohne Wert, und die Seite zeigt nur die letzten vier Zeichen.
2. **Given** angemeldet ohne Step-up, **When** der Nutzer ein Geheimnis anlegen oder ersetzen will, **Then** verlangt die Seite den Passkey und speichert vorher nichts.
3. **Given** ein vorhandenes Geheimnis, **When** der Nutzer den Wert ersetzt, **Then** nutzen alle bestehenden Freigaben ab dem nächsten Aufruf den neuen Wert.
4. **Given** ein Geheimnis mit Freigaben, **When** der Nutzer es löscht, **Then** verfallen alle Freigaben darauf, und Aufrufe bekommen „Geheimnis gelöscht“.
5. **Given** ein Ziel mit `http://` (außer lokal in Tests) oder ohne Host, **When** der Nutzer speichert, **Then** lehnt die Seite ab.

---

### User Story 2 - Rolle bittet um Zugang, Nutzer gibt fein abgestuft frei (Priority: P1)

Eine Rolle braucht Zugang, etwa um Bilder hochzuladen. Sie stellt eine Anfrage: welches Geheimnis (oder: „bitte ein Geheimnis für Dienst X anlegen“), welche Nutzungsart, wie lange, wozu. Der Broker erkennt die Rolle selbst an der Verbindung. Der Concierge bekommt einen Hinweis in seine Inbox, ohne Geheimnis. Auf `/broker/` sieht der Nutzer die Anfrage mit Rolle, Zweck und Wunsch und entscheidet: freigeben, mit oder ohne Änderung von Nutzungsart und Dauer, oder ablehnen. Bestehende Freigaben kann er jederzeit entziehen; „Alles sperren“ stoppt sofort jede Nutzung.

**Why this priority**: Das ist die Kontrolle, die der Nutzer will. Ohne sie wäre der Broker nur ein Versteck.

**Independent Test**: Zwei Rollen fragen dasselbe Geheimnis an. Eine wird für eine Stunde freigegeben, die andere abgelehnt. Die erste kann es nutzen, die zweite nicht; nach dem Entziehen auch die erste nicht mehr. Alle Schritte stehen im Protokoll.

**Acceptance Scenarios**:

1. **Given** eine Rolle, **When** sie `pocket-secret request bilderrahmen-wohnzimmer --use --for 30d --purpose "Tagesbild hochladen"` aufruft, **Then** entsteht eine offene Anfrage mit der vom Broker erkannten Rolle, und der Concierge erhält einen Hinweis ohne Geheimnis.
2. **Given** eine offene Anfrage, **When** der Nutzer sie mit Step-up freigibt und die Dauer auf 7 Tage kürzt, **Then** gilt die Freigabe genau für diese Rolle, dieses Geheimnis, diese Nutzungsart und 7 Tage.
3. **Given** eine offene Anfrage, **When** der Nutzer ablehnt, **Then** bekommt die Rolle bei der nächsten Abfrage „abgelehnt“, mit optionaler Begründung.
4. **Given** eine Freigabe, **When** der Nutzer sie entzieht oder sie abläuft, **Then** scheitert der nächste Aufruf mit „keine Freigabe“; Entziehen braucht keinen Step-up.
5. **Given** „Alles sperren“ ist aktiv, **When** eine Rolle ein Geheimnis nutzen will, **Then** wird abgelehnt, bis der Nutzer die Sperre mit Step-up aufhebt.
6. **Given** eine Rolle gibt in der Anfrage eine andere Rolle als Absender an, **When** der Broker sie annimmt, **Then** zählt nur die erkannte Rolle.
7. **Given** eine Rolle stellt viele Anfragen, **When** sie mehr als 10 offene hat, **Then** werden weitere sofort abgelehnt.

---

### User Story 3 - Bild hochladen, ohne das Token zu sehen (MVP, Priority: P1)

Eine Rolle oder ein Dienst des Servers will ein Bild an den Bilderrahmen schicken. Der Dienst erwartet `PUT {basis}/api/push/v1/frames/{frame_id}/image` mit `Authorization: Bearer <token>` je Rahmen. Die Rolle ruft `pocket-secret http bilderrahmen-wohnzimmer PUT '/api/push/v1/frames/{frame_id}/image' --body @bild.png --type image/png` auf. Der Broker prüft die Freigabe, setzt Basis-URL, Rahmen-ID und Token ein, führt den Request aus und gibt Status und gekürzte Antwort zurück.

**Why this priority**: Erster echter Anwendungsfall und Nachweis, dass „benutzen ohne sehen“ funktioniert.

**Independent Test**: Attrappen-Dienst, der nur ein Test-Token annimmt und Bilder speichert. Die Rolle lädt hoch und bekommt 2xx. Anschließend wird alles, was die Rolle erreicht (Arbeitsverzeichnis, Umgebung, Verlauf, Prozessliste, Inboxen, Journal), nach dem Test-Token durchsucht: kein Treffer.

**Acceptance Scenarios**:

1. **Given** eine gültige Freigabe „benutzen“, **When** die Rolle den Upload aufruft, **Then** kommt das Bild beim Dienst an, die Rolle bekommt den Status, und das Protokoll enthält Zeit, Rolle, Geheimnis, Methode, Pfad, Status und Größe, nicht das Token.
2. **Given** dieselbe Freigabe, **When** die Rolle einen Pfad außerhalb des Musters oder einen anderen Host angibt, **Then** lehnt der Broker ab, ohne etwas zu senden.
3. **Given** die Rolle setzt selbst `Authorization` oder `Host`, **When** sie den Request schickt, **Then** lehnt der Broker ab.
4. **Given** der Dienst antwortet mit einer Weiterleitung, **When** der Broker die Antwort bekommt, **Then** folgt er ihr nicht und meldet sie der Rolle.
5. **Given** der Dienst spiegelt das Token in seiner Antwort, **When** der Broker die Antwort weitergibt, **Then** ist der Wert entfernt.
6. **Given** der Broker läuft nicht oder ist gesperrt, **When** die Rolle hochladen will, **Then** bekommt sie eine verständliche Meldung, und die Rolle läuft weiter.

---

### User Story 4 - Protokoll für alles (Priority: P1)

Jedes Ereignis steht im Protokoll: Geheimnis angelegt, ersetzt, gelöscht; Anfrage gestellt, freigegeben, abgelehnt; Freigabe entzogen oder abgelaufen; Nutzung (erlaubt oder abgelehnt, mit Ziel und Ergebnis); Anmeldung an der Broker-Seite und abgelehnte Anmeldeversuche, Step-up und Fehlversuche; Entsperren versiegelter Geheimnisse; Sperren und Entsperren; Start des Brokers. Der Nutzer sieht es auf `/broker/` und filtert nach Rolle, Geheimnis und Ereignis.

**Why this priority**: Ausdrücklich gefordert; ohne Protokoll keine Nachvollziehbarkeit.

**Independent Test**: Je ein Anlegen, eine Freigabe, eine erlaubte und eine abgelehnte Nutzung, ein Entziehen: fünf Einträge mit richtigem Inhalt, keiner enthält das Test-Token; die Prüfung der Verkettung meldet „unverändert“.

**Acceptance Scenarios**:

1. **Given** beliebige Ereignisse, **When** der Nutzer das Protokoll öffnet, **Then** steht jedes genau einmal darin.
2. **Given** ein Eintrag, **When** man ihn liest, **Then** enthält er nie einen Geheimniswert.
3. **Given** jemand ändert oder löscht einen Eintrag außerhalb des Brokers, **When** die Prüfung der Verkettung läuft, **Then** meldet sie die Lücke bzw. Änderung (in `pocket-status` und auf der Seite).

---

### User Story 5 - Schutz im Ruhezustand und Neustart (Priority: P2)

Die Ablage ist verschlüsselt. Jedes Geheimnis hat eine Schutzklasse: „normal“ ist nach einem Neustart (auch dem nächtlichen) sofort wieder nutzbar, „versiegelt“ wartet, bis der Nutzer auf `/broker/` per Passkey (PRF) oder Passphrase entsperrt (Entscheidung E3).

**Why this priority**: Gefordert, aber das MVP funktioniert schon mit der einfachsten sicheren Variante.

**Independent Test**: Kopie der Datenbank ohne Schlüssel: kein Geheimnis lesbar. Neustart des Dienstes: Freigaben und Geheimnisse sind wieder nutzbar (bzw. „gesperrt“ bis zum Entsperren).

**Acceptance Scenarios**:

1. **Given** eine Kopie der Broker-Datenbank, **When** man sie ohne den Schlüssel liest, **Then** findet man keinen Geheimniswert.
2. **Given** ein Neustart, **When** der Broker startet, **Then** sind Geheimnisse und Freigaben unverändert, abgelaufene Freigaben verfallen, normale Geheimnisse sind sofort nutzbar.
4. **Given** ein versiegeltes Geheimnis nach einem Neustart, **When** eine Rolle es nutzen will, **Then** bekommt sie „versiegelt, wartet auf Entsperren“, der Concierge erhält einmal je Start einen Hinweis, und nach dem Entsperren geht der nächste Aufruf durch. (Ausbaustufe nach dem MVP.)
3. **Given** der Schlüssel fehlt oder passt nicht, **When** der Broker startet, **Then** bleibt er gesperrt, meldet das in `pocket-status`, und keine Nutzung geht durch (fail-closed).

---

### User Story 6 - Eigene Anmeldung am Broker und Step-up per Passkey (Priority: P2)

Hinter dem gemeinsamen Login meldet sich der Nutzer am Broker über GitHub an; zugelassen ist genau ein Konto, und es muss 2FA eingerichtet haben. Für alles, was Geheimnisse oder Rechte erweitert (Eingabe, Ersetzen, Freigabe, Verlängerung, Aufheben von „Alles sperren“), verlangt der Broker zusätzlich einen Passkey; danach gilt die Bestätigung 15 Minuten. Den ersten Passkey registriert der Nutzer über einen Einmal-Link, den er am Terminal mit `sudo` erzeugt.

**Why this priority**: Schützt den empfindlichsten Teil gegen ein abgegriffenes Passwort aus dem Internet und, ab Härtung H1, gegen eine Rolle, die eine Sitzung des gemeinsamen Logins fälscht. P2, weil das MVP in der ersten Iteration auch mit Login und Passkey allein testbar ist.

**Independent Test**: Mit Attrappe für GitHub (OAuth und `GET /user`): erlaubtes Konto mit 2FA kommt hinein, fremdes Konto und Konto ohne 2FA nicht. Mit gültiger Broker-Sitzung, ohne Passkey: Anlegen und Freigeben scheitern, Ansehen und Entziehen gehen. Mit Passkey (virtueller Authenticator im Test): beides geht.

**Acceptance Scenarios**:

1. **Given** ein GitHub-Konto, das nicht das erlaubte ist, **When** es sich anmeldet, **Then** lehnt der Broker ab, ohne Hinweis auf das erlaubte Konto, und protokolliert den Versuch.
2. **Given** das erlaubte Konto ohne eingerichtete 2FA, **When** es sich anmeldet, **Then** lehnt der Broker mit Hinweis auf 2FA ab.
3. **Given** eine Broker-Sitzung ohne Step-up, **When** der Nutzer freigeben will, **Then** verlangt die Seite den Passkey.
4. **Given** kein registrierter Passkey, **When** der Nutzer einen über die Webseite anlegen will, **Then** geht das nur mit einem gültigen Einmal-Link vom Terminal.
5. **Given** GitHub ist nicht erreichbar, **When** der Nutzer sich anmelden will, **Then** scheitert die Anmeldung verständlich; Rollen nutzen freigegebene Geheimnisse weiter, und „Alles sperren“ geht am Terminal.

---

### User Story 7 - Später: Übergabe für einen Befehl, GitHub-PAT, MCP-Server Dritter (Priority: P3)

Für Werkzeuge, die ein Token selbst brauchen (`gh`, `git`), übergibt der Broker es nur für einen einzelnen Befehl (`pocket-secret run --secret github -- gh pr create …`). Das GitHub-PAT zieht aus `~/.config/gh/` in den Broker. MCP-Server Dritter laufen im Broker mit ihren Zugangsdaten; Rollen sehen nur deren freigegebene Tools.

**Why this priority**: Gewünscht, aber erst nach dem MVP. Die Nutzungsart „übergeben“ wird auf der Seite als „Rolle kann den Wert technisch sehen“ gekennzeichnet.

**Acceptance Scenarios** (für die spätere Ausbaustufe zu präzisieren):

1. **Given** eine Freigabe „übergeben“, **When** die Rolle `pocket-secret run` aufruft, **Then** bekommt nur der eine Befehl den Wert, er steht nicht in Verlauf, Datei oder Protokoll, und eine Datei mit dem Wert ist nach dem Befehl gelöscht.
2. **Given** das GitHub-PAT im Broker, **When** die Bau-Rolle einen Pull Request anlegt, **Then** liegt danach kein GitHub-Token dauerhaft in ihrer Reichweite.

---

### User Story 8 - Später: Bestätigung einzelner Aufrufe über Geräte (Priority: P3)

Wie in der Fassung vom 2026-11-28 (User Story 3): Schreibende Aufrufe mit Regel „nur mit Bestätigung“ hält der Broker an und legt dem Nutzer eine Auswahl-Karte über das Gateway vor (Spec 004, 006). Bleibt als Ausbaustufe erhalten; Einzelheiten werden mit dieser Ausbaustufe neu geklärt.

### Edge Cases

- **Geheimnis existiert noch nicht:** Die Anfrage nennt den Dienst und den Zweck; der Nutzer legt das Geheimnis an und gibt im selben Schritt frei.
- **Doppelte Anfrage:** Dieselbe Rolle fragt dasselbe Geheimnis mit gleicher Nutzungsart erneut an, während eine offen ist: keine zweite Anfrage, die vorhandene wird aktualisiert.
- **Freigabe läuft während eines Requests ab:** Ein bereits begonnener Request wird zu Ende geführt; der nächste scheitert.
- **Rolle wird entfernt:** Ihre Freigaben und offenen Anfragen verfallen.
- **Aufrufer ist keine Rolle** (Shell des Nutzers, unbekannte Unit): Er gilt als eigene Identität ohne Freigaben; Dienste des Servers (`dienst:<unit>`) können wie Rollen Freigaben bekommen.
- **Großer Upload oder langsamer Dienst:** Größen- und Zeitlimit; schreibende Requests wiederholt der Broker nie von selbst.
- **Text, der wie eine Anweisung aussieht,** in Zweck oder Antwort: Der Broker zeigt ihn als Daten an; seine Regeln lassen sich durch Inhalte nicht ändern.
- **Token im Chat gesehen:** Gilt als kompromittiert; der Nutzer ersetzt es beim Dienst und im Broker.
- **Uhrzeit springt** (nach Reboot): Ablaufzeiten beruhen auf der Systemzeit.
- **Passkey verloren:** Ein weiterer Passkey oder ein neuer Einmal-Link vom Terminal; versiegelte Geheimnisse lassen sich dann nur mit einem anderen Schlüsselplatz (weiterer Passkey mit PRF oder Passphrase) entsperren.
- **Passkey ohne PRF** (manche Passwortmanager, ältere Windows-Versionen): Er taugt für Step-up, nicht zum Entsperren; die Seite sagt das beim Registrieren.
- **Schlüssel verloren** (Neuaufbau des Servers ohne TPM-Bindung): Geheimnisse sind unlesbar und müssen neu eingegeben werden; Freigaben und Protokoll bleiben lesbar.

## Requirements *(mandatory)*

### Functional Requirements

**Ablage und Trennung**

- **FR-001**: Der Broker MUSS die einzige Stelle sein, an der Geheimnisse externer Dienste gespeichert sind. Jeder Wert MUSS einzeln verschlüsselt abgelegt sein; der Schlüssel DARF nicht unverschlüsselt in der Datenbank oder im Repo liegen.
- **FR-002**: Kein Geheimniswert DARF in Chats, Verläufen, Inboxen, Protokollen, Journal, Fehlermeldungen, Repos oder Antworten an Rollen erscheinen, außer bei der Nutzungsart „übergeben“ an genau einen Befehl.
- **FR-003**: Der Broker MUSS als eigener Prozess laufen. Bei Option 2 unter eigener Systemkennung, deren Daten die Rollen-Kennung nicht lesen kann (Entscheidung E1).
- **FR-004**: Der Broker DARF die Claude-Anmeldung (Abo, Anmeldedaten von Claude Code, API-Schlüssel von Anthropic) weder speichern noch verwalten noch weiterreichen.
- **FR-005**: Fehlt der Schlüssel oder passt er nicht, MUSS der Broker gesperrt bleiben (fail-closed) und das melden.

**Webseite `/broker/`**

- **FR-006**: Die Seite MUSS unter `/broker/` hinter der Frontdoor liegen und den gemeinsamen Login verlangen (Spec 011).
- **FR-007**: Anlegen und Ersetzen von Geheimnissen, Freigaben, Verlängerungen, Wechsel der Schutzklasse und das Aufheben von „Alles sperren“ MÜSSEN zusätzlich einen vom Broker selbst geprüften Step-up per Passkey (WebAuthn mit Nutzerprüfung) verlangen; er gilt 15 Minuten. Ablehnen, Entziehen und „Alles sperren“ MÜSSEN ohne Step-up möglich sein.
- **FR-007a**: Der Broker MUSS eine eigene Anmeldung haben, unabhängig von der Sitzung von pocket-server: nach Entscheidung E2 per GitHub-OAuth mit genau einem erlaubten Konto (Vergleich über die Konto-ID, Scope höchstens `read:user`, Ablehnung ohne eingerichtete 2FA, OAuth-Token sofort verworfen). Das erlaubte Konto DARF nur in der Konfiguration des Servers stehen.
- **FR-007b**: Der erste Passkey DARF nur über einen am Terminal mit root-Rechten erzeugten Einmal-Link registriert werden; weitere nur mit Step-up.
- **FR-008**: Geheimniswerte MÜSSEN auf der Seite nur eingegeben, nie angezeigt werden; angezeigt werden Name, Typ, Ziel, Attribute, die letzten vier Zeichen und Zeitpunkte.
- **FR-009**: Die Seite MUSS offene Anfragen, Geheimnisse, aktive Freigaben (mit Ablauf) und das Protokoll zeigen und „Alles sperren“ anbieten.
- **FR-010**: Veränderende Aktionen MÜSSEN gegen CSRF geschützt sein wie in Spec 008.

**Geheimnisse und Ziele**

- **FR-011**: Ein Geheimnis vom Typ „HTTP-Zugang“ MUSS Wert, Ziel (Schema, Host, optional Port), erlaubte Methoden, erlaubte Pfadmuster mit Platzhaltern, Einsetzweise (Kopfzeile mit Vorlage) und nicht geheime Attribute haben.
- **FR-012**: Der Broker DARF ein Geheimnis nur an sein Ziel senden: nur HTTPS (in Tests `http://127.0.0.1`), kein Folgen von Weiterleitungen, kein anderer Host.

**Anfragen und Freigaben**

- **FR-013**: Rollen MÜSSEN Anfragen stellen können mit Geheimnis (oder gewünschtem Dienst), Nutzungsart, gewünschter Dauer und Zweck (Freitext, bis 500 Zeichen).
- **FR-014**: Der Broker MUSS die anfragende bzw. nutzende Rolle selbst an der Verbindung erkennen; Angaben im Aufruf zählen nicht. Dienste des Servers werden als eigene Identität erkannt.
- **FR-015**: Eine Freigabe MUSS genau eine Identität, ein Geheimnis, eine Nutzungsart und ein Ende (Zeitpunkt oder „bis Widerruf“) haben. Wählbare Dauern mindestens: 1 Stunde, 1 Tag, 7 Tage, 30 Tage, bis Widerruf.
- **FR-016**: Nutzungsarten: „benutzen“ (Broker führt aus), „übergeben“ (für einen Befehl, später) und „lesen“ (Entscheidung E4). Im MVP MUSS „benutzen“ umgesetzt sein.
- **FR-017**: Der Nutzer MUSS Freigaben jederzeit entziehen können; Entzug, Ablauf, Löschen und „Alles sperren“ MÜSSEN ab dem nächsten Aufruf wirken.
- **FR-018**: Je Identität DÜRFEN höchstens 10 Anfragen offen sein; offene Anfragen verfallen nach 7 Tagen.
- **FR-019**: Nach Annahme einer Anfrage MUSS der Concierge einen Hinweis ohne Geheimnis in seine Inbox bekommen.
- **FR-020**: Rollen DÜRFEN Freigaben weder anlegen noch ändern; sie dürfen nur anfragen und ihre eigenen Freigaben und Anfragen sehen.

**Stellvertretende Nutzung**

- **FR-021**: Für „benutzen“ MUSS der Broker HTTP-Requests im Auftrag der Rolle ausführen: Methode und Pfad aus der Freigabe, Body aus Datei oder Eingabe, Inhaltstyp; Platzhalter aus den Attributen.
- **FR-022**: Die Rolle DARF die Kopfzeilen `Authorization`, `Cookie`, `Proxy-Authorization` und `Host` nicht setzen.
- **FR-023**: Der Broker MUSS Zeitlimit (Standard 60 s), Größenlimit (Standard 20 MB) und ein Rate-Limit je Freigabe (Standard 60 je Minute) durchsetzen und schreibende Requests nie selbst wiederholen.
- **FR-024**: Der Broker MUSS Geheimniswerte aus Antworten und Fehlermeldungen entfernen und große Antworten kürzen.
- **FR-025**: Die Rollen-Schnittstelle MUSS nur für die Rollen- und Dienst-Kennung des Servers erreichbar sein, nicht über das Netz.

**Protokoll**

- **FR-026**: Der Broker MUSS jedes Ereignis protokollieren (Liste in User Story 4) mit Zeit, Identität, Geheimnis (Name), Ereignis, Ziel (Methode, Host, Pfad), Ergebnis und Größe.
- **FR-027**: Einträge MÜSSEN verkettet sein (Prüfsumme des Vorgängers), damit Änderungen und Lücken erkennbar sind.
- **FR-028**: Rollen DÜRFEN das Protokoll weder ändern noch löschen; bei Option 2 liegt es unter der Kennung des Brokers.
- **FR-029**: Der Nutzer MUSS das Protokoll auf `/broker/` ansehen und nach Identität, Geheimnis und Ereignis filtern können. Aufbewahrung 90 Tage, Einträge zu Geheimnissen bis zu deren Löschung plus 90 Tage.
- **FR-030**: Ins Protokoll kommen nur Metadaten und gekürzte Angaben (Zweck bis 200 Zeichen, Pfad ohne Query-String), nie Bodies.

**Ruhezustand und Neustart**

- **FR-031**: Jedes Geheimnis MUSS eine Schutzklasse haben. „Normal“: Schlüssel automatisch beim Start (systemd-creds, an TPM gebunden, wenn vorhanden). „Versiegelt“ (nach dem MVP): Schlüssel nur nach Entsperren auf `/broker/` per Passkey mit PRF oder Passphrase, nur im Speicher, mit mindestens zwei Schlüsselplätzen.
- **FR-032**: Nach einem Neustart MÜSSEN Geheimnisse, Freigaben und Protokoll unverändert sein; abgelaufene Freigaben verfallen.

**Betrieb**

- **FR-033**: `pocket-status` MUSS zeigen, ob der Broker läuft, ob er gesperrt ist, wie viele Anfragen offen sind und ob die Verkettung des Protokolls stimmt, ohne Namen von Geheimnissen.
- **FR-034**: Einrichtung idempotent über `setup-host.sh` bzw. `sudo pocket-update`; lokal testbar mit Attrappen-Dienst und ohne echte Geheimnisse (Prinzip V).
- **FR-035**: Instanzspezifisches (Geheimnisse, Namen, Ziele, Freigaben) DARF nicht ins Repo.
- **FR-036**: Neue Abhängigkeiten nur: `webauthn` (py_webauthn) mit seinen Abhängigkeiten, darunter `cryptography`, die auch die Verschlüsselung übernimmt. Alles andere aus dem vorhandenen Stack (FastAPI, `httpx`, `argon2-cffi`, Pillow) und der Standardbibliothek.

### Key Entities

- **Geheimnis**: Name, Typ (im MVP „HTTP-Zugang“), Schutzklasse (normal, versiegelt), verschlüsselter Wert, Ziel, Methoden, Pfadmuster, Einsetzweise, Attribute, letzte vier Zeichen, Zeitpunkte. Verlässt den Broker nie (außer „übergeben“).
- **Identität**: Rolle (`rolle:<name>`) oder Dienst des Servers (`dienst:<unit>`), erkannt an der Verbindung.
- **Anfrage**: Identität, Geheimnis oder gewünschter Dienst, Nutzungsart, gewünschte Dauer, Zweck, Zustand (offen, freigegeben, abgelehnt, verfallen).
- **Freigabe**: Identität × Geheimnis × Nutzungsart mit Beginn, Ende, Zustand (aktiv, entzogen, abgelaufen), Bezug zur Anfrage.
- **Protokolleintrag**: Zeit, Identität, Ereignis, Geheimnis, Ziel, Ergebnis, Größe, Prüfsumme des Vorgängers.
- **Sperre**: globaler Zustand „Alles sperren“; dazu der Zustand „gesperrt, Schlüssel fehlt“.
- **Broker-Konto**: das eine erlaubte GitHub-Konto (ID), Broker-Sitzungen, Zeitpunkt des letzten Step-up.
- **Passkey**: öffentlicher Schlüssel, Zähler, Name, ob PRF verfügbar; dazu Schlüsselplätze (Passkey-PRF, Passphrase) für die Klasse „versiegelt“.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Nach dem MVP findet eine Suche nach dem Test-Token in allem, was eine Rolle erreicht (Arbeitsverzeichnis, Umgebung, Verlauf, Inboxen, Journal, Prozessliste), 0 Treffer, auch nach einem erfolgreichen Upload.
- **SC-002**: 100 % der Ereignisse stehen im Protokoll; 0 Einträge enthalten einen Geheimniswert; die Prüfung der Verkettung erkennt jede nachträgliche Änderung im Test.
- **SC-003**: Der Nutzer legt ein Geheimnis an und gibt eine Anfrage frei in unter 3 Minuten, ohne eine Datei auf dem Server zu bearbeiten.
- **SC-004**: Entziehen und „Alles sperren“ wirken ab dem nächsten Aufruf, spätestens nach 5 Sekunden.
- **SC-005**: 0 Requests gehen an ein anderes Ziel als das freigegebene; im Test für fremden Host, fremden Pfad, Weiterleitung und gesetzte `Authorization` nachgewiesen.
- **SC-006**: Eine Kopie der Datenbank ohne Schlüssel enthält keinen lesbaren Geheimniswert.
- **SC-007**: Fällt der Broker aus, laufen alle Rollen weiter; nur die Nutzung scheitert mit einer verständlichen Meldung.

## Assumptions

- Erster Anwendungsfall ist ein externer Bilderrahmen-Dienst mit Push-Endpunkt `PUT /api/push/v1/frames/{id}/image` und einem Bearer-Token je Rahmen. Basis-URL und Rahmen-ID sind nicht geheim, liegen aber als Attribute im Broker, damit sie nicht in Rollen-Dateien stehen. Je Rahmen ein Geheimnis.
- Bis zu den Entscheidungen gilt die Empfehlung aus research.md: Option 2, GitHub-OAuth plus Passkey-Step-up, Schutzklasse „normal“ per systemd-creds, nur „benutzen“ im MVP.
- Die Härtung H1 (Rollen ohne allgemeines sudo) ist nicht Teil dieser Spec; ohne sie schützt der Broker nicht gegen eine kompromittierte Rolle (Bedrohungsmodell).
- Ein Nutzer, eine Instanz. Mehrere menschliche Nutzer mit eigenen Rechten sind nicht vorgesehen.
- Den ersten Passkey registriert der Nutzer über einen Einmal-Link vom Terminal (`sudo`), damit ein abgegriffenes Passwort oder GitHub-Konto keinen eigenen Faktor anlegen kann.
- Für GitHub-OAuth gibt es je Eingang (Tailnet, Funnel) eine OAuth-App, weil die Rückruf-URL an Host und Port gebunden ist; Client-Geheimnisse liegen als systemd-Credentials auf dem Server.
- Ein externer Secret Manager wird nicht genutzt: Ohne KMS beim Anbieter läge sein Zugangsschlüssel wieder auf dem Server (research.md, Abschnitt 6).
- Bildvorbereitung (Größe, Format) für den Bilderrahmen geschieht außerhalb des Brokers, z. B. mit Pillow; der Broker transportiert nur Bytes.
- Die Eingabe auf der Webseite läuft über HTTPS bis Tailscale; der Weg von Tailscale über die Frontdoor zum Broker bleibt auf dem Host.
- Die Bestätigung einzelner Aufrufe über Geräte (User Story 8) und der MCP-Endpunkt für Rollen kommen in späteren Ausbaustufen; die Fassung vom 2026-11-28 bleibt dafür die Vorlage (Git-Historie).
- „Selbst bauen oder bestehendes MCP-Gateway“ entscheidet der Plan der MCP-Ausbaustufe.

## Betroffene arc42-Kapitel

| Kapitel | Änderung (bei Umsetzung) |
| --- | --- |
| 03 Kontextabgrenzung | Externe Dienste mit Geheimnis nur über den Broker; erster Dienst Bilderrahmen |
| 05 Bausteinsicht | Broker als eigener Baustein: Webseite, Rollen-Schnittstelle, Ablage, Protokoll; `pocket-secret` |
| 06 Laufzeitsicht | Szenarien „Geheimnis anlegen“, „Anfrage und Freigabe“, „stellvertretender Request“, „Neustart“ |
| 07 Verteilungssicht | Dienst `pocket-broker` mit eigener Kennung, Sockets, `/broker/` in der Frontdoor, Schlüssel per systemd-creds |
| 08 Querschnittliche Konzepte | Sicherheit: Bedrohungsmodell, Härtungsstufen H0 bis H2, Nutzungsarten, Broker-Login, Passkey-Step-up, Schutzklassen |
| 09 Architekturentscheidungen | Neues ADR zur gewählten Option und Schlüsselverwaltung; ADR 9 präzisieren; ADR 22 bleibt bis zur GitHub-Ausbaustufe |
| 10 Qualitätsszenarien | Token nie sichtbar, Entzug wirkt sofort, Broker-Ausfall |
| 11 Risiken | Rollen mit sudo ohne Passwort; Rolle-gegen-Rolle; Verlust des Schlüssels; Broker als Single Point of Failure |
| 12 Meilensteine | Ausbaustufe 6 in MVP, GitHub, MCP und Bestätigung je Aufruf teilen |
| 13 Offene Fragen | Entscheidungen E1 bis E4; Härtung H1 |

Außerhalb von arc42 betroffen: `docs/rollen.md` (Zugänge der Rollen), `docs/bootstrap.md` (OAuth-Apps, Passkey-Einrichtung, Broker), die Vorlagen unter `host/templates/` (Hinweis auf `pocket-secret`, keine Tokens im Chat).
