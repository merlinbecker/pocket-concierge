# Anleitung: GitHub über den Broker

Mit [Spec 022](../specs/022-github-ueber-broker/spec.md) liegt das GitHub-PAT nur noch im Rechte-Broker. Rollen arbeiten mit `gh` und `git` wie gewohnt; der Broker erkennt die Rolle, prüft Repo und Aktion, setzt das Token ein und protokolliert. Kritisches (Merge, Push auf den Default-Branch, Force-Push, Löschen, Tags, Releases, Secrets, Einstellungen, Workflow-Dateien, manueller Workflow-Start, Deploy-Freigaben) braucht eine einmalige Freigabe auf `/broker/`.

Alle Werte hier sind Platzhalter: `<owner>/<repo>`, `rolle:<bau>`, `<agent>` (die Agenten-Kennung aus `POCKET_CONCIERGE_USER`).

Nach `sudo pocket-update` sind `gh.sock` und das Git-Gateway da, aber **nichts ist umgestellt**: Die Rollen sprechen weiter direkt mit GitHub (Modus „direkt“), bis du die Schritte unten ausführst.

## 1. PAT im Broker eintragen

1. `/broker/` im Tailnet öffnen, im Menü **GitHub → Token** (`#/github/token`) → „Token eintragen oder ersetzen“.
2. **Dasselbe PAT** eintragen, das die Agenten heute haben. Ein neues PAT kommt erst nach der Umstellung (Schritt 6); so bleibt der Rückweg bis dahin ohne neues Token möglich.
3. Die Seite prüft das Token bei GitHub (`GET /user`) und zeigt Art, letzte vier Zeichen, Konto und Ablauf. Der Wert wird nie wieder angezeigt.

## 2. Repo-Listen bestätigen

1. Auf dem Server als `<agent>` die Inventur ansehen (zeigt Fundorte von Tokens, nie Werte, und die Remotes je Rolle):

   ```bash
   pocket-github inventur
   ```

2. Auf `/broker/` im Menü **GitHub → Repos je Rolle** (`#/github/repos`) je Rolle die Repos eintragen (Karte „Ein Repo eintragen“ aufklappen, „Vorschläge aus dem PAT“ hilft). Auf dem Telefon steht jedes eingetragene Repo als eine Zeile; Profil, Regeln und „Entfernen“ erscheinen nach Tippen auf die Zeile, angefragte Repos stehen oben mit „Bestätigen“/„Ablehnen“. Je Repo:
   - **Profil** `arbeiten` (Standard) oder `nur lesen`.
   - **Default-Branch**: `Freigabe` (Standard), `frei` (nur Fast-Forward) oder `frei nach CI`. Für das Repo von Pocket Concierge gilt nach Entscheidung des Nutzers vorerst `frei` (nur Fast-Forward); alle anderen bleiben bei `Freigabe`.
   - **Workflow-Dateien** (`.github/workflows/`, `.github/actions/`): `Freigabe` (Standard, auch auf Feature-Branches) oder `frei`.
   **Mehrere Repos auf einmal** ([Spec 070](../specs/070-sammel-freigabe/spec.md)): in derselben Ansicht oben in der Karte „Mehrere Repos auf einmal eintragen“ bei **Für** die Rolle oder den Dienst aus der Liste wählen (alle Rollen des Servers stehen dort, auch ohne Einträge; sonst „Andere …“ und `rolle:<name>` bzw. `dienst:<unit>` eintippen), „Repos aus dem PAT laden“ (auch über 100 Repos), mit „alle“/„keine“ und Häkchen auswählen, einmal Profil, Default-Branch und Workflow-Dateien setzen, „Alle eintragen“. Jedes Repo wird einzeln eingetragen und protokolliert, die Seite zeigt je Repo „eingetragen“, „vorhanden“ oder einen Fehler. Schon bestätigte Repos bleiben unverändert, offene Anfragen werden bestätigt. Später angelegte Repos kommen nicht von selbst dazu. Repos, die nicht vorausgewählt sein sollen, stehen in `pocket-concierge.env` als `POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE="<owner>/<privat>,<owner>/<anderes>"` (wirkt nach `sudo pocket-update`, wird zu `PKB_GITHUB_BULK_EXCLUDE` in `broker.env`); sie lassen sich in der Liste trotzdem anhaken.
3. Auch der Concierge braucht seine Liste (sein privates Gedächtnis-Repo), weil alle Rollen ein Home teilen und gemeinsam umgestellt werden.
4. Rollen können selbst anfragen: `pocket-github repo anfragen <owner>/<repo> --zweck "…"`; gültig erst nach deiner Bestätigung.

Unter **GitHub → Regeln** (`#/github/regeln`, [Spec 071](../specs/071-broker-seite-ordnen/spec.md)) lässt sich ohne Code ändern, welche Operation frei ist und welche eine Freigabe braucht: je Operation ein Schalter, aus = „jedes Mal fragen“, an = „dauerhaft erlaubt, bis du es zurückstellst“. Die Regel gilt für alle Rollen in allen ihren Repos. Merge, Auto-Merge, Releases und Tags stehen oben; „geändert“ markiert Abweichungen vom Standard. Force-Push, Löschen, nicht prüfbare Pushes und unbekannte schreibende Aufrufe bleiben immer Freigabe (ohne Schalter). Offene Freigaben der Rollen stehen unter **Anfragen** (Zahl oben rechts), erledigte unter **Protokoll → GitHub-Anfragen**.

## 3. Probe (ändert nichts am Alltag)

Als Rolle (z. B. in der Sitzung der Bau-Rolle, damit der Broker sie an der cgroup erkennt):

```bash
pocket-github probe --repo <owner>/<repo> --push
```

Die Probe nutzt eine eigene, isolierte Konfiguration in einem Temp-Ordner und prüft `gh api user`, `gh api repos/…`, `gh pr list`, `git ls-remote`, einen Klon über das Gateway, einen Push auf einen Wegwerf-Branch `pocket-probe/<zeit>` (frei) und dass dessen Löschen eine Freigabe braucht. Sie sucht in allen Ausgaben und in ihrer Konfiguration nach Token-Mustern (nicht im Code des geklonten Repos, dort stehen oft erfundene Token in Tests) und meldet das Ergebnis an den Broker. Eine rote Probe sperrt das Umschalten sofort; es zählt immer die jüngste. Den Wegwerf-Branch kannst du danach freigeben und löschen lassen oder auf GitHub löschen. Ohne `--push` bleibt GitHub unverändert.

`pocket-status` zeigt danach „Probe grün“.

## 4. Umstellen

Als root (bzw. mit H1 als Admin-Kennung):

```bash
sudo pocket-github-mode status
sudo pocket-github-mode broker
```

`broker` bricht ohne Änderung ab, wenn kein PAT im Broker liegt, der Tresor versiegelt ist, keine Repos bestätigt sind oder die Probe fehlt bzw. älter als 24 Stunden ist. Sonst:

1. Sicherung der alten Anmeldung (`~/.config/gh/hosts.yml`, `config.yml`, `~/.git-credentials`, Credential-Helper aus `~/.gitconfig`) nach `/var/lib/pocket-concierge/github-direkt.bak` (root, 0600). Eine vorhandene Sicherung wird nie überschrieben.
2. `hosts.yml` bekommt den Platzhalter `pocket-broker` statt des Tokens, `config.yml` die Zeile `http_unix_socket: /run/pocket-broker/gh.sock`.
3. Der Credential-Helper von `gh` für github.com fällt weg, ebenso github.com-Zeilen in `~/.git-credentials`.
4. `~/.gitconfig` bekommt `url."http://127.0.0.1:7380/".insteadOf` für `https://github.com/`, `git@github.com:` und `ssh://git@github.com/`.
5. Die Inventur läuft erneut und muss sauber sein.

Danach in einer Rolle kurz prüfen: `gh auth token` zeigt nur `pocket-broker`, `git fetch` und `gh pr list` gehen, `pocket-github status` zeigt das Token „im Broker“.

## 5. Rückweg

```bash
sudo pocket-github-mode direkt
```

Entfernt Socket und `insteadOf` und stellt die gesicherte Anmeldung wieder her (unter einer Minute). Beliebig oft hin und zurück möglich, solange die Sicherung existiert. Nach der Rotation (Schritt 6) gibt es keine Sicherung mehr; dann als `<agent>` neu anmelden: `gh auth login` und `gh auth setup-git`.

## 6. Rotation: neues PAT, altes widerrufen

Nötig, weil das alte PAT lange lesbar bei den Agenten lag und in Verläufen, Sicherungen oder Kopien stecken kann.

1. Auf GitHub ein **neues** fine-grained PAT erzeugen (gleiche Repos und Rechte wie das alte).
2. Auf `/broker/` → **GitHub → Token** → „Token eintragen oder ersetzen“ das neue PAT eintragen. Die Seite meldet „Neues PAT eingetragen“.
3. Auf GitHub das **alte** PAT widerrufen.
4. Auf `/broker/` unter **GitHub → Token** „Altes PAT widerrufen“ bestätigen.
5. `sudo pocket-github-mode bestaetige-rotation` löscht die Sicherung (sie enthielt das alte PAT).

## Alltag der Rollen

- Arbeitskontext setzen, damit Protokoll und Freigaben einen Zweck haben: `pocket-github zweck "Spec 022 bauen" --repo <owner>/<repo>`.
- Meldet `gh` oder `git` „Freigabe nötig (#N)“: `pocket-github warte N`, nach der Freigabe **denselben** Befehl wiederholen (gilt 60 Minuten, einmal). Ändert sich der Push oder der Kopf-Commit eines PR, braucht es eine neue Freigabe.
- `pocket-github anfragen` zeigt die eigenen Anfragen, `pocket-github zweck --anfrage N "…"` reicht einen Zweck nach.
- Exit-Codes: 0 ok, 1 Fehler, 2 Aufruf falsch, 69 Broker nicht erreichbar, 75 Tresor versiegelt, 77 nicht erlaubt.

## Grenzen

- Bis zur Härtung H1 haben Rollen `sudo`; eine kompromittierte Rolle mit Shell kann den Speicher des Brokers lesen. Der Broker schützt gegen Versehen, Prompt-Injection ohne Shell und Aktionen am Nutzer vorbei, nicht gegen root.
- Feature-Branches lösen Workflows aus. Workflow-Dateien brauchen deshalb eine Freigabe; zusätzlich empfiehlt sich auf GitHub ein Environment mit Schutzregel für Deploys und ein Branch-Schutz für den Default-Branch als zweite Linie.
- Wer den Broker umgeht (Socket oder `insteadOf` entfernt), erreicht GitHub nur ohne Token.
