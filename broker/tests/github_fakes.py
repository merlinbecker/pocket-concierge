"""Attrappe für api.github.com (httpx.MockTransport) und Hilfen für die GitHub-Tests (Spec 022)."""
import json

import httpx

GH_TOKEN = "github_pat_11TESTGEHEIMNIS0123456789_abcdefghijklmnopqrstuvwxyzABCDEFGH"
REPO = "owner/repo-a"
OTHER = "owner/repo-b"


class FakeGitHub:
    """Antwortet wie die GitHub-API auf die Aufrufe, die der Broker und die Tests brauchen."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.default_branch = "main"
        self.heads = {12: "a" * 40}
        self.nodes = {"R_repoa": REPO, "PR_12": REPO, "R_repob": OTHER}
        self.check_runs = []
        self.reflect_token = False
        self.status_for: dict[str, int] = {}
        self.user_repos: list[str] | None = None   # Spec 070: mit Seiten zu je per_page

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        auth = request.headers.get("authorization", "")
        if request.url.host in ("api.github.com", "uploads.github.com") and auth != f"token {GH_TOKEN}":
            return httpx.Response(401, json={"message": "Bad credentials"})
        if path in self.status_for:
            return httpx.Response(self.status_for[path], json={"message": "x"})
        if path == "/user":
            body = {"login": "nutzer"}
            if self.reflect_token:
                body["echo"] = auth   # spiegelt das Token (Bereinigung prüfen)
            return httpx.Response(200, json=body, headers={"github-authentication-token-expiration": "2027-01-01"})
        if path == "/user/repos" and self.user_repos is not None:
            per, page = int(request.url.params.get("per_page", 30)), int(request.url.params.get("page", 1))
            return httpx.Response(200, json=[{"full_name": n} for n in self.user_repos[(page - 1) * per:page * per]])
        if path == "/user/repos":
            return httpx.Response(200, json=[{"full_name": REPO}, {"full_name": OTHER}])
        if path.startswith("/repos/") and path.count("/") == 3 and request.method == "GET":
            return httpx.Response(200, json={"full_name": path[7:], "default_branch": self.default_branch})
        if "/pulls/" in path and request.method == "GET":
            n = int(path.rsplit("/", 1)[1])
            return httpx.Response(200, json={"number": n, "head": {"sha": self.heads.get(n, "b" * 40)}})
        if path.endswith("/check-runs"):
            return httpx.Response(200, json={"check_runs": self.check_runs})
        if path.endswith("/status") and "/commits/" in path:
            return httpx.Response(200, json={"state": "pending", "statuses": []})
        if path == "/graphql":
            q = json.loads(request.content)
            if "nodes(ids:" in q["query"]:
                return httpx.Response(200, json={"data": {"nodes": [
                    {"__typename": "X", "nameWithOwner": self.nodes[i]} if i in self.nodes else None
                    for i in q["variables"]["ids"]]}})
            if "PullRequestList" in q["query"]:
                return httpx.Response(200, json={"data": {"repository": {"pullRequests": {
                    "totalCount": 0, "nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": ""}}}}})
            if "headRefOid" in q["query"]:
                return httpx.Response(200, json={"data": {"node": {"headRefOid": self.heads[12], "number": 12}}})
            return httpx.Response(200, json={"data": {"ok": True, "query": q["query"][:40]}})
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            return httpx.Response(201 if request.method == "POST" else 200, json={"ok": True, "path": path})
        return httpx.Response(200, json={"path": path})


def put_token(broker, value=GH_TOKEN):
    return broker.put_secret("nutzer", {"kind": "github", "name": "github-pat", "value": value,
                                        "replace": bool(broker.secret("github-pat"))})


def add(broker, identity="rolle:bauen", repo=REPO, **rules):
    return broker.github.add_repo("tailnet:nutzer@example.org", identity, repo, rules)
