# 8. Querschnittliche Konzepte

> Teil der [Architektur nach arc42](README.md).

## Generische Ansicht

Der Agent beschreibt Ausgaben geräteunabhängig: Titel, eine Kernaussage, optionale Details, auswählbare nächste Schritte, Tagesthemen. Jedes Gerät meldet bei der Registrierung seine Fähigkeiten (Eingabe: Sprache, Text, Auswahl; Ausgabe: HTML, 1-Bit-Karte, Kurztext, Bild). Der passende Adapter kürzt und rendert. Der Playdate nutzt dafür die [Karten-DSL](../karten-dsl.md).

Im POC prüft und kürzt ein Adapter jede Karte nach den Grenzen der DSL (`server/cards.py`); gezeichnet wird in **Kartenprofilen** (Spec 014, ADR 36):

| Profil | Gerät | Darstellung |
| --- | --- | --- |
| `playdate-400x240` | Web-UI, Playdate, später G1 | 1 Bit, bedienbar (Aktionen, Fokus, Overlay); Client zeichnet |
| `r1-240x282` | Rabbit R1 (Creation, Spec 028 B) | 1 Bit, hochkant 240×282, bedienbar mit Rad und Seitentaste; Tageskarte mit schmalem Kopf (Woche als Zeile), 3 + 3 Einträgen und einer Zeile „Gerade dran“ (`day.now`, Spec 032); Overlay mit „Zurück“, weil das Gerät keine Zurück-Taste hat; Client zeichnet mit dem Referenz-Renderer |
| `picpak-400x300` | E-Ink-Bilderrahmen (PicPak bzw. open-picpak) | Eigenes Layout mit 16 px weißem Rand (Nutzfläche 368×268), vier Farben (Schwarz, Weiß, Rot, Gelb) in zwei Themes (`rot` Standard, `gelb`; `PDC_PICPAK_THEME`), Tageskarte 3 + 3 und bis zu 2 Zeilen „Gerade dran“ (Spec 032), reine Darstellung; der Server zeichnet ein Paletten-PNG (`server/picpak.py`), die Web-UI zeigt eine Vorschau (Spec 014, 021) |

Ein Profil legt Größe, Bedienung und die Zahl der Listenzeilen in Layout-Karten fest, bei Bedarf auch ein eigenes Layout und eigene Farben (PicPak seit Spec 021: gemeinsam bleiben nur Tileset, Schrift und Kartenlogik; Schrift nur schwarz auf Weiß/Gelb oder weiß auf Rot/Schwarz, geprüft an jeder Textstelle); die Karte und ihre Daten sind für alle Profile gleich. Seit Spec 032 zeigen alle Profile je Liste fest 3 Einträge (Schwerpunkt `day.focus` aus Spec 026 ohne Wirkung); der Server behält weiter 7 je Liste, und jedes Profil zählt, was es nicht zeigt, zu „+n weitere“. Das Feld `day.now` („Gerade dran“) zeigt jedes Profil so weit, wie es Platz hat: PicPak 2, R1 1, Web 400×240 keine, der Playdate als letzte Zeile der Rückfall-`elements`; mit dem Abschnitt rücken die Zeilen auf 16 px zusammen. Zwei Renderer zeichnen dasselbe Profil (Web für die Vorschau, Python für das Bild); sie bleiben pixelgleich, weil beide in der CI dieselben Referenzbilder treffen müssen (`server/tests/fixtures/picpak/`). Weitere Adapter (Kurztext für die Brille, HTML für das Dashboard) und die Herabstufung je Geräteversion folgen mit Spec 004 und 006.

Antwort-Vorlagen: Jede Karte trägt nächste Schritte passend zum Kontext als `choices` (z. B. „Erinnere mich morgen“, „Erledigt“, „Später“), To-dos als `checklist`. Auswahl und Abhaken gehen als Interaktion an den Concierge zurück; Abhaken erscheint sofort als „vorgemerkt“.

Darstellung (Spec 012, ADR 34): Die Karte gehört dem Inhalt. `choices` und das Abhaken des fokussierten Checklisten-Eintrags sind **Aktionen**, die erst A als Overlay im 1-Bit-Stil einblendet (↑↓ wählen, A bestätigen, B schließen). Die Web-UI skaliert die Karte auf die größte freie 5:3-Fläche, ganzzahlig, wenn das höchstens 15 % Größe kostet, sonst stufenlos mit nächstem Nachbarn; der Rahmen ist ein dünner grauer Ring mit Schatten.

Layout-Karten (Spec 013, ADR 35, DSL 1.3): Für wiederkehrende Karten mit fester Gestalt (Tageskarte „Heute“, seit Spec 041 mit Abschluss am Abend statt eigener Ergebniskarte) liefert der Agent nur Daten (`layout` + `day`), der Server kürzt sie und rechnet den Kalender, der Renderer gestaltet. Damit sieht die Tageskarte immer gleich aus und der Agent muss keinen Platz planen. Ältere Clients bekommen dieselbe Karte mit Rückfall-`elements`; `v` bleibt 1.

**Abschluss als Ansicht** (Spec 041, ADR 77, DSL 1.9): Es gibt eine Übersichtskarte je Tag, `heute-T`. Der Abschluss am Abend ist keine eigene Karte, sondern eine Ansicht derselben Karte: Phase `abend` und `day.done`/`day.postponed` geliefert (auch leer). Die Regel steht einmal in `cards.is_closing` und gespiegelt in `render.js` (`isClosing`); Zeilen nach `closing_rows` (nächster Termin höchstens 1, Erledigt und Verschoben je 3, mit Termin je 2), damit die Zeilenzahl der Tageskarte gleich bleibt. Die Bedingung „geliefert“ verhindert, dass ab 17 Uhr (Phase nach der Uhr) die To-dos verschwinden, bevor der Concierge den Abschluss liefert. Der Bilderrahmen erzwingt zum Abschluss die Phase `abend` (`phase_at(force=True)`).

## Tilemap und Schrift als Assets

Grafik ist Daten, nicht Code (Spec 010). Tiles und Schrift liegen als Dateien im Playdate-Format unter `assets/`: Bildtabellen `<name>-table-<b>-<h>.png` (1 Bit, Zelle n ab 1, links nach rechts, oben nach unten) und für Schriften eine `.fnt`-Textdatei mit Zeichen und Breiten in Zellreihenfolge. Dieselben Dateien sollen Web-UI, Playdate (nativ über `imagetable` und `font`) und später die Brille nutzen.

- **Quelle der Wahrheit** ist die PNG; geändert wird im Pixel-Editor, geprüft mit `tools/tilemap/check.py` (auch in der CI), angesehen mit `preview.py`.
- **Farben**: gesetzt = deckend schwarz; weiß oder durchsichtig = leer. Die erzeugten Dateien sind 1-Bit-Graustufen mit durchsichtigem Weiß, damit der Playdate sie ohne Kasten über jeden Grund zeichnet.
- **Web**: Der Renderer lädt die Dateien nach der Anmeldung von `/concierge/gfx/…`, macht daraus Bitmasken und je Farbe einen Atlas und kopiert Zellen pixelgenau. Neue Versionen sind nach dem Neuladen sichtbar (ETag, `no-cache`), ohne Neustart des Servers.
- **Meta-Tiles**: Gruppen benachbarter Zellen, die zusammen gezeichnet werden, z. B. große Ziffern 2×3 Zellen (24×48 aus der fetten Schrift) und die Schrägkante des Datumsblocks 1×4 (Spec 013); beschrieben in `std.json` unter `meta`.
- **Invertieren** heißt immer Umfärben beim Zeichnen (Atlas je Farbe), nie eine eigene invertierte Schrift oder Tile-Kopie; so bleibt die Schrift bei zwei Varianten (normal, fett).
- **Text**: Monospace 8×16, Zeilenhöhe 18; `*fett*` = fette Variante, `_kursiv_` = unterstrichen; unbekannte Zeichen ohne Akzent oder als Ersatzzeichen.
- **Lizenz**: Startschrift aus Terminus Font (SIL OFL 1.1) mit eigenem Namen `pocket-8x16`, weil „Terminus Font“ ein reservierter Name ist; Lizenztext liegt neben den Dateien.

## Anpassbarkeit

| Erweiterungspunkt | Wo | Beispiel |
| --- | --- | --- |
| Neues Gerät | Ausgabe-Adapter im Gateway, Eintrag in der Registry | E-Ink-Display, andere Brille |
| Neues Tool | Im Broker anmelden, Regel setzen | Kalender, To-do-Dienst |
| Neuer Anwendungsfall | Subagent oder Skill im privaten Agent-Workspace | Haushaltsbuch, Lernplan |
| Neue Icons oder Glyphen | PNG unter `assets/` im Pixel-Editor ändern, `tools/tilemap/check.py` | eigenes Icon in Zelle 23 |
| Andere Transkription | Provider-Konfiguration (`PDC_STT`, `server/stt.py`) | Whisper lokal, Voxtral |
| Weitere Instanz | Pulumi-Stack mit eigenen Parametern | getrennte Instanzen |

## Rollen und Sitzungen

Der Agent läuft als mehrere Rollen in getrennten Claude-Code-Sitzungen, jede mit eigenem Arbeitsverzeichnis, eigener `CLAUDE.md` und eigener Inbox. Rollen kommunizieren nur über Inboxen. systemd und tmux halten die Sitzungen am Laufen und setzen sie nach einem Neustart fort. Details: [`rollen.md`](../rollen.md).

| Rollentyp | Aufgabe | Zugänge |
| --- | --- | --- |
| Concierge | Annehmen, ordnen, verteilen, Lagebild, Ausgaben für Geräte | keine externen |
| Bauen | Software-Projekte in Git-Repos, mehrere gleichzeitig; baut auch Pocket Concierge weiter | `git`/`gh`; nach der Umstellung über den Broker ohne Token (Spec 022), vorher mit fine-grained PAT für freigegebene Repos |
| Wissen | Notizen aufnehmen, verknüpfen, verdichten, wiederfinden | Git-Zugang zum Notiz-Repo |
| Allgemein | frei beschreibbar | nach Bedarf |

Rollennamen wählt jede Instanz selbst (`POCKET_CONCIERGE_ROLES`), den Typ legt `POCKET_CONCIERGE_ROLE_TYPES` fest. Der Nutzer spricht unterwegs mit dem Concierge und für gezielte Arbeit direkt mit einer Rolle.

Das Bild zeigt, warum Rollen über Inboxen statt direkt miteinander reden: Der Concierge bleibt die Stelle, die verteilt und zusammenführt; nur für gezielte Arbeit spricht der Nutzer direkt mit einer Rolle.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(n, "Nutzer")
Container(c, "Concierge", "Rolle", "annehmen, ordnen, verteilen")
Container(b, "Bau-Rolle", "Rolle", "Software-Projekte")
Container(w, "Wissens-Rolle", "Rolle", "Notizen")
ContainerDb(gh, "GitHub-Repos", "")
ContainerDb(nr, "Notiz-Repo", "")
Rel_D(n, c, "unterwegs")
Rel_D(n, b, "gezielte Arbeit")
Rel_D(c, b, "Inbox")
Rel_D(c, w, "Inbox")
Rel_U(b, c, "Ergebnis")
Rel_U(w, c, "Ergebnis")
Rel_R(b, w, "Frage")
Rel_D(b, gh, "")
Rel_D(w, nr, "")
@enduml
```

## Gedächtnis

Jede Rolle hält ihr Wissen in Dateien in ihrem Arbeitsverzeichnis, nicht nur im Gesprächsverlauf. Der Concierge führt `ich.md` (über den Nutzer), `todos.md`, `lagebild.md` und ein Tagebuch. Sein Verzeichnis ist ein **eigenes privates Git-Repo**, das er selbst committet und pusht – nach größeren Änderungen und spätestens in der Nachtwartung. So gibt es Verlauf und eine Sicherung außerhalb des Servers. Was nur lokal bleiben soll, liegt in `lokal/` und wird nie committet. Persönliche Inhalte liegen nie im öffentlichen Pocket-Concierge-Repo.

**To-dos und Erinnerungen** (Spec 005, Spec 009): `todos.md` ist die einzige Quelle der Wahrheit für Vorhaben, es gibt keine To-do-App und keinen To-do-Dienst. Eine Erinnerung ist nur der Wecker dazu (Zeitpunkt, kurzer Text, optional Verweis auf das To-do), weil das Modell nicht von selbst aufwacht. Ein Timer außerhalb des Modells legt fällige Erinnerungen als dringenden Auftrag in die Inbox; bei Quota-Pause oder ohne Übernahme nach 10 Minuten schickt er selbst eine Karte. Antworten auf Erinnerungskarten wirken ohne Modell; der Concierge zieht `todos.md` danach nach.

## Zeitzone

Der Server läuft in UTC, der Nutzer denkt in Ortszeit. Alle Zeitangaben des Nutzers und der Rollen (Erinnerungen) gelten in `POCKET_CONCIERGE_TZ` (Standard `Europe/Berlin`); gespeichert wird ein eindeutiger Zeitpunkt (Epoch) plus die geplante Ortszeit, damit Wiederholungen über Sommerzeit-Umstellungen bei derselben Uhrzeit bleiben. Zeitangaben in einer Sommerzeit-Lücke gelten um die Länge der Lücke später. Die Uhrzeiten des Wartungsfensters (Spec 001) sind weiterhin Serverzeit.

## Audioformat (Playdate)

- Aufnahme: 44,1 kHz, 8 Bit mono im Playdate-Sample.
- Upload: jedes 5. Sample, also ca. 8,8 kHz, 8 Bit unsigned, roh (ca. 8,8 KB/s).
- Chunkgröße: 8 KB.
- Server: wandelt zu 16-Bit-WAV, Whisper rechnet auf 16 kHz um.
- Später optional: Tiefpass vor dem Downsampling und IMA-ADPCM in C.

## Eine Ansicht mit Interaktionsfenster (Spec 033)

Interaktive Geräte zeigen nur eine Karte, die Übersichtskarte (neueste Tageskarte, abends mit Abschluss, Spec 041). Alles andere – Quittungen, Antworten, Fragen, Fehler, Auswahl – erscheint nacheinander in einem Fenster darüber; B bzw. eine Auswahl schließt es, danach ist man wieder auf der Übersichtskarte. Die Regel liegt nur in der Darstellung; Server und Kartenverteiler liefern Karten wie bisher. Web zuerst, Playdate und R1 folgen.

## Ausgangspuffer der Clients (Spec 031)

Jede Aufnahme bekommt beim Aufnehmen eine ID und landet zuerst im Ausgangspuffer des Clients (Web: IndexedDB; Playdate und R1 mit Spec 028). Ein Hintergrund-Worker sendet sie in Chunks, älteste zuerst, mit Backoff bis 5 Minuten und sofort, sobald wieder Netz da ist; die Bedienung blockiert nie, die Fußzeile zeigt Bytes und wartende Aufnahmen. Der Server erkennt Wiederholungen an der ID (Chunks idempotent, `GET /rec/{id}` mit vorhandenen Chunks, doppeltes `done` → `already`), in beiden Weichen der Eingangs-Queue.

## Agent-Anweisung

Der System-Prompt liegt nicht im Repo, sondern in einer Datei, auf die `PDC_AGENT_PROMPT` zeigt. Eine Beispielanweisung liegt in `server/agent_prompt.example.md`.

## Zugang und Rechte

> **Stand: Gesamtdurchgang 2026-11-30.** Quellen: [Spec 005](../../specs/005-rechte-broker/spec.md) mit Korrektur und Erratum, [008](../../specs/008-zugang-von-aussen/spec.md), [011](../../specs/011-frontdoor/spec.md), [015](../../specs/015-frontdoor-github-login/spec.md) mit Nachtrag, [016](../../specs/016-haertung-h1/spec.md) mit Korrektur, [017](../../specs/017-web-konten/spec.md), [018](../../specs/018-broker-oeffentlich/spec.md), [022](../../specs/022-github-ueber-broker/spec.md). Anleitungen: [Broker](../anleitung-broker.md), [GitHub-Login](../anleitung-github-login.md), [GitHub über den Broker](../anleitung-github-broker.md), [Härtung](../anleitung-haertung.md). Entscheidungen: ADR 37–52, 58, 61 (Kapitel 9). Abläufe: Kapitel 6, Abläufe 9–13. Restrisiken: Kapitel 11 und [unten](#restrisiken-im-überblick).

**Das Konzept in fünf Sätzen.** (1) Es gibt genau zwei Zonen, und welche gilt, bezeugt nur `tailscaled`: Tailnet (Tailscale-Identität) oder öffentlich (Funnel). (2) Im Tailnet reicht die Tailscale-Identität aus der Allowlist für alles, auch für den Broker; von außen gibt es nur GitHub-OAuth mit 2FA, kein Passwort, keine Passkeys. (3) Keine Seite und kein Asset ist je ohne Anmeldung erreichbar; jede Seite hat eine bewusst gesetzte Zone, und Gäste sehen nur ihre Seiten. (4) Geheimnisse liegen nur in OpenBao hinter dem Broker; Rollen benutzen sie stellvertretend nach Freigabe, und GitHub ist eine Fähigkeit, kein Token. (5) root-Arbeit läuft mit H1 nur über einen Katalog mit Hash-Bindung; H1 lässt sich erst einschalten, wenn die Tailnet-Zone lokal nicht mehr fälschbar ist.

**Was gebaut ist, was standardmäßig aus ist, was nur geplant ist:**

| Baustein | Stand | Schalter (Standard) |
| --- | --- | --- |
| Zonen Tailnet und öffentlich, Prüfung vor jeder Seite (Frontdoor, `/auth/check`) | gebaut, an | `POCKET_CONCIERGE_FRONTDOOR` (1) |
| Öffentlicher Eingang über Funnel auf 8443 | gebaut, aus | `POCKET_CONCIERGE_SERVER_FUNNEL` (0); ohne gültige GitHub-Werte zu |
| Gemeinsamer Eingang auf 443 (Zone aus Kopfzeilen) | gebaut, aus | `POCKET_CONCIERGE_SERVER_FUNNEL_PORT` (8443) |
| GitHub-OAuth mit 2FA, Konten-Allowlist, Seitenrechte | gebaut, an, sobald der Dienst-Zugang `github-oauth` ausgeliefert ist | – |
| Seitenzonen `public`, `owner-only`, `tailnet-only` | gebaut, Standard `public` | `pocket-site zone` |
| `/broker/` von außen für den Eigentümer, Ändern ohne Step-up (Spec 034; mit H1 nur ansehen) | gebaut, an | `POCKET_FRONTDOOR_BROKER_PUBLIC` (1) |
| Rechte-Broker vor OpenBao (Anfragen, Freigaben, HTTP- und Dienst-Zugänge, Protokoll) | gebaut, an | `POCKET_CONCIERGE_BROKER` (1) |
| GitHub über den Broker (`gh.sock`, Git-Gateway) | gebaut, Weg ungenutzt bis zur Umstellung | `pocket-github-mode` (`direkt`) |
| Härtung H1 mit `pocket-privd` und `pocket-update` mit Freigabe | gebaut, aus, derzeit nicht einschaltbar | `POCKET_CONCIERGE_HARDENING` (0) |
| Nicht fälschbare Tailnet-Zone (`tailscale serve` auf Unix-Socket) | **nicht gebaut** (nur die Prüfung) | – |
| Eigene Kennung für pocket-server (H1b) | **offen** | – |
| Step-up von außen für `/karten/` und `/eingang/` | **entfällt** (Spec 040, ADR 75: der Eigentümer darf von außen alles, mit H1 auf `/karten/` nur mindern; Eingang: von außen schreibbar oder nur lesbar) | `PQE_UI_PUBLIC_WRITE` (1) |
| Broker als MCP-Server, Bestätigung je Aufruf über Karten | **geplant** | – |
| GitHub App als Token-Quelle | **vertagt** (Spec 022, Phase 7) | – |

### Überblick: drei Fragen, drei Stellen

| Frage | Wer entscheidet | Grundlage |
| --- | --- | --- |
| Woher kommt die Anfrage (Zone)? | `tailscaled`, Frontdoor, pocket-server, jeweils nur herabstufend | Eingang (Port bzw. Socket) und Kopfzeilen, die nur `tailscaled` setzt |
| Wer ist es? | Tailnet: pocket-server (Tailscale-Login aus `PDC_ALLOWED_LOGINS`); öffentlich: pocket-server nach GitHub-OAuth (Konto-ID aus der Kontenliste) | Tailscale-Identität bzw. numerische GitHub-Konto-ID mit 2FA |
| Was darf er? | Seiten: `/auth/check` (Seitenrechte je Konto). Geheimnisse: Broker (Freigaben). root: Broker plus `pocket-privd` (nur mit H1) | Allowlist, Kontenliste, Freigaben, Katalog |

Das Bild zeigt, warum jede Frage an genau einer Stelle entschieden wird: `tailscaled` und die Frontdoor bestimmen die Zone, pocket-server prüft Identität und Seitenrechte, der Broker allein entscheidet über Geheimnisse und (mit H1) root.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(bt, "Browser im Tailnet")
Person(bi, "Browser im Internet")
System_Boundary(srv, "Server") {
  Container(td, "tailscaled", "", "setzt Identität oder Funnel-Kennung")
  Container(fd, "Frontdoor", "nginx", "Zone, Prüfung vor jeder Seite")
  Container(ps, "pocket-server", "", "Identität, Seitenrechte")
  Container(br, "pocket-broker", "", "Geheimnisse, Freigaben")
  Container(r, "Rollen", "")
  ContainerDb(ob, "OpenBao", "", "versiegelt nach Neustart")
  Container(pv, "pocket-privd", "root, nur mit H1")
}
System_Ext(gh, "GitHub OAuth", "nur öffentlich")
Rel_D(bt, td, "WireGuard")
Rel_D(bi, td, "Funnel")
Rel_D(td, fd, "")
Rel_D(fd, ps, "/auth/check")
Rel_D(fd, br, "/broker/")
Rel_D(ps, gh, "OAuth")
Rel_U(r, br, "role.sock")
Rel_D(br, ob, "AppRole")
Rel_D(br, pv, "render, execute")
Rel_L(br, ps, "Spool")
@enduml
```

### Zonen und ihre Erkennung

| Zone | Weg | Erreichbar |
| --- | --- | --- |
| **tailnet** | `tailscale serve` 443 → Frontdoor `127.0.0.1:8080` → pocket-server `127.0.0.1:8000` | Web-UI, alle Seiten (auch „nur Tailnet“), `/broker/`, Geräte-API (Gerätetoken) |
| **public** | `tailscale funnel` 8443 → Frontdoor `127.0.0.1:8081` → pocket-server `127.0.0.1:8001` (gemeinsamer Eingang: Funnel 443, siehe unten) | immer erst nach GitHub-Login: Startseite, `/concierge/`, Seiten der Zonen `public` und `owner-only`, `/broker/` (nur Eigentümer, Spec 018); offen nur `/login`, `/auth/*` der Anmeldung und der Rückruf von GitHub. Sonst 404: Seiten `tailnet-only`, Geräte-API (außer mit beiden Schaltern für Geräte von außen: dann mit Geräteschlüssel, dazu die Gerätecode-Kopplung, ADR 66, 72), `/internal`, `/health`, `/inbox` |
| **lokal** | direkt an pocket-server über `127.0.0.1` (SSH-Tunnel) | `/internal/*`, `/health`, Notzugang `/auth/emergency`; die Frontdoor gibt diese Pfade nie weiter (404) |

Jede Stufe darf eine Anfrage nur **herabstufen**, nie hochstufen. Im Zweifel gilt „öffentlich“.

1. **`tailscaled`** löscht eingehende Kopfzeilen `Tailscale-*` (auch Schreibweisen mit `_`) und setzt selbst `Tailscale-User-Login` (Serve, Tailnet) bzw. `Tailscale-Funnel-Request` (Funnel). Von außen lässt sich keine dieser Kopfzeilen setzen.
2. **Frontdoor, getrennte Eingänge (Standard):** Die Zone hängt am Listener. Der Block an 8080 spricht nur mit dem Tailnet-Socket von pocket-server, der an 8081 nur mit dem öffentlichen. nginx setzt `X-PDC-Zone` selbst (überschreibt Werte von außen) und entfernt öffentlich `Tailscale-User-*`.
3. **Frontdoor, gemeinsamer Eingang (Schalter, siehe unten):** Ein Verteiler an 8080 bestimmt die Zone aus den Kopfzeilen von `tailscaled`: Funnel-Kennung gesetzt → öffentlich; sonst Tailscale-Login nicht leer → Tailnet; sonst öffentlich. Er leitet an die unveränderten Zonen-Blöcke an Unix-Sockets (`tailnet.sock`, `public.sock`) und gibt die Identitäts-Kopfzeilen nur in der Zone Tailnet weiter; `underscores_in_headers off`.
4. **pocket-server** (`entrance_of`): Öffentlicher Socket-Port, `Tailscale-Funnel-Request` oder `X-PDC-Zone: public` machen eine Anfrage **immer** öffentlich; dort werden `Tailscale-User-*` entfernt. Tailnet gilt nur mit `Tailscale-User-Login` aus `PDC_ALLOWED_LOGINS`; leere Liste sperrt alles (fail-closed), ein fremder Login bekommt 403.
5. **Broker:** Mit `X-PDC-Zone: tailnet` nur mit einem Login aus `PKB_ALLOWED_LOGINS` (von `setup-host.sh` aus `PDC_ALLOWED_LOGINS` übernommen), sonst 403. Mit `X-PDC-Zone: public` (Spec 018) hat die Frontdoor die GitHub-Sitzung des Eigentümers schon geprüft (`owner-only`); seit Spec 034 darf er dort auch ändern (mit H1 nur lesen); Akteur ist der Eigentümer aus der eigenen Kontenliste. Ein mitgeschickter `Tailscale-User-Login` oder `X-PDC-Actor` zählt öffentlich nicht (die Frontdoor leert den Tailscale-Login ohnehin). Andere Zonenwerte: 404. Mit `POCKET_FRONTDOOR_BROKER_PUBLIC=0` kennt die öffentliche Konfiguration `/broker/` gar nicht.

**Grenze: lokal fälschbar.** Frontdoor-Listener und pocket-server lauschen auf TCP an `127.0.0.1`. Jeder Prozess auf dem Server, also jede Rolle, kann dort selbst `Tailscale-User-Login` setzen und gilt dann als Nutzer im Tailnet, mit allen Rechten bis hin zu `/broker/` (ADR 47). Von außen ist das nicht möglich. Ohne H1 ändert es nichts, weil Rollen ohnehin root werden können. Mit H1 ist es die wichtigste Lücke; deshalb ist eine **nicht fälschbare Tailnet-Zone** Vorbedingung für H1 (ADR 48, **nicht gebaut**): `tailscale serve` zeigt auf einen Unix-Socket der Frontdoor (`unix:/pfad`), den nur `tailscaled` und nginx öffnen dürfen. `hardening_zone_problems` prüft das; solange ein Tailnet-Handler auf einen TCP-Port zeigt, lässt sich H1 nicht einschalten.

### Übergang 8443 → 443

Funnel kann nur die Ports 443, 8443 und 10000, und ein Port hat nur einen Handler. Standard sind deshalb **getrennte Eingänge**: Serve auf 443 (Tailnet), Funnel auf 8443 (öffentlich, Adresse `https://<maschine>.<tailnet>.ts.net:8443/`).

| Schritt | Was passiert |
| --- | --- |
| Voraussetzungen | Funnel an (`POCKET_CONCIERGE_SERVER_FUNNEL=1`, HTTPS-Zertifikate, Knotenattribut `funnel`), Frontdoor aktiv, gültige GitHub-Werte vom Broker, **Probe-Anmeldung vermerkt** (erste erfolgreiche GitHub-Anmeldung über 8443, dauerhaft in SQLite, `/health` → `web.github.probed`). `sudo pocket-web-login check` zeigt den Stand |
| Schalter | `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443` in `pocket-concierge.env`, dann `sudo pocket-update` |
| `setup-host.sh` | prüft die Voraussetzungen; fehlt etwas: Warnung „auf 443 verweigert“, alles bleibt bei 8443. Sonst Frontdoor mit `frontdoor.py --entrance shared` (Kennzeichen `# pdc-entry: shared`), `nginx -t`, Reload; erst danach Funnel 443 → Verteiler 8080; alter Funnel auf 8443 wird abgebaut. Rückruf-Basis `PDC_WEB_ORIGIN` (Datei `web-origin.env`) wird die Adresse ohne Port |
| Schutz | `funnel_risky` hält an, wenn Funnel auf einen Port von pocket-server zeigt oder auf 8080 ohne Kennzeichen in der aktiven Konfiguration. pocket-server prüft den Eingang weiter selbst (zweite Linie) |
| Nutzer | Rückruf-URL der OAuth App auf die Adresse ohne Port ändern |
| Rückweg | Schalter entfernen (oder 8443), `sudo pocket-update`: getrennte Eingänge, Funnel wieder auf 8443, Rückruf-URL zurück |

Ohne gültige GitHub-Werte bleibt Funnel auf 8443 stehen, der öffentliche Eingang ist aber zu (siehe unten). So bleibt die Rückruf-Adresse stabil.

### Anmeldung je Zone

| Zone | Anmeldung | Sitzung | CSRF |
| --- | --- | --- | --- |
| tailnet | **keine**: Tailscale-Login aus `PDC_ALLOWED_LOGINS` reicht für alle Seiten und `/broker/`; `/auth/check` antwortet 204 ohne Web-Sitzung. Der Tailscale-Login läuft selbst über GitHub | keine Web-Sitzung (alte Tailnet-Cookies werden ignoriert, Abmelden wirkt nicht) | Token per HMAC an die Identität gebunden (Schlüssel in SQLite) |
| public | **nur GitHub-OAuth** (siehe unten). Ohne gültige GitHub-Werte ist der Eingang zu: 404 für alles außer `/login` („nicht eingerichtet“), `/auth/methods`, Skript und Stil der Anmeldeseite; `/auth/check` 401 | Cookie `__Host-pdc-pub`, 7 Tage fest, gebunden an das Konto | Token aus der Sitzung |
| lokal | Notzugang: `sudo pocket-web-login emergency` erzeugt einen Einmal-Link (nur SHA-256 gespeichert, 10 Minuten, einmal), nutzbar nur über einen SSH-Tunnel direkt auf pocket-server | Cookie `__Host-pdc-local`, 12 Stunden, gilt als Eigentümer | Token aus der Sitzung |

**GitHub-OAuth (öffentlich):** OAuth App mit Scope `read:user`; `state` und PKCE (`S256`) serverseitig an ein Cookie `__Host-pdc-oauth` gebunden (10 Minuten, einmal, an die Zone); `redirect_uri` aus `PDC_WEB_ORIGIN`, nie aus `Host`; nach dem Rückruf `GET /user`, dann wird das Token sofort widerrufen, nie gespeichert oder protokolliert. Zugelassen ist nur eine **numerische Konto-ID** aus der Kontenliste, und `two_factor_authentication` muss `true` sein (fehlt das Feld: immer abgelehnt; nur `PDC_GITHUB_REQUIRE_2FA=0` im Dienst-Zugang ließe ein ausdrückliches `false` zu, Standard ist 1). Rücksprungziele nur eigene Pfade. Nach dem Rückruf leitet eine kleine Seite der eigenen Herkunft weiter, damit das Cookie mit `SameSite=Strict` mitkommt.

**Frische-Grenzen:** Ein Anmeldeversuch (state, PKCE-Verifier) gilt höchstens 10 Minuten und nur einmal; die GitHub-Sitzung 7 Tage fest (kein Verlängern); der Notzugang-Link 10 Minuten, seine Sitzung 12 Stunden. Einen Step-up des Brokers gibt es seit Spec 034 nicht mehr. GitHub selbst fragt bei einer schon erlaubten App nicht erneut nach dem Passwort; „frisch“ heißt deshalb „aktuelle GitHub-Browsersitzung mit 2FA“, nicht „neue Passworteingabe“ (Kapitel 11).

**Eine Callback-URL für alles:** Die OAuth App kennt genau eine Rückruf-Adresse, `<PDC_WEB_ORIGIN>/auth/github/callback`. Sie gehört allein dem Login bei pocket-server. Bis Spec 034 teilte der Step-up des Brokers sie (Weiche am `state` mit `brk.`, ADR 52); das ist entfallen (ADR 70).

**Sitzungen:** Cookies `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/` (gilt für alle Seiten der Zone, Abmelden für alle). Serverseitig in SQLite nur der SHA-256 des Geheimnisses. Jede GitHub-Sitzung trägt das Kennzeichen `SHA-256("github:<id>")`; fehlt das Konto in der aktuellen Liste, ist sie ungültig. Widerruf: Abmelden, `sudo pocket-web-login logout-all`, `PDC_WEB_SESSIONS_NOT_BEFORE`.

**CSRF:** `Sec-Fetch-Site` bzw. `Origin` müssen passen, dazu die Kopfzeile `X-PDC-CSRF`. Für Seiten hinter der Frontdoor prüft `/auth/check` verändernde Anfragen anhand von `X-Original-Method` und der Herkunft.

**Bremse:** je Quelle (öffentlich die von Tailscale gemeldete Absenderadresse aus `X-Forwarded-For`, IPv6 je /64) und gesamt, für Fehlversuche bei Rückruf und Notzugang; Sperre verdoppelt sich bis 24 h. Seit es kein Passwort mehr gibt, ist sie zweite Linie; das Raten verhindert GitHub. Protokoll ohne Code, Token oder Cookie.

**Nicht mehr vorhanden:** Web-Passwort (`POST /auth/login` 410, `PDC_WEB_PASSWORD_HASH` und `PDC_WEB_LOGIN_MODE` ignoriert, alte Passwort-Sitzungen gelöscht, `pocket-web-password` abgekündigt; ADR 50), Passkeys (ADR 49), Step-up über pocket-server (ADR 46, ersetzt durch ADR 47) und der eigene Step-up des Brokers von außen (Spec 018, ADR 52, entfallen mit ADR 70).

### Konten-Allowlist und Seitenrechte (Spec 017)

> **Stand:** gebaut (Kontenliste lesen, Bindung je Konto, Seitenrechte in `/auth/check`, gefilterte Startseite, Broker-Seite „Webseite: GitHub-Konten“, `$pdc_site` in der Frontdoor). Ohne Kontenliste gilt `PDC_GITHUB_ALLOWED_ID` als einziges Konto (Eigentümer).

- **Liste im Broker:** Abschnitt „Webseite: GitHub-Konten“ auf `/broker/`. Schlüssel ist die **numerische Konto-ID**; der Login dient nur der Anzeige und wird beim Hinzufügen über `https://api.github.com/users/<login>` aufgelöst (ohne Token, nur `id` und `login`). Höchstens 50 Konten.
- **Eigentümer:** genau ein Konto, immer alle Seiten, nicht entfernbar, übertragbar. Damit ist auch das letzte Konto geschützt. `/broker/` und Seiten der Zone `owner-only` gehören nur dem Eigentümer, auch von außen. Notzugang zählt als Eigentümer.
- **Seiten je Konto:** „alle“ oder eine Auswahl von Seitennamen (`concierge` und Namen aus `sites.d`, nie `broker`).
- **Änderungen** gehen im Tailnet direkt (ADR 47), von außen mit der GitHub-Sitzung des Eigentümers (ADR 70; mit H1 nur im Tailnet); jede steht im Protokoll (`webkonto-hinzugefügt`, `-entfernt`, `-seiten`, `-eigentümer`, `-übernommen`) und als Hinweis an den Concierge.
- **Auslieferung:** als Credential-Datei `github-accounts` (JSON, 0600) neben `github-oauth` unter `/etc/pocket-concierge/credentials/pocket-server/`, über denselben Spool. Die Liste ist kein Geheimnis und braucht keinen entsperrten Tresor. pocket-server liest sie bei Änderung neu; entfernte Konten verlieren sofort ihre Sitzungen. Fehlt die Datei: Rückfall auf `PDC_GITHUB_ALLOWED_ID`. Ist sie kaputt, leer oder für Gruppe bzw. Andere lesbar: GitHub-Anmeldung aus (fail-closed).
- **Prüfung je Anfrage:** nginx setzt je `location` den Seitennamen (`$pdc_site`) und reicht ihn als `X-PDC-Site` an `/auth/check`. pocket-server nimmt zusätzlich den Namen aus `X-Original-URI` (dekodiert, normalisiert). **Beide** müssen für das Konto erlaubt sein, sonst 403; eine falsche Kopfzeile kann so nur verbieten, nie erlauben. Die Startseite zeigt nur erlaubte Seiten.
- **2FA-Pflicht** gilt für alle Konten (gleiche Prüfung wie oben).

### Frontdoor

Alle Webseiten liegen unter Unterpfaden einer Adresse hinter einer eigenen nginx-Instanz ([Spec 011](../../specs/011-frontdoor/spec.md)). Vor jeder Seite fragt nginx per `auth_request` `/auth/check`; ohne 2xx wird nichts ausgeliefert (fail-closed, auch wenn pocket-server nicht läuft). Lokale Dienste bekommen die Sitzungs-Cookies nicht; verändernde Anfragen an sie nur aus derselben Herkunft. Statische Seiten: nur GET/HEAD, ohne Verzeichnisliste, ohne Dotfiles, ohne Symlinks unterhalb des Ordners, Ziel nur unterhalb des Homes des Pocket-Benutzers und nicht in versteckten Ordnern; `Cache-Control: private, no-cache`, `index.html` `no-store`. Kopfzeilen: `nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`/`frame-ancestors 'none'`, öffentlich HSTS. Protokoll ohne Query-String, Cookies und Adressen. `/broker/` geht im Tailnet-Block und (Spec 018, abschaltbar) im öffentlichen Block an den Web-Socket des Brokers (Body nur im Speicher), öffentlich mit `X-PDC-Site-Zone owner-only`. Alle Seiten teilen sich eine Herkunft (Kapitel 11).

### Seitenzonen und Grundsatz „keine Seite ohne Anmeldung“ (Spec 018)

**Grundsatz:** Keine Seite ist je ohne Anmeldung erreichbar, auch keine Assets. Im Tailnet zählt die Tailscale-Identität, von außen der GitHub-Login. Jede `location` einer Seite und von `/concierge/` hat `auth_request`; offen sind nur die Anmeldeseite (`/login`, Skript, Stil, `/auth/methods`) und der Rückruf von GitHub, der selbst prüft. Der Integrationstest fragt jede Seite aus `sites.json` mit Unterpfaden und Assets sowie `/concierge/`- und `/broker/`-Dateien ohne Sitzung ab und erwartet 401, Weiterleitung oder 404, an beiden Eingängen.

**Zone einer Seite** ist ein bewusst gesetztes Attribut (`ZONE=` in `sites.d/<name>.conf`, `pocket-site add … --zone`, `pocket-site zone <name> <zone>`), Standard `public` (ADR 52, Nachtrag 30.11.2026): Alle Seiten sind für den angemeldeten Nutzer auch über den öffentlichen Eingang mit GitHub-Login erreichbar. `tailnet-only` bleibt technisch erhalten, ist aber normalerweise nicht nötig und nur eine bewusste Ausnahme. Unabhängig von Zonen bleiben öffentlich 404: Geräte-API, `/internal/*`, `/health`, `/inbox`; `/broker/` bleibt `owner-only`.

| Zone | Etikett für Menschen | Tailnet | von außen | Startseite von außen |
| --- | --- | --- | --- | --- |
| `public` | „auch von außen (GitHub-Login)“ | ja | GitHub-Login, Seitenrechte je Konto | verlinkt (wenn erlaubt) |
| `owner-only` | „auch von außen (nur Eigentümer)“ | ja | nur Eigentümerkonto: nginx setzt `$pdc_site_zone owner-only`, `/auth/check` prüft `X-PDC-Site-Zone` | verlinkt nur für den Eigentümer |
| `tailnet-only` (Ausnahme) | „nur im Tailnet“ | ja | keine `location`, 404 | grau, ohne Link |

Die internen Namen bleiben in Dateien und Kopfzeilen; Startseite, `pocket-site list` und `pocket-status` zeigen die Etiketten („öffentlich“ klang nach „ohne Login“). `/broker/` ist fest `owner-only` (auch im Code von pocket-server, falls eine alte Frontdoor-Konfiguration `X-PDC-Site-Zone` nicht setzt). `X-PDC-Site-Zone` überschreibt nginx in der Unteranfrage; ein Wert von außen kommt nie an.

**Warum nicht „jede Nicht-Geräte-Seite öffentlich“:** Eine Upstream-Seite kann eine API ohne eigene Anmeldung sein, die nur für das Tailnet gedacht war; „von außen“ heißt Internet. Deshalb kann der Mensch eine solche Seite bewusst auf `tailnet-only` setzen (Umstellen macht der Nutzer selbst); der Standard ist `public`.

### Rechte-Broker von außen (Spec 018, 034)

| Schritt | Umsetzung |
| --- | --- |
| Zugang | GitHub-Sitzung des Eigentümers bei pocket-server (Frontdoor, `owner-only` an `/auth/check`, Login mit 2FA); Gäste 403, Startseite zeigt ihnen den Broker nicht |
| Ändern | seit Spec 034 ohne Step-up: gültige Broker-Sitzung (`__Host-pkb`) und CSRF-Token genügen, die Frontdoor prüft zusätzlich die Herkunft |
| Akteur | `github:<login>` des Eigentümers aus der eigenen Kontenliste (Spec 017), sonst `github:eigentuemer`; keine Kopfzeile bestimmt ihn |
| Mit H1 | von außen nur ansehen (403 `tailnet_only`), weil die Sitzung von pocket-server stammt, dessen Kennung die Rollen teilen (ADR 48) |
| Tailnet | unverändert: volle Rechte, Akteur `tailnet:<login>` |

Bis 2026-12-01 verlangte der Broker von außen für jede Änderung einen eigenen OAuth-Ablauf (PKCE, Rückruf mit `state=brk.…`, 5 Minuten, ADR 52). Der Nutzer hat ihn gestrichen (ADR 70): Er war ein zweiter GitHub-Durchlauf im selben Browser und bewies keine neue Passworteingabe. Code, Weiche in der Frontdoor und die Kopie der OAuth-Werte im Broker sind entfernt.

### Rechte-Broker

**Ziel:** Geheimnisse nur benutzen, nicht sehen. Rollen bitten mit Zweck um Zugang, der Nutzer gibt frei, der Broker führt aus. Klartext erreicht nie eine Rolle, einen Chat, eine Inbox oder ein Protokoll.

| Teil | Umsetzung |
| --- | --- |
| Dienste und Kennungen | `pocket-broker` (Systemnutzer `pocket-broker`, Daten in `/var/lib/pocket-broker`, 0700) vor **OpenBao** (Kennung `openbao`, nur `/run/openbao/openbao.sock`, Gruppe `pocket-broker`, 0660, kein TCP, keine UI, `PrivateNetwork`, Speicher `pebbledb`). Installation nur mit gültiger GPG-Signatur und festgelegter SHA-256 |
| Sockets des Brokers | `web.sock` für die Frontdoor (`/broker/`; mit H1 nur aus der cgroup `pocket-frontdoor.service`), `role.sock` (0666) für Rollen und Dienste: Identität `rolle:<name>` bzw. `dienst:<unit>` aus `SO_PEERCRED` und cgroup, nie aus einer Angabe des Aufrufers. Dienste mit eigener Unit bekommen so eine eigene Identität und eigene Freigaben, z. B. `dienst:pocket-frame-push` (Spec 020, ADR 53) und `dienst:pocket-server` für Voxtral (Spec 029, ADR 67; Freigabe „benutzen“ für den Zugang `mistral`, daneben die Auslieferung von `github-oauth`) |
| Tresor | Shamir **1 von 1**; nach jedem Start von OpenBao versiegelt. Der Unseal-Schlüssel liegt nur beim Nutzer (Passwortmanager und Papier), wird bei der Einrichtung genau einmal angezeigt (`no-store`) und nie gespeichert. Werte in KV v2 unter `pocket/` |
| Anmeldung des Brokers | AppRole mit Policy nur auf `pocket/`. `role_id` und `secret_id` liegen als verschlüsseltes systemd-Credential in `/etc/credstore.encrypted/` (vom root-Spool mit `systemd-creds` verschlüsselt, per `ImportCredential=` geladen). Token 1 h, nur im Speicher. Das Root-Token wird nur bei der Einrichtung benutzt und dann widerrufen |
| Entsperren nach Neustart | Broker erkennt „versiegelt“, Hinweis über den Spool an den Concierge (einmal je Boot bzw. Episode), Karte „Broker entsperren“. Der Nutzer fügt auf `/broker/` im Tailnet den Schlüssel ein; der Broker reicht ihn an `sys/unseal` durch und meldet sich danach per AppRole an. Bremse: 5 Fehlversuche in 15 Minuten, dann 15 Minuten Pause. Bis dahin scheitert jede Nutzung sofort mit `sealed` (Exit-Code 75), mit `--wait` höchstens 30 Minuten Warten |
| HTTP-Zugang („benutzen“) | Geheimnis mit gebundener Basis-URL (nur `https://`), Methoden und Pfadmustern, Kopfzeilen-Schablone (`Authorization: Bearer {secret}`) und nicht geheimen Attributen. Die Rolle ruft `pocket-secret http <name> <methode> <pfad>`; der Broker prüft Freigabe, Ziel, Grenzen und Rate, setzt den Wert ein, folgt keinen Weiterleitungen und entfernt Wert, Kodierungen davon und Token-Präfixe aus der Antwort |
| Dienst-Zugang („ausliefern“) | Für Systemdienste, die Zugangsdaten selbst brauchen, z. B. `github-oauth` für pocket-server. Einziger Weg, auf dem Klartext den Broker verlässt: als Credential-Datei 0600 für genau einen Dienstnutzer aus `PKB_DELIVER_TARGETS`, geschrieben vom root-Spool; Entziehen oder Löschen entfernt die Datei. Nie an Rollen. Die Datei bleibt auch bei versiegeltem Tresor erhalten |
| Anfrage | `pocket-secret request <geheimnis> --zweck "…" --dauer 30d` über `role.sock`; höchstens 10 offene Anfragen, verfallen nach 7 Tagen; Hinweis an den Concierge ohne Geheimnis, Zweck als Angabe der Rolle gekennzeichnet |
| Freigabe | auf `/broker/` je Identität, Geheimnis, Nutzungsart und Dauer (1 h, 1 Tag, 7 Tage, 30 Tage, bis Widerruf); auch direkt ohne Anfrage. Verlängern, Ablehnen ebenso |
| Widerruf | Entziehen je Freigabe; „Alles sperren“ (Seite oder `sudo pocket-broker lock`) stoppt sofort jede Nutzung; `sudo pocket-broker seal` versiegelt den Tresor |
| Protokoll (Audit-Kette) | jedes Ereignis mit Akteur (`tailnet:<login>`, `rolle:<name>`, `dienst:<unit>`, `admin`, `broker`), nie Werte. **Hash-Kette:** `hash = SHA-256(prev_hash ‖ kanonisches JSON)`; nach 90 Tagen werden alte Einträge entfernt, der Hash des letzten entfernten bleibt als Anker, die Prüfung beginnt dort. Die Seite zeigt „Verkettung: unverändert“. Daneben schreibt OpenBao sein eigenes Audit-Log (`/var/log/openbao/`, Zugriffe des Brokers auf den Tresor); gleich verkettete Protokolle führen der GitHub-Teil (`github`) und der Kartenverteiler |
| Spool | Der Broker schreibt nur in seinen eigenen Spool (`outbox/`, `notify/`); ein root-Helfer (`pocket-broker-spool.path`) stellt Hinweise per `pocket-inbox` zu, verschlüsselt das AppRole-Credential und schreibt Credential-Dateien |

**Wer im Broker was darf (Korrektur 2026-11-30, ADR 47):** Im Tailnet darf ein Login aus der Allowlist **alles**, ohne zusätzliche Bestätigung: ansehen, OpenBao einrichten, entsperren, Geheimnisse eintragen und löschen, freigeben, verlängern, ablehnen, entziehen, sperren und entsperren, privilegierte Aktionen freigeben, Konten verwalten. Im Protokoll steht `tailnet:<login>`. Der Tailscale-Login läuft selbst über GitHub. Von außen (Spec 018, ADR 52) sieht nur der Eigentümer `/broker/`; seit Spec 034 (ADR 70) ändert er dort ohne Step-up, Akteur `github:<login>` aus der eigenen Kontenliste; mit H1 bleibt es von außen beim Ansehen. Eine eigene Broker-Sitzung (`__Host-pkb`, 12 h) trägt das CSRF-Token (`X-PKB-CSRF`).

### GitHub: Fähigkeit statt Geheimnis (Spec 022)

**Ziel:** Die Rollen dürfen GitHub benutzen, aber das PAT nicht besitzen. Der Broker grenzt die Rechte des PAT nicht ein; er prüft den Kontext: wer (Rolle aus der cgroup), welches Repo (Liste je Identität), welche Aktion (Regeltabelle), wozu (Arbeitskontext). Ersetzt die Ausnahme „PAT der Bau-Rolle“ (ADR 22) nach der Umstellung und das geplante Lese-Token der Architektur-Seite.

| Klasse | Beispiele | Entscheidung |
| --- | --- | --- |
| lesen | `git fetch`/`clone`, REST `GET`, GraphQL `query`, Logs und Artefakte | frei, wenn das Repo in der Liste steht |
| arbeiten | Push auf Feature-Branch (neu oder Fast-Forward, keine neuen Workflow-Dateien), PR anlegen und bearbeiten, Kommentare, Issues, Lauf neu starten oder abbrechen | frei bei Profil `arbeiten` |
| freigabe | Merge, Auto-Merge, Default-Branch (Regel je Repo), Force-Push, Löschen, Tags, Releases, Secrets, Environments, Deploy-Freigaben, `workflow_dispatch`, Einstellungen und Admin, Workflow-Dateien (Regel je Repo), unbekannte Schreibaufrufe | einmalige Freigabe auf `/broker/`, gebunden an die kanonische Aktion, 60 Minuten |
| abgelehnt | Repo nicht in der Liste, unbekannte Identität, kein GitHub-Ziel, Profil „nur lesen“ beim Schreiben | sofort, mit Hinweis |

Regeln des Nutzers (2026-11-30): Default-Branch je Repo (für Pocket Concierge vorerst frei, nur Fast-Forward), Workflow-Dateien auch auf Feature-Branches mit Freigabe, Neustart und Abbruch von Läufen frei, `workflow_dispatch` und Deploy-Freigaben mit Freigabe, PAT jetzt, GitHub App später. Alles außer Force-Push und Löschen lässt sich auf `/broker/` ohne Code ändern. Das Token verlässt den Broker nur Richtung `api.github.com`, `uploads.github.com` und `github.com`; Antworten werden bereinigt, auch von den Rechteangaben des Tokens. Umgehen bringt nichts: Ohne Broker erreicht eine Rolle GitHub nur anonym.

### Ersteinrichtung (Bootstrap)

Kein Henne-Ei mehr, weil das Tailnet reicht:

1. `sudo pocket-update` installiert Broker und OpenBao (Signatur, Prüfsumme), legt Kennungen, Sockets und Spool an; `pocket-broker status` meldet „Tresor nicht eingerichtet“.
2. Im Tailnet `https://<maschine>.<tailnet>.ts.net/broker/` öffnen; keine Anmeldung nötig.
3. „OpenBao initialisieren“: `sys/init` (1 von 1), Entsperren, KV v2, Audit-Gerät, AppRole und Policy mit dem Root-Token, das danach widerrufen wird; AppRole über den Spool verschlüsselt ablegen.
4. Unseal-Schlüssel genau einmal anzeigen; der Nutzer sichert ihn (Passwortmanager, Papier) und fügt ihn zur Kontrolle erneut ein (Vergleich nur im Browser).
5. Optional: Dienst-Zugang `github-oauth` eintragen und an `dienst:pocket-server` ausliefern. Erst damit öffnet sich der öffentliche Eingang; danach Probe-Anmeldung und auf Wunsch 443.

Die früheren Wege (einfache Bestätigung ohne zweiten Faktor, Einmal-Code `pocket-broker setup-code`, erster Passkey im Einrichtungsmodus) sind entfallen (ADR 47, 49).

### Bedrohungsmodell und Härtungsstufen

| Stufe | Rollen | Was der Broker schützt |
| --- | --- | --- |
| **H0** (Standard) | laufen unter der Agenten-Kennung mit `sudo NOPASSWD:ALL` | gegen Versehen, Prompt-Injection, Angreifer aus dem Internet und Abzug von Platte oder Snapshot (ohne Unseal-Schlüssel nutzlos). **Nicht** gegen eine kompromittierte Rolle mit Shell: Sie kann Broker-Daten, AppRole-Credential, ausgelieferte Dateien und den Speicher des entsperrten Tresors lesen |
| **H1** (gebaut, standardmäßig aus, `POCKET_CONCIERGE_HARDENING=1`) | ohne allgemeines sudo, nur Allowlist; Mensch mit eigener Admin-Kennung | zusätzlich gegen eine kompromittierte Rolle, soweit die Restrisiken in Kapitel 11 reichen. **Lässt sich erst einschalten, wenn die Tailnet-Zone nicht fälschbar ist** (ADR 48, nicht gebaut) |
| H2 | eigener Unix-Nutzer je Rolle | nicht geplant |

root auf dem laufenden Host und der Anbieter bleiben außerhalb jedes Schutzes.

**Vorbedingungen für H1** (`pocket-hardening check`, nie automatisch zurückgenommen): bestätigter Login der Admin-Kennung (`confirm-admin` nur am Terminal dieser Kennung), root-eigener Klon `/opt/pocket-concierge` ohne für andere schreibbare Pfade, und nicht fälschbare Tailnet-Zone (`hardening_zone_problems`: alle Tailnet-Handler von `tailscale serve` zeigen auf `unix:`). Rückweg: `sudo pocket-hardening off`.

**Mit H1** zusätzlich: Frontdoor unter eigener Kennung `pocket-frontdoor` (Rollen können nginx weder beenden noch seinen Port übernehmen); Web-Socket des Brokers nur aus deren cgroup; Admin-Endpunkte des Rollen-Sockets (außer „Alles sperren“) nur für root außerhalb einer Rolle.

### Privilegierte Aktionen (H1)

- **Allowlist** `/etc/sudoers.d/60-pocket-agent` mit festen Argumenten (`""` für „keine Argumente“, keine `*`): `pocket-update`, `pocket-status`, `pocket-restart role <rolle>|server|watch|frontdoor`, `pocket-web-login status|check`, `pocket-web-password --status`, `pocket-broker status [--short]|lock`; einzige Ausnahme der selbst prüfende Wrapper `pocket-site`. `env_reset`, fester `secure_path`; alle Befehle zeigen in den root-eigenen Klon.
- **Alles andere** fragt die Rolle an: `pocket-priv request <aktion> [param …] --zweck "…" [--wait]` über `role.sock`.
- **Katalog nur im root-Helfer** `pocket-privd` (Socket-Aktivierung, Socket 0600 für die Broker-Kennung, zusätzlich `SO_PEERCRED`). Parameter typisiert, nur `[A-Za-z0-9@%+=:,./_-]`, keine Leerzeichen. Der Helfer baut argv selbst, bildet die **kanonische Form** und deren **SHA-256**. Der Broker zeigt argv, Klasse, Hash und Zweck wörtlich an.
- **Freigabe** auf `/broker/` im Tailnet (ADR 47) oder von außen mit der Sitzung des Eigentümers (ADR 70; mit H1 nur im Tailnet): einmalig oder als Zeitspanne. Zeitspanne nur für die Klassen `dienst` und `lesen`, nur für dieselbe Rolle und denselben Hash; Pakete, Netz, Firewall, System, Update und freie Befehle (`raw`, rot markiert) nur einmalig. Offene Anfragen verfallen nach 24 h.
- **Ausführung:** Der Helfer rendert neu, vergleicht den Hash (anderer Hash → keine Ausführung), prüft zur Laufzeit, dass Programme und Units root gehören, und startet per `systemd-run` ohne Shell (`execve`, feste Umgebung, `cwd=/`, Zeitlimit) als kurzlebige Unit `pocket-priv-*`. Ausgabe höchstens 64 KB, ohne Steuerzeichen und bekannte Token-Muster; das Protokoll enthält keine Ausgabe.

### `pocket-update` mit H1

- **Positivliste** ohne Rückfrage: Änderungen nur unter `docs/`, `specs/`, `server/web/` und `README.md` (nichts davon führt root aus oder installiert es).
- **Sonst** fragt `pocket-update` als Agent `pocket-priv request pocket-update <commit> --wait` an. Der Helfer prüft, dass der Commit auf `origin/main` liegt, und zeigt Commit-Liste, Diffstat und die Pfade außerhalb der Positivliste. Freigabe nur einmalig; dann startet er `pocket-update --apply <commit>` als Unit `pocket-update-<commit>`: genau dieser Commit aus dem root-eigenen Klon, danach `setup-host.sh`.
- Abgelehnt, abgelaufen oder Broker nicht erreichbar: „NICHT eingespielt“. Die Admin-Kennung spielt ohne Freigabe ein.

### Dienstseiten mit eigenen Rechten

| Seite | Zone | Im Tailnet | Von außen (GitHub-Login) |
| --- | --- | --- | --- |
| `/broker/` | `owner-only` (fest) | alles, Akteur `tailnet:<login>` | nur Eigentümer: alles ohne Step-up (ADR 70; mit H1 nur ansehen), Akteur `github:<login>` |
| `/karten/` | `owner-only` | alles | alles wie im Tailnet (ADR 75, Spec 040); mit H1 nur ansehen und rechte-mindernd ändern (sperren, ausschalten, Freigabe senken), Rest im Tailnet |
| `/eingang/` | `public` (Seitenrecht `eingang`) | alles | Eingriffe (umordnen, parken, zusammenlegen) ohne Step-up, weil umkehrbar und im Verlauf; `PQE_UI_PUBLIC_WRITE=0` macht die Seite von außen nur lesbar |
| `/architektur/` | `public` | lesen | lesen (Konten mit „alle Seiten“ sehen auch private Repos) |
| `/concierge/` (Web-UI) | `public` | bedienen | bedienen (Seitenrecht `concierge`) |

### Umschalten mit Probe und Rückweg

Alles, was die Außenwirkung ändert, ist gebaut, aber standardmäßig aus, und nur der Nutzer schaltet um, nie `pocket-update`. Jeder Schalter prüft vorher, ob der neue Weg geht, und hat einen Rückweg ohne Datenverlust:

| Umstellung | Probe vorher | Rückweg |
| --- | --- | --- |
| 443 statt 8443 | gültige GitHub-Werte und vermerkte Probe-Anmeldung | Schalter entfernen, `pocket-update` |
| GitHub über den Broker | `pocket-github probe` grün, PAT im Broker | `pocket-github-mode direkt` bis zur Rotation |
| Geräte-Eingänge in die Queue | `pocket-eingang-mode` prüft Dienst und Socket | `pocket-eingang-mode inbox`; fehlt die Queue, nimmt pocket-server ohnehin den alten Weg |
| Geräte über den Kartenverteiler, PicPak-Upload | Schattenbetrieb (`parallel`, `schatten`) zeigt Auswahl und Bilder ohne Wirkung | `PDC_KARTEN_MODE=parallel`, `KARTEN_PICPAK=schatten` |
| Bilderrahmen holt sein Bild selbst (Spec 039) | Abruf-Schlüssel ausstellen, im PikPakFeeder „Quelle testen“ (200/304); der Endpunkt antwortet schon vor `pull`, Upload läuft parallel | `KARTEN_PICPAK` auf den alten Wert, Quelle im Feeder entfernen |
| Härtung H1 | `pocket-hardening check` (Admin-Login bestätigt, root-eigener Klon, Zonenbindung) | `pocket-hardening off`, nie automatisch |

Warum so: Der Nutzer betreibt den Server allein und oft vom Handy; ein Umschalten, das ihn aussperrt oder Eingaben verliert, wäre schlimmer als ein Tag länger im alten Weg.

### Restrisiken im Überblick

Ausführlich mit Gegenmaßnahmen in [Kapitel 11](11-risiken.md); hier die, die das Konzept prägen:

1. **Alle Rollen unter einer Kennung, bis H1 mit `sudo NOPASSWD:ALL`.** Eine kompromittierte Rolle mit Shell liest heute alles, auch den Speicher des Brokers und den entsperrten Tresor. Der Broker schützt in H0 gegen Versehen, Prompt-Injection, das Internet und Datenträger-Abzug, nicht gegen root. Auch mit H1 teilen die Rollen eine Kennung (H2 nicht geplant).
2. **Lokale Nachahmung der Tailnet-Kopfzeilen.** Frontdoor und pocket-server lauschen auf TCP an `127.0.0.1`; jeder lokale Prozess kann `Tailscale-User-Login` setzen und hat dann im Tailnet alle Rechte, auch im Broker. Gegenmittel ADR 48 (Unix-Socket) ist nicht gebaut; deshalb ist H1 noch nicht einschaltbar.
3. **Token für root lesbar.** Das GitHub-PAT, Dienst-Zugänge und alle Werte im entsperrten Tresor sind für root erreichbar; ohne H1 heißt das für jede Rolle. Bis zur GitHub-Umstellung liegt das PAT zudem im Home aller Rollen.
4. **Ein Faktor je Zone.** Im Tailnet die Tailscale-Identität (deren Login selbst über GitHub läuft), von außen das GitHub-Konto mit 2FA. Wer eines davon übernimmt (von außen genügt die Web-Sitzung des Eigentümers), darf im Broker alles.
5. **pocket-server unter der Agenten-Kennung (H1b offen).** Rollen könnten Web-Sitzungen fälschen und das Client-Secret der OAuth App lesen. Ohne H1 ändert das nichts (Rollen haben sudo); mit H1 bleibt der Broker von außen deshalb nur lesbar (ADR 70), den Rest schützt erst eine eigene Kennung.
6. **Gemeinsame Herkunft aller Seiten.** Eine fehlerhafte Seite einer Rolle könnte im Browser des Nutzers die Web-UI bedienen.

### Weitere Regeln

- Gerätetoken im Header `X-Token`; seit Spec 023 eigener Schlüssel je Gerät (`pkd_…`, nur SHA-256 beim Kartenverteiler, sperrbar), das gemeinsame `PDC_TOKEN` gilt im Modus `parallel` weiter bzw. im Modus `karten` als sperrbares Gerät „Playdate (Bestand)“; Geräte-API im Tailnet, von außen nur mit beiden Schaltern und nur mit `pkd_…` (ADR 66). Bilderrahmen haben statt eines Geräteschlüssels für die Geräte-API einen **Abruf-Schlüssel** (`pkd_…`, gleiche Erzeugung, Hash, Sperre), der nur `GET /geraet/v1/picpak/bild` öffnet; an `/inbox`, `/events`, `/interaction` und beim Ingest gilt er nicht (Spec 039). Neue Geräte ohne Tailscale (Playdate) koppeln sich per Gerätecode: Start und Abholen sind dann auch von außen erreichbar, mit eigener Bremse (6 Starts/min in der Frontdoor, höchstens 5 offene und 10 je Stunde im Kartenverteiler); einen Schlüssel gibt es nur nach Bestätigung des Codes durch den Eigentümer auf `/karten/` und nur mit dem Geheimnis der Kopplung, nie mit dem Code (Spec 037, ADR 72).
- Karten des Concierge kommen über `pocket-card` mit eigenem Karten-Token, nur von localhost.
- Erinnerungstexte stehen nur in den Zustandsdateien, im Auftrag an den Concierge und auf Karten, nie im Systemjournal (dort nur Kennung und Zeitpunkte) und nie im Repo. Werte `remind:…` aus Interaktionen prüft der Server per regulärem Ausdruck und übergibt sie ohne Shell an `pocket-remind`.
- Keys von Drittanbietern (Mistral) nur im Rechte-Broker (Spec 029, `PDC_VOXTRAL_ZUGANG`); der alte Weg über `MISTRAL_API_KEY` in `/etc/pocket-concierge/server.env` (root) ist veraltet und wird bei gesetztem Zugang ignoriert. Nie in Logs, Karten oder Fehlermeldungen; Karten zeigen nur eigene Texte und Statuscodes. Audio geht nur an Mistral, wenn `PDC_STT=voxtral` gesetzt ist.
- Externe Tokens nur im Broker, Werte in OpenBao. Der Agent enthält keine Zugangsdaten. Ausnahme bis zur Umstellung mit `pocket-github-mode broker`: das fine-grained PAT der Bau-Rolle in der Anmeldung von `gh` (ADR 22, 58).
- Eingebaute Werkzeuge von Claude Code (Shell, Dateien) laufen nicht über den Broker; sie werden über `settings.json` und Netzwerkregeln eingeschränkt.
- Instanzen strikt trennen. Keine dienstlichen Daten in einer privaten Instanz.

## Kartenverteiler: Matrix, Vertraulichkeit, Präsenz (Spec 023)

- **Karte** = Typ, Quelle (Rolle, aus `SO_PEERCRED` und cgroup), Vertraulichkeit `offen` | `vertraulich`, Thema, Inhalt (Karten-DSL). Wirksam ist das Strengere aus Vorgabe der Quelle und Angabe der Karte; Lockern wird ignoriert und protokolliert. Karten mit Token-Mustern werden abgelehnt.
- **Gerät** = Name, Art (`web`, `playdate`, `r1`, `picpak`; später `eink`, `g1`), Profil, interaktiv, Zustellweg, maximale Vertraulichkeit, Aktualisierungsprofil (`live` bzw. `zeitplan` mit Zeiten, Rotation, Takt), Schlüssel als Hash bzw. Broker-Zugang.
- **Matrix** (seit Spec 040, ADR 74; Spec 041, ADR 77) nur `heute` × Gerät; neue Geräte haben sie an. `abend` ist stillgelegt (geht an kein Gerät; `--typ abend` und `day-summary` werden zu `heute`). Alle anderen Typen (`antwort`, `frage`, `eingang`, `erinnerung`, `quota`, `test`, neue Typen) sind **Overlays**: an interaktiven Geräten (Web, Playdate, R1) immer an, als Fenster über der Übersicht (Spec 033), am Bilderrahmen nie. Senken von Freigabe oder Schalter nimmt aktuelle Karten vom Gerät (`entfernt`).
- **Zielgerät** (Spec 025): Ausgewählte Dienste (`PKK_ZIEL_QUELLEN`) dürfen eine Karte an genau ein Gerät richten (`an_geraet`). Das Ziel schränkt nur ein (Matrix, Sperre und Freigabe gelten dort weiter), hängt an der Karte und gilt für alle weiteren Fassungen; unbekannt bzw. ohne Angabe gilt die Matrix für alle Geräte.
- **Rückkanal** (Spec 025): Antworten auf Karten von Quellen aus `PKK_ANTWORT_ZIELE` gehen an deren Socket statt an den Concierge; dort gilt „einmal beantwortet“ je Fassung, weil jede Antwort eine neue Fassung mit neuen Knöpfen auslöst.
- **Präsenz**: SSE offen, letzter Abruf (120 s), bekannter Weckplan (`next_poll_eta` bzw. beim Bild-Abruf `X-Next-Poll-Eta`). Nicht verbundene Geräte bekommen nichts gepusht.
- **Karte bei Abruf** (Spec 039, ADR 73): Auslöser für alles, was die Tageskarte aktuell hält, ist eine Meldung eines Geräts, nie die Uhr. Bei jeder Meldung rechnet der Kartenverteiler Deterministisches selbst aus (Phase bei `day.phase_auto`, vergangene Termine nach `time` `HH:MM` bzw. `HH:MM-HH:MM`, „Gerade dran“ nach 2 h) und legt bei Änderung eine abgeleitete Fassung an wie beim Abhaken. Nur fehlenden Inhalt fordert er beim Concierge an, je Anlass höchstens einmal (Tageskarte und ab 19:00 „Abschluss für heute-T“ je Tag, „Termine nachfüllen“ je Stunde). Die Antwort an das Gerät wartet nie darauf; ohne neue Karte zeigt es die letzte vorhandene.
- **Abgleich**: Abhaken ergibt sofort eine abgeleitete Fassung (`done`, `pending`) für alle Geräte; die nächste Fassung der Quelle gilt.
- **Protokoll** wie beim Broker verkettet (SHA-256), 90 Tage mit Anker.
- **Aufbewahrung** (Spec 040, ADR 76): Fassungen und Zustellungen 7 Tage, beim Start und alle 6 Stunden; es bleibt, was an Geräten hängt (je Gerät die letzte zugestellte Tageskarte, das Bild, das ein Rahmen zeigt). Keine PNGs in der Datenbank: Bilder entstehen bei Bedarf, das zuletzt gelieferte je Gerät liegt nur im Speicher. Interaktionen 30 Tage. Ein Archiv der Tageskarten führt der Concierge.
- **Schlüssel einmal zeigen** (Spec 023, 035): Ein neuer Geräteschlüssel erscheint nur in der Antwort auf das Anlegen und nur auf der Seite. Beim R1 zeichnet die Seite daraus den QR-Code der Creation selbst (Inhalt wie `tools/r1_qr.py`, Adresse aus `location`, im Feld anpassbar), mit lokal ausgelieferter Bibliothek unter der unveränderten CSP `default-src 'self'`. Der Schlüssel geht in keine weitere Anfrage, keine Adresse, keinen Browser-Speicher; „ausblenden“ und Neuladen entfernen ihn. So muss er nie durch ein Terminal oder einen Agenten.

## Doku und Diagramme (Verfassung Prinzip VIII, Spec 019)

- Jedes Repo der Bau-Rolle: Spec Kit, arc42 unter `docs/arc42/` mit einem Kapitel je Datei.
- Diagramme nur als ```` ```plantuml ````-Block im Markdown, keine Bilddateien im Repo (Entscheidung des Nutzers). Strukturen mit C4-PlantUML (Kontext, Container, Komponente, Verteilung), Abläufe als Sequenz. Includes nur über Namen der lokalen Kopie (`!include C4_Container.puml`, `!include stil.puml`), keine URLs, keine Standardbibliothek.
- DIN A4 hochkant: höchstens 800 × 1200 px (gedruckt nicht unter 8 pt), eher vertikal, wenige Elemente, Fokus auf das Warum; Details gehören in den Text.
- Gerendert wird nur lokal: CI „Docs“ und der Bau der Architektur-Seite, mit PlantUML (MIT-Variante), Java und Graphviz, Sicherheitsprofil `ALLOWLIST`. Kein fremder Renderer. Mermaid ist verboten; die CI prüft das.

### Datenschutz der Architektur-Seite

- Sichtbar ist nur committeter Inhalt unter `docs/arc42/` und `specs/` (und dort eingebundene Bilder) sowie lokale Statuszahlen; nie Code, `README.md`, Inbox, `stand.md`, `projekte.md`, Pfade des Servers oder Rollennamen.
- Markdown ohne rohes HTML, Links nur `http(s)`, `mailto` und relativ; Links aus dem Repo heraus werden zu Text. SVGs werden bereinigt und nur per `<img>` eingebunden. CSP je Seite ohne Inline-Skript und -Stil; `frame-ancestors` liefert die Frontdoor.
- Private Repos erscheinen mit, nur hinter der Anmeldung (Zone `public`). Konten mit „alle Seiten“ sehen sie; einschränken über die Seitenauswahl der Konten oder `pocket-site zone architektur owner-only`.

## Quota

Alle Rollen teilen sich eine Abo-Quota (Spec 003). Grundsätze:

- **Nur passiv lesen.** Quellen sind der Limit-Eintrag im Gesprächsverlauf (Reset-Zeit, Art), die Limit-Meldung im Terminal nach dem Wecken und die Statuszeile von Claude Code (`rate_limits`). Es wird nie etwas in Sitzungen getippt, um Verbrauch abzufragen; der Watcher tippt nur, um zu wecken.
- **Pause** bis zur echten Reset-Zeit plus Sicherheitsabstand, sonst pauschal; nur verlängern, von Hand aufheben (`pocket-quota resume`). Übersteht Neustarts.
- **Weitermachen:** Nach dem Reset nacheinander wecken, dringend zuerst; unterbrochene Rollen (Limit als letzter Verlaufseintrag) bekommen einen Anstoß. Aufträge bleiben Dateien; nur `park_reason: quota` kommt von selbst aus `parked/` zurück.
- **Stufen:** Warnung ab 80 %, Sparbetrieb ab 95 % der Woche, nur mit echten Werten aus der Statuszeile; ohne Daten keine Stufe.
- **Schätzungen kennzeichnen:** Anteile je Rolle, Auftragsart (`kind` im Auftragskopf) und Tag aus Token-Zahlen sind immer als Schätzung markiert; echte Werte nennen ihre Quelle. Fehlen Daten, steht „nicht verfügbar“.
- **Keine Inhalte:** Statistik, Journal, Warnungen und Karten enthalten nur Zahlen, Rollen, Auftragsarten und Zeiten.
- **Triage getrennt gezählt (Spec 024):** Die Triage der Eingangs-Queue läuft ohne gespeicherte Sitzung; ihr Verbrauch steht als Zeile (Zeit, Modell, Token) in `eingang-triage.jsonl` und erscheint in `pocket-quota stats` als Rolle `triage`, Auftragsart „Eingangs-Triage“. Sie läuft nur im Modus `normal` oder Sparbetrieb, nie bei Pause.

## Eingangs-Queue: Ablegen, Triage, Ausgang (Spec 024)

- **Erst ablegen, dann denken.** Jede Eingabe wird in einer Transaktion gespeichert (SQLite, `synchronous=FULL`) und quittiert, bevor Transkription, Triage oder Concierge beteiligt sind. Idempotent über die ID des Geräts und einen Hash des Inhalts.
- **Kleines Modell mit Rückfall.** Die Triage (`claude -p`, Haiku, ohne Werkzeuge und MCP, Eingabe per stdin, festes JSON-Schema) liefert nur eine Einordnung; jedes Feld wird geprüft, Ungültiges durch Regeln ersetzt, Unlesbares ergibt die Rückfall-Einordnung „allgemein“. Sie erledigt nichts und hat keinen Zugriff auf andere Daten.
- **Themen statt Zeitstrahl.** Die Queue ist nach Themen geordnet (Reihenfolge änderbar), innerhalb eines Themas nach Position; dringend geht beim Ziehen vor. Der Concierge zieht ein Thema als Batch; was er tut, meldet er je Eintrag.
- **Identität statt Angabe.** Wer die Queue steuert, ergibt sich aus der Prozess-Identität am Socket (`rolle:concierge`, `admin`, `nutzer:*`); pocket-server darf nur ablegen, andere Rollen nur in den Ausgang schreiben. Die Rolle eines Ausgangs-Eintrags kommt aus der Identität.
- **Keine Geheimnisse.** Token-Muster werden vor dem Speichern maskiert (wie beim Kartenverteiler, dort abgelehnt, hier ersetzt, damit nichts verloren geht); die Quittung warnt.
- **Datenschutz und Aufbewahrung.** Eingaben, Transkripte und Ausgang liegen nur auf dem Server; Journal und Verbrauchsdatei enthalten nur IDs, Themen, Zahlen. Erledigtes und Fehler samt Verlauf und Aufnahme werden nach 90 Tagen gelöscht, Geparktes nie automatisch.
- **Schalter mit Rückfall.** Umgeleitet wird nur mit `sudo pocket-eingang-mode queue`; fehlt die Queue, nimmt pocket-server den heutigen Weg.
- **Ausgang nur erwähnen.** Rückmeldungen und Fragen der Rollen sammeln sich im Ausgang; der Concierge nennt nur eine Zeile, besprochen wird, wenn der Nutzer darauf eingeht.
