"""Seite ``/broker/`` hinter der Frontdoor (nur Tailnet).

Zugang:
1. Frontdoor: nginx fragt vor jeder Anfrage ``/auth/check`` bei pocket-server (auth_request); im Tailnet reicht
   seit dem Nachtrag zu Spec 015 die Tailscale-Identität aus der Allowlist, ohne Web-Sitzung. Für verändernde
   Anfragen prüft pocket-server dort die Herkunft (CSRF wie Spec 008).
2. Zone ``tailnet`` (Kopfzeile ``X-PDC-Zone`` der Frontdoor; der öffentliche Eingang kennt ``/broker/`` nicht)
   und Tailscale-Login aus ``PKB_ALLOWED_LOGINS``. Damit ist Ansehen erlaubt.
3. Eigene Broker-Sitzung (Cookie ``__Host-pkb``) mit CSRF-Token; alles, was Rechte erweitert oder den Tresor
   öffnet (Einrichten, Entsperren, Eintragen, Freigeben, Verlängern, Sperre aufheben, privilegierte Aktionen),
   braucht einen Step-up: eine frische GitHub-Anmeldung des Eigentümerkontos mit 2FA, höchstens 5 Minuten alt
   (über pocket-server, ``/auth/github/start?stepup=…``). Passkeys gibt es nicht mehr (Nachtrag 2026-11-30).
   Ersteinrichtung: Solange pocket-server keine gültigen GitHub-Werte hat, reicht im Tailnet eine einfache
   Bestätigung ohne zweiten Faktor (im Protokoll vermerkt), mit Härtung H1 nur mit Einmal-Code vom Terminal.

Grenze: Ein lokaler Prozess unter der Kennung der Rollen kann Kopfzeilen 1 und 2 fälschen (über die Frontdoor),
eine GitHub-Anmeldung des Eigentümers nicht. In der Ersteinrichtung (ohne GitHub) fehlt dieser Schutz; darum
ist sie mit H1 an den Einmal-Code gebunden. Mit H1 nimmt der Web-Socket nur Verbindungen aus der cgroup der
Frontdoor an (``serve.py``), privilegierte Aktionen bleiben an Anfrage, Hash, Art und Dauer gebunden.
"""
import hashlib
import hmac
import logging
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from .core import Broker, BrokerError

log = logging.getLogger("pkb.web")

PREFIX = "/broker"
COOKIE = "__Host-pkb"
SESSION_TTL = 12 * 3600
NONCE_TTL = 600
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
        s = {"created": now, "csrf": secrets.token_urlsafe(24), "stepup_until": 0.0, "stepup_kind": "",
             "nonce": None}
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

    @app.middleware("http")
    async def gate(request: Request, call_next):
        path = request.url.path
        if not (path == PREFIX or path.startswith(PREFIX + "/")):
            return error("not_found", "unbekannt", 404)
        if request.headers.get("x-pdc-zone", "").strip().lower() != "tailnet":
            return error("not_found", "unbekannt", 404)
        login = request.headers.get("tailscale-user-login", "").strip().lower()
        if not cfg.allowed_logins:
            return error("forbidden", "PKB_ALLOWED_LOGINS ist leer (setup-host.sh übernimmt PDC_ALLOWED_LOGINS)", 403)
        if login not in cfg.allowed_logins:
            return error("forbidden", "Tailscale-Login nicht freigegeben", 403)
        sess = sessions.get(request.cookies.get(COOKIE))
        new_cookie = None
        if not sess:
            if request.method != "GET":
                return error("session", "Sitzung abgelaufen, Seite neu laden", 401)
            new_cookie, sess = sessions.create()
        if request.method not in ("GET", "HEAD"):
            sent = request.headers.get("x-pkb-csrf", "")
            if not sent or not hmac.compare_digest(sent, sess["csrf"]):
                return error("csrf", "CSRF-Token fehlt oder falsch, Seite neu laden", 403)
        request.state.session = sess
        response = await call_next(request)
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
        if new_cookie:
            response.set_cookie(COOKIE, new_cookie, max_age=SESSION_TTL, path="/", secure=True, httponly=True,
                                samesite="strict")
        return response

    # ---------- Hilfen ----------

    def stepup_left(request: Request) -> int:
        return max(0, int(request.state.session["stepup_until"] - now()))

    def need_stepup(request: Request) -> None:
        if stepup_left(request) <= 0:
            raise BrokerError("stepup", "Bitte zuerst über GitHub bestätigen (höchstens 5 Minuten alt)")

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
        files = {"app.js": "text/javascript; charset=utf-8", "style.css": "text/css; charset=utf-8"}
        if name not in files:
            return error("not_found", "unbekannt", 404)
        return FileResponse(STATIC / name, media_type=files[name])

    # ---------- Zustand ----------

    @app.get(PREFIX + "/api/state")
    def state(request: Request):
        st = broker.status()
        return ok(
            csrf=request.state.session["csrf"], stepup=stepup_left(request),
            stepup_kind=request.state.session["stepup_kind"] if stepup_left(request) else "", status=st,
            secrets=broker.secrets(), requests=broker.requests(), grants=broker.grants(),
            priv={"enabled": broker.priv.enabled,
                  "requests": broker.priv.requests() if broker.priv.enabled else [],
                  "grants": broker.priv.grants() if broker.priv.enabled else []},
            roles=cfg.roles, services=cfg.deliver_targets, now=int(now()))

    @app.get(PREFIX + "/api/audit")
    def audit(actor: str = "", secret: str = "", event: str = "", limit: int = 200):
        ok_, msg = broker.store.verify_audit()
        return ok(entries=broker.store.audit_entries(limit, actor, secret, event), chain_ok=ok_, chain=msg)

    # ---------- Step-up: frische GitHub-Anmeldung, in der Ersteinrichtung einfache Bestätigung ----------

    @app.post(PREFIX + "/api/stepup/github")
    def stepup_github(request: Request):
        """Neue Kennung für eine Bestätigung über GitHub; die Seite öffnet danach die Anmeldung bei GitHub."""
        nonce = secrets.token_urlsafe(32)
        request.state.session["nonce"] = (nonce, now() + NONCE_TTL)
        return ok(url="/auth/github/start?" + urlencode({"stepup": nonce, "next": PREFIX + "/"}))

    @app.post(PREFIX + "/api/stepup/github/check")
    def stepup_github_check(request: Request):
        sess = request.state.session
        pending = sess.get("nonce")
        if not pending or pending[1] < now():
            raise BrokerError("bad_request", "Keine Bestätigung angefordert oder abgelaufen, bitte neu starten")
        st = broker.github_stepup(pending[0])
        if st is None:
            raise BrokerError("unavailable", "pocket-server antwortet nicht")
        got = st.get("confirmed")
        if not got:
            broker.store.audit("nutzer", "step-up", result="nicht bestätigt", detail="GitHub")
            raise BrokerError("forbidden", "Keine frische Bestätigung über GitHub gefunden (Eigentümerkonto mit 2FA, "
                                           "höchstens 5 Minuten)")
        sess["nonce"] = None
        until = min(float(got["ts"]) + cfg.stepup_seconds, now() + cfg.stepup_seconds)
        if until <= now():
            raise BrokerError("forbidden", "Bestätigung älter als 5 Minuten, bitte neu")
        sess["stepup_until"], sess["stepup_kind"] = until, "github"
        broker.store.audit("nutzer", "step-up", result="ok", detail=f"GitHub, Konto {int(got['account'])}")
        return ok(stepup=int(until - now()))

    @app.post(PREFIX + "/api/stepup/simple")
    async def stepup_simple(request: Request):
        """Ersteinrichtung (Henne-Ei): Ohne gültige GitHub-Werte gibt es keinen zweiten Faktor. Dann reicht im
        Tailnet eine einfache Bestätigung, mit Härtung H1 nur mit Einmal-Code vom Terminal."""
        data = await body(request)
        if not broker.setup_open():
            raise BrokerError("forbidden", "Einfache Bestätigung nur, solange GitHub nicht eingerichtet ist")
        if cfg.hardening and not broker.take_setup_code(data.get("setup_code")):
            broker.store.audit("nutzer", "step-up", result="Einrichtungscode falsch", detail="einfach")
            raise BrokerError("setup_code", "Einrichtungscode fehlt oder falsch (sudo pocket-broker setup-code)")
        sess = request.state.session
        sess["stepup_until"], sess["stepup_kind"] = now() + cfg.stepup_seconds, "einfach"
        broker.store.audit("nutzer", "step-up", result="ok",
                           detail="einfache Bestätigung ohne zweiten Faktor (Ersteinrichtung, Tailnet)")
        return ok(stepup=cfg.stepup_seconds)

    # ---------- Tresor ----------

    @app.post(PREFIX + "/api/init")
    def init(request: Request):
        need_stepup(request)
        key = broker.initialize("nutzer")
        # Der Schlüssel steht nur in dieser einen Antwort (no-store) und nirgends sonst.
        return JSONResponse({"ok": True, "unseal_key": key}, headers=HEADERS)

    @app.post(PREFIX + "/api/unseal")
    async def unseal(request: Request):
        need_stepup(request)
        data = await body(request)
        key = data.pop("key", "")
        try:
            return ok(**broker.unseal("nutzer", str(key)))
        finally:
            key = ""
            data.clear()

    # ---------- Geheimnisse ----------

    @app.post(PREFIX + "/api/secrets")
    async def put_secret(request: Request):
        need_stepup(request)
        data = await body(request)
        try:
            return ok(secret=broker.put_secret("nutzer", data))
        finally:
            data.clear()

    @app.post(PREFIX + "/api/secrets/{name}/delete")
    def delete_secret(name: str, request: Request):
        need_stepup(request)
        broker.delete_secret("nutzer", name)
        return ok()

    # ---------- Anfragen und Freigaben ----------

    @app.post(PREFIX + "/api/requests/{rid}/approve")
    async def approve(rid: int, request: Request):
        need_stepup(request)
        data = await body(request)
        return ok(**broker.decide("nutzer", rid, True, data.get("duration")))

    @app.post(PREFIX + "/api/requests/{rid}/deny")
    async def deny(rid: int, request: Request):
        data = await body(request)
        return ok(**broker.decide("nutzer", rid, False, reason=str(data.get("reason") or "")))

    @app.post(PREFIX + "/api/grants")
    async def grant(request: Request):
        need_stepup(request)
        data = await body(request)
        s = broker.secret(str(data.get("secret") or ""))
        mode = "deliver" if s and s["kind"] == "service" else "use"
        return ok(grant=broker.grant("nutzer", str(data.get("identity") or ""), str(data.get("secret") or ""),
                                     data.get("duration"), mode=mode))

    @app.post(PREFIX + "/api/grants/{gid}/revoke")
    def revoke(gid: int):
        broker.revoke("nutzer", gid)
        return ok()

    @app.post(PREFIX + "/api/grants/{gid}/extend")
    async def extend(gid: int, request: Request):
        need_stepup(request)
        data = await body(request)
        return ok(grant=broker.extend("nutzer", gid, data.get("duration")))

    # ---------- Privilegierte Aktionen (Spec 016, nur mit Härtung H1) ----------

    @app.post(PREFIX + "/api/priv/{rid}/approve")
    async def priv_approve(rid: int, request: Request):
        """Freigabe mit frischem Step-up über GitHub; gebunden an Anfrage, Hash, Art und Dauer."""
        need_stepup(request)
        data = await body(request)
        key = broker.priv.binding(rid, data.get("mode"), data.get("duration"))
        return ok(**broker.priv.approve("nutzer", rid, data.get("mode"), data.get("duration"), key))

    @app.post(PREFIX + "/api/priv/{rid}/deny")
    async def priv_deny(rid: int, request: Request):
        data = await body(request)
        return ok(**broker.priv.deny("nutzer", rid, str(data.get("reason") or "")))

    @app.post(PREFIX + "/api/priv/grants/{gid}/revoke")
    def priv_revoke(gid: int):
        broker.priv.revoke("nutzer", gid)
        return ok()

    @app.post(PREFIX + "/api/lock")
    def lock():
        broker.set_lock("nutzer", True)
        return ok()

    @app.post(PREFIX + "/api/unlock")
    def unlock(request: Request):
        need_stepup(request)
        broker.set_lock("nutzer", False)
        return ok()

    return app

