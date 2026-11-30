"""Seite ``/broker/`` hinter der Frontdoor (nur Tailnet).

Zugang (alle drei nötig):
1. Frontdoor-Sitzung: nginx fragt vor jeder Anfrage ``/auth/check`` bei pocket-server (auth_request);
   für verändernde Anfragen prüft pocket-server dort auch die Herkunft (CSRF wie Spec 008).
2. Zone ``tailnet`` (Kopfzeile ``X-PDC-Zone`` der Frontdoor; der öffentliche Eingang kennt ``/broker/`` nicht)
   und Tailscale-Login aus ``PKB_ALLOWED_LOGINS``.
3. Eigene Broker-Sitzung (Cookie ``__Host-pkb``) mit CSRF-Token; für Eintragen, Freigeben, Verlängern,
   Entsperren und Aufheben der Sperre zusätzlich Passkey-Step-up (15 Minuten).

Grenze: Ein lokaler Prozess unter der Kennung der Rollen kann Kopfzeilen 1 und 2 fälschen (über die Frontdoor),
den Passkey nicht. Darum hängt alles, was Rechte erweitert, am Passkey. Mit Härtung H1 (Spec 016) nimmt der
Web-Socket nur Verbindungen aus der cgroup der Frontdoor an (``serve.py``), die Frontdoor läuft unter eigener
Kennung, privilegierte Aktionen brauchen je Freigabe eine eigene Passkey-Bestätigung (Challenge gebunden an
Anfrage, Hash, Art und Dauer), und der erste Passkey nur mit Einmal-Code vom Terminal.
"""
import hashlib
import hmac
import logging
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from . import passkey
from .core import Broker, BrokerError

log = logging.getLogger("pkb.web")

PREFIX = "/broker"
COOKIE = "__Host-pkb"
SESSION_TTL = 12 * 3600
CHALLENGE_TTL = 300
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
        s = {"created": now, "csrf": secrets.token_urlsafe(24), "stepup_until": 0.0, "challenge": None}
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
            raise BrokerError("stepup", "Bitte zuerst mit dem Passkey bestätigen")

    def rp(request: Request) -> tuple[str, str]:
        """(rp_id, origin): beim ersten Passkey aus Host festgehalten, danach nur noch dieser."""
        host = request.headers.get("host", "").strip().lower()
        hostname = urlsplit("//" + host).hostname or ""
        pinned = broker.store.get_state("rp_id")
        if pinned:
            if hostname != pinned:
                raise BrokerError("forbidden", "Adresse passt nicht zum registrierten Passkey")
            return pinned, broker.store.get_state("origin")
        if not hostname or "." not in hostname and hostname != "localhost":
            raise BrokerError("bad_request", "Hostname der Frontdoor unbekannt")
        return hostname, "https://" + host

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
            csrf=request.state.session["csrf"], stepup=stepup_left(request), status=st,
            secrets=broker.secrets(), requests=broker.requests(), grants=broker.grants(),
            priv={"enabled": broker.priv.enabled,
                  "requests": broker.priv.requests() if broker.priv.enabled else [],
                  "grants": broker.priv.grants() if broker.priv.enabled else []},
            passkeys=[{"id": p["id"], "name": p["name"], "created": p["created"], "last_used": p["last_used"]}
                      for p in broker.passkeys()],
            roles=cfg.roles, services=cfg.deliver_targets, now=int(now()))

    @app.get(PREFIX + "/api/audit")
    def audit(actor: str = "", secret: str = "", event: str = "", limit: int = 200):
        ok_, msg = broker.store.verify_audit()
        return ok(entries=broker.store.audit_entries(limit, actor, secret, event), chain_ok=ok_, chain=msg)

    # ---------- Passkeys ----------

    @app.post(PREFIX + "/api/passkey/options")
    async def passkey_options(request: Request):
        data = await body(request)
        purpose = data.get("purpose")
        rp_id, _origin = rp(request)
        creds = [p["cred_id"] for p in broker.passkeys()]
        if purpose == "register":
            if creds:
                need_stepup(request)
            elif not broker.setup_open():
                raise BrokerError("forbidden", "Einrichtungsmodus aus (PKB_SETUP_MODE=0)")
            options, challenge = passkey.registration_options(rp_id, creds)
        elif purpose == "stepup":
            if not creds:
                raise BrokerError("bad_request", "Noch kein Passkey: zuerst anlegen")
            options, challenge = passkey.authentication_options(rp_id, creds)
        else:
            raise BrokerError("bad_request", "purpose: register oder stepup")
        request.state.session["challenge"] = (purpose, challenge, now() + CHALLENGE_TTL)
        return ok(options=options)

    def take_challenge(request: Request, purpose: str) -> bytes:
        ch = request.state.session.get("challenge")
        request.state.session["challenge"] = None
        if not ch or ch[0] != purpose or ch[2] < now():
            raise BrokerError("bad_request", "Bestätigung abgelaufen, bitte neu starten")
        return ch[1]

    @app.post(PREFIX + "/api/passkey/register")
    async def passkey_register(request: Request):
        data = await body(request)
        challenge = take_challenge(request, "register")
        rp_id, origin = rp(request)
        first = not broker.passkeys()
        if first and not broker.setup_open():
            raise BrokerError("forbidden", "Einrichtungsmodus aus")
        if first and cfg.hardening and not broker.take_setup_code(data.get("setup_code")):
            broker.store.audit("nutzer", "passkey-registrierung", result="Einrichtungscode falsch")
            raise BrokerError("setup_code", "Einrichtungscode fehlt oder falsch (sudo pocket-broker setup-code)")
        if not first:
            need_stepup(request)
        try:
            v = passkey.verify_registration(data.get("credential") or {}, challenge, rp_id, origin)
        except passkey.PasskeyError as e:
            broker.store.audit("nutzer", "passkey-registrierung", result="abgelehnt", detail=str(e))
            raise BrokerError("forbidden", str(e)) from None
        name = "".join(ch for ch in str(data.get("name") or "Passkey") if ch.isprintable())[:40] or "Passkey"
        with broker.lock:
            if first and broker.passkeys():
                raise BrokerError("conflict", "Inzwischen gibt es schon einen Passkey; mit diesem bestätigen")
            broker.store.x("INSERT INTO passkeys(cred_id, public_key, sign_count, name, created) VALUES(?,?,?,?,?)",
                           (v["cred_id"], v["public_key"], v["sign_count"], name, now()))
            if first:
                broker.store.set_state("rp_id", rp_id)
                broker.store.set_state("origin", origin)
        broker.store.audit("nutzer", "passkey-angelegt", detail=f"{name}{' (erster, Einrichtungsmodus)' if first else ''}")
        if first:
            broker.notify(f"Rechte-Broker: Der erste Passkey „{name}“ wurde angelegt (Einrichtungsmodus jetzt zu). "
                          "Falls das nicht der Nutzer war: am Terminal sudo pocket-broker passkey-reset.")
        request.state.session["stepup_until"] = now() + cfg.stepup_seconds
        return ok(first=first)

    def verify_passkey(request: Request, cred, challenge: bytes, event: str) -> dict:
        rp_id, origin = rp(request)
        cred = cred if isinstance(cred, dict) else {}
        row = broker.store.one("SELECT * FROM passkeys WHERE cred_id=?", (str(cred.get("id", "")),))
        if not row:
            broker.store.audit("nutzer", event, result="unbekannter Passkey")
            raise BrokerError("forbidden", "Passkey unbekannt")
        try:
            count = passkey.verify_authentication(cred, challenge, rp_id, origin, row["public_key"], row["sign_count"])
        except passkey.PasskeyError as e:
            broker.store.audit("nutzer", event, result="abgelehnt", detail=str(e))
            raise BrokerError("forbidden", str(e)) from None
        broker.store.x("UPDATE passkeys SET sign_count=?, last_used=? WHERE id=?", (count, now(), row["id"]))
        return row

    @app.post(PREFIX + "/api/passkey/stepup")
    async def passkey_stepup(request: Request):
        data = await body(request)
        challenge = take_challenge(request, "stepup")
        row = verify_passkey(request, data.get("credential"), challenge, "step-up")
        request.state.session["stepup_until"] = now() + cfg.stepup_seconds
        broker.store.audit("nutzer", "step-up", result="ok", detail=row["name"])
        return ok(stepup=cfg.stepup_seconds)

    @app.post(PREFIX + "/api/passkey/{pid}/delete")
    def passkey_delete(pid: int, request: Request):
        need_stepup(request)
        if len(broker.passkeys()) <= 1:
            raise BrokerError("bad_request", "Der letzte Passkey bleibt (sonst: sudo pocket-broker passkey-reset)")
        broker.store.x("DELETE FROM passkeys WHERE id=?", (pid,))
        broker.store.audit("nutzer", "passkey-entfernt", detail=str(pid))
        return ok()

    # ---------- Tresor ----------

    @app.post(PREFIX + "/api/init")
    def init(request: Request):
        if broker.passkeys():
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

    @app.post(PREFIX + "/api/priv/{rid}/options")
    async def priv_options(rid: int, request: Request):
        data = await body(request)
        key = broker.priv.binding(rid, data.get("mode"), data.get("duration"))
        rp_id, _origin = rp(request)
        creds = [p["cred_id"] for p in broker.passkeys()]
        if not creds:
            raise BrokerError("bad_request", "Noch kein Passkey")
        options, challenge = passkey.authentication_options(rp_id, creds)
        # Die Challenge gilt genau für diese Anfrage, diesen Hash, diese Art und Dauer.
        request.state.session["challenge"] = (key, challenge, now() + CHALLENGE_TTL)
        return ok(options=options)

    @app.post(PREFIX + "/api/priv/{rid}/approve")
    async def priv_approve(rid: int, request: Request):
        data = await body(request)
        key = broker.priv.binding(rid, data.get("mode"), data.get("duration"))
        challenge = take_challenge(request, key)
        verify_passkey(request, data.get("credential"), challenge, "priv-bestätigung")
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

