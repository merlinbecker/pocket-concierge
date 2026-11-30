# Vertrag: GitHub über den Broker

## 1. API-Eingang `gh.sock`

- Pfad `/run/pocket-broker/gh.sock`, 0666, Identität per `SO_PEERCRED` und cgroup.
- Anfrage: HTTP/1.1 im Klartext, wie `gh` mit `http_unix_socket` sie sendet; Ziel-Host aus `Host`.
- Hosts **mit Token**: `api.github.com`, `uploads.github.com`. Hosts **ohne Token** (Ziele von Weiterleitungen, Liste im Spike vervollständigt): `codeload.github.com`, `objects.githubusercontent.com`, `*.actions.githubusercontent.com`, Blob-Speicher für Logs und Artefakte. Andere Hosts: 403.
- Die Kopfzeilen `Authorization`, `Cookie`, `Proxy-*` der Rolle werden verworfen. Weiterleitungen werden nicht verfolgt, sondern an `gh` zurückgegeben.
- Antworten bereinigt wie in `proxy.py` (Token, Kodierungen, Präfixe `github_pat_`, `ghp_`, `gho_`, `ghs_`, `ghu_`); `Set-Cookie` entfernt.
- Angehalten: `403`, `{"message": "Pocket-Broker: Freigabe nötig (#N). Nach Freigabe denselben Befehl wiederholen; pocket-github warte N", "documentation_url": "pocket-github status"}`. Bei GraphQL `200` mit `{"errors": [{"type": "FORBIDDEN", "message": "…"}]}`.
- Abgelehnt: `403` mit Grund (`Repo nicht in der Liste: pocket-github repo anfragen <owner>/<repo> --zweck …`, `nur lesen`, `unbekannte Identität`). Versiegelt: `503` mit „Tresor versiegelt“. Gesperrt: `423`.

## 2. Git-Gateway

- `http://127.0.0.1:<PKB_GIT_PORT>/<owner>/<repo>(.git)/info/refs?service=git-upload-pack|git-receive-pack`, `…/git-upload-pack`, `…/git-receive-pack`. Sonst 404.
- Identität per `sock_diag` aus der cgroup des Client-Sockets; nicht bestimmbar → 403.
- Ziel nur `https://github.com/<owner>/<repo>.git/…` mit `Authorization: Basic base64(x-access-token:<token>)`.
- `receive-pack`: Ref-Befehle lesen, Pack in Quarantäne, Entscheidung für den ganzen Push; angehalten oder abgelehnt → eigener `report-status` mit `ng <ref> <grund>` je Ref.
- Konfiguration der Agenten-Kennung (von `pocket-github-mode broker`):

```text
[url "http://127.0.0.1:<port>/"]
    insteadOf = https://github.com/
    insteadOf = git@github.com:
```

## 3. Rollen-API (`role.sock`, neu unter `/v1/github/`)

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/v1/github/status` | Identität, Token vorhanden, Tresor, eigene Repos mit Profil und Regeln |
| POST | `/v1/github/repo-request` | `{"repo", "purpose", "profile"}` |
| POST | `/v1/github/context` | `{"purpose", "repo"?}` |
| GET | `/v1/github/requests` | eigene Freigabe-Anfragen |
| POST | `/v1/github/requests/<id>/purpose` | Zweck nachreichen |
| GET | `/v1/github/requests/<id>?wait=<s>` | Zustand, wartet höchstens 30 Minuten |

## 4. `pocket-github`

```text
pocket-github status
pocket-github repos
pocket-github repo anfragen <owner>/<repo> --zweck "…" [--nur-lesen]
pocket-github zweck "…" [--repo <owner>/<repo>]
pocket-github anfragen
pocket-github warte <N> [--max 30m]
pocket-github zweck --anfrage <N> "…"
pocket-github probe            (isolierte Konfiguration, siehe research.md 8)
pocket-github inventur         (nur Fundorte, nie Werte)
```

Exit-Codes wie `pocket-secret`: 0, 1, 2, 69 (Broker nicht erreichbar), 75 (versiegelt), 77 (nicht erlaubt, abgelehnt).

`pocket-github-mode broker|direkt|status|bestaetige-rotation` (root).

## 5. Regeltabelle (Auszug; vollständig im Code mit Tests)

| Operation | Erkennung | Klasse |
| --- | --- | --- |
| git lesen | `upload-pack`, `info/refs` | lesen |
| Branch neu | `receive-pack`, alt = 0, `refs/heads/*` ≠ Default, keine Workflow-Pfade | arbeiten |
| Branch Fast-Forward | wie oben, alt Vorfahr von neu | arbeiten |
| Default-Branch | Ref = Default | nach `default_rule` |
| Force | alt nicht Vorfahr von neu | freigabe |
| Ref löschen | neu = 0 | freigabe |
| Tag | `refs/tags/*` | freigabe |
| Workflow-Pfade | Diff berührt `.github/workflows/`, `.github/actions/` | nach `workflow_rule` |
| REST lesen | `GET`/`HEAD` | lesen |
| PR anlegen, bearbeiten, schließen | `POST/PATCH /repos/{r}/pulls[/{n}]` (ohne `base`-Wechsel auf Default) | arbeiten |
| Kommentare, Reviews mit `COMMENT` | `POST …/issues/{n}/comments`, `…/pulls/{n}/comments`, `…/pulls/{n}/reviews` | arbeiten |
| Issues | `POST/PATCH /repos/{r}/issues[/{n}]`, Labels | arbeiten |
| Lauf neu starten, abbrechen | `POST …/actions/runs/{id}/rerun*`, `…/cancel` | arbeiten (Entscheidung 4) |
| Merge | `PUT …/pulls/{n}/merge`, GraphQL `mergePullRequest`, `enablePullRequestAutoMerge` | freigabe |
| Deploy-Freigabe | `POST …/actions/runs/{id}/pending_deployments`, GraphQL `approveDeployments` | freigabe |
| Workflow starten | `POST …/actions/workflows/{id}/dispatches` | freigabe |
| Releases | `POST/PATCH/DELETE …/releases*`, Uploads | freigabe |
| Secrets, Variablen | `…/actions/secrets*`, `…/actions/variables*`, `…/environments/*/secrets*` | freigabe |
| Environments | `PUT/DELETE …/environments/*` | freigabe |
| Einstellungen, Admin | `PATCH/DELETE /repos/{r}`, `…/collaborators*`, `…/hooks*`, `…/keys*`, `…/branches/*/protection*`, `…/rulesets*`, `…/transfer`, `POST /user/repos` | freigabe |
| Unbekannt schreibend | alle übrigen `POST/PUT/PATCH/DELETE`, GraphQL-Mutationen außerhalb der Positivliste | freigabe |

Profil `nur-lesen`: alles außer `lesen` → abgelehnt (keine Anfrage).
