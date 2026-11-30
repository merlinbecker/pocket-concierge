# Tasks: Architektur-UI, Diagramme mit PlantUML C4

**Input**: `specs/019-architektur-ui/` (spec.md, plan.md mit den Entscheidungen des Nutzers vom 2026-11-30, research.md, data-model.md, contracts/)

**Tests**: ja (Verfassung V): pytest für Generator und Werkzeug, Host-Test mit Attrappen, shellcheck, CI „Docs“ mit echtem PlantUML.

**Umfang**: Phasen 0–4. Phase 5 (GitHub-Status, `/v1/pending`, `pocket-activity`) ist zurückgestellt (Entscheidung 4) und steht unten nur als Merkposten.

## Phase 0: Verfassung und Regeln (US6)

- [x] T001 [US6] `.specify/memory/constitution.md` 1.2.0: Prinzip VIII „Spec Kit, arc42 und Diagramme“ (PlantUML C4 im Markdown, A4 hochkant, Fokus auf das Warum, kein Mermaid, nur lokal gerendert), Sync Impact Report
- [x] T002 [P] [US6] `CLAUDE.md`: Abschnitt „Diagramme“ angleichen
- [x] T003 [P] [US6] `host/templates/bauen/CLAUDE.md`: Regel für alle Repos (Spec Kit, arc42 je Kapitel, PlantUML C4, kein Mermaid)

## Phase 1: Werkzeugkette (US6)

- [x] T004 [US6] `tools/plantuml/c4/`: Kopie C4-PlantUML v2.14.0 (`C4*.puml`, `LICENSE`, `VERSION` mit Quelle und SHA-256 des Archivs)
- [x] T005 [US6] `tools/plantuml/stil.puml` (A4 hochkant, gedeckte Farben, lesbare Schrift), `tools/plantuml/plantuml.lock` (Version, URL, SHA-256 der MIT-Jar)
- [x] T006 [US6] `tools/plantuml/pumldoc.py`: Blöcke finden, Mermaid melden, Includes prüfen (nur Namen der Kopie, keine URL, kein `!includeurl`, keine Standardbibliothek), rendern in einem JVM-Aufruf mit `ALLOWLIST`, Größe ≤ 800 × 1200 prüfen, Cache nach Prüfsumme; CLI `check`, `render`
- [x] T007 [P] [US6] `tools/plantuml/test_pumldoc.py`: Blöcke, Mermaid, Includes, Größe (Attrappe für Java), mit echtem PlantUML, falls vorhanden
- [x] T008 [US6] `host/lib/architektur.sh`: `arch_fetch_jar` (Laden, SHA-256 prüfen), von CI und `setup-host.sh` genutzt
- [x] T009 [US6] `.github/workflows/docs.yml`: Java und Graphviz aus apt, Jar über `arch_fetch_jar` (Cache), `pumldoc.py check`, pytest, shellcheck

## Phase 2: Diagramme umstellen (US6)

- [x] T010 [US6] Kapitel 3, 5, 7, 8: Kontext, Container, Komponenten, Verteilung als C4, Zustände als PlantUML-Zustandsdiagramm
- [x] T011 [US6] Kapitel 6: 24 Sequenzen auf 8–10 Abläufe mit dem Warum verdichten, Rest als Text bzw. Tabelle
- [x] T012 [P] [US6] `docs/vision.md`, `docs/rollen.md`, `docs/bootstrap.md`, `README.md`, Specs 005, 015, 016
- [x] T013 [US6] `pumldoc.py check` über alle Markdown-Dateien grün (kein Mermaid, alles renderbar, A4 hochkant)

## Phase 3: Generator (US1, US2, US3, US4 lokal, US5)

- [x] T014 [US1] `host/lib/archsite/discover.py`: Rollen vom Typ `bauen`, Repos eine Ebene tief, `architektur.conf`, Schlüssel und Doppelungen
- [x] T015 [US1] `host/lib/archsite/gitread.py`: nur `HEAD` (`ls-tree`, `cat-file`), Größenlimit, keine Arbeitskopie
- [x] T016 [US2] `host/lib/archsite/specs.py`: Titel, Status, Phase, Fortschritt, offene Fragen, Annahmen, Warum, Wann
- [x] T017 [US3] `host/lib/archsite/markdown.py`: markdown-it-py ohne HTML, Anker, Aufgabenlisten, Link- und Bildumschreibung, `plantuml`/`mermaid`-Blöcke
- [x] T018 [US3] `host/lib/archsite/build.py`: Seiten, Seitenleiste, Kapitelnavigation, Plaketten, Suchindex, Diagramme über `pumldoc`, Abgleich der Ausgabe; lokaler Status (`status.json`)
- [x] T019 [US5] `host/lib/archsite/static/` (CSS hell/dunkel, JS für Suche, Menü, Status), CSP
- [x] T020 `host/lib/archsite/cli.py`, `host/bin/pocket-architektur` (`build`, `check`, `status`)
- [x] T021 [P] `host/tests/test_archsite.py`: Phasen, Repo-Scan, nur Repo-Inhalte und keine Serverpfade, keine HTML-Injection, gefährliche Links, CSP, Suche, Mermaid-Plakette, Diagramm-Attrappe, Abgleich

## Phase 4: Host

- [x] T022 `host/lib/architektur.sh`: Pakete (`default-jre-headless`, `graphviz`, `python3-markdown-it`), Jar nach `/usr/local/lib/pocket-concierge/plantuml/`, Ausgabe- und Cache-Ordner, Seite `architektur` (Zone beim ersten Mal `public`, später erhalten), Timer an/aus, Statuszeile
- [x] T023 `host/systemd/pocket-architektur.service` + `.timer` (jede Minute, `PrivateNetwork=yes`, `ProtectSystem=strict`, Schreiben nur Ausgabe und Cache)
- [x] T024 `host/setup-host.sh` (Abschnitt 6a vor der Frontdoor), `host/bin/pocket-status`
- [x] T025 [P] `host/tests/test-architektur.sh`, `.github/workflows/host.yml`

## Phase 6 (Teil): Doku

- [x] T026 arc42 4, 5, 6, 7, 8, 9 (nächste freie ADR-Nummern), 11, 12, 13, 14
- [x] T027 `docs/anleitung-architektur.md`, `docs/rollen.md`, `docs/bootstrap.md`, Devlog 2026-11-30, Backlog

## Nachtrag 2026-11-30: Unterordner, kaputte Links, Testfix (FR-070 bis FR-076)

- [x] T030 `host/lib/archsite/build.py`: Unterordner von `docs/arc42/` bis zwei Ebenen (Seiten, Gruppen im Menü, Übersicht, Blättern im Ordner, Ordner-Links), Grenze 500 Dateien
- [x] T031 `host/lib/archsite/markdown.py`, `build.py`: Zeile je Link, Prüfung relativer Links und Bilder gegen den Baum an `HEAD`, Seite `links.html`, Plaketten in Menü, Übersicht, Startseite und Seite
- [x] T032 `host/lib/archsite/cli.py`: `pocket-architektur links <pfad>`, Anzahl in Log, `status` und `check`
- [x] T033 [P] `host/tests/test_archsite.py`: Unterordner und Grenzen, Link-Umschreibung, Erkennung kaputter Links mit Zeile, keine Pfade außerhalb, CLI
- [x] T034 [P] `host/tests/test-pocket-card.sh`: `PKK_ROLE_SOCKET` im Testverzeichnis
- [x] T035 Doku: `docs/anleitung-architektur.md`, Devlog 2026-11-30; kaputte Links in pocket-concierge außerhalb von `docs/arc42/` (keine gefunden)

## Zurückgestellt (Phase 5, Entscheidung des Nutzers)

- Sammler mit GitHub über den Broker (Konzept „Fähigkeit statt Geheimnis“ steht aus)
- Broker-Route `GET /v1/pending`
- `pocket-activity` und Hooks für Unteragenten in der Vorlage
