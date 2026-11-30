# Implementation Plan: Kartenverteiler

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md) mit Entscheidungen des Nutzers vom 2026-11-30; [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md). Nachtrag des Nutzers: ohne Warten bauen (MVP in Phasen), Migration nur als Schalter mit Standard „parallel“. Aufgaben: [tasks.md](tasks.md).

## Summary

Ein neuer Dienst `pocket-karten` übernimmt alles, was zwischen „eine Rolle hat eine Karte“ und „das Gerät zeigt sie“ liegt: Einliefern mit Quelle aus der Prozess-Identität, Prüfung mit dem bestehenden `cards.py`, Auswahl über Matrix und Vertraulichkeit, Rendern je Profil (`playdate-400x240` als DSL-JSON, `picpak-400x300` als PNG), Zustellen je Zustellweg (SSE, Abruf, Upload über den Broker), Interaktionen zurück an die Quell-Rolle und sofortiger Abgleich beim Abhaken. Geräte haben eigene, gehashte, sperrbare Schlüssel; das gemeinsame `PDC_TOKEN` lebt als Bestandsgerät weiter, bis der Nutzer neu gekoppelt hat. pocket-server behält Anmeldung, Web-UI und Ingest und reicht Geräte-Abrufe weiter; `pocket-frame-push` geht im PicPak-Adapter auf. Die Seite `/karten/` (Zone `owner-only`) verwaltet Geräte, Matrix, Verlauf und Testkarte.

## Technical Context

**Language/Version**: Python 3.11+ (Dienst, CLI), JavaScript ohne Build und ohne Bibliotheken (UI `/karten/`, Web-UI), Bash (Host), Lua (Playdate, nur Kopplung, Phase 2)

**Primary Dependencies**: vorhanden: FastAPI, uvicorn, Pillow (PicPak-Render). Keine neuen Abhängigkeiten im MVP.

**Storage**: SQLite (WAL) `~/.local/share/pocket-concierge/karten/karten.db`; Tabellen in [data-model.md](data-model.md)

**Testing**: pytest (`karten/tests/`: Einliefern mit Peer-Attrappe, Matrix, Vertraulichkeit, Schlüssel, Kopplung, SSE, Abruf, PicPak mit `pocket-secret`-Attrappe, Migration aus einer `pdc.db`-Kopie, Protokollkette), `server/tests` (Weiterleitungen), `tools/fake_playdate.py` (Bestandstoken und neuer Schlüssel), `host/tests/test-karten.sh`, `host/tests/frontdoor_integration.sh` (`/karten/` owner-only), shellcheck

**Target Platform**: Linux-Server der Instanz (systemd), Geräte Browser, Playdate, E-Ink-Rahmen über Bilderrahmen-Dienst

**Project Type**: Dienst mit Web-UI, neben pocket-server und pocket-broker

**Performance Goals**: Push ≤ 2 s (p95) von Einliefern bzw. Abhaken bis Gerät; Abruf ohne Neues < 100 ms; PNG-Render ≤ 200 ms

**Constraints**: kein Ausfall bestehender Geräte; Zustellung an Externe nur über den Broker; keine Geheimnisse in Karten, Protokoll, Journal; Diagramme A4 hochkant

**Scale/Scope**: 1 Person, ≤ 10 Geräte, einige hundert Karten pro Tag, 30 Tage Verlauf

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Gerätenamen, Zugänge und Logins nur als Platzhalter (`rahmen-beispiel`, `beispiel-eigner`); Geräte, Schlüssel und Matrix nur im Datenbereich der Instanz. ✅ |
| II. Dünner Client | Matrix, Auswahl, Vormerkung, Rendern und Kürzen auf dem Server; Clients zeigen nur Fassungen. Playdate bleibt beim Abruf; neu nur Kopplung (Phase 2). ✅ |
| III. Robust und asynchron | Einliefern idempotent je (Quelle, Schlüssel, Inhalt-Hash); Prüfung mit Textkarten-Rückfall; Cursor und Fassungsnummern vom Server; Interaktionen idempotent; Kartenverteiler aus → pocket-card wartet, Abruf 503. ✅ |
| IV. Host idempotent | Unit, Sockets, Frontdoor-Seite und Bestandsübernahme dürfen beliebig oft laufen (Übernahme nur, wenn noch nicht geschehen); shellcheck. ✅ |
| V. Testbar ohne echte Abhängigkeiten | Peer-Identität und `pocket-secret` als Attrappen, `fake_playdate.py`, SSE-Testclient. ✅ |
| VI. Sparsam und sicher | Kein Modellaufruf im Kartenverteiler; Upload nur über den Broker; Schlüssel nur als Hash; Geheimnis-Prüfung; Protokoll mit Kette; rechte-erweiternd nur im Tailnet. ✅ |
| VII. arc42 aktuell | Kapitel 3, 5, 6, 7, 8, 9, 11, 12, 13 im Umsetzungs-Commit (Liste in der Spec). ✅ |
| VIII. Diagramme | nur PlantUML-C4 und -Sequenz im Markdown, mit `pumldoc.py check` geprüft. ✅ |

Keine Verstöße, keine Komplexitäts-Begründung nötig.

## Architektur

### Container

Das Bild zeigt, warum der Kartenverteiler zwischen Rollen und Geräten steht: Rollen liefern nur Daten, die Entscheidung „welches Gerät darf was“ fällt an genau einer Stelle, und der einzige Weg nach außen bleibt der Broker.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(nutzer, "Nutzer")
System_Boundary(srv, "Server der Instanz") {
  Container(rollen, "Rollen", "Claude Code", "liefern Karten-Daten")
  Container(kv, "Kartenverteiler", "pocket-karten", "Matrix, Rendern, Zustellen, Abgleich")
  ContainerDb(db, "karten.db", "SQLite", "Geräte, Fassungen, 30 Tage Verlauf")
  Container(ps, "pocket-server", "FastAPI", "Anmeldung, Ingest, Web-UI")
  Container(fd, "Frontdoor", "nginx", "Zone, Login, /karten/")
  Container(br, "Rechte-Broker", "", "einziger Weg nach außen")
}
System_Ext(geraete, "Web, Playdate", "eigene Schlüssel")
System_Ext(rahmen, "Bilderrahmen-Dienst", "PicPak holt dort ab")
Rel_D(rollen, kv, "Karte", "rolle.sock, Identität aus cgroup")
Rel_R(kv, db, "")
Rel_U(ps, kv, "Geräte-Anfragen, Schlüssel prüfen", "rolle.sock")
Rel_D(nutzer, fd, "/karten/")
Rel_D(fd, kv, "UI")
Rel_D(geraete, fd, "SSE, Abruf")
Rel_R(fd, ps, "Geräte-Zone")
Rel_D(kv, br, "PNG hochladen")
Rel_D(br, rahmen, "mit Token")
@enduml
```

### Komponenten des Kartenverteilers

Das Bild zeigt, warum eine Karte nur einmal geprüft und je Profil nur einmal gerendert wird: Auswahl und Rendern sind getrennt, und jeder Zustellweg ist ein austauschbarer Adapter.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Container(rolle, "Rolle", "", "pocket-card")
Container_Boundary(kv, "Kartenverteiler") {
  Component(ein, "Einlieferung", "rolle.sock", "Quelle, Typ, Geheimnis-Prüfung")
  Component(pruef, "Prüfung", "cards.py", "reparieren, Textkarte")
  Component(wahl, "Auswahl", "", "Matrix, Vertraulichkeit")
  Component(reg, "Registry", "", "Geräte, Schlüssel, Kopplung")
  Component(render, "Render-Pipeline", "Profile", "DSL-JSON, PNG, Vormerkungen")
  Component(wege, "Zustellwege", "Adapter", "SSE, Abruf, Broker-Upload")
  Component(abgl, "Abgleich", "", "Interaktion, Vormerkung, Antwort")
  Component(ui, "UI-API", "/karten/", "Matrix, Verlauf, Protokoll")
}
Container(geraet, "Gerät", "")
Rel_D(rolle, ein, "Karte")
Rel_D(ein, pruef, "")
Rel_D(pruef, wahl, "Fassung")
Rel_R(reg, wahl, "aktive Geräte")
Rel_D(wahl, render, "je Profil")
Rel_D(render, wege, "")
Rel_D(wege, geraet, "")
Rel_U(geraet, abgl, "Interaktion")
Rel_U(abgl, render, "neue Fassung")
Rel_U(ui, reg, "")
@enduml
```

| Komponente | Modul (Plan) | Aufgabe |
| --- | --- | --- |
| Einlieferung | `karten/pocket_karten/ingest.py` | `rolle.sock`, Peer-Identität (`host/lib/peerid.py`, aus dem Broker gezogen), Typ ableiten, Vertraulichkeit = max(Vorgabe, Angabe), Geheimnis-Prüfung, Idempotenz |
| Prüfung | `server/cards.py` (unverändert, importiert) | DSL prüfen, reparieren, Textkarte; neu nur `pending` an Einträgen (DSL 1.5) |
| Registry | `registry.py` | Geräte, Schlüssel (`pkd_…`, SHA-256), Sperre mit Trennen offener Ströme, Kopplung, Bestandsübernahme |
| Auswahl | `select.py` | Matrix, Freigabe, Grund des Zurückhaltens, Entfernen bei Rechte-Minderung |
| Render-Pipeline | `profiles/` (`playdate.py`, `picpak.py` als Hülle um `server/picpak.py`) | Darstellung je (Fassung, Profil, Vormerk-Stand), Cache |
| Zustellwege | `routes/` (`sse.py`, `pull.py`, `broker_upload.py`) | Ströme je Gerät, Abruf mit Cursor, PicPak-Planer (Spec-020-Regeln, Sammelzeit 5 s) |
| Abgleich | `sync.py` | Interaktion prüfen, Vormerkung, abgeleitete Fassung, Antwortweg je Quelle, Erinnerungswerte |
| UI-API und Seite | `web.py`, `static/` | `/karten/`, CSRF, Zonenregel (tailnet/öffentlich, rechte-mindernd), Verlauf, Testkarte |
| Protokoll | `audit.py` | Hash-Kette, 90 Tage mit Anker |
| CLI | `host/bin/pocket-karten` | `status`, `geraet list|add|sperren`, `pruefen` (Kette); `pocket-card` spricht `rolle.sock` |

### Datenmodell (Kurzfassung)

Volle Fassung: [data-model.md](data-model.md).

| Tabelle | Inhalt |
| --- | --- |
| `quellen` | Identität, Vorgabe-Vertraulichkeit, Antwortweg |
| `typen` | Name, Anzeigename, angelegt von, erstmals gesehen |
| `geraete` | Name, Art, Profil, interaktiv, Zustellweg, Freigabe, Zustand, Schlüssel-Hash bzw. Broker-Zugang, Bestand, zuletzt gesehen |
| `matrix` | (Typ, Gerät) → an |
| `karten` | stabile Karten-ID, Schlüssel, Quelle, Typ, Thema |
| `fassungen` | Karte, Nummer, Inhalt (JSON), Vertraulichkeit, Vormerkungen, `seq` (globaler Cursor), Zeit |
| `zustellungen` | Fassung × Gerät, Ergebnis, Grund, Render-Hash, Zeit |
| `bilder` | SHA-256 → PNG (Vorschau für Push-Bilder) |
| `interaktionen` | Kennung, Gerät, Fassung, Aktion, Eintrag, Wert, weitergegeben |
| `kopplungen` | Code-Hash, Geheimnis-Hash, Art, Ablauf, Zustand |
| `upload_zustand` | je PicPak-Gerät: Hash, letzte Erfolge, Sperrfrist, Fehler (wie `frame-push.json`) |
| `protokoll` | Ereignis, Akteur, Daten, `prev_hash`, `hash` |

### Ablauf: Karte verteilen

**Warum:** Die Rolle soll nichts über Geräte wissen. Der Kartenverteiler bestimmt die Quelle selbst, entscheidet je Gerät und rendert je Profil nur einmal; der PicPak bekommt sein Bild nur über den Broker und nur, wenn es sich geändert hat.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Rolle" as R
participant "Karten-\nverteiler" as K
participant "Web\n(SSE)" as W
participant "Playdate\n(Abruf)" as P
participant "Broker" as B
participant "Rahmen-\nDienst" as D
R -> K : Karte (Typ, Thema,\nVertraulichkeit)
K -> K : Quelle aus cgroup,\nprüfen, Fassung
K -> K : je Gerät: Matrix,\nFreigabe
K --> R : angenommen,\nzugestellt an 3
K -> W : Fassung (sofort)
P -> K : Abruf seit Cursor
K --> P : Fassung, neuer Cursor
K -> K : PicPak: aktuelle Karte,\nPNG, Hash neu?
K -> B : PUT Bild\nohne Token
B -> D : mit Token
D --> B : 200
B --> K : ok
@enduml
```

Einzelheiten: (1) `pocket-card --typ heute` bzw. ohne Typ (abgeleitet) über `rolle.sock`. (2) `cards.parse_payload`, Geheimnis-Prüfung; bei gleichem Schlüssel neue Fassung. (3) Ergebnis je Gerät in `zustellungen` (auch „zurückgehalten: Vertraulichkeit“). (4) Antwort mit Zahl der Zustellungen und Reparaturen; Job-Hinweis an pocket-server (Status `done`, Erinnerungs-Quittung). (8)–(12) PicPak-Planer: 5 s Sammelzeit, 60 s seit letztem Erfolg, Rahmentag 05:30, Hash; Fehlerwege wie Spec 020.

### Ablauf: Abhaken synchron

**Warum:** Der Nutzer will den abgehakten Punkt sofort überall sehen, auch wenn die Rolle in der Quota-Pause ist. Deshalb merkt der Kartenverteiler selbst vor und verteilt eine abgeleitete Fassung; die Rolle bestätigt später und hat das letzte Wort.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Nutzer" as N
participant "Playdate" as P
participant "Karten-\nverteiler" as K
participant "Web" as W
participant "PicPak-\nAdapter" as F
participant "Concierge" as C
N -> P : Abhaken
P -> P : „vorgemerkt“
P -> K : Interaktion check
K -> K : prüfen, vormerken,\nFassung n+1
K -> W : zustand (≤ 2 s)
K -> F : anstoßen
K -> C : Eingabe mit\nKartenbezug (einmal)
F -> F : 5 s sammeln,\n60-s-Regel, Hash
F -> F : Upload über Broker
C -> K : Fassung mit\ngleichem Schlüssel
K -> W : ersetzt
K -> F : anstoßen (Hash\noft gleich: kein Upload)
@enduml
```

Einzelheiten: (3) nur aktive, interaktive Geräte, Karte muss dem Gerät zugestellt sein, Kennung idempotent. (4) Vormerkung als `done: true, pending: true`; (5) Abruf-Geräte bekommen die Fassung n+1 beim nächsten Abruf. (7) Concierge über die Auftragsschlange von pocket-server (Job, Quota-Pause), andere Rollen per `pocket-inbox`. (11) Bestätigt die Rolle anders (Punkt wieder offen), gilt die Rolle.

### Ablauf: Gerät anmelden

**Warum:** Jeder Schlüssel soll nur einmal im Klartext existieren und nur auf dem Gerät landen, das der Nutzer gerade vor sich hat. Das Gerät zeigt einen kurzen Code, der Nutzer bestätigt ihn in `/karten/` im Tailnet, das Gerät holt seinen Schlüssel einmal ab.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Nutzer" as N
participant "Gerät" as G
participant "Frontdoor,\npocket-server" as F
participant "Karten-\nverteiler" as K
G -> F : Kopplung starten\n(pocket-server,\nnur Tailnet)
F -> K : weiterreichen
K --> G : Code + Geheimnis\n(10 min, einmal)
G -> N : zeigt Code
N -> F : /karten/: Code, Name,\nArt, Vorlage
F -> F : Tailnet-Identität\nbzw. Eigentümer
F -> K : bestätigen
K -> K : Gerät anlegen,\nalle Typen AUS\nbzw. Vorlage
K -> K : Protokoll
loop alle 5 s
  G -> K : abholen mit Geheimnis
end
K --> G : Schlüssel (einmal)
K -> K : nur Hash speichern
@enduml
```

Einzelheiten: Browser koppeln sich direkt aus der angemeldeten Sitzung („Diesen Browser anmelden“: Schlüssel als Cookie `__Host-pdc-geraet`, `HttpOnly`, `SameSite=Strict`) oder über Link/QR mit Code im Fragment. PicPak: statt Schlüssel Broker-Zugang; der Kartenverteiler stellt `pocket-secret request <zugang> --zweck …` und zeigt den Stand der Freigabe. Von außen: `403 tailnet` (Phase 4: Step-up). Rückfall: Schlüssel einmal anzeigen bzw. `pocket-karten geraet add` am Server.

### Präsenz, Aktualisierungsprofile und Aktivieren

**Warum:** Ein langsamer E-Ink-Rahmen soll nicht bei jeder Änderung neu geladen werden, und ein Gerät, das aufwacht, soll den aktuellen Stand zeigen statt einer Karte von gestern. Deshalb kennt der Kartenverteiler die Präsenz jedes Geräts, liefert nach dessen Aktualisierungsprofil und fragt fehlende Karten bei der Quelle an, aber nur kurz und mit Rückfall.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
participant "Gerät\n(Abruf)" as G
participant "Karten-\nverteiler" as K
participant "Quell-\nRolle" as R
G -> K : Abruf nach\nlanger Pause
K -> K : offline → online:\naktivieren
K -> K : aktuelle Karten?\nheute-T fehlt
K -> R : bitte heute-T\n(einmal je 30 min)
K --> G : aktueller Stand
alt Karte kommt binnen Frist
  R -> K : Tageskarte
  K -> K : Fassung, Auswahl
  G -> K : nächster Abruf
  K --> G : Tageskarte
else Frist abgelaufen
  K -> K : letzte vorhandene\nKarte gilt
end
@enduml
```

- **Präsenz**: Strom offen; letzter Abruf < `PKK_ONLINE_S` (120 s); Push-Gerät nach Erfolg bis `naechstes_wecken` + 10 min. Wechsel offline → online = Aktivieren.
- **`live`** (Web, Playdate): sofort pushen, solange verbunden; sonst nur Abruf.
- **`zeitplan`** (PicPak): Zeitpunkte (Standard 05:30, 12:00, 18:00 Ortszeit), Rotation über Kartentypen (Standard `heute`, `abend`), optional Takt; sofort beim Abhaken einer gezeigten Karte; 60-s-Regel und Hash wie Spec 020. Jeder Zeitpunkt ist ein Aktivieren (fehlende Karte anfordern, auf Frist warten, dann rendern).
- **Auffrischregeln**: `PKK_AUFFRISCHEN` (Standard `heute=heute-{T}`); Quelle = Quelle der letzten Karte dieses Typs, sonst `rolle:concierge`.

## Schalter für die Migration

| Schalter | Werte | Standard | Wirkung |
| --- | --- | --- | --- |
| `POCKET_CONCIERGE_KARTEN` (pocket-concierge.env) | `1` \| `0` | `1` | Dienst `pocket-karten` läuft (parallel, ohne Außenwirkung) |
| `PDC_KARTEN_MODE` (server.env) | `parallel` \| `karten` | `parallel` | `parallel`: `PDC_TOKEN` und ungekoppelte Browser wie heute, nur `pkd_…` und gekoppelte Browser über den Kartenverteiler. `karten`: alles über den Kartenverteiler, `PDC_TOKEN` nur noch als Gerät „Playdate (Bestand)“ (sperrbar) |
| `POCKET_CONCIERGE_KARTEN_PICPAK` (pocket-concierge.env) | `schatten` \| `upload` | `schatten` | `schatten`: rendern, Hash und Verlauf, kein Upload, `pocket-frame-push` bleibt. `upload`: Adapter lädt hoch, `setup-host.sh` schaltet `pocket-frame-push` ab |

Umschalten nur durch den Nutzer (Außenwirkung), jeweils `sudo pocket-update` danach.

## Project Structure

### Documentation (this feature)

```text
specs/023-kartenverteiler/
├── spec.md
├── plan.md              # diese Datei
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── rollen-api.md    # Karten einliefern (rolle.sock, pocket-card)
│   ├── geraete-api.md   # je Zustellweg: SSE, Abruf, Interaktion, Kopplung, PicPak-Upload, Bestandspfade
│   └── ui-api.md        # /karten/api: Geräte, Matrix, Verlauf, Testkarte, Protokoll
├── checklists/requirements.md
└── tasks.md             # erst nach Freigabe (/speckit-tasks)
```

### Source Code (repository root)

```text
karten/
├── pocket_karten/
│   ├── app.py            # FastAPI-Apps je Socket, Start
│   ├── db.py             # Schema, Migrationen, Aufräumen
│   ├── ingest.py         # rolle.sock
│   ├── registry.py       # Geräte, Schlüssel, Kopplung, Bestand
│   ├── select.py         # Matrix, Vertraulichkeit
│   ├── profiles/         # playdate.py, picpak.py
│   ├── routes/           # sse.py, pull.py, broker_upload.py
│   ├── sync.py           # Interaktion, Vormerkung, Antwortweg
│   ├── secrets_scan.py   # Token-Muster (wie Broker-Bereinigung)
│   ├── audit.py
│   ├── web.py
│   └── static/           # /karten/ (HTML, JS, CSS ohne Bibliotheken)
└── tests/
host/
├── bin/pocket-karten, bin/pocket-card (auf rolle.sock umgestellt)
├── lib/karten.sh         # Unit, Sockets, Frontdoor-Seite, Status, Abschalten von frame-push
├── lib/peerid.py         # gemeinsame Peer-Identität (Broker + Kartenverteiler)
└── systemd/pocket-karten.service
server/
├── main.py               # Weiche PDC_KARTEN_MODE: /inbox, /events, /interaction → rolle.sock; Ingest prüft Schlüssel dort
├── cards.py              # unverändert bis auf `pending` (DSL 1.5)
└── web/                  # Web-UI: Gerätecookie, Ereignis `zustand`, Hinweis „Browser anmelden“
playdate/source/          # Phase 2: Kopplung mit Gerätecode
```

**Structure Decision**: eigener Ordner `karten/` neben `broker/` und `server/`, weil es ein eigener Dienst ist; Renderer und Prüfung bleiben in `server/` und werden importiert (eine Quelle, Paritätstests bleiben).

## Phasen und Aufwand

Aufwand in Arbeitstagen der Bau-Rolle (grob, inkl. Tests, Doku, arc42).

| Phase | Inhalt | Ergebnis für den Nutzer | Aufwand |
| --- | --- | --- | --- |
| 1 Kern und Migration (MVP) | Dienst, Datenbank, `rolle.sock`, `pocket-card` umgestellt, Registry mit Schlüsseln, Bestandsübernahme (`PDC_TOKEN`, Web, Karten aus `cards` mit gleicher `seq`), Matrix und Auswahl, Profile Web/Playdate, SSE und Abruf, Weiterleitungen in pocket-server, Protokoll, 30-Tage-Aufräumen, `pocket-status` | Nichts ändert sich sichtbar; Vertraulichkeit und Matrix wirken schon (per CLI) | 3 |
| 2 UI `/karten/` (MVP) | Geräteliste, Kopplung (Gerätecode, Browser, Schlüssel einmal), Sperren, Matrix mit Freigaben und Vorgaben, Verlauf mit Vorschau, Testkarte, Protokoll; Frontdoor-Seite `owner-only`, Zonenregel; Web-UI mit Gerätecookie; Playdate-Kopplung | Geräte selbst anmelden und steuern | 3 |
| 3 PicPak und Abgleich (MVP) | PicPak-Adapter (Spec-020-Logik, Sammelzeit, Identität `dienst:pocket-karten`, Anfrage beim Broker, Übergabe von `pocket-frame-push`), Vormerkung und abgeleitete Fassungen, Ereignis `zustand`, DSL 1.5 `pending` | Abhaken überall sofort, Rahmen inklusive | 2 |
| 4 Härtung (optional) | Step-up von außen wie beim Broker, Bestandsschlüssel abkündigen, eigene Kennung mit H1 | Anmelden auch unterwegs | 1–2 |
| 5 Weitere Adapter (später) | E-Ink mit Abruf (≈ 1), G1 (≈ 3, je nach Weg), Rabbit R1 (≈ 2, braucht Entscheidung zu offener Frage 4), Kurztext-Profil | weitere Geräte | je 1–3 |

MVP = Phasen 1–3 (≈ 8 Arbeitstage). Jede Phase ist einzeln einspielbar; nach Phase 1 laufen alle Geräte wie vorher.

**Reihenfolge beim Einspielen**: (a) Phase 1 mit `sudo pocket-update`; `pocket-status` zeigt Bestandsgeräte. (b) Phase 2; Nutzer koppelt Playdate und Browser neu, sperrt Bestand. (c) Phase 3: Adapter fragt Freigabe beim Broker an; Nutzer gibt frei; nach erstem Erfolg schaltet `setup-host.sh` `pocket-frame-push` ab; Nutzer entzieht dessen alte Freigabe.

## ADR-Skizze

Nummern werden bei der Umsetzung vergeben (nach den ADRs paralleler Specs, voraussichtlich ab 58).

| ADR | Entscheidung | Verworfene Alternativen |
| --- | --- | --- |
| A Kartenverteiler als eigener Dienst | `pocket-karten.service` mit eigener SQLite, Sockets `rolle`, `web`, `intern`; ersetzt Device-Gateway (Spec 004) und `pocket-frame-push` (ADR 53 abgelöst) | Modul in pocket-server (kein eigener Zustand, keine eigene Broker-Identität); Nachrichtendienst NATS/Redis (zu groß); PicPak als eigener Prozess weiter (zwei Stellen für Auswahl und Abgleich) |
| B Quelle aus Prozess-Identität | `SO_PEERCRED` + cgroup wie beim Broker; gemeinsames Modul | Angabe `--from` (fälschbar); Token je Rolle (Verwaltung, Leck) |
| C Matrix plus Vertraulichkeit | Schalter je (Typ, Gerät), Freigabe je Gerät, Vorgabe je Quelle, Karte verschärft nur; neue Typen AUS, neue Geräte AUS | Themen-Abos aus Spec 004 (kein Begriff von Vertraulichkeit); Regeln als Ausdrücke (zu mächtig für einen Nutzer); Schwärzen statt Zurückhalten (Kartenlayout leidet, Inhalt ahnbar) |
| D Geräteschlüssel und Kopplung | `pkd_<id>_<256 Bit>`, nur SHA-256, sperrbar mit Trennen ≤ 5 s; Gerätecode nach RFC 8628; Browser mit `HttpOnly`-Cookie; Bestandsgerät aus `PDC_TOKEN`-Hash | harter Schnitt (Ausfall); Token im Klartext übernehmen; nur Befehl am Server (umständlich) |
| E Profile und Render-Pipeline | einmal prüfen, je Profil einmal rendern, Darstellung mit Vormerkungen, Renderer aus `server/` wiederverwendet | Rendern je Gerät; node auf dem Server für `render.js` |
| F Abgleich über Server-Vormerkung | Vormerkung als abgeleitete Fassung, sofort an alle; Rolle bestätigt und gilt | nur lokales „vorgemerkt“ (Wunsch nicht erfüllt); auf Rolle warten (Quota-Pause) |
| G Rechte auf `/karten/` | `owner-only`; Tailnet alles; außen nur rechte-mindernd, rechte-erweiternd erst mit eigenem Step-up | alles außen mit Sitzung (gestohlene Sitzung koppelt ein Gerät); Step-up über pocket-server (unter H1 fälschbar, vgl. ADR 47); nur Tailnet (kein Sperren unterwegs) |
| H Antwortweg | Concierge über Auftragsschlange von pocket-server, andere Rollen per `pocket-inbox` | alles per `pocket-inbox` (Concierge verliert Job und Quota-Verhalten); Rollen holen ab |

## Risiken

| Risiko | Gegenmaßnahme |
| --- | --- |
| Doppel-Upload bei Übergabe von `pocket-frame-push` | Übergabe-Marke: Adapter lädt erst nach eigener Freigabe; `pocket-frame-push` wird im selben `setup-host.sh`-Lauf abgeschaltet; Hash-Vergleich verhindert gleiche Bilder; Rahmendienst begrenzt ohnehin |
| Bestandsschlüssel bleibt ewig aktiv | Warnung in `pocket-status` und auf `/karten/`; Abkündigung in Phase 4 |
| Datenbank unter Pocket-Kennung lesbar für Rollen (H0) | wie pocket-server heute; eigene Kennung mit H1 vorgesehen |
| Ausfall des Kartenverteilers = keine Karten | `Restart=always`; pocket-card wartet; Abruf 503 statt leer; `pocket-status` |
| Typ-Ableitung ordnet alte Karten falsch ein | Bestandsgeräte haben alle Typen AN; Ableitung im Test mit echten Kartenformen aus `docs/karten-dsl.md` |
| Zwei Renderer laufen auseinander | unverändert: Paritätstests (Spec 014/021) |
