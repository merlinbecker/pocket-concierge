# Feature Specification: Kartenverteiler

> **Status:** umgesetzt, teils ersetzt durch Spec 039, 040 und 041 · Stand 2026-12-01  
> Dienst, Geräteschlüssel und Vertraulichkeit gelten. Die Matrix kennt nur noch `heute` ([Spec 041](../041-nur-heute/spec.md)), geprüft wird bei einer Gerätemeldung statt nach Zeitplan ([Spec 039](../039-karte-bei-abruf/spec.md)), der Eigentümer darf von außen alles, Inhalte bleiben 7 Tage ohne Bilder ([Spec 040](../040-karten-aufraeumen/spec.md)).

**Feature Branch**: `main` (Spec-Ordner `specs/023-kartenverteiler`; gebaut wird erst nach Freigabe des Nutzers)

**Created**: 2026-11-30

**Status**: Gebaut (2026-11-30), MVP Web, Playdate, PicPak, parallel zum Bestand (Nachtrag des Nutzers: nicht auf Freigabe warten). Migration nur als Schalter, Standard „parallel“ (heutiger Weg). Aufgaben: [tasks.md](tasks.md). Plan: [plan.md](plan.md), Recherche: [research.md](research.md), Datenmodell: [data-model.md](data-model.md), Schnittstellen: [contracts/](contracts/), Kurzanleitung: [quickstart.md](quickstart.md).

**Input**: Auftrag des Nutzers vom 2026-11-30 („Kartenverteiler“, vormals „CardBroker“), Entscheidungen verbindlich: eigene Komponente auf demselben Server; Rollen liefern Karten-Daten, der Kartenverteiler wählt die Geräte, rendert je Profil und stellt zu, mit oder ohne Interaktion. Karte = Typ, Quelle (Rolle), Vertraulichkeit `offen | vertraulich`, Thema, Inhalt; Vertraulichkeit je Rolle vorgegeben, die Karte darf sie verschärfen, nicht lockern. Gerät = Name, Art, Profil, interaktiv ja/nein, Zustellweg, eigener sperrbarer Schlüssel (ersetzt `PDC_TOKEN`, Migration ohne Ausfall). Verteilung als Matrix Kartentyp × Gerät mit maximaler Vertraulichkeit je Gerät; neue Kartentypen zunächst AUS. Interaktion nur auf interaktiven Geräten, Antwort an die Quell-Rolle, Abhaken zieht auf allen Geräten sofort mit (auch PicPak). UI `/karten/` hinter dem Login. MVP: Web, Playdate, PicPak; G1 und Rabbit R1 als spätere Adapter. Ersetzt bzw. vereint Spec 004, 006 (Teile), die Profile im Server und `pocket-frame-push` (Spec 020).

Baut auf: [Spec 006](../006-kartenlogik/spec.md) (Kartenprüfung, DSL), [Spec 012](../012-kartendarstellung/spec.md)/[013](../013-karte-heute/spec.md) (Aktionen, Tageskarte), [Spec 014](../014-profil-picpak/spec.md)/[021](../021-picpak-farbe/spec.md) (Profil `picpak-400x300`), [Spec 005](../005-rechte-broker/spec.md) (Broker, Identität aus cgroup), [Spec 017](../017-web-konten/spec.md)/[018](../018-broker-oeffentlich/spec.md) (Konten, Zonen, Step-up), [Spec 020](../020-bilderrahmen-upload/spec.md) (Upload-Logik).

## Überblick

Heute schreibt der Concierge Karten über `pocket-card` in eine einzige Liste von pocket-server; jedes Gerät, das das gemeinsame Token `PDC_TOKEN` kennt, sieht alle Karten. Der Bilderrahmen bekommt die Tageskarte über einen eigenen Dienst (`pocket-frame-push`), der die Datenbank von pocket-server mitliest. Es gibt weder eine Geräteliste noch Regeln, welche Karte wohin darf, noch einen Begriff von Vertraulichkeit.

Der **Kartenverteiler** ist eine eigene Komponente (eigener Dienst, eigene Datenbank) zwischen den Rollen und den Geräten:

1. **Einliefern**: Eine Rolle liefert eine Karte mit Typ, Thema, Vertraulichkeit und Inhalt. Die Quelle erkennt der Kartenverteiler selbst (nicht aus einer Angabe der Rolle).
2. **Auswählen**: Matrix Kartentyp × Gerät plus maximale Vertraulichkeit je Gerät entscheiden, welche Geräte die Karte bekommen.
3. **Rendern**: je Geräteprofil (DSL-JSON für Web und Playdate, PNG für PicPak, später Kurztext für die Brille).
4. **Zustellen**: je Zustellweg (Push per SSE, Abruf mit Cursor, Push-Upload über den Broker).
5. **Zurückführen**: Interaktionen interaktiver Geräte gehen an die Quell-Rolle; Abhaken wird sofort auf allen Geräten sichtbar, die die Karte zeigen.

## Clarifications

### Session 2026-11-30

Verbindliche Entscheidungen des Nutzers (siehe Input). Zusätzlich hält die Bau-Rolle folgende Annahmen fest (Klärung ohne Rückfrage; Begründung in [research.md](research.md)):

- Eigene Komponente heißt eigener Dienst? → Ja: `pocket-karten.service` mit eigener SQLite-Datenbank und eigenen Unix-Sockets. Im MVP unter der Pocket-Kennung wie pocket-server; eigene Systemkennung ist eine spätere Härtung (zusammen mit H1).
- Wer ist die Quelle einer Karte? → Die Identität des einliefernden Prozesses aus `SO_PEERCRED` und cgroup, wie beim Broker (`rolle:<name>`, `dienst:<unit>`). Eine Rolle kann sich nicht als andere ausgeben (Grenze wie Spec 005, Stufe C).
- Was ist ein Kartentyp? → Ein kurzer Name (`heute`, `abend`, `erinnerung`, `quota`, `antwort`, `frage`, `test` …), den die Rolle mitgibt. Fehlt er (alte Aufrufe), leitet der Kartenverteiler ihn ab (Layout, Schlüssel, sonst `antwort`). Unbekannte Typen werden beim ersten Auftreten angelegt, auf allen Geräten AUS.
- Vertraulichkeit einer Karte oder einzelner Einträge? → Nur der ganzen Karte. Braucht eine Rolle beides, liefert sie zwei Karten.
- Wie wird das Bestandsgerät mit `PDC_TOKEN` übernommen? → Als Gerät „Playdate (Bestand)“ mit dem Hash des bisherigen Tokens. Es läuft unverändert weiter, bis der Nutzer ein neues Gerät gekoppelt und den Bestandsschlüssel gesperrt hat.
- Wie wird die Web-UI ein Gerät? → Jeder Browser kann sich als eigenes Web-Gerät koppeln (Gerätecookie zusätzlich zur Anmeldung). Browser des Eigentümers ohne Kopplung zählen bis auf Weiteres als Gerät „Web (Bestand)“, damit die Web-UI ohne Ausfall weiterläuft.
- Ändern von außen? → MVP: im Tailnet alles; von außen (nur Eigentümer) ansehen und rechte-mindernde Änderungen (Gerät sperren, Schalter AUS, Vertraulichkeit senken). Rechte-erweiternde Änderungen von außen erst mit eigenem GitHub-Step-up wie beim Broker (Phase 4, falls der Nutzer es will, offene Frage 3).
- Bestätigung beim Abhaken? → Der Kartenverteiler merkt den Eintrag sofort für alle Geräte als „vorgemerkt“ vor; die Quell-Rolle bestätigt mit einer neuen Fassung derselben Karte (gleicher Schlüssel). Meldet sie etwas anderes, gilt die Rolle.
### Nachtrag 2026-11-30 (Nutzer, über den Concierge)

- Arbeitsweise: nicht auf Freigabe warten, MVP bauen; offene Fragen mit begründeten Annahmen entscheiden, die als Standard gelten und per Konfiguration oder Regel änderbar bleiben (Abschnitt „Offene Fragen“).
- Außenwirkung nur als Schalter, nicht umgeschaltet: Geräte-Token (`PDC_KARTEN_MODE=parallel|karten`, Standard `parallel`) und PicPak-Upload (`POCKET_CONCIERGE_KARTEN_PICPAK=schatten|upload`, Standard `schatten`, `pocket-frame-push` bleibt zuständig).
- Präsenz und Aktualisierungsprofile (User Story 8, FR-037 bis FR-042).

- PicPak-Upload: gleiche Regeln wie Spec 020 (höchstens ein Upload je 60 s und Rahmen, nur bei geändertem Hash, Wechsel 05:30, Fehlerwege), dazu 5 s Sammelzeit nach einer Änderung.

### Nachtrag 2026-12-01 (Nutzer, über den Concierge)

- Der PicPak-Rahmen bekommt nur die Tageskarte: Vorgabe in der Matrix für PicPak-Geräte ist **nur `heute` an** (Bestandsgerät, neues Gerät ohne Vorlage), Aktualisierungsprofil ohne Rotation (`rotation: ["heute"]`). Vorhandene PicPak-Geräte stellt der Dienst einmalig so um (Meta `picpak_nur_heute`, Protokoll `matrix-vorgabe`); spätere Änderungen auf `/karten/` bleiben dem Nutzer überlassen. Gilt sinngemäß für `pocket-frame-push` (Spec 020, FR-014).
- Klarstellung am selben Tag: Aktualisierungsprofil des PicPak langsam mit drei festen Zeiten (05:30, 12:00, 17:00), dazwischen kein Upload: [Spec 027](../027-picpak-feste-zeiten/spec.md); ersetzt durch stündlich mit Start und Abschluss (Abendkarte nur zur letzten Zeit, Profilfeld `abschluss`): [Spec 030](../030-picpak-stuendlich/spec.md).

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Karten kommen nur dort an, wo sie hindürfen (Priority: P1)

Der Concierge liefert die Tageskarte (Typ `heute`, offen) und eine Karte mit einer privaten Notiz (Typ `notiz`, vertraulich). Der Kartenverteiler stellt die Tageskarte an Web, Playdate und PicPak zu, die Notiz nur an Web und Playdate; der PicPak hat als maximale Vertraulichkeit `offen`.

**Why this priority**: Das ist der Kern des Auftrags. Ohne Auswahl und Vertraulichkeit sieht jedes Gerät alles.

**Independent Test**: Drei Testgeräte (Web, Playdate, PicPak-Attrappe) und eine Matrix anlegen, zwei Karten einliefern: Jede landet genau auf den erlaubten Geräten; der Verlauf jedes Geräts zeigt nur seine Karten.

**Acceptance Scenarios**:

1. **Given** Typ `heute` ist für alle drei Geräte AN, **When** der Concierge eine offene Tageskarte liefert, **Then** bekommen alle drei sie, jedes in seinem Profil.
2. **Given** PicPak hat maximale Vertraulichkeit `offen`, **When** eine vertrauliche Karte eines Typs eintrifft, der für den PicPak AN ist, **Then** bekommt der PicPak sie nicht; der Verlauf des Kartenverteilers vermerkt „zurückgehalten: Vertraulichkeit“.
3. **Given** die Rolle `wissen` hat die Vorgabe `vertraulich`, **When** sie eine Karte mit `vertraulichkeit: offen` liefert, **Then** gilt `vertraulich` (Lockern wird ignoriert und protokolliert).
4. **Given** die Rolle `concierge` hat die Vorgabe `offen`, **When** sie eine Karte mit `vertraulich` liefert, **Then** gilt `vertraulich`.
5. **Given** ein Kartentyp `wetter` ist neu, **When** die erste Karte dieses Typs eintrifft, **Then** wird der Typ angelegt, ist auf allen bestehenden Geräten AUS, und die Karte landet nur im Verlauf des Kartenverteilers mit dem Hinweis „neuer Typ, noch nirgends eingeschaltet“.
6. **Given** eine Karte enthält eine Zeichenfolge, die wie ein Zugangsschlüssel aussieht, **When** sie eingeliefert wird, **Then** wird sie abgelehnt (Fehler an die Rolle, Protokolleintrag ohne den Wert).

---

### User Story 2 – Bestehende Geräte laufen ohne Unterbrechung weiter (Priority: P1)

Der Nutzer spielt den Kartenverteiler mit `sudo pocket-update` ein. Playdate und Web-UI zeigen danach dieselben Karten wie vorher, ohne neue Konfiguration. Der Bilderrahmen bekommt weiter seine Tageskarte. Erst danach koppelt der Nutzer Geräte neu und sperrt das gemeinsame Token.

**Why this priority**: Vorgabe des Nutzers („Migration ohne Ausfall“). Der Playdate ist das Leitgerät.

**Independent Test**: Vorher/Nachher mit `tools/fake_playdate.py` (gemeinsames Token, `/inbox?since=`), Web-UI per SSE und PicPak-Attrappe: gleiche Karten, gleiche Reihenfolge, Cursor laufen weiter; der Bilderrahmen bekommt höchstens ein Bild doppelt (gleicher Hash: keines).

**Acceptance Scenarios**:

1. **Given** der Playdate nutzt `PDC_TOKEN`, **When** der Kartenverteiler erstmals startet, **Then** gibt es das Gerät „Playdate (Bestand)“ mit dem Hash dieses Tokens, alle vorhandenen Kartentypen sind dafür AN, und `/inbox?since=<alter Cursor>` liefert ab dort weiter.
2. **Given** die Web-UI ist geöffnet, **When** pocket-server und Kartenverteiler neu starten, **Then** setzt die SSE-Verbindung mit `Last-Event-ID` fort, ohne Lücke und ohne Doppel.
3. **Given** `pocket-frame-push` war eingeschaltet, **When** der PicPak-Adapter übernimmt, **Then** lädt höchstens einer von beiden zu einem Zeitpunkt hoch; `pocket-frame-push` wird erst abgeschaltet, nachdem der Adapter eine Freigabe beim Broker hat und einmal erfolgreich hochgeladen hat.
4. **Given** der Nutzer sperrt „Playdate (Bestand)“, **When** ein Client mit `PDC_TOKEN` abruft, **Then** 401; neu gekoppelte Geräte laufen weiter.

---

### User Story 3 – Gerät anmelden, sperren, verwalten (Priority: P1)

Der Nutzer öffnet `/karten/`, wählt „Gerät anmelden“, Art „Playdate“, Name „Playdate“. Die Seite zeigt einen Kopplungscode; der Playdate zeigt nach dem Start „Code eingeben auf /karten/“ bzw. der Nutzer tippt den Code, den der Playdate anzeigt, auf der Seite ein. Danach hat das Gerät einen eigenen Schlüssel. Geht es verloren, sperrt der Nutzer genau dieses Gerät.

**Why this priority**: Eigener Schlüssel je Gerät ersetzt das gemeinsame Token, das größte Sicherheitsrisiko sobald mehr als ein Gerät im Spiel ist.

**Independent Test**: Gerätekopplung mit Testclient (Gerätecode-Ablauf), Abruf mit neuem Schlüssel gelingt; Sperren: nächster Abruf 401, offene SSE-Verbindung binnen 5 s getrennt; andere Geräte unverändert.

**Acceptance Scenarios**:

1. **Given** ein neues Gerät mit Anzeige (Playdate, später Brille), **When** es die Kopplung startet, **Then** zeigt es einen kurzen Code; gibt der Nutzer ihn in `/karten/` ein und bestätigt Name, Art und Vorgaben, **Then** bekommt das Gerät beim nächsten Nachfragen seinen Schlüssel genau einmal.
2. **Given** ein Browser, **When** der angemeldete Eigentümer „Diesen Browser als Gerät anmelden“ wählt (oder einen Code bzw. QR-Link vom anderen Browser nutzt), **Then** wird er ein eigenes Web-Gerät; der Schlüssel liegt nur in einem `HttpOnly`-Cookie.
3. **Given** ein PicPak, **When** der Nutzer ihn anmeldet, **Then** gibt er statt eines Schlüssels den Namen des Broker-Zugangs an; der Kartenverteiler fragt beim Broker die Freigabe an und zeigt deren Stand.
4. **Given** ein Gerät ist gesperrt, **When** es abruft, Interaktionen schickt oder verbunden ist, **Then** wird alles abgelehnt bzw. getrennt, ohne zu verraten, ob es den Schlüssel gab.
5. **Given** ein Kopplungscode, **When** er nach 10 Minuten oder ein zweites Mal benutzt wird, **Then** ist er ungültig.

---

### User Story 4 – Matrix einstellen (Priority: P1)

Der Nutzer sieht in `/karten/` eine Tabelle: Zeilen Kartentypen, Spalten Geräte, je Zelle ein Schalter; im Kopf je Gerät die maximale Vertraulichkeit. Er schaltet `erinnerung` für den PicPak aus und `wetter` für den Playdate an. Jede Änderung steht im Protokoll.

**Why this priority**: Ohne Matrix bleiben neue Typen unsichtbar (Vorgabe „zunächst AUS“).

**Independent Test**: API-Test: Schalter setzen, Karte einliefern, Zustellung prüfen; Protokoll enthält Akteur, Typ, Gerät, alt → neu; die Hash-Kette ist gültig.

**Acceptance Scenarios**:

1. **Given** die Matrix, **When** ein Schalter umgelegt wird, **Then** gilt er für alle danach eingelieferten Karten; bereits zugestellte Karten bleiben (kein rückwirkendes Löschen), außer bei Senken der Vertraulichkeit (siehe 3).
2. **Given** ein neues Gerät, **When** es angemeldet wird, **Then** sind alle Typen AUS, außer der Nutzer wählt eine Vorlage („wie Gerät X“ oder die Standardvorlage der Geräte-Art).
3. **Given** ein Gerät hat `vertraulich`, **When** der Nutzer auf `offen` senkt, **Then** zeigt das Gerät ab sofort keine vertraulichen Karten mehr (Push-Geräte bekommen ein Entfernen-Ereignis, Abruf-Geräte eine Ersetzung, PicPak ein neues Bild).
4. **Given** öffentlich ohne Tailnet, **When** der Eigentümer einen Schalter AN legen will, **Then** 403 `tailnet` (bzw. `stepup` ab Phase 4); AUS legen und Gerät sperren gehen.

---

### User Story 5 – Abhaken zieht überall sofort mit (Priority: P1)

Der Nutzer hakt auf dem Playdate „Spülmaschine ausräumen“ ab. Die Web-UI zeigt den Punkt im selben Moment als vorgemerkt, der Bilderrahmen bekommt binnen gut einer Minute ein Bild mit dem Punkt als erledigt. Der Concierge bekommt die Interaktion und bestätigt mit der neuen Tageskarte.

**Why this priority**: Ausdrücklicher Wunsch des Nutzers; heute sieht nur das abhakende Gerät „vorgemerkt“.

**Independent Test**: Zwei Push-Testclients, ein Abruf-Client und eine PicPak-Attrappe; Interaktion `check` auf einem: Push-Clients bekommen das Ereignis `zustand` in ≤ 2 s, der Abruf-Client beim nächsten Abruf die neue Fassung, die Attrappe ein Upload nach Sammelzeit und 60-s-Regel; beim Concierge genau eine Eingabe.

**Acceptance Scenarios**:

1. **Given** eine Tageskarte auf Web, Playdate und PicPak, **When** auf einem interaktiven Gerät ein Eintrag abgehakt wird, **Then** gilt er sofort auf allen Geräten als vorgemerkt, und die Quell-Rolle bekommt genau eine Eingabe mit Kartenbezug.
2. **Given** dieselbe Interaktion kommt zweimal (Netzabbruch), **Then** entsteht eine Eingabe.
3. **Given** zwei Geräte haken denselben Punkt fast gleichzeitig ab, **Then** ist er einmal vorgemerkt, die Rolle bekommt eine Eingabe.
4. **Given** die Rolle schickt die bestätigte Karte, **Then** ersetzt sie die vorgemerkte Fassung überall; ein PicPak-Upload folgt nur, wenn sich das Bild ändert.
5. **Given** Quota-Pause, **When** abgehakt wird, **Then** bleibt „vorgemerkt“ sichtbar (Web: „wartet“), bis die Rolle antwortet.
6. **Given** ein Anzeige-Gerät (PicPak), **When** es eine Karte mit Aktionen zeigt, **Then** zeigt es sie ohne Aktionen; Interaktionen von nicht interaktiven Geräten werden abgelehnt.
7. **Given** ein Gerät, das eine Karte nie bekommen hat, **When** es eine Interaktion dazu schickt, **Then** 404 (keine Antwort auf fremde Karten).

---

### User Story 6 – Verlauf mit Vorschau und Testkarte (Priority: P2)

Der Nutzer wählt in `/karten/` ein Gerät und sieht die letzten 30 Tage: wann welche Karte (Typ, Quelle, Vertraulichkeit) in welcher Fassung zugestellt wurde, mit Vorschau so, wie das Gerät sie zeigt, sowie zurückgehaltene Karten mit Grund. „Testkarte senden“ schickt eine offene Karte nur an dieses Gerät.

**Why this priority**: Nachvollziehbarkeit und Fehlersuche; nicht nötig, damit Karten ankommen.

**Independent Test**: Karten an zwei Geräte, Verlauf je Gerät abrufen, Vorschau für Profil `picpak-400x300` ist das PNG des letzten Uploads, für Web/Playdate die DSL-Fassung im Browser-Renderer; Einträge älter als 30 Tage sind gelöscht.

**Acceptance Scenarios**:

1. **Given** ein Gerät hat in 30 Tagen 50 Karten bekommen, **When** der Verlauf geöffnet wird, **Then** zeigt er alle 50 neueste zuerst, blätterbar, mit Vorschau auf Klick.
2. **Given** eine Zustellung ist 31 Tage alt, **When** die tägliche Aufräumarbeit lief, **Then** sind Zustellung, nicht mehr referenzierte Fassungen und Vorschaubilder gelöscht.
3. **Given** „Testkarte senden“, **Then** erscheint auf dem Gerät eine Karte „Testkarte“ mit Uhrzeit; sie umgeht die Matrix, aber nie die Vertraulichkeit (sie ist offen), und steht im Protokoll.

---

### User Story 8 – Präsenz und Aktualisierungsprofile (Priority: P2)

Der Kartenverteiler weiß laufend, welche Geräte verbunden bzw. aktiv sind (SSE offen, letzter Abruf, letzte Meldung, bekannter Weckplan wie `next_poll_eta` des Rahmendienstes). Interaktive Geräte bekommen Live-Updates, solange sie verbunden sind; nicht verbundene bekommen nichts gepusht, nur beim Abruf den aktuellen Stand. Langsame Anzeigen wie der PicPak bekommen wenige Updates am Tag (z. B. 05:30, 12:00, 18:00) und rotieren durch eingestellte Kartentypen. Wird ein Gerät aktiv, stellt der Kartenverteiler die aktuellen Karten zusammen und fragt fehlende (z. B. die Tageskarte von heute) bei der Quell-Rolle an, mit Zeitgrenze und Rückfall auf die letzte vorhandene Karte. `/karten/` zeigt online/offline, nächstes erwartetes Aufwachen und letzte Zustellung.

**Why this priority**: Spart Uploads und Akku bei langsamen Anzeigen und sorgt dafür, dass ein Gerät beim Aufwachen den aktuellen Stand zeigt; der MVP liefert auch ohne das.

**Independent Test**: Uhr-Attrappe: PicPak mit Zeitplan 05:30/12:00/18:00 und Rotation `heute, abend` lädt genau zu diesen Zeiten (plus beim Abhaken) hoch; ein Abruf-Gerät nach 10 Minuten Pause gilt als neu aktiv, fehlt `heute-<T>`, geht genau eine Anforderung an die Quelle, nach der Frist wird die letzte Karte geliefert.

**Acceptance Scenarios**:

1. **Given** ein Web-Gerät mit offenem Strom, **Then** ist es online; 120 s nach Schließen ohne Abruf offline.
2. **Given** ein PicPak mit Upload-Antwort `next_poll_eta`, **Then** zeigt `/karten/` dieses nächste Aufwachen.
3. **Given** Zeitplan mit Rotation `heute, abend`, **When** 18:00 erreicht ist, **Then** wird die nächste Karte der Rotation gerendert und (im Modus `upload`) hochgeladen; im Modus `schatten` nur gerendert und im Verlauf vermerkt.
4. **Given** ein Gerät wird aktiv und die Tageskarte von heute fehlt, **Then** geht höchstens eine Anforderung je 30 Minuten an die Quell-Rolle; kommt binnen Frist nichts, gilt die letzte vorhandene Karte.
5. **Given** ein interaktives Gerät ist nicht verbunden, **Then** wird ihm nichts gepusht; beim nächsten Abruf bekommt es alles seit seinem Cursor.

---

### User Story 7 – Weitere Geräte-Arten als Adapter (Priority: P3)

Weitere Geräte (E-Ink mit Abruf, Even Realities G1 mit Controller, Rabbit R1) kommen als Adapter dazu, ohne Änderung an Rollen, Matrix oder bestehenden Adaptern.

**Why this priority**: Spätere Ausbaustufe; der MVP muss die Schnittstelle dafür bieten.

**Independent Test**: Ein Test-Adapter „kurztext“ wird registriert; ein Gerät dieser Art bekommt Karten als Kurztext, alle bisherigen Tests bleiben grün.

**Acceptance Scenarios**:

1. **Given** ein neuer Adapter mit Profil und Zustellweg, **When** ein Gerät dieser Art angemeldet wird, **Then** erscheint es als neue Spalte der Matrix, alle Typen AUS.
2. **Given** ein Gerät meldet, dass es eine Karte nicht darstellen kann, **Then** bekommt es die Textfassung (Spec 006, FR-008).

### Edge Cases

- **Kartenverteiler nicht erreichbar** beim Einliefern: `pocket-card` meldet Exit-Code 69 und wiederholt mit `--wait` (wie `pocket-secret`); die Rolle verliert die Karte nicht, wenn sie wiederholt. pocket-server liefert Bestandsabrufe währenddessen mit 503 statt mit leerer Liste.
- **Gerät lange offline**: Zustellungen bleiben 30 Tage; danach meldet der Abruf „ältere Karten verworfen“ (Spec 004, FR-023).
- **Gleicher Schlüssel, neue Fassung**: ersetzt die alte auf allen Geräten, die sie hatten; Geräte, für die der Typ inzwischen AUS ist, behalten die alte Fassung nicht als „aktuell“, sondern bekommen ein Entfernen-Ereignis.
- **Vertraulichkeit einer Folgefassung steigt** (gleicher Schlüssel, jetzt `vertraulich`): Geräte unter der Freigabe bekommen ein Entfernen-Ereignis bzw. beim PicPak den Rückfall auf die letzte zulässige Karte oder „Keine Karte“.
- **Matrix ändert sich, während eine Zustellung läuft**: Entscheidung fällt einmal beim Einliefern und wird je Zustellung gespeichert (nachvollziehbar im Verlauf).
- **Interaktion auf veralteter Fassung**: geht mit Fassungsnummer an die Rolle (Spec 006, US3 Szenario 5).
- **Erinnerungswerte** (`remind:<id>:<n>:<aktion>`): führt der Kartenverteiler wie bisher pocket-server sofort ohne Modell aus und meldet dann an den Concierge.
- **Rolle unbekannt** (Prozess außerhalb einer Rollen-Unit, z. B. Shell des Nutzers): Quelle `admin` bzw. `dienst:<unit>`; Vorgabe-Vertraulichkeit `vertraulich`, bis der Nutzer sie anders setzt.
- **PicPak-Freigabe fehlt** nach der Übernahme: Adapter wartet wie `pocket-frame-push` (einmal Anfrage, einmal Hinweis), `pocket-frame-push` bleibt bis zum ersten Erfolg aktiv.
- **Zwei Browser derselben Person**: zwei Web-Geräte, je eigene Matrix-Spalte; Vorlage „wie Gerät X“ macht das bequem.
- **Uhr eines Geräts falsch**: Reihenfolge und Cursor hängen nur am Server.

## Requirements *(mandatory)*

### Functional Requirements

**Komponente und Einliefern**

- **FR-001**: Der Kartenverteiler MUSS als eigener Dienst mit eigener Datenbank laufen und die einzige Stelle sein, die Karten an Geräte verteilt. pocket-server DARF Karten nicht mehr selbst an Geräte ausliefern; seine Bestands-Endpunkte für Geräte reichen an den Kartenverteiler weiter.
- **FR-002**: Rollen und Dienste MÜSSEN Karten über eine lokale Schnittstelle einliefern, deren Quelle der Kartenverteiler aus der Prozess-Identität bestimmt (`rolle:<name>`, `dienst:<unit>`, sonst `admin`), nie aus einer Angabe des Aufrufers.
- **FR-003**: Eine eingelieferte Karte MUSS haben: Typ, Thema, Vertraulichkeit (optional), Inhalt (Karte nach Karten-DSL, inkl. Layout-Karten), optional Kartenschlüssel und Job-Bezug. Der Inhalt MUSS durch dieselbe Prüfung wie bisher laufen (`server/cards.py`, Spec 006 FR-006 bis FR-011); kaputte Inhalte werden repariert oder zur Textkarte.
- **FR-004**: Die wirksame Vertraulichkeit MUSS das Maximum aus Vorgabe der Quelle und Angabe der Karte sein (`offen` < `vertraulich`). Ein Lockerungsversuch MUSS protokolliert werden.
- **FR-005**: Karten DÜRFEN keine Geheimnisse enthalten. Der Kartenverteiler MUSS Inhalte auf bekannte Token-Muster prüfen (wie die Bereinigung des Brokers) und solche Karten ablehnen; Protokoll und Fehlermeldung enthalten den Wert nicht.
- **FR-006**: Fehlt der Typ, MUSS er abgeleitet werden (`layout day` → `heute`, `day-summary` → `abend`, Schlüssel `remind-*` → `erinnerung`, `quota*` → `quota`, sonst `antwort`). Ein unbekannter Typ MUSS beim ersten Auftreten angelegt werden und auf allen bestehenden Geräten AUS sein.
- **FR-007**: Eine Karte mit Schlüssel MUSS als neue Fassung derselben Karte gelten; je Schlüssel gibt es genau eine aktuelle Fassung.
- **FR-008**: Bestehende Aufrufe von `pocket-card` (Job-ID, eine oder mehrere Karten, `CARD:`-Zeilen) MÜSSEN weiter funktionieren; Nebenwirkungen wie Job-Status und Quittung von Erinnerungen bleiben erhalten.

**Geräte und Schlüssel**

- **FR-009**: Der Kartenverteiler MUSS eine Geräteliste führen: ID, Name, Art, Profil, interaktiv ja/nein, Zustellweg, maximale Vertraulichkeit, Zustand (aktiv, gesperrt), angemeldet seit, zuletzt gesehen, Bestandsmarke.
- **FR-010**: Jedes Gerät mit eigenem Zugriff MUSS einen eigenen Schlüssel haben, der nur einmal im Klartext erscheint und nur als Hash gespeichert wird. Geräte, die nur über den Broker beliefert werden (PicPak), haben statt eines Schlüssels einen Broker-Zugang.
- **FR-011**: Ein Gerät MUSS einzeln sperrbar sein; danach MÜSSEN Abruf, Interaktion und Ingest abgelehnt und offene Verbindungen binnen 5 s getrennt werden. Push-Geräte bekommen nichts mehr.
- **FR-012**: Anmelden MUSS über `/karten/` gehen: (a) Gerätecode-Ablauf für Geräte mit Anzeige, (b) Kopplung eines Browsers über Sitzung und Gerätecookie (Code bzw. QR-Link für einen anderen Browser), (c) Broker-Zugang für Push-Upload-Geräte, (d) Schlüssel einmal anzeigen zum Abtippen als Rückfall. Codes gelten 10 Minuten und einmal; höchstens 5 offene Kopplungen.
- **FR-013**: Beim ersten Start MUSS der Kartenverteiler Bestandsgeräte anlegen: „Playdate (Bestand)“ mit dem Hash von `PDC_TOKEN` (falls gesetzt und kein Beispielwert), „Web (Bestand)“ für angemeldete Browser des Eigentümers ohne Gerätecookie, und, falls `POCKET_CONCIERGE_FRAME_PUSH` gesetzt ist, je Eintrag ein PicPak-Gerät. Für Bestandsgeräte sind alle bis dahin bekannten Typen AN, maximale Vertraulichkeit `vertraulich` (Verhalten wie heute).
- **FR-014**: Die Geräte-Anmeldung MUSS Ingest einschließen: pocket-server MUSS Geräte-Schlüssel für Audio, Text und Interaktion beim Kartenverteiler prüfen lassen (Ergebnis höchstens 5 s zwischengespeichert).

**Verteilung**

- **FR-015**: Eine Karte MUSS genau an die Geräte gehen, die aktiv sind, deren Matrix-Schalter für den Typ AN ist und deren maximale Vertraulichkeit die wirksame Vertraulichkeit der Karte erreicht.
- **FR-016**: Die Entscheidung MUSS je Karte und Gerät gespeichert werden (zugestellt bzw. zurückgehalten mit Grund: Typ aus, Vertraulichkeit, gesperrt).
- **FR-017**: Neue Geräte starten mit allen Typen AUS; Vorlagen („wie Gerät X“, Standard je Art) DÜRFEN beim Anmelden gewählt werden.
- **FR-018**: Senkt der Nutzer die maximale Vertraulichkeit eines Geräts oder schaltet einen Typ aus, MÜSSEN betroffene, noch aktuelle Karten vom Gerät genommen werden (Entfernen-Ereignis, Ersatz-Fassung bzw. neues Bild). Rechte-erweiternde Änderungen wirken nur für neue Karten und neue Fassungen.
- **FR-019**: Reihenfolge je Gerät MUSS die Einlieferungsreihenfolge sein; Cursor sind Server-Nummern.

**Rendern und Zustellen**

- **FR-020**: Je Gerät MUSS ein Profil die Darstellung festlegen; MVP: `playdate-400x240` (DSL-JSON, Client zeichnet; Web und Playdate) und `picpak-400x300` (PNG vom Server, Spec 014/021). Adapter MÜSSEN die Grenzen ihres Profils einhalten; Anzeige-Profile zeigen keine Aktionen.
- **FR-021**: Zustellwege im MVP: Web per SSE mit Fortsetzung (`Last-Event-ID`), Playdate per Abruf mit Cursor (inkl. Bestandspfad `/inbox?since=`), PicPak per Push-Upload über den Broker (`pocket-secret http … PUT`), Identität `dienst:pocket-karten`.
- **FR-022**: Der PicPak-Adapter MUSS die Regeln aus Spec 020 übernehmen: Auswahl der aktuellen Karte mit Rahmentag (Wechsel 05:30 Ortszeit) für Datumsschlüssel, höchstens ein Upload je 60 s und Rahmen, nur bei geändertem SHA-256, Fehlerwege und Hinweise (429, 5xx, 75, 77, `no_grant`), Neustart verwirft Wartezeiten außer `Retry-After`. Neu: 5 s Sammelzeit nach einer Änderung.
- **FR-023**: Zustellung MUSS mindestens einmal erfolgen; Karten haben stabile IDs mit Fassungsnummer, damit Geräte Doppelte erkennen.
- **FR-024**: Zustellung an externe Dienste DARF nur über den Broker laufen; der Kartenverteiler hält keine Tokens.

**Interaktion und Abgleich**

- **FR-025**: Interaktionen (`choose`, `check`, `uncheck`) MÜSSEN nur von aktiven, interaktiven Geräten und nur für Karten angenommen werden, die diesem Gerät zugestellt wurden; idempotent über die Kennung des Geräts.
- **FR-026**: Die Antwort MUSS an die Quell-Rolle gehen, mit Kartenbezug (Typ, Thema, Schlüssel, Fassung, Eintrag, Wert). Für `rolle:concierge` über die bestehende Auftragsschlange von pocket-server (Quota-Verhalten bleibt), für andere Rollen per `pocket-inbox`; Quellen `dienst:*` bzw. `admin` an den Concierge.
- **FR-027**: Bei `check`/`uncheck` MUSS der Kartenverteiler den Eintrag sofort für alle Geräte mit dieser Karte vormerken (neue Fassung mit Vormerkung) und an alle verteilen: Push-Geräte ≤ 2 s, Abruf-Geräte beim nächsten Abruf, PicPak nach Sammelzeit und 60-s-Regel. Bei Auswahlfragen gilt die erste Antwort, weitere werden als „schon beantwortet“ quittiert.
- **FR-028**: Die nächste Fassung der Quell-Rolle mit gleichem Schlüssel MUSS Vormerkungen auflösen (die Rolle gilt).

**UI `/karten/` und Rechte**

- **FR-029**: `/karten/` MUSS eine Seite der Frontdoor mit Zone `owner-only` sein: nur Eigentümer bzw. Tailnet-Identität, Gäste nie.
- **FR-030**: Die Seite MUSS bieten: Geräteliste (Zustand, zuletzt gesehen, Bestandswarnung), Anmelden, Umbenennen, Sperren, Entsperren, Entfernen; Matrix mit maximaler Vertraulichkeit je Gerät und Vorgabe je Rolle; Verlauf je Gerät 30 Tage mit Vorschau; Testkarte; Protokoll mit Prüfung der Kette.
- **FR-031**: Im Tailnet MÜSSEN alle Änderungen direkt gehen (Akteur `tailnet:<login>`). Von außen MÜSSEN rechte-mindernde Änderungen mit Eigentümer-Sitzung und CSRF gehen (Akteur `github:<login>`); rechte-erweiternde Änderungen MÜSSEN von außen abgelehnt werden (`403 tailnet`), bis ein Step-up gebaut ist (Phase 4).
- **FR-032**: Jede Änderung an Geräten, Matrix, Vorgaben und jede Testkarte MUSS im Protokoll des Kartenverteilers stehen (Akteur, Zeit, alt → neu), verkettet per SHA-256 wie das Protokoll des Brokers, ohne Schlüssel und ohne Karteninhalte.

**Aufbewahrung und Betrieb**

- **FR-033**: Zustellungen, Fassungen, Interaktionen und Vorschaubilder MÜSSEN 30 Tage aufbewahrt und danach gelöscht werden; das Protokoll 90 Tage mit Anker wie beim Broker.
- **FR-034**: `pocket-status` MUSS je Gerät Zustand, zuletzt gesehen und (PicPak) letzten Upload zeigen; Journal ohne Karteninhalte und ohne Schlüssel.
- **FR-035**: Alles MUSS lokal ohne echte Geräte testbar sein: Attrappen für Rolle (Socket), Playdate (`tools/fake_playdate.py`), Web (SSE-Client), PicPak (`pocket-secret`-Attrappe) (Prinzip V).
- **FR-036**: Neue Adapter MÜSSEN sich durch ein Profil, einen Zustellweg und einen Eintrag in der Liste der Geräte-Arten anbinden lassen, ohne Änderung an Rollen, Matrix oder anderen Adaptern.

**Präsenz und Aktualisierung**

- **FR-037**: Der Kartenverteiler MUSS je Gerät die Präsenz führen: online, wenn ein Strom offen ist, der letzte Abruf jünger als `PKK_ONLINE_S` (Standard 120 s) ist oder ein Push-Gerät nach erfolgreichem Upload vor seinem bekannten nächsten Aufwachen steht; dazu zuletzt gesehen, nächstes erwartetes Aufwachen, letzte Zustellung.
- **FR-038**: Jedes Gerät MUSS ein Aktualisierungsprofil haben: `live` (Standard interaktiv: Push sofort, solange verbunden) oder `zeitplan` (Standard PicPak: Zeiten, Rotation von Kartentypen in Reihenfolge, optional Takt, optional sofort beim Abhaken); einstellbar auf `/karten/`.
- **FR-039**: Nicht verbundenen Geräten DARF nichts gepusht werden; Push-Adapter wie der PicPak-Upload laufen nur nach ihrem Aktualisierungsprofil.
- **FR-040**: Wird ein Gerät aktiv (Strom geöffnet, Abruf nach Pause, Zeitpunkt des Zeitplans), MUSS der Kartenverteiler die aktuellen Karten zusammenstellen und fehlende Karten mit Auffrischregel (Standard: Typ `heute` braucht `heute-<Rahmentag>`) bei der Quelle anfordern: höchstens einmal je Schlüssel in 30 Minuten, Frist `PKK_ANFORDERN_FRIST_S` (Standard 90 s), danach Rückfall auf die letzte vorhandene Karte.
- **FR-041**: `/karten/` MUSS je Gerät online/offline, nächstes erwartetes Aufwachen und letzte Zustellung zeigen.
- **FR-042**: Migrationsschalter mit Außenwirkung MÜSSEN als Konfiguration vorliegen und standardmäßig den heutigen Weg lassen: `PDC_KARTEN_MODE=parallel` (pocket-server bedient `PDC_TOKEN` und ungekoppelte Browser wie heute; nur neue Schlüssel und gekoppelte Browser gehen an den Kartenverteiler) und `POCKET_CONCIERGE_KARTEN_PICPAK=schatten` (rendern ohne Upload).

### Key Entities

- **Karte / Fassung**: Typ, Quelle, Thema, wirksame Vertraulichkeit, Schlüssel, Job, Inhalt (geprüfte DSL), Fassungsnummer, Zeitpunkt, Vormerkungen.
- **Kartentyp**: Name, Anzeigename, angelegt von (Quelle), erstmals gesehen.
- **Quelle (Rolle)**: Identität, Vorgabe-Vertraulichkeit, Antwortweg.
- **Gerät**: Name, Art, Profil, interaktiv, Zustellweg, maximale Vertraulichkeit, Zustand, Schlüssel-Hash bzw. Broker-Zugang, Bestandsmarke, zuletzt gesehen.
- **Matrix-Eintrag**: Typ × Gerät → AN/AUS.
- **Zustellung**: Fassung × Gerät, Ergebnis (zugestellt, zurückgehalten + Grund, entfernt), Cursor-Nummer, Zeit, Render-Hash.
- **Interaktion**: Kennung des Geräts, Gerät, Fassung, Aktion, Eintrag, Wert, weitergegeben an, Zeit.
- **Kopplung**: Code (gehasht), Art, Ablauf, Zustand.
- **Protokolleintrag**: Ereignis, Akteur, Daten ohne Geheimnisse, Hash der Kette.
- Einzelheiten: [data-model.md](data-model.md).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In einem Test mit 3 Geräten, 2 Rollen, 6 Typen und je 20 offenen und vertraulichen Karten landet keine vertrauliche Karte auf einem Gerät mit Freigabe `offen` (0 von 40) und jede erlaubte Karte genau einmal je Gerät.
- **SC-002**: Nach dem Einspielen laufen Playdate-Testclient (gemeinsames Token, alter Cursor), Web-UI und Bilderrahmen ohne Änderung an ihrer Konfiguration weiter; kein Testlauf verliert oder verdoppelt eine Karte.
- **SC-003**: Abhaken auf einem Gerät erscheint auf verbundenen Push-Geräten in 95 % der Fälle binnen 2 s, auf dem PicPak spätestens 65 s nach dem letzten Upload; die Quell-Rolle bekommt genau eine Eingabe.
- **SC-004**: Nach dem Sperren eines Geräts wird die nächste Anfrage abgelehnt, eine offene Verbindung ist binnen 5 s getrennt; andere Geräte laufen ohne Unterbrechung.
- **SC-005**: Ein neues Gerät ist mit Gerätecode in unter 2 Minuten angemeldet.
- **SC-006**: Jede Änderung an Matrix, Geräten und Vorgaben steht im Protokoll; die Prüfung der Kette meldet nach 1 000 Änderungen „unverändert“.
- **SC-007**: Kein Test findet einen Weg, von außen ohne Tailnet einen Schalter AN zu legen, ein Gerät anzumelden oder eine Vertraulichkeit zu erhöhen.
- **SC-008**: Ein Test-Adapter „kurztext“ lässt sich ergänzen, ohne dass sich bestehende Tests ändern.
- **SC-009**: Die Datenbank wächst bei 300 Karten pro Tag und 5 Geräten über 30 Tage auf unter 100 MB.

## Assumptions

- **Eine Person, wenige Geräte** (bis etwa 10), einige hundert Karten pro Tag.
- **Prozess und Kennung**: `pocket-karten.service` unter der Pocket-Kennung (Lesezugriff auf Assets, `pocket-inbox`, gleiche Venv wie pocket-server). Eigene Systemkennung erst mit H1 (Restrisiko wie pocket-server: unter H0 kann jede Rolle die Datenbank lesen).
- **Vorgaben je Quelle**: `rolle:concierge` startet mit `offen` (sonst bekäme der Bilderrahmen keine Tageskarte), alle anderen Quellen mit `vertraulich` (fail-closed). Siehe offene Frage 1.
- **Gäste** (Konten aus Spec 017 mit Recht auf `/concierge/`) sehen keine Karten, solange ihr Browser nicht vom Eigentümer gekoppelt ist. Heute sehen sie alle Karten. Siehe offene Frage 2.
- **Bestandsschlüssel** bleibt gültig, bis der Nutzer ihn sperrt; `pocket-status` warnt, solange er aktiv ist.
- **Karten-DSL** bleibt Version 1; neu ist nur das optionale Feld `pending` an Checklisten-Einträgen bzw. Tages-To-dos (DSL 1.5), das alte Clients ignorieren (sie sehen den Eintrag als erledigt, weil `done` gesetzt ist).
- **Typ `antwort`** (Antworten auf Eingaben) geht wie heute an alle Geräte, für die er AN ist; „nur an das fragende Gerät“ ist offene Frage 5. **Nachtrag 2026-11-30**: Für Quittungen der Eingangs-Queue gelöst mit [Spec 025](../025-quittung-am-geraet/spec.md) (Zielgerät `an_geraet` für ausgewählte Dienste, Typ `eingang`, Rückkanal zur Queue).
- **Ingest** (Audio, Text) bleibt in pocket-server und der Eingangs-Queue (Spec 002); der Kartenverteiler prüft dafür nur den Geräteschlüssel.
- **Broker**: Der PicPak-Adapter braucht eine neue Freigabe „benutzen“ für `dienst:pocket-karten`; die bestehende Freigabe für `dienst:pocket-frame-push` wird nach der Übernahme vom Nutzer entzogen.
- **Spätere Adapter** (E-Ink mit Abruf, G1, Rabbit R1) sind nicht Teil des MVP; die Zustellwege sind in [research.md](research.md) beschrieben und als „später, zu prüfen“ markiert.

## Was übernommen und was ersetzt wird

| Quelle | Übernommen in 023 | Als ersetzt zu markieren (bei der Umsetzung) |
| --- | --- | --- |
| [Spec 004](../004-device-gateway-push/spec.md) Device-Gateway | Registry mit eigenem Schlüssel je Gerät, gehasht, sperrbar (FR-001–003), Ordnung und Cursor (FR-010, 017, 018), Bestandsabruf `/inbox?since=` (FR-019), Push mit Fortsetzung (FR-020), erste Antwort gewinnt (FR-022), Aufbewahrung mit Hinweis (FR-023), Testbarkeit (FR-028) | ganze Ausgabeseite: Themen-Abos (FR-008/009, ersetzt durch Matrix), Adapter (FR-011–015), Zustellung und Push (FR-016–023), Kopplung (FR-004). **Nicht** ersetzt: Ingest (FR-024/025) bleibt bei pocket-server bzw. Spec 002; explizite Quittungen (FR-021) entfallen vorerst, Cursor genügt |
| [Spec 006](../006-kartenlogik/spec.md) Kartenlogik | Prüfung, Reparatur, Textkarte, DSL-Versionierung bleiben dort gültig (FR-001–011, 021–026) und werden vom Kartenverteiler aufgerufen; Kartenschlüssel (FR-004), Interaktion mit Kartenbezug, Idempotenz, Zustand (FR-012–016) | Geräteunabhängigkeit und Adapter (FR-018–020) sowie das Entity „Geräteprofil“: jetzt Profil und Adapter des Kartenverteilers |
| Profile im Server ([Spec 014](../014-profil-picpak/spec.md), [021](../021-picpak-farbe/spec.md)) | Renderer `picpak.py` und `render.js` unverändert als Renderer der Profile | `GET /internal/render/picpak` (wird Vorschau-Endpunkt des Kartenverteilers; der alte Pfad bleibt eine Version lang als Weiterleitung) |
| [Spec 020](../020-bilderrahmen-upload/spec.md) `pocket-frame-push` | Auswahlregel mit 05:30, 60-s-Grenze, Hash-Vergleich, Fehlerwege, Hinweise, Neustartregel (FR-001–013) im Adapter PicPak | Dienst `pocket-frame-push.service`, ADR 53, Konfiguration `POCKET_CONCIERGE_FRAME_PUSH*` (wird beim ersten Start in Geräte übernommen, danach ignoriert mit Hinweis) |
| pocket-server | Ingest, Anmeldung, Web-UI, Auftragsschlange | Tabelle `cards` als Quelle für Geräte, `/inbox`, `/events`, `/interaction` als eigene Logik (werden Weiterleitungen), `/internal/cards` (wird Weiterleitung für alte `pocket-card`) |

## Offene Fragen (höchstens 5), mit getroffener Annahme

Nach dem Nachtrag des Nutzers entschieden; die Annahme gilt als Standard und bleibt änderbar.

| # | Frage | Annahme (Standard) | Änderbar über |
| --- | --- | --- | --- |
| 1 | Vorgabe-Vertraulichkeit je Rolle | `rolle:concierge` = `offen`, alle anderen Quellen `vertraulich` (fail-closed); der Bilderrahmen zeigt so weiter die Tageskarte | `/karten/` → Quellen |
| 2 | Gastkonten (Spec 017) | sehen über den Kartenverteiler keine Karten; im Modus `parallel` unverändert wie heute | Gerät „Web (Gäste)“ (Art `web`, Name egal, Marke `gaeste`) auf `/karten/` anlegen; dann bekommen Gäste dessen Karten |
| 3 | Step-up von außen | nicht gebaut; von außen nur lesen und rechte-mindernd ändern, rechte-erweiternd nur im Tailnet | Phase 4 bei Bedarf |
| 4 | Geräte ohne Tailnet (R1, G1 über Mentra-Cloud) | keine öffentliche Geräte-API; spätere Adapter brauchen Tailnet bzw. eine eigene Entscheidung | neue Spec |
| 5 | `antwort` an alle oder an das fragende Gerät | wie heute an alle Geräte mit Schalter AN; Quittungen der Eingangs-Queue (Typ `eingang`) nur an das Herkunftsgerät, entschieden in [Spec 025](../025-quittung-am-geraet/spec.md) | Matrix; `PKK_ZIEL_QUELLEN` |

## Betroffene arc42-Kapitel

| Kapitel | Was sich ändert (bei der Umsetzung) |
| --- | --- |
| 3 Kontextabgrenzung | Geräte sprechen mit dem Kartenverteiler; Bilderrahmen-Dienst über Broker; später Mentra-Cloud bzw. R1 |
| 5 Bausteinsicht | neuer Container Kartenverteiler (ersetzt „Device-Gateway intern“), Komponenten Einlieferung, Registry, Matrix, Render-Pipeline, Adapter, Abgleich, UI; pocket-server ohne Kartenverteilung; `pocket-frame-push` entfällt |
| 6 Laufzeitsicht | neue Abläufe „Karte verteilen“, „Abhaken synchron“, „Gerät anmelden“; Ablauf 2 und 3 angepasst |
| 7 Verteilungssicht | Unit `pocket-karten.service`, Sockets, Frontdoor-Seite `/karten/` |
| 8 Querschnittliche Konzepte | Generische Ansicht → Kartenverteiler, Profile und Adapter, Vertraulichkeit, Geräteschlüssel, Protokoll |
| 9 Architekturentscheidungen | neue ADRs (Skizze in [plan.md](plan.md)); ADR 53 abgelöst; ADR 11 und 36 präzisiert |
| 11 Risiken | Datenbank unter Pocket-Kennung (H0), Bestandsschlüssel, Mehrfach-Upload bei Übergabe |
| 12 Meilensteine | Ausbaustufe „Kartenverteiler“ mit Phasen |
| 13 Offene Fragen | Fragen oben; frühere Fragen zu Spec 004 (Registrierung, Technikwahl) erledigt |
