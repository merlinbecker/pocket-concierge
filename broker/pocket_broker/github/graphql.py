"""GraphQL (``POST /graphql``) einer kanonischen Aktion zuordnen (FR-031, research.md Abschnitt 6).

Geparst wird mit ``graphql-core`` (Referenz-Parser), damit der Broker dasselbe Dokument sieht wie GitHub.
``query`` ist ``lesen``; das Repo kommt aus ``repository(owner:, name:)``. Bei ``mutation`` zählt jedes Feld der
obersten Ebene (Aliase, Fragmente und Inline-Fragmente aufgelöst): bekannte Felder haben eine Operation aus der
Regeltabelle, alle anderen sind ``unknown.write`` (Freigabe). Das Repo kommt aus den Knoten-IDs im ``input``.
Was sich nicht parsen oder nicht eindeutig zuordnen lässt, gilt als Freigabe (sicher scheitern).
"""
import hashlib
import json

from graphql import GraphQLError, parse, print_ast
from graphql.language import (FieldNode, FragmentDefinitionNode, FragmentSpreadNode, InlineFragmentNode,
                              ListValueNode, ObjectValueNode, OperationDefinitionNode, VariableNode)
from graphql.language.ast import BooleanValueNode, EnumValueNode, FloatValueNode, IntValueNode, NullValueNode, StringValueNode

from . import rules
from .rules import FREIGABE, LESEN, Action

# Mutation → Operation (Klasse aus rules.OPS, im Broker überschreibbar)
MUTATIONS = {
    "createPullRequest": "pr.create", "updatePullRequest": "pr.edit", "closePullRequest": "pr.edit",
    "reopenPullRequest": "pr.edit", "markPullRequestReadyForReview": "pr.edit",
    "convertPullRequestToDraft": "pr.edit", "requestReviews": "pr.reviewers",
    "updatePullRequestBranch": "pr.update_branch",
    "addComment": "pr.comment", "updateIssueComment": "pr.comment", "addPullRequestReviewComment": "pr.comment",
    "addPullRequestReviewThread": "pr.comment", "addPullRequestReviewThreadReply": "pr.comment",
    "resolveReviewThread": "pr.comment", "unresolveReviewThread": "pr.comment",
    "addPullRequestReview": "pr.review", "submitPullRequestReview": "pr.review",
    "createIssue": "issue.write", "updateIssue": "issue.write", "closeIssue": "issue.write",
    "reopenIssue": "issue.write", "addLabelsToLabelable": "issue.write", "removeLabelsFromLabelable": "issue.write",
    "addAssigneesToAssignable": "issue.write", "removeAssigneesFromAssignable": "issue.write",
    "addReaction": "issue.write", "removeReaction": "issue.write",
    "mergePullRequest": "pr.merge", "enablePullRequestAutoMerge": "pr.automerge",
    "approveDeployments": "env.approve", "rejectDeployments": "env.approve",
    "createRef": "ref.api", "updateRef": "ref.api", "deleteRef": "ref.api", "updateRefs": "ref.api",
    "createCommitOnBranch": "contents.write", "mergeBranch": "contents.write",
    "updateRepository": "repo.settings", "deleteRepository": "repo.settings", "archiveRepository": "repo.settings",
    "createRepository": "repo.create", "cloneTemplateRepository": "repo.create",
    "createBranchProtectionRule": "repo.admin", "updateBranchProtectionRule": "repo.admin",
    "deleteBranchProtectionRule": "repo.admin", "createRepositoryRuleset": "repo.admin",
    "updateRepositoryRuleset": "repo.admin", "deleteRepositoryRuleset": "repo.admin",
}
ID_KEYS = {"repositoryId", "pullRequestId", "subjectId", "labelableId", "assignableId", "issueId",
           "pullRequestReviewId", "threadId", "commentId", "id", "pullRequestReviewThreadId"}
MAX_DEPTH = 40


class Unclear(Exception):
    """Dokument nicht eindeutig: Freigabe."""


def _value(node, variables: dict):
    if isinstance(node, VariableNode):
        return variables.get(node.name.value)
    if isinstance(node, (StringValueNode, EnumValueNode)):
        return node.value
    if isinstance(node, BooleanValueNode):
        return node.value
    if isinstance(node, (IntValueNode, FloatValueNode)):
        return node.value
    if isinstance(node, NullValueNode):
        return None
    if isinstance(node, ListValueNode):
        return [_value(v, variables) for v in node.values]
    if isinstance(node, ObjectValueNode):
        return {f.name.value: _value(f.value, variables) for f in node.fields}
    return None


def _top_fields(selection_set, fragments: dict, depth: int = 0) -> list[FieldNode]:
    if depth > MAX_DEPTH:
        raise Unclear("zu tief verschachtelt")
    out = []
    for sel in selection_set.selections:
        if isinstance(sel, FieldNode):
            out.append(sel)
        elif isinstance(sel, InlineFragmentNode):
            out += _top_fields(sel.selection_set, fragments, depth + 1)
        elif isinstance(sel, FragmentSpreadNode):
            frag = fragments.get(sel.name.value)
            if frag is None:
                raise Unclear("Fragment fehlt")
            out += _top_fields(frag.selection_set, fragments, depth + 1)
    return out


def _repos_in(selection_set, fragments: dict, variables: dict, depth: int = 0) -> set[str]:
    """``repository(owner:, name:)`` an beliebiger Stelle."""
    if selection_set is None or depth > MAX_DEPTH:
        return set()
    found = set()
    for sel in selection_set.selections:
        if isinstance(sel, FieldNode):
            if sel.name.value == "repository" and sel.arguments:
                args = {a.name.value: _value(a.value, variables) for a in sel.arguments}
                owner, name = args.get("owner"), args.get("name")
                if isinstance(owner, str) and isinstance(name, str) and rules.REPO_NAME.fullmatch(f"{owner}/{name}"):
                    found.add(f"{owner}/{name}".lower())
            found |= _repos_in(sel.selection_set, fragments, variables, depth + 1)
        elif isinstance(sel, InlineFragmentNode):
            found |= _repos_in(sel.selection_set, fragments, variables, depth + 1)
        elif isinstance(sel, FragmentSpreadNode) and sel.name.value in fragments:
            found |= _repos_in(fragments[sel.name.value].selection_set, fragments, variables, depth + 1)
    return found


def _ids(value, out: list[str], depth: int = 0) -> None:
    if depth > 6:
        return
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ID_KEYS and isinstance(v, str) and 0 < len(v) <= 200:
                out.append(v)
            elif isinstance(v, (dict, list)):
                _ids(v, out, depth + 1)
    elif isinstance(value, list):
        for v in value:
            _ids(v, out, depth + 1)


def _clean(x):
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items() if k != "clientMutationId"}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    return x


def action(body: bytes, resolve_nodes, pr_head) -> Action:
    """Aktion für einen GraphQL-Request. ``resolve_nodes(ids) → {id: repo|None}``, ``pr_head(node_id) → sha``."""
    target = "POST /graphql"
    try:
        req = json.loads(body or b"")
        if not isinstance(req, dict) or not isinstance(req.get("query"), str):
            raise Unclear("kein GraphQL-Objekt")
        variables = req.get("variables") or {}
        if not isinstance(variables, dict):
            raise Unclear("variables")
        doc = parse(req["query"], no_location=True)
        ops = [d for d in doc.definitions if isinstance(d, OperationDefinitionNode)]
        fragments = {d.name.value: d for d in doc.definitions if isinstance(d, FragmentDefinitionNode)}
        name = req.get("operationName")
        if name:
            ops = [o for o in ops if o.name and o.name.value == name]
        if not ops:
            raise Unclear("keine Operation")
    except (ValueError, GraphQLError, Unclear, RecursionError) as e:
        digest = hashlib.sha256(body or b"").hexdigest()
        return Action("unknown.write", target=f"{target} (unklar: {str(e)[:40]})", binding={"body": digest},
                      klass=FREIGABE, preset=True)
    kinds = {o.operation.value for o in ops}
    if kinds == {"query"}:
        repos = set()
        for o in ops:
            repos |= _repos_in(o.selection_set, fragments, variables)
        label = ops[0].name.value if ops[0].name else "query"
        return Action("graphql.read", repos=sorted(repos), repo=sorted(repos)[0] if len(repos) == 1 else None,
                      target=f"{target} query {label}"[:200], klass=LESEN, preset=True)
    if kinds - {"query", "mutation"}:
        return Action("unknown.write", target=f"{target} {'/'.join(sorted(kinds))}", klass=FREIGABE, preset=True,
                      binding={"body": hashlib.sha256(body).hexdigest()})
    # Mutation(en): jedes Feld der obersten Ebene
    fields: list[FieldNode] = []
    try:
        for o in ops:
            if o.operation.value == "mutation":
                fields += _top_fields(o.selection_set, fragments)
    except Unclear as e:
        return Action("unknown.write", target=f"{target} ({e})", klass=FREIGABE, preset=True,
                      binding={"body": hashlib.sha256(body).hexdigest()})
    fields = [f for f in fields if not f.name.value.startswith("__")]
    names, ops_found, ids = [], [], []
    display: dict = {}
    for f in fields:
        fname = f.name.value
        args = {a.name.value: _value(a.value, variables) for a in f.arguments}
        inp = args.get("input") if isinstance(args.get("input"), dict) else {}
        op = MUTATIONS.get(fname, "unknown.write")
        if fname == "addPullRequestReview" and str(inp.get("event") or "").upper() in ("", "COMMENT", "NONE"):
            op = "pr.comment"
        if fname == "submitPullRequestReview" and str(inp.get("event") or "").upper() == "COMMENT":
            op = "pr.comment"
        if fname == "updatePullRequest" and inp.get("baseRefName"):
            op = "pr.edit.base"
        if op == "pr.merge" and isinstance(inp.get("pullRequestId"), str):
            display["head"] = pr_head(inp["pullRequestId"]) or "unbekannt"
        _ids(inp or args, ids)
        names.append(fname)
        ops_found.append(op)
    if not ops_found:
        return Action("unknown.write", target=f"{target} mutation ohne Felder", klass=FREIGABE, preset=True)
    resolved = resolve_nodes(sorted(set(ids))) if ids else {}
    repos = sorted({r for r in resolved.values() if r})
    unresolved = [i for i, r in resolved.items() if not r]
    op = max(ops_found, key=lambda o: rules.ORDER[rules.OPS.get(o, (FREIGABE, ""))[0]])
    binding = {"query": print_ast(doc), "operation": name or "",
               "variables": hashlib.sha256(json.dumps(_clean(variables), sort_keys=True, ensure_ascii=False,
                                                      separators=(",", ":")).encode()).hexdigest()}
    if "head" in display:
        binding["head"] = display["head"]
    act = Action(op, repo=repos[0] if len(repos) == 1 else None, repos=repos,
                 target=f"{target} mutation {', '.join(names)}"[:200], binding=binding, display=display)
    act.display["fields"] = names
    act.display["ops"] = ops_found
    if unresolved or (ids and not repos) or (not ids):
        act.display["repo_unklar"] = True
    return act
