# Feature Specification: Automatischer Upload der Karten auf den Bilderrahmen

> **Status:** ersetzt durch Spec 039 · Stand 2026-12-01  
> Der Upload zu festen Zeiten weicht dem Abruf beim Aufwachen des Rahmens ([Spec 039](../039-karte-bei-abruf/spec.md)). Bis der Nutzer `POCKET_CONCIERGE_KARTEN_PICPAK=pull` setzt, lädt `pocket-frame-push` weiter hoch, nur die Tageskarte.

> **Wird durch [Spec 023 (Kartenverteiler)](../023-kartenverteiler/spec.md) abgelöst:** Die Regeln (Rahmentag 05:30, 60 s, Hash, Fehlerwege) leben im PicPak-Adapter des Kartenverteilers weiter. Bis der Nutzer `POCKET_CONCIERGE_KARTEN_PICPAK=upload` setzt, bleibt `pocket-frame-push` zuständig.

**Feature Branch**: `main`

**Created**: 2026-11-30

**Status**: Gebaut (2026-11-30), standardmäßig aus. Plan: [plan.md](plan.md), Aufgaben: [tasks.md](tasks.md), Vertrag: [contracts/frame-push.md](contracts/frame-push.md).

**Input**: Auftrag des Nutzers vom 2026-11-30 (freigegeben): Tageskarte (`layout day`, Schlüssel `heute-<Datum>`) und Abendkarte (`day-summary`, `abend-<Datum>`) automatisch als PNG im Profil `picpak-400x300` auf einen E-Ink-Bilderrahmen laden, über den Rechte-Broker (`pocket-secret http … PUT …`). Auslöser: jede neue bzw. ersetzte Karte und täglich 05:30 Ortszeit. Höchstens ein Upload pro Minute, Änderungen innerhalb der Minute zusammengefasst, nur bei geändertem PNG. Fehler: 429 mit `Retry-After`, 5xx/Netz mit Backoff, versiegelt bzw. keine Freigabe einmal an den Concierge. Eigener Dienst mit eigener Broker-Identität, einmalige Freigabe durch den Nutzer. Konfiguration nur auf dem Server, Standard aus. Status in `pocket-status`.

Baut auf: Spec 005 (Rechte-Broker, `pocket-secret`, Identität `dienst:<unit>`), Spec 013 (Tageskarte), Spec 014 (Profil `picpak-400x300`), Spec 018 (Broker von außen). Den externen Dienst nennt dieses Repo nur „Bilderrahmen-Dienst“.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Neue Tageskarte erscheint von selbst auf dem Rahmen (Priority: P1)

Der Concierge schickt morgens die Tageskarte. Ohne weiteres Zutun lädt der Dienst `pocket-frame-push` das Bild hoch; der Rahmen zeigt es beim nächsten Abruf. Ändert der Concierge die Karte (Eintrag abgehakt), folgt das neue Bild.

**Independent Test**: pytest mit Attrappe für `pocket-secret` und einer Karten-Datenbank im Testordner.

**Acceptance Scenarios**:

1. **Given** der Dienst ist eingeschaltet und freigegeben, **When** eine Karte `heute-<heute>` neu ist, **Then** lädt er innerhalb von Sekunden (bzw. sobald die Minute um ist) das PNG mit `PUT …/image?dither=none` hoch und vermerkt Hash, Zeit und Ergebnis.
2. **Given** dieselbe Karte wird ohne sichtbare Änderung ersetzt, **When** das PNG denselben SHA-256 hat wie beim letzten erfolgreichen Upload, **Then** kein Upload.
3. **Given** drei Änderungen innerhalb einer Minute, **Then** höchstens ein Upload je Minute, und hochgeladen wird der letzte Stand.

### User Story 2 – Abendkarte und Wechsel um 05:30 (Priority: P1)

Abends schickt der Concierge die Abendkarte. Sie ersetzt das Tagesbild und bleibt über Nacht stehen. Um 05:30 wechselt der Dienst auf den neuen Tag; liegt dann schon eine Tageskarte für heute vor (etwa aus der Nacht), erscheint sie sofort, sonst bleibt die Abendkarte bis zur nächsten Tageskarte.

**Acceptance Scenarios**:

1. **Given** um 21:00 `abend-<heute>` ist neuer als `heute-<heute>`, **Then** gilt die Abendkarte.
2. **Given** um 04:00 kommt `heute-<morgen>`, **Then** bleibt bis 05:30 die Abendkarte von gestern; um 05:30 wird die neue Tageskarte hochgeladen.
3. **Given** um 05:30 gibt es noch keine Karte des neuen Tages, **Then** kein Upload, der Rahmen behält das Bild.

### User Story 3 – Fehler ohne Spam (Priority: P1)

**Acceptance Scenarios**:

1. **Given** der Bilderrahmen-Dienst antwortet 429 mit `Retry-After: 40`, **Then** kein Versuch vor Ablauf der 40 Sekunden.
2. **Given** 5xx oder Netzfehler, **Then** neue Versuche mit wachsendem Abstand (1, 2, 4 … höchstens 30 Minuten).
3. **Given** der Tresor ist versiegelt (Exit-Code 75), **Then** genau ein Hinweis an den Concierge, Versuch alle 5 Minuten; nach dem Entsperren lädt der Dienst nur das neueste Bild hoch (seit Nachtrag FR-013 innerhalb einer Minute).
4. **Given** keine Freigabe (Exit-Code 77, `no_grant`), **Then** der Dienst stellt einmal eine eigene Anfrage beim Broker und schickt einmal einen Hinweis an den Concierge; danach prüft er alle 30 Minuten still und fragt jede Minute billig nach der Freigabe (Nachtrag FR-013).
5. Nach einem Erfolg darf derselbe Fehler wieder einen Hinweis auslösen.

### User Story 4 – Ein- und ausschalten, Status (Priority: P2)

Der Nutzer trägt den Namen des Broker-Zugangs in `pocket-concierge.env` ein und spielt `sudo pocket-update` ein; ohne Eintrag ist der Dienst aus. `pocket-status` zeigt je Rahmen letzten Upload, Ergebnis und nächsten geplanten Zeitpunkt.

### Edge Cases

- Mehrere Rahmen: Liste von Zugängen, je Rahmen eigener Zustand (Hash, Sperrfrist, Hinweise).
- Unbekanntes Profil oder ungültiger Name in der Liste: Eintrag wird übersprungen und im Journal gemeldet, die übrigen laufen.
- Server-Datenbank fehlt oder ist gesperrt: Versuch beim nächsten Durchlauf, kein Absturz.
- Broker nicht erreichbar (Exit-Code 69): wie Netzfehler (Backoff).
- Rate-Limit des Brokers selbst (`rate_limited`, Exit-Code 75): 60 Sekunden warten, kein Hinweis.
- Sonstige 4xx (400, 404, 413, 401/403): Backoff ab 5 Minuten bis 1 Stunde, nur Journal und Status; 401/403 meldet der Broker selbst an den Concierge.
- Zustandsdatei kaputt: neu beginnen (einmal hochladen).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 Auswahlregel**: Der *Rahmentag* T ist das Kalenderdatum von „jetzt minus 5:30 Stunden“ in der Zeitzone der Instanz (`POCKET_CONCIERGE_TZ`, Standard `Europe/Berlin`). Es gilt die neueste Karte (höchste `seq`) mit Schlüssel `heute-T` oder `abend-T`. Gibt es keine, ändert sich nichts (das zuletzt hochgeladene Bild bleibt). Damit gilt morgens und tagsüber die neueste Karte von heute, abends die Abendkarte, bis eine neuere Tageskarte kommt, und über Nacht bis 05:30 die Karte des Vortags.
- **FR-002 Auslöser**: Der Dienst prüft alle 5 Sekunden die Datenbank des Servers (nur lesend) und wertet um 05:30 (einstellbar, `POCKET_CONCIERGE_FRAME_PUSH_MORNING`) den Rahmentag neu aus.
- **FR-003 Rate**: Je Rahmen höchstens ein Upload pro 60 Sekunden (gemessen ab dem letzten erfolgreichen Upload); was in der Zwischenzeit kommt, wird zum neuesten Stand zusammengefasst.
- **FR-004 Nur bei Änderung**: SHA-256 des PNG gegen den letzten erfolgreichen Upload des Rahmens; gleich → kein Upload.
- **FR-005 Upload**: `pocket-secret http <zugang> PUT '<pfad>' --data-file <png> --header 'Content-Type: image/png' -v -o <antwort>`, Pfad Standard `/api/push/v1/frames/{frame_id}/image?dither=none` (`{frame_id}` setzt der Broker aus den Attributen ein).
- **FR-006 Fehler**: 429 → `Retry-After` (Sekunden oder HTTP-Datum, Standard 60, höchstens 1 Stunde); 5xx, Netz, 69 → Backoff 60·2ⁿ s bis 30 min; 75 → 5 min, einmal Hinweis; 77 → 30 min, einmal Hinweis, bei `no_grant` einmal eigene Anfrage (`--dauer unbefristet`, der Nutzer wählt die Dauer bei der Freigabe); sonstige 4xx → Backoff 5 min bis 1 h; Exit-Code 2 → 1 h.
- **FR-007 Identität**: Der Dienst läuft als eigene systemd-Unit `pocket-frame-push.service` unter `system.slice`; der Broker erkennt ihn daran als `dienst:pocket-frame-push` (SO_PEERCRED + cgroup, Spec 005). Er braucht genau eine Freigabe „benutzen“ je Zugang für diese Identität.
- **FR-008 Konfiguration** (nur auf dem Server, `pocket-concierge.env`): `POCKET_CONCIERGE_FRAME_PUSH` = Liste `zugang[:profil]` (Leerzeichen oder Komma), leer = aus (Standard). Profil Standard `POCKET_CONCIERGE_FRAME_PUSH_PROFILE`, sonst `picpak-400x300` (einziges Profil). Pfad `POCKET_CONCIERGE_FRAME_PUSH_PATH`.
- **FR-009 Protokoll**: Journal je Versuch mit Zugang, Karte (Schlüssel, `seq`), Hash-Anfang, HTTP-Status bzw. Fehlerart, `etag`/`next_poll_eta` aus der Antwort; nie Token, nie Bildinhalt, keine Kartentexte.
- **FR-010 Status**: Zustand in `~/.local/state/pocket-concierge/frame-push.json`; `pocket-status` zeigt Dienst, je Rahmen letzten Upload, letztes Ergebnis und nächsten geplanten Zeitpunkt.
- **FR-011 Host**: `setup-host.sh` installiert Unit und schaltet sie nur bei gesetztem `POCKET_CONCIERGE_FRAME_PUSH` ein (sonst `disable --now`); idempotent.

### Key Entities

- **Rahmen**: Zugangsname beim Broker + Profil.
- **Zustand je Rahmen**: Hash und Zeit des letzten Erfolgs, letzter Versuch, Ergebnis, Sperrfrist (`not_before`), Fehlerzähler, gemeldeter Fehler, Anfrage gestellt.
- **Auswahl**: Rahmentag, gewählte Karte (`seq`, Schlüssel), Hash des gerenderten PNG.

## Success Criteria *(mandatory)*

- **SC-001**: Neue Tageskarte → Upload innerhalb von 10 s (wenn der letzte Upload ≥ 60 s her ist), sonst spätestens 60 s nach dem letzten.
- **SC-002**: Nie zwei erfolgreiche Uploads je Rahmen innerhalb von 60 s (pytest).
- **SC-003**: Bei versiegeltem Tresor über Stunden genau ein Hinweis (pytest).
- **SC-004**: Ohne Konfiguration läuft nichts (Host-Test).

## Annahmen

- Polling der SQLite-Datenbank (alle 5 s, nur lesend) statt eines Ereignisses aus pocket-server: kein Eingriff in den Server, robust nach Neustarts. Eine Abfrage je 5 s ist vernachlässigbar.
- „Täglich um 05:30“ heißt: Wechsel des Rahmentags. Ein Upload folgt nur, wenn sich das Bild dadurch ändert (FR-004). Ein erzwungenes Neuladen gleicher Bilder ist nicht gewünscht.
- Die 60-Sekunden-Grenze gilt je Rahmen (je Zugang); der Bilderrahmen-Dienst zählt je Rahmen.
- Das Bild wird gerendert wie `GET /internal/render/picpak` (gleicher Renderer, gleiche Karte), aber im Dienst selbst, ohne Card-Token und ohne HTTP.
- Der Dienst läuft unter der Kennung des Pocket-Benutzers (Lesezugriff auf die Datenbank, `pocket-inbox`). Die Broker-Identität hängt an der cgroup, nicht an der Kennung; die bekannte Grenze (Stufe C, Spec 005) gilt unverändert.
- Hinweise gehen an die Rolle `concierge` (wie `pocket-remind`).
- Bei `no_grant` stellt der Dienst die Anfrage selbst mit Wunschdauer „unbefristet“; die tatsächliche Dauer wählt der Nutzer.

## Nachtrag 2026-11-30: Wartezeit übersteht keinen Neustart

**Fehler:** Nach `no_grant` (Exit-Code 77) wartete der Dienst 30 Minuten. Die Wartezeit (`not_before`, `next`, `failures`) steht im Zustand und überstand einen Neustart: Gab der Nutzer frei und startete den Dienst neu, passierte bis zum Ablauf trotzdem nichts.

- **FR-012 Neustart**: Beim Start verwirft der Dienst jede gespeicherte Wartezeit aus 77, 75, Netz- und Zielfehlern sowie Exit-Code 2; der erste Versuch kommt sofort. Ein `Retry-After` des Bilderrahmen-Dienstes (429) gilt weiter, höchstens bis zum gespeicherten Zeitpunkt und höchstens 1 Stunde ab Start. Die Grenze von 60 s nach einem Erfolg (FR-003) bleibt. Zustandsdateien ohne das neue Feld `wait` werden am Ergebnistext erkannt (`HTTP 429`).
- **FR-013 Nachfrage beim Broker**: Wartet der Dienst wegen `no_grant`, fragt er höchstens alle 60 s `pocket-secret list` (eigene Freigaben, nur Namen) und lädt sofort hoch, sobald dort eine Freigabe für seinen Zugang steht. Bei versiegeltem Tresor (75) und bei `locked` fragt er ebenso `pocket-secret status` (Exit-Code 0 = Tresor bereit, keine Sperre). Bei 429, 5xx, Netz und sonstigen 4xx fragt er nicht nach. Hinweise an den Concierge weiter nur einmal (US3).
- **SC-005**: Neustart mit gespeicherter `no_grant`-Wartezeit → sofortiger Versuch; Freigabe während des Wartens → Versuch innerhalb von 60 s; 429 übersteht den Neustart (pytest).

**Entscheidung zu 429:** `Retry-After` ist eine Ansage des Bilderrahmen-Dienstes, die ein Neustart hier nicht ändert; wer sie verwirft, riskiert nur den nächsten 429. Sie gilt deshalb weiter, aber nie länger als gespeichert und höchstens `RETRY_AFTER_MAX` (1 h) ab Start, falls die Uhr gesprungen ist. Die übrigen Wartezeiten schützen nur vor Spam im Journal und am Broker; nach einem Neustart hat der Nutzer meist etwas behoben.

## Nachtrag 2026-12-01: nur die Tageskarte

**Vorgabe des Nutzers (über den Concierge):** Der Rahmen bekommt nur die Tageskarte von heute, keine anderen Karten, keine Rotation.

- **FR-014**: Auswahlregel ab jetzt: neueste Karte mit Schlüssel `heute-T`; Abendkarten (`abend-T`) gehen nicht mehr auf den Rahmen. Abends bleibt die (zuletzt aktualisierte) Tageskarte stehen, um 05:30 folgt die neue, sobald es sie gibt.
- **SC-006**: Eine Abendkarte löst keinen Upload aus; nur eine Abendkarte → kein Bild (pytest).

**Nachtrag 2026-12-01 (Klarstellung):** Statt bei jeder Änderung lädt der Dienst nur noch zu drei festen Zeiten hoch (05:30, 12:00, 17:00, konfigurierbar), Phase aus der Uploadzeit: [Spec 027](../027-picpak-feste-zeiten/spec.md). Am selben Tag ersetzt durch den Takt Start 05:30, stündlich 06:00–18:00, Abschluss 19:00 mit der Abendkarte: [Spec 030](../030-picpak-stuendlich/spec.md).

## Betroffene arc42-Kapitel

5 (Bausteine), 6 (Szenario M), 7 (Unit), 8 (Broker-Identitäten), 9 (ADR 53), 11 (Risiken, Schuld abgebaut), 12, 13.
