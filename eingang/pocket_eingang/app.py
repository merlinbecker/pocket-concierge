"""HTTP-Schnittstellen der Eingangs-Queue (contracts/): Rollen-Socket und Web-Socket (UI /eingang/).

Rollen-Socket: Identität in ``scope["pqe_peer"]`` (von serve.py je Verbindung aus SO_PEERCRED und cgroup),
nie aus Angaben des Aufrufers. Web-Socket: Zone und Login aus den Kopfzeilen der Frontdoor, CSRF-Cookie der Seite.
"""
from __future__ import annotations

import hmac
import json
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from .core import QueueError
from .worker import Service

STATIC = Path(__file__).with_name("static")
UI_FILES = {"": "index.html", "index.html": "index.html", "app.js": "app.js", "style.css": "style.css"}
CSRF_COOKIE = "__Host-pqe"
SECURITY = {"Cache-Control": "no-store", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'self'"}


def error(e: QueueError) -> JSONResponse:
    return JSONResponse({"error": e.code, "message": e.message}, status_code=e.status)


def peer_of(request: Request) -> str:
    return request.scope.get("pqe_peer") or "unbekannt"


async def body_json(request: Request) -> dict:
    raw = await request.body()
    if len(raw) > 256 * 1024:
        raise QueueError(413, "zu_gross")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        raise QueueError(400, "bad_json") from None
    if not isinstance(data, dict):
        raise QueueError(400, "bad_json")
    return data


def apply_change(svc: Service, actor: str, kind: str, data: dict):
    """Gemeinsam für CLI und UI: Eingriffe in die Queue bzw. den Ausgang."""
    q = svc.queue
    if kind == "aktion":
        return q.action(actor, str(data.get("id", "")), str(data.get("aktion", "")), str(data.get("grund") or ""),
                        str(data.get("wert") or ""), str(data.get("notiz") or ""))
    if kind == "reorder":
        try:
            place = int(data.get("platz") or 0)
        except (TypeError, ValueError):
            raise QueueError(400, "platz") from None
        return q.reorder(actor, str(data.get("id", "")), str(data.get("vor") or ""), str(data.get("nach") or ""),
                         place, str(data.get("thema") or ""))
    if kind == "thema":
        try:
            place = int(data.get("platz") or 0)
        except (TypeError, ValueError):
            raise QueueError(400, "platz") from None
        return q.theme_update(actor, str(data.get("name", "")), place, str(data.get("titel") or ""))
    if kind == "merge":
        ids = data.get("ids")
        if not isinstance(ids, list):
            raise QueueError(400, "ids")
        return q.merge(actor, str(data.get("ziel", "")), [str(i) for i in ids][:50])
    raise QueueError(404, "unbekannt")


# ===================== Rollen-Socket =====================

def create_role_app(svc: Service, identify=peer_of) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    cfg = svc.cfg

    def steers(who: str) -> bool:
        return who == cfg.concierge or who == "admin" or who.startswith("nutzer:")

    def need_steer(request: Request) -> str:
        who = identify(request)
        if not steers(who):
            raise QueueError(403, "rechte", f"{who} darf die Queue nicht steuern")
        return who

    @app.exception_handler(QueueError)
    async def _err(_request, e: QueueError):
        return error(e)

    @app.get("/v1/status")
    def status(request: Request):
        who = identify(request)
        out = {"ok": True, "quelle": who, "steuern": steers(who)}
        if steers(who):
            out.update(svc.queue.status())
            out["quota"] = svc.quota.mode()
            out["triage"] = "an" if cfg.triage else "aus"
        return out

    @app.post("/v1/eingaben")
    async def submit(request: Request):
        who = identify(request)
        if who != cfg.server_identity and not steers(who):
            raise QueueError(403, "rechte", f"{who} darf nichts ablegen")
        data = await body_json(request)
        if who != cfg.server_identity:
            data["art"] = "chat" if data.get("art") in (None, "chat") else data["art"]
            if data["art"] != "chat":
                raise QueueError(403, "rechte", "Rollen legen nur Wünsche aus dem Chat ab")
        out = await run_in_threadpool(svc.queue.submit, who, data)
        svc.wake.set()
        return out

    @app.post("/v1/eingaben/{entry_id}/transkript")
    async def transcript(entry_id: str, request: Request):
        who = identify(request)
        if who != cfg.server_identity and not steers(who):
            raise QueueError(403, "rechte")
        data = await body_json(request)
        text = data.get("text")
        out = svc.queue.transcript(who, entry_id, text if isinstance(text, str) else None,
                                   str(data.get("fehler") or ""), bool(data.get("endgueltig")))
        svc.wake.set()
        return out

    @app.get("/v1/intern/offen")
    def open_audio(request: Request, min_alter: float = 0):
        who = identify(request)
        if who != cfg.server_identity and not steers(who):
            raise QueueError(403, "rechte")
        return {"eintraege": svc.queue.open_audio(min_alter)}

    @app.post("/v1/karten/antwort")
    async def card_answer(request: Request):
        """Spec 025 (W4): Knöpfe der Quittungskarte; vom Kartenverteiler bzw. pocket-server (Bestandsweg)."""
        who = identify(request)
        if who not in (cfg.karten_identity, cfg.server_identity):
            raise QueueError(403, "rechte", f"{who} darf keine Kartenantworten melden")
        data = await body_json(request)
        return await run_in_threadpool(svc.answer, data)

    @app.get("/v1/eingaben")
    def listing(request: Request, zustand: str = "", thema: str = "", alle: int = 0):
        need_steer(request)
        return {"eintraege": svc.queue.listing(zustand, thema, bool(alle))}

    @app.get("/v1/eingaben/{entry_id}")
    def show(entry_id: str, request: Request):
        need_steer(request)
        return svc.queue.show(entry_id)

    @app.get("/v1/naechste")
    def preview(request: Request, max: int = 0, thema: str = ""):
        need_steer(request)
        mode = svc.quota.mode()
        return {"quota": mode, "eintraege": [svc.queue.as_dict(r) for r in svc.queue.next_batch(max, thema, mode)]}

    @app.post("/v1/claim")
    async def claim(request: Request):
        who = need_steer(request)
        data = await body_json(request)
        try:
            n = int(data.get("max") or 0)
        except (TypeError, ValueError):
            raise QueueError(400, "max") from None
        mode = svc.quota.mode()
        out = svc.queue.claim(who, n, str(data.get("thema") or ""), mode)
        out["quota"] = mode
        return out

    @app.post("/v1/eingaben/{entry_id}/aktion")
    async def action(entry_id: str, request: Request):
        who = need_steer(request)
        data = await body_json(request)
        data["id"] = entry_id
        out = apply_change(svc, who, "aktion", data)
        svc.wake.set()
        return out

    for kind, path in (("reorder", "/v1/reorder"), ("thema", "/v1/themen"), ("merge", "/v1/merge")):
        def make(kind=kind):
            async def handler(request: Request):
                who = need_steer(request)
                return apply_change(svc, who, kind, await body_json(request))
            return handler
        app.add_api_route(path, make(), methods=["POST"])

    @app.get("/v1/uebersicht")
    def overview(request: Request):
        need_steer(request)
        return {**svc.queue.overview(), "ausgang": svc.ausgang.summary(), "quota": svc.quota.status()}

    # ---------- Ausgang ----------
    @app.post("/v1/ausgang")
    async def out_add(request: Request):
        who = identify(request)
        data = await body_json(request)
        if steers(who):
            role = str(data.get("rolle") or "") or (who.split(":", 1)[1] if who.startswith("rolle:")
                                                    else cfg.concierge_role)
            if role not in cfg.roles:
                raise QueueError(400, "rolle", f"unbekannte Rolle {role}")
        elif who.startswith("rolle:"):
            role = who.split(":", 1)[1]
        else:
            raise QueueError(403, "rechte", f"{who} darf nichts in den Ausgang legen")
        return svc.ausgang.add(role, str(data.get("art", "")), str(data.get("text", "")),
                               str(data.get("thema") or ""), str(data.get("bezug") or ""))

    def need_reader(request: Request) -> str:
        who = identify(request)
        if not (steers(who) or who.startswith("rolle:")):
            raise QueueError(403, "rechte")
        return who

    @app.get("/v1/ausgang")
    def out_list(request: Request, status: str = ""):
        need_reader(request)
        return {"eintraege": svc.ausgang.listing(status)}

    @app.get("/v1/ausgang/kurz")
    def out_short(request: Request):
        need_reader(request)
        return {"zeile": svc.ausgang.short_line()}

    @app.post("/v1/ausgang/import")
    async def out_import(request: Request):
        need_steer(request)
        data = await body_json(request)
        return svc.ausgang.import_text(str(data.get("text", "")), bool(data.get("ausfuehren")),
                                       str(data.get("rolle") or ""))

    @app.get("/v1/ausgang/{oid}")
    def out_show(oid: str, request: Request):
        need_reader(request)
        return svc.ausgang.get(oid)

    @app.post("/v1/ausgang/{oid}")
    async def out_status(oid: str, request: Request):
        need_steer(request)
        data = await body_json(request)
        return svc.ausgang.set_status(oid, str(data.get("status", "")), str(data.get("notiz") or ""))

    return app


# ===================== Web-Socket (UI /eingang/) =====================

def same_origin(request: Request) -> bool:
    site = request.headers.get("sec-fetch-site")
    if site is not None and site != "same-origin":
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return True
    parts = urlsplit(origin)
    return bool(parts.hostname) and parts.netloc.lower() == (request.headers.get("host") or "").lower()


def create_web_app(svc: Service) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    cfg = svc.cfg

    def zone_actor(request: Request) -> tuple[str, str]:
        zone = (request.headers.get("x-pdc-zone") or "").strip().lower()
        if zone == "tailnet":
            login = (request.headers.get("tailscale-user-login") or "").strip().lower()[:80]
            return zone, f"tailnet:{login or '?'}"
        if zone == "public":
            return zone, "web:public"
        raise QueueError(404, "not_found")

    def may_write(zone: str) -> bool:
        return zone == "tailnet" or cfg.ui_public_write

    def check_write(request: Request) -> str:
        zone, actor = zone_actor(request)
        if not may_write(zone):
            raise QueueError(403, "tailnet", "Ändern nur im Tailnet")
        token = request.headers.get("x-pqe-csrf") or ""
        cookie = request.cookies.get(CSRF_COOKIE) or ""
        if not cookie or not same_origin(request) or not hmac.compare_digest(token.encode(), cookie.encode()):
            raise QueueError(403, "csrf", "Herkunft abgelehnt")
        return actor

    @app.exception_handler(QueueError)
    async def _err(_request, e: QueueError):
        resp = error(e)
        resp.headers.update(SECURITY)
        return resp

    @app.middleware("http")
    async def headers(request: Request, call_next):
        resp = await call_next(request)
        for k, v in SECURITY.items():
            resp.headers.setdefault(k, v)
        return resp

    @app.get("/eingang/api/uebersicht")
    def overview(request: Request):
        zone, actor = zone_actor(request)
        return {"zone": zone, "akteur": actor, "schreiben": may_write(zone), **svc.queue.overview(),
                "ausgang": svc.ausgang.summary(), "quota": svc.quota.status()}

    @app.get("/eingang/api/eintrag/{entry_id}")
    def show(entry_id: str, request: Request):
        zone_actor(request)
        return svc.queue.show(entry_id)

    for kind in ("aktion", "reorder", "thema", "merge"):
        def make(kind=kind):
            async def handler(request: Request):
                actor = check_write(request)
                out = apply_change(svc, actor, kind, await body_json(request))
                svc.wake.set()
                return out
            return handler
        app.add_api_route(f"/eingang/api/{kind}", make(), methods=["POST"])

    @app.post("/eingang/api/ausgang/{oid}")
    async def out_status(oid: str, request: Request):
        check_write(request)
        data = await body_json(request)
        return svc.ausgang.set_status(oid, str(data.get("status", "")), str(data.get("notiz") or ""))

    @app.get("/eingang/{name:path}")
    def files(name: str, request: Request):
        zone_actor(request)
        if name not in UI_FILES:
            raise QueueError(404, "not_found")
        resp = FileResponse(STATIC / UI_FILES[name])
        if UI_FILES[name] == "index.html" and not request.cookies.get(CSRF_COOKIE):
            resp.set_cookie(CSRF_COOKIE, secrets.token_urlsafe(24), path="/", secure=True,
                            httponly=False, samesite="strict")
        return resp

    return app
