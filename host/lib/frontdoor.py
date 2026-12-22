#!/usr/bin/env python3
"""Frontdoor von Pocket Concierge (Spec 011): Seiten prüfen und die nginx-Konfiguration erzeugen.

Nur Standardbibliothek; Aufruf mit `python3 -I`. Von host/lib/frontdoor.sh (setup-host.sh, pocket-site)
und den Tests genutzt.

    frontdoor.py render   --sites-dir D --out-dir O [Ports, Wurzel, Pfade] [--entrance separate|shared]
    frontdoor.py validate --sites-dir D [--name N]                            # Exit 0 = alles gültig
    frontdoor.py list     --sites-dir D
    frontdoor.py write    --sites-dir D --name N --type static|upstream --target T [--title …] [--zone …]
                          (Zone: public | owner-only | tailnet-only, Spec 018)
    frontdoor.py zone     --sites-dir D --name N --zone Z                       # nur die Zone ändern (Spec 018)
                          [--spa 0|1] [--strip 0|1] [--replace]               # Exit 2 ungültig, 3 vergeben

Seitendateien (sites.d/<name>.conf) werden nie von einer Shell eingelesen, nur hier geparst.

Eingänge: `separate` (Standard, Spec 011): Tailnet an --port, öffentlich an --public-port. `shared` (Spec 015,
Teil B): ein Verteiler an --port bestimmt die Zone aus den Kopfzeilen von tailscaled und reicht an die beiden
unveränderten Zonen-Blöcke weiter, die dann nur an Unix-Sockets im Laufzeitordner lauschen. Kennzeichen in
der erzeugten Datei: Zeile `# pdc-entry: shared` (prüft host/lib/funnel.sh, bevor Funnel auf --port zeigt).

Tailnet-Tür (Spec 065, Schalter POCKET_CONCIERGE_TAILNET_SOCKET): Mit --tailnet-socket lauscht der Tailnet-Eingang
(getrennt: Tailnet-Block, gemeinsam: Verteiler) nicht mehr an 127.0.0.1:--port, sondern nur an diesem Unix-Socket im
Laufzeitordner der Frontdoor (0700, nur Frontdoor und root/tailscaled). `tailscale serve` zeigt dann auf
`unix:<pfad>`. Weil tailscaled bei Unix-Zielen `Host: localhost` schickt, gilt dort der Host aus
`X-Forwarded-Host` (setzt tailscaled). Mit --server-socket spricht der Tailnet-Block pocket-server über dessen
Unix-Socket für die Frontdoor an; pocket-server glaubt Tailnet-Identität nur noch dort. Kennzeichen: Zeile
`# pdc-tailnet: socket`.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass

NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?")
RESERVED = {"concierge", "broker", "karten", "eingang", "geraet", "r1", "login", "logout", "auth", "api", "web", "internal", "health", "rec", "task-text",
            "interaction", "inbox", "events", "assets", "gfx", "static", "index"}
SAFE_PATH = re.compile(r"/[A-Za-z0-9._/@+-]*")
UPSTREAM = re.compile(r"http://(127\.0\.0\.1|\[::1\]):([0-9]{2,5})/?")
KEYS = {"NAME", "TITLE", "TYPE", "TARGET", "ZONE", "SPA", "STRIP"}
DEVICE = ("rec", "task-text", "interaction", "inbox", "events", "assets", "geraet", "r1")
# Geräte von außen (Spec 028 B, ADR 66, Standard aus): nur die R1-Seite und die Geräte-API, nie Assets.
# pocket-server lässt sie öffentlich nur mit PDC_PUBLIC_DEVICES=1 und nur mit Geräteschlüssel pkd_… zu.
PUBLIC_DEVICE = ("r1", "rec", "task-text", "interaction", "inbox", "events")
# Spec 048: Keep-alive der Frontdoor für /rec (nginx-Vorgabe 75 s); muss über HOLD_MS (60 s) des Playdate liegen
DEVICE_KEEPALIVE_S = 90
# Gerätecode-Kopplung von außen (Spec 037, ADR 72) mit demselben Schalter: genau diese zwei Pfade, der Start
# mit eigener, enger Bremse (hinter Funnel kommt alles von 127.0.0.1, gilt also für alle zusammen).
PAIRING_START = "/geraet/v1/kopplung"
PAIRING_FETCH = "/geraet/v1/kopplung/abholen"
# Bild-Abruf des Bilderrahmens (Spec 039, ADR 73) mit demselben Schalter: nur GET, kein Körper, eigene Bremse;
# 429 mit Retry-After (contracts/picpak-pull.md), damit der PikPakFeeder nicht sofort erneut fragt.
PICPAK_PULL = "/geraet/v1/picpak/bild"
PICPAK_RETRY_AFTER = 60
# Datenpakete (Spec 054) mit demselben Schalter: nur GET und HEAD mit Geräteschlüssel (prüft pocket-server),
# Bremse wie die übrige Geräte-API; als Präfix mit ^~, damit die Regel „übrige Geräte-Pfade 404“ nicht greift.
PAKET_PREFIX = "/geraet/v1/paket/"
# Ablage für Dateien (Spec 058): Upload als roher Strom an pocket-server, nginx puffert nicht. Grenze je Datei
# (--files-max-mb, aus POCKET_CONCIERGE_FILES_MAX_MB), Pause zwischen zwei Paketen höchstens 300 s.
FILES_UPLOAD = "/concierge/dateien/api/hochladen"
FILES_BODY_TIMEOUT_S = 300
TS_HEADERS = ("Tailscale-User-Login", "Tailscale-User-Name", "Tailscale-User-Profile-Pic", "Tailscale-Headers-Info",
              "Tailscale-App-Capabilities")
SHARED_MARK = "# pdc-entry: shared"
SOCKET_MARK = "# pdc-tailnet: socket"     # Spec 065: Tailnet-Eingang nur am Unix-Socket
SERVER_UPSTREAM = "pdc_server_tailnet"     # Spec 065: pocket-server über seinen Unix-Socket für die Frontdoor
# Zonen einer Seite (Spec 018): public = öffentlich hinter dem GitHub-Login (Seitenrechte aus Spec 017),
# owner-only = öffentlich, aber nur für den Eigentümer, tailnet-only = öffentlich 404 (Startseite grau)
ZONES = ("public", "owner-only", "tailnet-only")
OWNER_ONLY = "owner-only"
# Etiketten für Menschen (Spec 018): keine Seite ist je ohne Anmeldung erreichbar, „von außen“ heißt GitHub-Login
ZONE_LABEL = {"public": "auch von außen (GitHub-Login)", "owner-only": "auch von außen (nur Eigentümer)",
              "tailnet-only": "nur im Tailnet"}
# Rückruf von GitHub (Spec 015): /auth/github/callback gehört allein pocket-server (Spec 034, kein Step-up des
# Brokers mehr). Früherer Unterpfad des Broker-Step-ups (Spec 018); öffentlich ausdrücklich 404
BROKER_CALLBACK_OLD = "/auth/github/callback/broker"


class SiteError(ValueError):
    pass


@dataclass
class Site:
    name: str
    title: str
    type: str
    target: str          # static: aufgelöster Pfad; upstream: host:port
    zone: str = "public"
    spa: bool = True
    strip: bool = False


# ---------- Prüfen ----------

def check_name(name: str) -> str:
    if not NAME.fullmatch(name or ""):
        raise SiteError(f"Name '{name}' ungültig: nur a–z, 0–9 und '-', 1 bis 32 Zeichen, nicht mit '-' am Rand")
    if name in RESERVED:
        raise SiteError(f"Name '{name}' ist reserviert")
    return name


def check_static(target: str, root: str) -> str:
    if not SAFE_PATH.fullmatch(target or ""):
        raise SiteError("Ziel muss ein absoluter Pfad aus A–Z, a–z, 0–9 und ._/@+- sein")
    try:
        real = os.path.realpath(target, strict=True)
    except OSError:
        raise SiteError(f"Ziel {target} existiert nicht") from None
    if not os.path.isdir(real):
        raise SiteError(f"Ziel {target} ist kein Verzeichnis")
    base = os.path.realpath(root)
    rel = os.path.relpath(real, base)
    if rel == "." or rel == ".." or rel.startswith("../") or os.path.isabs(rel):
        raise SiteError(f"Ziel muss unterhalb von {base} liegen (nach Auflösen von Symlinks: {real})")
    if any(part.startswith(".") for part in rel.split("/")):
        raise SiteError("Ziel darf in keinem versteckten Ordner liegen (Name mit Punkt)")
    if not SAFE_PATH.fullmatch(real):
        raise SiteError("aufgelöstes Ziel enthält nicht erlaubte Zeichen")
    return real


def check_upstream(target: str, reserved_ports: set[int]) -> str:
    m = UPSTREAM.fullmatch(target or "")
    if not m:
        raise SiteError("Dienst muss http://127.0.0.1:PORT oder http://[::1]:PORT sein")
    port = int(m.group(2))
    if not 1024 <= port <= 65535:
        raise SiteError("Port muss zwischen 1024 und 65535 liegen")
    if port in reserved_ports:
        raise SiteError(f"Port {port} gehört pocket-server oder der Frontdoor")
    return f"{m.group(1)}:{port}"


def clean_title(title: str, name: str) -> str:
    t = "".join(ch for ch in (title or "") if ch.isprintable()).strip()[:60]
    return t or name


def flag(value: str, key: str) -> bool:
    if value not in ("0", "1"):
        raise SiteError(f"{key} muss 0 oder 1 sein")
    return value == "1"


def make_site(fields: dict, root: str, reserved_ports: set[int]) -> Site:
    name = check_name(fields.get("NAME", ""))
    kind = fields.get("TYPE", "")
    zone = fields.get("ZONE", "public") or "public"
    if zone not in ZONES:
        raise SiteError("ZONE muss public, owner-only oder tailnet-only sein")
    if kind == "static":
        target = check_static(fields.get("TARGET", ""), root)
    elif kind == "upstream":
        target = check_upstream(fields.get("TARGET", ""), reserved_ports)
    else:
        raise SiteError("TYPE muss static oder upstream sein")
    return Site(name, clean_title(fields.get("TITLE", ""), name), kind, target, zone,
                flag(fields.get("SPA", "1") or "1", "SPA"), flag(fields.get("STRIP", "0") or "0", "STRIP"))


def parse_file(path: str) -> dict:
    fields = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, sep, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if not sep or key not in KEYS:
                raise SiteError(f"Zeile {n}: unbekannt oder ohne '=' ({key[:20]})")
            if key in fields:
                raise SiteError(f"Zeile {n}: {key} doppelt")
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            if any(not ch.isprintable() for ch in value):
                raise SiteError(f"Zeile {n}: Steuerzeichen")
            fields[key] = value
    return fields


def load_site(path: str, root: str, reserved_ports: set[int]) -> Site:
    stem = os.path.basename(path)[: -len(".conf")]
    fields = parse_file(path)
    site = make_site(fields, root, reserved_ports)
    if site.name != stem:
        raise SiteError(f"NAME={site.name} passt nicht zum Dateinamen {stem}.conf")
    return site


def load_sites(sites_dir: str, root: str, reserved_ports: set[int]):
    """(gültige Seiten, [(Datei, Fehler)]). Dateien ohne .conf werden ignoriert."""
    sites, errors = [], []
    try:
        names = sorted(os.listdir(sites_dir))
    except FileNotFoundError:
        names = []
    for fn in names:
        if not fn.endswith(".conf") or fn.startswith("."):
            continue
        try:
            sites.append(load_site(os.path.join(sites_dir, fn), root, reserved_ports))
        except (SiteError, OSError, UnicodeDecodeError) as e:
            errors.append((fn, str(e)))
    return sites, errors


# ---------- nginx-Konfiguration ----------

def security(zone: str, site: bool) -> list[str]:
    lines = ['add_header X-Content-Type-Options "nosniff" always;',
             'add_header X-Frame-Options "DENY" always;']
    if site:
        lines += ['add_header Referrer-Policy "same-origin" always;',
                  'add_header Content-Security-Policy "frame-ancestors \'none\'" always;']
    if zone == "public":
        lines.append('add_header Strict-Transport-Security "max-age=31536000" always;')
    return lines


def forward(zone: str) -> list[str]:
    # $pdc_host: Host der Anfrage; am Tailnet-Socket (Spec 065) aus X-Forwarded-Host von tailscaled
    lines = ["proxy_set_header Host $pdc_host;",
             f"proxy_set_header X-PDC-Zone {zone};",
             "proxy_set_header X-Forwarded-For $http_x_forwarded_for;",
             "proxy_set_header X-Forwarded-Proto $http_x_forwarded_proto;"]
    if zone == "public":
        lines += [f'proxy_set_header {h} "";' for h in TS_HEADERS]
    return lines


HIDE = ["proxy_hide_header X-Content-Type-Options;", "proxy_hide_header X-Frame-Options;",
        "proxy_hide_header Strict-Transport-Security;"]


def block(head: str, lines: list[str], indent: str = "    ") -> list[str]:
    return [f"{indent}{head} {{"] + [f"{indent}    {ln}" for ln in lines] + [f"{indent}}}"]


def site_locations(s: Site, zone: str) -> list[str]:
    out = [f"    # Seite {s.name} ({s.type}, {s.zone})"]
    out += block(f"location = /{s.name}", [f"return 301 /{s.name}/;"] + security(zone, True))
    # $pdc_site: Seitenname für die Prüfung der Seitenrechte in /auth/check (Spec 017, X-PDC-Site)
    common = [f"set $pdc_site {s.name};", "auth_request /_pdc_auth;", "error_page 401 = @pdc_login;"]
    if s.zone == OWNER_ONLY:
        # Spec 018: nur der Eigentümer; pocket-server prüft X-PDC-Site-Zone in /auth/check
        common.insert(1, f"set $pdc_site_zone {OWNER_ONLY};")
    if s.type == "static":
        # Kein Präfix-Entfernen nötig: alias bildet /<name>/x auf <ziel>/x ab (Build mit base "/<name>/").
        # Jede Anfrage liest das Dateisystem neu (kein open_file_cache), ein Neu-Build gilt sofort.
        static = common + [
            f"alias {s.target}/;",
            "disable_symlinks on from=$document_root;",
            "autoindex off;",
            "limit_except GET { deny all; }",
            "add_header Cache-Control $pdc_static_cache always;",
        ] + security(zone, True)
        n = len(common) + 2   # nach alias und disable_symlinks
        if s.spa:
            lines = static[:n] + ["index index.html;", f"try_files $uri $uri/ /{s.name}/index.html;"] + static[n:]
        else:
            # ohne SPA-Rückfall: vorhandene Dateien und index.html in Unterordnern, kein Listing
            out += block(f"location = /{s.name}/", static[:n] + ["index index.html;"] + static[n:])
            lines = static[:n] + ["try_files $uri $uri/index.html =404;"] + static[n:]
    else:
        lines = common + [
            f"proxy_pass http://{s.target}{'/' if s.strip else ''};",
            "proxy_http_version 1.1;",
            "proxy_set_header Upgrade $http_upgrade;",
            "proxy_set_header Connection $pdc_connection;",
            "proxy_set_header Cookie $pdc_cookie;",
            f"proxy_set_header X-Forwarded-Prefix /{s.name};",
        ] + forward(zone) + [
            "proxy_buffering off;",
            "proxy_request_buffering off;",
            "proxy_read_timeout 3600s;",
            "proxy_send_timeout 3600s;",
        ] + HIDE + ["proxy_hide_header Referrer-Policy;"] + security(zone, True)
    out += block(f"location /{s.name}/", lines)
    return out


def broker_locations(socket_path: str, zone: str = "tailnet") -> list[str]:
    """Rechte-Broker (Spec 005) unter /broker/: Unix-Socket, Body nur im Speicher.

    Tailnet wie bisher. Öffentlich (Spec 018) nur für den Eigentümer (X-PDC-Site-Zone owner-only an
    /auth/check); das reicht seit Spec 034 auch zum Ändern (kein eigener Step-up des Brokers mehr)."""
    note = "nur Tailnet" if zone == "tailnet" else "öffentlich nur Eigentümer"
    out = [f"    # Rechte-Broker (Spec 005, 018): {note}; Eingaben (Token, Unseal-Schlüssel) bleiben im Speicher"]
    out += block("location = /broker", ["return 301 /broker/;"] + security(zone, True))
    out += block("location /broker/", [
        "set $pdc_site broker;", f"set $pdc_site_zone {OWNER_ONLY};", "auth_request /_pdc_auth;",
        "error_page 401 = @pdc_login;",
        "client_max_body_size 1m;", "client_body_buffer_size 1m;",
        f"proxy_pass http://unix:{socket_path};", "proxy_http_version 1.1;",
        'proxy_set_header Connection "";', "proxy_set_header Cookie $pdc_cookie;",
        "proxy_set_header X-Forwarded-Prefix /broker;"] + forward(zone) + [
        "proxy_buffering off;", "proxy_read_timeout 120s;"] + HIDE + ["proxy_hide_header Referrer-Policy;"]
        + security(zone, True))
    return out


def karten_locations(socket_path: str, zone: str) -> list[str]:
    """Kartenverteiler (Spec 023) unter /karten/: Unix-Socket, nur Eigentümer (owner-only). Seit Spec 040 darf der
    Eigentümer auch von außen alles; nur mit H1 erweitert der Kartenverteiler Rechte allein mit X-PDC-Zone tailnet.
    Geräte kommen nie hierher (Geräte-Zone)."""
    out = [f"    # Kartenverteiler (Spec 023, 040): {'Tailnet' if zone == 'tailnet' else 'öffentlich nur Eigentümer'}"]
    out += block("location = /karten", ["return 301 /karten/;"] + security(zone, True))
    out += block("location /karten/", [
        "set $pdc_site karten;", f"set $pdc_site_zone {OWNER_ONLY};", "auth_request /_pdc_auth;",
        "error_page 401 = @pdc_login;",
        "client_max_body_size 64k;",
        f"proxy_pass http://unix:{socket_path};", "proxy_http_version 1.1;",
        'proxy_set_header Connection "";', "proxy_set_header Cookie $pdc_cookie;",
        "proxy_set_header X-Forwarded-Prefix /karten;"] + forward(zone) + [
        "proxy_buffering off;", "proxy_read_timeout 120s;"] + HIDE + ["proxy_hide_header Referrer-Policy;"]
        + security(zone, True))
    return out


def eingang_locations(socket_path: str, zone: str) -> list[str]:
    """Eingangs-Queue (Spec 024) unter /eingang/: Unix-Socket, Zone public (Seitenrecht eingang, Spec 017).
    Ändern nach den Regeln der Frontdoor (Login, Seitenrecht, gleiche Herkunft) plus CSRF-Cookie der Seite."""
    out = [f"    # Eingangs-Queue (Spec 024): {'Tailnet' if zone == 'tailnet' else 'öffentlich hinter dem GitHub-Login'}"]
    out += block("location = /eingang", ["return 301 /eingang/;"] + security(zone, True))
    out += block("location /eingang/", [
        "set $pdc_site eingang;", "auth_request /_pdc_auth;", "error_page 401 = @pdc_login;",
        "client_max_body_size 256k;",
        f"proxy_pass http://unix:{socket_path};", "proxy_http_version 1.1;",
        'proxy_set_header Connection "";', "proxy_set_header Cookie $pdc_cookie;",
        "proxy_set_header X-Forwarded-Prefix /eingang;"] + forward(zone) + [
        "proxy_buffering off;", "proxy_read_timeout 60s;"] + HIDE + ["proxy_hide_header Referrer-Policy;"]
        + security(zone, True))
    return out


def server_block(zone: str, port: int, backend: int, sites: list[Site], broker_socket: str = "",
                 listen: str = "", broker_public: bool = True, karten_socket: str = "",
                 eingang_socket: str = "", devices_public: bool = False, files_max_mb: int = 0,
                 server_upstream: str = "", tailscale_socket: bool = False) -> list[str]:
    """Ein Zonen-Block. server_upstream: Name eines upstream-Blocks für pocket-server (Spec 065), sonst TCP.
    tailscale_socket: Der Block lauscht direkt am Tailnet-Socket (getrennte Eingänge, Spec 065)."""
    server = f"http://{server_upstream}" if server_upstream else f"http://127.0.0.1:{backend}"
    to_server = [f"proxy_pass {server};", "proxy_http_version 1.1;", 'proxy_set_header Connection "";'] \
        + forward(zone) + ["proxy_buffering off;", "proxy_read_timeout 3600s;"] + HIDE + security(zone, False)
    listen = listen or f"127.0.0.1:{port}"
    out = ["", f"  # Zone {zone}: Eingang {listen}, pocket-server {server}", "  server {",
           f"    listen {listen};", "    server_name _;", f"    set $pdc_zone {zone};", '    set $pdc_site "";',
           '    set $pdc_site_zone "";']
    out += tailscale_host() if tailscale_socket else ["    set $pdc_host $http_host;"]
    if tailscale_socket:
        out += ["    # Spec 065: Funnel zeigt nie auf den Tailnet-Block; falls doch, gilt die Anfrage nicht als Tailnet",
                "    if ($http_tailscale_funnel_request) { return 404; }"]
    out += ["    absolute_redirect off;", ""]
    # Spec 058: nginx prüft client_max_body_size auch in der Prüf-Anfrage (Content-Length der Hauptanfrage);
    # der Körper geht nie mit, die echte Grenze setzt die Location der Hauptanfrage vorher.
    auth_body = [f"client_max_body_size {max(files_max_mb, 10)}m;"] if files_max_mb > 0 else []
    out += block("location = /_pdc_auth", [
        "internal;"] + auth_body + [f"proxy_pass {server}/auth/check;", "proxy_pass_request_body off;",
        'proxy_set_header Content-Length "";', "proxy_set_header X-Original-Method $request_method;",
        "proxy_set_header X-Original-URI $request_uri;",
        "proxy_set_header X-PDC-Site $pdc_site;",
        "proxy_set_header X-PDC-Site-Zone $pdc_site_zone;"] + forward(zone))
    # Ohne Sitzung entscheidet pocket-server (Spec 060): Rückruf von fremder Seite → Zwischenseite gleicher Herkunft,
    # Navigation → /login?next=<Adresse samt Query, kodiert>, sonst 401
    out += block("location @pdc_login", [
        'add_header Cache-Control "no-store" always;'] + security(zone, False) + [
        "rewrite ^ /auth/weiter? break;", f"proxy_pass {server};", "proxy_pass_request_body off;",
        'proxy_set_header Content-Length "";', "proxy_set_header X-Original-URI $request_uri;"] + forward(zone)
        + HIDE)
    out += ["    # nie über die Frontdoor"]
    out += block("location ~ /\\.", ["return 404;"])
    out += block("location ^~ /internal/", ["return 404;"])
    out += block("location = /internal", ["return 404;"])
    out += block("location = /health", ["return 404;"])
    out += block("location = /auth/check", ["return 404;"])
    if zone == "public":
        if devices_public:
            out += ["    # Geräte von außen (Spec 028 B): R1-Seite und Geräte-API, nur Geräteschlüssel (prüft pocket-server)"]
            out += block("location = /r1", ["return 301 /r1/;"])
            small = [d for d in PUBLIC_DEVICE if d != "rec"]
            out += block(f"location ~ ^/({'|'.join(small)})(/|$)", [
                "limit_req zone=pdc_geraete burst=40 nodelay;", "limit_req_status 429;",
                "client_max_body_size 64k;"] + to_server)
            out += ["    # Aufnahmen (Spec 047): der Playdate sendet sie am Stück, bis 512 KB (CHUNK_MAX in pocket-server);",
                    "    # dazu der Netztest /rec/probe (Spec 048, bis 512 KB hoch und herunter). Keep-alive 90 s:",
                    "    # der Playdate hält die Verbindung nach dem Senden bis 60 s und pingt beim Vorwärmen alle 20 s"]
            out += block("location ~ ^/rec(/|$)", [
                "limit_req zone=pdc_geraete burst=40 nodelay;", "limit_req_status 429;",
                "client_max_body_size 512k;", f"keepalive_timeout {DEVICE_KEEPALIVE_S}s;"] + to_server)
            out += ["    # Kopplung per Gerätecode (Spec 037): bestätigen kann nur der Eigentümer auf /karten/"]
            out += block(f"location = {PAIRING_START}", [
                "limit_req zone=pdc_kopplung burst=3 nodelay;", "limit_req_status 429;",
                "client_max_body_size 4k;"] + to_server)
            out += block(f"location = {PAIRING_FETCH}", [
                "limit_req zone=pdc_geraete burst=40 nodelay;", "limit_req_status 429;",
                "client_max_body_size 4k;"] + to_server)
            out += ["    # Bild-Abruf des Bilderrahmens (Spec 039): nur GET mit Abruf-Schlüssel (prüft der Kartenverteiler)"]
            out += block(f"location = {PICPAK_PULL}", [
                "limit_except GET { deny all; }", "limit_req zone=pdc_picpak burst=3 nodelay;",
                "limit_req_status 429;", "error_page 429 = @pdc_picpak_429;",
                "client_max_body_size 1k;"] + to_server)
            out += block("location @pdc_picpak_429", [
                "default_type application/json;", f'add_header Retry-After "{PICPAK_RETRY_AFTER}" always;',
                'add_header Cache-Control "no-store" always;'] + security(zone, False) + [
                "return 429 '{\"error\":\"rate_limited\"}';"])
            out += ["    # Datenpakete (Spec 054): nur GET/HEAD mit Geräteschlüssel einer erlaubten Art (prüft pocket-server)"]
            out += block(f"location ^~ {PAKET_PREFIX}", [
                "limit_except GET { deny all; }", "limit_req zone=pdc_geraete burst=40 nodelay;",
                "limit_req_status 429;", "client_max_body_size 1k;"] + to_server)
            rest = [d for d in DEVICE if d not in PUBLIC_DEVICE]
            out += block(f"location ~ ^/({'|'.join(rest)})(/|$)", ["return 404;"])
        else:
            out += ["    # Geräte-API nur im Tailnet"]
            out += block(f"location ~ ^/({'|'.join(DEVICE)})(/|$)", ["return 404;"])
        if broker_socket and broker_public:
            out += broker_locations(broker_socket, "public")
        else:
            out += block("location ~ ^/broker(/|$)", ["return 404;"])
        out += block(f"location = {BROKER_CALLBACK_OLD}", ["return 404;"])
        out += ["    # Notzugang (Spec 015) nur im Tailnet oder lokal"]
        out += block("location = /auth/emergency", ["return 404;"])
    elif broker_socket:
        out += broker_locations(broker_socket)
    if karten_socket:
        out += karten_locations(karten_socket, zone)
    else:
        out += block("location ~ ^/karten(/|$)", ["return 404;"])
    if eingang_socket:
        out += eingang_locations(eingang_socket, zone)
    else:
        out += block("location ~ ^/eingang(/|$)", ["return 404;"])
    if files_max_mb > 0:
        out += [f"    # Ablage für Dateien (Spec 058): Upload bis {files_max_mb} MB, gestreamt (pocket-server prüft Eigentümer,",
                "    # CSRF und Grenze noch einmal)"]
        out += block(f"location = {FILES_UPLOAD}", [
            "set $pdc_site concierge;", "auth_request /_pdc_auth;", "error_page 401 = @pdc_login;",
            "limit_except PUT { deny all; }",
            f"client_max_body_size {files_max_mb}m;", f"client_body_timeout {FILES_BODY_TIMEOUT_S}s;",
            "proxy_request_buffering off;", "proxy_send_timeout 3600s;"] + to_server)
    out += ["    # Web-UI des Concierge"]
    out += block("location /concierge/", ["set $pdc_site concierge;", "auth_request /_pdc_auth;",
                                          "error_page 401 = @pdc_login;"] + to_server)
    for s in sites:
        if zone == "tailnet" or s.zone != "tailnet-only":
            out += site_locations(s, zone)
    out += ["    # Startseite, Anmeldung, alte Pfade" + (", Geräte-API" if zone == "tailnet" else "")]
    out += block("location /", to_server)
    out += ["  }"]
    return out


def render(sites: list[Site], a) -> str:
    rt = a.runtime_dir.rstrip("/")
    access = "off" if a.access_log == "off" else (
        "syslog:server=unix:/dev/log,tag=pocket_frontdoor,nohostname pdc" if a.access_log == "syslog"
        else f"{a.access_log} pdc")
    lines = [
        "# Von Pocket Concierge erzeugt (host/lib/frontdoor.py, Spec 011). Nicht von Hand ändern:",
        "# Seiten mit pocket-site anmelden, dann erzeugt setup-host.sh bzw. pocket-site diese Datei neu.",
        "worker_processes 1;",
        f"pid {rt}/nginx.pid;",
        "error_log stderr warn;",
        "events { worker_connections 512; }",
        "http {",
        f"  include {a.mime_types};",
        "  default_type application/octet-stream;",
        "  server_tokens off;",
        "  sendfile on;",
        "  client_max_body_size 10m;",
        f"  client_body_temp_path {rt}/client_body;",
        f"  proxy_temp_path {rt}/proxy;",
        f"  fastcgi_temp_path {rt}/fastcgi;",
        f"  uwsgi_temp_path {rt}/uwsgi;",
        f"  scgi_temp_path {rt}/scgi;",
        "  # Protokoll ohne Query-String, Cookies, Kopfzeilen und Adressen",
        "  log_format pdc '$time_iso8601 $pdc_zone \"$request_method $uri\" $status $body_bytes_sent';",
        f"  access_log {access};",
        "  map $http_upgrade $pdc_connection { default upgrade; '' close; }",
        "  # Statische Seiten sind privat: nie in gemeinsame Zwischenspeicher, index.html gar nicht speichern",
        "  map $uri $pdc_static_cache { default \"private, no-cache\"; \"~(^|/)index\\.html$\" \"no-store\"; \"~/$\" \"no-store\"; }",
        "  # Sitzungs-Cookies der Frontdoor (__Host-pdc-*) nie an lokale Dienste",
    ]
    prev = "$http_cookie"
    for i in (1, 2, 3):
        var = "$pdc_cookie" if i == 3 else f"$pdc_cookie_{i}"
        lines += [f"  map {prev} {var} {{", f"    default {prev};",
                  f'    "~^(?<pdc_a{i}>.*?)(?:^|;\\s*)__Host-pdc-[a-z]+=[^;]*(?<pdc_b{i}>.*)$" "$pdc_a{i}$pdc_b{i}";',
                  "  }"]
        prev = var
    if devices_public(a):
        # Spec 028 B: Bremse für die Geräte-API von außen (hinter Funnel kommt alles von 127.0.0.1, also gesamt)
        lines += ["  limit_req_zone $binary_remote_addr zone=pdc_geraete:1m rate=20r/s;",
                  "  limit_req_zone $binary_remote_addr zone=pdc_kopplung:1m rate=6r/m;",   # Spec 037
                  "  limit_req_zone $binary_remote_addr zone=pdc_picpak:1m rate=6r/m;"]     # Spec 039
    tsock, ssock = tailnet_socket(a), server_socket(a)
    upstream = SERVER_UPSTREAM if ssock else ""
    if ssock:
        lines += ["  # Spec 065: pocket-server für den Tailnet-Block nur über seinen Unix-Socket für die Frontdoor",
                  f"  upstream {SERVER_UPSTREAM} {{ server unix:{ssock}; keepalive 8; }}"]
    if a.entrance == "shared":
        lines += entry_block(a.port, rt, files_max_mb(a), tsock)
        lines += server_block("tailnet", a.port, a.server_port, sites, a.broker_socket, f"unix:{rt}/tailnet.sock",
                              karten_socket=karten_socket(a), eingang_socket=eingang_socket(a),
                              files_max_mb=files_max_mb(a), server_upstream=upstream)
        lines += server_block("public", a.port, a.server_public_port, sites, a.broker_socket, f"unix:{rt}/public.sock",
                              broker_public(a), karten_socket=karten_socket(a), eingang_socket=eingang_socket(a),
                              devices_public=devices_public(a), files_max_mb=files_max_mb(a))
        lines.insert(0, SHARED_MARK)
    else:
        lines += server_block("tailnet", a.port, a.server_port, sites, a.broker_socket,
                              f"unix:{tsock}" if tsock else "", karten_socket=karten_socket(a),
                              eingang_socket=eingang_socket(a), files_max_mb=files_max_mb(a),
                              server_upstream=upstream, tailscale_socket=bool(tsock))
        lines += server_block("public", a.public_port, a.server_public_port, sites, a.broker_socket,
                              broker_public=broker_public(a), karten_socket=karten_socket(a), eingang_socket=eingang_socket(a),
                              devices_public=devices_public(a), files_max_mb=files_max_mb(a))
    if tsock:
        lines.insert(0, SOCKET_MARK)
    lines += ["}", ""]
    return "\n".join(lines)


def tailscale_host(indent: str = "    ") -> list[str]:
    """Spec 065: tailscaled schickt an Unix-Ziele `Host: localhost` und den echten Host in X-Forwarded-Host.
    Nur tailscaled erreicht den Tailnet-Socket, die Kopfzeile ist dort also nicht fälschbar."""
    return [f"{indent}set $pdc_host $http_host;",
            f"{indent}if ($http_x_forwarded_host) {{ set $pdc_host $http_x_forwarded_host; }}"]


ENTRY_IDENTITY = {"Tailscale-User-Login": "login", "Tailscale-User-Name": "name",
                  "Tailscale-User-Profile-Pic": "pic", "Tailscale-Headers-Info": "info"}


def entry_block(port: int, rt: str, files_max_mb: int = 0, tailnet_socket: str = "") -> list[str]:
    """Gemeinsamer Eingang (Spec 015, Teil B): Zone allein aus den Kopfzeilen, die tailscaled setzt.

    Funnel-Kennung gesetzt → öffentlich; sonst Tailscale-Identität nicht leer → Tailnet; sonst öffentlich.
    tailscaled entfernt eingehende Tailscale-*-Kopfzeilen und setzt sie selbst; Schreibweisen mit `_`
    verwirft nginx (underscores_in_headers off, ignore_invalid_headers on)."""
    out = ["", "  # Gemeinsamer Eingang (Spec 015): Zone aus den Kopfzeilen von tailscaled, im Zweifel öffentlich",
           "  underscores_in_headers off;",
           "  ignore_invalid_headers on;",
           '  map "$http_tailscale_funnel_request|$http_tailscale_user_login" $pdc_entry_zone {',
           "    default public;", '    "~^\\|.+" tailnet;', "  }",
           "  map $pdc_entry_zone $pdc_entry_upstream { tailnet pdc_zone_tailnet; default pdc_zone_public; }"]
    for header, short in ENTRY_IDENTITY.items():
        var = "$http_" + header.lower().replace("-", "_")
        out.append(f'  map $pdc_entry_zone $pdc_entry_{short} {{ tailnet {var}; default ""; }}')
    listen = f"unix:{tailnet_socket}" if tailnet_socket else f"127.0.0.1:{port}"
    out += [f"  upstream pdc_zone_tailnet {{ server unix:{rt}/tailnet.sock; }}",
            f"  upstream pdc_zone_public {{ server unix:{rt}/public.sock; }}",
            "  server {", f"    listen {listen};", "    server_name _;", "    access_log off;"]
    out += tailscale_host() if tailnet_socket else ["    set $pdc_host $http_host;"]
    out += block("location /", [
        "proxy_pass http://$pdc_entry_upstream;", "proxy_http_version 1.1;", "proxy_redirect off;",
        "proxy_set_header Host $pdc_host;", "proxy_set_header Upgrade $http_upgrade;",
        "proxy_set_header Connection $pdc_connection;",
        "proxy_set_header X-Forwarded-For $http_x_forwarded_for;",
        "proxy_set_header X-Forwarded-Proto $http_x_forwarded_proto;",
        'proxy_set_header X-PDC-Zone "";',
    ] + [f"proxy_set_header {h} $pdc_entry_{short};" for h, short in ENTRY_IDENTITY.items()] + [
        "proxy_buffering off;", "proxy_request_buffering off;",
        "proxy_read_timeout 3600s;", "proxy_send_timeout 3600s;"]
        # Spec 058: große Uploads nicht schon hier abweisen; die Zonen-Blöcke begrenzen je Location selbst
        + ([f"client_max_body_size {files_max_mb}m;", f"client_body_timeout {FILES_BODY_TIMEOUT_S}s;"]
           if files_max_mb > 0 else []))
    out += ["  }"]
    return out


def tailnet_socket(a) -> str:
    return getattr(a, "tailnet_socket", "") or ""


def server_socket(a) -> str:
    return getattr(a, "server_socket", "") or ""


def karten_socket(a) -> str:
    return getattr(a, "karten_socket", "") or ""


def eingang_socket(a) -> str:
    return getattr(a, "eingang_socket", "") or ""


def files_max_mb(a) -> int:
    """Grenze je Datei für die Ablage (Spec 058); 0 = keine eigene Upload-Location."""
    return int(getattr(a, "files_max_mb", 0) or 0)


def broker_public(a) -> bool:
    return str(getattr(a, "broker_public", "1")) != "0"


def devices_public(a) -> bool:
    return str(getattr(a, "devices_public", "0")) == "1"


def sites_json(sites: list[Site], broker: bool = False, public: bool = True, karten: bool = False,
               eingang: bool = False) -> str:
    items = [{"name": s.name, "title": s.title, "type": s.type, "zone": s.zone} for s in sites]
    if eingang:
        items.insert(0, {"name": "eingang", "title": "Eingang", "type": "eingang", "zone": "public"})
    if karten:
        items.insert(0, {"name": "karten", "title": "Kartenverteiler", "type": "karten", "zone": OWNER_ONLY})
    if broker:
        items.insert(0, {"name": "broker", "title": "Rechte-Broker", "type": "broker",
                         "zone": OWNER_ONLY if public else "tailnet-only"})
    return json.dumps({"sites": items}, ensure_ascii=False, indent=1) + "\n"


def site_file(s: dict) -> str:
    lines = ["# Von pocket-site verwaltet (Spec 011). Format: SCHLÜSSEL=wert"]
    for key in ("NAME", "TITLE", "TYPE", "TARGET", "ZONE", "SPA", "STRIP"):
        if s.get(key) not in (None, ""):
            lines.append(f"{key}={s[key]}")
    return "\n".join(lines) + "\n"


def atomic_write(path: str, text: str, mode: int = 0o644):
    d = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ---------- Kommandozeile ----------

def reserved(a) -> set[int]:
    return {a.port, a.public_port, a.server_port, a.server_public_port}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="frontdoor.py")
    p.add_argument("command", choices=["render", "validate", "list", "write", "zone"])
    p.add_argument("--sites-dir", default="/etc/pocket-concierge/sites.d")
    p.add_argument("--root", default=os.path.expanduser("~"), help="erlaubte Wurzel für statische Seiten")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--public-port", type=int, default=8081)
    p.add_argument("--server-port", type=int, default=8000)
    p.add_argument("--server-public-port", type=int, default=8001)
    p.add_argument("--out-dir")
    p.add_argument("--runtime-dir", default="/run/pocket-frontdoor")
    p.add_argument("--mime-types", default="/etc/nginx/mime.types")
    p.add_argument("--access-log", default="syslog", help="syslog, off oder ein Dateipfad")
    p.add_argument("--broker-socket", default="", help="Web-Socket des Rechte-Brokers (leer = aus)")
    p.add_argument("--karten-socket", default="", help="Web-Socket des Kartenverteilers (Spec 023, leer = aus)")
    p.add_argument("--eingang-socket", default="", help="Web-Socket der Eingangs-Queue (Spec 024, leer = aus)")
    p.add_argument("--broker-public", choices=["0", "1"], default="1",
                   help="Rechte-Broker öffentlich für den Eigentümer (Spec 018); 0 = nur Tailnet")
    p.add_argument("--devices-public", choices=["0", "1"], default="0",
                   help="R1-Seite und Geräte-API öffentlich, nur mit Geräteschlüssel (Spec 028 B); 0 = nur Tailnet")
    p.add_argument("--files-max-mb", type=int, default=0,
                   help="Ablage für Dateien (Spec 058): Grenze je Upload in MB, 0 = keine Upload-Location")
    p.add_argument("--tailnet-socket", default="",
                   help="Spec 065: Tailnet-Eingang nur an diesem Unix-Socket (Ziel von tailscale serve), leer = 127.0.0.1:--port")
    p.add_argument("--server-socket", default="",
                   help="Spec 065: pocket-server für den Tailnet-Block über diesen Unix-Socket, leer = TCP --server-port")
    p.add_argument("--entrance", choices=["separate", "shared"], default="separate",
                   help="separate: Tailnet und öffentlich an eigenen Ports; shared: ein Eingang an --port (Spec 015)")
    p.add_argument("--name", default="")
    p.add_argument("--type", default="")
    p.add_argument("--target", default="")
    p.add_argument("--title", default="")
    p.add_argument("--zone", default="public")
    p.add_argument("--spa", default="1")
    p.add_argument("--strip", default="0")
    p.add_argument("--replace", action="store_true")
    a = p.parse_args(argv)
    if not 0 <= a.files_max_mb <= 10240:
        print("--files-max-mb: 0 bis 10240", file=sys.stderr)
        return 1
    if a.eingang_socket and not SAFE_PATH.fullmatch(a.eingang_socket):
        print("--eingang-socket: absoluter Pfad aus A–Z, a–z, 0–9 und ._/@+-", file=sys.stderr)
        return 1
    if a.karten_socket and not SAFE_PATH.fullmatch(a.karten_socket):
        print("--karten-socket: absoluter Pfad aus A–Z, a–z, 0–9 und ._/@+-", file=sys.stderr)
        return 1
    for opt, val in (("--tailnet-socket", a.tailnet_socket), ("--server-socket", a.server_socket)):
        if val and not SAFE_PATH.fullmatch(val):
            print(f"{opt}: absoluter Pfad aus A–Z, a–z, 0–9 und ._/@+-", file=sys.stderr)
            return 1
    if a.broker_socket and not SAFE_PATH.fullmatch(a.broker_socket):
        print("--broker-socket: absoluter Pfad aus A–Z, a–z, 0–9 und ._/@+-", file=sys.stderr)
        return 1

    if a.command == "write":
        fields = {"NAME": a.name, "TITLE": clean_title(a.title, a.name), "TYPE": a.type, "TARGET": a.target,
                  "ZONE": a.zone, "SPA": a.spa if a.type == "static" else "", "STRIP": a.strip if a.type == "upstream" else ""}
        try:
            make_site(fields, a.root, reserved(a))
        except SiteError as e:
            print(f"pocket-site: {e}", file=sys.stderr)
            return 2
        path = os.path.join(a.sites_dir, f"{a.name}.conf")
        if os.path.exists(path) and not a.replace:
            print(f"pocket-site: Seite '{a.name}' gibt es schon (ersetzen mit --replace)", file=sys.stderr)
            return 3
        os.makedirs(a.sites_dir, exist_ok=True)
        atomic_write(path, site_file(fields))
        return 0

    if a.command == "zone":
        path = os.path.join(a.sites_dir, f"{a.name}.conf")
        try:
            check_name(a.name)
            if not os.path.isfile(path):
                raise SiteError(f"Seite '{a.name}' gibt es nicht")
            fields = parse_file(path)
            fields["ZONE"] = a.zone
            make_site(fields, a.root, reserved(a))
        except (SiteError, OSError, UnicodeDecodeError) as e:
            print(f"pocket-site: {e}", file=sys.stderr)
            return 2
        atomic_write(path, site_file(fields))
        return 0

    sites, errors = load_sites(a.sites_dir, a.root, reserved(a))
    if a.command == "validate":
        if a.name:
            errors = [e for e in errors if e[0] == f"{a.name}.conf"]
        for fn, err in errors:
            print(f"ungültig: {fn}: {err}", file=sys.stderr)
        return 1 if errors else 0
    if a.command == "list":
        print(f"{'NAME':<16} {'TYP':<9} {'ZONE':<13} {'ERREICHBAR':<32} {'TITEL':<24} ZIEL")
        for s in sites:
            target = s.target if s.type == "static" else f"http://{s.target}"
            print(f"{s.name:<16} {s.type:<9} {s.zone:<13} {ZONE_LABEL[s.zone]:<32} {s.title[:24]:<24} {target}")
        for fn, err in errors:
            print(f"{fn:<16} UNGÜLTIG: {err}")
        return 0
    # render
    if not a.out_dir:
        print("--out-dir fehlt", file=sys.stderr)
        return 1
    for fn, err in errors:
        print(f"Frontdoor: Seite übersprungen: {fn}: {err}", file=sys.stderr)
    os.makedirs(a.out_dir, exist_ok=True)
    atomic_write(os.path.join(a.out_dir, "nginx.conf"), render(sites, a))
    atomic_write(os.path.join(a.out_dir, "sites.json"), sites_json(sites, bool(a.broker_socket), broker_public(a),
                                                                       bool(karten_socket(a)),
                                                                       bool(eingang_socket(a))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
