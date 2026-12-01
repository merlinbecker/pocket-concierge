# Implementation Plan: Architektur-UI, Diagramme mit PlantUML C4

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/). Grundlagen: Spec 005 (Broker, Rollen-Schnittstelle), 011 (Frontdoor, `pocket-site`), 016 (H1), 018 (Zonen).

**Stand**: Freigegeben am 2026-11-30 mit vier Entscheidungen des Nutzers (unten). Aufgaben: [tasks.md](tasks.md). Phasen 0–4 werden gebaut, Phase 5 ist zurückgestellt.

## Entscheidungen des Nutzers (2026-11-30) und Abweichungen vom ersten Entwurf

| Nr. | Entscheidung | Folge für diesen Plan |
| --- | --- | --- |
| 1 | **Keine SVGs im Repo.** Diagramme nur als ```` ```plantuml ````-Blöcke im Markdown der Kapitel, keine eigenen `.puml`-Dateien. Gerendert wird nur auf dem Server beim Bau der Seite. Die CI prüft Renderbarkeit, DIN A4 hochkant (≤ 800 × 1200 px) und „kein Mermaid“. | Entfällt: `docs/arc42/diagramme/`, Prüfsummen-Kommentar im SVG, Aktualitätsprüfung, Render-Skript für eingecheckte SVGs. Neu: `tools/plantuml/pumldoc.py` (Blöcke finden, prüfen, rendern; dieselbe Funktion nutzt der Generator). Includes nur über Namen (`!include C4_Container.puml`, `!include stil.puml`), aufgelöst über `plantuml.include.path` auf die lokale Kopie. |
| 2 | **Sequenzen verdichten** auf 8–10 Abläufe mit Fokus auf das Warum. | wie geplant (Phase 2). |
| 3 | **Java und Graphviz auf dem Server**, `plantuml.jar` MIT mit Version und SHA-256. | wie geplant (Phase 4). |
| 4 | **Phase 5 jetzt nicht bauen.** GitHub-Aktionen sollen nur über den Broker laufen, als Fähigkeit statt Geheimnis (Konzept beim Nutzer). Kein Lese-Token. | Entfällt vorerst: Sammler mit GitHub, `/v1/pending`, `pocket-activity`, Hooks, Unit `pocket-architektur.service`. Die Startseite zeigt „Laufend“ und „Freigaben nötig“ aus lokalen Quellen (laufendes `pocket-update`, Zahlen aus `/run/pocket-broker/status.json`), GitHub als „Status folgt“. Den kleinen `status.json` schreibt der Bau-Dienst bei jedem Lauf mit. ADR 56 statt ADR 55 (Status ohne Token, GitHub zurückgestellt; endgültig ADR 57, siehe unten). |

Weitere Festlegungen bei der Umsetzung:

- **Ausgabeort**: `<home>/sites/architektur/` (unter `POCKET_CONCIERGE_SITES_ROOT`, nicht versteckt, wie `pocket-site` verlangt), Cache unter `<home>/.cache/pocket-architektur/`. Weil die Frontdoor Symlinks nicht folgt (`disable_symlinks`) und das Ziel beim Anmelden auflöst, gibt es keinen Symlink-Tausch: Der Generator baut in den Cache und gleicht dann Datei für Datei ab (neu schreiben per `rename`, Veraltetes löschen).
- **Neubau**: ganz, sobald sich `HEAD` eines Repos, die Repo-Liste oder die Werkzeugkette ändert; Diagramme kommen aus dem Cache nach Prüfsumme, deshalb kostet ein Neubau ohne neue Diagramme unter einer Sekunde je Repo. Inkrementell je Repo lohnt bei einer Handvoll Repos nicht.
- **Unit**: `pocket-architektur.service` (oneshot, Generator und lokaler Status) mit `pocket-architektur.timer` jede Minute; kein zweiter Dienst.
- **Seiten als `.html`-Dateien** mit relativen Links (die Frontdoor liefert statische Seiten ohne SPA-Rückfall nur als vorhandene Dateien aus).
- **Schalter**: `POCKET_CONCIERGE_ARCHITEKTUR` Standard `1` (siehe Annahmen der Spec: nur lesend, ohne Netz, hinter dem Login). `0` schaltet Timer und Seite ab, die Pakete bleiben.
- **Zone**: beim ersten Anmelden `public`; eine später mit `pocket-site zone` gesetzte Zone bleibt bei `pocket-update` erhalten.
- **CSP**: als `<meta>` in jeder Seite (`default-src 'self'`, kein Inline-Skript, kein Inline-Stil); `frame-ancestors` liefert die Frontdoor ohnehin als Kopfzeile. Keine Änderung an der Frontdoor nötig.

## Summary

Ein eigener statischer Generator (`host/lib/archsite/`, Python mit `markdown-it-py`) baut aus den Git-Ständen aller Repos der Bau-Rollen eine Docs-Oberfläche mit Seitenleiste, Suche, Spec-Übersicht und arc42-Kapiteln und legt sie in ein Ausgabeverzeichnis, das `pocket-site` als `/architektur/` (Zone `public`) ausliefert. Ein Sammler im selben Dienst schreibt jede Minute `status.json` aus GitHub (über `pocket-secret http`, Lese-Token im Broker), einer neuen lesenden Broker-Route `/v1/pending` und Aktivitätsdateien der Rollen (`pocket-activity`). Diagramme werden mit `plantuml.jar` (MIT-Variante), Java und Graphviz lokal gerendert, in der CI und beim Bau. Die Verfassung bekommt Prinzip VIII; alle Mermaid-Diagramme in `docs/` werden auf PlantUML C4 umgestellt.

## Technical Context

**Language/Version**: Python 3.11+ (Generator, Sammler, Broker-Route), Bash (Host, Werkzeuge), JavaScript ohne Build (Suche, Status), PlantUML

**Primary Dependencies**: `markdown-it-py` 3.x (apt `python3-markdown-it`, CI per pip); Java (`default-jre-headless`), Graphviz (`graphviz`), `plantuml-mit` mit festgelegter Version und SHA-256; C4-PlantUML als Kopie im Repo. Keine Browser-Bibliothek, kein CDN.

**Storage**: Dateien: Ausgabe unter `<home>/.local/share/pocket-concierge/architektur/` (Platzhalter, genauer Ort in tasks), `status.json` dort, Cache der gerenderten SVGs je Prüfsumme, `.pocket/activity.json` je Rolle.

**Testing**: pytest (`host/tests/test_archsite_*.py` mit Attrappen-Repos aus `git init` im Temp-Ordner, Attrappen für `pocket-secret` und den Broker-Socket), `broker/tests/test_roleapi.py`, node für Such- und Status-JS, `tools/plantuml/check.py`, shellcheck, CI „Docs“.

**Target Platform**: Linux-Server (Ubuntu 24.04), Browser auf Telefon und Rechner.

**Project Type**: Host-Dienst plus statische Web-Seite.

**Performance Goals**: Neubau eines Repos < 30 s inklusive Diagrammen (ein JVM-Aufruf); Prüflauf ohne Änderung < 1 s; Seite < 300 KB je Kapitel ohne Diagramme.

**Constraints**: kein Token im Browser, keine externen Ressourcen, nur committete Inhalte, kein Netz für den Bau, Quota-neutral (kein Claude-Aufruf).

**Scale/Scope**: eine Handvoll Repos, je bis zu einigen Dutzend Specs und 15 arc42-Kapiteln.

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch | Keine Repo-Namen, Pfade oder Rollennamen im Code; Entdeckung über Rollentyp, Beispiele mit Platzhaltern (`beispiel-app`, `<owner>/<repo>`). ✅ |
| II. Dünner Client | Playdate nicht berührt; die Seite ist statisch. ✅ |
| III. Robust | Jede Quelle fällt einzeln aus; kaputte Diagramme oder Dateien brechen den Bau nicht; atomares Schreiben. ✅ |
| IV. Host idempotent | apt-Pakete, Jar mit Prüfsumme, Units, `pocket-site add … --replace` nur bei Abweichung; alles über `pocket-update`. ✅ |
| V. Testbar | Attrappen für Git-Repos, GitHub (`pocket-secret`), Broker-Socket, PlantUML (Render-Attrappe per `PATH`). ✅ |
| VI. Sparsam und sicher | Kein Claude-Aufruf; GitHub nur über den Broker mit Lese-Token, ETags, 5-Minuten-Takt; Dienst ohne Netz bzw. nur Unix-Sockets. ✅ |
| VII. arc42 | Kapitel 4–14 betroffen (siehe Spec). Ausnahme auf Wunsch des Nutzers: Übernahme erst nach Freigabe dieser Spec, dann im selben Commit wie der Code. ✅ |
| VIII (neu) | wird mit diesem Feature eingeführt und sofort angewandt. ✅ |

Keine Verletzung; „Complexity Tracking“ entfällt.

## ADR-Skizzen (für Kapitel 9, nach Freigabe)

*Nummern bei der Übernahme: 53 und 54 haben inzwischen Spec 020 und 021 belegt. Endgültig gelten ADR 55 (Architektur-Seite), ADR 56 (Diagramme) und ADR 57 (Status ohne Token), siehe [Kapitel 9](../../docs/arc42/15-anhang.md#b-alle-architekturentscheidungen). Die Überschriften unten tragen die Arbeitsnummern.*

**ADR 53 (heute ADR 55) – Architektur-UI als statische Seite aus eigenem Generator.** Eigener Python-Generator mit `markdown-it-py`, Ausgabe über `pocket-site --static` unter `/architektur/`, Status als `status.json` von einem Sammler. *Alternativen*: MkDocs Material (fertige Suche und Navigation, aber rund 25 pip-Pakete im venv, ein Projekt je Repo, Spec-Phasen und Status ohnehin selbst zu bauen, rohes HTML schwer abzuschalten, Zukunft von MkDocs 1.x unsicher); Docusaurus (Node mit Hunderten Paketen, schwerer Build auf dem Server); dynamisch in pocket-server (mehr Code an der Anmeldestelle der Frontdoor, kein Vorteil, weil sich Inhalte nur mit Commits ändern). *Begründung*: ein Distributionspaket, volle Kontrolle über Sicherheit und Datenschutz, gleicher Stil wie die Web-UI ohne Build. *Preis*: Suche und Navigation sind schlichter als bei Material und selbst zu pflegen.

**ADR 54 (heute ADR 56) – Diagramme nur als PlantUML mit C4-PlantUML, lokal gerendert (Regel für alle Repos).** ~~`.puml` neben eingechecktem SVG mit Prüfsumme~~ (Entscheidung 1: nur ```` ```plantuml ````-Blöcke im Markdown, gerendert beim Bau), gemeinsamer Stil für DIN A4 hochkant (viewBox ≤ 800 × 1200), PlantUML-MIT-Jar mit SHA-256, Java und Graphviz aus der Distribution, C4-PlantUML als Kopie mit Lizenz, Sicherheitsprofil `ALLOWLIST`. *Alternativen*: Mermaid behalten (GitHub rendert es, aber C4 dort experimentell und Layout kaum steuerbar; im Browser bräuchte die UI Mermaid-JS); PlantUML-Server dauerhaft (Speicher ohne Nutzen); öffentlicher Renderer (verboten, private Repos); C4 aus der PlantUML-Standardbibliothek (offline, aber Version an das Jar gebunden). *Begründung*: Regel des Nutzers; einheitliche, druckbare Diagramme mit Fokus auf das Warum. *Preis*: Java und Graphviz auf Server und in der CI; Autoren müssen vor dem Commit rendern.

**ADR 55 (heute ADR 57) – Status ohne Token im Browser** (zurückgestellt, Entscheidung 4; gebaut wird nur der lokale Teil). Sammler als Dienst `pocket-architektur` holt GitHub über `pocket-secret http` (Lese-Token `github-lesen`, Freigabe für `dienst:pocket-architektur`), offene Broker-Anfragen über `/v1/pending` (ohne Zweck), Unteragenten aus `pocket-activity`; Ergebnis als `status.json`. *Alternativen*: `gh` mit dem PAT der Bau-Rolle (Schreibrechte, am Broker vorbei); Browser fragt GitHub (Token im Browser); Browser fragt `/broker/api/state` (nur Eigentümer, zu viel Inhalt). *Preis*: ein weiteres Token beim Nutzer, Status bis zu 5 Minuten alt.

## Entwurf

### Bausteine

```text
host/lib/archsite/__init__.py
host/lib/archsite/discover.py    Rollen vom Typ bauen scannen, architektur.conf, Git-Metadaten
host/lib/archsite/gitread.py     Dateien nur aus HEAD lesen (git ls-tree, git show), Größenlimit
host/lib/archsite/specs.py       Phase, Fortschritt, offene Fragen, Warum, Wann
host/lib/archsite/markdown.py    markdown-it-py ohne HTML, Anker, Aufgabenlisten, Link-Umschreibung
host/lib/archsite/diagrams.py    SVG-Prüfsumme, Render über tools/plantuml (falls vorhanden), Größenprüfung
host/lib/archsite/build.py       Seiten, Menü, Suchindex, Ausgabe atomar (neues Verzeichnis, dann Symlink-Tausch)
host/lib/archsite/status.py      Sammler: GitHub über pocket-secret, Broker /v1/pending, activity.json, Sperrdatei
host/lib/archsite/cli.py         pocket-architektur build|status|check
host/lib/archsite/static/        site.css, site.js (Navigation, Suche, Status), hell und dunkel
host/lib/archsite/templates/     HTML-Gerüste (string.Template, keine Template-Engine)
host/bin/pocket-architektur      Aufruf des CLI
host/bin/pocket-activity         Aktivitätsdatei schreiben (Python-Standardbibliothek)
host/lib/architektur.sh          setup-host-Teil: Pakete, Jar, Units, pocket-site
host/systemd/pocket-architektur.service + .timer        Sammler (Identität dienst:pocket-architektur), jede Minute
host/systemd/pocket-architektur-bau.service + .timer    Generator, jede Minute, PrivateNetwork=yes
broker/pocket_broker/roleapi.py  GET /v1/pending
broker/pocket_broker/core.py     pending_summary()
tools/plantuml/render.sh         rendert alle .puml unter docs/, schreibt puml-sha256 ins SVG
tools/plantuml/check.py          Syntax, Prüfsumme, Größe, keine Remote-Includes, kein Mermaid
tools/plantuml/stil.puml         gemeinsamer Stil (A4 hochkant)
tools/plantuml/c4/               Kopie C4-PlantUML (festgelegte Version) + LICENSE + VERSION
tools/plantuml/plantuml.lock     Version und SHA-256 der Jar
.github/workflows/docs.yml       CI „Docs“
docs/arc42/diagramme/*.puml|svg  migrierte Diagramme
host/templates/bauen/CLAUDE.md   Regel für alle Repos, pocket-activity, Hooks
.specify/memory/constitution.md  1.2.0, Prinzip VIII
CLAUDE.md                        angeglichen
```

### Ablauf Bau (jede Minute)

1. Rollen vom Typ `bauen` aus der Umgebungsdatei, Repos finden, `architektur.conf` anwenden.
2. Je Repo `HEAD` mit dem letzten Bau vergleichen; unverändert → überspringen.
3. Geänderte Repos: Dateien aus `HEAD` lesen (FR-003), Specs auswerten, Kapitel rendern, Diagramme prüfen bzw. rendern (Cache nach Prüfsumme).
4. Menü, Startseite und Suchindex neu; Ausgabe in ein neues Verzeichnis, dann atomarer Tausch des Symlinks `current`, den `pocket-site` ausliefert.

### Ablauf Status (jede Minute)

1. Aktivitätsdateien der Bau-Rollen, Sperrdatei von `pocket-update`.
2. `/v1/pending` am Broker-Socket.
3. Alle 5 Minuten je Repo GitHub über `pocket-secret http` (ETags im Cache-Ordner des Dienstes).
4. `status.json` atomar schreiben.

### Seitenstruktur

```text
/architektur/                       Startseite: Laufend, Freigaben nötig, Repos mit Plaketten
/architektur/r/<key>/               Repo-Übersicht: Zweig, Commit, offene Specs, Links
/architektur/r/<key>/specs/         Spec-Übersicht (offen, abgeschlossen)
/architektur/r/<key>/specs/<NNN-name>/        spec, plan, research, tasks als Reiter
/architektur/r/<key>/arc42/<kapitel>/         Kapitel mit Inhaltsnavigation, vor/zurück
/architektur/suche.json, status.json, static/
```

### Sicherheit

- Markdown ohne rohes HTML, Link-Prüfung, SVG nur per `<img>`, CSP als `<meta>` und zusätzlich als Kopfzeile, falls `pocket-site` das je Seite erlaubt (sonst Erweiterung des Generators der Frontdoor um eine Seitenoption `csp`).
- Ausgabe enthält keine Serverpfade (Test durchsucht die Ausgabe nach dem Attrappen-Home und nach Attrappen-Tokens).
- Dienste: `ProtectSystem=strict`, `ProtectHome=read-only`, `ReadWritePaths=` nur Ausgabe und Cache, `NoNewPrivileges=yes`; Bau mit `PrivateNetwork=yes`.
- H1: Leserechte auf die Rollenverzeichnisse über eine Gruppe; Details in tasks nach Prüfung von `host/lib/hardening.sh`.

## Diagramme migrieren (dieses Repo)

1. Werkzeugkette und Stil (`tools/plantuml/`), CI „Docs“ für alle ```` ```plantuml ````-Blöcke.
2. Kapitel 3, 5, 7, 8: Kontext, Container, Komponenten, Verteilung als C4 (je höchstens ein bis zwei Diagramme pro Sicht).
3. Kapitel 6: 24 Sequenzen auf etwa 8–10 verdichten (Standard laut offener Frage 3), Rest als Text bzw. Tabelle.
4. `vision.md`, `rollen.md`, `bootstrap.md`.
5. CI-Prüfung „kein Mermaid“ scharf schalten.

Jedes Diagramm bekommt einen Satz „Warum dieses Bild“ im Kapitel; Implementierungsdetails (Dateinamen, Kopfzeilen) gehören in den Text.

## Verfassung in allen Repos

**Dieses Repo** (Teil dieser Spec): Prinzip VIII „Spec Kit, arc42 und Diagramme“, Version 1.2.0 (MINOR), Sync Impact Report im Kopf der Verfassung, `CLAUDE.md` angleichen, Vorlage `host/templates/bauen/CLAUDE.md` ergänzen.

**Andere Repos** (je eine eigene kleine Spec im jeweiligen Repo, später, ein Unteragent je Repo):

1. Spec-Kit-Setup prüfen; fehlt es, `specify init --here --integration claude` und Verfassung aus `CLAUDE.md` (Arbeitsweise der Bau-Rolle).
2. `/speckit-constitution`: Prinzip „Spec Kit, arc42 und Diagramme“ mit gleichem Wortlaut wie hier (Text wird aus diesem Repo übernommen, damit alle Repos dieselbe Regel haben), Version MINOR erhöhen.
3. arc42 anlegen bzw. aufteilen: `docs/arc42/NN-<kapitel>.md`, ein Kapitel je Datei, `README.md` als Index.
4. `tools/plantuml/` aus diesem Repo übernehmen (Kopie mit Version; Abgleich durch das Prüfskript, das die Version meldet).
5. Mermaid-Diagramme migrieren (bekannt: mindestens ein weiteres Repo mit Mermaid), neue Diagramme nur noch PlantUML C4.
6. CI „Docs“ übernehmen und an den Repo-Aufbau anpassen.
7. Ergebnis erscheint automatisch in der Architektur-UI; Plaketten „nicht migriert“ zeigen den Fortschritt.

Reihenfolge: Repos mit vorhandenem Mermaid zuerst, dann die ohne arc42.

## Phasen und Aufwand (grob)

| Phase | Inhalt | Aufwand |
| --- | --- | --- |
| 0 | Verfassung 1.2.0, `CLAUDE.md`, Vorlage der Bau-Rolle | klein |
| 1 | PlantUML-Werkzeugkette, C4-Kopie, Stil, CI „Docs“ | klein bis mittel |
| 2 | Diagramme migrieren (37 Mermaid-Blöcke, verdichtet) | mittel bis groß (größter Brocken, braucht Review des Nutzers) |
| 3 | Generator: Entdeckung, Specs, arc42, Suche, Plaketten, Tests | mittel bis groß |
| 4 | Host: Pakete, Jar, Units, `pocket-site`, `pocket-update` | mittel |
| 5 | **zurückgestellt** (Entscheidung 4). Status: `/v1/pending`, `pocket-activity`, Hooks in der Vorlage, Sammler, GitHub über den Broker | mittel |
| 6 | Doku (`docs/rollen.md`, `docs/bootstrap.md`, Anleitung Lese-Token), arc42 nachziehen, Devlog | klein bis mittel |

Phasen 0–1 und 3 sind unabhängig voneinander; 2 braucht 1; 5 braucht 3 (Ausgabeort) und das Lese-Token des Nutzers. Jede Phase ist für sich einspielbar (`sudo pocket-update`).

## Project Structure

### Documentation (this feature)

```text
specs/019-architektur-ui/
├── spec.md
├── research.md
├── plan.md
├── data-model.md
├── contracts/
│   ├── architektur-conf.md
│   ├── status-json.md
│   ├── broker-pending.md
│   └── activity.md
├── checklists/requirements.md
└── tasks.md            (erst nach Freigabe, /speckit-tasks)
```

### Source Code

Siehe „Bausteine“ oben. **Structure Decision**: Generator und Sammler gehören zum Host (`host/lib/archsite/`), weil sie Rollenverzeichnisse lesen und als Dienste laufen; Diagramm-Werkzeuge unter `tools/plantuml/`, weil sie auch Autoren und CI nutzen und in andere Repos kopiert werden.
