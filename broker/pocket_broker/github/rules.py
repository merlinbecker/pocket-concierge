"""Regeltabelle: jeder Aufruf wird zu einer kanonischen Aktion (contracts/github-broker.md, Abschnitt 5).

Eine Aktion hat Repo, Operation, Klasse und Bindungswerte. Die Klasse kommt aus der Tabelle im Code; der Nutzer
kann sie je Operation im Broker überschreiben (``arbeiten`` oder ``freigabe``, FR-018). Force-Push und Löschen
bleiben immer ``freigabe`` (Entscheidung des Nutzers). Unbekannte schreibende Aufrufe sind ``freigabe`` (A3),
unbekannte lesende ``lesen``.

Die Bindung einer Freigabe ist der SHA-256 der kanonischen JSON-Form aus Identität, Repo, Operation und
Bindungswerten (wie ``pocket-privd``, Spec 016). Ändert sich etwas davon, passt die Freigabe nicht mehr.
"""
import hashlib
import json
import re
import urllib.parse
from dataclasses import dataclass, field

LESEN, ARBEITEN, FREIGABE = "lesen", "arbeiten", "freigabe"
ORDER = {LESEN: 0, ARBEITEN: 1, FREIGABE: 2}
ZERO = "0" * 40
REPO_NAME = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
WORKFLOW_PATHS = (".github/workflows/", ".github/actions/")

# Operation → (Klasse, Beschreibung). Die Beschreibung steht auf der Seite.
OPS: dict[str, tuple[str, str]] = {
    "rest.read": (LESEN, "REST lesen"),
    "graphql.read": (LESEN, "GraphQL lesen"),
    "git.read": (LESEN, "git fetch/clone"),
    "content.read": (LESEN, "Inhalte von Weiterleitungen (Logs, Artefakte)"),
    "ref.create": (ARBEITEN, "neuer Branch (nicht Default)"),
    "ref.push": (ARBEITEN, "Fast-Forward auf Feature-Branch"),
    "ref.push.default": (FREIGABE, "Push auf den Default-Branch (Regel je Repo)"),
    "ref.force": (FREIGABE, "Force-Push"),
    "ref.delete": (FREIGABE, "Ref löschen"),
    "ref.check_failed": (FREIGABE, "Push-Prüfung nicht möglich"),
    "tag.push": (FREIGABE, "Tag anlegen oder ändern"),
    "ref.other": (FREIGABE, "andere Refs (nicht refs/heads, refs/tags)"),
    "workflow.paths": (FREIGABE, "Änderung an .github/workflows oder .github/actions (Regel je Repo)"),
    "pr.create": (ARBEITEN, "PR anlegen"),
    "pr.edit": (ARBEITEN, "PR bearbeiten, schließen, Entwurf/fertig"),
    "pr.edit.base": (FREIGABE, "Ziel-Branch eines PR ändern"),
    "pr.comment": (ARBEITEN, "Kommentare und Review-Kommentare"),
    "pr.review": (FREIGABE, "Review mit Zustimmung oder Änderungswunsch"),
    "pr.reviewers": (ARBEITEN, "Reviewer anfragen"),
    "pr.update_branch": (ARBEITEN, "PR-Branch aktualisieren"),
    "pr.merge": (FREIGABE, "PR mergen"),
    "pr.automerge": (FREIGABE, "Auto-Merge einschalten"),
    "issue.write": (ARBEITEN, "Issues, Labels, Zuweisungen, Reaktionen"),
    "workflow.rerun": (ARBEITEN, "Workflow-Lauf neu starten"),
    "workflow.cancel": (ARBEITEN, "Workflow-Lauf abbrechen"),
    "workflow.dispatch": (FREIGABE, "Workflow manuell starten"),
    "env.approve": (FREIGABE, "Deploy freigeben"),
    "release.write": (FREIGABE, "Releases"),
    "secret.write": (FREIGABE, "Secrets und Variablen"),
    "env.write": (FREIGABE, "Environments"),
    "repo.settings": (FREIGABE, "Repo-Einstellungen"),
    "repo.admin": (FREIGABE, "Admin (Collaborators, Hooks, Schlüssel, Schutzregeln)"),
    "repo.create": (FREIGABE, "Repo anlegen"),
    "contents.write": (FREIGABE, "Dateien über die API ändern"),
    "ref.api": (FREIGABE, "Refs über die API ändern"),
    "unknown.write": (FREIGABE, "unbekannter schreibender Aufruf"),
}
# Immer Freigabe, auch mit Überschreibung (Entscheidung des Nutzers vom 2026-11-30)
FIXED = {"ref.force", "ref.delete", "ref.check_failed", "unknown.write"}


@dataclass
class Action:
    op: str
    repo: str | None = None
    target: str = ""
    binding: dict = field(default_factory=dict)
    klass: str = ""
    repos: list[str] = field(default_factory=list)   # GraphQL: weitere Repos, alle müssen erlaubt sein
    display: dict = field(default_factory=dict)
    preset: bool = False    # Klasse vom Aufrufer berechnet (Push, GraphQL mit mehreren Feldern)

    def __post_init__(self):
        if not self.klass:
            self.klass = OPS.get(self.op, (FREIGABE, ""))[0]
        if self.repo:
            self.repo = self.repo.lower()
        self.repos = sorted({r.lower() for r in self.repos if r} | ({self.repo} if self.repo else set()))

    def canonical(self, identity: str) -> str:
        return json.dumps({"identity": identity, "repo": self.repo, "repos": self.repos, "op": self.op,
                           "binding": self.binding}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

    def hash(self, identity: str) -> str:
        return hashlib.sha256(self.canonical(identity).encode()).hexdigest()


def max_klass(*klasses: str) -> str:
    return max(klasses, key=lambda k: ORDER.get(k, 2))


def effective(op: str, overrides: dict[str, str]) -> str:
    base = OPS.get(op, (FREIGABE, ""))[0]
    if op in FIXED or base == LESEN:
        return base
    o = overrides.get(op)
    return o if o in (ARBEITEN, FREIGABE) else base


def body_hash(body: bytes) -> str:
    """SHA-256 des Bodys; JSON kanonisch sortiert und ohne ``clientMutationId``."""
    try:
        data = json.loads(body or b"null")
    except ValueError:
        return hashlib.sha256(body or b"").hexdigest()

    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if k != "clientMutationId"}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return x
    text = json.dumps(clean(data), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def normalize_path(raw: str) -> tuple[str, str] | None:
    """(Pfad, Query) oder None bei ungültigen Pfaden (``..``, Steuerzeichen, Backslash)."""
    u = urllib.parse.urlsplit(raw or "")
    if u.scheme or u.netloc:
        return None
    path = u.path or "/"
    decoded = urllib.parse.unquote(path)
    if not decoded.startswith("/") or "\\" in decoded or any(not ch.isprintable() for ch in decoded):
        return None
    if any(seg in ("..", ".") for seg in decoded.split("/")) or "//" in decoded:
        return None
    return decoded, u.query


# (Methoden, Muster für den Rest nach /repos/{o}/{r}, Operation); erste passende Zeile gilt.
REPO_RULES: list[tuple[set[str], re.Pattern, str]] = [(set(m.split()), re.compile(p), op) for m, p, op in [
    ("POST", r"/pulls", "pr.create"),
    ("PATCH", r"/pulls/\d+", "pr.edit"),
    ("POST", r"/pulls/\d+/comments(/\d+/replies)?", "pr.comment"),
    ("PATCH DELETE", r"/pulls/comments/\d+", "pr.comment"),
    ("POST DELETE", r"/(pulls|issues)/comments/\d+/reactions(/\d+)?", "issue.write"),
    ("POST", r"/pulls/\d+/reviews", "pr.review"),          # COMMENT → pr.comment (rest_action)
    ("POST", r"/pulls/\d+/reviews/\d+/events", "pr.review"),
    ("PUT", r"/pulls/\d+/reviews/\d+", "pr.comment"),
    ("POST DELETE", r"/pulls/\d+/requested_reviewers", "pr.reviewers"),
    ("PUT", r"/pulls/\d+/update-branch", "pr.update_branch"),
    ("PUT", r"/pulls/\d+/merge", "pr.merge"),
    ("POST", r"/issues", "issue.write"),
    ("PATCH", r"/issues/\d+", "issue.write"),
    ("POST", r"/issues/\d+/comments", "issue.write"),
    ("PATCH DELETE", r"/issues/comments/\d+", "issue.write"),
    ("POST PUT DELETE", r"/issues/\d+/labels(/[^/]+)?", "issue.write"),
    ("POST DELETE", r"/issues/\d+/assignees", "issue.write"),
    ("POST DELETE", r"/issues/\d+/reactions(/\d+)?", "issue.write"),
    ("POST", r"/labels", "issue.write"),
    ("PATCH", r"/labels/[^/]+", "issue.write"),
    ("POST", r"/actions/runs/\d+/(rerun|rerun-failed-jobs)", "workflow.rerun"),
    ("POST", r"/actions/jobs/\d+/rerun", "workflow.rerun"),
    ("POST", r"/actions/runs/\d+/(cancel|force-cancel)", "workflow.cancel"),
    ("POST", r"/actions/workflows/[^/]+/dispatches", "workflow.dispatch"),
    ("POST", r"/dispatches", "workflow.dispatch"),
    ("POST", r"/actions/runs/\d+/(pending_deployments|approve)", "env.approve"),
    ("POST PATCH PUT DELETE", r"/releases(/.*)?", "release.write"),
    ("POST PATCH PUT DELETE", r"/(actions|dependabot|codespaces)/(secrets|variables)(/.*)?", "secret.write"),
    ("POST PATCH PUT DELETE", r"/environments/[^/]+/(secrets|variables)(/.*)?", "secret.write"),
    ("POST PATCH PUT DELETE", r"/environments(/.*)?", "env.write"),
    ("PATCH DELETE", r"", "repo.settings"),
    ("POST PATCH PUT DELETE", r"/(collaborators|hooks|keys|rulesets|invitations|teams|autolinks|pages|topics"
     r"|vulnerability-alerts|automated-security-fixes|private-vulnerability-reporting|properties|interaction-limits)"
     r"(/.*)?", "repo.admin"),
    ("POST PATCH PUT DELETE", r"/branches/.+/(protection|rename)(/.*)?", "repo.admin"),
    ("POST", r"/(transfer|forks|generate)", "repo.admin"),
    ("PUT DELETE", r"/contents/.+", "contents.write"),
    ("POST PATCH DELETE", r"/git/refs(/.*)?", "ref.api"),
    ("POST", r"/merges", "contents.write"),
]]

REPO_PATH = re.compile(r"/repos/([^/]+)/([^/]+)(/.*)?")


def rest_action(method: str, path: str, body: bytes = b"") -> Action:
    """Aktion für einen REST-Aufruf an api.github.com (ohne GraphQL)."""
    method = method.upper()
    norm = normalize_path(path)
    if norm is None:
        return Action("unknown.write", target=f"{method} (Pfad ungültig)", klass=FREIGABE)
    p, _query = norm
    target = f"{method} {p[:160]}"
    m = REPO_PATH.fullmatch(p)
    repo = f"{m.group(1)}/{m.group(2)}" if m and REPO_NAME.fullmatch(f"{m.group(1)}/{m.group(2)}") else None
    if method in ("GET", "HEAD"):
        return Action("rest.read", repo=repo, target=target)
    binding = {"method": method, "path": p, "body": body_hash(body)}
    if repo is None:
        op = "repo.create" if method == "POST" and re.fullmatch(r"/(user|orgs/[^/]+)/repos", p) else "unknown.write"
        if p.startswith("/repositories/"):
            op = "unknown.write"
        return Action(op, target=target, binding=binding)
    rest = m.group(3) or ""
    op = "unknown.write"
    for methods, pat, name in REPO_RULES:
        if method in methods and pat.fullmatch(rest):
            op = name
            break
    data = _json(body)
    if op == "pr.review":
        if str(data.get("event") or "").upper() in ("", "COMMENT", "PENDING"):
            op = "pr.comment"
    if op == "pr.edit" and isinstance(data, dict) and "base" in data:
        op = "pr.edit.base"
    act = Action(op, repo=repo, target=target, binding=binding)
    if op == "pr.merge":
        act.display["pr"] = int(rest.split("/")[2])
    return act


def _json(body: bytes) -> dict:
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


# ---------- Git-Push ----------

@dataclass
class RefCommand:
    old: str
    new: str
    ref: str
    op: str = ""
    klass: str = ""
    reason: str = ""


def classify_ref(cmd: RefCommand, default_branch: str | None, is_ff) -> str:
    """Operation für einen Ref-Befehl. ``is_ff(old, new)`` → True/False/None (None: Prüfung nicht möglich)."""
    ref = cmd.ref
    if ref.startswith("refs/tags/"):
        return "ref.delete" if cmd.new == ZERO else "tag.push"
    if not ref.startswith("refs/heads/") or ref == "refs/heads/":
        return "ref.other"
    if cmd.new == ZERO:
        return "ref.delete"
    default = default_branch and ref == f"refs/heads/{default_branch}"
    if cmd.old == ZERO:
        return "ref.push.default" if default else "ref.create"
    ff = is_ff(cmd.old, cmd.new)
    if ff is None:
        return "ref.check_failed"
    if not ff:
        return "ref.force"
    return "ref.push.default" if default else "ref.push"


def push_klass(op: str, overrides: dict[str, str], default_rule: str, ci_ok: bool | None) -> str:
    if op == "ref.push.default":
        if default_rule == "frei":
            return ARBEITEN
        if default_rule == "frei-nach-ci" and ci_ok:
            return ARBEITEN
        return FREIGABE
    return effective(op, overrides)
