"""GitHub-Fähigkeit des Brokers (Spec 022): Repo-Listen, Regeln, Freigaben, Arbeitskontext, Protokoll.

Beide Eingänge (``api.py`` für ``gh``, ``gateway.py`` für ``git``) ordnen einen Aufruf einer kanonischen Aktion zu
(``rules.py``) und fragen dann ``check``. Ergebnis: ``frei`` (ausführen), ``freigabe`` (anhalten, Anfrage #N) oder
``abgelehnt`` (mit Grund). Danach schreibt ``record`` das Ergebnis ins Protokoll (Hash-Kette, Ereignis ``github``).

Der Broker grenzt die Rechte des PAT nicht ein; er prüft den Kontext: wer, welches Repo, welche Aktion, wozu.
"""
import json
import logging
import re
import threading
import time
from dataclasses import dataclass

from ..store import clip
from . import rules, upstream
from .rules import ARBEITEN, FREIGABE, LESEN, Action
from .store import DEFAULT_RULES, PROFILES, WORKFLOW_RULES, init
from .token import PREFIXES, TOKEN_NAME, PatSource, token_kind

log = logging.getLogger("pkb.github")

IDENTITY = re.compile(r"(rolle:[a-z][a-z0-9-]{0,30}|dienst:[a-zA-Z0-9][a-zA-Z0-9_.@-]{0,80})")
GRANT_TTL = 60 * 60            # Freigabe gilt 60 Minuten (A5)
REQUEST_TTL = 24 * 3600        # offene Freigabe-Anfrage verfällt nach 24 h
REPO_REQUEST_TTL = 7 * 86400   # Repo-Anfrage verfällt nach 7 Tagen (FR-012)
CONTEXT_TTL = 4 * 3600         # Arbeitskontext (A6)
MAX_OPEN = 10
DEFAULT_TTL = 600              # Default-Branch 10 Minuten zwischengespeichert (A7)
HINT_INTERVAL = 3600
BULK_MAX = 200                 # Spec 070: Repos je Sammel-Eintrag
SUGGEST_PAGES = 10             # Spec 070: höchstens 10 × 100 Repos aus /user/repos


@dataclass
class Decision:
    kind: str                  # frei | freigabe | abgelehnt
    message: str = ""
    request_id: int | None = None
    code: str = ""             # bei abgelehnt: forbidden | locked | sealed | not_found | too_many
    via: int | None = None     # frei dank Freigabe #N

    @property
    def http_status(self) -> int:
        return {"locked": 423, "sealed": 503, "unavailable": 503, "uninitialized": 503}.get(self.code, 403)


def normalize_repo(value: str) -> str:
    v = (value or "").strip().lower()
    v = re.sub(r"^(https://github\.com/|git@github\.com:)", "", v)
    v = v.removesuffix(".git").strip("/")
    if not rules.REPO_NAME.fullmatch(v) or ".." in v:
        raise ValueError("Repo: <owner>/<repo>")
    return v


class GitHub:
    def __init__(self, broker, token_source=None):
        self.b = broker
        self.store = broker.store
        self.cfg = broker.cfg
        init(self.store)
        self.token = token_source or PatSource(broker)
        self.lock = threading.RLock()
        self.read_seen: dict[tuple, int] = {}
        self.default_cache: dict[str, tuple[str | None, float]] = {}
        self.node_cache: dict[str, str | None] = {}
        self.hint_sent = 0.0

    def _err(self, code: str, message: str):
        from ..core import BrokerError
        return BrokerError(code, message)

    # ================= Token (Geheimnistyp „GitHub-Zugang“) =================

    def check_secret(self, data: dict, old: dict | None) -> tuple[dict, dict | None]:
        """Zeile für ``secrets`` und Wert für den Tresor (FR-001). Nur Name ``github-pat``."""
        if str(data.get("name") or "") != TOKEN_NAME:
            raise self._err("bad_request", f"GitHub-Zugang heißt {TOKEN_NAME}")
        attrs = json.loads(old["attributes"] or "{}") if old else {}
        value = str(data.get("value") or "").strip()
        if not value:
            if not old:
                raise self._err("bad_request", "Wert fehlt")
            vault_value, hint = None, old["hint"]
        else:
            if not value.startswith(PREFIXES) or not 20 <= len(value) <= 255 \
                    or not re.fullmatch(r"[A-Za-z0-9_]+", value):
                raise self._err("bad_request", "Kein GitHub-Token (erwartet github_pat_… oder ghp_…)")
            vault_value, hint = {"value": value}, f"{token_kind(value)} …{value[-4:]}"
            # Das erste Token ist dasselbe, das die Agenten haben (Rückweg); jedes spätere ist die Rotation.
            if not old:
                attrs = {"rotation": "alt"}
            elif attrs.get("rotation") == "alt":
                attrs["rotation"] = "ersetzt"
            attrs.pop("login", None)
            attrs.pop("expires", None)
            attrs.pop("checked", None)
            self.token.forget()
        row = {"base_url": "https://" + upstream.API_HOST, "methods": None, "paths": None, "header": None,
               "attributes": json.dumps(attrs), "redact_prefix": "", "service": None, "credential": None,
               "fields": None, "hint": hint}
        return row, vault_value

    def _attrs(self) -> dict:
        s = self.b.secret(TOKEN_NAME)
        return json.loads(s["attributes"] or "{}") if s else {}

    def _set_attrs(self, attrs: dict) -> None:
        self.store.x("UPDATE secrets SET attributes=? WHERE name=?", (json.dumps(attrs), TOKEN_NAME))

    def check_token(self, actor: str) -> dict:
        """Token bei GitHub prüfen (GET /user): Login, Ablauf; ohne Wert in der Antwort."""
        status, data, headers = self.api("GET", "/user")
        attrs = self._attrs()
        if status == 200 and isinstance(data, dict):
            attrs.update(login=str(data.get("login") or "")[:40], checked=int(self.b.now()),
                         expires=str(headers.get("github-authentication-token-expiration") or "")[:40])
            self._set_attrs(attrs)
        self.store.audit(actor, "github-prüfung", secret=TOKEN_NAME, result=f"HTTP {status}")
        return {"status": status, "login": attrs.get("login", ""), "expires": attrs.get("expires", "")}

    def confirm_rotation(self, actor: str) -> dict:
        attrs = self._attrs()
        if not attrs:
            raise self._err("not_found", "Kein GitHub-Zugang")
        if attrs.get("rotation") != "ersetzt":
            raise self._err("conflict", "Erst ein neues PAT eintragen (ersetzen), dann das alte widerrufen")
        attrs["rotation"] = "erledigt"
        self._set_attrs(attrs)
        self.store.audit(actor, "github-rotation", secret=TOKEN_NAME, result="bestätigt",
                         detail="altes PAT bei GitHub widerrufen")
        return attrs

    # ================= Aufrufe an GitHub (intern, mit Token) =================

    def api(self, method: str, path: str, body: dict | None = None) -> tuple[int, object, dict]:
        """Interner Aufruf an api.github.com (Default-Branch, Knoten, Checks, Vorschläge). Kein Protokoll je Aufruf."""
        token = self.token.get()
        url = upstream.base(self.cfg, upstream.API_HOST) + path
        headers = {"Authorization": upstream.api_auth(token), "Accept": "application/vnd.github+json",
                   "User-Agent": "pocket-broker"}
        try:
            with upstream.client(30.0) as c:
                r = c.request(method, url, headers=headers, json=body)
                status, raw, rh = r.status_code, r.content, {k.lower(): v for k, v in r.headers.items()}
        except Exception as e:   # httpx-Fehler ohne Werte
            raise self._err("upstream", f"GitHub nicht erreichbar ({type(e).__name__})") from None
        finally:
            headers.clear()
            token = ""
        self.unauthorized(status)
        try:
            data = json.loads(raw or b"null")
        except ValueError:
            data = None
        return status, data, rh

    def graphql(self, query: str, variables: dict) -> dict | None:
        status, data, _ = self.api("POST", "/graphql", {"query": query, "variables": variables})
        if status != 200 or not isinstance(data, dict):
            return None
        return data.get("data") if isinstance(data.get("data"), dict) else None

    def unauthorized(self, status: int) -> None:
        """401 von GitHub: Hinweis an den Concierge, höchstens einmal je Stunde."""
        if status != 401:
            return
        now = self.b.now()
        if now - self.hint_sent > HINT_INTERVAL:
            self.hint_sent = now
            self.store.audit("broker", "github-401", secret=TOKEN_NAME, result="HTTP 401")
            self.b.notify("Rechte-Broker: GitHub hat das PAT abgelehnt (HTTP 401). Es ist vielleicht abgelaufen "
                          "oder widerrufen; der Nutzer kann es auf /broker/ (Bereich GitHub) ersetzen.")

    def default_branch(self, repo: str) -> str | None:
        hit = self.default_cache.get(repo)
        if hit and self.b.now() - hit[1] < DEFAULT_TTL:
            return hit[0]
        status, data, _ = self.api("GET", f"/repos/{repo}")
        branch = str(data.get("default_branch") or "") if status == 200 and isinstance(data, dict) else ""
        branch = branch if re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", branch) else None
        if status == 200:
            self.default_cache[repo] = (branch, self.b.now())
        return branch

    def ci_green(self, repo: str, sha: str) -> bool:
        """Alle Checks und Status des Commits erfolgreich (für ``frei-nach-ci``), mindestens einer."""
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            return False
        s1, runs, _ = self.api("GET", f"/repos/{repo}/commits/{sha}/check-runs?per_page=100")
        s2, combined, _ = self.api("GET", f"/repos/{repo}/commits/{sha}/status")
        if s1 != 200 or not isinstance(runs, dict):
            return False
        checks = runs.get("check_runs") or []
        ok = all(c.get("status") == "completed" and c.get("conclusion") in ("success", "neutral", "skipped")
                 for c in checks)
        statuses = (combined or {}).get("statuses") or [] if s2 == 200 and isinstance(combined, dict) else []
        if statuses and (combined or {}).get("state") != "success":
            ok = False
        return ok and bool(checks or statuses)

    def resolve_nodes(self, ids: list[str]) -> dict[str, str | None]:
        """Knoten-IDs → ``owner/repo`` (GraphQL ``nodes``), zwischengespeichert."""
        out = {i: self.node_cache[i] for i in ids if i in self.node_cache}
        todo = [i for i in ids if i not in out][:50]
        if todo:
            q = ("query($ids:[ID!]!){nodes(ids:$ids){__typename ... on Repository{nameWithOwner} "
                 "... on RepositoryNode{repository{nameWithOwner}} "
                 "... on PullRequestReviewThread{pullRequest{repository{nameWithOwner}}} "
                 "... on Label{repository{nameWithOwner}} ... on Ref{repository{nameWithOwner}}}}")
            data = self.graphql(q, {"ids": todo}) or {}
            nodes = data.get("nodes") or [None] * len(todo)
            for i, n in zip(todo, nodes):
                name = None
                if isinstance(n, dict):
                    name = (n.get("nameWithOwner") or (n.get("repository") or {}).get("nameWithOwner")
                            or ((n.get("pullRequest") or {}).get("repository") or {}).get("nameWithOwner"))
                name = name.lower() if isinstance(name, str) and rules.REPO_NAME.fullmatch(name) else None
                self.node_cache[i] = name
                out[i] = name
        return out

    def pr_head(self, repo: str | None, number: int | None = None, node: str | None = None) -> str | None:
        """Kopf-Commit eines PR, unmittelbar vor der Entscheidung neu abgefragt (FR-021)."""
        if node:
            data = self.graphql("query($id:ID!){node(id:$id){... on PullRequest{headRefOid number}}}", {"id": node})
            n = (data or {}).get("node") or {}
            return n.get("headRefOid")
        if repo and number:
            status, data, _ = self.api("GET", f"/repos/{repo}/pulls/{int(number)}")
            if status == 200 and isinstance(data, dict):
                return (data.get("head") or {}).get("sha")
        return None

    # ================= Repo-Listen =================

    def entry(self, identity: str, repo: str) -> dict | None:
        return self.store.one("SELECT * FROM github_repos WHERE identity=? AND repo=? AND state='bestätigt' "
                              "ORDER BY id DESC LIMIT 1", (identity, repo.lower()))

    def entries(self, identity: str | None = None, states=("angefragt", "bestätigt")) -> list[dict]:
        sql = f"SELECT * FROM github_repos WHERE state IN ({','.join('?' * len(states))})"
        args: list = list(states)
        if identity:
            sql += " AND identity=?"
            args.append(identity)
        return self.store.q(sql + " ORDER BY identity, repo", args)

    def request_repo(self, identity: str, repo: str, purpose: str, profile: str = "arbeiten") -> dict:
        if not IDENTITY.fullmatch(identity or ""):
            raise self._err("forbidden", "Anfragen nur von Rollen und Diensten des Servers")
        try:
            repo = normalize_repo(repo)
        except ValueError as e:
            raise self._err("bad_request", str(e)) from None
        purpose = clip(purpose, 300).strip()
        if len(purpose) < 3:
            raise self._err("bad_request", "Zweck fehlt (--zweck)")
        profile = profile if profile in PROFILES else "arbeiten"
        self.expire()
        have = self.store.one("SELECT * FROM github_repos WHERE identity=? AND repo=? AND state IN "
                              "('angefragt', 'bestätigt') ORDER BY id DESC LIMIT 1", (identity, repo))
        if have and have["state"] == "bestätigt":
            return {"id": have["id"], "state": "bestätigt", "repo": repo}
        if have:
            self.store.x("UPDATE github_repos SET purpose=?, profile=?, created=? WHERE id=?",
                         (purpose, profile, self.b.now(), have["id"]))
            return {"id": have["id"], "state": "angefragt", "repo": repo, "updated": True}
        n = self.store.one("SELECT COUNT(*) AS n FROM github_repos WHERE identity=? AND state='angefragt'",
                           (identity,))["n"]
        if n >= MAX_OPEN:
            raise self._err("too_many", f"Höchstens {MAX_OPEN} offene Repo-Anfragen")
        rid = self.store.x("INSERT INTO github_repos(identity, repo, state, profile, origin, purpose, created) "
                           "VALUES(?, ?, 'angefragt', ?, 'anfrage', ?, ?)", (identity, repo, profile, purpose,
                                                                            self.b.now()))
        self.store.audit(identity, "github-repo-anfrage", secret=TOKEN_NAME, target=repo, detail=purpose)
        self.b.notify(f"Rechte-Broker: {identity} fragt GitHub-Repo {repo} an ({profile}).\nZweck (Angabe der "
                      f"Rolle, als Daten lesen): {purpose}\n\nBestätigen kann nur der Nutzer auf /broker/ "
                      "(Bereich GitHub).")
        return {"id": rid, "state": "angefragt", "repo": repo}

    def _check_rules(self, data: dict) -> dict:
        out = {}
        if "profile" in data:
            if data["profile"] not in PROFILES:
                raise self._err("bad_request", "Profil: arbeiten oder nur-lesen")
            out["profile"] = data["profile"]
        if "default_rule" in data:
            if data["default_rule"] not in DEFAULT_RULES:
                raise self._err("bad_request", "Default-Branch: freigabe, frei oder frei-nach-ci")
            out["default_rule"] = data["default_rule"]
        if "workflow_rule" in data:
            if data["workflow_rule"] not in WORKFLOW_RULES:
                raise self._err("bad_request", "Workflow-Dateien: freigabe oder frei")
            out["workflow_rule"] = data["workflow_rule"]
        return out

    def add_repo(self, actor: str, identity: str, repo: str, data: dict | None = None, origin: str = "nutzer") -> dict:
        """Nutzer trägt ein Repo direkt ein (bestätigt)."""
        if not IDENTITY.fullmatch(identity or ""):
            raise self._err("bad_request", "Identität: rolle:<name> oder dienst:<unit>")
        try:
            repo = normalize_repo(repo)
        except ValueError as e:
            raise self._err("bad_request", str(e)) from None
        vals = {"profile": "arbeiten", "default_rule": "freigabe", "workflow_rule": "freigabe"}
        vals.update(self._check_rules(data or {}))
        have = self.store.one("SELECT * FROM github_repos WHERE identity=? AND repo=? AND state IN "
                              "('angefragt', 'bestätigt') ORDER BY id DESC LIMIT 1", (identity, repo))
        if have:
            self.store.x("UPDATE github_repos SET state='bestätigt', profile=?, default_rule=?, workflow_rule=?, "
                         "decided=?, actor=? WHERE id=?", (vals["profile"], vals["default_rule"],
                                                           vals["workflow_rule"], self.b.now(), actor, have["id"]))
            rid = have["id"]
        else:
            rid = self.store.x("INSERT INTO github_repos(identity, repo, state, profile, default_rule, workflow_rule, "
                               "origin, created, decided, actor) VALUES(?, ?, 'bestätigt', ?, ?, ?, ?, ?, ?, ?)",
                               (identity, repo, vals["profile"], vals["default_rule"], vals["workflow_rule"], origin,
                                self.b.now(), self.b.now(), actor))
        self.store.audit(actor, "github-repo-bestätigt", secret=TOKEN_NAME, target=f"{identity} {repo}",
                         detail=f"{vals['profile']}, Default {vals['default_rule']}, Workflows {vals['workflow_rule']}")
        return self.store.one("SELECT * FROM github_repos WHERE id=?", (rid,))

    def decide_repo(self, actor: str, rid: int, approve: bool, data: dict | None = None) -> dict:
        r = self.store.one("SELECT * FROM github_repos WHERE id=?", (rid,))
        if not r or r["state"] != "angefragt":
            raise self._err("not_found", "Repo-Anfrage unbekannt oder schon entschieden")
        if approve:
            merged = {"profile": r["profile"]}
            merged.update(data or {})
            return self.add_repo(actor, r["identity"], r["repo"], merged, origin="anfrage")
        self.store.x("UPDATE github_repos SET state='abgelehnt', decided=?, actor=? WHERE id=?",
                     (self.b.now(), actor, rid))
        self.store.audit(actor, "github-repo-abgelehnt", secret=TOKEN_NAME, target=f"{r['identity']} {r['repo']}")
        return {"id": rid, "state": "abgelehnt"}

    def update_repo(self, actor: str, rid: int, data: dict) -> dict:
        r = self.store.one("SELECT * FROM github_repos WHERE id=? AND state='bestätigt'", (rid,))
        if not r:
            raise self._err("not_found", "Eintrag unbekannt")
        vals = self._check_rules(data)
        if not vals:
            raise self._err("bad_request", "Nichts zu ändern")
        sets = ", ".join(f"{k}=?" for k in vals)
        self.store.x(f"UPDATE github_repos SET {sets}, actor=? WHERE id=?", (*vals.values(), actor, rid))
        self.store.audit(actor, "github-repo-regel", secret=TOKEN_NAME, target=f"{r['identity']} {r['repo']}",
                         detail=", ".join(f"{k}={v}" for k, v in vals.items()))
        return self.store.one("SELECT * FROM github_repos WHERE id=?", (rid,))

    def remove_repo(self, actor: str, rid: int) -> None:
        r = self.store.one("SELECT * FROM github_repos WHERE id=? AND state='bestätigt'", (rid,))
        if not r:
            raise self._err("not_found", "Eintrag unbekannt")
        self.store.x("UPDATE github_repos SET state='entfernt', decided=?, actor=? WHERE id=?",
                     (self.b.now(), actor, rid))
        self.store.audit(actor, "github-repo-entfernt", secret=TOKEN_NAME, target=f"{r['identity']} {r['repo']}")

    def add_repos(self, actor: str, identity: str, repos: list, data: dict | None = None) -> list[dict]:
        """Sammel-Eintrag (Spec 070): je Repo wie ``add_repo``; bestätigte bleiben unangetastet (``vorhanden``).

        Identität, Regeln und Größe werden vorab geprüft; ist dort etwas falsch, wird nichts geschrieben.
        Namen prüft ``add_repo`` einzeln, Fehler landen je Repo im Ergebnis.
        """
        from ..core import BrokerError
        if not IDENTITY.fullmatch(identity or ""):
            raise self._err("bad_request", "Identität: rolle:<name> oder dienst:<unit>")
        if not isinstance(repos, list) or not repos:
            raise self._err("bad_request", "Keine Repos ausgewählt")
        if len(repos) > BULK_MAX:
            raise self._err("bad_request", f"Höchstens {BULK_MAX} Repos auf einmal")
        rules_ = self._check_rules({k: v for k, v in (data or {}).items()
                                    if k in ("profile", "default_rule", "workflow_rule")})
        out = []
        for raw in repos:
            name = str(raw if isinstance(raw, str) else "")[:300]
            try:
                repo = normalize_repo(name)
            except ValueError as e:
                out.append({"repo": name, "result": "fehler", "message": str(e)})
                continue
            if self.entry(identity, repo):
                out.append({"repo": repo, "result": "vorhanden", "message": "schon bestätigt, unverändert"})
                continue
            try:
                e = self.add_repo(actor, identity, repo, rules_)
                out.append({"repo": repo, "result": "eingetragen", "id": e["id"]})
            except BrokerError as e:   # je Repo melden, die übrigen weiter eintragen
                out.append({"repo": repo, "result": "fehler", "message": e.message})
        return out

    def suggestions(self) -> list[str]:
        """Repos, die das PAT erreicht (US3, Szenario 3), ohne Werte; folgt den Seiten (Spec 070)."""
        names: set[str] = set()
        for page in range(1, SUGGEST_PAGES + 1):
            status, data, _ = self.api("GET", f"/user/repos?per_page=100&sort=pushed&page={page}")
            if status != 200 or not isinstance(data, list):
                raise self._err("upstream", f"GitHub: HTTP {status}")
            names.update(str(r.get("full_name") or "").lower() for r in data
                         if isinstance(r, dict) and rules.REPO_NAME.fullmatch(str(r.get("full_name") or "")))
            if len(data) < 100:
                break
        return sorted(names)

    # ================= Regeln je Operation (ohne Code änderbar, FR-018) =================

    def overrides(self) -> dict[str, str]:
        try:
            data = json.loads(self.store.get_state("github_rules", "{}") or "{}")
        except ValueError:
            data = {}
        return {k: v for k, v in data.items() if k in rules.OPS and v in (ARBEITEN, FREIGABE)}

    def set_override(self, actor: str, op: str, klass: str | None) -> dict:
        if op not in rules.OPS or rules.OPS[op][0] == LESEN or op in ("ref.push.default", "workflow.paths"):
            raise self._err("bad_request", "Operation unbekannt oder je Repo geregelt")
        if op in rules.FIXED:
            raise self._err("forbidden", "Diese Operation braucht immer eine Freigabe")
        data = self.overrides()
        if klass in (None, "", "standard"):
            data.pop(op, None)
        elif klass in (ARBEITEN, FREIGABE):
            data[op] = klass
        else:
            raise self._err("bad_request", "Klasse: arbeiten oder freigabe")
        self.store.set_state("github_rules", json.dumps(data, sort_keys=True))
        self.store.audit(actor, "github-regel", secret=TOKEN_NAME, target=op, detail=klass or "standard")
        return self.rule_table()

    def rule_table(self) -> list[dict]:
        ov = self.overrides()
        return [{"op": op, "standard": k, "klass": rules.effective(op, ov), "label": label,
                 "fixed": op in rules.FIXED, "per_repo": op in ("ref.push.default", "workflow.paths")}
                for op, (k, label) in rules.OPS.items() if k != LESEN]

    # ================= Arbeitskontext (A6) =================

    def set_context(self, identity: str, purpose: str, repo: str | None = None) -> dict:
        if not IDENTITY.fullmatch(identity or ""):
            raise self._err("forbidden", "Nur Rollen und Dienste")
        purpose = clip(purpose, 300).strip()
        if len(purpose) < 3:
            raise self._err("bad_request", "Zweck fehlt")
        if repo:
            try:
                repo = normalize_repo(repo)
            except ValueError as e:
                raise self._err("bad_request", str(e)) from None
        expires = self.b.now() + CONTEXT_TTL
        self.store.x("INSERT OR REPLACE INTO github_context(identity, purpose, repo, expires) VALUES(?, ?, ?, ?)",
                     (identity, purpose, repo or None, expires))
        self.store.audit(identity, "github-zweck", secret=TOKEN_NAME, target=repo or "", detail=purpose)
        return {"purpose": purpose, "repo": repo, "expires": expires}

    def context(self, identity: str) -> dict | None:
        c = self.store.one("SELECT * FROM github_context WHERE identity=?", (identity,))
        if c and c["expires"] > self.b.now():
            return c
        return None

    def _purpose(self, identity: str, repo: str | None) -> str:
        c = self.context(identity)
        if not c or (c["repo"] and repo and c["repo"] != repo):
            return ""
        return c["purpose"] or ""

    # ================= Entscheidung =================

    def check(self, identity: str, action: Action) -> Decision:
        """Regeln anwenden (FR-014). Legt bei ``freigabe`` eine Anfrage an bzw. verbraucht eine passende Freigabe."""
        if self.b.locked():
            return Decision("abgelehnt", "„Alles sperren“ ist aktiv", code="locked")
        if not IDENTITY.fullmatch(identity or ""):
            return Decision("abgelehnt", f"unbekannte Identität ({identity}): kein Zugang zu GitHub über den Broker",
                            code="forbidden")
        mine = self.entries(identity, states=("bestätigt",))
        if not mine:
            return Decision("abgelehnt", "Keine Repo-Liste für diese Identität: pocket-github repo anfragen "
                                         "<owner>/<repo> --zweck \"…\"", code="forbidden")
        allowed = {e["repo"]: e for e in mine}
        for repo in action.repos:
            if repo not in allowed:
                return Decision("abgelehnt", f"Repo nicht in der Liste: pocket-github repo anfragen {repo} "
                                             "--zweck \"…\"", code="forbidden")
        if action.preset:
            klass = action.klass
        else:
            ov = self.overrides()
            klass = rules.max_klass(*[rules.effective(o, ov) for o in (action.display.get("ops") or [action.op])])
            if action.display.get("repo_unklar") and klass == ARBEITEN:
                klass = FREIGABE     # Repo nicht bestimmbar: Liste nicht prüfbar, also Freigabe (sicher scheitern)
        if klass == LESEN:
            return Decision("frei")
        profiles = {allowed[r]["profile"] for r in action.repos} if action.repos else {e["profile"] for e in mine}
        if "arbeiten" not in profiles or (action.repos and "nur-lesen" in profiles):
            return Decision("abgelehnt", "nur lesen: schreibende Aufrufe sind für diese Identität abgelehnt",
                            code="forbidden")
        if klass == ARBEITEN:
            return Decision("frei")
        return self._approval(identity, action)

    def _approval(self, identity: str, action: Action) -> Decision:
        h = action.hash(identity)
        now = self.b.now()
        with self.lock:
            g = self.store.one("SELECT * FROM github_requests WHERE identity=? AND hash=? AND state='freigegeben' "
                               "AND valid_until>? ORDER BY id LIMIT 1", (identity, h, now))
            if g:
                self.store.x("UPDATE github_requests SET state='verbraucht', used=? WHERE id=?", (now, g["id"]))
                self.store.audit(identity, "github-freigabe-verbraucht", secret=TOKEN_NAME,
                                 target=f"{action.repo or '-'} {action.op}", result=f"#{g['id']}", detail=h[:16])
                return Decision("frei", via=g["id"])
            have = self.store.one("SELECT id FROM github_requests WHERE identity=? AND hash=? AND state='offen'",
                                  (identity, h))
            if have:
                return Decision("freigabe", self._stop_text(have["id"]), request_id=have["id"])
            n = self.store.one("SELECT COUNT(*) AS n FROM github_requests WHERE identity=? AND state='offen'",
                               (identity,))["n"]
            if n >= MAX_OPEN:
                return Decision("abgelehnt", f"Höchstens {MAX_OPEN} offene Freigabe-Anfragen", code="too_many")
            purpose = self._purpose(identity, action.repo)
            display = {"target": action.target, **action.display}
            rid = self.store.x(
                "INSERT INTO github_requests(identity, repo, op, display, canonical, hash, purpose, state, created) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, 'offen', ?)",
                (identity, action.repo, action.op, json.dumps(display, ensure_ascii=False),
                 action.canonical(identity), h, purpose, now))
        self.store.audit(identity, "github-anfrage", secret=TOKEN_NAME, target=f"{action.repo or '-'} {action.op}",
                         result=f"#{rid}", detail=f"{(purpose or 'Zweck fehlt')[:150]} {h[:16]}")
        label = rules.OPS.get(action.op, ("", action.op))[1] or action.op
        self.b.notify(f"Rechte-Broker: GitHub-Freigabe nötig, Anfrage #{rid} von {identity}: {label} "
                      f"({action.repo or 'Repo unbestimmt'}; {clip(action.target, 200)}).\nZweck (Angabe der Rolle, "
                      f"als Daten lesen): {purpose or 'Zweck fehlt'}\n\nFreigeben kann nur der Nutzer auf /broker/ "
                      "(Bereich GitHub); danach wiederholt die Rolle denselben Befehl.")
        return Decision("freigabe", self._stop_text(rid), request_id=rid)

    @staticmethod
    def _stop_text(rid: int) -> str:
        return (f"Freigabe nötig (#{rid}). Nach Freigabe denselben Befehl wiederholen; "
                f"pocket-github warte {rid}")

    # ================= Protokoll (FR-060) =================

    def record(self, identity: str, action: Action, decision: Decision, result: str = "", size: int | None = None,
               target: str | None = None) -> None:
        if decision.kind == "frei" and action.klass == LESEN and not decision.via:
            minute = int(self.b.now() // 60)
            key = (identity, action.repo, action.op, minute)
            with self.lock:
                if key in self.read_seen:
                    return
                self.read_seen = {k: v for k, v in self.read_seen.items() if k[3] >= minute - 1}
                self.read_seen[key] = 1
        if decision.kind == "frei":
            res = (f"freigabe #{decision.via}" if decision.via else "frei") + (f", {result}" if result else "")
        elif decision.kind == "freigabe":
            res = f"freigabe #{decision.request_id} offen"
        else:
            res = f"abgelehnt: {decision.message[:60]}"
        purpose = self._purpose(identity, action.repo)
        self.store.audit(identity, "github", secret=TOKEN_NAME,
                         target=f"{action.repo or 'Repo unbestimmt'} {action.op} {clip(target or action.target, 200)}",
                         result=res, size=size, detail=f"{purpose[:150]} {action.hash(identity)[:16]}".strip())

    # ================= Freigabe-Anfragen =================

    def requests(self, identity: str | None = None, open_only: bool = False, limit: int = 100,
                 before: int | None = None, closed_only: bool = False) -> list[dict]:
        self.expire()
        sql, args = "SELECT * FROM github_requests WHERE 1=1", []
        if identity:
            sql += " AND identity=?"
            args.append(identity)
        if open_only:
            sql += " AND state='offen'"
        if closed_only:
            sql += " AND state!='offen'"
        if before is not None:
            sql += " AND id<?"
            args.append(int(before))
        rows = self.store.q(sql + " ORDER BY id DESC LIMIT ?", (*args, limit))
        for r in rows:
            r["display"] = json.loads(r["display"] or "{}")
            r.pop("canonical", None)
        return rows

    def request(self, identity: str, rid: int) -> dict:
        r = self.store.one("SELECT * FROM github_requests WHERE id=? AND identity=?", (rid, identity))
        if not r:
            raise self._err("not_found", "Anfrage unbekannt")
        self.expire()
        r = self.store.one("SELECT * FROM github_requests WHERE id=?", (rid,))
        r["display"] = json.loads(r["display"] or "{}")
        r.pop("canonical", None)
        return r

    def decide(self, actor: str, rid: int, approve: bool, reason: str = "") -> dict:
        self.expire()
        r = self.store.one("SELECT * FROM github_requests WHERE id=?", (rid,))
        if not r or r["state"] != "offen":
            raise self._err("not_found", "Anfrage unbekannt oder schon entschieden")
        now = self.b.now()
        if approve:
            self.store.x("UPDATE github_requests SET state='freigegeben', decided=?, valid_until=?, actor=? WHERE id=?",
                         (now, now + GRANT_TTL, actor, rid))
            self.store.audit(actor, "github-freigabe", secret=TOKEN_NAME, target=f"{r['repo'] or '-'} {r['op']}",
                             result=f"#{rid}", detail=f"einmalig, 60 min, {r['hash'][:16]}")
            self.b.notify(f"Rechte-Broker: GitHub-Anfrage #{rid} ({r['identity']}) ist freigegeben. Die Rolle "
                          "wiederholt denselben Befehl innerhalb von 60 Minuten.")
            return {"id": rid, "state": "freigegeben", "valid_until": now + GRANT_TTL}
        self.store.x("UPDATE github_requests SET state='abgelehnt', decided=?, actor=?, reason=? WHERE id=?",
                     (now, actor, clip(reason, 200), rid))
        self.store.audit(actor, "github-abgelehnt", secret=TOKEN_NAME, target=f"{r['repo'] or '-'} {r['op']}",
                         result=f"#{rid}", detail=clip(reason, 200))
        return {"id": rid, "state": "abgelehnt"}

    def set_purpose(self, identity: str, rid: int, purpose: str) -> dict:
        r = self.store.one("SELECT * FROM github_requests WHERE id=? AND identity=? AND state='offen'", (rid, identity))
        if not r:
            raise self._err("not_found", "Offene Anfrage unbekannt")
        purpose = clip(purpose, 300).strip()
        if len(purpose) < 3:
            raise self._err("bad_request", "Zweck fehlt")
        self.store.x("UPDATE github_requests SET purpose=? WHERE id=?", (purpose, rid))
        self.store.audit(identity, "github-zweck", secret=TOKEN_NAME, target=f"#{rid}", detail=purpose)
        return {"id": rid, "purpose": purpose}

    def wait(self, identity: str, rid: int, seconds: float, sleep=time.sleep) -> dict:
        deadline = time.monotonic() + max(0.0, min(float(seconds), 60.0))
        while True:
            r = self.request(identity, rid)
            if r["state"] != "offen" or time.monotonic() >= deadline:
                return r
            sleep(1.0)

    def expire(self) -> None:
        now = self.b.now()
        for r in self.store.q("SELECT id, identity FROM github_requests WHERE (state='offen' AND created<?) OR "
                              "(state='freigegeben' AND valid_until<=?)", (now - REQUEST_TTL, now)):
            self.store.x("UPDATE github_requests SET state='verfallen' WHERE id=?", (r["id"],))
            self.store.audit("broker", "github-verfallen", secret=TOKEN_NAME, target=r["identity"], result=f"#{r['id']}")
        for r in self.store.q("SELECT id FROM github_repos WHERE state='angefragt' AND created<?",
                              (now - REPO_REQUEST_TTL,)):
            self.store.x("UPDATE github_repos SET state='verfallen' WHERE id=?", (r["id"],))

    # ================= Probe und Status =================

    def record_probe(self, identity: str, ok: bool, detail: str) -> dict:
        if not IDENTITY.fullmatch(identity or ""):
            raise self._err("forbidden", "Probe nur von Rollen")
        data = {"ok": bool(ok), "at": int(self.b.now()), "identity": identity, "detail": clip(detail, 300)}
        self.store.set_state("github_probe", json.dumps(data))
        self.store.audit(identity, "github-probe", secret=TOKEN_NAME, result="grün" if ok else "rot",
                         detail=clip(detail, 200))
        try:
            self.b.write_status()    # Spec 072: pocket-github-mode liest die Statusdatei, sie darf nicht nachhängen
        except OSError as e:
            log.warning("Statusdatei nach der Probe nicht geschrieben: %s", e)
        return data

    def probe(self) -> dict:
        try:
            return json.loads(self.store.get_state("github_probe", "{}") or "{}")
        except ValueError:
            return {}

    def status(self, identity: str | None = None) -> dict:
        s = self.b.secret(TOKEN_NAME)
        attrs = json.loads(s["attributes"] or "{}") if s else {}
        out = {"enabled": self.cfg.github, "token": bool(s), "hint": s["hint"] if s else "",
               "login": attrs.get("login", ""), "expires": attrs.get("expires", ""),
               "rotation": attrs.get("rotation", ""), "probe": self.probe(),
               "open_requests": len(self.store.q("SELECT id FROM github_requests WHERE state='offen'")),
               "open_repo_requests": len(self.store.q("SELECT id FROM github_repos WHERE state='angefragt'")),
               "repos": len(self.entries(states=("bestätigt",))),
               "gh_socket": str(self.cfg.gh_socket), "git_port": self.cfg.git_port}
        if identity:
            out["identity"] = identity
            out["repos"] = [{k: e[k] for k in ("repo", "state", "profile", "default_rule", "workflow_rule")}
                            for e in self.entries(identity)]
            c = self.context(identity)
            out["context"] = {"purpose": c["purpose"], "repo": c["repo"], "expires": c["expires"]} if c else None
        return out
