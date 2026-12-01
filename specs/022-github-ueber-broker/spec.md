# Feature Specification: GitHub über den Broker („Fähigkeit statt Geheimnis“)

> **Status:** teilweise umgesetzt · Stand 2026-12-01  
> Phasen 0–5 sind gebaut, Standard bleibt „direkt“; Phasen 6 und 7 offen. Freigaben gibt der Eigentümer auch von außen ohne Step-up ([Spec 034](../034-broker-ohne-stepup/spec.md)).

**Feature Branch**: `main`

**Created**: 2026-11-30

**Status**: Phasen 0–5 umgesetzt 2026-11-30 ([tasks.md](tasks.md), ADR 58); Standard bleibt „direkt“, die Umstellung macht der Nutzer ([Anleitung](../../docs/anleitung-github-broker.md)). Phasen 6 und 7 später. Plan: [plan.md](plan.md), Recherche: [research.md](research.md), Datenmodell: [data-model.md](data-model.md), Vertrag: [contracts/github-broker.md](contracts/github-broker.md).

**Input**: Konzept des Nutzers vom 2026-11-30 (bestätigt), „Fähigkeit statt Geheimnis“ für GitHub: Das GitHub-PAT zieht in den Broker und verschwindet aus den Agenten (kein Token mehr in `~/.config/gh/hosts.yml`, kein git-Credential beim Agenten-Nutzer). Agenten sprechen für alles mit GitHub nur noch mit dem Broker: API-Aufrufe (PRs, Workflows, Deploys, Issues, Merges, Releases) und `git push`, `fetch` und `clone`. Der Broker grenzt die Rechte des PAT nicht ein; er führt aus und setzt das Token ein. Der Agent kennt weder Token noch Rechteumfang. Kontrolle über den Kontext: Jede Aktion kommt mit Rolle (cgroup), Repo, Aktion und Zweck und wird gegen Regeln geprüft (Repo-Liste je Rolle, Lesen frei, Arbeiten auf Feature-Branches frei, Kritisches nur mit Freigabe). Alles ins Protokoll mit Hash-Kette. Ersetzt das geplante Lese-Token der Architektur-UI (Spec 019, Phase 5). Migration sicher, mit Rückweg; danach neues PAT, altes widerrufen.

Baut auf: [Spec 005](../005-rechte-broker/spec.md) (Broker, Identität per `SO_PEERCRED` und cgroup, stellvertretende Nutzung, Protokoll, User Story 7), [Spec 016](../016-haertung-h1/spec.md) (H1, Freigaben mit Hash-Bindung), [Spec 017](../017-web-konten/spec.md) und [Spec 018](../018-broker-oeffentlich/spec.md) (Broker-Seite, Step-up von außen), [Spec 019](../019-architektur-ui/spec.md) (Status-Sammler `dienst:pocket-architektur`), [Spec 020](../020-bilderrahmen-upload/spec.md) (Dienst-Identität als Vorbild). Löst ADR 22 („PAT in der Anmeldung von `gh`“) ab und präzisiert ADR 9.

## Überblick

Heute liegt ein fine-grained PAT in der Anmeldung von `gh` im Home der Agenten-Kennung, und `gh auth setup-git` reicht es an `git` weiter. Jede Rolle, jeder Unteragent und jede eingeschleuste Anweisung kann es lesen, und es gilt für alle Repos, die der Nutzer freigegeben hat, mit allen Rechten, die es hat.

Künftig gibt es zwei Wege zu GitHub, beide enden im Broker:

- **API und `gh`**: `gh` bleibt das Werkzeug der Rollen. Über seine eingebaute Einstellung `http_unix_socket` schickt es jeden HTTP-Aufruf als Klartext-HTTP an einen Unix-Socket des Brokers. Der Broker erkennt die Rolle am Socket, ordnet den Aufruf einer Aktion und einem Repo zu, prüft die Regeln, setzt das Token ein und ruft GitHub per HTTPS auf. In `gh` steht nur ein Platzhalter, kein Token.
- **Git**: Ein Git-Gateway im Broker spricht Smart HTTP. `url.<gateway>.insteadOf https://github.com/` lenkt jeden Klon, Abruf und Push dorthin. Das Gateway erkennt die Rolle am Socket, liest die Ref-Befehle eines Pushs, prüft die Regeln, setzt das Token ein und leitet an github.com weiter.

Wer den Broker umgeht, erreicht GitHub nur ohne Token. Das Token verlässt den Broker nie in Richtung einer Rolle.

## Clarifications

### Session 2026-11-30 (Vorgaben des Nutzers, nicht neu zu fragen)

- Token-Ort? → Nur im Broker (Wert in OpenBao); nicht bei den Agenten, auch nicht kurzzeitig („übergeben“ aus Spec 005, User Story 7, entfällt für GitHub).
- Rechte des Tokens? → Der Broker schränkt sie nicht ein. Er prüft den **Kontext** (wer, welches Repo, welche Aktion, wozu), nicht den Rechteumfang des PAT.
- Repo-Liste? → Je Rolle eine Liste im Broker. Die Rolle kann eine Erweiterung anfragen; gültig wird sie erst, wenn der Nutzer sie auf der Broker-Seite bestätigt.
- Was ist frei? → Lesen; Push auf Feature-Branches; PR anlegen und kommentieren; Workflow-Läufe lesen.
- Was braucht Freigabe? → Merge bzw. Push auf den Default-Branch, Löschen, Admin, Environments, Secrets, Repo-Einstellungen, Releases und Tags, Force-Push.
- Protokoll? → Alles, mit der vorhandenen Hash-Kette. Was nicht passt, wird abgelehnt oder geht zur Freigabe.
- Architektur-UI? → Kein eigenes Lese-Token mehr; `dienst:pocket-architektur` bekommt eine Leseregel.
- Migration? → Erst den Broker-Weg bauen und testen, dann das Token aus den Agenten entfernen, mit Rückweg. Der Nutzer trägt das PAT selbst ein. Danach neues PAT, altes widerrufen.
- Grenze bis H1? → Ehrlich festhalten: Das Token ist im entsperrten Tresor bzw. im Speicher des Brokers für root lesbar, und Rollen haben bis H1 sudo.

### Session 2026-11-30, zweite Runde (Entscheidungen des Nutzers zu den offenen Fragen 1–4 im Plan)

- Push auf den Default-Branch? → Regel **je Repo** (`default_rule`). Für das Repo von Pocket Concierge vorerst `frei`, aber nur als Fast-Forward; alle anderen Repos `freigabe` (Standard). Force-Push und Löschen brauchen **immer** eine Freigabe.
- PAT oder GitHub App? → **Jetzt das PAT im Broker**; die GitHub App kommt später (Token-Quelle austauschbar, A11, Phase 7).
- Workflow-Dateien auf Feature-Branches? → Änderungen an `.github/workflows/` (und `.github/actions/`) brauchen **auch auf Feature-Branches** eine Freigabe (`workflow_rule`, Standard `freigabe`).
- Workflow-Läufe? → Neustart und Abbruch **frei** (Klasse `arbeiten`); manueller Start (`workflow_dispatch`) und Deploy-Freigaben (`pending_deployments`, `approveDeployments`) nur **mit Freigabe**.
- Alle Regeln lassen sich ohne Code im Broker ändern: je Repo (`default_rule`, `workflow_rule`, Profil) und je Operation (Klasse `arbeiten` oder `freigabe`, Seite `/broker/`, Bereich „GitHub“). Ausgenommen sind Force-Push und Löschen: Sie bleiben immer `freigabe`.

### Annahmen dieser Fassung (statt Rückfragen, begründet in research.md)

- **A1 Ein PAT, mehrere Rollen**: Es gibt ein Geheimnis `github-pat` (Typ „GitHub-Zugang“). Alle Rollen und Dienste mit Repo-Liste nutzen es; die Regeln je Identität trennen sie. Mehrere Tokens (z. B. ein zweites Konto) sind im Datenmodell möglich, aber nicht Teil dieser Spec.
- **A2 Lesen außerhalb der Liste**: Repo-bezogenes Lesen gilt nur für Repos der eigenen Liste; ein fremdes Repo führt zu einer Ablehnung mit Hinweis auf `pocket-github repo anfragen`. Nicht repo-bezogenes Lesen (`/user`, `/rate_limit`, Suche, öffentliche Metadaten) ist frei. GraphQL-Lesen, dessen Repo sich nicht bestimmen lässt, ist frei und steht als „Repo unbestimmt“ im Protokoll (research.md, Abschnitt 6).
- **A3 Nicht gelistetes Schreiben** geht zur Freigabe, nicht in die Ablehnung. Abgelehnt wird nur, was außerhalb der Repo-Liste liegt, von einer unbekannten Identität kommt oder kein GitHub-Ziel hat.
- **A4 „Arbeiten“ umfasst** neben den Vorgaben auch: Branch anlegen (Push eines neuen Feature-Branches), PR bearbeiten (Titel, Text, Labels, Reviewer, Entwurf/fertig), Review-Kommentare, Issues anlegen, kommentieren und bearbeiten (die Bau-Rolle arbeitet laut Vorlage mit Issues). PR schließen ohne Merge gilt als Arbeiten (umkehrbar).
- **A5 Freigaben sind einmalig und gebunden** an eine kanonische Aktion (wie die privilegierten Aktionen, Spec 016): Repo, Aktion, Ziel und Inhalt (z. B. Ref, alter und neuer Commit; PR-Nummer und Kopf-Commit). Ändert sich etwas davon, verfällt die Freigabe. Nach der Freigabe wiederholt die Rolle denselben Aufruf innerhalb von 60 Minuten; der Broker führt dann aus. Zeitspannen-Freigaben sind eine spätere Ausbaustufe.
- **A6 Zweck**: `gh` und `git` können keinen Zweck mitschicken. Die Rolle setzt einen **Arbeitskontext** (`pocket-github zweck "<text>" [--repo <owner>/<repo>]`, gilt 4 Stunden); der Broker schreibt ihn an jede Aktion im Protokoll und an jede Freigabe-Anfrage. Fehlt er bei einer Freigabe-Anfrage, steht dort „Zweck fehlt“, und die Rolle kann ihn nachreichen. Der Zweck ist Angabe der Rolle und wird als Daten angezeigt.
- **A7 Default-Branch** fragt der Broker bei GitHub ab (Repo-Metadaten, 10 Minuten zwischengespeichert), nicht bei der Rolle.
- **A8 Alle Rollen teilen ein Home**: `~/.config/gh` und `~/.gitconfig` gelten für alle Rollen der Agenten-Kennung. Die Umstellung ist deshalb **für alle Rollen gleichzeitig**; vorher wird geprüft, welche Repos jede Rolle braucht (Inventur), und jede Rolle bekommt ihre Liste (auch der Concierge für sein privates Gedächtnis-Repo).
- **A9 Instanz-Repo für `pocket-update`**: Der root-eigene Klon holt ein öffentliches Repo ohne Token und ist nicht betroffen. Für ein privates Instanz-Repo wäre ein eigener Lesezugang für den Update-Dienst nötig (offen, nicht Teil dieser Spec).
- **A10 Menschen am Server** (`nutzer:<uid>`, etwa eine SSH-Sitzung als Agenten-Kennung) bekommen standardmäßig keine Liste und damit keinen Zugang über den Broker. Der Mensch arbeitet mit eigener Anmeldung bzw. von seinem Rechner aus.
- **A11 Token-Quelle austauschbar**: Der Broker holt das Token über eine Schnittstelle „Token-Quelle“. Heute liefert sie das PAT; eine GitHub App mit Installation Tokens kann sie später ersetzen, ohne Regeln, Gateway oder `gh`-Weg zu ändern (research.md, Abschnitt 9).

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Bau-Rolle arbeitet wie gewohnt, ohne Token (Priority: P1)

Die Bau-Rolle klont `<owner>/<repo-a>`, legt einen Branch an, committet, pusht, öffnet mit `gh pr create` einen PR, kommentiert ihn und liest die Workflow-Läufe. Sie benutzt dieselben Befehle wie heute; nirgends in ihrer Reichweite liegt ein Token.

**Why this priority**: Ohne funktionierenden Alltag kann das Token nicht aus den Agenten heraus.

**Independent Test**: Broker-Tests mit Attrappe für GitHub (Smart HTTP und REST/GraphQL); Ende-zu-Ende in einem Test-Repo mit echtem `git` und `gh` gegen die Attrappe.

**Acceptance Scenarios**:

1. **Given** `<owner>/<repo-a>` steht in der bestätigten Liste von `rolle:<bau>`, **When** die Rolle `git clone https://github.com/<owner>/<repo-a>` ausführt, **Then** klont `git` über das Gateway, und das Protokoll zeigt `rolle:<bau>`, Repo, Aktion „lesen (git)“ und das Ergebnis.
2. **Given** ein Feature-Branch `feature/x`, **When** die Rolle `git push -u origin feature/x` ausführt (Fast-Forward oder neuer Branch, keine Änderung an `.github/workflows/`), **Then** geht der Push ohne Rückfrage durch.
3. **Given** derselbe Repo-Eintrag, **When** die Rolle `gh pr create`, `gh pr comment`, `gh run list` und `gh run view --log` aufruft, **Then** funktionieren sie unverändert; Downloads, auf die GitHub weiterleitet (Logs, Artefakte), holt `gh` ebenfalls über den Broker, ohne dass das Token an fremde Hosts geht.
4. **Given** irgendein Aufruf, **Then** steht in keiner Datei, Umgebung, Ausgabe oder Prozess-Kommandozeile der Rolle ein Token; `gh auth status` zeigt nur den Platzhalter.

### User Story 2 – Kritische Aktionen nur mit Freigabe (Priority: P1)

Die Rolle will einen PR mergen, auf den Default-Branch pushen, einen Branch löschen, ein Release anlegen oder einen Deploy freigeben. Der Broker hält die Aktion an, legt eine Freigabe-Anfrage mit Rolle, Repo, Aktion, Ziel und Zweck an und meldet sie dem Concierge. Der Nutzer gibt auf `/broker/` frei (im Tailnet direkt, von außen mit Step-up). Die Rolle wiederholt den Befehl, der Broker führt aus.

**Why this priority**: Das ist der eigentliche Gewinn gegenüber dem Token beim Agenten: Unumkehrbares geht nur mit dem Nutzer.

**Independent Test**: Broker-Tests mit Attrappe: Merge, Push auf Default-Branch, Branch löschen, Tag pushen, Force-Push, Release, Environment-Freigabe, Secret setzen, Repo-Einstellung.

**Acceptance Scenarios**:

1. **Given** keine Freigabe, **When** die Rolle `gh pr merge 12` ausführt, **Then** antwortet der Broker mit „Freigabe nötig: Anfrage #N“ (Exit-Code von `gh` ungleich 0), legt die Anfrage an und benachrichtigt den Concierge; GitHub wird nicht aufgerufen.
2. **Given** der Nutzer hat #N freigegeben, **When** die Rolle denselben Befehl innerhalb von 60 Minuten wiederholt und der Kopf-Commit des PR unverändert ist, **Then** führt der Broker den Merge aus; die Freigabe ist danach verbraucht.
3. **Given** der Kopf-Commit hat sich nach der Freigabe geändert, **Then** verfällt die Freigabe und es entsteht eine neue Anfrage.
4. **Given** ein `git push origin main` (Default-Branch, Regel „Freigabe“), **Then** meldet `git` `! [remote rejected] main -> main (Freigabe nötig: #N)`; nach Freigabe gelingt derselbe Push mit demselben alten und neuen Commit.
5. **Given** ein Push, der einen Branch löscht, einen Tag anlegt oder einen Nicht-Fast-Forward enthält, **Then** gilt dasselbe (Freigabe je Ref-Befehl).
6. **Given** ein Push auf einen Feature-Branch, der Dateien unter `.github/workflows/` ändert, **Then** gilt dasselbe (Entscheidung des Nutzers, abschaltbar je Repo).

### User Story 3 – Repo-Liste je Rolle, Erweiterung auf Anfrage (Priority: P1)

Der Nutzer sieht auf `/broker/` je Identität die Liste ihrer Repos, mit Regel für den Default-Branch. Er bestätigt, entfernt oder ändert Einträge. Die Rolle fragt mit Zweck eine Erweiterung an (`pocket-github repo anfragen <owner>/<repo> --zweck "…"`); erst nach Bestätigung gilt sie.

**Independent Test**: Broker-Tests für Anfrage, Bestätigung, Ablehnung, Entfernen; Seite mit Attrappen-Daten.

**Acceptance Scenarios**:

1. **Given** `<owner>/<repo-b>` steht nicht in der Liste, **When** die Rolle es klont oder per `gh` liest, **Then** lehnt der Broker ab mit Hinweis auf `pocket-github repo anfragen`.
2. **Given** eine Anfrage, **When** der Nutzer sie bestätigt, **Then** gilt das Repo sofort, mit der Standardregel „Default-Branch: Freigabe“.
3. **Given** die Ersteinrichtung, **When** der Nutzer das PAT eingetragen hat, **Then** schlägt die Seite die Repos vor, die das PAT erreicht, und der Nutzer hakt sie je Identität an.

### User Story 4 – Protokoll für jede GitHub-Aktion (Priority: P1)

Jede Aktion steht im Broker-Protokoll: Zeit, Identität, Repo, Aktion (Klasse und konkrete Operation), Ziel (Ref, PR, Pfad), Zweck aus dem Arbeitskontext, Entscheidung (frei, Freigabe #N, abgelehnt mit Grund) und GitHub-Status. Die Hash-Kette deckt es ab. Nie Token, nie Inhalte von Dateien, Commits oder PR-Texten.

**Acceptance Scenarios**:

1. **Given** ein Push mit zwei Ref-Befehlen, **Then** stehen zwei Einträge mit Ref, alt und neu (je 12 Zeichen) im Protokoll.
2. **Given** ein Eintrag wird nachträglich geändert, **Then** meldet die Seite „Verkettung: verändert“.

### User Story 5 – Sichere Umstellung mit Rückweg (Priority: P1)

Der Nutzer trägt das PAT auf `/broker/` ein und bestätigt die Repo-Listen. Eine Probe (`pocket-github probe`) prüft den Broker-Weg mit eigener, isolierter Konfiguration, ohne den Alltag zu stören. Erst wenn sie grün ist, stellt `sudo pocket-github-mode broker` alle Rollen um und entfernt das Token aus `gh` und `git`. `sudo pocket-github-mode direkt` stellt den alten Weg wieder her. Danach erzeugt der Nutzer ein neues PAT, ersetzt es im Broker und widerruft das alte.

**Independent Test**: Host-Test mit Attrappen-Home: Umschalten hin und zurück, idempotent; Inventur findet Token-Muster ohne Werte auszugeben.

**Acceptance Scenarios**:

1. **Given** die Probe ist nicht grün, **When** `pocket-github-mode broker` läuft, **Then** bricht es ab und ändert nichts.
2. **Given** die Umstellung, **Then** enthält `~/.config/gh/hosts.yml` nur den Platzhalter, `git config --global --get-regexp credential` nichts von `gh`, `~/.git-credentials` existiert nicht, und die Inventur meldet keine Token-Muster im Home der Agenten-Kennung.
3. **Given** der Broker fällt nach der Umstellung aus, **When** der Nutzer `sudo pocket-github-mode direkt` ausführt, **Then** arbeiten die Rollen wieder direkt (bis zur Rotation mit der gesicherten alten Anmeldung, danach nach `gh auth login` durch den Nutzer).
4. **Given** die Umstellung ist abgeschlossen, **Then** erinnert die Seite den Nutzer an Rotation und Widerruf, bis er sie bestätigt.

### User Story 6 – Architektur-UI liest ohne eigenes Token (Priority: P2)

Der Status-Sammler `dienst:pocket-architektur` (Spec 019, Phase 5) liest offene PRs, Workflow-Läufe und wartende Deploys über den Broker. Er hat das Profil „nur lesen“ für die Repos der Bau-Rollen. Jeder schreibende Aufruf wird abgelehnt, nicht zur Freigabe gestellt.

**Acceptance Scenarios**:

1. **Given** das Profil „nur lesen“, **When** der Sammler `GET /repos/<owner>/<repo-a>/pulls` aufruft, **Then** antwortet der Broker mit den Daten.
2. **Given** dasselbe Profil, **When** ein schreibender Aufruf kommt, **Then** lehnt der Broker ab (keine Freigabe-Anfrage).

### Edge Cases

- **Tresor versiegelt**: `gh` und `git` scheitern sofort mit einer verständlichen Meldung („Broker: Tresor versiegelt, Nutzer muss entsperren“); keine Wartezeit, keine Anfrage. `git` zeigt sie als Fehlertext, `gh` als Fehlermeldung.
- **„Alles sperren“** stoppt auch GitHub sofort.
- **PAT abgelaufen oder widerrufen** (401): Hinweis an den Concierge, höchstens einmal je Stunde (wie Spec 005).
- **GitHub nicht erreichbar**: Fehler durchreichen, nichts wiederholen (schreibende Aufrufe nie).
- **Große Klone**: Das Gateway streamt; keine Größenbegrenzung für Packs wie bei `pocket-secret http` (dort 5 MB), aber Zeitgrenzen je Verbindung.
- **Weiterleitungen**: `gh` folgt ihnen selbst; der Broker setzt das Token nur für GitHub-API- und Git-Hosts, nie für Ziel-Hosts von Weiterleitungen (Logs, Artefakte, Release-Dateien).
- **SSH-Remotes** (`git@github.com:`): werden per `url.<gateway>.insteadOf git@github.com:` ebenfalls umgelenkt; SSH-Schlüssel gibt es nicht (ADR 20).
- **Unteragenten und Hooks** laufen in der cgroup der Rolle und gelten als diese Rolle.
- **Rolle umgeht den Broker** (eigene `insteadOf`-Einstellung entfernt, `gh` ohne Socket): Sie erreicht GitHub nur anonym. Öffentliches bleibt lesbar, mehr nicht.
- **Eine Rolle wirkt in eine andere hinein** (gleiche Unix-Kennung, Spec 005 Stufe C): Die Identität kommt aus der cgroup des Prozesses, der den Socket geöffnet hat; Verwechslung ist ausgeschlossen, Übernahme nicht (wie bei `pocket-secret`).
- **Push mit mehreren Refs**, von denen einer Freigabe braucht: Der ganze Push wird angehalten (atomar), der Bericht nennt je Ref den Grund.
- **Freigabe nach Ablauf von 60 Minuten** nicht genutzt: verfällt, steht im Protokoll.

## Requirements *(mandatory)*

### Functional Requirements

**Geheimnis und Token-Quelle**

- **FR-001**: Neuer Geheimnistyp „GitHub-Zugang“ (`kind=github`), Wert nur in OpenBao. Eingabe nur auf `/broker/` (Tailnet oder von außen mit Step-up), danach nie wieder angezeigt (nur Präfix-Art und letzte vier Zeichen, Ablaufdatum, falls GitHub es meldet).
- **FR-002**: Der Broker holt das Token über eine Token-Quelle (A11). Er fragt bei jeder Nutzung den Tresor bzw. einen Speicher mit kurzer Lebensdauer (höchstens 5 Minuten) und löscht Kopien nach dem Aufruf.
- **FR-003**: Das Token verlässt den Broker nur in Richtung `api.github.com`, `uploads.github.com` und `github.com` (Git über HTTPS), jeweils per HTTPS ohne Weiterleitung. Andere Hosts bekommen nie eine `Authorization`-Kopfzeile.

**Identität, Repo-Liste, Regeln**

- **FR-010**: Identität wie in Spec 005 aus `SO_PEERCRED` und cgroup (`rolle:<name>`, `dienst:<unit>`); am Git-Gateway (Loopback-TCP) aus der cgroup des Client-Sockets per `sock_diag` (research.md, Abschnitt 3). Lässt sich die Identität nicht bestimmen: ablehnen.
- **FR-011**: Je Identität eine Repo-Liste mit Einträgen `<owner>/<repo>`, Zustand (`angefragt`, `bestätigt`), Profil (`arbeiten` oder `nur lesen`) und Regel für den Default-Branch (`freigabe`, `frei`, `frei-nach-ci`). Nur bestätigte Einträge gelten.
- **FR-012**: Die Rolle fragt Erweiterungen mit Zweck an (`pocket-github repo anfragen`); höchstens 10 offene, verfallen nach 7 Tagen; Hinweis an den Concierge wie bei Spec 005.
- **FR-013**: Der Broker ordnet jeden Aufruf einer **kanonischen Aktion** zu: Repo, Klasse (`lesen`, `arbeiten`, `freigabe`), Operation (z. B. `pr.merge`, `ref.push`, `ref.delete`, `release.create`), Ziel und Bindungswerte. Die Zuordnung steht in einer Regeltabelle im Code mit Tests (contracts/github-broker.md, Abschnitt „Regeltabelle“).
- **FR-014**: Entscheidung: Identität ohne Liste oder Repo nicht bestätigt → abgelehnt (Repo-bezogen, A2). `lesen` → frei. `arbeiten` → frei bei Profil `arbeiten`, sonst abgelehnt. `freigabe` → Freigabe-Anfrage bei Profil `arbeiten`, sonst abgelehnt. Unbekannte schreibende Operationen → `freigabe` (A3).
- **FR-015**: Default-Branch-Push je Repo nach Regel: `freigabe` (Standard), `frei` (Fast-Forward ohne Freigabe), `frei-nach-ci` (Fast-Forward auf einen Commit, dessen Checks auf GitHub alle erfolgreich sind). Force-Push und Löschen des Default-Branches immer `freigabe`.
- **FR-016**: Force-Push (Nicht-Fast-Forward) auf jeden Branch, Löschen jeder Ref, Anlegen oder Ändern von Tags: `freigabe`.
- **FR-017**: Push, der Dateien unter `.github/workflows/` oder `.github/actions/` ändert: `freigabe` (Entscheidung des Nutzers, abschaltbar je Repo mit `workflow_rule=frei`).
- **FR-018**: Die Klasse jeder Operation (Regeltabelle im Code) lässt sich im Broker ohne Code überschreiben (`arbeiten` oder `freigabe`); Force-Push und Löschen bleiben immer `freigabe`.

**Freigaben**

- **FR-020**: Eine Freigabe-Anfrage enthält Identität, Repo, Operation, Ziel, Bindung (kanonische Form und SHA-256), Zweck (A6) und für Git-Pushes die Liste der Ref-Befehle. Der Nutzer sieht sie auf `/broker/` und gibt einmalig frei oder lehnt ab; von außen nur mit Step-up (Spec 018).
- **FR-021**: Eine Freigabe gilt 60 Minuten, nur für dieselbe Identität und dieselbe Bindung, und wird bei Ausführung verbraucht. Bindungswerte, die sich auf GitHub ändern können (Kopf-Commit eines PR, Stand einer Ref), prüft der Broker unmittelbar vor der Ausführung erneut.
- **FR-022**: Offene Freigabe-Anfragen derselben Bindung werden nicht verdoppelt; höchstens 10 offene je Identität.

**API-Weg (`gh`)**

- **FR-030**: Neuer Unix-Socket `/run/pocket-broker/gh.sock` (0666), der Klartext-HTTP annimmt, wie es `gh` mit `http_unix_socket` sendet (Ziel-Host aus der `Host`-Kopfzeile). Die `Authorization` der Rolle wird verworfen und durch das Token ersetzt.
- **FR-031**: REST: Zuordnung über Methode und Pfad. GraphQL (`POST /graphql`): Lesen frei; Mutationen nur nach Name aus einer Positivliste (`arbeiten`), alle anderen `freigabe`; Repo aus Argumenten bzw. Knoten-IDs (aufgelöst und zwischengespeichert).
- **FR-032**: Weiterleitungen gibt der Broker unverändert an `gh` zurück. Folgt `gh` ihnen über den Socket zu einem Host aus der Liste der GitHub-Inhalts-Hosts (contracts), leitet der Broker ohne Token weiter; andere Hosts: ablehnen.
- **FR-033**: Antworten werden wie in Spec 005 bereinigt (Token, Kodierungen, Präfixe); `Set-Cookie` entfällt.
- **FR-034**: Abgelehnte oder angehaltene Aufrufe antworten im Format von GitHub (`{"message": "Pocket-Broker: …", "documentation_url": …}` mit 403 bzw. GraphQL-`errors`), damit `gh` die Meldung zeigt.

**Git-Weg**

- **FR-040**: Git-Gateway für Smart HTTP (`info/refs`, `git-upload-pack`, `git-receive-pack`) auf `127.0.0.1:<PKB_GIT_PORT>`, Pfad `/<owner>/<repo>(.git)`. Nur diese drei Endpunkte, nur github.com als Ziel.
- **FR-041**: Bei `git-receive-pack` liest das Gateway die Ref-Befehle vor dem Pack, bestimmt für jeden die Operation (neuer Branch, Fast-Forward, Force, Löschen, Tag, Default-Branch) und entscheidet für den ganzen Push. Für Fast-Forward- und Workflow-Prüfung entpackt es das Pack in eine Quarantäne neben einem eigenen Spiegel des Repos (research.md, Abschnitt 4).
- **FR-042**: Angehaltene oder abgelehnte Pushes beantwortet das Gateway mit einem gültigen `report-status`, sodass `git` je Ref `[remote rejected] … (<Grund>)` zeigt.
- **FR-043**: Das Gateway streamt Packs in beide Richtungen; Zeitgrenze je Verbindung (Standard 30 Minuten), keine Größengrenze außer dem Plattenplatz der Quarantäne (Standard 2 GB, dann Abbruch mit Meldung).
- **FR-044**: Die Agenten-Kennung bekommt global `url."http://127.0.0.1:<port>/".insteadOf` für `https://github.com/` und `git@github.com:`; kein Credential-Helper für github.com.

**Werkzeuge**

- **FR-050**: `pocket-github` (nur Standardbibliothek, wie `pocket-secret`): `status`, `repos`, `repo anfragen`, `zweck`, `anfragen`, `warte <id>`, `probe`. Exit-Codes wie `pocket-secret` (0, 1, 2, 69, 75, 77).
- **FR-051**: `pocket-github-mode broker|direkt|status` (root, über `setup-host.sh`-Bibliothek): schaltet die Konfiguration der Agenten-Kennung um, idempotent; `broker` nur nach grüner Probe; legt bis zur Rotation eine root-eigene Sicherung der alten Anmeldung an (A Migration, research.md Abschnitt 8).
- **FR-052**: `pocket-github inventur` sucht im Home der Agenten-Kennung (Konfigurationen, `.git-credentials`, `.netrc`, Umgebungsdateien, `.git/config` der Arbeitsordner) nach GitHub-Token-Mustern und meldet Fundorte ohne Werte.

**Protokoll, Seite, Hinweise**

- **FR-060**: Jede Aktion ins Protokoll (Ereignis `github`), mit Identität, Repo, Operation, Ziel (kurz), Zweck (gekürzt), Entscheidung, GitHub-Status und Größe. Lesen über Git und REST darf zusammengefasst werden (höchstens ein Eintrag je Identität, Repo und Minute), schreibende Aktionen nie.
- **FR-061**: `/broker/` bekommt einen Bereich „GitHub“: Token (eintragen, ersetzen, Status), Repo-Listen je Identität (bestätigen, entfernen, Profil, Default-Branch-Regel, Vorschläge aus dem PAT), Freigabe-Anfragen, Erinnerung „altes PAT widerrufen“.
- **FR-062**: Hinweis an den Concierge bei neuer Freigabe- oder Repo-Anfrage, bei 401 und bei versiegeltem Tresor (wie Spec 005, ohne Werte, Zweck als Angabe der Rolle).

**Migration und Dokumentation**

- **FR-070**: Umstellung in der Reihenfolge: Broker-Weg gebaut → PAT im Broker → Listen bestätigt → Probe grün → Umschalten → Inventur sauber → Rotation. Jeder Schritt einzeln auf `pocket-status` sichtbar.
- **FR-071**: Anleitung `docs/anleitung-github-broker.md` mit Rotation: neues PAT erzeugen, im Broker ersetzen, altes widerrufen, weil das alte lange lesbar bei den Agenten lag.
- **FR-072**: Vorlage `host/templates/bauen/CLAUDE.md` und `docs/rollen.md` beschreiben den neuen Weg (bestehende `CLAUDE.md` der Rollen werden nicht automatisch geändert).

### Key Entities

- **GitHub-Zugang**: Geheimnis `kind=github`, Wert in OpenBao, Metadaten (Art, letzte vier Zeichen, Ablauf, zuletzt geprüft).
- **Repo-Eintrag**: Identität, `<owner>/<repo>`, Zustand, Profil, Default-Branch-Regel, Workflow-Regel, Herkunft (Anfrage, Vorschlag, Nutzer).
- **Arbeitskontext**: Identität, Zweck, optional Repo, gültig bis.
- **GitHub-Freigabe-Anfrage**: Identität, Repo, Operation, Ziel, kanonische Form, Hash, Zweck, Zustand, Gültigkeit, Ergebnis.
- **Protokolleintrag** (vorhandene Tabelle `audit`, Ereignis `github`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Nach der Umstellung findet die Inventur kein GitHub-Token im Home der Agenten-Kennung; `gh auth token` liefert nur den Platzhalter.
- **SC-002**: Der Alltag der Bau-Rolle (klonen, pullen, Branch pushen, PR anlegen und kommentieren, Läufe und Logs lesen) läuft ohne Freigabe und ohne geänderte Befehle; Mehraufwand pro Aufruf unter 300 ms ohne Netzanteil.
- **SC-003**: Jede Operation der Freigabeliste (Merge, Default-Branch, Löschen, Admin, Environments, Secrets, Einstellungen, Releases/Tags, Force-Push) wird in Tests angehalten, und nach Freigabe genau einmal ausgeführt.
- **SC-004**: Jede GitHub-Aktion einer Rolle steht im Protokoll mit Identität, Repo, Operation und Entscheidung; die Hash-Kette prüft grün.
- **SC-005**: Rückweg in unter 5 Minuten mit einem Befehl, getestet.

## Grenze bis Härtung H1 (ehrlich)

- Bis H1 haben Rollen `sudo` ohne Passwort. Eine kompromittierte Rolle mit Shell kann den Speicher des Brokers und des entsperrten OpenBao lesen und damit das Token. Der Broker schützt bis dahin gegen Versehen, Prompt-Injection ohne Shell, Lesen aus Dateien und Verläufen und gegen Aktionen am Nutzer vorbei, **nicht** gegen root.
- Auch mit H1: root auf dem laufenden Host liest das Token im entsperrten Tresor bzw. im Speicher des Brokers. Das bleibt außerhalb des Schutzes.
- Die Rotation nach der Umstellung ist nötig, weil das alte PAT lange lesbar bei den Agenten lag und in Verläufen, Sicherungen oder Kopien stecken kann.
- Freies Arbeiten auf Feature-Branches löst Workflows aus, die mit Repo-Secrets laufen können. Deshalb Workflow-Änderungen nur mit Freigabe (FR-017) und Environments mit Schutzregeln auf GitHub (Anleitung).

## Betroffene arc42-Kapitel

| Kapitel | Änderung |
| --- | --- |
| 03 Kontextabgrenzung | GitHub nur noch über den Broker |
| 05 Bausteinsicht | Broker: GitHub-Proxy (`gh.sock`), Git-Gateway, Regelwerk, Token-Quelle; Werkzeuge `pocket-github`, `pocket-github-mode` |
| 06 Laufzeitsicht | Push auf Feature-Branch, Push mit Freigabe, `gh pr create`/`merge`, Umstellung |
| 07 Verteilungssicht | Socket `gh.sock`, Gateway auf Loopback, Spiegel unter `/var/lib/pocket-broker/git/`, `AF_NETLINK` für den Broker |
| 08 Querschnittliche Konzepte | „Fähigkeit statt Geheimnis“; Ausnahme ADR 22 entfällt |
| 09 Architekturentscheidungen | neue ADR (GitHub über den Broker), ADR 22 abgelöst, ADR 9 präzisiert, Lese-Token aus Spec 019 verworfen |
| 11 Risiken | Token für root lesbar bis H1 und danach; Workflows auf Feature-Branches; Regeltabelle unvollständig |
| 12 Meilensteine | Umstellung und Rotation |
| 13 Offene Fragen | entschieden (Session 2026-11-30, zweite Runde); offen bleibt A9 (privates Instanz-Repo) |
