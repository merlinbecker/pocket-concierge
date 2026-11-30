"""Seite ``/broker/`` hinter der Frontdoor (Tailnet; öffentlich nur für den Eigentümer, Spec 018).

Zugang (Korrektur des Nutzers vom 2026-11-30):
1. Frontdoor: nginx fragt vor jeder Anfrage ``/auth/check`` bei pocket-server (auth_request); im Tailnet reicht
   die Tailscale-Identität aus der Allowlist, ohne Web-Sitzung. Für verändernde Anfragen prüft pocket-server dort
   die Herkunft (CSRF wie Spec 008).
2. Zone ``tailnet`` (Kopfzeile ``X-PDC-Zone`` der Frontdoor; der öffentliche Eingang kennt ``/broker/`` nicht)
   und Tailscale-Login aus ``PKB_ALLOWED_LOGINS``. Das reicht für alles, auch Ändern (Eintragen, Freigeben,
   Verlängern, Entsperren, privilegierte Aktionen): Der Tailscale-Login läuft selbst über GitHub. Im Protokoll
   steht als Akteur ``tailnet:<login>``. Kein Step-up, keine Passkeys.
3. Eigene Broker-Sitzung (Cookie ``__Host-pkb``) für das CSRF-Token und den Step-up.

Öffentlich (Spec 018, ``X-PDC-Zone: public``): Die Frontdoor lässt nur GitHub-Sitzungen des Eigentümers durch
(``X-PDC-Site-Zone owner-only`` an ``/auth/check``). Das reicht zum Ansehen. Jede Änderung braucht zusätzlich
einen Step-up, den der Broker selbst prüft (``stepup.py``: eigener OAuth-Ablauf mit PKCE, Konto-ID des
Eigentümers, 2FA, 5 Minuten); Akteur im Protokoll ``github:<login>``. pocket-server wird dafür nicht vertraut.

Grenze: Ein lokaler Prozess kann die Kopfzeilen 1 und 2 über die Frontdoor (127.0.0.1) fälschen und hat dann
dieselben Rechte. Ohne H1 ändert das nichts (Rollen haben sudo). Für H1 ist deshalb eine nicht fälschbare
Zonenbindung Vorbedingung (``tailscale serve`` auf einen Unix-Socket der Frontdoor, ``hardening.sh``). Mit H1
nimmt der Web-Socket nur Verbindungen aus der cgroup der Frontdoor an (``serve.py``), privilegierte Aktionen
bleiben an Anfrage, Hash, Art und Dauer gebunden.
"""
import hashlib
import hmac
import logging
import secrets
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from .core import Broker, BrokerError
from .stepup import FLOW_TTL, StepUpError

log = logging.getLogger("pkb.web")

PREFIX = "/broker"
COOKIE = "__Host-pkb"
FLOW_COOKIE = "__Host-pkb-flow"   # Step-up-Ablauf (SameSite=Lax, kommt beim Rücksprung von GitHub mit)
STEPUP_START = PREFIX + "/api/stepup/github"
STEPUP_CALLBACK = PREFIX + "/api/stepup/callback"
# Öffentlich ohne Step-up erlaubte POSTs: Step-up starten, Login auflösen (ändert nichts)
PUBLIC_FREE = {STEPUP_START, PREFIX + "/api/web-accounts/resolve"}
STEPUP_MESSAGE = "Für diese Änderung bitte mit GitHub bestätigen (gilt danach 5 Minuten)."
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
        s = {"created": now, "csrf": secrets.token_urlsafe(24), "stepup_until": 0.0, "stepup_actor": ""}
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

    def stepup_left(sess: dict) -> int:
        return max(0, int(sess.get("stepup_until", 0) - now()))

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
        elif zone == "public":
            # Die Frontdoor hat die GitHub-Sitzung des Eigentümers geprüft (owner-only); Ändern prüft der Step-up.
            # Den Rückruf von GitHub prüft der Handler selbst (ohne Broker-Sitzung: Strict-Cookie fehlt dort).
            if path == STEPUP_CALLBACK:
                request.state.zone = zone
                response = await call_next(request)
                for k, v in HEADERS.items():
                    response.headers.setdefault(k, v)
                return response
        else:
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
        request.state.session_key = Sessions._key(secret)
        request.state.zone = zone
        if zone == "tailnet":
            request.state.actor = f"tailnet:{login}"   # Akteur im Protokoll
        else:
            left = stepup_left(sess)
            request.state.actor = sess["stepup_actor"] if left else "github:?"
            if request.method not in ("GET", "HEAD") and path not in PUBLIC_FREE and not left:
                # Maschinenlesbar (Nachtrag 2026-11-30): die Seite bietet damit gleich den Bestätigungsweg an
                ready, why = broker.stepup.ready()
                return JSONResponse({"error": "stepup", "message": STEPUP_MESSAGE,
                                     "stepup": {"required": True, "ready": ready, "problem": why,
                                                "start": STEPUP_START, "seconds": cfg.stepup_seconds}},
                                    status_code=403, headers=HEADERS)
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
        files = {"app.js": "text/javascript; charset=utf-8", "draft.js": "text/javascript; charset=utf-8",
                 "github.js": "text/javascript; charset=utf-8",
                 "style.css": "text/css; charset=utf-8"}
        if name not in files:
            return error("not_found", "unbekannt", 404)
        return FileResponse(STATIC / name, media_type=files[name])

    # ---------- Zustand ----------

    @app.get(PREFIX + "/api/state")
    def state(request: Request):
        st = broker.status()
        sess = request.state.session
        public = request.state.zone == "public"
        ready, why = broker.stepup.ready() if public else (False, "")
        return ok(
            csrf=sess["csrf"], actor=who(request), status=st, zone=request.state.zone,
            stepup=stepup_left(sess) if public else 0, stepup_ready=ready, stepup_problem=why,
            secrets=broker.secrets(), requests=broker.requests(), grants=broker.grants(),
            priv={"enabled": broker.priv.enabled,
                  "requests": broker.priv.requests() if broker.priv.enabled else [],
                  "grants": broker.priv.grants() if broker.priv.enabled else []},
            roles=cfg.roles, services=cfg.deliver_targets, now=int(now()),
            web_accounts={"accounts": broker.web_accounts.accounts(), "sites": broker.web_accounts.known_sites(),
                          "legacy": broker.web_accounts.legacy_present()},
            github={"status": broker.github.status(), "repos": broker.github.entries(),
                    "requests": broker.github.requests(limit=50), "rules": broker.github.rule_table()})

    @app.get(PREFIX + "/api/audit")
    def audit(actor: str = "", secret: str = "", event: str = "", limit: int = 200):
        ok_, msg = broker.store.verify_audit()
        return ok(entries=broker.store.audit_entries(limit, actor, secret, event), chain_ok=ok_, chain=msg)

    # ---------- Step-up über GitHub (Spec 018, nur öffentlich) ----------

    def page(title: str, text: str, status: int = 200, target: str = PREFIX + "/") -> HTMLResponse:
        import html
        t = html.escape(target, quote=True)
        refresh = f'  <meta http-equiv="refresh" content="0;url={t}">\n' if status == 200 else ""
        body = ('<!doctype html>\n<html lang="de">\n<head>\n  <meta charset="utf-8">\n' + refresh +
                f'  <title>{html.escape(title)}</title>\n</head>\n<body>\n  <p>{html.escape(text)}</p>\n'
                f'  <p><a href="{t}">Zurück zum Rechte-Broker</a></p>\n</body>\n</html>\n')
        resp = HTMLResponse(body, status_code=status, headers=HEADERS)
        resp.delete_cookie(FLOW_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return resp

    @app.post(STEPUP_START)
    def stepup_start(request: Request):
        if request.state.zone != "public":
            return error("not_found", "unbekannt", 404)   # im Tailnet gibt es keinen Step-up
        try:
            flow, url = broker.stepup.start(request.state.session_key)
        except StepUpError as e:
            return error("stepup_unavailable", e.message, 409)
        resp = ok(url=url)
        resp.set_cookie(FLOW_COOKIE, flow, max_age=FLOW_TTL, path="/", secure=True, httponly=True, samesite="lax")
        return resp

    @app.get(STEPUP_CALLBACK)
    def stepup_callback(request: Request, code: str = "", state: str = ""):
        if request.state.zone != "public":
            return error("not_found", "unbekannt", 404)
        gh_error = request.query_params.get("error", "")
        try:
            flow = broker.stepup.take_flow(request.cookies.get(FLOW_COOKIE), state)
        except StepUpError as e:
            broker.store.audit("github:?", "step-up", result="abgelehnt", detail=e.message)
            return page("Nicht bestätigt", f"Bestätigung über GitHub abgelehnt: {e.message}", 403)
        sess = sessions.items.get(flow["session"])
        if not sess or sess["created"] + SESSION_TTL <= now():
            broker.store.audit("github:?", "step-up", result="abgelehnt", detail="Broker-Sitzung abgelaufen")
            return page("Nicht bestätigt", "Sitzung abgelaufen, bitte die Seite neu laden und noch einmal.", 403)
        if gh_error:
            broker.store.audit("github:?", "step-up", result="abgebrochen", detail=f"GitHub: {gh_error[:40]}")
            return page("Nicht bestätigt", "Bei GitHub abgebrochen.", 403)
        try:
            user = broker.stepup.verify(code, flow["verifier"])
        except StepUpError as e:
            broker.store.audit(e.actor, "step-up", result="abgelehnt" if e.reason in ("account", "2fa") else "fehler",
                               detail=e.message)
            log.warning("Step-up abgelehnt: %s", e.reason)
            return page("Nicht bestätigt", f"Bestätigung über GitHub abgelehnt: {e.message}", 403)
        actor = f"github:{user['login']}"
        sess["stepup_until"], sess["stepup_actor"] = now() + cfg.stepup_seconds, actor
        broker.store.audit(actor, "step-up", result="ok", detail=f"GitHub, Konto {user['id']}, 2FA, 5 Minuten")
        # Gleich-sitzige Weiterleitung per Seite, damit das Strict-Cookie der Broker-Sitzung wieder mitkommt
        return page("Bestätigt", "Über GitHub bestätigt (5 Minuten).", 200, PREFIX + "/?bestaetigt=1")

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

    @app.post(PREFIX + "/api/secrets/{name}/delete")
    def delete_secret(name: str, request: Request):
        broker.delete_secret(who(request), name)
        return ok()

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
        mode = "deliver" if s and s["kind"] == "service" else "use"
        return ok(grant=broker.grant(who(request), str(data.get("identity") or ""), str(data.get("secret") or ""),
                                     data.get("duration"), mode=mode))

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
        return ok(repos=broker.github.suggestions())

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

    @app.post(PREFIX + "/api/lock")
    def lock(request: Request):
        broker.set_lock(who(request), True)
        return ok()

    @app.post(PREFIX + "/api/unlock")
    def unlock(request: Request):
        broker.set_lock(who(request), False)
        return ok()

    return app

