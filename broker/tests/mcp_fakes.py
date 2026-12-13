"""Attrappe eines MCP-Dienstes Dritter mit OAuth (Spec 059): Metadaten, Registrierung, Token, Widerruf, MCP.

Läuft im Prozess als ``httpx.MockTransport`` (kein Netz). Verhält sich wie der Dienst aus den Befunden vom
13.12.: geschützte Ressource unter ``/mcp``, Issuer mit Schrägstrich, nur Code-Flow mit PKCE S256, öffentliche
Clients, Bearer im Header, Streamable HTTP mit ``Mcp-Session-Id``, Werkzeuge inklusive ``login``/``logout``.
"""
import base64
import hashlib
import json
import secrets
import urllib.parse

import httpx

BASE = "https://mcp.dienst.example"
SERVER_URL = BASE + "/mcp"
TOOLS = ["list_files", "get_file", "get_note", "get_transcript", "get_current_user", "login", "logout", "delete_file"]
TRANSCRIPT = "Inhalt der Aufnahme: vertraulicher Text, der nie ins Protokoll gehört."


class FakeService:
    def __init__(self):
        self.clients: dict[str, dict] = {}
        self.codes: dict[str, dict] = {}
        self.access: set[str] = set()
        self.refresh: set[str] = set()
        self.sessions: set[str] = set()
        self.revoked: list[str] = []
        self.calls: list[dict] = []          # MCP-Nachrichten mit Kopfzeilen (ohne Token)
        self.seen_auth: list[str] = []
        self.reject_redirect = ""            # Präfix, das die Registrierung ablehnt
        self.refresh_invalid = False
        self.rotate = True
        self.sse = False
        self.big = 0
        self.n = 0
        self.token_requests: list[dict] = []
        self.registrations = 0

    # ---------- Hilfen ----------

    def _json(self, status, data, headers=None):
        return httpx.Response(status, json=data, headers=headers or {})

    def _token(self, prefix):
        self.n += 1
        return f"{prefix}_{self.n:03d}_{secrets.token_hex(12)}"

    def authorize(self, url: str) -> str:
        """Der Nutzer meldet sich an und stimmt zu: liefert die Rückruf-URL mit Code und state."""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        assert q["response_type"] == "code" and q["code_challenge_method"] == "S256"
        client = self.clients[q["client_id"]]
        assert q["redirect_uri"] in client["redirect_uris"]
        code = self._token("code")
        self.codes[code] = {"challenge": q["code_challenge"], "redirect_uri": q["redirect_uri"],
                            "client_id": q["client_id"], "resource": q.get("resource")}
        return q["redirect_uri"] + "?" + urllib.parse.urlencode({"code": code, "state": q["state"]})

    def expire_access(self):
        self.access.clear()

    # ---------- Endpunkte ----------

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host != "mcp.dienst.example":
            return httpx.Response(404)
        if request.method == "GET" and path == "/.well-known/oauth-protected-resource/mcp":
            return self._json(200, {"resource": SERVER_URL, "authorization_servers": [BASE + "/"],
                                    "bearer_methods_supported": ["header"]})
        if request.method == "GET" and path == "/.well-known/oauth-authorization-server":
            return self._json(200, {
                "issuer": BASE + "/", "authorization_endpoint": BASE + "/authorize", "token_endpoint": BASE + "/token",
                "registration_endpoint": BASE + "/register", "revocation_endpoint": BASE + "/revoke",
                "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["client_secret_basic", "client_secret_post", "none"]})
        if request.method == "POST" and path == "/register":
            body = json.loads(request.content)
            uris = body.get("redirect_uris") or []
            if self.reject_redirect and any(u.startswith(self.reject_redirect) for u in uris):
                return self._json(400, {"error": "invalid_redirect_uri"})
            self.registrations += 1
            cid = "cid." + base64.urlsafe_b64encode(json.dumps(uris).encode()).decode() + "." + secrets.token_hex(4)
            self.clients[cid] = {"redirect_uris": uris, "auth": body.get("token_endpoint_auth_method")}
            return self._json(201, {"client_id": cid, "redirect_uris": uris,
                                    "token_endpoint_auth_method": body.get("token_endpoint_auth_method")})
        if request.method == "POST" and path == "/token":
            form = dict(urllib.parse.parse_qsl(request.content.decode()))
            self.token_requests.append({k: v for k, v in form.items() if k in ("grant_type", "resource", "client_id")})
            if form.get("client_id") not in self.clients:
                return self._json(401, {"error": "invalid_client"})
            if form.get("grant_type") == "authorization_code":
                c = self.codes.pop(form.get("code", ""), None)
                verifier = form.get("code_verifier", "")
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
                if not c or c["challenge"] != challenge or c["redirect_uri"] != form.get("redirect_uri") \
                        or c["client_id"] != form.get("client_id"):
                    return self._json(400, {"error": "invalid_grant"})
                return self._issue()
            if form.get("grant_type") == "refresh_token":
                rt = form.get("refresh_token", "")
                if self.refresh_invalid or rt not in self.refresh:
                    return self._json(400, {"error": "invalid_grant", "error_description": "refresh token revoked"})
                if self.rotate:
                    self.refresh.discard(rt)
                return self._issue(keep_refresh=not self.rotate)
            return self._json(400, {"error": "unsupported_grant_type"})
        if request.method == "POST" and path == "/revoke":
            form = dict(urllib.parse.parse_qsl(request.content.decode()))
            self.revoked.append(form.get("token", ""))
            self.refresh.discard(form.get("token", ""))
            return httpx.Response(200)
        if path == "/mcp" and request.method == "POST":
            return self._mcp(request)
        return httpx.Response(404)

    def _issue(self, keep_refresh=False):
        at = self._token("pat")
        self.access.add(at)
        data = {"access_token": at, "token_type": "Bearer", "expires_in": 3600}
        if not keep_refresh:
            rt = self._token("prt")
            self.refresh.add(rt)
            data["refresh_token"] = rt
        return self._json(200, data)

    def _mcp(self, request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer ") or auth[7:] not in self.access:
            return self._json(401, {"error": "invalid_token"},
                              {"WWW-Authenticate": 'Bearer resource_metadata="' + BASE +
                                                   '/.well-known/oauth-protected-resource/mcp"'})
        self.seen_auth.append(auth[7:])
        msg = json.loads(request.content)
        self.calls.append({"method": msg.get("method"), "params": msg.get("params"),
                           "session": request.headers.get("mcp-session-id"),
                           "version": request.headers.get("mcp-protocol-version"),
                           "accept": request.headers.get("accept")})
        method = msg.get("method")
        if method == "initialize":
            sid = "sess-" + secrets.token_hex(6)
            self.sessions.add(sid)
            return self._json(200, {"jsonrpc": "2.0", "id": msg["id"], "result": {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {"listChanged": False}, "resources": {}, "prompts": {}},
                "serverInfo": {"name": "fake", "version": "1"}}}, {"Mcp-Session-Id": sid})
        if request.headers.get("mcp-session-id") not in self.sessions:
            return self._json(404, {"jsonrpc": "2.0", "id": msg.get("id"),
                                    "error": {"code": -32001, "message": "Session not found"}})
        if "id" not in msg:
            return httpx.Response(202)
        if method == "tools/list":
            result = {"tools": [{"name": t, "description": f"Werkzeug {t}", "inputSchema": {"type": "object"}}
                                for t in TOOLS]}
        elif method == "tools/call":
            name = msg["params"]["name"]
            if name == "get_current_user":
                text = json.dumps({"data": {"email": "konto@example.org", "nickname": "Test"}})
            elif name == "get_transcript":
                text = TRANSCRIPT + ("x" * self.big)
            elif name == "logout":
                self.access.clear()
                self.refresh.clear()
                text = "logged out"
            else:
                text = json.dumps({"files": [{"id": "f1", "title": "Aufnahme 1"}]})
            result = {"content": [{"type": "text", "text": text}]}
        elif method == "resources/list":
            result = {"resources": [{"uri": "x://geheim"}]}
        elif method == "ping":
            result = {}
        else:
            return self._json(200, {"jsonrpc": "2.0", "id": msg["id"],
                                    "error": {"code": -32601, "message": "Method not found"}})
        answer = {"jsonrpc": "2.0", "id": msg["id"], "result": result}
        if self.sse:
            progress = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progress": 1}}
            body = (": ping\n\n" + "event: message\ndata: " + json.dumps(progress) + "\n\n"
                    + "event: message\ndata: " + json.dumps(answer) + "\n\n")
            return httpx.Response(200, content=body.encode(), headers={"Content-Type": "text/event-stream"})
        return self._json(200, answer)
