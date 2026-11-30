# Implementation Plan: GitHub über den Broker („Fähigkeit statt Geheimnis“)

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), [research.md](research.md), Grundlagen [Spec 005](../005-rechte-broker/spec.md), [Spec 016](../016-haertung-h1/spec.md), [Spec 018](../018-broker-oeffentlich/spec.md), [Spec 019](../019-architektur-ui/spec.md) (Entscheidung 4: Phase 5 wartet auf dieses Konzept).

**Status**: Freigegeben. Die offenen Fragen 1–4 hat der Nutzer am 2026-11-30 entschieden (unten und in spec.md, Clarifications). Aufgaben: [tasks.md](tasks.md), Umsetzung der Phasen 0–5.

## Summary

Der Broker bekommt eine GitHub-Fähigkeit mit zwei Eingängen und einem Regelwerk. **API**: `gh` schickt über seine Einstellung `http_unix_socket` jeden Request als Klartext-HTTP an `/run/pocket-broker/gh.sock` (geprüft mit `gh` 2.45); der Broker erkennt die Rolle per `SO_PEERCRED`, ordnet REST bzw. GraphQL einer kanonischen Aktion zu, prüft sie und ruft GitHub mit dem Token auf. **Git**: Ein Smart-HTTP-Gateway auf `127.0.0.1:<port>`, erreicht über `url.<gateway>.insteadOf`, erkennt die Rolle über die cgroup des Client-Sockets (`sock_diag`, geprüft mit `ss --cgroup`), liest die Ref-Befehle eines Pushs, prüft Fast-Forward und Workflow-Pfade in einer Quarantäne neben einem Spiegel und leitet an github.com weiter. **Regeln**: Repo-Liste je Identität (vom Nutzer bestätigt), Lesen und Arbeiten frei, Kritisches einmalig freizugeben mit Bindung an die kanonische Aktion, alles im Protokoll mit Hash-Kette. **Migration**: bauen, PAT im Broker, Inventur, Probe mit isolierter Konfiguration, Umschalten aller Rollen mit Sicherung, Rückweg mit einem Befehl, dann Rotation.

## Technical Context

**Language/Version**: Python 3.11+ (Broker, `pocket-github`), Bash (Host)

**Primary Dependencies**: neu `graphql-core` 3.x (reines Python, MIT; Distributionspaket oder venv des Brokers) für GraphQL; `git` im Broker (Spiegel, `index-pack`, `merge-base`; schon auf dem Host). `sock_diag` über `socket.AF_NETLINK` aus der Standardbibliothek. Keine neue Kryptografie (erst mit GitHub App).

**Storage**: SQLite des Brokers (neue Tabellen, data-model.md), Wert des PAT in OpenBao (`pocket/github-pat`), Spiegel unter `/var/lib/pocket-broker/git/` (Broker-Kennung, 0700), Quarantäne unter `PrivateTmp`.

**Testing**: `pytest -q broker/tests` mit Attrappen: GitHub-REST/GraphQL als `httpx.MockTransport`, Smart-HTTP-Attrappe aus einem lokalen Bare-Repo (`git http-backend` als CGI hinter einer Test-Weiterleitung), `sock_diag` als injizierbare Funktion; Ende-zu-Ende mit echtem `git` und `gh` gegen die Attrappe (`GH_CONFIG_DIR`, `GIT_CONFIG_GLOBAL` im Temp-Ordner). Host: `bash host/tests/test-github-mode.sh` (Umschalten mit Attrappen-Home, idempotent, Rückweg), shellcheck.

**Target Platform**: der Server (Linux ≥ 5.10 für `INET_DIAG_CGROUP_ID`, cgroup v2).

**Project Type**: Dienst-Erweiterung (Broker) plus CLI und Host-Skripte.

**Performance Goals**: unter 300 ms Mehraufwand je API-Aufruf ohne Netz; Push-Prüfung unter 2 s für übliche Pushes (ein `fetch` des Spiegels plus `index-pack`).

**Constraints**: Token nie außerhalb des Brokers in Richtung Rolle; nie an Nicht-GitHub-Hosts; keine Weiterleitungen mit Token; schreibende Requests nie wiederholen; Packs streamen.

**Scale/Scope**: eine Handvoll Rollen und Dienste, bis etwa 30 Repos, wenige hundert Aufrufe je Stunde (Rate-Limit des PAT 5000/h gilt wie heute für alle zusammen).

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch | Repos, Konten und Rollen nur als Platzhalter (`<owner>/<repo-a>`, `rolle:<bau>`); Listen nur im Broker. ✅ |
| II. Dünner Client | nicht berührt. ✅ |
| III. Robust | Freigabe asynchron (anhalten, Anfrage, wiederholen); keine Wiederholung schreibender Requests; versiegelt → sofortige, klare Meldung. ✅ |
| IV. Host idempotent | `pocket-github-mode` und `setup-host.sh` beliebig oft; Umschalten nur nach Probe, Rückweg getestet. ✅ |
| V. Testbar | alle GitHub-Teile gegen Attrappen, echtes `git`/`gh` gegen lokale Attrappe, kein Netz in Tests. ✅ |
| VI. Sparsam und sicher | Token nur im Broker, Regeln je Identität, Protokoll; keine Modell-Aufrufe; Hinweise gebündelt. ✅ |
| VII. arc42 | Kapitel 3, 5, 6, 7, 8, 9, 11, 12, 13 im Umsetzungs-Commit (spec.md). ✅ |
| VIII. Diagramme | Abläufe unten als ```` ```plantuml ````-Blöcke mit `stil.puml`, hochkant, wenige Teilnehmer. ✅ |

Kein Verstoß; keine Rechtfertigung in „Complexity Tracking“ nötig. Neue Abhängigkeit `graphql-core` laut Arbeitsweise „zuerst als Plan“: hiermit vorgelegt.

## Laufzeitabläufe

### A. Push auf einen Feature-Branch (frei)

Warum: Das Token bleibt im Broker, und der Broker sieht vor GitHub, was der Push tut. Erst die Prüfung in der Quarantäne erlaubt „frei“ ohne blindes Vertrauen.

```plantuml
@startuml
!include stil.puml
autonumber
participant "Rolle\n(git)" as R
participant "Git-Gateway\n(Broker)" as G
participant "Regeln und\nProtokoll" as P
participant "OpenBao" as V
participant "github.com" as GH

R -> G : git push origin feature/x\n(über insteadOf, ohne Token)
G -> G : Identität aus der cgroup\ndes Client-Sockets
G -> P : rolle:<bau>, <owner>/<repo-a>\nRef-Befehle aus dem Request
P --> G : Repo bestätigt,\nRef ist kein Default-Branch
G -> V : Token lesen
G -> GH : Spiegel aktualisieren (fetch)
G -> G : Pack in Quarantäne,\nFast-Forward? Workflow-Pfade?
note right of G
  Warum Quarantäne:
  Force-Push und
  Workflow-Änderungen sind
  nur am Inhalt erkennbar.
end note
G -> GH : receive-pack mit Authorization
GH --> G : ok feature/x
G -> P : Protokoll: arbeiten, frei, ok
G --> R : ok (wie direkt bei GitHub)
@enduml
```

### B. Push auf den Default-Branch mit Freigabe

Warum: Ein HTTP-Aufruf kann nicht auf den Nutzer warten. Deshalb anhalten, Anfrage anlegen, gebunden an genau diese Ref-Änderung, und nach der Freigabe denselben Push wiederholen.

```plantuml
@startuml
!include stil.puml
autonumber
participant "Rolle" as R
participant "Broker" as B
participant "Concierge" as C
actor "Nutzer\n(/broker/)" as N
participant "github.com" as GH

R -> B : git push origin main\n(alt → neu)
B -> B : Default-Branch:\nRegel „Freigabe“
B -> B : Anfrage #N, Bindung =\nRepo, Ref, alt, neu
B --> R : [remote rejected] main\n(Freigabe nötig: #N)
B -> C : Hinweis: #N mit Zweck\n(als Angabe der Rolle)
C -> N : Karte bzw. Nachricht
N -> B : freigeben\n(einmalig, 60 min)
R -> B : pocket-github warte N
B --> R : freigegeben
R -> B : git push origin main (gleich)
B -> B : Bindung passt,\nFreigabe verbrauchen
B -> GH : receive-pack mit Token
GH --> B : ok
B --> R : ok
note over B
  Anderer neuer Commit:
  Bindung passt nicht,
  neue Anfrage.
end note
@enduml
```

### C. `gh pr create` und `gh pr merge` über den Socket

Warum: `gh` bleibt das Werkzeug. Es spricht über `http_unix_socket` Klartext mit dem Broker, sodass der Broker Aktion und Repo erkennt, das Token einsetzt und Kritisches anhält.

```plantuml
@startuml
!include stil.puml
autonumber
participant "Rolle\n(gh)" as R
participant "gh.sock\n(Broker)" as B
participant "Regeln" as P
participant "api.github.com" as GH

R -> B : POST /graphql createPullRequest\nAuthorization: Platzhalter
B -> P : rolle:<bau>, Repo aus repositoryId
P --> B : arbeiten → frei
B -> GH : derselbe Request mit Token
GH --> B : PR #12
B --> R : PR #12 (bereinigt)
|||
R -> B : POST /graphql mergePullRequest
B -> P : Repo, PR #12, Kopf-Commit
P --> B : freigabe → Anfrage #M
B --> R : Fehler „Freigabe nötig: #M“
note right of R
  Nach Freigabe: denselben
  Befehl wiederholen.
  Kopf-Commit wird vor dem
  Merge neu geprüft.
end note
@enduml
```

### D. Umstellung mit Rückweg

Warum: Die Bau-Rolle braucht GitHub zum Arbeiten. Erst wenn der neue Weg nachweislich geht, verschwindet das Token; bis zur Rotation gibt es einen Rückweg ohne neues Token.

```plantuml
@startuml
!include stil.puml
autonumber
actor "Nutzer" as N
participant "Broker" as B
participant "pocket-github-mode\n(root)" as M
participant "Agenten-Home" as H

N -> B : PAT eintragen,\nRepo-Listen bestätigen
M -> H : Inventur (ohne Werte)
M -> B : Probe mit isolierter\nKonfiguration
B --> M : grün
M -> H : alte Anmeldung root-eigen sichern
M -> H : Platzhalter, http_unix_socket,\ninsteadOf, kein Credential-Helper
M -> H : Inventur: kein Token mehr
alt Problem
  N -> M : pocket-github-mode direkt
  M -> H : Sicherung zurück
end
N -> B : neues PAT eintragen,\naltes bei GitHub widerrufen
M -> M : Sicherung löschen
note right of M
  Rotation, weil das alte Token
  lange lesbar bei den
  Agenten lag.
end note
@enduml
```

## Entwurf

### Bausteine

```text
broker/pocket_broker/github/__init__.py
broker/pocket_broker/github/rules.py      Regeltabelle REST, GraphQL-Positivliste, Entscheidung, Bindung (kanonische Form, SHA-256)
broker/pocket_broker/github/graphql.py    Parsen mit graphql-core, Mutationen, Repo aus Argumenten und Knoten-IDs (Cache)
broker/pocket_broker/github/api.py        gh.sock: Klartext-HTTP annehmen, Host-Liste, Token einsetzen, Weiterleitungen ohne Token, Bereinigung
broker/pocket_broker/github/gateway.py    Git-Gateway: Loopback, Smart HTTP, Ref-Befehle, report-status, Streaming
broker/pocket_broker/github/mirror.py     Spiegel je Repo, Quarantäne, Fast-Forward- und Pfadprüfung
broker/pocket_broker/github/peer_tcp.py   Identität für Loopback-TCP per sock_diag (INET_DIAG_CGROUP_ID → cgroup-Pfad)
broker/pocket_broker/github/token.py      Token-Quelle (PAT heute, GitHub App später)
broker/pocket_broker/github/store.py      Repo-Listen, Arbeitskontext, Freigabe-Anfragen (Tabellen in broker.db)
broker/pocket_broker/roleapi.py           /v1/github/* (Status, Repos, Anfrage, Zweck, warte)
broker/pocket_broker/web.py, static/      Bereich „GitHub“
broker/pocket_broker/serve.py             zwei neue Eingänge starten
host/lib/pocket_github.py, host/bin/pocket-github         Rollen-CLI (Standardbibliothek)
host/lib/githubmode.sh, host/bin/pocket-github-mode       Umschalten, Sicherung, Inventur, Rückweg
host/systemd/pocket-broker.service        AF_NETLINK, ReadWritePaths für den Spiegel
host/templates/bauen/CLAUDE.md, docs/rollen.md, docs/anleitung-github-broker.md
```

### Entscheidungen im Entwurf

1. **Zwei Eingänge, ein Regelwerk**: `gh.sock` und Gateway rufen dieselbe Funktion `decide(identity, action)`; nur die Zuordnung zur Aktion unterscheidet sich.
2. **Kanonische Aktion als Datentyp**: `{repo, op, klass, target, binding}`; Protokoll, Anfrage und Freigabe hängen daran. Bindung = SHA-256 der kanonischen JSON-Form (wie `pocket-privd`).
3. **Eigener Eingang statt `/v1/http`**: Der vorhandene Proxy puffert (5 MB) und kennt nur feste Pfadmuster; GitHub braucht Streaming, GraphQL und Regeln je Aktion. Bereinigung und Ziel-Prüfung werden aus `proxy.py` wiederverwendet.
4. **Regeltabelle im Code, Regeln je Repo in der Datenbank**: Welche Operation welche Klasse hat, ist getesteter Code; was der Nutzer je Repo einstellt (Default-Branch, Workflows), steht in `github_repos`.
5. **Fehler im GitHub-Format**, damit `gh` und `git` sie normal anzeigen (FR-034, FR-042).

### Regeln (Kurzfassung, vollständig in contracts)

| Klasse | Beispiele | Entscheidung |
| --- | --- | --- |
| lesen | `git fetch/clone`, REST `GET`, GraphQL `query`, Läufe und Logs lesen | frei (Repo in der Liste) |
| arbeiten | Push auf Feature-Branch (Fast-Forward oder neu, keine Workflow-Pfade), PR anlegen, bearbeiten, kommentieren, schließen; Issues | frei bei Profil `arbeiten` |
| freigabe | Merge, Auto-Merge, Default-Branch-Push (Regel je Repo), Force-Push, Ref löschen, Tags, Releases, Environments und Deploy-Freigaben, Secrets und Variablen, Repo-Einstellungen, Collaborators, Webhooks, Schlüssel, Branch-Schutz, Rulesets, Workflow-Dispatch, Workflow-Pfade, unbekannte Schreibaufrufe | einmalige Freigabe |
| abgelehnt | Repo nicht in der Liste, unbekannte Identität, Nicht-GitHub-Ziel, Profil „nur lesen“ beim Schreiben | sofort, mit Hinweis |

## ADR-Skizze (Nummer bei Umsetzung)

**ADR – GitHub nur über den Broker: Fähigkeit statt Geheimnis.** Das PAT liegt nur im Broker (OpenBao). `gh` spricht über `http_unix_socket` mit `gh.sock`, `git` über `insteadOf` mit einem Smart-HTTP-Gateway auf Loopback; der Broker erkennt die Identität (cgroup), ordnet jeden Aufruf einer kanonischen Aktion zu, prüft sie gegen die Repo-Liste und die Regeltabelle, setzt das Token ein und protokolliert. Kritisches nur mit einmaliger, gebundener Freigabe. Der Broker grenzt die Rechte des PAT nicht ein. Löst ADR 22 ab, präzisiert ADR 9, ersetzt das Lese-Token aus Spec 019.

*Verworfene Alternativen*:

- **Separates Lese-Token für die Architektur-UI**: weiteres Geheimnis beim Nutzer, Sonderweg für einen Dienst; ersetzt durch das Profil „nur lesen“.
- **PAT bei den Agenten** (Status quo): für jede Rolle und Prompt-Injection lesbar, kein Kontext, kein Protokoll, keine Freigabe.
- **Fine-grained Tokens je Rolle**: kleinere Rechte, aber mehrere Tokens, weiterhin bei den Agenten (geteiltes Home), keine Unterscheidung zwischen Kommentar und Merge.
- **GitHub App mit Installation Tokens**: kurzlebig, je Aufruf verkleinerbar, Bot-Identität mit echten Reviews durch den Nutzer; sicherheitlich besser, aber mehr Einrichtung, andere Autorenschaft, Kryptografie im Broker; der private Schlüssel ist bis H1 genauso lesbar wie das PAT. *Nicht verworfen, sondern vertagt*: Token-Quelle austauschbar, eigene Phase 7.
- **Credential-Helper über den Broker** (Git-Weg a): Token im Prozess von `git`, mit `git credential fill` abrufbar.
- **`GH_HOST`/Enterprise-Modus, TLS-Aufbruch per `HTTPS_PROXY`, eigener Wrapper statt `gh`**: lokales Zertifikat bzw. eigene CA, umgeschriebene Pfade, verlorener Funktionsumfang.
- **Nur GitHub-Schutzregeln**: bremsen den Nutzer selbst, kennen die Rolle nicht; bleiben als zweite Linie empfohlen.

*Preis*: mehr Code im Broker (Gateway, GraphQL), `git` und `graphql-core` im Broker, Spiegel auf der Platte; Freigaben unterbrechen den Ablauf der Rolle bei Merges und Default-Branch-Pushes; bis H1 und für root bleibt das Token lesbar.

## Phasen und Aufwand

| Phase | Inhalt | Aufwand | Wirkung im Betrieb |
| --- | --- | --- | --- |
| 0 | Spike: `gh`-Befehle der Rollen über Socket (Weiterleitungs-Hosts, GraphQL-Formen), Gateway-Prototyp mit `sock_diag`, `report-status`-Antwort, Fehlertext bei 403 | klein | keine |
| 1 | Broker-Kern: Geheimnistyp, Token-Quelle, Repo-Listen, Arbeitskontext, Regeltabelle, Freigaben mit Bindung, Protokoll, Rollen-API, `pocket-github` (ohne Probe) | mittel | neue Seite, nichts umgestellt |
| 2 | API-Eingang `gh.sock`: REST, GraphQL mit `graphql-core`, Weiterleitungen, Bereinigung, Fehlerformat | mittel | nutzbar mit isolierter Konfiguration |
| 3 | Git-Gateway: Smart HTTP, Streaming, Ref-Regeln, Spiegel und Quarantäne, `report-status` | mittel bis groß | nutzbar mit isolierter Konfiguration |
| 4 | Migration: Inventur, Probe, `pocket-github-mode` mit Sicherung und Rückweg, `pocket-status`-Zeile, Anleitung | klein bis mittel | Umstellung durch den Nutzer |
| 5 | Rotation und Aufräumen: Erinnerung, Bestätigung, Sicherung löschen; Vorlage, `rollen.md`, arc42, Devlog | klein | Token nur noch im Broker |
| 6 | Architektur-UI: Profil „nur lesen“ für `dienst:pocket-architektur`, Spec 019 Phase 5 auf diesen Weg (eigene Anpassung in Spec 019) | klein | Status mit GitHub-Daten |
| 7 (optional) | GitHub App als Token-Quelle | mittel | Bot-Identität, kurzlebige Tokens |

Reihenfolge: 0 → 1 → 2 und 3 (unabhängig voneinander) → 4 → 5; 6 nach 2; 7 jederzeit nach 1. Jede Phase ist für sich einspielbar (`sudo pocket-update`); bis Phase 4 ändert sich am Alltag der Rollen nichts.

## arc42-Abgleich

- 3: GitHub ist nur noch über den Broker erreichbar (Kontextdiagramm).
- 5: Broker-Bausteine `github/*`; Werkzeuge `pocket-github`, `pocket-github-mode`.
- 6: Abläufe A bis D (verdichtet nach Spec 019, Entscheidung 2).
- 7: `gh.sock`, Gateway-Port auf Loopback, Spiegelordner, `AF_NETLINK`.
- 8: „Zugang und Rechte“: Fähigkeit statt Geheimnis; Ausnahme „PAT der Bau-Rolle (ADR 22)“ entfällt nach Phase 5.
- 9: neue ADR, ADR 22 abgelöst, ADR 9 präzisiert, Lese-Token (Spec 019) verworfen; Tabelle „Verworfene Ansätze“.
- 11: Token für root lesbar (bis H1 auch für Rollen); Workflows auf Feature-Branches; Regeltabelle unvollständig (unbekannte Schreibaufrufe → Freigabe); Spiegel als zusätzliche Kopie privater Repos beim Broker.
- 12: Meilensteine Umstellung und Rotation.
- 13: offene Fragen unten, bis sie entschieden sind.

## Entschiedene Fragen (Nutzer, 2026-11-30: jeweils der Empfehlung gefolgt)

1. **Push auf den Default-Branch von `pocket-concierge`**: Die Bau-Rolle pusht dort heute direkt. *Empfehlung*: Regel je Repo; für dieses Repo zunächst `frei` (Fast-Forward), weil mit H1 `pocket-update` außerhalb der Positivliste ohnehin eine Freigabe verlangt und das eigentliche Tor für Code auf dem Server ist; Force-Push und Löschen bleiben immer Freigabe. Ziel mittelfristig `frei-nach-ci`: Fast-Forward nur auf Commits mit grünen Checks (passt zur Arbeitsweise „von main branchen, nach grüner CI selbst mergen“). Für alle anderen Repos Standard `freigabe`, der Nutzer stellt je Repo um.
2. **PAT im Broker jetzt oder gleich GitHub App?** *Empfehlung*: PAT jetzt (schneller, keine neue Kryptografie, Autorenschaft bleibt), Token-Quelle austauschbar; GitHub App als Phase 7, sobald Bot-Identität und Reviews des Nutzers gewünscht sind.
3. **Workflow-Dateien auf Feature-Branches**: Push, der `.github/workflows/` oder `.github/actions/` ändert, nur mit Freigabe? *Empfehlung*: ja, Standard an, je Repo abschaltbar. Grund: Workflows laufen bei `push` mit den Secrets des Repos; ein freier Push wäre sonst ein Weg an den Freigaben vorbei (z. B. ein Workflow, der deployt oder mergt).
4. **Workflow-Läufe neu starten, abbrechen, manuell starten**: *Empfehlung*: Neustart und Abbruch frei (kein neuer Code, kein neues Ziel), `workflow_dispatch` und Deploy-Freigaben (`pending_deployments`) nur mit Freigabe, weil sie deployen können.

## Project Structure

### Documentation (this feature)

```text
specs/022-github-ueber-broker/
├── spec.md
├── plan.md                 # diese Datei
├── research.md
├── data-model.md
├── contracts/github-broker.md
└── checklists/requirements.md
```

`tasks.md`: Phasen 0–5 (Phasen 6 und 7 später).

### Source Code (repository root)

Siehe „Bausteine“. **Structure Decision**: alles GitHub-Spezifische als Unterpaket `broker/pocket_broker/github/`, damit der Kern des Brokers klein bleibt und die Token-Quelle später ohne Änderung an Regeln und Eingängen getauscht werden kann; Host-Teile wie bei den übrigen Broker-Werkzeugen unter `host/lib` und `host/bin`.

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
