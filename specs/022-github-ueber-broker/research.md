# Research: GitHub über den Broker

**Spec**: [spec.md](spec.md) · **Stand**: 2026-11-30

Geprüft auf dem Server mit `git` 2.43 und `gh` 2.45 (Ubuntu-Pakete), Linux 6.8. Was hier „geprüft“ heißt, ist ausprobiert; „Annahme“ ist im Spike (Phase 0 im Plan) zu bestätigen.

## 1. Ausgangslage

- `gh auth login --with-token` legt das fine-grained PAT in `~/.config/gh/hosts.yml` der Agenten-Kennung; `gh auth setup-git` trägt `!gh auth git-credential` als Credential-Helper für github.com ein (`docs/rollen.md`). Alle Rollen teilen dieses Home.
- Der Broker (Spec 005) kann heute „benutzen“: `pocket-secret http` mit Ziel-Bindung, Kopfzeilen-Schablone, Bereinigung der Antwort, 5 MB Antwortgrenze, Identität aus `SO_PEERCRED` und cgroup (`broker/pocket_broker/peer.py`). Für `gh` und `git` reicht das nicht: `gh` spricht viele Endpunkte und GraphQL, `git` braucht Smart HTTP mit großen, gestreamten Packs.
- Spec 005 User Story 7 sah „übergeben für einen Befehl“ vor (`pocket-secret run -- gh …`). Das Bedrohungsmodell dort sagt selbst: „übergeben“ ist für eine kompromittierte Rolle gleichbedeutend mit „lesen“. Diese Spec ersetzt den Weg für GitHub durch „benutzen“.

## 2. Git-Weg: drei Optionen

| | (a) Credential-Helper über den Broker | (b) Smart-HTTP-Weiterleitung im Broker | (c) `url.<broker>.insteadOf` |
| --- | --- | --- | --- |
| Wie | `credential.helper` fragt den Broker; der gibt `password=<token>` an `git` | `git` spricht HTTP mit dem Broker; der ruft github.com mit `Authorization` auf | Konfiguration, die `https://github.com/…` auf eine andere Basis-URL umschreibt |
| Token bei der Rolle | **ja**: im Prozess von `git` und `git-remote-https`, über `/proc/<pid>/mem` oder `GIT_TRACE_CURL` bzw. einen eigenen Helper-Aufruf (`git credential fill`) lesbar | **nein** | allein kein Transport, nur die Umlenkung |
| Regeln je Ref | nein, der Broker sieht den Push nicht | ja, Ref-Befehle stehen vor dem Pack | – |
| Aufwand | klein | mittel (Gateway, Streaming, Ref-Prüfung) | sehr klein |

**Bewertung**: (a) widerspricht dem Ziel: `git credential fill` gibt der Rolle das Token mit einem Befehl. Auch ein Helper, der nur einmal antwortet, hilft nicht, weil die Rolle `git` beliebig oft starten kann. (c) ist kein eigener Weg, sondern der Schalter, der (b) ohne Änderung an Befehlen und Remotes wirksam macht.

**Empfehlung: (b) mit (c).** Ein Git-Gateway im Broker; `url."http://127.0.0.1:<port>/".insteadOf "https://github.com/"` (und `git@github.com:`) für die Agenten-Kennung. Die Rolle hat kein Token, das Gateway sieht jeden Push vor GitHub und kann je Ref entscheiden. Wer die Umlenkung entfernt, erreicht GitHub nur anonym.

### Warum Loopback-TCP und nicht der Unix-Socket

`git` (2.43, `git help config`) kennt für HTTP keinen Unix-Socket (nur `trace2` und `fsmonitor` nutzen welche). Remote-Helper wie `git-remote-<x>` könnten über einen Socket sprechen, müssten aber das zustandsbehaftete Pack-Protokoll auf GitHubs zustandsloses Smart HTTP abbilden (`stateless-connect` deckt nur Abrufe ab, nicht Push). Das ist deutlich mehr Code. Loopback-TCP ist einfacher; die Identität kommt dann nicht aus `SO_PEERCRED`, sondern aus der cgroup des Client-Sockets (Abschnitt 3).

## 3. Identität am Loopback-Gateway

**Geprüft**: `ss -t --cgroup` zeigt als nicht privilegierter Nutzer die cgroup fremder Sockets, z. B. `cgroup:/system.slice/system-pocket\x2drole.slice/pocket-role@<rolle>.service`. Das läuft über `sock_diag` (Netlink, `INET_DIAG_CGROUP_ID`, Kernel ≥ 5.x); die ID ist die Inode des cgroup-Ordners unter `/sys/fs/cgroup`.

Ablauf im Gateway: Verbindung annehmen → Quell- und Zielport des Clients → `sock_diag`-Abfrage für genau dieses 4-Tupel → cgroup-ID → Pfad (Suche in `/sys/fs/cgroup`, zwischengespeichert) → dieselbe Funktion `identity_from_cgroup` wie heute. Findet sich nichts oder ist die Verbindung nicht von `127.0.0.1`: ablehnen.

- Die cgroup gehört zum Socket (bei dessen Anlage gesetzt), nicht zu einer Angabe der Rolle. Ein Prozess kann einen Socket an einen anderen Prozess derselben Kennung weiterreichen; das ist dieselbe Grenze wie bei `SO_PEERCRED` (Spec 005, Stufe C).
- Die Unit des Brokers braucht `AF_NETLINK` in `RestrictAddressFamilies` (heute nur `AF_UNIX AF_INET AF_INET6`).
- Alternative ohne Netlink wäre ein Weiterleiter je Rolle in deren cgroup (lauscht auf TCP, spricht Unix-Socket zum Broker). Verworfen: ein Prozess mehr je Rolle, und jede andere Rolle könnte seinen Port benutzen.

## 4. Push-Regeln: was das Gateway sehen kann

Ein `git-receive-pack`-Request beginnt mit pkt-lines `<alt> <neu> <ref>\0<fähigkeiten>`, dann das Pack. Daraus folgt ohne weiteres:

- **Löschen**: `neu` = Null-ID. **Neue Ref**: `alt` = Null-ID. **Tag**: `refs/tags/…`. **Default-Branch**: Ref = `refs/heads/<default>` (Default aus der API, A7).

Nicht direkt sichtbar sind **Force-Push** (ist `alt` Vorfahr von `neu`?) und **geänderte Pfade** (`.github/workflows/`). Dafür zwei Wege:

| | V1: Spiegel und Quarantäne im Broker | V2: Zwischen-Ref auf GitHub |
| --- | --- | --- |
| Wie | Broker hält je Repo einen Bare-Spiegel (`/var/lib/pocket-broker/git/<owner>/<repo>.git`, Abruf mit Token). Pack per `git index-pack --stdin --fix-thin` in ein Quarantäne-Objektverzeichnis mit dem Spiegel als `alternates`, dann `git merge-base --is-ancestor alt neu` und `git diff --name-only` | Push erst auf eine Hilfs-Ref, dann `PATCH /git/refs/…` mit `force=false` (GitHub verweigert Nicht-Fast-Forward), Pfade über die Compare-API |
| Vorteil | prüft lokal und vollständig, bevor etwas GitHub erreicht | kein Spiegel, wenig Platz |
| Nachteil | Plattenplatz, `git` im Broker, Spiegel muss vor der Prüfung aktuell sein (ein `fetch` je Push) | Objekte landen vor der Entscheidung auf GitHub; Antwort an `git` muss umgeschrieben werden; Hilfs-Refs auf GitHub ungeprüft (Annahme) |

**Empfehlung V1.** Das Pack wird ohnehin vollständig angenommen, bevor es weitergeht; die Prüfung kostet bei üblichen Pushes Sekundenbruchteile. Schlägt die Prüfung fehl (Zeit, Platz), gilt der Push als `freigabe`, nicht als frei. Der Spiegel dient zugleich als Cache für Abrufe (spätere Optimierung, nicht Teil dieser Spec).

**Antwort an `git`**: Das Gateway antwortet bei Anhalten selbst mit `unpack ok` und `ng <ref> Freigabe nötig: #N` im Format `report-status` (bzw. `report-status-v2`), über Sideband, wenn der Client es angeboten hat. `git` zeigt dann `! [remote rejected] <ref> (Freigabe nötig: #N)`. Annahme: Bei HTTP-Fehlern (403 für fremde Repos) zeigt `git` einen `text/plain`-Body als Meldung; im Spike prüfen, sonst `report-status` bzw. Fehlerpaket `ERR` im `info/refs`.

## 5. API-Weg: wie `gh` nutzbar bleibt

| | Wie | Bewertung |
| --- | --- | --- |
| **`http_unix_socket` von `gh`** | `gh config set http_unix_socket /run/pocket-broker/gh.sock`; `gh` schickt jeden Request als **Klartext-HTTP** über den Socket, Ziel in `Host` | **Geprüft**: `gh api user` mit Platzhalter-Token sendet `GET /user HTTP/1.1`, `Host: api.github.com`, `Authorization: token <platzhalter>` im Klartext an den Socket und zeigt die Antwort. Identität per `SO_PEERCRED` wie heute. Alle `gh`-Befehle bleiben unverändert. **Empfohlen** |
| `GH_HOST` auf einen lokalen Proxy | `gh` hält ihn für GitHub Enterprise: `https://<host>/api/v3`, GraphQL unter `/api/graphql` | braucht HTTPS mit lokalem Zertifikat, Pfade umschreiben, Links in Ausgaben zeigen auf localhost; schlechter |
| `HTTPS_PROXY` mit TLS-Aufbruch | Broker als MITM-Proxy mit eigener CA | eigene CA mit Schlüssel im Broker, die `gh` (und damit die Rolle) vertraut; zu viel Angriffsfläche |
| Wrapper `pocket-gh` | eigener CLI, der Aufrufe an den Broker schickt | verliert den Funktionsumfang von `gh`; jede neue Funktion wäre Nacharbeit. Bleibt als Rückfall für einzelne Aufrufe (`pocket-github api …`) |
| GitHub-MCP-Server im Broker | MCP-Tools statt `gh` | ADR 22 hatte ihn wegen fehlender lokaler Klone verworfen; Rollen müssten umlernen; später möglich, nicht jetzt |

`gh` braucht trotzdem eine „Anmeldung“: `hosts.yml` bekommt den Platzhalter `pocket-broker` als Token (kein Geheimnis). Der Broker verwirft jede `Authorization` der Rolle. `gh auth setup-git` darf nicht mehr gelten (Credential-Helper entfernen), sonst gäbe `gh` den Platzhalter an `git`, was harmlos, aber verwirrend wäre.

**Weiterleitungen**: `gh run view --log`, `gh run download` und Release-Downloads bekommen 302 auf Inhalts-Hosts (z. B. `*.actions.githubusercontent.com`, `objects.githubusercontent.com`, `codeload.github.com`, Blob-Speicher für Logs). `gh` folgt selbst, wieder über den Socket. Der Broker leitet an eine feste Liste solcher Hosts weiter, **ohne** Token (die URLs sind signiert), und lehnt andere ab. Die genaue Liste ergibt der Spike mit den Befehlen, die die Rollen nutzen.

## 6. Aktion und Repo erkennen

- **REST**: Methode und Pfad (`/repos/{owner}/{repo}/…`) ergeben Repo und Operation über eine Regeltabelle (contracts). Unbekannte `GET` sind `lesen`, unbekannte schreibende Methoden `freigabe` (A3).
- **GraphQL** (`gh pr create`, `gh pr merge`, `gh pr view` u. a. nutzen es): Die Abfrage wird geparst (Abhängigkeit `graphql-core`, reines Python, MIT, als Distributionspaket `python3-graphql-core` bzw. im venv des Brokers). `query` ist `lesen`. `mutation`: jedes Feld der obersten Ebene muss auf der Positivliste stehen (`createPullRequest`, `updatePullRequest`, `addComment`, `addPullRequestReview` mit `event: COMMENT`, `addPullRequestReviewThread`, `createIssue`, `updateIssue`, `closePullRequest`, `reopenPullRequest`, `markPullRequestReadyForReview`, `convertPullRequestToDraft`, `requestReviews`, Labels), sonst `freigabe` (u. a. `mergePullRequest`, `enablePullRequestAutoMerge`, `deleteRef`, `updateRef`, `createRef` auf Tags, `updateRepository`, `approveDeployments`). Repo: aus `repository(owner:, name:)` oder aus Knoten-IDs der Variablen (`repositoryId`, `pullRequestId`, `subjectId`), aufgelöst per `node(id:)` mit dem Token und zwischengespeichert.
- **Grenze**: Lesende GraphQL-Abfragen ohne erkennbares Repo (z. B. Suche) sind frei und als „Repo unbestimmt“ protokolliert (A2). Das PAT reicht ohnehin nur so weit, wie der Nutzer es freigegeben hat.

## 7. Freigabe ohne langes Warten

Ein HTTP-Aufruf von `gh` oder `git` kann nicht stundenlang auf den Nutzer warten. Deshalb: anhalten, Anfrage anlegen, sofort mit „Freigabe nötig: #N“ antworten. Nach der Freigabe wiederholt die Rolle denselben Befehl (`pocket-github warte <N>` blockiert bis zur Entscheidung, höchstens 30 Minuten). Die Bindung ist die kanonische Aktion (wie `pocket-privd`, Spec 016):

- Push: Repo, Ref, alter und neuer Commit (je Ref-Befehl, Push als Ganzes).
- Merge: Repo, PR-Nummer, Kopf-Commit (vor Ausführung neu abgefragt), Merge-Art.
- Sonstige REST-/GraphQL-Aufrufe: Repo, Methode, Pfad bzw. Mutation und SHA-256 des kanonisch sortierten JSON-Bodys ohne flüchtige Felder (z. B. `clientMutationId`).

Verworfen: Broker führt nach Freigabe selbst aus (Body müsste gespeichert werden, bei Git das ganze Pack; die Rolle sähe das Ergebnis nicht im eigenen Befehl).

## 8. Migration und Rückweg

Weil alle Rollen ein Home teilen (A8), gibt es nur „alle direkt“ oder „alle über den Broker“. Deshalb:

1. **Bauen und testen** gegen Attrappen (Phasen 1–3 im Plan), Einspielen ändert noch nichts am Alltag (neue Sockets, Seite, CLI).
2. **PAT im Broker** (der Nutzer trägt dasselbe PAT ein, das die Agenten haben; Rotation erst nach der Umstellung, damit der Rückweg bis dahin ohne neues Token geht).
3. **Inventur** (`pocket-github inventur`, ohne Werte): wo liegt das Token, welche Remotes nutzen die Rollen (alle `.git/config` unter `~/roles/*`), daraus Vorschläge für die Repo-Listen; der Nutzer bestätigt.
4. **Probe** (`pocket-github probe`) mit isolierter Konfiguration (`GH_CONFIG_DIR` und `GIT_CONFIG_GLOBAL` auf einen Temp-Ordner): `gh api user`, `gh pr list` in einem gelisteten Repo, `git ls-remote`, Klon, Push auf einen Wegwerf-Branch `pocket-probe/<zeit>` und dessen Löschen (Löschen braucht Freigabe; die Probe prüft genau das und räumt nach Freigabe auf oder lässt den Branch mit Hinweis stehen).
5. **Umschalten** (`sudo pocket-github-mode broker`): alte `hosts.yml` und Credential-Einträge root-eigen sichern (`/var/lib/pocket-concierge/github-direkt.bak`, 0600), Platzhalter und `http_unix_socket` eintragen, `insteadOf` setzen, Credential-Helper entfernen, Inventur erneut.
6. **Rückweg** (`sudo pocket-github-mode direkt`): Konfiguration und Sicherung zurück. **Nach der Rotation** gibt es keine Sicherung mehr (sie enthielte das widerrufene Token); dann meldet der Nutzer `gh` im Notfall selbst neu an.
7. **Rotation**: neues PAT erzeugen (gleiche Repos und Rechte), im Broker ersetzen, altes widerrufen, Sicherung löschen (`pocket-github-mode bestaetige-rotation`). Grund: Das alte Token lag lange lesbar bei den Agenten und kann in Verläufen, Sicherungen und Kopien stecken.

**Ehrlich**: Bis H1 kann eine Rolle mit sudo auch die Sicherung lesen; sie ist nur ein Übergang von Stunden bis Tagen und verschwindet mit der Rotation.

## 9. GitHub App mit Installation Tokens als Alternative

| | PAT im Broker | GitHub App (Installation Tokens) |
| --- | --- | --- |
| Langlebiges Geheimnis | PAT (bis 1 Jahr, fine-grained) | privater Schlüssel der App (unbefristet bis zum Widerruf) |
| Was bei der Nutzung kursiert | das PAT selbst bei jedem Aufruf | kurzlebige Tokens (1 h), auf Wunsch je Aufruf auf Repos und Rechte verkleinert |
| Rechte | wie das PAT, für alle Rollen gleich | je Installation; Broker kann je Rolle ein kleineres Token anfordern (`repositories`, `permissions` beim Ausstellen) |
| Identität auf GitHub | das Konto des Nutzers (Commits, PRs, Kommentare „von ihm“) | `<app>[bot]`; der Nutzer kann PRs der App selbst reviewen und approven (bei PAT-PRs nicht, eigene PRs) |
| Workflows | Push mit PAT löst Workflows aus | Push mit Installation Token löst Workflows aus (anders als `GITHUB_TOKEN`) |
| Einrichtung | Token erzeugen, eintragen | App anlegen, Rechte wählen, auf Konto installieren, Schlüssel eintragen; JWT (RS256) im Broker signieren (Abhängigkeit `cryptography` oder `openssl`) |
| Grenzen | – | einige Endpunkte nur für Nutzer-Tokens (z. B. nutzerbezogene Daten, manches bei Gists, Sternen, Benachrichtigungen); Rate-Limit je Installation |
| Bis H1 / root | PAT im Speicher lesbar | Schlüssel im Speicher lesbar; gleich schlecht, aber kurzlebige Tokens in Logs oder Kopien verfallen nach 1 h |

**Bewertung**: Die App ist sicherheitlich besser (kurzlebige, verkleinerbare Tokens, eigene Bot-Identität, echte Reviews durch den Nutzer möglich) und eine ernsthafte Alternative. Sie kostet mehr Einrichtung, ändert die Autorenschaft auf GitHub und bringt Kryptografie in den Broker. Der entscheidende Schritt, das Token aus den Agenten zu holen und jede Aktion am Kontext zu prüfen, ist bei beiden gleich. **Empfehlung**: PAT im Broker jetzt, mit austauschbarer Token-Quelle (A11), und die App als eigene, spätere Phase, wenn Bot-Identität und Reviews gewünscht sind (offene Frage 2 im Plan).

## 10. Weitere verworfene Alternativen

- **Separates Lese-Token** (Spec 019, ADR 55 bzw. 56): ein weiteres Geheimnis beim Nutzer, nur für einen Dienst; mit Regeln je Identität unnötig. Der Sammler bekommt das Profil „nur lesen“.
- **PAT bei den Agenten lassen** (Status quo, ADR 22): jede Rolle und jede Prompt-Injection kann es lesen und alles tun, was es darf; kein Protokoll, keine Freigabe.
- **Fine-grained Token je Rolle**: kleinere Rechte je Rolle, aber mehrere Tokens zu pflegen, weiterhin bei den Agenten und damit lesbar; keine Regeln je Aktion (Merge vs. Kommentar), kein Protokoll. Alle Rollen teilen zudem ein Home und damit `hosts.yml`.
- **Branch-Schutz und Rulesets auf GitHub statt Regeln im Broker**: sinnvoll als zweite Linie (Anleitung empfiehlt sie), aber der Nutzer selbst arbeitet mit demselben Konto, und Schutzregeln für das eigene Konto bremsen ihn genauso. Der Broker kennt außerdem die Rolle, GitHub nicht.

## 11. Aufwand für die Bereinigung

Antworten der API werden wie heute bereinigt (Token, Kodierungen, Präfix `github_pat_`, `ghp_`, `ghs_`). Packs werden nicht durchsucht: GitHub spiegelt kein Token in Packs zurück, und ein Durchsuchen großer Binärdaten kostet viel; Sideband-Text (Meldungen von GitHub) wird bereinigt.

## 12. Spike (Phase 0, 2026-11-30)

- **`sock_diag` aus Python**: Eine Netlink-Anfrage `SOCK_DIAG_BY_FAMILY` (`NETLINK_SOCK_DIAG`, `inet_diag_req_v2` mit genauem 4-Tupel und `INET_DIAG_NOCOOKIE`) liefert für den Client-Socket einer Loopback-Verbindung `uid` und das Attribut `INET_DIAG_CGROUP_ID` (21), ohne dass es eigens angefordert werden muss. Die ID ist die Inode des cgroup-Ordners; ein Durchlauf über `/sys/fs/cgroup` (zwischengespeichert) ergibt den Pfad, z. B. `/system.slice/system-pocket\x2drole.slice/pocket-role@<rolle>.service`. Als nicht privilegierter Nutzer geprüft; im Broker braucht die Unit `AF_NETLINK`. Umsetzung: `broker/pocket_broker/github/peer_tcp.py`.
- **`gh` 2.45 mit `http_unix_socket`**: jeder Request im Klartext mit `Host: api.github.com`, `Authorization: token <platzhalter>`, `Connection: close`, `Accept-Encoding: gzip`, Bodys mit `Content-Length`. `gh auth status` fragt `GET /` (Kopfzeile `X-Oauth-Scopes`), `gh pr list` schickt eine GraphQL-`query` mit Fragment und `repository(owner: $owner, name: $repo)`. `gh auth token` gibt nur den Platzhalter aus.
- **Smart HTTP**: Ergebnisse aus den Tests der Phase 3 (echtes `git` 2.43 gegen `git http-backend` hinter dem Gateway): `git` zeigt bei `info/refs` mit 403 einen `text/plain`-Body als `remote:`-Zeile; ein eigener `report-status` mit `unpack ok` und `ng <ref> <grund>` (bei `side-band-64k` in Band 1 verpackt, Hinweis in Band 2) erscheint als `! [remote rejected] <ref> (<grund>)` und `remote: …`. Die Quarantäne mit `git index-pack --stdin --fix-thin` in ein eigenes Objektverzeichnis (`GIT_OBJECT_DIRECTORY`, Spiegel als `GIT_ALTERNATE_OBJECT_DIRECTORIES`) reicht für `merge-base --is-ancestor` und `diff --name-only`.
- **Weiterleitungs-Hosts**: festgelegt auf `codeload.github.com`, `objects.githubusercontent.com`, `raw.githubusercontent.com`, `release-assets.githubusercontent.com`, `github-releases.githubusercontent.com`, `*.actions.githubusercontent.com` und `*.blob.core.windows.net`; nur `GET`/`HEAD`, nie mit Token. Ein echter Lauf gegen github.com war im Spike nicht möglich (kein Token im Test); die Probe (`pocket-github probe`) prüft das vor der Umstellung.
