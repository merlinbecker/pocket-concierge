"""Seite ``/broker/`` hinter der Frontdoor (Tailnet; öffentlich nur für den Eigentümer, Spec 018).

Zugang (Korrektur des Nutzers vom 2026-11-30):
1. Frontdoor: nginx fragt vor jeder Anfrage ``/auth/check`` bei pocket-server (auth_request); im Tailnet reicht
   die Tailscale-Identität aus der Allowlist, ohne Web-Sitzung. Für verändernde Anfragen prüft pocket-server dort
   die Herkunft (CSRF wie Spec 008).
2. Zone ``tailnet`` (Kopfzeile ``X-PDC-Zone`` der Frontdoor; der öffentliche Eingang kennt ``/broker/`` nicht)
   und Tailscale-Login aus ``PKB_ALLOWED_LOGINS``. Das reicht für alles, auch Ändern (Eintragen, Freigeben,
   Verlängern, Entsperren, privilegierte Aktionen): Der Tailscale-Login läuft selbst über GitHub. Im Protokoll
   steht als Akteur ``tailnet:<login>``. Keine Passkeys.
3. Eigene Broker-Sitzung (Cookie ``__Host-pkb``) für das CSRF-Token.

Öffentlich (Spec 018, ``X-PDC-Zone: public``): Die Frontdoor lässt nur GitHub-Sitzungen des Eigentümers durch
(``X-PDC-Site-Zone owner-only`` an ``/auth/check``, Login mit 2FA bei pocket-server). Das reicht seit Spec 034
(Entscheidung des Nutzers vom 2026-12-01, ADR 70) zum Ansehen und zum Ändern; den früheren eigenen GitHub-Step-up
gibt es nicht mehr. Akteur im Protokoll ist ``github:<login>`` des Eigentümers aus der eigenen Kontenliste
(Spec 017), ohne Login dort ``github:eigentuemer``. Eine Kopfzeile mit dem Login von der Frontdoor gibt es nicht:
Nur der Eigentümer kommt durch, und die eigene Liste ist nicht fälschbar.
Mit Härtung H1 bleibt es von außen beim Ansehen: Die GitHub-Sitzung stellt pocket-server aus, dessen Kennung die
Rollen teilen; ohne Step-up wäre sie mit H1 der einzige, fälschbare Faktor (ADR 48, 70).

Grenze: Solange ``tailscale serve`` auf einen TCP-Port der Frontdoor zeigt, kann ein lokaler Prozess die
Kopfzeilen 1 und 2 dort fälschen und hat dann dieselben Rechte. Die Tailnet-Tür (Spec 065,
``POCKET_CONCIERGE_TAILNET_SOCKET=1``) lässt ``tailscale serve`` auf einen Unix-Socket der Frontdoor zeigen und
setzt ``PKB_WEB_PEER``: Der Web-Socket nimmt dann nur Verbindungen aus der cgroup der Frontdoor an (``serve.py``),
mit H1 immer. Privilegierte Aktionen bleiben an Anfrage, Hash, Art und Dauer gebunden.
"""
import hashlib
import hmac
import logging
import re
import secrets
import time
import urllib.parse
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from .core import Broker, BrokerError
from .store import AUDIT_AREAS

log = logging.getLogger("pkb.web")

PREFIX = "/broker"
COOKIE = "__Host-pkb"
OWNER_FALLBACK = "github:eigentuemer"   # Akteur von außen, wenn die Kontenliste keinen Login des Eigentümers kennt
LOGIN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38})")
# Öffentlich mit H1 erlaubte POSTs: nur das Auflösen eines Logins (ändert nichts)
PUBLIC_READ_POSTS = {PREFIX + "/api/web-accounts/resolve"}
H1_MESSAGE = "Mit Härtung H1 von außen nur ansehen; Ändern im Tailnet."
HOST = re.compile(r"[A-Za-z0-9.-]{1,253}(?::[0-9]{1,5})?")
CALLBACK = PREFIX + "/oauth/rueckruf"      # Spec 059: OAuth-Rückruf für MCP-Dienste
SESSION_TTL = 12 * 3600
MAX_SESSIONS = 200
STATIC = Path(__file__).resolve().parent / "static"
HEADERS = {
    "Cache-Control": "no-store",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
                               "base-uri 'none'; form-action 'self'",
}


class Sessions:
    def __init__(self, now=time.time):
        self.now = now
        self.items: dict[str, dict] = {}

    @staticmethod
    def _key(secret: str) -> str:
        return hashlib.sha256(secret.encode()).hexdigest()

    def get(self, secret: str | None) -> dict | None:
        if not secret:
            return None
        s = self.items.get(self._key(secret))
        if s and s["created"] + SESSION_TTL > self.now():
            return s
        return None

    def create(self) -> tuple[str, dict]:
        now = self.now()
        for k in [k for k, v in self.items.items() if v["created"] + SESSION_TTL <= now]:
            del self.items[k]
        if len(self.items) >= MAX_SESSIONS:
            oldest = min(self.items, key=lambda k: self.items[k]["created"])
            del self.items[oldest]
        secret = secrets.token_urlsafe(32)
        s = {"created": now, "csrf": secrets.token_urlsafe(24)}
        self.items[self._key(secret)] = s
        return secret, s


def create_app(broker: Broker, now=time.time) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    sessions = Sessions(now)
    cfg = broker.cfg

    def error(code: str, message: str, status: int) -> JSONResponse:
        return JSONResponse({"error": code, "message": message}, status_code=status, headers=HEADERS)

    @app.exception_handler(BrokerError)
    async def broker_error(_request, exc: BrokerError):
        return error(exc.code, exc.message, exc.status)

    def owner_actor() -> str:
        """Akteur von außen: Login des Eigentümers aus der eigenen Kontenliste (Spec 017), sonst Platzhalter."""
        for a in broker.web_accounts.accounts():
            if a["owner"]:
                login = str(a.get("login") or "").lower()
                return f"github:{login}" if LOGIN.fullmatch(login) else OWNER_FALLBACK
        return OWNER_FALLBACK

    @app.middleware("http")
    async def gate(request: Request, call_next):
        path = request.url.path
        if not (path == PREFIX or path.startswith(PREFIX + "/")):
            return error("not_found", "unbekannt", 404)
        zone = request.headers.get("x-pdc-zone", "").strip().lower()
        if zone == "tailnet":
            login = request.headers.get("tailscale-user-login", "").strip().lower()
            if not cfg.allowed_logins:
                return error("forbidden", "PKB_ALLOWED_LOGINS ist leer (setup-host.sh übernimmt PDC_ALLOWED_LOGINS)",
                             403)
            if login not in cfg.allowed_logins:
                return error("forbidden", "Tailscale-Login nicht freigegeben", 403)
        elif zone != "public":
            # public: Die Frontdoor hat die GitHub-Sitzung des Eigentümers geprüft (owner-only), Spec 018/034
            return error("not_found", "unbekannt", 404)
        secret = request.cookies.get(COOKIE)
        sess = sessions.get(secret)
        new_cookie = None
        if not sess:
            if request.method != "GET":
                return error("session", "Sitzung abgelaufen, Seite neu laden", 401)
            new_cookie, sess = sessions.create()
            secret = new_cookie
        if request.method not in ("GET", "HEAD"):
            sent = request.headers.get("x-pkb-csrf", "")
            if not sent or not hmac.compare_digest(sent, sess["csrf"]):
                return error("csrf", "CSRF-Token fehlt oder falsch, Seite neu laden", 403)
        request.state.session = sess
        request.state.zone = zone
        if zone == "public" and cfg.hardening and request.method not in ("GET", "HEAD") \
                and path not in PUBLIC_READ_POSTS:
            return error("tailnet_only", H1_MESSAGE, 403)
        # Akteur im Protokoll
        request.state.actor = f"tailnet:{login}" if zone == "tailnet" else owner_actor()
        response = await call_next(request)
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
        if new_cookie:
            response.set_cookie(COOKIE, new_cookie, max_age=SESSION_TTL, path="/", secure=True, httponly=True,
                                samesite="strict")
        return response

    # ---------- Hilfen ----------

    def who(request: Request) -> str:
        return request.state.actor

    async def body(request: Request) -> dict:
        try:
            data = await request.json()
        except ValueError:
            raise BrokerError("bad_request", "JSON erwartet") from None
        if not isinstance(data, dict):
            raise BrokerError("bad_request", "JSON-Objekt erwartet")
        return data

    def ok(**data) -> JSONResponse:
        return JSONResponse({"ok": True, **data}, headers=HEADERS)

    # ---------- Seiten ----------

    @app.get(PREFIX)
    def root_redirect():
        return RedirectResponse(PREFIX + "/", status_code=301)

    @app.get(PREFIX + "/")
    def index():
        return FileResponse(STATIC / "index.html", media_type="text/html; charset=utf-8")

    @app.get(PREFIX + "/static/{name}")
    def static(name: str):
        files = {"app.js": "text/javascript; charset=utf-8",
                 "github.js": "text/javascript; charset=utf-8",
                 "mcp.js": "text/javascript; charset=utf-8",
                 "claude.js": "text/javascript; charset=utf-8",
                 "nav.js": "text/javascript; charset=utf-8",
                 "style.css": "text/css; charset=utf-8"}
        if name not in files:
            return error("not_found", "unbekannt", 404)
        return FileResponse(STATIC / name, media_type=files[name])

    # ---------- Zustand ----------

    @app.get(PREFIX + "/api/state")
    def state(request: Request):
        st = broker.status()
        sess = request.state.session
        return ok(
            csrf=sess["csrf"], actor=who(request), status=st, zone=request.state.zone,
            read_only=request.state.zone == "public" and cfg.hardening,
            secrets=broker.secrets(), requests=broker.requests(), grants=broker.grants(),
            priv={"enabled": broker.priv.enabled,
                  "requests": broker.priv.requests() if broker.priv.enabled else [],
                  "grants": broker.priv.grants() if broker.priv.enabled else []},
            roles=cfg.roles, services=cfg.deliver_targets, now=int(now()),
            web_accounts={"accounts": broker.web_accounts.accounts(), "sites": broker.web_accounts.known_sites(),
                          "legacy": broker.web_accounts.legacy_present()},
            github={"status": broker.github.status(), "repos": broker.github.entries(),
                    "requests": broker.github.requests(limit=50), "rules": broker.github.rule_table()},
            mcp={"services": broker.mcp.services(), "templates": broker.mcp.templates()},
            claude={"status": broker.claude.status(), "full": broker.claude.full_status(),
                    "flow": broker.claude.view()})

    @app.get(PREFIX + "/api/audit")
    def audit(actor: str = "", secret: str = "", event: str = "", limit: int = 200, before: int | None = None,
              area: str = "", identity: str = ""):
        """Protokoll, neueste zuerst. Spec 071 (nur lesen): ``before`` (ID) blättert, ``area`` und ``identity``
        filtern, ``next_before`` ist der Cursor der nächsten Seite. Ohne die neuen Parameter wie bisher."""
        if area and area != "betrieb" and area not in AUDIT_AREAS:
            raise BrokerError("bad_request", "Bereich unbekannt")
        limit = max(1, min(int(limit), 1000))
        ok_, msg = broker.store.verify_audit()
        entries = broker.store.audit_entries(limit, actor, secret, event, before=before, area=area, identity=identity)
        return ok(entries=entries, chain_ok=ok_, chain=msg,
                  next_before=entries[-1]["id"] if len(entries) == limit else None)

    # ---------- GitHub-Konten der Webseite (Spec 017) ----------

    @app.post(PREFIX + "/api/web-accounts/resolve")
    async def web_account_resolve(request: Request):
        data = await body(request)
        return ok(**broker.web_accounts.resolve(data.get("query")))

    @app.post(PREFIX + "/api/web-accounts")
    async def web_account_add(request: Request):
        data = await body(request)
        return ok(account=broker.web_accounts.add(who(request), data.get("id"), data.get("login") or "",
                                                  data.get("sites", "*")))

    @app.post(PREFIX + "/api/web-accounts/{aid}/sites")
    async def web_account_sites(aid: int, request: Request):
        data = await body(request)
        return ok(account=broker.web_accounts.set_sites(who(request), aid, data.get("sites", "*")))

    @app.post(PREFIX + "/api/web-accounts/{aid}/owner")
    def web_account_owner(aid: int, request: Request):
        return ok(account=broker.web_accounts.set_owner(who(request), aid))

    @app.post(PREFIX + "/api/web-accounts/{aid}/delete")
    def web_account_delete(aid: int, request: Request):
        broker.web_accounts.remove(who(request), aid)
        return ok()

    # ---------- Tresor ----------

    @app.post(PREFIX + "/api/init")
    def init(request: Request):
        key = broker.initialize(who(request))
        # Der Schlüssel steht nur in dieser einen Antwort (no-store) und nirgends sonst.
        return JSONResponse({"ok": True, "unseal_key": key}, headers=HEADERS)

    @app.post(PREFIX + "/api/unseal")
    async def unseal(request: Request):
        data = await body(request)
        key = data.pop("key", "")
        try:
            return ok(**broker.unseal(who(request), str(key)))
        finally:
            key = ""
            data.clear()

    # ---------- Geheimnisse ----------

    @app.post(PREFIX + "/api/secrets")
    async def put_secret(request: Request):
        data = await body(request)
        try:
            return ok(secret=broker.put_secret(who(request), data))
        finally:
            data.clear()

    @app.post(PREFIX + "/api/secrets/{name}/update")
    async def update_secret(name: str, request: Request):
        """Bearbeiten ohne Wert (Spec 056): Rechte wie alle Änderungen über das Tor oben."""
        data = await body(request)
        try:
            return ok(secret=broker.update_secret(who(request), name, data))
        finally:
            data.clear()

    @app.post(PREFIX + "/api/secrets/{name}/delete")
    def delete_secret(name: str, request: Request):
        broker.delete_secret(who(request), name)
        return ok()

    # ---------- Claude-Anmeldung (Spec 061) ----------
    # Rechte wie alle Änderungen über das Tor oben. Der Wert geht nur hinein, nie hinaus.

    @app.post(PREFIX + "/api/claude/token")
    async def claude_token(request: Request):
        data = await body(request)
        try:
            return ok(claude=broker.claude.set_token(who(request), data.get("token"), data.get("expires")))
        finally:
            data.clear()

    @app.post(PREFIX + "/api/claude/expires")
    async def claude_expires(request: Request):
        data = await body(request)
        return ok(claude=broker.claude.set_expires(who(request), data.get("expires")))

    @app.post(PREFIX + "/api/claude/delete")
    def claude_delete(request: Request):
        broker.claude.delete(who(request))
        return ok(claude=broker.claude.status())

    @app.get(PREFIX + "/api/claude/anmeldung")
    def claude_flow():
        return ok(flow=broker.claude.view(), claude=broker.claude.status(), full=broker.claude.full_status())

    @app.post(PREFIX + "/api/claude/anmeldung/start")
    async def claude_flow_start(request: Request):
        # Spec 062: {"art": "login"} startet claude auth login (volle Anmeldung), sonst setup-token (Spec 061)
        data = await body(request)
        art = "login" if data.get("art") == "login" else "token"
        return ok(flow=await run_in_threadpool(broker.claude.start, who(request), 15.0, art))

    @app.post(PREFIX + "/api/claude/anmeldung/code")
    async def claude_flow_code(request: Request):
        data = await body(request)
        try:
            broker.claude.submit_code(who(request), data.get("code"))
        finally:
            data.clear()
        return ok(flow=broker.claude.wait(30.0), claude=broker.claude.status(), full=broker.claude.full_status())

    @app.post(PREFIX + "/api/claude/anmeldung/abbrechen")
    def claude_flow_cancel(request: Request):
        return ok(flow=broker.claude.cancel(who(request)))

    # ---------- Anfragen und Freigaben ----------

    @app.post(PREFIX + "/api/requests/{rid}/approve")
    async def approve(rid: int, request: Request):
        data = await body(request)
        return ok(**broker.decide(who(request), rid, True, data.get("duration")))

    @app.post(PREFIX + "/api/requests/{rid}/deny")
    async def deny(rid: int, request: Request):
        data = await body(request)
        return ok(**broker.decide(who(request), rid, False, reason=str(data.get("reason") or "")))

    @app.post(PREFIX + "/api/grants")
    async def grant(request: Request):
        data = await body(request)
        s = broker.secret(str(data.get("secret") or ""))
        mode = {"service": "deliver", "mcp": "mcp"}.get(s["kind"] if s else "", "use")
        return ok(grant=broker.grant(who(request), str(data.get("identity") or ""), str(data.get("secret") or ""),
                                     data.get("duration"), mode=mode,
                                     tools=data.get("tools") if mode == "mcp" else None))

    @app.post(PREFIX + "/api/grants/{gid}/revoke")
    def revoke(gid: int, request: Request):
        broker.revoke(who(request), gid)
        return ok()

    @app.post(PREFIX + "/api/grants/{gid}/extend")
    async def extend(gid: int, request: Request):
        data = await body(request)
        return ok(grant=broker.extend(who(request), gid, data.get("duration")))

    # ---------- Privilegierte Aktionen (Spec 016, nur mit Härtung H1) ----------

    @app.post(PREFIX + "/api/priv/{rid}/approve")
    async def priv_approve(rid: int, request: Request):
        """Freigabe im Tailnet; gebunden an Anfrage, Hash, Art und Dauer."""
        data = await body(request)
        key = broker.priv.binding(rid, data.get("mode"), data.get("duration"))
        return ok(**broker.priv.approve(who(request), rid, data.get("mode"), data.get("duration"), key))

    @app.post(PREFIX + "/api/priv/{rid}/deny")
    async def priv_deny(rid: int, request: Request):
        data = await body(request)
        return ok(**broker.priv.deny(who(request), rid, str(data.get("reason") or "")))

    @app.post(PREFIX + "/api/priv/grants/{gid}/revoke")
    def priv_revoke(gid: int, request: Request):
        broker.priv.revoke(who(request), gid)
        return ok()

    # ---------- GitHub über den Broker (Spec 022) ----------

    @app.post(PREFIX + "/api/github/token")
    async def github_token(request: Request):
        data = await body(request)
        value = str(data.pop("value", "") or "")
        try:
            exists = bool(broker.secret("github-pat"))
            secret = broker.put_secret(who(request), {"kind": "github", "name": "github-pat", "value": value,
                                                      "replace": exists})
        finally:
            value = ""
            data.clear()
        try:
            check = broker.github.check_token(who(request))
        except BrokerError as e:
            check = {"status": 0, "error": e.message}
        return ok(secret=secret, check=check)

    @app.post(PREFIX + "/api/github/token/check")
    def github_token_check(request: Request):
        return ok(check=broker.github.check_token(who(request)))

    @app.post(PREFIX + "/api/github/rotation")
    def github_rotation(request: Request):
        return ok(attributes=broker.github.confirm_rotation(who(request)))

    @app.get(PREFIX + "/api/github/suggestions")
    def github_suggestions():
        return ok(repos=broker.github.suggestions(), excluded=list(cfg.github_bulk_exclude))

    @app.post(PREFIX + "/api/github/repos/bulk")
    async def github_repo_bulk(request: Request):
        """Spec 070: Sammel-Eintrag, je Repo eingetragen | vorhanden | fehler."""
        data = await body(request)
        results = broker.github.add_repos(who(request), str(data.get("identity") or ""), data.get("repos"), data)
        return ok(results=results)

    @app.post(PREFIX + "/api/github/repos")
    async def github_repo_add(request: Request):
        data = await body(request)
        return ok(entry=broker.github.add_repo(who(request), str(data.get("identity") or ""),
                                               str(data.get("repo") or ""), data))

    @app.post(PREFIX + "/api/github/repos/{rid}/{what}")
    async def github_repo_change(rid: int, what: str, request: Request):
        data = await body(request)
        gh = broker.github
        if what == "approve":
            return ok(entry=gh.decide_repo(who(request), rid, True, data))
        if what == "deny":
            return ok(entry=gh.decide_repo(who(request), rid, False))
        if what == "update":
            return ok(entry=gh.update_repo(who(request), rid, data))
        if what == "remove":
            gh.remove_repo(who(request), rid)
            return ok()
        return error("not_found", "unbekannt", 404)

    @app.get(PREFIX + "/api/github/requests")
    def github_requests(identity: str = "", before: int | None = None, limit: int = 50):
        """Erledigte GitHub-Anfragen, neueste zuerst, seitenweise (Spec 071, nur lesen)."""
        limit = max(1, min(int(limit), 200))
        rows = broker.github.requests(identity=identity or None, limit=limit, before=before, closed_only=True)
        return ok(requests=rows, next_before=rows[-1]["id"] if len(rows) == limit else None)

    @app.post(PREFIX + "/api/github/requests/{rid}/approve")
    def github_approve(rid: int, request: Request):
        return ok(**broker.github.decide(who(request), rid, True))

    @app.post(PREFIX + "/api/github/requests/{rid}/deny")
    async def github_deny(rid: int, request: Request):
        data = await body(request)
        return ok(**broker.github.decide(who(request), rid, False, str(data.get("reason") or "")))

    @app.post(PREFIX + "/api/github/rules")
    async def github_rules(request: Request):
        data = await body(request)
        return ok(rules=broker.github.set_override(who(request), str(data.get("op") or ""), data.get("klass")))

    # ---------- MCP-Dienste (Spec 059) ----------

    def redirect_uri(request: Request, manual: bool) -> str:
        """Rückruf-Adresse: Adresse dieser Seite (PKB_PUBLIC_URL oder Host der Anfrage) + /broker/oauth/rueckruf."""
        if manual:
            return cfg.mcp_manual_redirect
        if cfg.public_url:
            return cfg.public_url + CALLBACK
        host = request.headers.get("host", "").strip().lower()
        if not HOST.fullmatch(host):
            raise BrokerError("bad_request", "Adresse der Seite unbekannt (PKB_PUBLIC_URL setzen)")
        return f"https://{host}{CALLBACK}"

    @app.post(PREFIX + "/api/mcp")
    async def mcp_create(request: Request):
        data = await body(request)
        return ok(service=broker.mcp.create(who(request), data))

    @app.post(PREFIX + "/api/mcp/{name}/connect")
    async def mcp_connect(name: str, request: Request):
        data = await body(request)
        grants = data.get("grants")
        if grants is not None and not isinstance(grants, list):
            raise BrokerError("bad_request", "grants: Liste erwartet")
        return ok(**broker.mcp.start(who(request), name, redirect_uri(request, data.get("manual") is True),
                                     grants=grants, duration=data.get("duration")))

    @app.post(PREFIX + "/api/mcp/{name}/dismiss")
    def mcp_dismiss(name: str, request: Request):
        broker.mcp.dismiss(who(request), name)
        return ok()

    @app.post(PREFIX + "/api/mcp/{name}/code")
    async def mcp_code(name: str, request: Request):
        data = await body(request)
        try:
            done = broker.mcp.finish_manual(who(request), name, str(data.get("url") or ""))
        finally:
            data.clear()
        return ok(service=broker.mcp.public(broker.mcp._row(done)))

    @app.post(PREFIX + "/api/mcp/{name}/check")
    def mcp_check(name: str, request: Request):
        return ok(service=broker.mcp.check(who(request), name))

    @app.post(PREFIX + "/api/mcp/{name}/disconnect")
    async def mcp_disconnect(name: str, request: Request):
        data = await body(request)
        return ok(**broker.mcp.disconnect(who(request), name, revoke=data.get("revoke", True) is not False))

    @app.get(CALLBACK)
    def mcp_callback(request: Request, state: str = "", code: str = "", error: str = ""):
        """Rückruf des Dienstes im Browser des Nutzers. Ein GET, der etwas ändert: geschützt durch das Tor
        (Zone, Login) und den einmaligen, zufälligen state; mit H1 von außen nur ansehen."""
        if request.state.zone == "public" and cfg.hardening:
            return error_page(H1_MESSAGE)
        try:
            broker.mcp.finish(who(request), state, code, error)
        except BrokerError as e:
            return error_page(e.message)
        return RedirectResponse(PREFIX + "/?mcp=verbunden#mcp", status_code=303, headers=HEADERS)

    def error_page(message: str) -> RedirectResponse:
        q = urllib.parse.urlencode({"mcp_fehler": message[:200]})
        return RedirectResponse(PREFIX + "/?" + q + "#mcp", status_code=303, headers=HEADERS)

    @app.post(PREFIX + "/api/lock")
    def lock(request: Request):
        broker.set_lock(who(request), True)
        return ok()

    @app.post(PREFIX + "/api/unlock")
    def unlock(request: Request):
        broker.set_lock(who(request), False)
        return ok()

    return app

