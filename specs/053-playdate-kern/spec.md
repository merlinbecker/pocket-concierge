# Feature Specification: Gemeinsamer Kern der Playdate-App (`playdate/kern/`)

**Feature Branch**: `053-playdate-kern`

**Created**: 2026-12-04

**Status**: umgesetzt (reines Refactoring, Version bleibt 0.7.0)

**Input**: Auftrag des Nutzers (04.12., über den Concierge): Eine zweite Playdate-App in einem eigenen Repo soll denselben Kern nutzen wie die App „Pocket Concierge“: Opus-Aufnahme im C-Teil, gehaltene TLS-Verbindung, TCP-Upload, Sendepuffer bis zur Bestätigung, Netztest und Kopplung per Gerätecode. Der Kern zieht dafür in einen eigenen, in sich geschlossenen Ordner `playdate/kern/`, der später samt Geschichte mit `git subtree split --prefix=playdate/kern` in ein eigenes Repo wandert und von beiden Apps als Submodul oder Subtree eingebunden wird. Reines Refactoring: Verhalten, Protokoll und Version bleiben gleich.

Baut auf Spec 037 (Build in der CI, Kopplung), 047 (Upload am Stück), 048 (Netz, Netztest, TCP) und 049 (Opus im C-Teil) auf. Betroffene arc42-Kapitel: 5 (Bausteine: Kern und App), 8 (Konzepte: Build der Playdate-App).

## Entscheidungen

1. **Schnitt.** In den Kern gehen alle Teile ohne Bezug zur Darstellung der Karten:
   - C: der ganze bisherige C-Teil (`opusrec_core.*`, `fir_taps.h`, `opusrec_alloc.h`, `opus.mk`, Makefile, Linux-Prüfstand `test/`). Die Lua-Anbindung (`main.c`) ist generisch (Tabelle `opusrec`, Mikrofon, Datei, C-Netztest) und heißt im Kern `opusrec_pd.c`. Sie bringt den `eventHandler` mit; eine App mit eigenem C-Code setzt `KERN_APP_EVENTHANDLER` und ruft `kern_opusrec_event` aus ihrem eigenen `eventHandler` auf (Quellen über `APP_SRC`).
   - Lua: `kern.lua` (neu, Konfiguration), `settings.lua` (Adresse und Schlüssel im Datastore, Entwickler-Overlay), `net.lua`, `nettcp.lua`, `netztest.lua`, `pairing.lua`, `opus.lua`, `recorder.lua`, `outbox.lua`. `settings.lua` gehört in den Kern, weil die Kopplung ohne sie nicht auskommt und nichts darin die Karten betrifft. `recorder.lua` geht als Ganzes: Es enthält keinen Teil, der nur zu Pocket Concierge gehört.
   - In der App bleiben `main.lua`, `inbox.lua`, `tiles.lua`, `view.lua`, `renderer.lua` (Darstellung, Karten, Bedienung) und neu `kernsetup.lua` (Konfiguration des Kerns für Pocket Concierge).
2. **Konfiguration.** Ein globales `Kern` mit `Kern.setup{…}` und `Kern.config`. Die Module lesen die Werte erst beim Aufruf, die Reihenfolge der Imports spielt also keine Rolle. Vorgaben: Protokoll und Speicher wie heute (Endpunkte `/rec…`, `/rec/probe`, `/rec/diag`, `/interaction`, `/geraet/v1/kopplung[/abholen]`, Datastore `settings`, `outbox`, `opusrec`, Art `playdate`); Texte für den Nutzer neutral. `kernsetup.lua` setzt alle Werte für Pocket Concierge ausdrücklich, auch die heutigen Texte, den User-Agent und zwei Haken (Kopplungsbildschirm zeichnen, Karte nach 410 vergessen). Ergebnis: dieselben Anfragen, dieselben Texte, dieselben Datastore-Dateien.
3. **Build.** Playdate löst `import` relativ zu `source/` auf, und `pdc` kompiliert nur `source/`. Die App hat deshalb einen eingecheckten symbolischen Link `playdate/source/kern → ../kern/lua` und importiert `import "kern/net"` usw. `pdc` folgt dem Link (lokal mit SDK 3.1.2 geprüft); die Module landen wie bisher in `main.pdz`. Einziger Unterschied im `.pdx`: ein leerer Ordner `kern/`. Die lupa-Tests lesen die Dateien direkt aus `playdate/kern/lua/`. Der Wegwerf-Build mit `config.lua` kopiert `source/` jetzt mit `cp -RL` (Link auflösen).
4. **C-Build.** `make -C playdate/kern/c device-elf`, libopus nach `playdate/kern/c/third_party/` (Workflow, `.gitignore`). Der Prüfstand dekodiert mit `server/opusdec.py`; der Pfad ist im Kern nicht fest: `quality.py` nimmt `OPUSDEC_DIR` und sucht sonst nach oben nach `server/opusdec.py`.
5. **Version** bleibt 0.7.0, buildNumber 10: Das Verhalten ändert sich nicht, die CI braucht keine neue Nummer.
6. **Eigenes Repo, Submodul** (Entscheidung des Nutzers, 04.12.): Der Kern zieht in das öffentliche Repo `merlinbecker/playdate-kern`, mit der Geschichte seiner Dateien (`git filter-repo` aus einem frischen Klon: `playdate/kern/`, vorher `playdate/c/` und die acht Lua-Module unter `playdate/source/`). Dort hat er eigene CI (Lua-Tests, Opus-Prüfstand, pdc mit einer Beispiel-App, Doku), Spec Kit und arc42; der Prüfstand bringt eine kleinste Kopie von `opusdec.py` mit. Pocket Concierge bindet ihn als Git-Submodul unter `playdate/kern` ein (fester Commit), der Link `source/kern → ../kern/lua` bleibt. Die Workflows checken mit `submodules: true` aus (öffentlich, kein Token); der Prüfstand zeigt mit `OPUSDEC_DIR` weiter auf `server/opusdec.py`. Die Lua-Tests der App bleiben hier und prüfen den Kern mit der Konfiguration der App.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Pocket Concierge unverändert (Priority: P1)

Nach dem Umbau verhält sich die App wie 0.7.0: gleiche Anfragen, gleiche Texte, gleiche Datastore-Dateien, gleicher C-Teil.

**Acceptance**: Alle bisherigen Lua-Tests laufen unverändert (nur Ladepfade angepasst); die CI baut das `.pdx` mit `pdex.bin`, der Linux-Prüfstand hält seine Grenzen, die Artefaktprüfung ist grün; die Dateiliste des `.pdx` entspricht der von `main` (plus leerer Ordner `kern/`).

### User Story 2 – Zweite App mit eigener Konfiguration (Priority: P1)

Eine zweite Playdate-App bindet den Kern ein und nutzt eigene Endpunkte, Datastore-Namen und eine eigene Art bei der Kopplung.

**Acceptance**: Test mit `Kern.setup{…}` (anderer Pfad-Präfix, andere Datastore-Namen, andere Art): Puffer und Kopplung schreiben und senden nur an die neuen Namen und Pfade.

### User Story 3 – Kern als eigenes Repo (Priority: P2)

Der Kern liegt im eigenen Repo playdate-kern, ist dort ohne den Rest dieses Repos baubar und getestet, und Pocket Concierge bindet ihn als Submodul ein.

**Acceptance**: CI von playdate-kern grün; hier `playdate/kern` als Submodul, CI „Playdate build“ grün, Dateiliste des `.pdx` unverändert.

### Edge Cases

- Die Tests laden die Module ohne `main.lua`: `kern.lua` und `kernsetup.lua` laden in den Fixtures zuerst.
- Ein Checkout ohne symbolische Links (Windows ohne `core.symlinks`): dort den Ordner `kern/lua` nach `source/kern/` kopieren (README des Kerns).
- Klon ohne `--recursive`: `playdate/kern` ist leer, `source/kern` zeigt ins Leere; `git submodule update --init` (playdate/README.md).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Unter `playdate/kern/` liegt nichts, was nur zu Pocket Concierge gehört (Name, Texte, Haken in die Darstellung); alles davon kommt über `Kern.setup`.
- **FR-002**: Vorgaben des Kerns für Endpunkte und Datastore-Namen sind die heutigen Werte.
- **FR-003**: `kernsetup.lua` setzt für Pocket Concierge alle Werte, sodass Anfragen, Texte und Speicher gleich bleiben.
- **FR-004**: C-Build und Prüfstand laufen aus `playdate/kern/c/`; der Workflow nutzt diese Pfade.
- **FR-005**: `playdate/kern/README.md` beschreibt Zweck, Schnittstelle, Einbindung, Build und die Lizenz von libopus (`docs/third-party/libopus.md`).

## Success Criteria *(mandatory)*

- **SC-001**: `pytest -q playdate/tests` grün, bestehende Tests nur mit geänderten Ladepfaden.
- **SC-002**: CI „Playdate build“ grün (pdc, Artefakt, Opus unter Linux).
- **SC-003**: Neuer Test für eine zweite Konfiguration grün.

## Annahmen

- `pdc` folgt symbolischen Links unter `source/` (geprüft mit SDK 3.1.2 unter Linux); die CI läuft unter Linux und checkt Links als Links aus.
- Die zweite App liegt in einem eigenen Repo und wird hier nicht benannt.
- Das Repo playdate-kern ist öffentlich; das Submodul braucht weder Token noch Secret in der CI.
- Das Verzeichnis `rec/` für Aufnahmen bleibt fest: Es liegt im eigenen Datenordner jeder App, Kollisionen gibt es nicht.
