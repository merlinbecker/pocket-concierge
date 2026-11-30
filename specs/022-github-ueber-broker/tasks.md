# Tasks: GitHub über den Broker („Fähigkeit statt Geheimnis“)

**Input**: `specs/022-github-ueber-broker/` (spec.md mit den Entscheidungen des Nutzers vom 2026-11-30, plan.md, research.md, data-model.md, contracts/github-broker.md)

**Tests**: ja (Verfassung V): pytest mit Attrappen für GitHub (REST, GraphQL, Smart HTTP über ein lokales `git http-backend`), echtes `git` und `gh` gegen die Attrappe, Host-Test mit Attrappen-Home, shellcheck. Kein Netz.

**Umfang**: Phasen 0–5 des Plans. Phase 6 (Architektur-UI) und Phase 7 (GitHub App) später. Die echte Umstellung auf dem Server macht der Nutzer nach Probe und Okay; `pocket-update` stellt nichts um (Standard „direkt“).

## Phase 0: Spike

- [x] T001 `sock_diag` aus Python: cgroup-ID des Client-Sockets für ein Loopback-4-Tupel, Pfad über die Inode unter `/sys/fs/cgroup` (research.md, Abschnitt 12)
- [x] T002 `gh` 2.45 mit `http_unix_socket`: Kopfzeilen (`Host`, `Authorization: token <platzhalter>`, `Connection: close`, `Accept-Encoding: gzip`), `gh auth status` fragt `GET /`
- [ ] T003 Smart HTTP gegen `git http-backend`: Ref-Befehle vor dem Pack, `report-status` mit `ng` über Sideband, Meldung bei 403 (`text/plain`), Quarantäne mit `index-pack --fix-thin` und Alternates (Tests in Phase 3)

## Phase 1: Broker-Kern (US2, US3, US4)

- [x] T004 [US3] `broker/pocket_broker/github/store.py`: Tabellen `github_repos`, `github_context`, `github_requests` (data-model.md)
- [x] T005 `broker/pocket_broker/github/token.py`: Token-Quelle (PAT aus OpenBao, kurzer Speicher), Geheimnistyp `kind=github` in `core.put_secret` (Art und letzte vier Zeichen, Rotationsstand)
- [x] T006 [US2] `broker/pocket_broker/github/rules.py`: kanonische Aktion, Regeltabelle REST, Push-Operationen, Klassen, Überschreibungen je Operation (fest: Force-Push, Löschen)
- [x] T007 [US2] [US4] `broker/pocket_broker/github/service.py`: Entscheidung (Liste, Profil, Klasse), Freigabe-Anfragen mit Bindung (einmalig, 60 min, keine Doppelten, höchstens 10), Arbeitskontext, Repo-Anfragen, Protokoll (Lesen zusammengefasst), Hinweise, Status
- [x] T008 [US3] `broker/pocket_broker/roleapi.py`: `/v1/github/*` (status, repo-request, context, requests, purpose, warte, probe)
- [x] T009 [US3] `broker/pocket_broker/web.py`, `static/github.js`, `index.html`: Bereich „GitHub“ (Token, Repo-Listen, Vorschläge, Regeln, Freigaben, Rotation)
- [x] T010 `host/lib/pocket_github.py`, `host/bin/pocket-github`: `status`, `repos`, `repo anfragen`, `zweck`, `anfragen`, `warte`
- [x] T011 [P] `broker/tests/test_github_core.py`: Regeln, Entscheidung, Bindung, Verbrauch, Verfall, Liste, Profil, Sperre, Rollen-API, Seite

## Phase 2: API-Eingang `gh.sock` (US1, US2, US6)

- [ ] T012 `broker/pocket_broker/github/graphql.py` mit `graphql-core`: Operation, Felder der obersten Ebene (Aliase, Fragmente), Repo aus `repository(owner:, name:)` und Knoten-IDs, Positivliste
- [ ] T013 `broker/pocket_broker/github/api.py`: Klartext-HTTP am Unix-Socket, Host-Liste (Token nur für `api.github.com`, `uploads.github.com`), Inhalts-Hosts ohne Token, Weiterleitungen nicht folgen, Bereinigung, Fehler im Format von GitHub, Bindung mit Live-Werten (Kopf-Commit beim Merge)
- [ ] T014 `broker/requirements.txt`: `graphql-core` (festgelegt wie die übrigen Pakete)
- [ ] T015 [P] `broker/tests/test_github_api.py`: REST und GraphQL mit Attrappe, Ablehnungen (fremdes Repo, Merge ohne Freigabe, unbekanntes Schreiben, nur lesen), Token nie in Antworten; Ende-zu-Ende mit echtem `gh`

## Phase 3: Git-Gateway (US1, US2)

- [ ] T016 `broker/pocket_broker/github/peer_tcp.py`: Identität per `sock_diag` (nur `127.0.0.1`, nur bekannte cgroups)
- [ ] T017 `broker/pocket_broker/github/mirror.py`: Spiegel je Repo, Quarantäne, Fast-Forward, Workflow-Pfade (gegen alten Stand und Default-Branch)
- [ ] T018 `broker/pocket_broker/github/gateway.py`: Smart HTTP (`info/refs`, `git-upload-pack`, `git-receive-pack`), Streaming, Ref-Regeln, `report-status`, Basic-Auth mit Token nach oben, Bereinigung der Antwort mit gleicher Länge
- [ ] T019 `broker/pocket_broker/serve.py`, `config.py`: beide Eingänge starten (`PKB_GITHUB`, `PKB_GIT_PORT`)
- [ ] T020 [P] `broker/tests/test_github_gateway.py`: echtes `git` gegen `git http-backend` hinter der Attrappe: Klon, Branch, Fast-Forward, Force, Löschen, Tag, Workflow-Datei, Default-Branch nach Regel, Freigabe und Wiederholung, fremdes Repo, unbekannte Identität, Basic-Auth kommt oben an, Token nie bei der Rolle

## Phase 4: Migration, Probe, Rückweg (US5)

- [ ] T021 [US5] `pocket-github probe` (isolierte Konfiguration, Ergebnis an den Broker) und `pocket-github inventur` (nur Fundorte, nie Werte)
- [ ] T022 [US5] `host/lib/githubmode.sh`, `host/bin/pocket-github-mode` (`status`, `broker`, `direkt`, `bestaetige-rotation`): Sicherung root-eigen, idempotent, `broker` nur nach grüner Probe
- [ ] T023 `host/systemd/pocket-broker.service` (`AF_NETLINK`), `host/lib/broker.sh` (Schalter, Statuszeile GitHub), `host/bin/pocket-status`
- [ ] T024 [P] `host/tests/test-github-mode.sh` (Attrappen-Home, hin und zurück, idempotent, Inventur), `.github/workflows/host.yml`, `broker.yml`

## Phase 5: Rotation, Doku, arc42

- [ ] T025 `docs/anleitung-github-broker.md` (nur Platzhalter): PAT eintragen, Listen, Probe, Umstellung, Rückweg, Rotation und Widerruf
- [ ] T026 arc42 3, 5, 6, 7, 8, 9 (neue ADR, ADR 22 abgelöst, ADR 9 präzisiert), 11, 12, 13
- [ ] T027 `docs/rollen.md`, `host/templates/bauen/CLAUDE.md`, `CLAUDE.md`, Devlog 2026-11-30, Backlog

## Später

- Phase 6: Profil „nur lesen“ für `dienst:pocket-architektur` (Spec 019, Phase 5)
- Phase 7: GitHub App als Token-Quelle
- `frei-nach-ci` ist gebaut, aber erst sinnvoll, wenn Checks auf Feature-Branches laufen

## Abhängigkeiten

Phase 0 → 1 → (2 und 3 unabhängig) → 4 → 5. Jede Phase ist für sich einspielbar; bis zum Umschalten durch den Nutzer ändert sich am Alltag der Rollen nichts.
