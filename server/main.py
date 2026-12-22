"""POC-Server von Pocket Concierge: Ingest, Transkription, Agent-Anbindung, Karten, Web-UI.

Pfade (Spec 011): Startseite `/`, Anmeldung `/login` und `/auth/*`, Web-UI unter `/concierge/`
(API `/concierge/api/*`, Grafiken `/concierge/gfx/*`), Geräte-API an der Wurzel. Davor steht auf dem
Host die Frontdoor (nginx), die vor jeder weiteren Seite `/auth/check` fragt.

Start:  PDC_TOKEN=geheim PDC_AGENT=echo PDC_ALLOW_LOCAL=1 uvicorn main:app --host 127.0.0.1 --port 8000
        oder mit öffentlichem Eingang für Funnel: PDC_PORT=8000 PDC_PUBLIC_PORT=8001 python serve.py
Konfiguration über Umgebungsvariablen, siehe .env.example. Zugang: siehe check_access(), Login: webauth.py.
"""
import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import html
import os
import posixpath
import re
import shlex
import sqlite3
import subprocess
import threading
import time
import uuid
import wave
from collections import OrderedDict
from pathlib import Path

from urllib.parse import unquote, urlencode, urlsplit

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response,
                               StreamingResponse)
from starlette.requests import cookie_parser

import cards as cardlib
import dateien
import eingang_client
import ghauth
import livesperre
import opusdec
import pakete
import stt
import webauth

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # keine URLs der GitHub-Aufrufe im Journal
log = logging.getLogger("pdc")

TOKEN = os.environ.get("PDC_TOKEN", "change-me")
CARD_TOKEN = os.environ.get("PDC_CARD_TOKEN", "").strip()
ALLOWED_LOGINS = {s.strip().lower() for s in os.environ.get("PDC_ALLOWED_LOGINS", "").split(",") if s.strip()}
ALLOW_LOCAL = os.environ.get("PDC_ALLOW_LOCAL", "0") == "1"
DATA = Path(os.path.expanduser(os.environ.get("PDC_DATA", "./data"))).resolve()
AGENT = os.environ.get("PDC_AGENT", "echo")  # echo | concierge | claude
AGENT_DIR = os.path.expanduser(os.environ.get("PDC_AGENT_DIR", "~"))
AGENT_PROMPT = os.environ.get("PDC_AGENT_PROMPT", str(Path(__file__).with_name("agent_prompt.example.md")))
INBOX_CMD = shlex.split(os.environ.get("PDC_INBOX_CMD", "pocket-inbox"))
REMIND_CMD = shlex.split(os.environ.get("PDC_REMIND_CMD", "pocket-remind"))
CONCIERGE_ROLE = "concierge"
DEVICE = os.environ.get("PDC_DEVICE_NAME", "web")
WORKER = os.environ.get("PDC_WORKER", "1") == "1"
PUBLIC_PORT = int(os.environ.get("PDC_PUBLIC_PORT") or 0)
# Tailnet-Tür (Spec 065): gesetzt → Tailscale-Identität gilt nur für Anfragen über den Unix-Socket der Frontdoor
# (serve.py prüft dort die Identität der Gegenseite und setzt scope["pdc_frontdoor"]); über TCP nie.
FRONTDOOR_SOCKET = os.environ.get("PDC_FRONTDOOR_SOCKET", "").strip()
WEB_DIR = Path(__file__).with_name("web")
# Kartenverteiler (Spec 023): Weiche für Geräte. parallel (Standard) = PDC_TOKEN und ungekoppelte Browser wie bisher,
# nur Geräteschlüssel pkd_… und gekoppelte Browser gehen an den Kartenverteiler; karten = alles dorthin.
KARTEN_MODE = os.environ.get("PDC_KARTEN_MODE", "parallel").strip() or "parallel"
KARTEN_SOCKET = os.environ.get("PDC_KARTEN_SOCKET") or "/run/pocket-karten/rolle.sock"
# Nachtrag Spec 039 (02.12.): unter pytest nie Live-Daten (zweite Linie hinter den Fixtures)
livesperre.guard(DATA, "PDC_DATA")
livesperre.guard(KARTEN_SOCKET, "PDC_KARTEN_SOCKET")
DEVICE_COOKIE = "__Host-pdc-geraet"
# Liste der Seiten der Frontdoor für die Startseite (Spec 011), erzeugt von host/lib/frontdoor.py
SITES_FILE = Path(os.environ.get("PDC_SITES_FILE") or "/etc/pocket-concierge/frontdoor/sites.json")
# Tiles und Schriften (Spec 010): Standard <repo>/assets, einstellbar
ASSETS_DIR = Path(os.path.expanduser(os.environ.get("PDC_ASSETS_DIR") or
                                     str(Path(__file__).resolve().parent.parent / "assets"))).resolve()
# Spec 047: Der Playdate schickt eine Aufnahme am Stück (30 s × 8820 Hz ≈ 265 KB) als Chunk 0
CHUNK_MAX = 512 * 1024
BODY_MAX = 64 * 1024
# R1-Creation (Spec 028 B): statische Seite unter /r1/, Standard <repo>/clients/r1
R1_DIR = Path(os.path.expanduser(os.environ.get("PDC_R1_DIR") or
                                 str(Path(__file__).resolve().parent.parent / "clients" / "r1"))).resolve()
# Geräte von außen (Spec 028 B, ADR 66): öffentlich nur /r1/ und die Geräte-API, nur mit Geräteschlüssel pkd_…
# (nie das gemeinsame Token, nie eine Web-Sitzung). Standard aus; umschalten nur durch den Nutzer.
PUBLIC_DEVICES = os.environ.get("PDC_PUBLIC_DEVICES", "0") == "1"
# Spec 046: Diktat am R1 über die Spracherkennung von rabbitOS (rabbit, Standard) oder gar nicht (aus);
# die Creation liest den Wert aus /r1/config.json. Unbekannte Werte gelten als Standard.
R1_STT = os.environ.get("PDC_R1_STT", "rabbit").strip().lower()
R1_STT = R1_STT if R1_STT in ("rabbit", "aus") else "rabbit"
# Ablage für Dateien (Spec 058): festes Verzeichnis, das Web-UI und Rollen teilen; leer = aus
FILES_DIR = os.environ.get("PDC_FILES_DIR", "").strip()
FILES_MAX = int(max(1.0, float(os.environ.get("PDC_FILES_MAX_MB") or 200)) * 1024 * 1024)
FILES_MIN_FREE = int(max(0.0, float(os.environ.get("PDC_FILES_MIN_FREE_MB") or 1024)) * 1024 * 1024)

DATA.mkdir(parents=True, exist_ok=True)
(DATA / "rec").mkdir(exist_ok=True)
(DATA / "assets").mkdir(exist_ok=True)

db = sqlite3.connect(DATA / "pdc.db", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, kind TEXT, input TEXT, status TEXT, created REAL);
CREATE TABLE IF NOT EXISTS cards (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT, body TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, v TEXT);
""")
with contextlib.suppress(sqlite3.OperationalError):
    db.execute("ALTER TABLE jobs ADD COLUMN meta TEXT")
with contextlib.suppress(sqlite3.OperationalError):
    # Spec 051: Herkunft je Auftrag (web, geraet oder Gerätename); Bestandsweg liefert Karten nur dorthin
    db.execute("ALTER TABLE jobs ADD COLUMN herkunft TEXT")
lock = threading.Lock()
wakeup = threading.Event()


def q(sql: str, args=()):
    with lock:
        cur = db.execute(sql, args)
        db.commit()
        return cur.fetchall()


def env_number(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        log.warning("%s ist keine Zahl, nehme %s", name, default)
        return default


# Anmeldung (Spec 015 mit Nachtrag vom 2026-11-30): Tailnet über die Tailscale-Identität, öffentlich nur GitHub.
# PDC_WEB_LOGIN_MODE und PDC_WEB_PASSWORD_HASH gibt es nicht mehr; sie werden ignoriert.
OLD_LOGIN_SETTINGS = [k for k in ("PDC_WEB_LOGIN_MODE", "PDC_WEB_PASSWORD_HASH") if os.environ.get(k, "").strip()]
# Zugangsdaten der GitHub-Anmeldung (Spec 015): austauschbare Quelle, heute eine Credential-Datei
GITHUB = ghauth.source_from_env()
WEB = webauth.WebAuth(q, not_before=env_number("PDC_WEB_SESSIONS_NOT_BEFORE", 0),
                      unlock_at=env_number("PDC_WEB_UNLOCK_AT", 0),
                      github_days=env_number("PDC_WEB_GITHUB_SESSION_DAYS", 7))


def github_config() -> ghauth.GitHubConfig | None:
    """Aktuelle GitHub-Konfiguration (None = nicht eingerichtet); hält WEB.github_tags aktuell.

    Ändert sich die Kontenliste (Spec 017), enden die Sitzungen entfernter Konten sofort."""
    cfg = GITHUB.load()
    tags = cfg.tags if cfg else {}
    if cfg and tags.keys() != WEB.github_tags.keys():
        WEB.drop_github_sessions(tags)
    WEB.github_tags = tags
    return cfg


def github_ready() -> bool:
    """Zugangsdaten gültig, unabhängig vom Modus (für pocket-web-login check)."""
    return GITHUB.load() is not None


github_config()
WEB.startup()


def _tailnet_key() -> bytes:
    """Schlüssel für die CSRF-Token der Tailnet-Zugänge (ohne Sitzung); einmal erzeugt, in SQLite."""
    rows = q("SELECT v FROM state WHERE k='tailnet_key'")
    if rows:
        return bytes.fromhex(rows[0]["v"])
    key = os.urandom(32)
    q("INSERT OR REPLACE INTO state VALUES ('tailnet_key', ?)", (key.hex(),))
    return key


TAILNET_KEY = _tailnet_key()


def tailnet_session(login: str) -> tuple[str, dict]:
    """Tailnet (Nachtrag Spec 015): Die Tailscale-Identität aus PDC_ALLOWED_LOGINS reicht, ohne Web-Sitzung.
    Liefert dieselbe Form wie eine Sitzung: (Kennung für das CSRF-Token, Zeile)."""
    ident = hmac.new(TAILNET_KEY, f"tailnet:{login}".encode(), hashlib.sha256).hexdigest()
    now = time.time()
    return ident, {"id_hash": "", "created": now, "expires": now + 86400, "last_used": now, "entrance": "tailnet",
                   "pw_tag": "", "origin": "tailscale"}


# ---------- Zugang (Spec 007, Spec 008) ----------

LOCAL_HOSTS = {"127.0.0.1", "::1"}
LOCAL_PATHS = {"/health", "/internal/cards", "/internal/render/picpak", "/internal/render/picpak-400x300",
               "/internal/render/playdate-400x240", "/internal/render/r1-240x282",
               "/internal/karten/interaktion"}
TS_HEADERS = (b"tailscale-user-login", b"tailscale-user-name")
FORWARD_HEADERS = (b"x-forwarded-for", b"forwarded", b"x-pdc-zone")
DEVICE_PATHS = {"/task-text", "/interaction", "/inbox", "/events"}
R1_PREFIX = "/r1/"
# Öffentlich erlaubte Geräte-Pfade mit PDC_PUBLIC_DEVICES=1 (ohne /assets/). Von /geraet/ nur die zwei
# Kopplungs-Pfade (Spec 037, ADR 72): Der Playdate kann kein Tailscale; bestätigen kann nur der Eigentümer
# auf /karten/, Bremsen im Kartenverteiler und in der Frontdoor.
PAIRING_PATHS = {"/geraet/v1/kopplung", "/geraet/v1/kopplung/abholen"}
# Spec 039 (ADR 73): Bild-Abruf des Bilderrahmens durch den PikPakFeeder, nur GET mit Abruf-Schlüssel pkd_…
PICPAK_PATH = "/geraet/v1/picpak/bild"
# Spec 054: Datenpakete für gekoppelte Geräte, nur GET/HEAD mit Geräteschlüssel pkd_… einer erlaubten Art
PAKET_PREFIX = "/geraet/v1/paket/"
PUBLIC_DEVICE_PATHS = DEVICE_PATHS | {"/r1"} | PAIRING_PATHS | {PICPAK_PATH}
PUBLIC_DEVICE_PREFIXES = ("/rec/", R1_PREFIX, PAKET_PREFIX)
UI = "/concierge/"
API_PREFIX = "/concierge/api"
GFX_PREFIX = "/concierge/gfx/"
# Dateien der Web-UI, der Anmelde- und der Startseite (Pfad → Datei in server/web)
WEB_FILES = {
    UI: "index.html", UI + "index.html": "index.html", UI + "app.js": "app.js", UI + "render.js": "render.js",
    UI + "tiles.js": "tiles.js",
    UI + "style.css": "style.css", UI + "dateien/": "dateien.html", UI + "dateien/dateien.js": "dateien.js",
    UI + "dateien/dateien.css": "dateien.css",
    "/login": "login.html", "/auth/login.js": "login.js",
    "/auth/style.css": "style.css", "/auth/home.js": "home.js",
}
WEB_OPEN = {"/login", "/auth/login.js", "/auth/style.css", "/auth/login", "/auth/check", "/auth/weiter"}
# Öffentlich ohne GitHub-Zugangsdaten: nur die Anmeldeseite („nicht eingerichtet“) und ihre Teile, sonst 404
PUBLIC_CLOSED_OPEN = {"/login", "/auth/login.js", "/auth/style.css", "/auth/methods", "/auth/check",
                      "/auth/weiter"}
WEB_PAGES = {"/", UI, UI + "index.html", UI + "dateien/"}   # ohne Sitzung: Weiterleitung zur Anmeldung
# Alte Pfade (Spec 007/008/010) → neue (Spec 011); /web/… nach Präfix, siehe legacy_target()
LEGACY = {UI + "dateien": UI + "dateien/", "/index.html": UI, "/login.html": "/login", "/app.js": UI + "app.js", "/render.js": UI + "render.js",
          "/style.css": UI + "style.css", "/login.js": "/auth/login.js", "/concierge": UI}
LEGACY_AUTH = {"/web/login": "/auth/login", "/web/logout": "/auth/logout", "/web/session": "/auth/session"}
SITE_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?")
COOKIE = {"public": "__Host-pdc-pub", "tailnet": "__Host-pdc-ts", "local": "__Host-pdc-local"}
OAUTH_COOKIE = "__Host-pdc-oauth"   # Anmeldeversuch über GitHub (SameSite=Lax, 10 Minuten)
WEB_HEADERS = [
    (b"cache-control", b"no-store"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                                 b"frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-content-type-options", b"nosniff"),
]


def zone_of(path: str) -> str:
    """internal | web | device | other (Spec 008 und 011, contracts/http.md)."""
    if path in LOCAL_PATHS or path.startswith("/internal/"):
        return "internal"
    if (path == "/" or path in WEB_FILES or path in LEGACY
            or path.startswith(("/auth/", UI, "/web/"))):
        return "web"
    if path in DEVICE_PATHS or path == "/r1" or path.startswith(("/rec/", "/assets/", "/geraet/", R1_PREFIX)):
        return "device"
    return "other"


def legacy_target(path: str) -> str | None:
    """Neuer Pfad für einen alten Pfad der Web-UI (Spec 011, FR-004), sonst None."""
    if path in LEGACY:
        return LEGACY[path]
    if path in LEGACY_AUTH:
        return LEGACY_AUTH[path]
    if path.startswith("/web/gfx/"):
        return GFX_PREFIX + path[len("/web/gfx/"):]
    if path.startswith("/web/"):
        return API_PREFIX + path[len("/web"):]
    return None


def entrance_of(scope, headers: dict[bytes, bytes]) -> str:
    """public | tailnet | local | unknown. Öffentlich entscheidet der lokale Socket-Port, nicht der Client.

    Mit PDC_FRONTDOOR_SOCKET (Spec 065) ist Tailnet nur, was über den Socket der Frontdoor kommt; dieselben
    Kopfzeilen über TCP 127.0.0.1 ergeben „unknown“ (403)."""
    port = (scope.get("server") or ("", 0))[1]
    if PUBLIC_PORT and port == PUBLIC_PORT:
        return "public"
    if b"tailscale-funnel-request" in headers:   # zweite Kennzeichnung; im Zweifel öffentlich
        return "public"
    if headers.get(b"x-pdc-zone", b"").strip().lower() == b"public":   # Frontdoor (Spec 011): im Zweifel öffentlich
        return "public"
    via_frontdoor = scope.get("pdc_frontdoor") is True
    if b"tailscale-user-login" in headers:
        if FRONTDOOR_SOCKET and not via_frontdoor:   # Spec 065: lokal nachgeahmte Identität
            return "unknown"
        return "tailnet"
    if via_frontdoor:
        return "unknown"
    client = (scope.get("client") or ("", 0))[0]
    proxied = any(h in headers for h in TS_HEADERS + FORWARD_HEADERS)
    if client in LOCAL_HOSTS and not proxied:
        return "local"
    return "unknown"


def check_access(path: str, entrance: str, headers: dict[bytes, bytes]) -> tuple[int, str] | None:
    """None, wenn die Anfrage weiter darf, sonst (Status, Grund).

    öffentlich: nur die Web-UI-Zone, alles andere 404 (als gäbe es es nicht).
    Tailnet: Login aus PDC_ALLOWED_LOGINS; /internal/* nie.
    lokal (ohne Weiterleitungs-Kopfzeilen): /health, /internal/cards und die Web-Zone (mit Sitzung, z. B. nach
    dem Notzugang über einen SSH-Tunnel, Spec 015), mit PDC_ALLOW_LOCAL=1 alles.
    Sitzung bzw. Geräte-Token prüfen danach die Endpunkte selbst.
    """
    zone = zone_of(path)
    if entrance == "public" and zone == "device" and public_device_path(path):
        return None   # nur Geräteschlüssel, geprüft in require_token (Spec 028 B)
    if zone == "other" or (entrance == "public" and zone != "web"):
        return 404, "Not Found"
    if entrance == "public":
        return None
    if entrance == "tailnet":
        if path.startswith("/internal/"):
            return 403, "intern"
        if not ALLOWED_LOGINS:
            return 403, "Zugang gesperrt: PDC_ALLOWED_LOGINS leer"
        if headers[b"tailscale-user-login"].decode("latin-1").strip().lower() in ALLOWED_LOGINS:
            return None
        return 403, "Login nicht freigegeben"
    if entrance == "local" and (path in LOCAL_PATHS or zone == "web" or ALLOW_LOCAL):
        return None
    return 403, "Zugang nur über tailscale serve"


def public_device_path(path: str) -> bool:
    """Spec 028 B (ADR 66): Pfad, den ein Gerät mit PDC_PUBLIC_DEVICES=1 von außen erreichen darf."""
    return PUBLIC_DEVICES and (path in PUBLIC_DEVICE_PATHS or path.startswith(PUBLIC_DEVICE_PREFIXES))


def strip_identity(headers: list) -> list:
    """Öffentlicher Eingang: Tailscale-Identität entfernen, in allen Schreibweisen (auch mit _)."""
    out = []
    for k, v in headers:
        norm = k.lower().replace(b"_", b"-")
        if norm.startswith(b"tailscale-user-") or norm == b"tailscale-headers-info":
            continue
        out.append((k, v))
    return out


class AccessMiddleware:
    """Reine ASGI-Middleware, damit Streams (SSE) unverändert durchlaufen."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        scope = dict(scope)
        headers = dict(scope.get("headers") or [])
        entrance = entrance_of(scope, headers)
        if entrance == "public":
            scope["headers"] = strip_identity(scope.get("headers") or [])
            headers = dict(scope["headers"])
        path = scope.get("path", "")
        denied = check_access(path, entrance, headers)
        if denied:
            status, reason = denied
            if status == 403:
                log.warning("403 %s: %s", path[:60], reason)
            return await JSONResponse({"detail": reason}, status_code=status)(scope, receive, send)
        scope["pdc_entrance"] = entrance
        if zone_of(path) != "web":
            return await self.app(scope, receive, send)

        if entrance == "tailnet":
            # check_access hat die Identität schon gegen PDC_ALLOWED_LOGINS geprüft
            login = headers[b"tailscale-user-login"].decode("latin-1").strip().lower()
            secret, row = tailnet_session(login)
        else:
            secret = cookie_parser(headers.get(b"cookie", b"").decode("latin-1")).get(COOKIE.get(entrance, ""))
            gh = github_config()
            if entrance == "public" and not gh and path not in PUBLIC_CLOSED_OPEN:
                # Öffentlich nur GitHub: ohne gültige Zugangsdaten ist der öffentliche Eingang zu.
                return await JSONResponse({"detail": "Not Found"}, status_code=404)(scope, receive, send)
            row = WEB.session(secret, entrance) if secret else None
        scope["pdc_session"] = (secret, row) if row else None

        # Grafik-Assets (Spec 010) behalten ihr „private, no-cache“ mit ETag, alles andere no-store
        own_cache = path.startswith(GFX_PREFIX)

        async def send_web(message):
            if message["type"] == "http.response.start":
                hdrs = message.get("headers", [])
                cache = [(k, v) for k, v in hdrs if k.lower() == b"cache-control"] if own_cache else []
                kept = [(k, v) for k, v in hdrs if k.lower() != b"cache-control"]
                extra = [(k, v) for k, v in WEB_HEADERS if not (cache and k == b"cache-control")]
                message = dict(message, headers=kept + cache + extra)
            await send(message)

        if row and path.startswith(UI) and not may_open(row, "concierge"):
            return await JSONResponse({"detail": "Seite für dieses Konto nicht freigegeben"},
                                      status_code=403)(scope, receive, send_web)
        target = legacy_target(path)
        if target:   # alte Pfade: 308 erhält Methode und Body
            qs = scope.get("query_string", b"").decode("latin-1")
            return await RedirectResponse(target + (f"?{qs}" if qs else ""), status_code=308)(scope, receive, send_web)
        if not row and path in WEB_PAGES and scope.get("method") in ("GET", "HEAD"):
            nxt = "" if path == "/" else f"?next={path}"   # ohne Sitzung: gemeinsame Anmeldeseite (Spec 011)
            return await RedirectResponse(f"/login{nxt}", status_code=302)(scope, receive, send_web)
        if not row and path in WEB_FILES and path not in WEB_OPEN:
            return await JSONResponse({"detail": "Anmeldung nötig"}, status_code=401)(scope, receive, send_web)
        return await self.app(scope, receive, send_web)


# ---------- Hilfsfunktionen ----------

def auth(token: str | None):
    if not hmac.compare_digest((token or "").encode(), TOKEN.encode()):
        raise HTTPException(401, "bad token")


def legacy_token(token: str | None) -> bool:
    return hmac.compare_digest((token or "").encode(), TOKEN.encode())


def require_token(request: Request, x_token: str | None = Header(None)):
    """Geräte-API: gemeinsames Token (Spec 007) bzw. eigener Geräteschlüssel (Spec 023, beim Kartenverteiler geprüft).

    Im Modus karten zählt auch das gemeinsame Token nur noch als Gerät „Playdate (Bestand)“ (sperrbar).
    Ist das Gerät beim Kartenverteiler bekannt, stehen Name und ID im Request-Scope (Spec 025, W3).
    Von außen (Spec 028 B) gilt nur ein Geräteschlüssel pkd_…, nie das gemeinsame Token."""
    public = request.scope.get("pdc_entrance") == "public"
    if public and not (x_token or "").startswith("pkd_"):
        raise HTTPException(401, "bad token")
    if legacy_token(x_token) and KARTEN_MODE != "karten" and not public:
        return
    if x_token and (x_token.startswith("pkd_") or KARTEN_MODE == "karten"):
        info = karten_key_info(x_token)
        if info:
            remember_device(request, info)
            return
    raise HTTPException(401, "bad token")


def remember_device(request: Request, info: dict) -> None:
    """Spec 025 (W3): Herkunftsgerät für die Eingangs-Queue (Name) und den Kartenverteiler (ID)."""
    if info.get("name"):
        request.scope["pdc_geraet"] = cardlib.clean(info["name"], 40)
    if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(info.get("geraet") or "")):
        request.scope["pdc_geraet_id"] = info["geraet"]


# ---------- Kartenverteiler (Spec 023) ----------

_KEY_CACHE: dict[str, tuple[float, dict | None]] = {}


def karten_request(method: str, path: str, headers: dict | None = None, content: bytes | None = None,
                   timeout: float = 10.0):
    """Anfrage an den Rollen-Socket des Kartenverteilers; pocket-server gilt dort als dienst:pocket-server."""
    import httpx  # noqa: PLC0415
    livesperre.guard(KARTEN_SOCKET, "PDC_KARTEN_SOCKET")
    transport = httpx.HTTPTransport(uds=KARTEN_SOCKET)
    with httpx.Client(transport=transport, base_url="http://karten", timeout=timeout) as c:
        return c.request(method, path, headers=headers or {}, content=content)


def karten_key_info(key: str) -> dict | None:
    """Geräteschlüssel gültig? Dann ``{"geraet", "name", "art"}`` aus /v1/intern/pruefen, sonst None.

    Ergebnis höchstens 5 s im Speicher (Sperre wirkt binnen 5 s)."""
    digest = hashlib.sha256(key.encode()).hexdigest()
    hit = _KEY_CACHE.get(digest)
    now = time.time()
    if hit and now - hit[0] < 5:
        return hit[1]
    info = None
    try:
        r = karten_request("POST", "/v1/intern/pruefen", {"Content-Type": "application/json"},
                           json.dumps({"schluessel": key}).encode(), timeout=5)
        if r.status_code == 200:
            info = r.json() if isinstance(r.json(), dict) else {}
    except Exception:  # noqa: BLE001  Kartenverteiler nicht da: nur das gemeinsame Token gilt
        info = None
    if len(_KEY_CACHE) > 256:
        _KEY_CACHE.clear()
    _KEY_CACHE[digest] = (now, info)
    return info


def karten_target(request: Request) -> dict | None:
    """Kopfzeilen für den Kartenverteiler, wenn diese Anfrage dorthin gehört, sonst None (bisheriger Weg)."""
    sess = request.scope.get("pdc_session")
    if sess:
        cookie = request.cookies.get(DEVICE_COOKIE, "")
        if not cookie and KARTEN_MODE != "karten":
            return None
        owner = sess[1]["origin"] != "github" or may_open(sess[1], "broker", OWNER_ONLY_ZONE)
        out = {"X-PKK-Web-Rolle": "eigentuemer" if owner else "gast"}
        if cookie:
            out["X-PKK-Web"] = cookie
        return out
    token = request.headers.get("x-token", "")
    if token.startswith("pkd_") or KARTEN_MODE == "karten":
        return {"X-PKK-Schluessel": token}
    return None


def karten_json(method: str, path: str, headers: dict, content: bytes | None = None) -> Response:
    try:
        r = karten_request(method, path, {**headers, "Content-Type": "application/json"}, content)
    except Exception:  # noqa: BLE001
        raise HTTPException(503, "Kartenverteiler nicht erreichbar") from None
    fmt = r.headers.get("x-pdc-format")   # Spec 042: Antwortkopf der Formatweiche durchreichen
    return Response(r.content, status_code=r.status_code, media_type="application/json",
                    headers={"X-PDC-Format": fmt} if fmt == TILES else None)


# ---------- Formatweiche Tile-Raster (Spec 042, contracts/tile-raster.md § 3) ----------

TILES = "tiles-1"
DEFAULT_TILE_PROFILE = "playdate-400x240"
_RASTER_CACHE: OrderedDict[tuple[int, str], dict] = OrderedDict()
_RASTER_LOCK = threading.Lock()
RASTER_CACHE = 512


def wire_format(request: Request) -> str:
    """``tiles-1``, wenn der Client ``X-PDC-Format: tiles-1`` (bzw. ``?format=tiles-1``) schickt, sonst ``alt``."""
    value = request.headers.get("x-pdc-format") or request.query_params.get("format") or ""
    return TILES if value.strip().lower() == TILES else "alt"


def tile_headers(request: Request, target: dict) -> dict:
    """Kopfzeilen für den Kartenverteiler um Format und gewünschtes Profil ergänzen (nur mit ``tiles-1``)."""
    if wire_format(request) != TILES:
        return target
    out = {**target, "X-PDC-Format": TILES}
    profil = (request.headers.get("x-pdc-profil") or "")[:40]
    if profil:
        out["X-PDC-Profil"] = profil
    return out


def tile_profile(request: Request) -> str:
    import tileraster  # noqa: PLC0415
    wanted = (request.headers.get("x-pdc-profil") or "").strip()
    return wanted if wanted in tileraster.PROFILES else DEFAULT_TILE_PROFILE


def envelope(row, profil: str) -> dict:
    """Hülle ``{id, key, job?, ansicht, r}`` einer Karte aus der Datenbank; LRU je ``(seq, profil)``."""
    tag = (int(row["seq"]), profil)
    with _RASTER_LOCK:
        hit = _RASTER_CACHE.get(tag)
        if hit is not None:
            _RASTER_CACHE.move_to_end(tag)
            return dict(hit)
    import tileraster  # noqa: PLC0415
    card = json.loads(row["body"])
    out = {"id": row["seq"], "key": card.get("key") or ""}
    if row["job"]:
        out["job"] = row["job"]
    out["ansicht"] = tileraster.ansicht(card)
    out["r"] = tileraster.to_wire(tileraster.render(card, profil))
    with _RASTER_LOCK:
        _RASTER_CACHE[tag] = out
        while len(_RASTER_CACHE) > RASTER_CACHE:
            _RASTER_CACHE.popitem(last=False)
    return dict(out)


def same_origin(request: Request) -> bool:
    """CSRF: Sec-Fetch-Site und Origin, falls vorhanden, müssen zur eigenen Adresse passen."""
    site = request.headers.get("sec-fetch-site")
    if site is not None and site != "same-origin":
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return True
    parts = urlsplit(origin)
    default = {"https": 443, "http": 80}.get(parts.scheme)
    netloc = (parts.hostname or "") + (f":{parts.port}" if parts.port and parts.port != default else "")
    host = (request.headers.get("host") or "").lower()
    if default and host.endswith(f":{default}"):
        host = host[: -len(f":{default}")]
    return bool(parts.hostname) and netloc.lower() == host


def require_session(request: Request):
    """Web-UI: gültige Sitzung; verändernde Anfragen zusätzlich mit CSRF-Token und eigener Herkunft."""
    sess = request.scope.get("pdc_session")
    if not sess:
        raise HTTPException(401, "Anmeldung nötig")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        token = request.headers.get("x-pdc-csrf") or ""
        if not same_origin(request) or not hmac.compare_digest(token.encode(), WEB.csrf_for(sess[0]).encode()):
            raise HTTPException(403, "Herkunft abgelehnt")


def safe_id(rec_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", rec_id or ""):
        raise HTTPException(400, "bad id")
    return rec_id


def set_status(job: str, status: str):
    q("UPDATE jobs SET status=? WHERE id=?", (status, job))


def set_origin(job: str, origin: str) -> None:
    """Spec 051: Herkunftsgerät eines Auftrags festhalten (nur beim ersten Mal)."""
    if origin:
        q("UPDATE jobs SET herkunft=? WHERE id=? AND COALESCE(herkunft,'')=''", (cardlib.clean(origin, 40), job))


# Spec 051: Bestandsweg. Karten eines Auftrags nur an dieselbe Herkunft, Karten ohne Auftrag oder Herkunft
# (Tageskarte, Altbestand, Concierge ohne Job) an alle.
OWN_CARDS = ("SELECT c.seq, c.job, c.body, c.ts FROM cards c LEFT JOIN jobs j ON j.id=c.job "
             "WHERE c.seq>? AND (COALESCE(j.herkunft,'')='' OR j.herkunft=?) ORDER BY c.seq LIMIT ?")


def emit(job: str, card: dict, mirror: bool = True, ziel: str = ""):
    q("INSERT INTO cards (job, body, ts) VALUES (?,?,?)", (job, json.dumps(card, ensure_ascii=False), time.time()))
    if mirror and os.path.exists(KARTEN_SOCKET):
        threading.Thread(target=karten_mirror, args=(job, card, ziel), daemon=True).start()


def karten_mirror(job: str, card: dict, ziel: str = "") -> None:
    """Eigene Karten des Servers (Status, Fehler, Erinnerung) auch an den Kartenverteiler (Spec 023), Quelle
    dienst:pocket-server; Karten von pocket-card liefert pocket-card selbst (mit der Identität der Rolle).
    ``ziel``: nur an dieses Gerät (Spec 025, Quittung an das Herkunftsgerät)."""
    ok_id = re.compile(r"[A-Za-z0-9_-]{1,40}")
    params = [f"job={job}"] if ok_id.fullmatch(job or "") else []
    if ziel and ok_id.fullmatch(ziel):
        params.append(f"an_geraet={ziel}")
    try:
        karten_request("POST", "/v1/karten" + (f"?{'&'.join(params)}" if params else ""),
                       {"Content-Type": "application/json"}, json.dumps(card, ensure_ascii=False).encode(), timeout=10)
    except Exception as e:  # noqa: BLE001  der bisherige Weg bleibt davon unberührt
        log.info("Kartenverteiler nicht erreichbar (%s)", type(e).__name__)


def status_card(title: str, line: str, kind: str = "status", choices=None) -> dict:
    card = {"v": 1, "title": cardlib.clean(title, 30), "kind": kind,
            "elements": [{"t": "text", "s": cardlib.clean(line, 120) or "…"}]}
    if choices:
        card["choices"] = choices
    return card


def error_card(title: str, line: str) -> dict:
    return status_card(title, line, "error", [{"label": "Nochmal", "value": "again"}])


def card_out(row) -> dict:
    c = json.loads(row["body"])
    c.update({"id": row["seq"], "job": row["job"], "ts": int(row["ts"])})
    return c


def get_card(seq) -> dict | None:
    try:
        rows = q("SELECT seq, job, body, ts FROM cards WHERE seq=?", (int(seq),))
    except (TypeError, ValueError):
        return None
    return card_out(rows[0]) if rows else None


# ---------- Audio ----------

def raw_to_wav(raw: Path, wav: Path, rate: int, fmt: str = "u8", signed: bool = False):
    """Rohdaten → 16 Bit signed WAV. fmt: u8 (Playdate, signed optional), s16le (Browser) oder
    opus (Playdate ab 0.7, Container PDOP, Spec 049; Rate steht in der Datei, ``rate`` zählt nicht)."""
    if fmt == "opus":
        opusdec.to_wav(raw, wav)
        return
    data = raw.read_bytes()
    if fmt == "s16le":
        frames = data[: len(data) - len(data) % 2]
    else:
        out = bytearray()
        for b in data:
            v = ((b - 256 if b > 127 else b) if signed else (b - 128)) << 8
            out += v.to_bytes(2, "little", signed=True)
        frames = bytes(out)
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)


def assemble(rec_id: str, rate: int, fmt: str = "u8", signed: bool = False) -> Path:
    rdir = DATA / "rec" / rec_id
    chunks = sorted(rdir.glob("*.chunk"), key=lambda p: int(p.stem))
    raw = rdir / "audio.raw"
    with raw.open("wb") as f:
        for c in chunks:
            f.write(c.read_bytes())
    wav = rdir / "audio.wav"
    raw_to_wav(raw, wav, rate, fmt, signed)
    return wav


def finish_recording(rec_id: str, rate: int, fmt: str = "u8", signed: bool = False):
    try:
        wav = assemble(rec_id, rate, fmt, signed)
    except (OSError, ValueError, opusdec.OpusUnavailable) as e:
        log.error("Aufnahme %s nicht lesbar: %s %s", rec_id, type(e).__name__, e)
        emit(rec_id, error_card("Aufnahme", "Aufnahme nicht lesbar"))
        set_status(rec_id, "error")
        return
    try:
        text = stt.transcribe(wav)
    except stt.SttNotConfigured as e:
        emit(rec_id, error_card("Keine Spracherkennung", f"{e}. Bitte Texteingabe nutzen."))
        set_status(rec_id, "error")
        return
    except stt.SttError as e:
        emit(rec_id, error_card("Transkription", str(e)))
        set_status(rec_id, "error")
        return
    except Exception as e:  # noqa: BLE001  nie Details eines fremden Dienstes auf die Karte
        log.error("Transkription fehlgeschlagen: %s", type(e).__name__)
        emit(rec_id, error_card("Transkription", "Transkription fehlgeschlagen"))
        set_status(rec_id, "error")
        return
    if not text:
        emit(rec_id, error_card("Nichts verstanden", "Bitte nochmal sprechen."))
        set_status(rec_id, "error")
        return
    emit(rec_id, status_card("Verstanden", text))
    enqueue(rec_id, "voice", text)


# ---------- Eingangs-Queue (Spec 024) ----------

EINGANG_ART = {"text": "text", "voice": "sprache", "interaction": "interaktion"}
_TRANSCRIBING: set[str] = set()
_TRANSCRIBING_LOCK = threading.Lock()


def device_of(request: Request) -> str:
    """Herkunftsgerät für die Queue: vom Kartenverteiler gesetzt (Spec 025, W3), sonst Web-UI oder Gerät."""
    return str(request.scope.get("pdc_geraet") or ("web" if request.url.path.startswith(API_PREFIX) else "geraet"))


def device_id_of(request: Request) -> str:
    """Geräte-ID beim Kartenverteiler (Spec 025) oder leer (dann gehen Quittungen nur an Bestandsgeräte, Spec 051).

    Browser mit Gerätecookie: einmal beim Kartenverteiler nachschlagen (5 s Zwischenspeicher)."""
    if "pdc_geraet_id" not in request.scope and request.scope.get("pdc_session"):
        cookie = request.cookies.get(DEVICE_COOKIE, "")
        info = karten_key_info(cookie) if cookie and os.path.exists(KARTEN_SOCKET) else None
        if info:
            remember_device(request, info)
    return str(request.scope.get("pdc_geraet_id") or "")


def submit_input(job_id: str, kind: str, text: str, meta: dict | None = None, geraet: str = "",
                 nachtrag: bool = False, audio: str = "", geraet_id: str = "") -> dict | None:
    """Einzige Stelle, an der pocket-server Eingaben anlegt (Spec 024, Wunsch W2 an Spec 023).

    Modus queue: ablegen in der Eingangs-Queue, Quittung zurück; der Job in pdc.db bekommt nur den Zustand
    „eingang“ (Idempotenz, /rec-Status). Sonst und als Rückfall, wenn die Queue nicht erreichbar ist: Job und
    pocket-inbox wie bisher (None)."""
    if eingang_client.mode() == "queue":
        entry = {"id": job_id, "art": "nachtrag" if nachtrag else EINGANG_ART[kind], "geraet": geraet,
                 "meta": {k: v for k, v in (meta or {}).items() if v is not None}}
        if geraet_id:
            entry["geraet_id"] = geraet_id
        if text:
            entry["text"] = text
        if audio:
            entry["audio"] = audio
        try:
            out = eingang_client.submit(entry)
        except eingang_client.Unreachable as e:
            log.warning("eingang: nicht erreichbar (%s), heutiger Weg für %s", e, job_id)
        else:
            q("INSERT OR IGNORE INTO jobs (id, kind, input, status, created, meta) VALUES (?,?,?,?,?,?)",
              (job_id, kind, text, "eingang", time.time(), json.dumps(meta or {}, ensure_ascii=False)))
            q("UPDATE jobs SET status='eingang' WHERE id=?", (job_id,))
            set_origin(job_id, geraet)
            return out
    if kind == "voice" and not text:
        return None
    enqueue(job_id, kind, text, meta)
    set_origin(job_id, geraet)
    return None


def receipt(out: dict) -> dict:
    return {k: out[k] for k in ("id", "zustand", "warnung") if k in out}


def ack_card(job_id: str, text: str, out: dict, line: str = "wird eingeordnet …") -> dict:
    """Sofortige Quittung „Abgelegt“; die Triage ersetzt sie (gleicher Schlüssel)."""
    first = ("Geheimnis erkannt und maskiert: bitte über den Broker hinterlegen." if out.get("warnung")
             else (text or "Aufnahme")[:80])
    return {"v": 1, "title": "Abgelegt", "kind": "status", "key": f"eingang-{job_id}", "topic": "eingang",
            "elements": [{"t": "text", "s": cardlib.clean(first, 120) or "…"}, {"t": "text", "s": line}]}


def transcribe_for_queue(rec_id: str) -> None:
    """Sprache im Modus queue: transkribieren und das Ergebnis an die Queue melden (auch nach Neustart)."""
    with _TRANSCRIBING_LOCK:
        if rec_id in _TRANSCRIBING:
            return
        _TRANSCRIBING.add(rec_id)
    try:
        rdir = DATA / "rec" / rec_id
        try:
            meta = json.loads((rdir / "meta.json").read_text())
            wav = assemble(rec_id, int(meta.get("rate", 8820)), meta.get("format", "u8"), bool(meta.get("signed")))
        except (OSError, ValueError, opusdec.OpusUnavailable) as e:
            log.error("Aufnahme %s nicht lesbar: %s", rec_id, type(e).__name__)
            eingang_client.transcript(rec_id, error="Aufnahme nicht lesbar", final=True)
            emit(rec_id, error_card("Aufnahme", "Aufnahme nicht lesbar"))
            return
        try:
            text = stt.transcribe(wav)
        except stt.SttNotConfigured as e:
            eingang_client.transcript(rec_id, error=str(e), final=True)
            emit(rec_id, error_card("Keine Spracherkennung", f"{e}. Bitte Texteingabe nutzen."))
            return
        except Exception as e:  # noqa: BLE001  nie Details eines fremden Dienstes auf die Karte
            reason = str(e) if isinstance(e, stt.SttError) else "Transkription fehlgeschlagen"
            log.error("Transkription %s fehlgeschlagen: %s", rec_id, type(e).__name__)
            # Dauerhafte Fehler (HTTP 4xx außer 429, z. B. 402 ohne Guthaben, 401 falscher Key) sofort als Fehler
            # in der Queue; vorübergehende (Netz, 5xx, 429, Tresor) bis zu PQE_MAX_VERSUCHE automatisch.
            final = bool(re.search(r"HTTP 4(?!29)\d\d", reason))
            out = eingang_client.transcript(rec_id, error=reason, final=final)
            key = {"key": f"eingang-{rec_id}", "topic": "eingang"}
            if out.get("zustand") == "error":
                emit(rec_id, {**status_card("Transkription", reason, "error"), **key,
                              "elements": [{"t": "text", "s": cardlib.clean(reason, 120)},
                                           {"t": "text", "s": "Aufnahme bleibt in der Eingangs-Queue; erneut über "
                                                              "„wieder einreihen“ auf /eingang/."}]})
            else:
                emit(rec_id, {**status_card("Transkription wiederholt", f"{reason}. Neuer Versuch in 2 Minuten."),
                              **key})
            return
        if not text:
            eingang_client.transcript(rec_id, error="nichts verstanden", final=True)
            emit(rec_id, error_card("Nichts verstanden", "Bitte nochmal sprechen."))
            return
        eingang_client.transcript(rec_id, text=text)
        emit(rec_id, {**status_card("Verstanden", text), "key": f"eingang-{rec_id}", "topic": "eingang"})
    except eingang_client.Unreachable as e:
        log.warning("eingang: Transkript %s nicht gemeldet (%s), später erneut", rec_id, e)
    finally:
        with _TRANSCRIBING_LOCK:
            _TRANSCRIBING.discard(rec_id)


def resume_transcriptions() -> int:
    """Wiederaufnahme (Modus queue): Aufnahmen, die länger als 2 Minuten in „received“ stehen, erneut."""
    try:
        todo = eingang_client.open_audio(120)
    except eingang_client.Unreachable:
        return 0
    n = 0
    for e in todo:
        rec_id = str(e.get("id") or "")
        if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", rec_id) and (DATA / "rec" / rec_id / "meta.json").exists():
            threading.Thread(target=transcribe_for_queue, args=(rec_id,), daemon=True).start()
            n += 1
    return n


# ---------- Agent ----------

KIND_LABEL = {"text": "Text", "voice": "Sprache", "interaction": "Interaktion"}


def concierge_task(job_id: str, kind: str, text: str, reply: bool = True) -> str:
    if not reply:
        return (f"Eingabe vom Gerät „{DEVICE}“ (Job {job_id}, {KIND_LABEL.get(kind, kind)}):\n\n{text}\n\n"
                "Keine Karte nötig: Die Bestätigung hat der Server schon geschickt.\n")
    return (
        f"Eingabe vom Gerät „{DEVICE}“ (Job {job_id}, {KIND_LABEL.get(kind, kind)}):\n\n"
        f"{text}\n\n"
        "Antworte mit Karten für das Gerät (Karten-DSL v1, docs/karten-dsl.md):\n"
        f"  pocket-card --job {job_id} <<'EOF'\n"
        '  {"v":1,"title":"…","kind":"result","elements":[{"t":"text","s":"…"}],'
        '"choices":[{"label":"…","value":"…"}]}\n'
        "  EOF\n"
        f'Kurz: pocket-card --job {job_id} --text "Antwort". Bitte immer antworten, auch wenn nur quittiert wird.\n'
    )


def handoff_concierge(job, reply: bool = True) -> None:
    """Legt den Auftrag per pocket-inbox in die Inbox des Concierge. Ruft kein claude auf."""
    body = concierge_task(job["id"], job["kind"], job["input"], reply)
    cmd = INBOX_CMD + ["--to", CONCIERGE_ROLE, "--from", DEVICE, "-"]
    try:
        r = subprocess.run(cmd, input=body, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("pocket-inbox nicht nutzbar: %s", type(e).__name__)
        raise RuntimeError("Concierge nicht erreichbar") from None
    if r.returncode != 0:
        log.error("pocket-inbox Code %s: %s", r.returncode, (r.stderr or "")[-200:])
        raise RuntimeError("Concierge nicht erreichbar")


def echo_agent(job) -> list[dict]:
    meta = json.loads(job["meta"] or "{}") if "meta" in job.keys() else {}
    if job["kind"] == "interaction":
        card = get_card(meta.get("card")) if meta.get("card") is not None else None
        action = meta.get("action", "choose")
        if card and action in ("check", "uncheck"):
            for e in card.get("elements", []):
                if e.get("t") == "checklist":
                    for it in e.get("items", []):
                        if it.get("id") == meta.get("item"):
                            it["done"] = action == "check"
            day = card.get("day") if isinstance(card.get("day"), dict) else {}
            for it in day.get("todos", []):   # Tageskarte (Spec 013)
                if isinstance(it, dict) and it.get("id") == meta.get("item"):
                    it["done"] = action == "check"
            for k in ("id", "job", "ts"):
                card.pop(k, None)
            return [card]
        return [{"v": 1, "title": "Gewählt", "kind": "result",
                 "elements": [{"t": "icon", "tile": 2}, {"t": "text", "s": f"Wert: *{meta.get('value', '')}*"}],
                 "choices": [{"label": "OK", "value": "ok"}]}]
    text = job["input"]
    return [{"v": 1, "title": "Echo", "kind": "result", "key": "echo", "topic": "test",
             "elements": [{"t": "icon", "tile": 2}, {"t": "text", "s": "Du hast gesagt:"},
                          {"t": "text", "s": f"*{text[:80]}*"},
                          {"t": "checklist", "items": [{"id": "1", "s": text[:40] or "Eintrag", "done": False},
                                                       {"id": "2", "s": "Beispiel abhaken", "done": False}]}],
             "choices": [{"label": "Erinnere mich morgen", "value": "remind-tomorrow"},
                         {"label": "Erledigt", "value": "done"}, {"label": "Später", "value": "later"}]}]


def claude_agent(prompt: str) -> list[dict]:
    system = Path(AGENT_PROMPT).read_text(encoding="utf-8") if Path(AGENT_PROMPT).exists() else ""
    cmd = ["claude", "-p", prompt, "--output-format", "json"]
    if system:
        cmd += ["--append-system-prompt", system]
    session = q("SELECT v FROM state WHERE k='session'")
    if session:
        cmd += ["--resume", session[0]["v"]]
    r = subprocess.run(cmd, cwd=AGENT_DIR, capture_output=True, text=True, timeout=3600)
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        return [error_card("Agent-Fehler", "Keine lesbare Antwort vom Agenten")]
    if out.get("session_id"):
        q("INSERT OR REPLACE INTO state VALUES ('session', ?)", (out["session_id"],))
    text = out.get("result", "") or ""
    lines = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("CARD:")]
    if lines:
        result = []
        for ln in lines:
            result += cardlib.parse_payload(ln)[0]
        return result[: cardlib.MAX_CARDS]
    return cardlib.parse_payload(text)[0]


# ---------- Erinnerungen (Spec 009) ----------

REMIND_VALUE = re.compile(r"remind:(r[0-9]{1,9}):([0-9]{1,9}):(done|1h|tomorrow)")
REMIND_KEY = re.compile(r"remind-(r[0-9]{1,9})")
REMIND_LABEL = {"done": "Erledigt", "1h": "In 1 Stunde", "tomorrow": "Morgen"}


def run_remind(*args: str) -> tuple[int, str]:
    """pocket-remind ohne Shell aufrufen. (Exit-Code, erste Ausgabezeile); -1, wenn nicht nutzbar."""
    try:
        r = subprocess.run(REMIND_CMD + list(args), capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("pocket-remind nicht nutzbar: %s", type(e).__name__)
        return -1, ""
    lines = (r.stdout or "").strip().splitlines()
    return r.returncode, lines[0] if lines else ""


def answer_reminder(job: str, value: str) -> str:
    """Antwort auf eine Erinnerungskarte ohne Modell ausführen; Bestätigung ersetzt die Karte (gleicher key)."""
    rid, _n, action = REMIND_VALUE.fullmatch(value).groups()
    code, line = run_remind("answer", value)
    if code == 0:
        result, text, icon = "ok", line or "Erledigt.", 2
    elif code == 3:
        result, text, icon = "stale", "Erinnerung gibt es nicht mehr", 1
        log.info("Antwort auf Erinnerung %s (%s) ignoriert: nicht mehr aktuell", rid, action)
    else:
        result, text, icon = "error", "Erinnerung gerade nicht änderbar", 3
        log.warning("Antwort auf Erinnerung %s (%s) fehlgeschlagen: Code %s", rid, action, code)
    emit(job, {"v": 1, "title": "Erinnerung", "kind": "status", "key": f"remind-{rid}", "topic": "erinnerung",
               "elements": [{"t": "icon", "tile": icon}, {"t": "text", "s": cardlib.clean(text, cardlib.MAX_TEXT)}]})
    return result


def ack_reminders(job_id: str, sent: list[dict]) -> None:
    """Karte des Concierge mit Schlüssel remind-<id>: Erinnerung gilt als übernommen (keine Rückfallkarte)."""
    if job_id.startswith("remind-"):
        return   # Rückfallkarte des Timers selbst
    for rid in sorted({m.group(1) for c in sent if (m := REMIND_KEY.fullmatch(c.get("key") or ""))}):
        code, _ = run_remind("ack", rid)
        if code != 0:
            log.warning("Erinnerung %s nicht quittiert: Code %s", rid, code)


def process_next() -> bool:
    """Bearbeitet den ältesten wartenden Job. False, wenn keiner da war."""
    rows = q("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1")
    if not rows:
        return False
    job = rows[0]
    set_status(job["id"], "running")
    remind = json.loads(job["meta"] or "{}").get("remind")
    try:
        if remind:
            # Erinnerungs-Antwort ist schon ausgeführt; der Concierge zieht nur todos.md nach.
            if AGENT == "concierge":
                handoff_concierge(job, reply=False)
            set_status(job["id"], "done")
            return True
        if AGENT == "concierge":
            emit(job["id"], status_card("An Concierge übergeben", job["input"][:80]))
            handoff_concierge(job)
            q("UPDATE jobs SET status='waiting' WHERE id=? AND status='running'", (job["id"],))
            return True
        emit(job["id"], status_card("Arbeite daran", job["input"][:80]))
        result = echo_agent(job) if AGENT == "echo" else claude_agent(job["input"])
        for c in result:
            for v in cardlib.parse_payload(json.dumps(c), job["id"])[0]:
                emit(job["id"], v)
        set_status(job["id"], "done")
    except RuntimeError as e:
        emit(job["id"], error_card("Fehler", str(e)))
        set_status(job["id"], "error")
    except Exception as e:  # noqa: BLE001
        log.exception("Job %s fehlgeschlagen", job["id"])
        emit(job["id"], error_card("Fehler", type(e).__name__))
        set_status(job["id"], "error")
    return True


def worker():
    q("UPDATE jobs SET status='queued' WHERE status='running'")  # nach Neustart fortsetzen
    last_resume = 0.0
    while True:
        try:
            if eingang_client.mode() == "queue" and time.time() - last_resume > 60:
                last_resume = time.time()
                resume_transcriptions()
            if process_next():
                continue
        except Exception:  # noqa: BLE001
            log.exception("Worker")
        wakeup.wait(5)
        wakeup.clear()


def enqueue(job_id: str, kind: str, text: str, meta: dict | None = None):
    # Spec 051: vorhandene Zeile (Aufnahme) aktualisieren, damit ihre Herkunft bleibt
    q("INSERT INTO jobs (id, kind, input, status, created, meta) VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
      "kind=excluded.kind, input=excluded.input, status=excluded.status, created=excluded.created, meta=excluded.meta",
      (job_id, kind, text, "queued", time.time(), json.dumps(meta or {}, ensure_ascii=False)))
    wakeup.set()


@contextlib.asynccontextmanager
async def lifespan(_app):
    if not ALLOWED_LOGINS:
        log.warning("Zugang gesperrt: PDC_ALLOWED_LOGINS ist leer. Über tailscale serve gibt es nur 403.")
    if TOKEN in ("change-me", "bitte-aendern"):
        log.warning("PDC_TOKEN ist ein Beispielwert. Bitte ein eigenes Token setzen.")
    if OLD_LOGIN_SETTINGS:
        log.warning("%s ignoriert: Das Web-Passwort entfällt (Tailnet über Tailscale, öffentlich nur GitHub)",
                    ", ".join(OLD_LOGIN_SETTINGS))
    if not github_config():
        log.warning("Öffentlicher Eingang zu, GitHub-Anmeldung nicht eingerichtet: %s", GITHUB.problem)
    if AGENT == "concierge" and not CARD_TOKEN:
        log.warning("PDC_CARD_TOKEN fehlt: pocket-card kann keine Karten liefern.")
    if WORKER:
        threading.Thread(target=worker, daemon=True).start()
    yield


app = FastAPI(title="pocket-concierge-poc", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(AccessMiddleware)
api = APIRouter()   # Endpunkte für Geräte (X-Token) und Web-UI (/concierge/api, Sitzung); unten zweimal eingebunden


# ---------- API ----------

@app.get("/health")
def health():
    return {"ok": True, "agent": AGENT, "stt": stt.provider(), "stt_route": stt.route(), "opus": opusdec.available(),
            "access": "open" if ALLOWED_LOGINS else "closed",
            "web": {**WEB.stats(), "public": bool(PUBLIC_PORT), "tailnet": "tailscale", "emergency": True,
                    "github": {"active": bool(github_config()), "ready": github_ready(),
                               "problem": "" if github_ready() else GITHUB.problem, "logins": WEB.github_logins(),
                               "probed": int(WEB.probed())}}}


@api.put("/rec/probe")
async def rec_probe_up(req: Request):
    """Spec 048: Netztest des Playdate. Liest den Körper (höchstens CHUNK_MAX) und verwirft ihn; nichts wird
    gespeichert. Nur mit Geräteschlüssel wie die übrige Geräte-API, vor ``/rec/{rec_id}`` registriert."""
    n = 0
    async for part in req.stream():
        n += len(part)
        if n > CHUNK_MAX:
            raise HTTPException(413)
    return {"ok": True, "bytes": n}


@api.get("/rec/probe")
def rec_probe_down(n: int = 65536):
    """Spec 048: Netztest herunter, ``n`` Null-Bytes (0 bis CHUNK_MAX)."""
    if not 0 <= n <= CHUNK_MAX:
        raise HTTPException(400, "bad n")
    return Response(bytes(n), media_type="application/octet-stream", headers={"Cache-Control": "no-store"})


@api.put("/rec/{rec_id}/chunk/{n}")
async def put_chunk(rec_id: str, n: int, req: Request):
    rec_id = safe_id(rec_id)
    body = await req.body()
    if len(body) > CHUNK_MAX or n < 0 or n > 10000:
        raise HTTPException(413)
    row = q("SELECT status FROM jobs WHERE id=?", (rec_id,))
    if row and row[0]["status"] != "uploading":
        # Spec 028: Aufnahme schon abgeschlossen (z. B. Antwort auf done ging verloren, Client sendet aus dem
        # Puffer erneut): nichts mehr schreiben, Client kann den Eintrag löschen
        return {"ok": True, "n": n, "already": row[0]["status"]}
    rdir = DATA / "rec" / rec_id
    rdir.mkdir(exist_ok=True)
    (rdir / f"{n}.chunk").write_bytes(body)  # idempotent: gleicher Chunk überschreibt sich selbst
    q("INSERT OR IGNORE INTO jobs (id, kind, input, status, created) VALUES (?,?,?,?,?)",
      (rec_id, "voice", "", "uploading", time.time()))
    return {"ok": True, "n": n}


@api.get("/rec/{rec_id}")
def get_rec(rec_id: str):
    rdir = DATA / "rec" / safe_id(rec_id)
    have = sorted(int(p.stem) for p in rdir.glob("*.chunk")) if rdir.exists() else []
    row = q("SELECT status FROM jobs WHERE id=?", (rec_id,))
    return {"have": have, "status": row[0]["status"] if row else None}


def client_diag(raw) -> dict:
    """Diagnose des Geräts zur Aufnahme (R1: Abtastrate, AudioContext-Zustand, gehaltene/erhaltene ms); nur kleine Werte.

    Schlüssel: Kleinbuchstaben, ab Spec 048 auch Ziffern nach dem ersten Zeichen (Netztest ``http8``, ``tcp128``)."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in list(raw.items())[:8]:
        if not (isinstance(k, str) and re.fullmatch(r"[a-z_][a-z0-9_]{0,15}", k)):
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            continue
        out[k] = v if not isinstance(v, str) else re.sub(r"[^A-Za-z0-9 ._-]", "", v)[:16]
    return out


@api.post("/rec/diag")
async def rec_diag(req: Request):
    """Fix R1-Diktat 03.12.: Diagnose eines gescheiterten Diktat-Starts (Stufe, Zeiten, AudioContext-Zustand,
    Fehlername), bereinigt wie ``client_diag``; nur ins Journal, ohne Ton und ohne Inhalt."""
    try:
        raw = json.loads((await req.body())[:2048] or b"{}")
    except ValueError:
        raise HTTPException(400, "bad diag") from None
    diag = client_diag(raw)
    # Spec 048: Netztest und Upload-Fehler des Playdate laufen über denselben Weg
    label = "Netz-Diagnose" if diag.get("why") in ("netztest", "netztest2", "netztest_c", "upload_fail") else "Diktat-Diagnose"
    log.info("%s von %s: %s", label, device_id_of(req) or device_of(req), json.dumps(diag, sort_keys=True))
    return {"ok": True}


@api.post("/rec/{rec_id}/done")
async def rec_done(rec_id: str, req: Request):
    rec_id = safe_id(rec_id)
    try:
        meta = json.loads((await req.body()) or b"{}")
        rate = int(meta.get("rate", 8820))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(400, "bad meta") from None
    fmt = meta.get("format", "u8")
    if fmt not in ("u8", "s16le", "opus") or not 4000 <= rate <= 48000:
        raise HTTPException(400, "bad format")
    if fmt == "opus" and not opusdec.available():
        # Spec 049: ohne libopus keine Transkription. 415 statt Annahme: Das Gerät behält die Aufnahme
        # im Puffer und versucht es später wieder (nach apt install libopus0 bzw. sudo pocket-update).
        log.error("Aufnahme %s: Opus, aber %s", rec_id, opusdec.problem())
        raise HTTPException(415, "opus decoder missing (libopus0)")
    expected = meta.get("chunks")
    client = client_diag(meta.get("client"))
    chunks = list((DATA / "rec" / rec_id).glob("*.chunk"))
    if client:
        # Spec 049: die Größe misst der Server selbst (das Gerät schickt kb nicht mehr, dafür codec)
        kb = sum(p.stat().st_size for p in chunks) // 1024
        log.info("Aufnahme %s: Gerät meldet %s, %d KB", rec_id, client, kb)
    have = len(chunks)
    if expected is not None and have != int(expected):
        raise HTTPException(409, f"have {have} of {expected}")
    row = q("SELECT status FROM jobs WHERE id=?", (rec_id,))
    if not row:
        raise HTTPException(404, "unknown recording")
    if row[0]["status"] != "uploading":
        return {"ok": True, "already": row[0]["status"]}  # doppeltes done ignorieren
    set_origin(rec_id, device_of(req))   # Spec 051: Quittung und Antworten nur an dieses Gerät (Bestandsweg)
    if eingang_client.mode() == "queue":
        # Spec 024: erst ablegen und quittieren, dann transkribieren (Ergebnis geht an die Queue)
        rdir = DATA / "rec" / rec_id
        (rdir / "meta.json").write_text(json.dumps({"rate": rate, "format": fmt, "signed": bool(meta.get("signed")),
                                                    **({"client": client} if client else {})}))
        geraet_id = await run_in_threadpool(device_id_of, req)
        out = await run_in_threadpool(submit_input, rec_id, "voice", "", None, device_of(req), False,
                                      str(rdir / "audio.wav"), geraet_id)
        if out is not None:
            emit(rec_id, ack_card(rec_id, "", out, "wird transkribiert …"), ziel=geraet_id)
            threading.Thread(target=transcribe_for_queue, args=(rec_id,), daemon=True).start()
            return {"ok": True, "eingang": receipt(out)}
    set_status(rec_id, "transcribing")
    threading.Thread(target=finish_recording, args=(rec_id, rate, fmt, bool(meta.get("signed"))), daemon=True).start()
    return {"ok": True}


@api.post("/task-text")
async def task_text(req: Request):
    text = (await req.body()).decode("utf-8", "replace").strip()[:2000]
    if not text:
        raise HTTPException(400, "empty")
    job = uuid.uuid4().hex[:12]
    geraet_id = await run_in_threadpool(device_id_of, req)
    out = await run_in_threadpool(submit_input, job, "text", text, None, device_of(req), geraet_id=geraet_id)
    if out is None:
        return {"job": job}
    emit(job, ack_card(job, text, out), ziel=geraet_id)
    return {"job": job, "eingang": receipt(out)}


def interaction_text(data: dict, card: dict | None) -> str:
    action = data.get("action", "choose")
    value = cardlib.clean(data.get("value", ""), 64)
    item_id = cardlib.clean(data.get("item", ""), 64)
    seq = data.get("card")
    if seq is not None and card is None:
        ref = f"Karte {cardlib.clean(seq, 12)} (nicht mehr vorhanden)"
    elif card:
        parts = [f"Karte {card['id']}"]
        if card.get("key"):
            parts.append(f"Schlüssel {card['key']}")
        if card.get("topic"):
            parts.append(f"Thema {card['topic']}")
        ref = f"Karte „{card.get('title', '')}“ ({', '.join(parts)})"
    else:
        ref = "ohne Kartenbezug"
    if action in ("check", "uncheck"):
        label = item_id
        for e in (card or {}).get("elements", []):
            for it in e.get("items", []) if e.get("t") == "checklist" else []:
                if it.get("id") == item_id:
                    label = f"„{it.get('s', '')}“ ({item_id})"
        verb = "abgehakt" if action == "check" else "wieder geöffnet"
        return f"Interaktion auf {ref}: Eintrag {label} {verb}."
    label = value
    for ch in (card or {}).get("choices", []):
        if ch.get("value") == value:
            label = f"„{ch.get('label', '')}“ (Wert {value})"
    return f"Interaktion auf {ref}: Auswahl {label}."


@api.post("/interaction")
async def interaction(req: Request):
    target = karten_target(req)
    if target is not None:
        return await run_in_threadpool(karten_json, "POST", "/v1/geraet/interaktion", target, await req.body())
    try:
        data = json.loads(await req.body())
        assert isinstance(data, dict)
    except (ValueError, AssertionError):
        raise HTTPException(400, "bad json") from None
    if data.get("action") == "close":
        # Spec 045: Fenster weggeklickt. Der Bestandsweg merkt sich nichts je Gerät; nichts an Queue oder Concierge
        return {"geschlossen": True}
    card = get_card(data.get("card")) if data.get("card") is not None else None
    if data.get("card") is not None and card is None and not q("SELECT 1 FROM jobs WHERE id=?",
                                                                 (str(data.get("id") or ""),)):
        # Spec 044: Karte gibt es nicht (mehr): nichts an Queue oder Concierge, das Gerät verwirft sie
        raise HTTPException(410, "Karte gibt es nicht mehr")
    data["geraet_id"] = await run_in_threadpool(device_id_of, req)
    data["geraet"] = device_of(req)
    return await handle_interaction(data, card)


@app.post("/internal/karten/interaktion")
async def internal_karten_interaction(req: Request, x_card_token: str | None = Header(None)):
    """Antwort von Geräten des Kartenverteilers (Spec 023) an den Concierge: wie /interaction, Karte mitgeliefert.

    Nur localhost, Karten-Token. Erinnerungswerte führt der Server wie bisher sofort aus."""
    if not CARD_TOKEN or not hmac.compare_digest((x_card_token or "").encode(), CARD_TOKEN.encode()):
        raise HTTPException(403, "card token")
    client = req.client.host if req.client else ""
    if client not in LOCAL_HOSTS or any(h.decode() in req.headers for h in TS_HEADERS + FORWARD_HEADERS):
        raise HTTPException(403, "local only")
    try:
        data = json.loads(await req.body())
        assert isinstance(data, dict) and isinstance(data.get("card"), dict)
    except (ValueError, AssertionError):
        raise HTTPException(400, "bad json") from None
    card = data["card"]
    card.setdefault("title", "")
    return await handle_interaction(data, card)


async def handle_interaction(data: dict, card: dict | None):
    job = safe_id(str(data.get("id") or uuid.uuid4().hex[:12]))
    if q("SELECT 1 FROM jobs WHERE id=?", (job,)):
        return {"job": job, "already": True}
    action = data.get("action", "choose")
    if action not in ("choose", "check", "uncheck"):
        raise HTTPException(400, "bad action")
    ref = card.get("id") if isinstance(data.get("card"), dict) and card else data.get("card")
    meta = {"card": ref, "action": action, "item": data.get("item"), "value": data.get("value")}
    if card and card.get("topic"):
        meta["thema"] = cardlib.clean(card["topic"], 40)   # Spec 024: Einordnung ohne Modell
    geraet = cardlib.clean(data.get("geraet") or "", 40)
    geraet_id = str(data.get("geraet_id") or "")
    geraet_id = geraet_id if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", geraet_id) else ""
    value = data.get("value")
    if (action == "choose" and isinstance(value, str) and value.startswith("eingang:") and card
            and str(card.get("key") or "").startswith("eingang-")):
        # Spec 025 (W4): Knöpfe der Quittungskarte gehören der Eingangs-Queue, nicht dem Concierge
        try:
            out = await run_in_threadpool(eingang_client.answer, {
                "id": job, "action": action, "value": value, "geraet": geraet, "geraet_id": geraet_id,
                "card": {"key": card.get("key"), "id": card.get("id")}})
        except eingang_client.Gone:
            # Spec 044: Eintrag zur Quittung gibt es nicht (mehr): nicht als neue Eingabe ablegen
            raise HTTPException(410, "Eintrag gibt es nicht mehr") from None
        except eingang_client.Unreachable as e:
            log.warning("eingang: Antwort %s nicht zugestellt (%s), heutiger Weg", job, e)
        else:
            q("INSERT OR IGNORE INTO jobs (id, kind, input, status, created, meta) VALUES (?,?,?,?,?,?)",
              (job, "interaction", value, "eingang", time.time(), json.dumps(meta, ensure_ascii=False)))
            set_origin(job, geraet)
            return {"job": job, "eingang": {k: out[k] for k in ("ok", "zustand") if k in out}}
    if action == "choose" and isinstance(value, str) and REMIND_VALUE.fullmatch(value):
        result = await run_in_threadpool(answer_reminder, job, value)
        text = interaction_text(data, card)
        if result != "ok":
            q("INSERT OR IGNORE INTO jobs (id, kind, input, status, created, meta) VALUES (?,?,?,?,?,?)",
              (job, "interaction", text, "done", time.time(), json.dumps(meta, ensure_ascii=False)))
            set_origin(job, geraet)
            return {"job": job, "remind": result}
        rid, _n, action_name = REMIND_VALUE.fullmatch(value).groups()
        text += (f"\nVom Server schon ausgeführt: Erinnerung {rid} „{REMIND_LABEL[action_name]}“ "
                 "(pocket-remind list zeigt den Stand). Bitte nur todos.md nachziehen, keine Karte nötig.")
        await run_in_threadpool(submit_input, job, "interaction", text, {**meta, "remind": rid}, geraet, True,
                                geraet_id=geraet_id)
        return {"job": job, "remind": result}
    await run_in_threadpool(submit_input, job, "interaction", interaction_text(data, card), meta, geraet,
                            geraet_id=geraet_id)
    return {"job": job}


@api.get("/inbox")
def inbox(request: Request, since: int = 0, limit: int = 10):
    tiles = wire_format(request) == TILES
    target = karten_target(request)
    if target is not None:
        query = f"since={int(since)}&limit={int(limit)}" + (f"&format={TILES}" if tiles else "")
        return karten_json("GET", f"/v1/geraet/inbox?{query}", tile_headers(request, target))
    rows = q(OWN_CARDS, (since, device_of(request), max(1, min(limit, 20))))
    nxt = rows[-1]["seq"] if rows else since
    if not tiles:
        return {"cards": [card_out(r) for r in rows], "next": nxt}
    profil = tile_profile(request)
    return JSONResponse({"cards": [envelope(r, profil) for r in rows], "next": nxt}, headers={"X-PDC-Format": TILES})


@api.get("/events")
async def events(request: Request, since: int = 0, once: int = 0,
                 last_event_id: str | None = Header(None)):
    """Server-Sent Events: je Karte ein Ereignis mit id = seq; fortsetzbar über since bzw. Last-Event-ID."""
    if last_event_id and last_event_id.isdigit():
        since = max(since, int(last_event_id))
    tiles = wire_format(request) == TILES
    profil = tile_profile(request) if tiles else ""
    target = karten_target(request)
    if target is not None:
        return await karten_events(tile_headers(request, target), since, once, tiles)

    sess = request.scope.get("pdc_session")
    entrance = request.scope.get("pdc_entrance", "")
    origin = device_of(request)

    async def stream():
        last, ticks = since, 0
        yield "retry: 3000\n\n"
        while True:
            ticks += 1
            if sess and ticks % 4 == 0 and not WEB.session(sess[0], entrance):
                break   # abgemeldet oder widerrufen: Verbindung trennen (FR-025)
            rows = q(OWN_CARDS, (last, origin, 20))
            for r in rows:
                last = r["seq"]
                out = envelope(r, profil) if tiles else card_out(r)
                yield f"id: {last}\nevent: card\ndata: {json.dumps(out, ensure_ascii=False)}\n\n"
            if once or await request.is_disconnected():
                break
            if not rows:
                await asyncio.sleep(0.5)
                if ticks % 30 == 0:
                    yield ": ping\n\n"

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    if tiles:
        headers["X-PDC-Format"] = TILES
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)


async def karten_events(target: dict, since: int, once: int, tiles: bool = False):
    """SSE vom Kartenverteiler durchreichen (Spec 023); endet, wenn er die Verbindung schließt (z. B. Sperre)."""
    import httpx  # noqa: PLC0415
    livesperre.guard(KARTEN_SOCKET, "PDC_KARTEN_SOCKET")
    client = httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=KARTEN_SOCKET), base_url="http://karten",
                               timeout=httpx.Timeout(10.0, read=None))
    try:
        query = f"since={int(since)}&once={int(once)}" + (f"&format={TILES}" if tiles else "")
        req = client.build_request("GET", f"/v1/geraet/events?{query}", headers=target)
        upstream = await client.send(req, stream=True)
    except Exception:  # noqa: BLE001
        await client.aclose()
        raise HTTPException(503, "Kartenverteiler nicht erreichbar") from None
    if upstream.status_code != 200:
        body = await upstream.aread()
        await upstream.aclose()
        await client.aclose()
        return Response(body, status_code=upstream.status_code, media_type="application/json")

    async def relay():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    if upstream.headers.get("x-pdc-format") == TILES:   # Spec 042: Antwortkopf durchreichen
        headers["X-PDC-Format"] = TILES
    return StreamingResponse(relay(), media_type="text/event-stream", headers=headers)


@app.post("/geraet/v1/kopplung")
async def geraet_kopplung(req: Request):
    """Gerätecode-Kopplung (Spec 023): ohne Nachweis, im Tailnet (Geräte-Zone) und mit PDC_PUBLIC_DEVICES=1
    auch von außen (Spec 037); weiter an den Kartenverteiler, der bremst und nur nach Bestätigung ausgibt."""
    return await run_in_threadpool(karten_json, "POST", "/v1/geraet/kopplung", {}, (await req.body())[:4096])


@app.post("/geraet/v1/kopplung/abholen")
async def geraet_kopplung_abholen(req: Request):
    return await run_in_threadpool(karten_json, "POST", "/v1/geraet/kopplung/abholen", {}, (await req.body())[:4096])


PICPAK_PASS = ("etag", "cache-control", "x-pkk-ansicht", "www-authenticate", "retry-after")


@app.get(PICPAK_PATH)
def geraet_picpak_bild(req: Request):
    """Spec 039 (contracts/picpak-pull.md): Bild für den Bilderrahmen. Nachweis ``Authorization: Bearer pkd_…``
    (Abruf-Schlüssel eines PicPak-Geräts), geprüft im Kartenverteiler; ``If-None-Match`` und ``X-Next-Poll-Eta``
    gehen mit, die Antwort (PNG, 304, 204, 401) kommt unverändert zurück. Ohne Kartenverteiler 503."""
    auth_header = req.headers.get("authorization", "")
    key = auth_header[7:].strip() if auth_header[:7].lower() == "bearer " else ""
    if not key.startswith("pkd_") or len(key) > 200:
        return JSONResponse({"error": "unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
    headers = {"X-PKK-Schluessel": key}
    for name in ("if-none-match", "x-next-poll-eta"):
        if req.headers.get(name):
            headers[name] = req.headers[name][:300]
    try:
        r = karten_request("GET", "/v1/geraet/picpak/bild", headers, timeout=10)
    except Exception:  # noqa: BLE001
        return JSONResponse({"error": "unavailable"}, status_code=503)
    out = {k: r.headers[k] for k in PICPAK_PASS if k in r.headers}
    if r.status_code in (204, 304):
        return Response(status_code=r.status_code, headers=out)
    return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"), headers=out)


# ---------- Datenpakete (Spec 054, contracts/datenpakete.md) ----------
# PDC_PAKETE="name=/abs/verzeichnis;…" gibt Verzeichnisse frei, PDC_PAKETE_ARTEN die Geräte-Arten (Standard app).
# Ohne PDC_PAKETE ist die Funktion aus (404). Pfade und Namen stehen nur in server.env.

PAKETE = pakete.Packages.from_env()
PAKET_HEADERS = {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "Accept-Ranges": "bytes"}
paket_log = logging.getLogger("pdc.pakete")


def paket_error(status: int, error: str, name: str = "", rel: str = "") -> JSONResponse:
    paket_log.debug("paket %s %s: %d", name or "-", rel or "-", status)
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "X-Token"
    return JSONResponse({"error": error}, status_code=status, headers=headers)


@app.api_route(PAKET_PREFIX + "{name}/{pfad:path}", methods=["GET", "HEAD"])
def geraet_paket(name: str, pfad: str, req: Request):
    """Spec 054: eine Datei aus einem freigegebenen Paket. Nachweis ``X-Token: pkd_…`` (Kartenverteiler), Art aus
    ``PDC_PAKETE_ARTEN``; starker ETag über den Inhalt, ``If-None-Match`` → 304. Reihenfolge: aus → 404,
    Schlüssel → 401, Art → 403, Paket oder Datei unbekannt → 404 (Namen erfährt nur ein berechtigtes Gerät)."""
    if not PAKETE.enabled:
        return paket_error(404, "not_found")
    key = req.headers.get("x-token", "")
    if not key.startswith("pkd_") or len(key) > 200:
        return paket_error(401, "unauthorized", name)
    info = karten_key_info(key)
    if not info:
        return paket_error(401, "unauthorized", name)
    if not PAKETE.allows(str(info.get("art") or "")):
        return paket_error(403, "forbidden", name)
    found = PAKETE.find(name, pfad)
    if not found:
        return paket_error(404, "not_found", name, pfad)
    inm = req.headers.get("if-none-match")
    etag = PAKETE.cached_etag(found)
    if not (etag and pakete.etag_matches(inm, etag)):
        loaded = PAKETE.load(found)
        if not loaded:
            return paket_error(404, "not_found", name, pfad)
        etag, data = loaded
    headers = {**PAKET_HEADERS, "ETag": etag}
    if pakete.etag_matches(inm, etag):
        paket_log.debug("paket %s %s: 304", name, pfad)
        return Response(status_code=304, headers=headers)
    # Spec 055: Teilabruf (ein Bereich), damit Geräte große Dateien in kleinen Stücken holen können
    rng = pakete.parse_range(req.headers.get("range"), len(data))
    if rng is not None and pakete.if_range_ok(req.headers.get("if-range"), etag):
        if rng == "unerfuellbar":
            paket_log.debug("paket %s %s: 416", name, pfad)
            return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{len(data)}"})
        start, end = rng
        part = data[start:end + 1]
        headers = {**headers, "Content-Range": f"bytes {start}-{end}/{len(data)}"}
        paket_log.debug("paket %s %s: 206 (%d-%d/%d)", name, pfad, start, end, len(data))
        if req.method == "HEAD":
            return Response(status_code=206, media_type=found.media_type,
                            headers={**headers, "Content-Length": str(len(part))})
        return Response(part, status_code=206, media_type=found.media_type, headers=headers)
    paket_log.debug("paket %s %s: 200 (%d Bytes)", name, pfad, len(data))
    if req.method == "HEAD":
        return Response(status_code=200, media_type=found.media_type,
                        headers={**headers, "Content-Length": str(len(data))})
    return Response(data, media_type=found.media_type, headers=headers)


@app.post("/internal/cards")
async def internal_cards(req: Request, job: str = "", x_card_token: str | None = Header(None)):
    """Karten vom Concierge (pocket-card). Nur localhost, eigenes Token."""
    if not CARD_TOKEN or not hmac.compare_digest((x_card_token or "").encode(), CARD_TOKEN.encode()):
        raise HTTPException(403, "card token")
    client = req.client.host if req.client else ""
    if client not in LOCAL_HOSTS or any(h.decode() in req.headers for h in TS_HEADERS + FORWARD_HEADERS):
        raise HTTPException(403, "local only")
    body = await req.body()
    if len(body) > BODY_MAX:
        raise HTTPException(413)
    job_id = safe_id(job) if job else "concierge"
    result, repaired = cardlib.parse_payload(body, job_id)
    for c in result:
        emit(job_id, c, mirror=False)   # pocket-card liefert selbst an den Kartenverteiler
    q("UPDATE jobs SET status='done' WHERE id=? AND status IN ('running','waiting')", (job_id,))
    await run_in_threadpool(ack_reminders, job_id, result)
    return {"ok": True, "cards": len(result), "repaired": repaired}


@app.get("/internal/render/{profile}")
def internal_render(profile: str, req: Request, key: str = "", theme: str = "", variante: str = "",
                    x_card_token: str | None = Header(None)):
    """Karte als Bild aus dem Tile-Raster (Spec 014, 021, 042): PNG in Bildschirmgröße des Profils. Nur localhost,
    Card-Token.

    profile = playdate-400x240, r1-240x282 oder picpak-400x300 (``picpak`` = picpak-400x300).
    key = Kartenschlüssel; ohne key die Tageskarte von heute (heute-<Datum>). Neueste Karte mit diesem Schlüssel.
    theme = rot oder gelb (nur picpak; ohne theme der Standard aus PDC_PICPAK_THEME, sonst rot);
    variante = Farbvariante aus assets/tilemap/pocket.json (mono, r1, picpak-rot, picpak-gelb), geht vor theme.
    """
    if not CARD_TOKEN or not hmac.compare_digest((x_card_token or "").encode(), CARD_TOKEN.encode()):
        raise HTTPException(403, "card token")
    client = req.client.host if req.client else ""
    if client not in LOCAL_HOSTS or any(h.decode() in req.headers for h in TS_HEADERS + FORWARD_HEADERS):
        raise HTTPException(403, "local only")
    import tileraster  # noqa: PLC0415
    profile = "picpak-400x300" if profile == "picpak" else profile
    if profile not in tileraster.PROFILES:
        raise HTTPException(404, "unknown profile")
    key = key or f"heute-{time.strftime('%Y-%m-%d')}"
    if not cardlib.KEY_RE.fullmatch(key):
        raise HTTPException(400, "bad key")
    if theme and theme not in ("rot", "gelb"):
        raise HTTPException(400, "unknown theme")
    if variante and variante not in tileraster.tilemap().variants:
        raise HTTPException(400, "unknown variant")
    rows = q("SELECT seq, job, body, ts FROM cards WHERE json_extract(body, '$.key') = ? ORDER BY seq DESC LIMIT 1",
             (key,))
    if not rows:
        raise HTTPException(404, "no card")
    var = variante or tileraster.variant_for(profile, theme or None)
    try:
        png = tileraster.to_png(tileraster.render(json.loads(rows[0]["body"]), profile), var)
    except ImportError:   # Pillow erst hier: ohne Pillow läuft der übrige Server weiter
        raise HTTPException(503, "Pillow fehlt: server/requirements.txt installieren (sudo pocket-update)") from None
    headers = {"Cache-Control": "no-store", "X-PDC-Card": str(rows[0]["seq"]), "X-PDC-Variante": var}
    if var.startswith("picpak-"):
        headers["X-PDC-Theme"] = var[len("picpak-"):]
    return Response(png, media_type="image/png", headers=headers)


@api.get("/assets/{name}")
def asset(name: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}(\.[a-z]{2,4})?", name):
        raise HTTPException(400, "bad name")
    p = DATA / "assets" / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


# ---------- Web-UI: Login und Sitzung (Spec 008, gemeinsam für alle Seiten seit Spec 011) ----------

@app.post("/auth/login")
async def web_login():
    """Passwort-Anmeldung (Spec 008) entfällt: Tailnet über Tailscale, öffentlich nur GitHub."""
    raise HTTPException(410, "Passwort-Anmeldung entfällt")


@app.post("/auth/logout", dependencies=[Depends(require_session)])
def web_logout(request: Request):
    WEB.delete_session(request.scope["pdc_session"][0])
    entrance = request.scope.get("pdc_entrance", "")
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE[entrance], path="/", secure=True, httponly=True, samesite="strict")
    return resp


@app.get("/auth/session", dependencies=[Depends(require_session)])
def web_session(request: Request):
    secret, row = request.scope["pdc_session"]
    return {"csrf": WEB.csrf_for(secret), "expires": int(row["expires"]), "entrance": row["entrance"]}


# ---------- Web-UI: Anmeldung über GitHub (Spec 015) ----------

NEXT_MAX = 2048   # Spec 060: Rückruf-Adressen tragen code und state im Query-String


def safe_next(value: str | None) -> str:
    """Rücksprungziel nur auf eigene Pfade (kein offener Redirect), sonst „/“."""
    v = value or ""
    if (len(v) > NEXT_MAX or not v.startswith("/") or v.startswith("//") or "\\" in v
            or any(ch.isspace() or not ch.isprintable() for ch in v)
            or v.startswith(("/login", "/auth/"))):
        return "/"
    return v


def continue_page(target: str, title: str = "Angemeldet") -> str:
    """Weiter nach der Anmeldung. Eine eigene Seite statt 302: Nach der Kette von github.com aus gilt die
    Navigation als seitenfremd, und das Sitzungs-Cookie (SameSite=Strict) käme bei einem direkten
    Redirect noch nicht mit. Die Weiterleitung von dieser Seite aus ist gleiche Herkunft."""
    t = html.escape(target, quote=True)
    return ('<!doctype html>\n<html lang="de">\n<head>\n  <meta charset="utf-8">\n'
            f'  <meta http-equiv="refresh" content="0;url={t}">\n  <title>{title}</title>\n'
            f'</head>\n<body>\n  <p>{title}. <a href="{t}">Weiter</a></p>\n</body>\n</html>\n')


# Spec 060: Rückrufe fremder Anmeldedienste (OAuth) an Seiten hinter der Frontdoor. Sie kommen als seitenfremde
# Navigation, das Strict-Cookie fehlt. Nur für diese Pfade gibt es den Zwischenschritt über die eigene Herkunft;
# andere seitenfremde Aufrufe gehen wie bisher zur Anmeldung (Strict bleibt dort wirksam).
RELAY_PATHS = ("/broker/oauth/rueckruf",)


def is_navigation(request: Request) -> bool:
    """Navigation (Seite im Browser): GET/HEAD mit text/html im Accept, sonst gilt 401 statt Weiterleitung."""
    return request.method in ("GET", "HEAD") and "text/html" in (request.headers.get("accept") or "")


@app.api_route("/auth/weiter", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def auth_continue(request: Request):
    """Ziel von @pdc_login der Frontdoor (Spec 060), wenn /auth/check 401 meldet (keine Sitzung im Cookie).

    Seitenfremde Navigation auf einen Rückrufpfad (RELAY_PATHS): Seite, die auf derselben Herkunft zur selben
    Adresse samt Query weiterleitet, dann kommt das Strict-Cookie mit. Sonst Navigation → /login?next=<Adresse mit
    Query, kodiert>, alles andere 401. Die Adresse setzt nginx (X-Original-URI), safe_next prüft sie."""
    nocache = {"Cache-Control": "no-store"}
    if not is_navigation(request):
        return PlainTextResponse("Anmeldung noetig\n", status_code=401, headers=nocache)
    target = safe_next(request.headers.get("x-original-uri"))
    cross = (request.headers.get("sec-fetch-site") or "").lower() == "cross-site"
    if cross and target.split("?", 1)[0] in RELAY_PATHS:
        return HTMLResponse(continue_page(target, "Weiter"), headers=nocache)
    nxt = "" if target == "/" else "?" + urlencode({"next": target})
    return RedirectResponse(f"/login{nxt}", status_code=302, headers=nocache)


def login_redirect(reason: str) -> RedirectResponse:
    resp = RedirectResponse(f"/login?fehler={reason}", status_code=302)
    resp.delete_cookie(OAUTH_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return resp


def source_of(request: Request, entrance: str) -> str:
    return webauth.source_key(entrance, request.headers.get("x-forwarded-for"),
                              request.headers.get("tailscale-user-login"))


@app.get("/auth/methods")
def auth_methods():
    """Für die Anmeldeseite: welche Wege gerade gelten."""
    gh = github_config() is not None
    return {"github": gh, "password": False, "github_missing": not gh}


def origin_redirect(request: Request, cfg: ghauth.GitHubConfig, nxt: str) -> RedirectResponse | None:
    """Start über denselben Knoten, aber einen anderen Port als PDC_WEB_ORIGIN (z. B. Tailnet-Adresse ohne Port,
    Rückruf auf :8443): auf die Adresse des Rückrufs umleiten, damit Start und Rückruf in derselben Zone liegen.
    Ziel ist immer die feste Adresse aus der Konfiguration, nie der Host der Anfrage."""
    host = (request.headers.get("host") or "").strip().lower()
    want = urlsplit(cfg.origin)
    if not host or host == want.netloc:
        return None
    try:
        got = urlsplit("https://" + host)
        same_node = got.hostname == want.hostname and (got.port or 443) != (want.port or 443)
    except ValueError:
        return None
    if not same_node:
        return None
    return RedirectResponse(f"{cfg.origin}/auth/github/start?{urlencode({'next': nxt})}", status_code=302)


@app.get("/auth/github/start")
def github_start(request: Request, next: str = "/"):
    entrance = request.scope.get("pdc_entrance", "")
    cfg = github_config()
    if entrance not in ("public", "tailnet") or not cfg:
        raise HTTPException(404)
    moved = origin_redirect(request, cfg, safe_next(next))
    if moved:
        return moved
    source = source_of(request, entrance)
    if WEB.blocked(source, entrance) or WEB.starts_last_minute(source) >= webauth.STARTS_PER_MINUTE:
        log.warning("GitHub-Anmeldung gebremst: eingang=%s quelle=%s", webauth.ENTRANCE_LABEL.get(entrance), source)
        return login_redirect("gesperrt")
    verifier, challenge = ghauth.pkce_pair()
    secret, state = WEB.start_flow(entrance, source, safe_next(next), verifier)
    resp = RedirectResponse(ghauth.authorize_url(cfg, state, challenge), status_code=302)
    resp.set_cookie(OAUTH_COOKIE, secret, max_age=webauth.FLOW_TTL, path="/", secure=True, httponly=True,
                    samesite="lax")
    return resp


def github_verify(cfg: ghauth.GitHubConfig, code: str, verifier: str) -> tuple[str, dict | None]:
    """Code tauschen, Profil lesen, Token sofort widerrufen. ('ok'|'github', Profil)."""
    client = ghauth.GitHubClient(cfg)
    try:
        token = client.exchange(code, verifier)
    except ghauth.GitHubError as e:
        log.warning("GitHub-Anmeldung: %s", e)
        return "github", None
    try:
        return "ok", client.user(token)
    except ghauth.GitHubError as e:
        log.warning("GitHub-Anmeldung: %s", e)
        return "github", None
    finally:
        if not client.revoke(token):
            log.warning("GitHub-Anmeldung: Token ließ sich nicht widerrufen; es wird verworfen")
        del token


@app.get("/auth/github/callback")
async def github_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    entrance = request.scope.get("pdc_entrance", "")
    label = webauth.ENTRANCE_LABEL.get(entrance, entrance)
    cfg = github_config()
    if entrance not in ("public", "tailnet") or not cfg:
        return login_redirect("aus")
    source = source_of(request, entrance)
    flow = WEB.take_flow(cookie_parser(request.headers.get("cookie", "")).get(OAUTH_COOKIE))
    if error:
        log.info("GitHub-Anmeldung abgebrochen: eingang=%s quelle=%s", label, source)
        return login_redirect("abgebrochen")
    if WEB.blocked(source, entrance):
        return login_redirect("gesperrt")
    if (not flow or flow["entrance"] != entrance or not code or len(code) > 200 or len(state) > 200
            or not hmac.compare_digest(state.encode(), (flow["state"] or "").encode())):
        WEB.failure(source, entrance)
        log.warning("GitHub-Anmeldung abgelehnt: state fehlt, passt nicht oder ist abgelaufen (eingang=%s quelle=%s)",
                    label, source)
        return login_redirect("abgelaufen")
    result, user = await run_in_threadpool(github_verify, cfg, code, flow["verifier"])
    del code
    if result != "ok":
        return login_redirect("github")
    uid = user.get("id")
    account = cfg.account(uid)
    if account is None:
        WEB.failure(source, entrance)
        login = "".join(ch for ch in str(user.get("login", "?")) if ch.isprintable())[:40]
        log.warning("GitHub-Anmeldung abgelehnt: fremdes Konto id=%s login=%s eingang=%s quelle=%s",
                    str(uid)[:20], login, label, source)
        return login_redirect("konto")
    two_fa = user.get("two_factor_authentication")
    if not isinstance(two_fa, bool):
        log.warning("GitHub-Anmeldung abgelehnt: Angabe zur Zwei-Faktor-Anmeldung fehlt (eingang=%s)", label)
        return login_redirect("2fa-fehlt")
    if not two_fa and cfg.require_2fa:
        log.warning("GitHub-Anmeldung abgelehnt: Zwei-Faktor-Anmeldung aus (eingang=%s)", label)
        return login_redirect("2fa")
    WEB.record_github_login(entrance, two_fa)
    old = request.scope.get("pdc_session")
    if old:
        WEB.delete_session(old[0])
    secret, expires = WEB.create_session(entrance, origin="github", tag=account.tag)
    log.info("Login über GitHub: eingang=%s quelle=%s konto=%s 2fa=%s%s", label, source, account.id, two_fa,
             " (Eigentümer)" if account.owner else "")
    resp = HTMLResponse(continue_page(safe_next(flow["next"])))
    resp.delete_cookie(OAUTH_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    resp.set_cookie(COOKIE[entrance], secret, max_age=round(expires - WEB.now()), path="/",
                    secure=True, httponly=True, samesite="strict")
    return resp


# ---------- Notzugang (Spec 015, Teil B) ----------

@app.get("/auth/emergency")
def emergency(request: Request, t: str = ""):
    """Einmal-Link von `pocket-web-login emergency`: nur lokal (SSH-Tunnel), 10 Minuten, einmal; Sitzung 12 h.
    Im Tailnet braucht es ihn nicht mehr (Tailscale-Identität reicht), öffentlich gibt es ihn nie."""
    entrance = request.scope.get("pdc_entrance", "")
    if entrance != "local":
        raise HTTPException(404)
    label = webauth.ENTRANCE_LABEL.get(entrance, entrance)
    source = source_of(request, entrance)
    if WEB.blocked(source, entrance):
        raise HTTPException(429, "Zu viele Versuche, bitte später erneut")
    if not WEB.take_emergency(t):
        WEB.failure(source, entrance)
        log.warning("Notzugang abgelehnt: ungültig, benutzt oder abgelaufen (eingang=%s quelle=%s)", label, source)
        raise HTTPException(403, "Link ungültig, schon benutzt oder abgelaufen")
    old = request.scope.get("pdc_session")
    if old:
        WEB.delete_session(old[0])
    secret, expires = WEB.create_session(entrance, origin="emergency")
    log.warning("Anmeldung über den Notzugang: eingang=%s quelle=%s", label, source)
    resp = RedirectResponse("/", status_code=302)
    resp.set_cookie(COOKIE[entrance], secret, max_age=round(expires - WEB.now()), path="/",
                    secure=True, httponly=True, samesite="strict")
    return resp


SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


def site_of_uri(uri: str) -> str:
    """Seitenname aus X-Original-URI so, wie nginx die location wählt: dekodiert, normalisiert, erstes Segment."""
    path = unquote((uri or "/").split("?", 1)[0].split("#", 1)[0])
    path = posixpath.normpath("/" + path.lstrip("/"))
    return path.lstrip("/").split("/", 1)[0].lower()


OWNER_ONLY_ZONE = "owner-only"


def may_open(row, site: str, zone: str = "") -> bool:
    """Darf diese Sitzung die Seite öffnen (Spec 017)? Passwort und Notzugang gehören dem Eigentümer.
    zone owner-only (Spec 018, aus X-PDC-Site-Zone bzw. sites.json): nur das Eigentümerkonto."""
    if not site or row["origin"] != "github":
        return True
    account = WEB.account_of(row)
    if not account:
        return False
    if zone == OWNER_ONLY_ZONE:
        return account.owner
    return account.may(site)


@app.get("/auth/check")
def auth_check(request: Request):
    """Prüfstelle für die Frontdoor (nginx auth_request, Spec 011): 204 mit Sitzung, sonst 401.

    Eingang und Allowlist prüft schon die Middleware (Tailnet: fremder Login 403). Seitenrechte (Spec 017):
    Seite aus X-PDC-Site (von der Frontdoor je location gesetzt) und aus X-Original-URI; beide müssen für das
    Konto der Sitzung erlaubt sein, /broker/ nur für den Eigentümer, sonst 403. Seitenzone (Spec 018) aus
    X-PDC-Site-Zone (von der Frontdoor gesetzt): owner-only nur für den Eigentümer. Für verändernde Anfragen an
    Seiten (X-Original-Method) muss die Herkunft stimmen (CSRF wie Spec 008), sonst 403.
    """
    sess = request.scope.get("pdc_session")
    if not sess:
        return Response(status_code=401)
    sites = {site_of_uri(request.headers.get("x-original-uri") or "/"),
             (request.headers.get("x-pdc-site") or "").strip().lower()}
    zone = (request.headers.get("x-pdc-site-zone") or "").strip().lower()
    denied = sorted(s for s in sites if not may_open(sess[1], s, zone))
    if denied:
        account = WEB.account_of(sess[1])
        log.warning("Seite nicht freigegeben: seite=%s konto=%s", ",".join(denied)[:60],
                    account.id if account else "-")
        return Response(status_code=403)
    method = (request.headers.get("x-original-method") or "GET").upper()
    if method not in SAFE_METHODS and not same_origin(request):
        return Response(status_code=403)
    return Response(status_code=204)


SITE_ZONES = ("public", "owner-only", "tailnet-only")
# Etiketten auf der Startseite (Spec 018): „öffentlich“ klang nach „ohne Login“; keine Seite ist je ohne Anmeldung
# erreichbar (Tailnet: Tailscale-Identität, von außen: GitHub-Login).
ZONE_LABEL = {"public": "auch von außen (GitHub-Login)", "owner-only": "auch von außen (nur Eigentümer)",
              "tailnet-only": "nur im Tailnet"}


def load_sites(entrance: str = "") -> list[tuple[str, str, str]]:
    """Seiten der Frontdoor aus PDC_SITES_FILE: (Name, Titel, Zone), alle Zonen (Spec 018); unbekannte Zone gilt
    als tailnet-only. entrance wird nicht mehr ausgewertet (die Startseite entscheidet über Link oder grau)."""
    try:
        data = json.loads(SITES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    sites = data.get("sites") if isinstance(data, dict) else None
    out = []
    for s in sites if isinstance(sites, list) else []:
        if not isinstance(s, dict) or not SITE_NAME.fullmatch(str(s.get("name", ""))):
            continue
        zone = s.get("zone") if s.get("zone") in SITE_ZONES else "tailnet-only"
        out.append((s["name"], cardlib.clean(str(s.get("title") or s["name"]), 60), zone))
    return out


@app.get("/", dependencies=[Depends(require_session)])
def home(request: Request):
    """Startseite der Frontdoor: Web-UI und angemeldete Seiten (Spec 011, FR-003), nur die erlaubten (Spec 017).

    Spec 018: öffentlich erscheinen alle Seiten, die das Konto öffnen darf; tailnet-only grau mit „nur im Tailnet“
    und ohne Link, owner-only (z. B. der Rechte-Broker) nur für den Eigentümer."""
    row = request.scope["pdc_session"][1]
    public = request.scope.get("pdc_entrance", "") == "public"
    items = []
    if may_open(row, "concierge"):
        items.append('<li><a href="/concierge/">Concierge</a><span class="zone">Web-UI</span></li>')
    if FILES.ready and may_open(row, "dateien", OWNER_ONLY_ZONE):   # Spec 058
        items.append('<li><a href="/concierge/dateien/">Dateien</a><span class="zone">Ablage, nur Eigentümer</span></li>')
    for name, title, zone in load_sites():
        if not may_open(row, name, zone):
            continue
        if public and zone == "tailnet-only":
            items.append(f'<li class="off" aria-disabled="true"><span class="title">{html.escape(title)}</span>'
                         '<span class="zone">nur im Tailnet</span></li>')
            continue
        items.append(f'<li><a href="/{name}/">{html.escape(title)}</a><span class="zone">{ZONE_LABEL[zone]}</span></li>')
    page = (
        '<!doctype html>\n<html lang="de">\n<head>\n  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '  <meta name="robots" content="noindex, nofollow">\n  <title>Pocket Concierge</title>\n'
        '  <link rel="stylesheet" href="/auth/style.css">\n</head>\n<body>\n'
        '  <header>\n    <h1>Pocket Concierge</h1>\n'
        '    <button id="logout" type="button" class="logout">Abmelden</button>\n  </header>\n'
        '  <main class="home">\n    <h2>Seiten</h2>\n    <ul class="sites">\n      '
        + "\n      ".join(items) +
        '\n    </ul>\n  </main>\n  <script src="/auth/home.js"></script>\n</body>\n</html>\n')
    return HTMLResponse(page)


WEB_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8"}


def web_file(name: str):
    def handler(request: Request):
        if name == "login.html" and request.scope.get("pdc_session"):
            return RedirectResponse("/", status_code=302)   # schon angemeldet
        p = WEB_DIR / name
        if not p.is_file():
            raise HTTPException(404)
        return FileResponse(p, media_type=WEB_TYPES[p.suffix])
    return handler


for _path, _name in WEB_FILES.items():
    app.add_api_route(_path, web_file(_name), methods=["GET", "HEAD"], include_in_schema=False)


# ---------- R1-Creation (Spec 028 B) ----------
# Statische Dateien ohne Anmeldung (derselbe Code wie im öffentlichen Repo, keine Daten); die Seite meldet
# sich mit dem Geräteschlüssel an der Geräte-API an. Im Tailnet wie die Geräte-API, öffentlich nur mit
# PDC_PUBLIC_DEVICES=1 (check_access).

R1_FILES = {"index.html": R1_DIR / "index.html", "app.js": R1_DIR / "app.js", "style.css": R1_DIR / "style.css",
            "render.js": WEB_DIR / "render.js", "tiles.js": WEB_DIR / "tiles.js"}
R1_HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                               "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Permissions-Policy": "microphone=(self), camera=()",
}


@app.get("/r1", include_in_schema=False)
def r1_redirect():
    return RedirectResponse(R1_PREFIX, status_code=301)


@app.get(R1_PREFIX, include_in_schema=False)
@app.get(R1_PREFIX + "{name}", include_in_schema=False)
def r1_file(name: str = "index.html"):
    if name == "config.json":   # Spec 046: Schalter für die Creation, ohne Anmeldung (keine Daten)
        return JSONResponse({"stt": R1_STT}, headers={**R1_HEADERS, "Cache-Control": "no-store"})
    p = R1_FILES.get(name)
    if not p or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type=WEB_TYPES[p.suffix], headers=R1_HEADERS)


@app.get(R1_PREFIX + "gfx/{folder}/{name}", include_in_schema=False)
def r1_gfx(folder: str, name: str, request: Request):
    """Tiles und Schrift für die R1-Creation, dieselben Regeln wie /concierge/gfx/ (ohne Sitzung)."""
    return gfx_response(folder, name, request)


# ---------- Ablage für Dateien (Spec 058) ----------
# Seite /concierge/dateien/, nur für den Eigentümer. Upload als roher Strom (PUT, Körper = Datei), nginx puffert
# nicht (eigene Location der Frontdoor), pocket-server schreibt stückweise in eine temporäre Datei im Zielordner.

FILES = dateien.Store(FILES_DIR or None)
FILES_API = UI + "dateien/api/"
files_log = logging.getLogger("pdc.dateien")


def require_owner(request: Request):
    """Sitzung und CSRF wie require_session, dazu nur der Eigentümer (Tailnet, lokal oder GitHub-Eigentümerkonto)."""
    require_session(request)
    row = request.scope["pdc_session"][1]
    if not may_open(row, "dateien", OWNER_ONLY_ZONE):
        raise HTTPException(403, "nur für den Eigentümer")


def files_error(e: dateien.FilesError) -> JSONResponse:
    return JSONResponse({"detail": e.reason}, status_code=e.status, headers={"Cache-Control": "no-store"})


def zone_label(request: Request) -> str:
    return str(request.scope.get("pdc_entrance") or "unbekannt")


@app.get(FILES_API + "liste", dependencies=[Depends(require_owner)])
def files_list(ordner: str = ""):
    try:
        items = FILES.listing(ordner)
    except dateien.FilesError as e:
        return files_error(e)
    return {"ordner": ordner.strip("/"), "eintraege": items, "frei": FILES.free_bytes(), "max": FILES_MAX,
            "max_mb": FILES_MAX // (1024 * 1024)}


@app.put(FILES_API + "hochladen", dependencies=[Depends(require_owner)])
async def files_upload(request: Request, name: str = "", ordner: str = ""):
    """Datei als Körper; Grenze und Platz vorab (Content-Length) und beim Lesen. 413, 507, 400, 404."""
    if not FILES.ready:
        return files_error(dateien.FilesError(503, "Ablage nicht eingerichtet"))
    length_raw = request.headers.get("content-length")
    try:
        length = int(length_raw) if length_raw is not None else None
    except ValueError:
        return files_error(dateien.FilesError(400, "Content-Length ungültig"))
    if length is not None and length > FILES_MAX:
        return files_error(dateien.FilesError(413, f"größer als {FILES_MAX // (1024 * 1024)} MB"))
    if FILES.free_bytes() < (length or 0) + FILES_MIN_FREE:
        return files_error(dateien.FilesError(507, "zu wenig freier Speicher"))
    try:
        up = FILES.begin_upload(ordner, name)
    except dateien.FilesError as e:
        return files_error(e)
    except OSError as e:
        files_log.error("dateien: Upload nicht möglich (%s)", type(e).__name__)
        return files_error(dateien.FilesError(500, "Ablage nicht beschreibbar"))
    try:
        async for chunk in request.stream():
            if not chunk:
                continue
            if up.size + len(chunk) > FILES_MAX:
                raise dateien.FilesError(413, f"größer als {FILES_MAX // (1024 * 1024)} MB")
            await run_in_threadpool(FILES.write, up, chunk)
        if length is not None and up.size != length:
            raise dateien.FilesError(400, "unvollständig")
        rel = await run_in_threadpool(FILES.finish_upload, up)
    except dateien.FilesError as e:
        FILES.abort(up)
        files_log.info("dateien: Upload abgebrochen ordner=%s bytes=%d zone=%s grund=%s", up.rel_folder or "/",
                       up.size, zone_label(request), e.reason)
        return files_error(e)
    except Exception as e:  # noqa: BLE001  Abbruch des Clients oder Plattenfehler: nichts Halbes liegen lassen
        FILES.abort(up)
        files_log.info("dateien: Upload abgebrochen ordner=%s bytes=%d zone=%s grund=%s", up.rel_folder or "/",
                       up.size, zone_label(request), type(e).__name__)
        return files_error(dateien.FilesError(400, "Upload abgebrochen"))
    files_log.info("dateien: hochgeladen pfad=%s bytes=%d zone=%s", rel, up.size, zone_label(request))
    return {"pfad": rel, "name": rel.rsplit("/", 1)[-1], "groesse": up.size}


@app.get(FILES_API + "datei", dependencies=[Depends(require_owner)])
def files_download(request: Request, pfad: str = ""):
    """Herunterladen als Anhang; Starlette streamt von Platte und kann Range (206, 416)."""
    try:
        p = FILES.file(pfad)
        size = p.stat().st_size
    except dateien.FilesError as e:
        return files_error(e)
    except OSError:
        return files_error(dateien.FilesError(404, "nicht gefunden"))
    rng = request.headers.get("range")
    files_log.info("dateien: heruntergeladen pfad=%s bytes=%d zone=%s%s", FILES.rel(p), size, zone_label(request),
                   " teil" if rng else "")
    return FileResponse(p, filename=p.name, content_disposition_type="attachment",
                        media_type="application/octet-stream", headers={"Cache-Control": "no-store"})


@app.post(FILES_API + "loeschen", dependencies=[Depends(require_owner)])
async def files_delete(request: Request):
    body = await small_json(request)
    try:
        kind, size = FILES.delete(str(body.get("pfad") or ""))
    except dateien.FilesError as e:
        return files_error(e)
    files_log.info("dateien: gelöscht %s pfad=%s bytes=%d zone=%s", kind, str(body.get("pfad"))[:300], size,
                   zone_label(request))
    return {"ok": True}


@app.post(FILES_API + "ordner", dependencies=[Depends(require_owner)])
async def files_mkdir(request: Request):
    body = await small_json(request)
    try:
        rel = FILES.mkdir(str(body.get("ordner") or ""), str(body.get("name") or ""))
    except dateien.FilesError as e:
        return files_error(e)
    files_log.info("dateien: Ordner angelegt pfad=%s zone=%s", rel, zone_label(request))
    return {"pfad": rel}


@app.post(FILES_API + "fertig", dependencies=[Depends(require_owner)])
async def files_done(request: Request):
    """Ein Hinweis an den Concierge je Vorgang (FR-012): nur vorhandene Dateien, im Hintergrund."""
    body = await small_json(request)
    names = body.get("pfade")
    if not FILES.ready or not isinstance(names, list):
        return files_error(dateien.FilesError(400, "pfade fehlt"))
    found = FILES.describe([str(n) for n in names if isinstance(n, str)])
    if not found:
        return {"hinweis": False}
    text = dateien.notice_text(found, zone_label(request), str(FILES.root))
    threading.Thread(target=files_notice, args=(text, len(found)), daemon=True).start()
    return {"hinweis": True, "dateien": len(found)}


def files_notice(text: str, count: int) -> None:
    cmd = INBOX_CMD + ["--to", CONCIERGE_ROLE, "--from", DEVICE, "-"]
    try:
        r = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        files_log.warning("dateien: Hinweis an den Concierge nicht möglich (%s)", type(e).__name__)
        return
    if r.returncode != 0:
        files_log.warning("dateien: Hinweis an den Concierge, pocket-inbox Code %s", r.returncode)
    else:
        files_log.info("dateien: Hinweis an den Concierge (%d Dateien)", count)


async def small_json(request: Request) -> dict:
    raw = await request.body()
    if len(raw) > BODY_MAX:
        raise HTTPException(413, "zu groß")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(400, "JSON erwartet") from None
    if not isinstance(data, dict):
        raise HTTPException(400, "JSON-Objekt erwartet")
    return data


# ---------- Web-UI: Tiles und Schriften (Spec 010) ----------

GFX_FOLDERS = {"tilemap", "fonts"}
GFX_TYPES = {".png": "image/png", ".fnt": "text/plain; charset=utf-8", ".json": "application/json"}
GFX_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\.(png|fnt|json)")


@app.get(GFX_PREFIX + "{folder}/{name}", dependencies=[Depends(require_session)])
def web_gfx(folder: str, name: str, request: Request):
    return gfx_response(folder, name, request)


def gfx_response(folder: str, name: str, request: Request):
    """Nur Dateien aus assets/tilemap und assets/fonts mit festem Namensmuster; ETag, kein veralteter Cache."""
    if folder not in GFX_FOLDERS or not GFX_NAME.fullmatch(name):
        raise HTTPException(404)
    p = ASSETS_DIR / folder / name
    if not p.is_file():
        raise HTTPException(404)
    data = p.read_bytes()
    etag = '"' + hashlib.sha256(data).hexdigest()[:20] + '"'
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if etag in [t.strip() for t in request.headers.get("if-none-match", "").split(",")]:
        return Response(status_code=304, headers=headers)
    return Response(data, media_type=GFX_TYPES[p.suffix], headers=headers)


app.include_router(api, dependencies=[Depends(require_token)])
app.include_router(api, prefix=API_PREFIX, dependencies=[Depends(require_session)])
