"""HTTP-Schnittstellen des Kartenverteilers (contracts/): Rollen-Socket und Web-Socket (UI /karten/).

Rollen-Socket: Die Identität des Aufrufers steht in ``scope["pkk_peer"]`` (gesetzt von serve.py je Verbindung
aus SO_PEERCRED und cgroup), nie aus einer Angabe des Aufrufers. Geräte-Pfade nur für pocket-server.
Web-Socket: Zone und Login aus den Kopfzeilen der Frontdoor (wie beim Broker); Rechte nach contracts/ui-api.md.
Seit Spec 040 (ADR 75) darf der Eigentümer auch von außen alles; nur mit Härtung H1 bleibt es dort beim Ansehen
und Mindern (403 ``tailnet_only``), wie beim Broker (Spec 034).
"""
from __future__ import annotations

import asyncio
import hmac
import json
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from .core import RANK, TILES, KartenError, Verteiler, wire_format

STATIC = Path(__file__).with_name("static")
UI_FILES = {"": "index.html", "index.html": "index.html", "app.js": "app.js", "style.css": "style.css",
            "r1qr.js": "r1qr.js", "qrcode.js": "vendor/qrcode.js",   # Spec 035: QR-Code für den R1, lokal
            "tageskarte.js": "tageskarte.js"}                         # Spec 043: Vorschau der Tageskarte
CSRF_COOKIE = "__Host-pkk"
DEVICE_COOKIE = "__Host-pdc-geraet"
SECURITY = {"Cache-Control": "no-store", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'self'"}


def error(e: KartenError) -> JSONResponse:
    return JSONResponse({"error": e.code, "message": e.message}, status_code=e.status)


def peer_of(request: Request) -> str:
    return request.scope.get("pkk_peer") or "unbekannt"


# ===================== Rollen-Socket =====================

def create_role_app(v: Verteiler, identify=peer_of, frames=None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    adapter = {"frames": frames}

    def frame_adapter():
        if adapter["frames"] is None:   # ohne Hintergrund-Takt (Tests): eigener Adapter nur für den Abruf
            from .picpak_adapter import FrameAdapter  # noqa: PLC0415
            adapter["frames"] = FrameAdapter(v)
        return adapter["frames"]

    def server_only(request: Request) -> None:
        if identify(request) != v.cfg.server_identity:
            raise KartenError(403, "nur_pocket_server")

    def device_of(request: Request):
        server_only(request)
        key = request.headers.get("x-pkk-schluessel")
        if key is not None:
            dev = v.device_by_key(key)
        else:
            dev = v.web_device(request.headers.get("x-pkk-web") or None,
                               request.headers.get("x-pkk-web-rolle", "gast"))
        if not dev or dev["zustand"] != "aktiv":
            raise KartenError(401, "geraet", "Gerät unbekannt oder gesperrt")
        if dev["art"] == "picpak":   # Spec 039: Abruf-Schlüssel gilt nur für das Bild des Rahmens
            raise KartenError(403, "nur_bild", "Abruf-Schlüssel gilt nur für /v1/geraet/picpak/bild")
        return dev

    @app.exception_handler(KartenError)
    async def _err(_request, e: KartenError):
        return error(e)

    @app.get("/v1/status")
    def status(request: Request):
        return {"ok": True, "quelle": identify(request), "geraete": len(v.store.q("SELECT id FROM geraete")),
                "modus": {"picpak": v.cfg.picpak_mode}}

    @app.post("/v1/karten")
    async def karten(request: Request, job: str = "", typ: str = "", vertraulichkeit: str = "", thema: str = "",
                     an_geraet: str = ""):
        body = await request.body()
        plain = (request.headers.get("content-type") or "").startswith("text/plain")
        return await run_in_threadpool(v.ingest, identify(request), body, job, typ, vertraulichkeit, thema, plain,
                                       an_geraet)

    @app.post("/v1/intern/pruefen")
    async def pruefen(request: Request):
        server_only(request)
        try:
            key = (await request.json()).get("schluessel", "")
        except (ValueError, AttributeError):
            raise KartenError(400, "bad_json") from None
        dev = v.device_by_key(key)
        if not dev or dev["zustand"] != "aktiv":
            raise KartenError(401, "geraet")
        if dev["art"] == "picpak":   # Spec 039: nicht für Geräte-API, Aufnahmen oder Interaktion
            raise KartenError(403, "nur_bild")
        v.touch(dev["id"])
        return {"geraet": dev["id"], "name": dev["name"], "art": dev["art"]}

    def format_of(request: Request, dev) -> tuple[str, str]:
        """Spec 042: Format aus ``X-PDC-Format`` bzw. ``?format=``, Profil aus dem Gerät; Format je Gerät merken."""
        fmt = wire_format(request.headers.get("x-pdc-format") or request.query_params.get("format"))
        v.note_format(dev, fmt)
        return fmt, v.device_profile(dev, (request.headers.get("x-pdc-profil") or "")[:40])

    @app.get("/v1/geraet/inbox")
    def inbox(request: Request, since: int = 0, limit: int = 10):
        dev = device_of(request)
        fmt, profil = format_of(request, dev)
        v.touch(dev["id"])
        v.check(dev["id"])           # Spec 039 (FR-001): jede Meldung prüft die Tageskarte
        out = v.inbox(dev, since, limit, fmt, profil)
        if fmt != TILES:
            return out
        return JSONResponse(out, headers={"X-PDC-Format": TILES})

    @app.get("/v1/geraet/events")
    async def events(request: Request, since: int = 0, once: int = 0):
        dev = device_of(request)
        fmt, profil = format_of(request, dev)
        last_id = request.headers.get("last-event-id", "")
        if last_id.isdigit():
            since = max(since, int(last_id))
        headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        if fmt == TILES:
            headers["X-PDC-Format"] = TILES
        return StreamingResponse(stream(v, dev["id"], since, bool(once), request, fmt=fmt, profil=profil),
                                 media_type="text/event-stream", headers=headers)

    @app.post("/v1/geraet/interaktion")
    async def interaktion(request: Request):
        dev = device_of(request)
        try:
            data = json.loads(await request.body())
        except ValueError:
            raise KartenError(400, "bad_json") from None
        return await run_in_threadpool(v.interaction, dev, data)

    @app.get("/v1/geraet/picpak/bild")
    def picpak_bild(request: Request):
        """Spec 039 (FR-020 bis FR-024, contracts/picpak-pull.md): Bild für den Bilderrahmen beim Abruf durch den
        PikPakFeeder. Nur pocket-server als Gegenseite, Schlüssel eines Geräts der Art picpak."""
        server_only(request)
        dev = v.device_by_key(request.headers.get("x-pkk-schluessel"))
        if not dev or dev["zustand"] != "aktiv" or dev["art"] != "picpak":
            return JSONResponse({"error": "unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
        from .picpak_adapter import parse_eta  # noqa: PLC0415
        now = v.clock()
        eta = parse_eta((request.headers.get("x-next-poll-eta") or "")[:40], now)
        v.touch(dev["id"], wake=eta)
        v.check(dev["id"], now, eta)
        status, etag, png, view = frame_adapter().pull(dev, now, eta, (request.headers.get("if-none-match") or "")[:300])
        headers = {"Cache-Control": "no-store"}
        if etag:
            headers["ETag"] = f'"{etag}"'
        if status == 200:
            headers["X-PKK-Ansicht"] = view
            return Response(png, media_type="image/png", headers=headers)
        return Response(status_code=status, headers=headers)

    @app.post("/v1/geraet/kopplung")
    async def kopplung(request: Request):
        server_only(request)
        try:
            data = json.loads(await request.body() or b"{}")
        except ValueError:
            data = {}
        data = data if isinstance(data, dict) else {}
        return v.pairing_start(str(data.get("art", "")), str(data.get("name", "")))

    @app.post("/v1/geraet/kopplung/abholen")
    async def abholen(request: Request):
        server_only(request)
        try:
            data = json.loads(await request.body() or b"{}")
        except ValueError:
            data = {}
        status, body = v.pairing_fetch(str((data if isinstance(data, dict) else {}).get("kopplung", "")))
        return JSONResponse(body, status_code=status)

    return app


CHECK_EVERY = 300.0   # Spec 039: Prüfung im offenen Strom höchstens alle 5 min (an der Lebenszeichen-Runde)


async def stream(v: Verteiler, dev_id: str, since: int, once: bool, request: Request | None = None,
                 tick: float = 0.25, ping: float = 15.0, fmt: str = "alt", profil: str = ""):
    """SSE je Gerät: neue Fassungen (``card``) und Rücknahmen (``entfernt``); endet bei Sperre binnen Sekunden.
    Spec 039: Prüfung der Tageskarte beim Verbinden und danach höchstens alle ``CHECK_EVERY`` Sekunden.
    Spec 044: nach dem Aufholen und bei jeder Änderung ``bestand`` mit den gültigen Fassungen (``{"ids": […]}``);
    geprüft wird bei jeder Runde (neue Fassung oder Lebenszeichen), Aufräumen wirkt also spätestens nach ``ping``."""
    v.stream_open(dev_id, +1)
    v.touch(dev_id)
    await run_in_threadpool(v.check, dev_id)
    checked = v.clock()
    last, idle, sent = since, 0.0, None
    try:
        yield "retry: 3000\n\n"
        while True:
            dev = v.device(dev_id)
            if not dev or dev["zustand"] != "aktiv":
                break
            seen = v.versions.get(dev_id, 0)
            for item in v.pop_removals(dev_id):
                yield f"event: entfernt\ndata: {json.dumps(item)}\n\n"
            out = v.inbox(dev, last, 20, fmt, profil)
            if since > 0 and out["next"] < last:   # Zukunfts-Cursor: Rückfall in v.inbox
                last = out["next"]
            for c in out["cards"]:
                last = max(last, c["id"])
                yield f"id: {c['id']}\nevent: card\ndata: {json.dumps(c, ensure_ascii=False)}\n\n"
            if len(out["cards"]) < 20 and out["bestand"] != sent:   # aufgeholt: Bestand melden, wenn neu
                sent = out["bestand"]
                yield f"event: bestand\ndata: {json.dumps({'ids': sent})}\n\n"
            if once or (request is not None and await request.is_disconnected()):
                break
            if out["cards"]:
                continue
            while v.versions.get(dev_id, 0) == seen and idle < ping:
                await asyncio.sleep(tick)
                idle += tick
            if idle >= ping:
                idle = 0.0
                v.touch(dev_id)
                if v.clock() - checked >= CHECK_EVERY:
                    checked = v.clock()
                    await run_in_threadpool(v.check, dev_id)
                yield ": ping\n\n"
    finally:
        v.stream_open(dev_id, -1)


# ===================== Web-Socket (UI /karten/) =====================

RAISING = {"anlegen", "kopplung", "browser", "entsperren", "matrix-an", "freigabe-hoch", "vorgabe-offen", "testkarte",
           "abrufschluessel"}


def create_web_app(v: Verteiler) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def who(request: Request) -> tuple[str, str]:
        zone = (request.headers.get("x-pdc-zone") or "").strip().lower()
        if zone == "tailnet":
            login = (request.headers.get("tailscale-user-login") or "").strip().lower()
            if login:
                return zone, f"tailnet:{login}"
        if zone == "public":
            return zone, "github:eigentuemer"
        raise KartenError(404, "not_found")

    def same_origin(request: Request) -> bool:
        site = request.headers.get("sec-fetch-site")
        if site is not None and site != "same-origin":
            return False
        origin = request.headers.get("origin")
        if origin is None:
            return True
        host = (request.headers.get("host") or "").lower()
        return (urlsplit(origin).netloc or "").lower() == host

    def change(request: Request, kind: str) -> str:
        zone, actor = who(request)
        token = request.cookies.get(CSRF_COOKIE, "")
        sent = request.headers.get("x-pkk-csrf", "")
        if not token or not hmac.compare_digest(token, sent) or not same_origin(request):
            raise KartenError(403, "csrf")
        if zone != "tailnet" and kind in RAISING and v.cfg.hardening:
            raise KartenError(403, "tailnet_only", "Mit Härtung H1 von außen nur ansehen und mindern; Rest im Tailnet")
        return actor

    async def body(request: Request) -> dict:
        try:
            data = json.loads(await request.body() or b"{}")
        except ValueError:
            raise KartenError(400, "bad_json") from None
        if not isinstance(data, dict):
            raise KartenError(400, "bad_json")
        return data

    def with_csrf(resp: Response, request: Request) -> Response:
        if not request.cookies.get(CSRF_COOKIE):
            resp.set_cookie(CSRF_COOKIE, secrets.token_urlsafe(24), path="/", secure=True, httponly=False,
                            samesite="strict")
        for k, val in SECURITY.items():
            resp.headers.setdefault(k, val)
        return resp

    @app.exception_handler(KartenError)
    async def _err(_request, e: KartenError):
        resp = error(e)
        for k, val in SECURITY.items():
            resp.headers[k] = val
        return resp

    @app.get("/karten")
    def root_redirect():
        return Response(status_code=301, headers={"Location": "/karten/"})

    @app.get("/karten/{name}")
    def page(name: str, request: Request):
        who(request)
        if name not in UI_FILES:
            raise KartenError(404, "not_found")
        return with_csrf(FileResponse(STATIC / UI_FILES[name]), request)

    @app.get("/karten/")
    def index(request: Request):
        return page("", request)

    @app.get("/karten/api/uebersicht")
    def uebersicht(request: Request):
        zone, actor = who(request)
        data = v.overview()
        data.update({"zone": zone, "akteur": actor, "erweitern": zone == "tailnet" or not v.cfg.hardening})
        return with_csrf(JSONResponse(data), request)

    @app.post("/karten/api/geraete")
    async def anlegen(request: Request):
        actor = change(request, "anlegen")
        d = await body(request)
        dev, key = v.create_device(actor, str(d.get("name", "")), str(d.get("art", "")), str(d.get("vorlage", "")),
                                   str(d.get("zugang", "")), str(d.get("freigabe", "")), bool(d.get("gaeste")))
        return {"geraet": dev, "schluessel": key or None}

    @app.post("/karten/api/geraete/{dev}")
    async def aendern(dev: str, request: Request):
        d = await body(request)
        row = v.device(dev)
        if not row:
            raise KartenError(404, "geraet")
        kind = "mindernd"
        if d.get("zustand") == "aktiv" and row["zustand"] != "aktiv":
            kind = "entsperren"
        if d.get("freigabe") in RANK and RANK[d["freigabe"]] > RANK[row["freigabe"]]:
            kind = "freigabe-hoch"
        actor = change(request, kind)
        return v.update_device(actor, dev, name=d.get("name"), freigabe=d.get("freigabe"),
                               zustand=d.get("zustand"), aktualisierung=d.get("aktualisierung"))

    @app.post("/karten/api/geraete/{dev}/abrufschluessel")
    def abrufschluessel(dev: str, request: Request):
        """Spec 039 (FR-021): Abruf-Schlüssel für einen Bilderrahmen (einmal angezeigt; mit H1 nur im Tailnet)."""
        return {"geraet": dev, "schluessel": v.issue_pull_key(change(request, "abrufschluessel"), dev)}

    @app.delete("/karten/api/geraete/{dev}")
    def entfernen(dev: str, request: Request):
        v.delete_device(change(request, "mindernd"), dev)
        return {"ok": True}

    @app.post("/karten/api/kopplung")
    async def kopplung(request: Request):
        actor = change(request, "kopplung")
        d = await body(request)
        dev = v.pairing_confirm(actor, str(d.get("code", "")), str(d.get("name", "")), str(d.get("art", "")),
                                str(d.get("vorlage", "")), str(d.get("freigabe", "")))
        return {"geraet": dev}

    @app.post("/karten/api/browser")
    async def browser(request: Request):
        actor = change(request, "browser")
        d = await body(request)
        dev, key = v.create_device(actor, str(d.get("name", "")) or "Browser", "web", str(d.get("vorlage", "")))
        resp = JSONResponse({"geraet": dev})
        resp.set_cookie(DEVICE_COOKIE, key, path="/", secure=True, httponly=True, samesite="strict",
                        max_age=400 * 86400)
        return resp

    @app.post("/karten/api/matrix")
    async def matrix(request: Request):
        d = await body(request)
        actor = change(request, "matrix-an" if d.get("an") else "mindernd")
        v.set_matrix(actor, str(d.get("typ", "")), str(d.get("geraet", "")), bool(d.get("an")))
        return {"ok": True}

    @app.post("/karten/api/quellen")
    async def quellen(request: Request):
        d = await body(request)
        actor = change(request, "vorgabe-offen" if d.get("vorgabe") == "offen" else "mindernd")
        v.set_source(actor, str(d.get("quelle", "")), str(d.get("vorgabe", "")))
        return {"ok": True}

    @app.get("/karten/api/verlauf/{dev}")
    def verlauf(dev: str, request: Request, vor: int = 0, n: int = 50):
        who(request)
        return v.history(dev, vor, n)

    @app.get("/karten/api/fassung/{seq}")
    def fassung(seq: int, request: Request):
        who(request)
        card = v.version(seq)
        if card is None:
            raise KartenError(404, "fassung")
        return card

    @app.get("/karten/api/bild/{sha}")
    def bild(sha: str, request: Request):
        who(request)
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise KartenError(404, "bild")
        # Spec 040: nur das zuletzt gelieferte Bild je Gerät (Speicher); sonst rendert die Seite die Fassung
        png = next((p for d, p in list(v.last_image.values()) if d == sha), None)
        if png is None:
            raise KartenError(404, "bild")
        return Response(png, media_type="image/png", headers=SECURITY)

    @app.get("/karten/api/vorschau/{seq}")
    def vorschau(seq: int, request: Request, theme: str = "", profil: str = "picpak-400x300", ganz: int = 0):
        """Spec 042 (C004/C005): Vorschau jeder Fassung als PNG aus dem Tile-Raster, in jedem Profil.
        ``ganz=1`` (Spec 050): Bild so hoch wie das ganze Raster, z. B. beide Seiten der G1-Tageskarte."""
        who(request)
        card = v.version(seq)
        if card is None:
            raise KartenError(404, "fassung")
        import tileraster  # noqa: PLC0415  (server/)
        if profil not in tileraster.PROFILES:
            raise KartenError(400, "profil")
        try:
            png = tileraster.to_png(tileraster.render(card, profil), tileraster.variant_for(profil, theme or None),
                                    full=bool(ganz))
        except ImportError:
            raise KartenError(503, "pillow") from None
        return Response(png, media_type="image/png", headers=SECURITY)

    @app.get("/karten/api/tageskarte")
    def tageskarte(request: Request):
        """Spec 043: aktuelle Tageskarte als Tile-Raster je Profil (JSON), Bilder über ``vorschau/<seq>``.
        Nur lesen, nichts gespeichert, keine Prüfung beim Concierge."""
        who(request)
        from .vorschau import day_preview  # noqa: PLC0415
        return JSONResponse(day_preview(v), headers=SECURITY)

    @app.get("/karten/api/tileset")
    def tileset(request: Request):
        """Nachtrag 02.12. zu Spec 043: Tileset der Tilemap (Größe, Varianten, Stile, Namen der Zellen)."""
        who(request)
        from .vorschau import tileset_info  # noqa: PLC0415
        return JSONResponse(tileset_info(), headers=SECURITY)

    @app.get("/karten/api/tileset/bild")
    def tileset_bild(request: Request, variante: str = "mono", stil: str = "0"):
        """Ganze Tabelle der Tilemap als PNG in Variante und Stil; nur im Speicher gecacht."""
        who(request)
        from .vorschau import tileset_png  # noqa: PLC0415
        try:
            png = tileset_png(variante, stil)
        except ImportError:
            raise KartenError(503, "pillow") from None
        if png is None:
            raise KartenError(400, "variante")
        return Response(png, media_type="image/png", headers=SECURITY)

    @app.post("/karten/api/test/{dev}")
    def test(dev: str, request: Request):
        return {"seq": v.test_card(change(request, "testkarte"), dev)}

    @app.get("/karten/api/protokoll")
    def protokoll(request: Request, n: int = 100):
        who(request)
        return v.protocol(n)

    return app
