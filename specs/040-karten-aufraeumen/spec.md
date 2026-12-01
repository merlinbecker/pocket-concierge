# Feature Specification: Kartenverteiler aufräumen (Matrix, Rechte von außen, Aufbewahrung)

> **Status:** umgesetzt · Stand 2026-12-01  
> Rechte von außen für den Eigentümer und 7 Tage Aufbewahrung ohne Bilder gelten; die Matrix kennt seit [Spec 041](../041-nur-heute/spec.md) nur noch `heute`.

**Feature Branch**: `040-karten-aufraeumen`

**Created**: 2026-12-01

**Status**: Umgesetzt (2026-12-01)

**Input**: Drei Entscheidungen des Nutzers vom 01.12. (über den Concierge): (1) Die Matrix auf `/karten/` kennt nur noch `heute` und `abend`; alles andere sind bei interaktiven Geräten Overlays (Spec 033) und immer an. (2) Kein Unterschied mehr zwischen Tailnet und außen: Der Eigentümer darf mit seiner GitHub-Anmeldung alles (Vorbild Spec 034). (3) Keine Bilder mehr dauerhaft speichern; Fassungen und Zustellungen nach 7 Tagen löschen.

## Überblick

Der Kartenverteiler (Spec 023) ist mit acht Kartentypen × Geräten gestartet. Seit Spec 033 („Eine Ansicht“) zeigen Web, Playdate und R1 eine Übersichtskarte (Tageskarte bzw. Abendkarte) und alles andere als Fenster darüber. Ob eine Antwort, Frage, Quittung oder Erinnerung auf einem interaktiven Gerät erscheint, ist damit keine Einstellung mehr, sondern folgt aus der Art des Geräts. Gleichzeitig galt auf `/karten/` noch ADR 61: Von außen nur ansehen und Rechte mindern. Beim Broker ist diese Trennung mit Spec 034 gefallen, hier folgt sie. Und der Verteiler bewahrt heute jedes gerenderte PNG des Bilderrahmens 30 Tage auf, obwohl es sich jederzeit aus der Fassung neu rendern lässt.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Matrix-Typen: nur `heute` und `abend`. `antwort`, `frage`, `eingang`, `erinnerung` sind bei interaktiven Geräten (Web, Playdate, R1) immer an und bei nicht-interaktiven (PicPak) immer aus. `quota` und `test` fliegen aus der Matrix; der Knopf „Testkarte“ bleibt.
- Bestand einmalig per Meta-Schlüssel (wie `picpak_nur_heute`): interaktive Geräte bekommen `heute`, `abend` und die Overlays an, PicPak bleibt bei `heute` und `abend`.
- Eigentümer mit GitHub-Anmeldung darf auf `/karten/` alles: anlegen, koppeln, einschalten, Freigabe erhöhen, entsperren, Testkarte. Geräteschlüssel-Endpunkte (`/r1/`, Geräte-API, Kopplung von außen) bleiben hinter ihren Schaltern.
- Keine PNGs dauerhaft (Tabelle `bilder`); Bilder bei Bedarf rendern, höchstens das zuletzt gelieferte je Gerät im Cache. Fassungen und Zustellungen nach 7 Tagen löschen, außer der neuesten Fassung einer noch aktuellen Karte und allem, was noch an Geräten hängt. Die Hash-Kette des Protokolls bleibt intakt. Kein Archiv der Tageskarten (das führt der Concierge).

### Annahmen dieser Spec

- **Alles außer `heute` und `abend` ist Overlay**, auch `quota`, `test` und Typen, die eine Rolle neu einführt. Begründung: So arbeiten die Geräte seit Spec 033 (alles, was nicht Übersicht ist, wird Fenster), und eine Rolle konnte schon bisher über `antwort` jede Karte auf alle interaktiven Geräte bringen; die Sperre „neuer Typ zunächst aus“ (Spec 023) schützte also wenig, hätte aber neue Typen ohne Schalter in der Matrix stumm verschluckt. `quota` ist die Antwort auf die Frage nach dem Verbrauch, `test` kommt nur vom Knopf. Vertraulichkeit, Sperre und Zielgerät (Spec 025) gelten für Overlays unverändert. In der Übersicht stehen Overlays eingeklappt und nur zur Anzeige.
- **Neue Geräte** bekommen `heute` und `abend` an (bisher: alles aus ohne Vorlage). Eine Vorlage überträgt nur noch diese beiden Schalter. Begründung: Ohne Tageskarte zeigt ein Gerät nichts; die Matrix ist jetzt nur noch für Ausnahmen da.
- **`is_on`** entscheidet für Overlays allein nach `geraete.interaktiv`; Zeilen in der Tabelle `matrix` zählen dort nicht mehr. Die Migration schreibt sie trotzdem (an), damit ein Rückweg auf den alten Stand dasselbe Verhalten hat. `set_matrix` lehnt andere Typen als `heute` und `abend` mit 400 `typ_fest` ab. Grund für zurückgehaltene Overlays am PicPak bleibt `typ-aus`; den Grund `neuer-typ` gibt es nicht mehr.
- **Mit H1** (`POCKET_CONCIERGE_HARDENING=1`, Standard aus) bleibt es von außen bei „ansehen und Rechte mindern“ (403 `tailnet_only`), wie beim Broker (Spec 034, ADR 48): pocket-server stellt die GitHub-Sitzung unter der Kennung der Rollen aus und ist dann ein fälschbarer einziger Faktor. Der Kartenverteiler liest den Schalter aus `pocket-concierge.env`, das seine Unit ohnehin lädt.
- **Akteur von außen** bleibt `github:eigentuemer` (der Verteiler hat keine Kontenliste wie der Broker; durch `owner-only` kommt nur der Eigentümer).
- **Andere Dienste**: Die Eingangs-Queue (`/eingang/`) erlaubt von außen schon heute alles (`PQE_UI_PUBLIC_WRITE=1` als Standard, nur als bewusster Ausschalter); die Web-UI (`/concierge/`) unterscheidet für den Eigentümer nicht nach Zone; die Frontdoor prüft nur die Seitenzone. Dort ändert sich nichts außer Kommentaren. Notzugang (nur lokal bzw. Tailnet) und Seiten mit Zone `tailnet-only` sind bewusste Ausnahmen der Seitenzonen, keine Rechte des Eigentümers in `/karten/`, und bleiben.
- **`zustellungen.bild`** enthält nur den SHA-256 des gelieferten Bildes, kein Bild. Die Spalte bleibt als Nachweis, welches Bild ausging; die Tabelle `bilder` entfällt (einmal `DROP TABLE` und `VACUUM`). Der Cache des zuletzt gelieferten Bildes je Gerät liegt nur im Speicher des Dienstes; nach einem Neustart rendert die Vorschau aus der Fassung (ohne Stempel „Stand HH:MM“).
- **„Hängt noch an einem Gerät“** heißt: für jedes Gerät die neueste zugestellte Fassung je Typ `heute` und `abend` (darauf fällt die Übersicht zurück, wenn nichts Neueres kommt) und die Fassung, die ein Bilderrahmen gerade zeigt (`upload_zustand`, auch der Abruf aus Spec 039). Overlays, die älter als 7 Tage sind, verschwinden; ein Gerät, das sie noch offen hat, behält sie bis zum Schließen, Abhaken geht dann nicht mehr (404).
- **Zeitpunkt**: beim Start des Dienstes und danach alle 6 Stunden, wie bisher. Begründung: Der Verteiler läuft durchgehend, das Löschen ist billig und idempotent, ein eigener Nachttermin brächte nur eine zweite Uhr; nach `pocket-update` wirkt die neue Regel sofort. Auf 6 Stunden genau kommt es bei 7 Tagen nicht an.
- **Andere Fristen** bleiben: Interaktionen 30 Tage, Protokoll 90 Tage (Anker-Hash, Spec 023), Kopplungen und Anforderungen 1 Tag. Jeder Lauf, der etwas löscht, schreibt die Anzahl ins Protokoll (`aufgeraeumt`); die Kette prüft weiter `unverändert`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Matrix nur für die Tageskarten (Priority: P1)

Der Nutzer öffnet `/karten/` und sieht je Gerät nur die Schalter `heute` und `abend`; darunter eingeklappt, welche Overlays welche Geräte bekommen.

**Acceptance Scenarios**:

1. **Given** ein Playdate und ein PicPak, **When** eine Karte vom Typ `antwort` kommt, **Then** bekommt der Playdate sie, der PicPak nicht (`typ-aus`), ohne dass in der Matrix etwas eingestellt ist.
2. **Given** ein Bestand mit `antwort` aus und `heute` aus an einem Web-Gerät, **When** der Dienst nach dem Update startet, **Then** sind dort `heute`, `abend` und die Overlays an; ein PicPak hat danach nur `heute` und `abend`. Ein zweiter Start ändert nichts.
3. **Given** `/karten/`, **When** jemand `quota` per API einschalten will, **Then** 400 `typ_fest`.
4. **Given** ein PicPak, **When** der Nutzer „Testkarte“ drückt, **Then** wird sie wie bisher zugestellt.

### User Story 2 – Von außen alles (Priority: P1)

1. **Given** GitHub-Sitzung des Eigentümers von außen (Zone `public`), **When** er ein Gerät koppelt, `heute` einschaltet, die Freigabe auf `vertraulich` erhöht oder entsperrt, **Then** gilt es sofort; im Protokoll steht `github:eigentuemer`.
2. **Given** H1 ist an, **When** er von außen etwas Rechte-Erweiterndes tut, **Then** 403 `tailnet_only`; mindern geht weiter, die Seite sagt „nur ansehen und mindern“.
3. **Given** eine Anfrage ohne CSRF-Token oder mit fremder Herkunft, **Then** 403 wie bisher.

### User Story 3 – Aufbewahrung (Priority: P1)

1. **Given** Fassungen und Zustellungen älter als 7 Tage, **When** aufgeräumt wird, **Then** sind sie weg, außer der Tageskarte, die ein Gerät gerade zeigt, und dem Bild, das ein Rahmen gerade zeigt.
2. **Given** ein PicPak hat ein Bild bekommen, **Then** steht kein PNG in der Datenbank; die Vorschau auf `/karten/` zeigt das zuletzt gelieferte Bild aus dem Cache bzw. rendert die Fassung.
3. **Given** ein Lauf hat gelöscht, **Then** prüft die Kette des Protokolls `unverändert`, und ein Eintrag `aufgeraeumt` nennt die Zahlen.

### Edge Cases

- Datenbank mit alter Tabelle `bilder`: einmal gelöscht (Meta `bilder_entfernt`), danach `VACUUM`.
- Gerät, dessen letzte Tageskarte älter als 7 Tage ist (Concierge lange still): Diese Fassung und ihre Zustellung bleiben.
- Abhaken auf einer gelöschten Fassung: 404 `karte` wie bei einer fremden.
- Typ, den eine Rolle neu einführt: Overlay, also auf interaktiven Geräten sofort sichtbar (siehe Annahmen).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Die Matrix MUSS nur `heute` und `abend` schalten; `set_matrix` MUSS andere Typen mit 400 `typ_fest` ablehnen.
- **FR-002**: `is_on` MUSS für alle anderen Typen „an“ bei interaktiven und „aus“ bei nicht-interaktiven Geräten ergeben, unabhängig von der Tabelle `matrix`.
- **FR-003**: Eine einmalige Migration (Meta `matrix_nur_tageskarten`) MUSS interaktiven Geräten `heute`, `abend` und die Overlays einschalten und bei PicPak nur `heute` und `abend` lassen; sie MUSS ins Protokoll.
- **FR-004**: Neue Geräte MÜSSEN `heute` und `abend` an haben; eine Vorlage überträgt nur diese beiden.
- **FR-005**: Die Übersicht MUSS die Matrix-Typen und die Overlays getrennt liefern; die Seite zeigt Overlays eingeklappt ohne Schalter.
- **FR-010**: Der Web-Socket MUSS in der Zone `public` alle Änderungen wie im Tailnet erlauben (CSRF und Herkunft bleiben), außer mit H1 (403 `tailnet_only` für Rechte-Erweiterndes).
- **FR-011**: Die Seite DARF von außen keine Knöpfe mehr sperren, außer mit H1.
- **FR-020**: Der Verteiler DARF keine PNGs in der Datenbank speichern; die Tabelle `bilder` MUSS einmalig entfernt werden.
- **FR-021**: Das zuletzt gelieferte Bild je Gerät DARF nur im Speicher liegen; `/karten/api/bild/<sha>` liefert es, sonst 404 (die Seite fällt auf die Vorschau zurück).
- **FR-022**: Aufräumen MUSS Fassungen und Zustellungen älter als 7 Tage löschen, außer den in den Annahmen genannten, und Karten ohne Fassung; es läuft beim Start und alle 6 Stunden.
- **FR-023**: Die Hash-Kette des Protokolls DARF dabei NICHT brechen.

## Success Criteria *(mandatory)*

- **SC-001**: `/karten/` zeigt zwei Zeilen Matrix; Overlays erscheinen auf Web, Playdate und R1 ohne Einstellung.
- **SC-002**: Von außen ist ein Gerät in einem Durchgang gekoppelt und eingeschaltet.
- **SC-003**: Die Datenbank wächst nicht mehr mit Bildern; nach 7 Tagen bleibt je Gerät nur, was es zeigt.

## Risiken (wie in Spec 034)

- **GitHub-Anmeldung kompromittiert** (Sitzungs-Cookie gestohlen, bis 7 Tage gültig, oder GitHub-Konto mit Passwort und zweitem Faktor übernommen): Der Angreifer kann von außen auf `/karten/` ein eigenes Gerät koppeln oder einen Web-Browser als Gerät anlegen, die Freigabe auf `vertraulich` stellen und alle Karten mitlesen, auch vertrauliche; er kann Quellen auf `offen` stellen und Geräte entsperren. Bisher brauchte das zusätzlich die Tailscale-Identität. Er sieht keine Geheimnisse des Brokers aus den Karten, aber deren Inhalt (Termine, Antworten des Concierge). Alles steht im verketteten Protokoll; ein Gerät lässt sich sperren oder entfernen, Sitzungen lassen sich widerrufen (`PDC_WEB_SESSIONS_NOT_BEFORE`).
- **Was für H1 spricht**: Mit H1 bleibt es von außen beim Ansehen und Mindern; die GitHub-Sitzung, die pocket-server unter der Kennung der Rollen ausstellt, kann dann nicht allein Rechte erweitern (ADR 48). Wer vertrauliche Karten auch bei verlorener Sitzung schützen will, schaltet H1 ein und koppelt nur im Tailnet.
- **Was für 2FA spricht**: Ohne H1 ist die GitHub-Anmeldung der einzige Faktor von außen. Der Login verlangt 2FA (`PDC_GITHUB_REQUIRE_2FA`, Standard an); ein Hardware-Schlüssel (Passkey/FIDO2) statt TOTP schützt auch gegen Phishing, Wiederherstellungscodes gegen den Verlust des Kontos. Auf fremden Geräten abmelden.

## Betroffene arc42-Kapitel

5 (Baustein Kartenverteiler), 6 (Laufzeit: Zustellung, Aufräumen), 8 (Zugang und Rechte, Aufbewahrung), 9 (ADR 74, 75, 76; ADR 61 abgelöst), 11 (Risiken), 13 (offene Fragen).
