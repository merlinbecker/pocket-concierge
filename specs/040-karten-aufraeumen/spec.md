# Feature Specification: Kartenverteiler aufräumen (Matrix, Rechte von außen, Aufbewahrung)

> **Status:** umgesetzt · Stand 2026-12-02  
> Rechte von außen für den Eigentümer gelten; die Aufbewahrung ist seit dem [Nachtrag 02.12.](#nachtrag-0212-aufbewahrung-minimal-ersetzt-die-7-tage) minimal (nur aktuelle Fassungen, ADR 79 ersetzt ADR 76); die Matrix kennt seit [Spec 041](../041-nur-heute/spec.md) nur noch `heute`.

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
- **FR-022** (ersetzt durch FR-024/FR-025, Nachtrag 02.12.): Aufräumen MUSS Fassungen und Zustellungen älter als 7 Tage löschen, außer den in den Annahmen genannten, und Karten ohne Fassung; es läuft beim Start und alle 6 Stunden.
- **FR-023**: Die Hash-Kette des Protokolls DARF dabei NICHT brechen.

## Success Criteria *(mandatory)*

- **SC-001**: `/karten/` zeigt zwei Zeilen Matrix; Overlays erscheinen auf Web, Playdate und R1 ohne Einstellung.
- **SC-002**: Von außen ist ein Gerät in einem Durchgang gekoppelt und eingeschaltet.
- **SC-003**: Die Datenbank wächst nicht mehr mit Bildern; ~~nach 7 Tagen bleibt je Gerät nur, was es zeigt~~ (ersetzt durch SC-004).

## Risiken (wie in Spec 034)

- **GitHub-Anmeldung kompromittiert** (Sitzungs-Cookie gestohlen, bis 7 Tage gültig, oder GitHub-Konto mit Passwort und zweitem Faktor übernommen): Der Angreifer kann von außen auf `/karten/` ein eigenes Gerät koppeln oder einen Web-Browser als Gerät anlegen, die Freigabe auf `vertraulich` stellen und alle Karten mitlesen, auch vertrauliche; er kann Quellen auf `offen` stellen und Geräte entsperren. Bisher brauchte das zusätzlich die Tailscale-Identität. Er sieht keine Geheimnisse des Brokers aus den Karten, aber deren Inhalt (Termine, Antworten des Concierge). Alles steht im verketteten Protokoll; ein Gerät lässt sich sperren oder entfernen, Sitzungen lassen sich widerrufen (`PDC_WEB_SESSIONS_NOT_BEFORE`).
- **Was für H1 spricht**: Mit H1 bleibt es von außen beim Ansehen und Mindern; die GitHub-Sitzung, die pocket-server unter der Kennung der Rollen ausstellt, kann dann nicht allein Rechte erweitern (ADR 48). Wer vertrauliche Karten auch bei verlorener Sitzung schützen will, schaltet H1 ein und koppelt nur im Tailnet.
- **Was für 2FA spricht**: Ohne H1 ist die GitHub-Anmeldung der einzige Faktor von außen. Der Login verlangt 2FA (`PDC_GITHUB_REQUIRE_2FA`, Standard an); ein Hardware-Schlüssel (Passkey/FIDO2) statt TOTP schützt auch gegen Phishing, Wiederherstellungscodes gegen den Verlust des Kontos. Auf fremden Geräten abmelden.

## Nachtrag 02.12.: Aufbewahrung minimal (ersetzt die 7 Tage)

**Entscheidung des Nutzers (02.12.):** Der Kartenverteiler soll nichts horten. Archiv ist allein das Tagebuch des Concierge (Markdown, außerhalb des Verteilers); der Verteiler hält nur, was Geräte gerade brauchen. Anlass: Die Quota-Karte hatte 71 Fassungen, obwohl jedes Gerät nur die letzte zeigt.

### Regeln

1. **Je Karte nur die aktuelle Fassung.** Ältere Fassungen fallen weg, außer ein Bilderrahmen zeigt sie gerade (`upload_zustand`: `shown_seq` bzw. `seq` des Abrufs aus Spec 039). Die Nachlieferung (`_backfill`, `Verteiler.check`) braucht ohnehin nur die aktuelle Fassung.
2. **Tageskarte `heute`: nur die letzte.** Es bleiben (a) die Tageskarte mit der neuesten Fassung (Nachlieferung), (b) die neueste `heute-T` des Concierge (Vorlage für das Vorrollen aus dem Nachtrag zu Spec 039, `frische.roll_forward`; eine vorgerollte Karte ist selbst eine Karte des Concierge und damit die nächste Vorlage) und (c) die Karte des laufenden Rahmentags. Meist ist das eine einzige Karte; liefert der Concierge abends schon die Karte für morgen, bleiben heute und morgen. Tageskarten anderer Tage fallen weg; stillgelegte Abendkarten (Spec 041) ganz.
3. **Overlays** (alle anderen Typen, siehe `typen.py`: `antwort`, `frage`, `eingang`, `erinnerung`, `quota`, `test` und neue Typen einer Rolle; Quittungen kommen als `eingang`): weg, sobald die aktuelle Fassung zugestellt **und** beantwortet ist (eine Auswahl `choose` auf genau dieser Fassung, an die Quelle weitergegeben), spätestens **24 h** nach der letzten Fassung. Schließen (B) bleibt am Gerät und kommt beim Server nicht an (Spec 033); ein Fenster ohne Antwort endet deshalb mit der Frist. Wird eine Karte nach der Antwort ersetzt (Quittung → Triage, Status → Antwort), ist die neue Fassung wieder offen.
4. **Zustellungen**: je Gerät und Karte nur die letzte; Zustellungen zu gelöschten Fassungen fallen weg. Mehr braucht weder die Nachlieferung („neueste zugestellte Fassung je Gerät und Typ“) noch der Abruf (`inbox` ab Cursor).
5. **Häufige Updates wachsen nicht**: Regel 1 greift schon beim Anlegen, die Quota-Karte hat also immer eine Fassung und je Gerät eine Zustellung.

### Wann aufgeräumt wird (Wahl dieser Spec)

- **Sofort beim Anlegen einer neuen Fassung** (`aufbewahrung.prune_card` am Ende von `Verteiler._distribute`, in derselben Transaktion, nach dem Verteilen): ältere, ungeschützte Fassungen der Karte und überzählige Zustellungen. Begründung: Nur so wächst eine oft erneuerte Karte nie an, und die Regel ist lokal (eine Karte, wenige Zeilen).
- **Periodisch alle 15 Minuten** und beim Start (`serve.CLEANUP_EVERY`, bisher 6 Stunden): holt nach, was beim Anlegen geschützt war (der Rahmen zeigt inzwischen die neue Fassung), entfernt Tageskarten anderer Tage, fertige und abgelaufene Overlays, verwaiste Zustellungen, Interaktionen und Zuordnungen. 15 Minuten, weil die 24-h-Frist und „beantwortet“ sonst bis zu Stunden nachhängen; der Lauf ist billig und idempotent.

### Annahmen

- **Antwort auf eine ältere Fassung** (ein Gerät zeigt noch die vorige, weil es seit der neuen nicht abgerufen hat): Für diesen Fall merkt sich der Verteiler in `abgeloest (seq, karte, ts)` nur die Zuordnung gelöschte Fassung → Karte, ohne Inhalt, solange die Karte besteht und höchstens 48 h. Abhaken (`check`/`uncheck`) wirkt wie bisher auf die aktuelle Fassung (`mark_item` las schon immer `aktuell`) und antwortet mit `veraltet: true`. Eine **Auswahl** (`choose`) auf einer ersetzten Fassung beantwortet eine Frage, die so nicht mehr steht: **409 `veraltet`**, nichts wird weitergegeben; ebenso, wenn die Karte ganz weg ist. Eine Fassung, die das Gerät nie bekommen hat, bleibt **404 `karte`**. Die Clients zeigen 4xx ohne Wiederholung („nicht gesendet“) und holen ohnehin die neue Fassung.
- **„Gerade dran“** entfällt 2 h nach der letzten echten Lieferung (Spec 039). Weil die gelieferte Fassung nach der ersten Auffrischung gelöscht ist, steht deren Zeit jetzt in `karten.geliefert`.
- **Interaktionen** gehen mit ihrer Karte, spätestens nach 48 h (bisher 30 Tage); Kopplungen und Anforderungen weiter nach einem Tag; das **Protokoll** weiter 90 Tage mit Anker-Hash (`prune_audit` unverändert). Die Bestandsübernahme (FR-013 aus Spec 023) liest nur noch Karten der letzten 48 h.
- **Verlauf und Vorschau auf `/karten/`** zeigen damit je Gerät nur noch, was es gerade hat. Wer frühere Tage sehen will, liest das Tagebuch des Concierge.

### Akzeptanz

1. **Given** zwei Fassungen der Tageskarte, **When** die zweite kommt, **Then** ist die erste sofort weg, außer der Rahmen zeigt sie; dann geht sie im nächsten Lauf, sobald er die neue zeigt.
2. **Given** Tageskarten mehrerer Tage, **When** aufgeräumt wird, **Then** bleibt nur die letzte; am nächsten Tag rollt der Verteiler sie vor und am übernächsten die vorgerollte.
3. **Given** eine Frage, zugestellt und beantwortet, **When** aufgeräumt wird, **Then** ist sie samt Interaktion weg; eine unbeantwortete bleibt 24 h.
4. **Given** 71 Updates der Quota-Karte, **Then** eine Fassung, je Gerät eine Zustellung.
5. **Given** ein Gerät hakt auf einer gelöschten Fassung ab, **Then** wirkt es auf die aktuelle (`veraltet: true`); eine Auswahl dort ergibt 409 `veraltet`; kein Absturz.

### Anforderungen (ersetzen FR-022, SC-003)

- **FR-024**: Beim Anlegen einer Fassung MUSS der Verteiler ältere Fassungen der Karte löschen, außer sie sind geschützt (Rahmen zeigt sie), und je Gerät nur die letzte Zustellung der Karte behalten.
- **FR-025**: Der periodische Lauf (Start, alle 15 Minuten) MUSS Regeln 1–4 vollständig durchsetzen und Karten ohne Fassung löschen.
- **FR-026**: Antworten auf gelöschte Fassungen DÜRFEN NICHT abstürzen: Abhaken wirkt auf die aktuelle Fassung, Auswahl ergibt 409 `veraltet`, nie zugestellt 404.
- **FR-027**: Die Hash-Kette des Protokolls DARF NICHT brechen (unverändert, FR-023).
- **SC-004**: Die Zahl der Fassungen ist durch die Zahl der Karten (plus höchstens eine gezeigte je Rahmen) beschränkt, unabhängig davon, wie oft eine Karte erneuert wird.

## Betroffene arc42-Kapitel

5 (Baustein Kartenverteiler), 6 (Laufzeit: Zustellung, Aufräumen), 8 (Zugang und Rechte, Aufbewahrung), 9 (ADR 74, 75, 76; ADR 61 abgelöst; Nachtrag 02.12.: ADR 79 ersetzt ADR 76), 11 (Risiken), 13 (offene Fragen).
