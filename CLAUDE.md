# CLAUDE.md

## Projekt
Voice-Thin-Client für einen selbst gehosteten Claude-Code-Agenten. Playdate = dünner Client (Aufnahme, Puffer, Upload, Rendern). Alle Logik liegt auf dem Server. Teil von Pocket Concierge, einem 24/7-Assistenten auf Basis von Claude Code. Architektur: `docs/arc42/` (ein Dokument pro Kapitel), Vision und Scope: `docs/vision.md`.

## Arbeitsweise
Spec-Driven Development mit [GitHub Spec Kit](https://github.com/github/spec-kit): Grundsätze in `.specify/memory/constitution.md`, Features unter `specs/`. Ablauf: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`. Kein Code ohne Spec und Plan.

## Sprache
Doku, Kommentare und Commit-Messages auf Deutsch. Bezeichner im Code auf Englisch.

## Prinzipien
- Client so dumm wie möglich: Neue Darstellungen kommen über die Karten-DSL (`docs/karten-dsl.md`), nicht über Client-Updates.
- Spracherkennung als austauschbarer Provider: lokal (faster-whisper/whisper.cpp, Standard) oder Voxtral-API. Audio geht nur an Drittanbieter, wenn die Instanz das explizit konfiguriert.
- Store-and-forward: Jede Aufnahme hat eine ID, wird in nummerierten Chunks idempotent hochgeladen und kann nach Abbruch fortgesetzt werden.
- Asynchron: Upload, Transkription und Agent sind über eine Queue entkoppelt.
- Agent-Ausgaben immer validieren. Kaputtes JSON wird zur Textkarte, nie zum Absturz.
- Externe Tools nie direkt an den Agenten hängen, sondern über den Rechte- und Tool-Broker.
- Generisch bleiben: Keine persönlichen Daten, Hostnamen oder Tokens ins Repo. Konfiguration über Umgebungsvariablen.

## Diagramme
Alle Grafiken als PlantUML mit C4-PlantUML direkt im Markdown (```` ```plantuml ````-Blöcke), keine Bilder oder `.puml`-Dateien im Repo, kein Mermaid (Verfassung, Prinzip VIII). Includes nur über Namen der lokalen Kopie: `!include C4_Container.puml` (bzw. `C4_Context`, `C4_Component`, `C4_Deployment`, `C4_Dynamic`, `C4_Sequence`) und `!include stil.puml`. DIN A4 hochkant (höchstens 800 × 1200 px), eher vertikal, wenige Elemente, Fokus auf das Warum. Prüfen: `PLANTUML_JAR=<jar> python3 tools/plantuml/pumldoc.py check` (ohne Jar nur Syntax- und Mermaid-Prüfung); CI „Docs“ rendert alles. Gerendert wird nur lokal (CI und Architektur-Seite `/architektur/`, Spec 019).

## Devlog
An jedem Arbeitstag einen Eintrag in `docs/devlog/JJJJ-MM-TT.md` anlegen oder ergänzen und in `docs/devlog/README.md` verlinken. Kurz und für interessierte Laien geschrieben: was besprochen, entschieden, gelernt wurde und was als Nächstes kommt. Regeln und Front Matter stehen in `docs/devlog/README.md`.

## Infrastruktur und Host
- `infra/`: Pulumi (Python), Standard Hetzner. Tests: `cd infra && python -m pytest -q`. Persönliche Werte nur über GitHub-Secrets/-Variablen; sensible Werte in Pulumi als Secret markieren, weil Workflow-Logs öffentlich sind.
- `host/`: anbieterunabhängige Einrichtung (Bash, idempotent). Vor jedem Commit `shellcheck host/setup-host.sh host/bin/* host/lib/*.sh`.
- Den Server nie über Pulumi neu bauen lassen; Host-Änderungen laufen über `sudo pocket-update`.

## Server
- Python 3.11+, FastAPI, SQLite. Start: `uvicorn main:app` in `server/`.
- `PDC_AGENT=echo` für Tests ohne Claude, `PDC_AGENT=concierge` für den laufenden Concierge (Auftrag per `pocket-inbox`, Antwort per `pocket-card`, Standard auf dem Host), `PDC_AGENT=claude` für ein eigenes `claude -p`.
- Web-UI unter `server/web/` (ohne Build, ohne Bibliotheken). Zugang über `tailscale serve` mit Login-Allowlist (`PDC_ALLOWED_LOGINS`), auf Wunsch öffentlich über `tailscale funnel` (eigener Socket, nur Web-UI). Im Tailnet reicht die Tailscale-Identität (keine Web-Sitzung), öffentlich nur GitHub-OAuth (Spec 015 mit Nachtrag, `server/ghauth.py`, Sitzungen in `server/webauth.py`) mit Zugangsdaten aus der Credential-Datei des Brokers (`PDC_GITHUB_CREDENTIAL_FILE`); ohne gültige Werte ist der öffentliche Eingang zu. Kein Web-Passwort mehr. Lokal `PDC_ALLOW_LOCAL=1`. Status, Probe und Notzugang (nur lokal) mit `pocket-web-login` (`host/lib/weblogin.sh`); gemeinsamer Eingang auf 443 nur mit `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443` nach Probe-Anmeldung (`frontdoor.py --entrance shared`). Tests: `bash host/tests/test-web-login.sh`.
- Frontdoor (Spec 011): eigene nginx-Instanz vor pocket-server (`pocket-frontdoor.service`, Tailnet 8080, öffentlich 8081); Web-UI unter `/concierge/`, Anmeldung `/login` und `/auth/*`, Seiten von Rollen unter `/<name>/` per `pocket-site` mit Zone `public`, `owner-only` oder `tailnet-only` (Spec 018; Standard `public`, also für den angemeldeten Nutzer auch von außen; `tailnet-only` nur als bewusste Ausnahme, von außen grau auf der Startseite; keine Seite ohne Anmeldung); Generator `host/lib/frontdoor.py`. Tests: `pytest -q host/tests`, `bash host/tests/test-pocket-site.sh`, mit nginx `bash host/tests/frontdoor_integration.sh`.
- Rechte-Broker (Spec 005): eigener Dienst `pocket-broker` (Kennung `pocket-broker`, Code in `broker/`) vor OpenBao (Kennung `openbao`, nur Unix-Socket); Seite `/broker/` im Tailnet mit vollen Rechten über die Tailscale-Identität (Akteur `tailnet:<login>`), von außen nur für das Eigentümerkonto, Ändern nur mit eigenem GitHub-Step-up des Brokers (Spec 018, `broker/pocket_broker/stepup.py`, Rückruf über dieselbe Callback-URL `/auth/github/callback` mit `state=brk.…`, die Frontdoor leitet weiter, Akteur `github:<login>`, abschaltbar mit `POCKET_FRONTDOOR_BROKER_PUBLIC=0`), GitHub-Konten der Webseite (Spec 017, Kontenliste `github-accounts`), Rollen nutzen `pocket-secret`, root-Werkzeug `pocket-broker`, Host-Teil `host/lib/broker.sh`. Geheimnisse nie in Dateien, Umgebung oder Chat. Tests: `pytest -q broker/tests` (mit `PKB_TEST_BAO=/pfad/bao` auch echtes OpenBao), `bash host/tests/test-broker.sh`. Anleitung: `docs/anleitung-broker.md`.
- GitHub über den Broker (Spec 022, gebaut, Standard „direkt“): `gh.sock` für `gh` (`http_unix_socket`) und Git-Gateway auf `127.0.0.1:7380` (Identität per `sock_diag`), Code `broker/pocket_broker/github/` (Regeltabelle `rules.py`, GraphQL mit `graphql-core`, Spiegel und Quarantäne); Repo-Listen, Regeln je Repo und je Operation, Freigaben und Token auf `/broker/`. Rollen: `pocket-github` (`status`, `zweck`, `warte`, `repo anfragen`, `probe`, `inventur`); Umstellen nur durch den Nutzer: `sudo pocket-github-mode broker|direkt|status|bestaetige-rotation` (`host/lib/githubmode.sh`), nie durch `pocket-update`. Tests: `pytest -q broker/tests/test_github_*.py` (echtes `git` gegen `git http-backend`, echtes `gh`), `bash host/tests/test-github-mode.sh`. Anleitung: `docs/anleitung-github-broker.md`.
- Bilderrahmen-Upload (Spec 020, Standard aus, `POCKET_CONCIERGE_FRAME_PUSH=<zugang …>`): Dienst `pocket-frame-push.service` (`server/framepush.py`, Identität beim Broker `dienst:pocket-frame-push`, eigene Freigabe), lädt Tages- bzw. Abendkarte (neueste von heute, Tageswechsel 05:30) als PNG `picpak-400x300` per `pocket-secret http` hoch, nur bei geändertem Hash, höchstens 1/min je Rahmen. Host-Teil `host/lib/framepush.sh`. Tests: `pytest -q server/tests/test_framepush.py`, `bash host/tests/test-frame-push.sh`.
- Kartenverteiler (Spec 023, gebaut, parallel zum Bestand): Dienst `pocket-karten.service` (Code `karten/pocket_karten/`, Sockets `/run/pocket-karten/rolle.sock` für Rollen und pocket-server, `web.sock` für `/karten/` (owner-only)), Matrix Kartentyp × Gerät, Vertraulichkeit `offen|vertraulich` (Vorgabe je Quelle, Karte verschärft nur), Geräteschlüssel `pkd_…` nur als Hash mit Kopplung, Abgleich beim Abhaken, Präsenz und Zeitplan, PicPak-Adapter mit den Regeln aus Spec 020. Schalter nur durch den Nutzer: `PDC_KARTEN_MODE=parallel|karten` (server.env, Standard `parallel`), `POCKET_CONCIERGE_KARTEN_PICPAK=schatten|upload` (Standard `schatten`, bei `upload` ist `pocket-frame-push` aus), `POCKET_CONCIERGE_KARTEN=0` schaltet ab. `pocket-card --typ … [--vertraulich]`. Host-Teil `host/lib/karten.sh`. Tests: `pytest -q karten/tests server/tests/test_karten_weiche.py`, `bash host/tests/test-karten.sh`. Anleitung: `docs/anleitung-karten.md`.
- Architektur-Seite (Spec 019, Standard an, `POCKET_CONCIERGE_ARCHITEKTUR=0` schaltet ab): `/architektur/` (Zone `public`) mit Specs und arc42 aller Repos der Rollen vom Typ `bauen`, nur committeter Stand; Generator `host/lib/archsite/` (markdown-it-py ohne rohes HTML, `pocket-architektur build|status|check`), Timer `pocket-architektur.timer` jede Minute ohne Netz, Ausgabe `~/sites/architektur/`, Diagramme mit `tools/plantuml/pumldoc.py` und `plantuml.jar` aus `/usr/local/lib/pocket-concierge/plantuml/`. Host-Teil `host/lib/architektur.sh`. Tests: `pytest -q host/tests/test_archsite.py tools/plantuml`, `bash host/tests/test-architektur.sh`, CI „Docs“. Anleitung: `docs/anleitung-architektur.md`.
- Härtung H1 (Spec 016, Standard aus, `POCKET_CONCIERGE_HARDENING=1`): Agenten-Kennung ohne allgemeines sudo (Allowlist `/etc/sudoers.d/60-pocket-agent`), Admin-Kennung für den Menschen (`pocket-hardening`), privilegierte Aktionen über `pocket-priv` → Broker → root-Helfer `pocket-privd` (`host/lib/pocket_privd.py`, Katalog, Hash-Bindung), `pocket-update` mit Freigabe außerhalb der Positivliste, `pocket-restart`. Host-Teil `host/lib/hardening.sh`. Mit 0 ändert sich nichts. Tests: `bash host/tests/test-hardening.sh`, `pytest -q host/tests/test_privd.py broker/tests/test_priv.py`. Anleitung: `docs/anleitung-haertung.md`.
- Start auf dem Host: `python serve.py` (privater und öffentlicher Socket); `uvicorn main:app` für die Entwicklung.
- Tests: `pytest -q server/tests` (Attrappen, kein Netz), dazu `python3 tools/fake_playdate.py` gegen einen laufenden Server.

## Playdate
- SDK 2.x, Lua. Netzwerk-API und Mikrofon-API gegen die aktuelle SDK-Doku prüfen, bevor etwas als „funktioniert“ gilt.
- Auf echter Hardware testen: Netzwerk und Mikrofon verhalten sich im Simulator anders.
- Rechenintensives (Downsampling, ADPCM) später in C auslagern.

## Bekannte Risiken
Siehe `docs/arc42/11-risiken.md`.
