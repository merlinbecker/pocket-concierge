# Research: Kartenverteiler

**Spec**: [spec.md](spec.md) | **Datum**: 2026-11-30

Jeder Abschnitt: Entscheidung, Begründung, verworfene Alternativen. Externe Angaben zu G1 und Rabbit R1 sind kurz recherchiert und vor dem Bau eines Adapters gegen die aktuelle Doku zu prüfen.

## 1. Prozessmodell: eigener Dienst

**Entscheidung**: `pocket-karten.service`, Python 3.11+ mit FastAPI und uvicorn (wie pocket-server, gleiche Venv), eigene SQLite-Datenbank (WAL) unter `~/.local/share/pocket-concierge/karten/`, zwei Unix-Sockets unter `/run/pocket-karten/`:

| Socket | Für | Identität |
| --- | --- | --- |
| `rolle.sock` (0666) | Einliefern (Rollen, Dienste, `pocket-card`) und interne Aufrufe von pocket-server (Schlüssel prüfen, Geräte-Anfragen weiterreichen) | `SO_PEERCRED` + cgroup je Verbindung; interne Pfade nur für `dienst:pocket-server` |
| `web.sock` (0666) | Frontdoor: UI `/karten/` | Zone und Login aus den Kopfzeilen der Frontdoor (wie Broker) |

Geräte sprechen weiter nur mit pocket-server (Geräte-Zone, nur Tailnet); pocket-server reicht Abruf, Strom, Interaktion und Kopplung an `rolle.sock` weiter. So bleiben alle Pfade der Geräte gleich, und die Frontdoor braucht keinen Weg ohne Anmeldung zu einem neuen Dienst.

**Begründung**: Der Nutzer will eine eigene Komponente. Ein eigener Prozess trennt Verteilung (Zustand, Matrix, Upload-Zeitplan) von pocket-server (Anmeldung, Ingest) und kann später eine eigene Kennung bekommen, ohne die Schnittstellen zu ändern. Unix-Sockets statt TCP-Ports: nichts zusätzlich an `127.0.0.1`, keine lokal fälschbare Tailnet-Zone (ADR 48).

**Verworfen**:
- *Modul in pocket-server*: weniger Aufwand, aber kein eigener Zustand, keine eigene Identität beim Broker, und pocket-server wüchse weiter (1 300 Zeilen `main.py`).
- *Nachrichtendienst (NATS, Redis Streams)*: für zehn Geräte und einige hundert Karten am Tag überdimensioniert; SQLite mit Cursor genügt (Vision 3.3, Spec 004 Annahme „klein und eingebettet starten“).
- *Eigene Systemkennung im MVP*: sinnvoll erst mit H1; unter H0 können Rollen ohnehin root werden. Vorbereitet durch Sockets statt gemeinsamer Dateien.

## 2. Quelle einer Karte: Identität am Socket

**Entscheidung**: Wie der Broker (`broker/pocket_broker/peer.py`): `SO_PEERCRED` liefert PID und UID, die cgroup ergibt `rolle:<name>` (`pocket-role@<name>.service`), `dienst:<unit>` (z. B. `pocket-remind.service`) oder `admin` (Shell des Nutzers, root). Der Code wird in ein gemeinsames Modul gezogen (`host/lib/peerid.py`), das Broker und Kartenverteiler nutzen.

**Begründung**: Die Regel „Vertraulichkeit je Rolle, nur verschärfen“ ist nur so viel wert wie die Erkennung der Rolle. Ein Token je Rolle müsste verteilt und geschützt werden; die cgroup kennt systemd ohnehin.

**Grenze** (wie Spec 005, Stufe C): Unter derselben Unix-Kennung kann ein Prozess sich in eine andere cgroup verschieben, wenn er die Rechte hat. Unter H0 ohne Bedeutung, unter H1 zu prüfen.

**Verworfen**: `--from <rolle>` als Angabe (fälschbar), Karten-Token je Rolle (Verwaltung, Leck-Risiko), weiter `PDC_CARD_TOKEN` (eine Quelle für alle).

## 3. Zustellwege je Geräte-Art

| Art | Profil | Zustellweg | interaktiv | MVP | Bemerkung |
| --- | --- | --- | --- | --- | --- |
| Web (Browser) | `playdate-400x240` (Vorschau auch andere) | Push per **SSE** `GET /karten/web/v1/strom` mit `Last-Event-ID`; Interaktion per `POST` | ja | ja | Sitzung + Gerätecookie |
| Playdate | `playdate-400x240` | **Abruf** mit Cursor (`/inbox?since=` bestehend, neu `/karten/geraet/v1/abruf`); Interaktion per `POST` | ja | ja | Netz nur bei offener App (ADR 3) |
| PicPak (E-Ink-Rahmen) | `picpak-400x300` (PNG, 4 Farben) | **Push-Upload über den Broker**: `pocket-secret http <zugang> PUT …/image?dither=none` | nein | ja | Rahmen holt beim fremden Dienst ab |
| E-Ink mit Abruf (z. B. ESP32-Anzeige im Tailnet) | eigenes Bildprofil | **Abruf** `GET /karten/geraet/v1/bild` mit Schlüssel, `ETag`/`If-None-Match` | nein | später | nur Tailnet |
| Even Realities G1 + Controller | `g1-text` (Kurztext, 640×200 grün, 1 Bit) bzw. Bitmap | **später**: (a) MentraOS-App (TypeScript-SDK, `session.layouts.showTextWall`/Bitmap) über die Mentra-Cloud, (b) eigene Brücken-App auf dem Handy mit dem offenen BLE-Protokoll (EvenDemoApp), holt per SSE | ja (Touch/Controller) | später | (a) leitet Inhalte über einen fremden Dienst: nur `offen`, außer die Mentra-Cloud wird selbst betrieben; (b) braucht Tailnet auf dem Handy |
| Rabbit R1 | `r1-240x282` (Web-Profil) | **später**: „Creation“ (HTML/JS-Web-App auf dem R1, Scrollrad und Taste als Ereignisse) holt per SSE/Abruf | ja (Scrollrad, Taste) | später | R1 hat kein Tailscale: braucht öffentliche Geräte-API mit Schlüssel (offene Frage 4) |

**Push vs. Abruf, SSE vs. WebSocket**: SSE genügt, weil Interaktionen als einzelne `POST` gehen; SSE läuft durch nginx (`proxy_buffering off`, schon für `/concierge/api/events` gebaut), setzt mit `Last-Event-ID` fort und braucht keine Bibliothek. WebSocket erst, wenn ein Adapter ihn verlangt (z. B. MentraOS-Brücke).

**Quellen (Stand 2026-11-30, zu prüfen)**: MentraOS-Doku zu Display-Brillen und Layouts (`docs.mentraglass.com`, `docs.mentra.glass/layouts`; G1: grün, monochrom, 640×200; Methodennamen schwanken zwischen Doku-Versionen), Even Realities EvenDemoApp (`github.com/even-realities/EvenDemoApp`, BLE-Protokoll für Text und 1-Bit-Bilder), rabbitOS 2 und Creations (`rabbit.tech/newsroom/rabbitos-2-launch`, Creations-SDK `github.com/rabbit-hmi-oss/creations-sdk`, Erfahrungsberichte zu Scrollrad und Beschleunigungssensor in Community-Projekten).

## 4. Migration des Geräte-Tokens (`PDC_TOKEN`)

**Entscheidung**: Bestandsübernahme ohne Ausfall in vier Schritten:

1. **Erster Start**: Ist `PDC_TOKEN` gesetzt und kein Beispielwert, legt der Kartenverteiler „Playdate (Bestand)“ an, Schlüssel-Hash = SHA-256 des Tokens, Marke `bestand`. Das Token selbst speichert er nicht. Ebenso „Web (Bestand)“ ohne Schlüssel (Sitzung des Eigentümers ohne Gerätecookie) und je Eintrag aus `POCKET_CONCIERGE_FRAME_PUSH` ein PicPak-Gerät. Für Bestandsgeräte alle bekannten Typen AN, Freigabe `vertraulich`.
2. **pocket-server leitet weiter** (Schalter `PDC_KARTEN_MODE`, Standard `parallel`: nur `pkd_…`-Schlüssel und gekoppelte Browser; `karten`: auch `PDC_TOKEN` und ungekoppelte Browser): `/inbox`, `/events`, `/interaction` (mit `X-Token`) gehen über `rolle.sock` an den Kartenverteiler (Identität `dienst:pocket-server`); `/rec/*`, `/task-text` prüfen den Schlüssel dort (Cache 5 s). Der Cursor bleibt die globale Kartennummer, damit alte Cursor gültig bleiben: Beim Übernehmen bekommt jede vorhandene Karte aus `cards` dieselbe Nummer (`seq`) im Kartenverteiler, neue Nummern setzen dahinter fort.
3. **Neu koppeln**: Der Nutzer koppelt den Playdate mit Gerätecode und trägt den Schlüssel ein (bzw. die Playdate-App bekommt ihn per Kopplung); dann „Playdate (Bestand)“ sperren. `pocket-status` warnt, solange ein Bestandsschlüssel aktiv ist.
4. **Aufräumen** (eine Version später): `PDC_TOKEN` wird ignoriert mit Hinweis; Weiterleitungen in pocket-server bleiben für alte Pfade.

**Hash**: SHA-256 genügt, weil Schlüssel 256 Bit Zufall sind (wie Sitzungen in `webauth.py`); kein langsamer Passwort-Hash nötig. Der Bestandsschlüssel kann schwach sein; deshalb die Warnung und die Empfehlung, ihn zu ersetzen.

**Schlüsselformat**: `pkd_<geräte-id>_<43 Zeichen base64url>`; die ID vorn erlaubt das Nachschlagen ohne Tabellenscan, verglichen wird nur der Hash mit `hmac.compare_digest`.

**Verworfen**: harter Schnitt mit neuem Token (Ausfall des Playdate bis zum Abtippen), Token im Klartext übernehmen (gegen „nur als Hash“), Bestandsgerät automatisch nach X Tagen sperren (überraschend).

## 5. Speicher für 30 Tage

**Entscheidung**: SQLite im Kartenverteiler, keine Dateien je Karte.

- **Fassungen** speichern den geprüften Inhalt einmal (JSON, typisch 1–3 KB); Zustellungen verweisen darauf.
- **Vorschau**: Für Profile, die der Client zeichnet (Web, Playdate), rendert die UI die gespeicherte Fassung im Browser mit `render.js`; nichts zusätzlich gespeichert. Für Push-Bilder (PicPak) wird das hochgeladene PNG gespeichert (Palette, 4 Farben, typisch 5–15 KB), dedupliziert über SHA-256, damit der Verlauf zeigt, was wirklich auf dem Rahmen war.
- **Abschätzung**: 300 Fassungen/Tag × 3 KB × 30 Tage ≈ 27 MB; 5 Geräte × 300 Zustellungen × 100 B × 30 ≈ 5 MB; PicPak bis 1 440 Uploads/Tag theoretisch, praktisch < 50 × 15 KB × 30 ≈ 23 MB. Unter 100 MB (SC-009).
- **Aufräumen**: einmal täglich (und beim Start) `DELETE … WHERE ts < now − 30 d`, danach nicht mehr referenzierte Fassungen und Bilder; die jeweils aktuelle Fassung eines Schlüssels bleibt, solange ein Gerät sie zeigt. `VACUUM` nur in der Nachtwartung.
- **Protokoll**: 90 Tage mit Anker-Hash (wie Broker).

**Verworfen**: Bilder als Dateien (Rechte, Aufräumen, Backup komplizierter), alles neu rendern für die Vorschau auch beim PicPak (zeigt nicht sicher, was hochgeladen wurde, wenn sich Renderer oder Assets geändert haben).

## 6. Rendering-Pipeline

**Entscheidung**: Eine Karte wird einmal geprüft und je Profil einmal gerendert, nie je Gerät.

```text
Einliefern → Prüfen (cards.py) → Fassung (generisch, DSL v1) → Auswahl (Matrix, Vertraulichkeit)
  → je Profil: Darstellung (JSON bzw. PNG, mit Vormerkungen) → je Gerät: Zustellweg
```

- **Profil** = Format + Grenzen + interaktiv. MVP: `playdate-400x240` (Ausgabe = geprüftes DSL-JSON, der Client zeichnet; Anzeige-Geräte bekommen es ohne `choices`) und `picpak-400x300` (Ausgabe = PNG aus `server/picpak.py`, unverändert).
- **Vormerkungen** werden beim Rendern eingemischt (`done: true, pending: true`), damit Anzeige-Geräte den abgehakten Zustand sofort zeigen; der PicPak zeichnet `pending` wie erledigt (er kennt keine Vormerk-Marke, Spec 014 FR-002).
- **Cache**: Ergebnis je (Fassung, Profil, Vormerk-Stand) im Speicher; PNG-Render ≈ 50–150 ms, darum außerhalb der Event-Schleife (`run_in_threadpool`).
- **Einzelbild-Geräte** (PicPak): Die Auswahl der *aktuellen* Karte kommt vor dem Rendern: neueste zugestellte Karte; Karten mit Datumsschlüssel (`heute-T`, `abend-T`) nur am Rahmentag T (05:30); ohne passende Karte bleibt das Bild.
- **Adapter-Schnittstelle**: `Profile.render(fassung) -> Darstellung` und `Route.deliver(gerät, darstellung)`; neue Geräte-Arten bringen beides mit (FR-036).

**Verworfen**: Rendern im Gerät für PicPak (kann nicht), Rendern je Gerät (doppelte Arbeit, verschiedene Ergebnisse), `render.js` per node auf dem Server (Spec 014: Pillow-Nachbau mit Paritätstest bleibt).

## 7. Echtzeit-Abgleich beim Abhaken

**Entscheidung**: Vormerkung als Server-Zustand und neue Fassung.

1. Interaktion `check` kommt an (Gerät aktiv, interaktiv, Karte ihm zugestellt, Kennung neu).
2. Im selben Schreibvorgang: Interaktion speichern, Vormerkung `(schlüssel bzw. karte, eintrag) → done` setzen, neue *abgeleitete* Fassung n+1 (Quelle unverändert, Marke `vorgemerkt`).
3. Verteilen an alle Geräte, denen die Karte aktuell zugestellt ist: Push-Geräte bekommen sofort `event: zustand` (kleine Änderung: Karte, Eintrag, Zustand) und die Fassung; Abruf-Geräte sehen die Fassung beim nächsten Abruf als Ersatz (gleiche Karten-ID, höhere Fassung); PicPak-Adapter wird angestoßen (Sammelzeit 5 s, dann 60-s-Regel und Hash).
4. Antwort an die Quell-Rolle (einmal, idempotent).
5. Die Rolle liefert die bestätigte Fassung mit gleichem Schlüssel; sie ersetzt die vorgemerkte. Weicht sie ab, gilt die Rolle; weitere Vormerkungen zu inzwischen geänderten Einträgen verfallen.

**Mitteilung zwischen Einliefern und SSE**: in einem Prozess genügt ein `asyncio.Condition` je Gerät; keine Abfrage im Takt (heute 0,5 s im SSE-Strom von pocket-server). Für den PicPak ein Zeitplaner je Rahmen (nächster frühester Upload).

**Gleichzeitig abhaken**: Vormerkung ist idempotent (gleicher Zustand → keine neue Fassung); bei `choose` gilt die erste Antwort, weitere bekommen `{"already": "beantwortet"}`.

**Verworfen**: nur lokales „vorgemerkt“ wie heute (erfüllt den Wunsch nicht), auf die Rolle warten (Quota-Pause: Minuten bis Stunden), Patch-Format für Abruf-Geräte (Playdate soll dumm bleiben; ganze Fassung ist ≤ 3 KB).

## 8. Rechte und Step-up auf `/karten/`

**Entscheidung**: Seite der Frontdoor mit Zone `owner-only`. Im Tailnet alles (Akteur `tailnet:<login>`). Von außen: ansehen und rechte-mindernd ändern (sperren, AUS, Vertraulichkeit senken) mit Eigentümer-Sitzung und CSRF; rechte-erweiternd (anmelden, AN, Vertraulichkeit erhöhen, entsperren, Vorgabe einer Rolle senken) → `403 tailnet`. Phase 4 (optional): eigener Step-up wie beim Broker (`state=krt.…`, eigener PKCE-Verifier, Prüfung Eigentümer-ID und 2FA, 5 Minuten), Code aus `broker/pocket_broker/stepup.py` in ein gemeinsames Modul.

**Begründung**: Rechte-erweiternde Änderungen sind genau die, mit denen vertrauliche Karten auf ein fremdes Gerät gelangen könnten (Gerät anmelden + AN + `vertraulich`). Rechte-mindernde Änderungen können nichts preisgeben, sind aber unterwegs wichtig (verlorenes Gerät sperren). Ein Step-up über pocket-server wäre unter H1 fälschbar (Grund für ADR 47); ein eigener Step-up kostet etwa einen Tag und lohnt nur, wenn der Nutzer Geräte unterwegs anmelden will (offene Frage 3).

**Verworfen**: alles öffentlich mit normaler Sitzung (eine gestohlene Sitzung könnte ein Gerät anmelden und vertrauliche Karten abziehen), alles nur im Tailnet (kein Sperren unterwegs), Bestätigung über den Broker (keine passende Schnittstelle, zusätzlicher Umweg).

## 9. Antwortweg an die Quell-Rolle

**Entscheidung**: `rolle:concierge` → `POST /intern/v1/interaktion` an pocket-server (über dessen bestehenden Ablauf: Job, `pocket-inbox`, Quota-Pause, Statuskarten); andere Rollen → `pocket-inbox --to <rolle> --from karten` mit Kartenbezug; `dienst:*`, `admin` → Concierge. Erinnerungswerte (`remind:…`) führt der Kartenverteiler wie heute pocket-server sofort aus (`pocket-remind answer`) und meldet dann.

**Verworfen**: alle Antworten direkt per `pocket-inbox` (Concierge verlöre Job-Bezug und Statuskarten), Rollen holen Antworten selbst ab (neue Schleife in jeder Rolle).

## 10. Kopplungsablauf

**Entscheidung**: Gerätecode nach dem Muster von OAuth 2.0 Device Authorization Grant (RFC 8628), vereinfacht:

- Gerät: `POST /karten/geraet/v1/kopplung` → `{kopplung (lang, geheim), code (8 Zeichen, z. B. „KX7P-2M4Q“), ablauf}`; zeigt den Code an.
- Nutzer: `/karten/` → „Gerät anmelden“ → Code, Name, Art, Vorlage → bestätigen.
- Gerät: fragt alle 5 s `POST /karten/geraet/v1/kopplung/abholen` mit `kopplung` → einmal `{schluessel, geraet}`.
- Umgekehrt (Gerät ohne Anzeige, aber mit Eingabe, z. B. Konfigurationsdatei): UI erzeugt Schlüssel und zeigt ihn einmal; für Browser QR bzw. Link `/karten/koppeln#<code>` (Code im Fragment, nicht im Log).
- Grenzen: 10 min, einmal, höchstens 5 offen, Bremse je Quelle (10 Starts/Stunde), nur im Tailnet (Geräte-Zone).

QR-Bild: im MVP nur Link und Code; ein QR-Encoder ohne Bibliothek folgt in Phase 2, falls gewünscht (kleiner eigener Encoder oder MIT-Bibliothek, neue Abhängigkeit = Plan an den Nutzer).

**Verworfen**: Kopplung nur per Befehl am Server (Spec 004 FR-004, erste Stufe; bleibt als `pocket-karten geraet add` für Notfälle), Code auf dem Playdate eintippen (Kurbel-Eingabe mühsam).
