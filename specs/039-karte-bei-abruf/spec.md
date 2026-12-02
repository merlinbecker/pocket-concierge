# Feature Specification: Karte bei Abruf prüfen

> **Status:** teilweise umgesetzt · Stand 2026-12-02  
> Teil A (Prüfung bei jeder Gerätemeldung statt Timer, Bild-Abruf des Rahmens) ist gebaut; Teil B im Repo des Feeders ist offen. Statt `abend-T` gilt der Abschluss von `heute-T` ([Spec 041](../041-nur-heute/spec.md)). [Nachtrag 02.12.](#nachtrag-2026-12-02-karte-immer-ausliefern): Rollover der Tageskarte bei jedem Abruf, Sperre gegen Live-Daten in Tests (gebaut).

**Feature Branch**: `039-karte-bei-abruf`

**Created**: 2026-12-01

**Status**: Spec, Plan und Tasks; Umsetzung offen

**Input**: Entscheidung des Nutzers (01.12.): „Der Concierge wird nie proaktiv oder zeitgesteuert tätig. Auslöser ist immer, dass sich ein Gerät meldet.“ (a) Beim Abruf von Web, Playdate und R1 prüft der Server die Tageskarte (Datum, Phase, vergangene Termine), rendert Deterministisches neu und legt dem Concierge nur bei fehlendem Inhalt einen entprellten Auftrag hin. (b) Der Bilderrahmen holt sein Bild künftig selbst ab (Pull über den PikPakFeeder) statt per Upload zu festen Zeiten.

## Überblick

Heute veraltet die Tageskarte zwischen zwei Lieferungen des Concierge: Die Phase bleibt „morgen“, vorbei ist ein Termin erst, wenn der Concierge eine neue Karte schickt, und der Bilderrahmen bekommt sein Bild nach einem festen Zeitplan (`pocket-frame-push`, Spec 020/027/030/036). Ab jetzt prüft der Kartenverteiler die Tageskarte, **wenn sich ein Gerät meldet**, und liefert sofort den besten vorhandenen Stand. Was er selbst kann (Phase, vergangene Termine), rechnet er aus; was nur der Concierge kann (neue Tageskarte, Abendkarte, Nachschub an Terminen), fordert er höchstens einmal je Anlass an.

Der Bilderrahmen meldet sich beim PikPakFeeder. Der Feeder ruft dabei synchron einen neuen Endpunkt bei uns ab und gibt dem Rahmen das Ergebnis oder sein zuletzt geholtes Bild. Damit sieht der Rahmen immer den Stand seiner eigenen Weckzeit, und `pocket-frame-push` wird überflüssig. Bis der Pull läuft, bleibt der Upload unverändert.

Baut auf Spec 023 (Kartenverteiler, `activate`, Anforderungen), 027/030 (Ansicht, Abschluss), 032 (`day.now`), 036 (Stempel „Stand HH:MM“), 028 B und 037 (Geräte von außen) auf. Betroffene arc42-Kapitel: 5, 6, 7, 8, 9 (ADR 73), 11, 13. Nachbar-Repo: PikPakFeeder (eigene Spec dort, gebaut gegen [contracts/picpak-pull.md](contracts/picpak-pull.md)).

## User Scenarios & Testing

### US1 – Tageskarte passt beim Hinsehen (P1)

Der Nutzer öffnet um 14:10 die Web-UI (oder der Playdate holt `/inbox`, der R1 verbindet `/events`). Die Tageskarte zeigt „Mittag“ statt „Morgen“, der Termin von 09:30 ist verschwunden, der nächste Termin steht oben.

**Akzeptanz**: (1) Karte mit `phase_auto` von 08:00, Abruf 14:10 → neue abgeleitete Fassung mit Phase `mittag`, Gerät bekommt sie im selben Abruf. (2) Termine `09:30` und `15:00`, Abruf 14:10 → nur `15:00` bleibt. (3) Nichts geändert → keine neue Fassung, kein Auftrag.

### US2 – Fehlender Inhalt wird einmal angefordert (P1)

Um 06:10 meldet sich ein Gerät, eine Karte `heute-T` gibt es noch nicht. Der Concierge bekommt genau einen Auftrag; das Gerät zeigt bis dahin die letzte Karte. Weitere Abrufe am selben Morgen lösen nichts aus. Abends (ab Abschluss 19:00) gilt dasselbe für `abend-T`. Sind alle Termine der Karte vorbei, aber `more > 0`, gibt es höchstens stündlich einen Auftrag „Termine nachfüllen“.

**Akzeptanz**: 20 Abrufe zwischen 06:10 und 07:00 ohne Karte → 1 Auftrag `heute-T`. Abruf 19:05 ohne `abend-T` → 1 Auftrag `abend-T`. Nachfüllen: höchstens 1 je Stunde und Tag.

### US3 – Bilderrahmen holt sein Bild beim Aufwachen (P1)

Der Rahmen wacht nach dem Wochenplan im Feeder auf (vom Nutzer eingestellt, z. B. 05:35–20:00 stündlich). Der Feeder fragt bei uns mit `If-None-Match` und der nächsten Weckzeit nach, bekommt binnen 4 s ein PNG oder 304 und gibt dem Rahmen das Bild. Um 19:35 (nächste Weckzeit morgen früh) zeigt der Rahmen die Abendkarte.

**Akzeptanz**: Siehe Vertrag; Ausfall unseres Servers → Rahmen zeigt das zuletzt geholte Bild, Antwortzeit des Feeders höchstens Timeout + üblich.

### US4 – Umstellen ohne Ausfall (P2)

Der Nutzer stellt einen Abruf-Schlüssel für das PicPak-Gerät auf `/karten/` aus, trägt URL und Schlüssel im Feeder ein und prüft dort „Quelle testen“. Erst danach setzt er `POCKET_CONCIERGE_KARTEN_PICPAK=pull`; Upload-Dienst und Upload im Adapter enden. Zurück geht es mit dem alten Wert.

## Requirements

### Prüfung beim Abruf (a)

- **FR-001**: Auslöser der Prüfung sind nur Gerätemeldungen im Kartenverteiler: `GET /v1/geraet/inbox` (jeder Aufruf), `GET /v1/geraet/events` (beim Verbinden und, solange der Strom offen ist, höchstens alle 5 min bei der Lebenszeichen-Runde) und der Bild-Abruf aus FR-020. Kein Timer, kein Hintergrundlauf. Die heutige `activate()` (nur beim Wechsel offline → online) geht in dieser Prüfung auf.
- **FR-002**: Je Prüfung bestimmt der Verteiler den Rahmentag `T = frame_day(now)` (Wechsel 05:30) und die neueste Karte `heute-T`. Ist ihr `day.date` nicht `T`, gilt sie als fehlend (FR-005).
- **FR-003**: Deterministische Auffrischung (ohne Modell) der Karte `heute-T`: (1) Phase per `cards.phase_at(card, now)` nur bei `day.phase_auto`; (2) vergangene Termine nach FR-004 entfernen, die übrigen rücken nach (der erste bleibt „der nächste“); (3) `day.now` entfällt, wenn die letzte inhaltliche Fassung älter als 2 h ist. Ergibt das einen anderen Körper, legt der Verteiler eine **abgeleitete Fassung** an (`fassungen.abgeleitet = 1`, wie beim Abhaken) und verteilt sie nach Matrix; sonst nichts. Höchstens eine abgeleitete Fassung je Karte und Minute.
- **FR-004**: Ein Termin ist vergangen, wenn seine `time` die Form `HH:MM` oder `HH:MM-HH:MM` (auch `–`) hat, die Karte für `T` gilt und (Ende vorhanden) Ende ≤ jetzt bzw. (ohne Ende) Beginn + 60 min ≤ jetzt (`PKK_TERMIN_DAUER_MIN`). Zeiten vor 05:30 gehören zum Folgetag (nach Mitternacht). Jede andere Form (`Fr 18:00`, `ganztags`, leer) ist nie vergangen. DSL 1.8 dokumentiert das (abwärtskompatibel, nur Auslegung, kein neues Feld).
- **FR-005**: Aufträge an den Concierge (über den bestehenden Weg `_inbox` → `pocket-inbox`, Quelle wie heute aus der letzten Karte des Typs) nur für diese Anlässe und nur, wenn der Typ für das meldende Gerät an ist:

  | Anlass | Bedingung | Schlüssel in `anforderungen` | höchstens |
  | --- | --- | --- | --- |
  | Morgen | keine gültige `heute-T` | `heute-T` | 1 je Tag |
  | Abend | ab Abschlusszeit (Standard 19:00) keine `abend-T` | `abend-T` | 1 je Tag |
  | Nachfüllen | `heute-T` hat nach FR-004 keine Termine mehr, aber `more > 0` | `heute-T#nachfuellen` | 1 je Stunde |

  Die Regeln stehen in `PKK_AUFFRISCHEN` (bisher `heute=heute-{T}`), erweitert um Startzeiten: Standard `heute=heute-{T},abend=abend-{T}@19:00`. Die bisherige Wiederholung nach `REQUEST_PAUSE` (30 min) entfällt für Morgen und Abend.
- **FR-006**: Das Gerät bekommt im selben Abruf sofort den besten Stand: eine neue abgeleitete Fassung, sonst die bisherige Karte. Die Prüfung wartet nie auf den Concierge; `/inbox` wartet höchstens wie heute bis zur Frist (`pending_request`, nur Playdate-Pfad, unverändert).
- **FR-007**: Der bisherige Weg ohne Kartenverteiler (gemeinsames Token, `PDC_KARTEN_MODE=parallel` ohne Geräteschlüssel) bleibt unverändert und ohne Prüfung.

### Bilderrahmen per Abruf (b)

- **FR-020**: Neuer Endpunkt `GET /geraet/v1/picpak/bild` in pocket-server, weitergereicht an den Kartenverteiler (`GET /v1/geraet/picpak/bild`, Rollen-Socket). Vertrag: [contracts/picpak-pull.md](contracts/picpak-pull.md).
- **FR-021**: Nachweis ist ein Geräteschlüssel `pkd_…` eines Geräts der Art `picpak` (`Authorization: Bearer`). PicPak-Geräte haben bisher keinen Schlüssel; `/karten/` bekommt „Abruf-Schlüssel ausstellen“ (einmal angezeigt, als Hash gespeichert, neu ausstellen ersetzt, Sperren wirkt sofort). Schlüssel anderer Arten → 401.
- **FR-022**: Auswahl, Ansicht und Bild wie im PicPak-Adapter (`choose`, `view`, `image`, `stamped`): Ansicht aus der Uhrzeit des Abrufs nach dem Zeitplan des Geräts; zusätzlich **Abschluss**, wenn die übermittelte nächste Weckzeit (`X-Next-Poll-Eta`) nach dem Beginn des nächsten Rahmentags liegt und jetzt Phase „abend“ ist, oder wenn jetzt ≥ Abschlusszeit. Vorher läuft die Prüfung aus FR-001 bis FR-005.
- **FR-023**: ETag = SHA-256 des Bildes **ohne** Stempel (Regel aus Spec 036). Passt `If-None-Match` → 304. Sonst 200 mit PNG mit Stempel „Stand HH:MM“ (Uhrzeit des Renderns). Der Verteiler merkt sich je Gerät ETag, Ansicht und Zeit (`upload_zustand`, Ergebnis `abgeholt`) für `/karten/` und `pocket-status`.
- **FR-024**: `X-Next-Poll-Eta` setzt die Präsenz wie bisher die Antwort der Push-API (`touch(dev, wake)`, `parse_eta`).
- **FR-025**: Erreichbar nur über den öffentlichen Eingang mit beiden Schaltern `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` und `PDC_PUBLIC_DEVICES=1` (ADR 66) und nur mit laufendem Kartenverteiler (sonst 503); im Tailnet ebenso (Geräte-Zone). Frontdoor: eigene exakte Location, nur `GET`, kein Körper, Bremse `pdc_picpak` 6/min je IP (Burst 3).
- **FR-026**: Schalter `POCKET_CONCIERGE_KARTEN_PICPAK=schatten|upload|pull` (Standard `schatten`, unverändert). Mit `pull` lädt weder der Adapter noch `pocket-frame-push` hoch (Dienst aus wie bei `upload`); der Endpunkt antwortet in allen drei Modi, sobald ein Abruf-Schlüssel existiert (Probe vor dem Umstellen). Umstellen nur durch den Nutzer, nie durch `pocket-update`.
- **FR-027**: Im Feeder (eigene Spec, nur dort gebaut): je Rahmen eine optionale „externe Quelle“ (URL, Schlüssel), Abruf beim Rahmenkontakt nach dem Vertrag, Ergebnis in den bestehenden Live-Bildplatz (Spec 008), Rückfall auf das zuletzt geholte Bild. Die Push-API bleibt unverändert.

## Annahmen (begründet)

1. **Gerätemeldung = Auslöser, auch bei offenem SSE-Strom.** Ein offener Strom ist eine andauernde Meldung; ohne Prüfung im Strom bliebe die Web-UI stundenlang auf „Morgen“. Höchstens alle 5 min, an die vorhandene Lebenszeichen-Runde (15 s) gehängt; der Concierge wird dadurch nicht öfter geweckt, weil FR-005 entprellt.
2. **Termine tragen keine maschinenlesbare Uhrzeit**, nur `time` als Freitext (8 Zeichen). „Vergangen“ ist deshalb nur für `HH:MM` und `HH:MM-HH:MM` erkennbar; ohne Ende gilt eine Dauer von 60 min, damit ein laufender Termin nicht verschwindet. Kein neues Feld: Der Concierge schreibt die Form schon heute meist so; die Anleitung in der DSL wird präzisiert. Ein Feld `end` wäre möglich, brächte aber nichts, was `HH:MM-HH:MM` nicht schon kann.
3. **Abgeleitete Fassung statt Rendern je Gerät.** Die Auffrischung ist geräteunabhängig, Abhaken nutzt denselben Mechanismus, Verlauf und Vorschau auf `/karten/` zeigen sie. Der Concierge überschreibt sie mit jeder echten Lieferung.
4. **Veraltet heißt nur „keine Termine mehr, aber `more > 0`“.** Ein Alterskriterium („älter als 3 h“) würde den Concierge bei stündlichem Rahmen 14-mal am Tag wecken (Quota, Verfassung VI). `day.now` wird stattdessen deterministisch nach 2 h entfernt.
5. **Ohne Tageskarte zeigt das Gerät die letzte vorhandene Karte** (auch die von gestern), wie heute bei `activate`. Ein Platzhalter „Karte kommt gleich“ wäre Lärm, der Auftrag ist ohnehin unterwegs.
6. **Abschlusszeit 19:00** wie bisher als letzte Zeit des PicPak-Profils (ADR 68); für Geräte ohne Zeitplan aus `PKK_AUFFRISCHEN` (`abend=…@19:00`).
7. **Ansicht aus der Abrufzeit plus Weckzeit.** Die Position in der Uploadliste (Spec 030) gibt es beim Pull nicht. Die Weckzeit sagt, ob dies das letzte Bild vor der Nacht ist; nur dann (und frühestens in Phase „abend“) zeigt der Rahmen den Abschluss. Ein pausierter Rahmen am Mittag bekommt so keine Abendkarte.
8. **Ein Abruf-Schlüssel `pkd_…` statt neuer Schlüsselart.** Gleiche Erzeugung (256 Bit), Hash, Sperre und Protokoll wie alle Geräte (Spec 023); nur die Art `picpak` darf den Bild-Endpunkt, und ein PicPak-Schlüssel darf nichts sonst (`/inbox`, `/events`, `/interaction` → 403), weil der Rahmen nicht interaktiv ist.
9. **Kein Broker im Pull.** Der Broker verwahrt Geheimnisse für **ausgehende** Zugriffe (Push-Token `ppu_…`) und setzt sie für Dienste ein. Beim Pull ruft der Feeder **uns** an; wir prüfen nur einen eingehenden Geräteschlüssel, wie bei R1 und Playdate. Den Broker dazwischenzuschalten hieße, eingehende Anfragen durch einen Dienst zu leiten, der dafür nicht gebaut ist, ohne Sicherheitsgewinn. Nach dem Umstellen kann der Nutzer den Push-Zugang im Broker widerrufen.
10. **Schlüssel im Feeder**: Er muss im Klartext verfügbar sein (der Feeder sendet ihn), also kein Hash. Er liegt nur in der Feeder-DB, verschlüsselt mit einem Schlüssel aus `config.php` (libsodium `secretbox`), damit ein DB-Abzug allein ihn nicht verrät; in der UI nur Hinweis (letzte 4 Zeichen), nie wieder lesbar.
11. **Synchroner Abruf mit kurzem Timeout** (Verbindung 2 s, gesamt 4 s): Shared Hosting erlaubt keine Hintergrundprozesse (Feeder arc42 Kap. 2), also kein Vorab-Holen. Die Firmware wartet laut Gerätetests deutlich länger; der Rahmen ist ohnehin stündlich wach.
12. **Doppelte Schreiber in der Übergangszeit sind harmlos.** Steht die Quelle im Feeder und läuft der Upload noch, schreiben beide in denselben Live-Bildplatz dieselbe Karte; der neuere Stand gewinnt. Darum antwortet der Endpunkt schon vor `pull` (Probe, FR-026).

## Sicherheit

- **Öffentliches Repo**: Keine Adressen, Schlüssel, Rahmen-IDs; Beispiele mit `<eingang>`, `example.invalid`.
- **Angriffsfläche**: ein zusätzlicher `GET`-Pfad, nur mit beiden Schaltern, ohne Körper, Antwort nur für einen gültigen PicPak-Schlüssel. Der Schlüssel öffnet nur das Bild eines Rahmens, das ohnehin an der Wand hängt; Freigabe des Geräts bleibt `offen` (keine vertraulichen Karten).
- **Bremsen**: Frontdoor 6/min je IP (`pdc_picpak`); im Verteiler höchstens ein Rendern je Gerät und 30 s (sonst letzte Antwort aus dem Speicher, gleiches ETag); Aufträge an den Concierge nach FR-005. Fehlversuche mit falschem Schlüssel: 401 ohne Unterscheidung, Bremse der Frontdoor.
- **Feeder**: nur `https://`, keine Weiterleitungen, Antwort höchstens 2 MB, Prüfung wie die Push-API (PNG, 400×300) vor dem Übernehmen; Schlüssel nie in URL oder Log.
- **Protokoll**: Journal und Feeder-Log nennen Gerät, Status, ETag-Anfang, nie Schlüssel oder Karteninhalt.

## Umstellung ohne Ausfall

1. Bauen und einspielen (beide Repos). Standard bleibt `schatten`, `pocket-frame-push` lädt weiter hoch.
2. Nutzer: Abruf-Schlüssel auf `/karten/` ausstellen, öffentliche Geräte-Schalter prüfen, im Feeder Quelle eintragen, „Quelle testen“ → 200/304.
3. Ab jetzt holt der Feeder bei jeder Meldung ab; der Upload läuft parallel (Annahme 12).
4. Nutzer: `POCKET_CONCIERGE_KARTEN_PICPAK=pull` → Upload aus. Rückweg: alter Wert, Upload sofort wieder an.
5. Optional: Push-Zugang im Broker und Upload-Schlüssel im Feeder widerrufen.

Scheitert der Pull (Netz, Timeout, 5xx), zeigt der Rahmen das zuletzt geholte Bild; `pocket-status` meldet „letzter Abruf vor > 3 h“ als Warnung.

## Success Criteria

- **SC-001**: pytest mit fester Uhr: Phase, vergangene Termine, `day.now` nach 2 h, keine Fassung ohne Änderung.
- **SC-002**: pytest: je Anlass genau ein Auftrag über einen simulierten Tag mit Abrufen alle 5 min; kein Auftrag ohne Abruf.
- **SC-003**: Vertragstests beider Seiten (200, 304, 401, 404, 429, Timeout, Ansicht Abschluss per `X-Next-Poll-Eta`).
- **SC-004**: Umstellung auf dem Host: ein Tag mit `pull` ohne Lücke im Kontaktprotokoll des Feeders (Hardware-Bestätigung durch den Nutzer).

## Nachtrag 2026-12-02: Karte immer ausliefern

**Anlass**: Am Morgen des 02.12. zeigte ein Gerät eine Testkarte. Ein Testlauf ohne Test-Isolation hatte am Vorabend über den echten Rollen-Socket eine Karte `heute-<morgen>` aus einer anderen Rolle eingeliefert. Weil es damit schon eine Karte für heute gab, bekam der Concierge keinen Auftrag, und die Geräte zeigten den ganzen Morgen die Testkarte. Vorgabe des Nutzers: „Finde einen Weg, die Karten immer auszuliefern bei der Anfrage der Geräte.“

### Requirements

- **FR-030 (gültige Tageskarte)**: Gültig ist nur eine `heute-T`, deren Quelle `rolle:concierge` ist und die der Concierge selbst geliefert hat. Karten anderer Quellen zählen nicht, auch nicht als „schon vorhanden“ für den Auftrag aus FR-005.
- **FR-031 (Rollover)**: Fehlt bei einer Prüfung (FR-001: `/inbox`, `/events` beim Verbinden und im Strom, Bild-Abruf) eine Karte `heute-T` des Concierge, rollt der Verteiler die letzte Tageskarte des Concierge (früherer Rahmentag, auch eine schon vorgerollte) deterministisch und ohne Modell auf `T` vor: Datum und `cal` auf `T`, Phase nach Uhrzeit (`phase_auto`), alle Termine fallen heraus, `now` leer, kein `done`/`postponed`; To-dos und Thema bleiben. Ausgeliefert wird sofort, im selben Abruf, als abgeleitete Fassung unter dem Schlüssel `heute-T` nach Matrix.
- **FR-032 (Kennzeichnung)**: Die vorgerollte Karte trägt `quelle = rolle:concierge` und `vorgerollt = <Schlüssel der Vorlage>`, ihre Fassung `abgeleitet = 1`; das Protokoll vermerkt `vorgerollt` mit Vorlage und ersetzter Quelle. Sie zählt nicht als gültig (FR-030).
- **FR-033 (Ersetzen)**: Liefert der Concierge danach seine `heute-T`, ersetzt sie die vorgerollte wie jede neue Fassung; `vorgerollt` wird leer. Liefert eine andere Quelle erneut `heute-T`, rollt die nächste Prüfung wieder vor.
- **FR-034 (Auftrag)**: Parallel geht der Auftrag `heute-T` an den Concierge, entprellt wie in FR-005 (einmal je Tag). Eine vorgerollte oder fremde Karte unterdrückt ihn nicht. Aufträge für die Tageskarte gehen immer an den Concierge, nie an die Quelle einer fremden Karte.
- **FR-035 (ohne Vorlage)**: Gibt es keine Tageskarte des Concierge (frische Installation), bleibt das Verhalten wie bisher: kein Rollover, Gerät zeigt die letzte vorhandene Karte, Auftrag wie FR-005.
- **FR-036 (Sperre gegen Live-Daten)**: Läuft Code von pocket-server, Kartenverteiler oder Eingangs-Queue unter pytest (`PYTEST_CURRENT_TEST`) und zeigt ein Pfad auf Live-Daten (Sockets unter `/run/pocket-*/`, Daten unter `~/.local/share/pocket-concierge/` des echten Benutzers laut Passwortdatenbank), bricht er mit klarer Meldung ab, vor jedem Lesen oder Schreiben. `pocket-card` und `pocket-inbox` brechen unter pytest mit Exit 70 ab. Die autouse-Fixtures der Testordner bleiben die erste Linie.
- **FR-037 (Schlüssel sichtbar, Nachtrag 02.12.)**: Jeder einmalig angezeigte Schlüssel (Abruf-Schlüssel, Geräteschlüssel, Hinweis nach Kopplung oder Browser-Anmeldung) erscheint auf `/karten/` in einem Kasten direkt unter der Kopfzeile, der beim Scrollen oben stehen bleibt und ins Bild gescrollt wird. Er hat die Knöpfe „Kopieren“ (nur mit Schlüssel) und „Ausblenden“; Ausblenden löscht den Schlüssel aus dem DOM. Grund: Am Handy lag die alte Anzeige unter „Gerät anmelden“ außerhalb des Bildschirms, der Schlüssel war ausgestellt, aber nicht zu sehen.

### Annahmen

13. **Vorlage ist die letzte Tageskarte des Concierge nach Datum**, auch eine schon vorgerollte. Ihr Inhalt (To-dos, Thema) ist derselbe; so rollt ein Gerät auch nach mehreren Tagen ohne Lieferung jeden Morgen weiter.
14. **Tagesbezogenes ohne Quelle für heute entfällt**: neben Terminen und `now` auch `daytype`, `more` (zählte Termine mit; sonst löste die Regel „Nachfüllen“ aus) und `choices`; `week` bleibt nur in derselben Kalenderwoche. Titel, Thema und To-dos (auch abgehakte) bleiben.
15. **Kennzeichnung in einer eigenen Spalte `karten.vorgerollt`** statt im Kartenkörper: Geräte bekommen dieselbe Karten-DSL wie immer, und der Schlüssel `heute-T` bleibt, damit die Lieferung des Concierge die Karte auf allen Geräten ersetzt. Die Spalte kommt additiv wie `ziel` und `format`.
16. **Kein Warten auf den Concierge**: Mit vorgerollter Karte wartet `/inbox` nicht mehr auf die Frist (`pending_request` sieht eine vorhandene Karte), das Gerät zeigt sofort heute.
17. **Fremde Einlieferungen bleiben erlaubt.** Jede Rolle darf weiter Karten einliefern; nur als Tageskarte zählen sie nicht. Eine Sperre fremder `heute-T` beim Einliefern wäre ein eigener Schritt (offen).
18. **Die Sperre gegen Live-Daten ist eine `BaseException`**, damit Rückfallwege mit `except Exception` (Kartenverteiler nicht erreichbar → alter Weg) sie nicht still schlucken. Sie greift nur unter pytest; im Betrieb ändert sie nichts.
19. **Aufgefrischt wird nur die Tageskarte des Concierge** (`refresh_today`). Eine fremde `heute-T` bekommt keine abgeleitete Fassung und wird dadurch nicht neu verteilt (Nachtrag 02.12., sonst wäre eine Testkarte über das Auffrischen doch auf die Geräte gekommen).

### Success Criteria

- **SC-005**: pytest mit fester Uhr: fremde `heute-T` liegt vor, Gerät ruft ab (`/inbox`, `/events`) und bekommt die vorgerollte Karte; genau ein Auftrag an den Concierge über viele Abrufe. Folgetag ohne Lieferung: wieder vorgerollt. Lieferung des Concierge ersetzt die vorgerollte, danach kein Rollover und kein Auftrag mehr.
- **SC-006**: pytest: Store, Sockets und Antwortweg brechen mit Live-Pfaden ab, ohne etwas anzulegen; die Kopien der Sperre sind gleich; `bash host/tests/test-pocket-card.sh` prüft Exit 70 von `pocket-card` und `pocket-inbox`.
