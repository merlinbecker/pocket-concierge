#!/usr/bin/env python3
"""pocket-secret: Geheimnisse über den Rechte-Broker anfragen und benutzen, ohne sie zu sehen (Spec 005).

    pocket-secret request <name> --zweck "wozu" [--dauer 7d]
    pocket-secret list
    pocket-secret status
    pocket-secret http <name> <METHODE> <url|/pfad> [--data-file datei] [--header 'Name: Wert']...
                       [-o ausgabe] [--wait 10m]

Der Broker erkennt die Rolle selbst (SO_PEERCRED, cgroup). Bei ``http`` setzt er das Token ein, führt den
Request aus und gibt Status und bereinigte Antwort zurück: Body nach stdout bzw. ``-o``, Status nach stderr.
Platzhalter wie ``{frame_id}`` im Pfad füllt der Broker aus den Attributen des Geheimnisses.

Exit-Codes: 0 Erfolg (HTTP 2xx/3xx), 1 Ziel antwortet mit Fehler (4xx/5xx), 2 Aufruf falsch,
69 Broker nicht erreichbar, 75 Tresor versiegelt bzw. nicht bereit (später erneut), 77 nicht erlaubt
(keine Freigabe, gesperrt, Ziel passt nicht).

Nur Standardbibliothek; Aufruf mit ``python3 -I``.
"""
import argparse
import http.client
import json
import os
import re
import socket
import sys
import time

SOCKET = os.environ.get("PKB_ROLE_SOCKET", "/run/pocket-broker/role.sock")
TEMPFAIL = {"sealed", "unavailable", "uninitialized", "rate_limited", "timeout", "paused"}
NOPERM = {"locked", "no_grant", "binding", "forbidden", "not_found", "denied"}
MAX_WAIT = 30 * 60


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 120.0):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self.path)
        self.sock = s


class Unreachable(Exception):
    pass


def call(method: str, path: str, body: bytes | None = None, headers: dict | None = None):
    conn = UnixConnection(SOCKET)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        r = conn.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
    except (OSError, http.client.HTTPException) as e:
        raise Unreachable(f"Broker nicht erreichbar ({type(e).__name__}): läuft pocket-broker?") from None
    finally:
        conn.close()


def fail(status: int, headers: dict, data: bytes) -> int:
    try:
        err = json.loads(data)
        code, msg = err.get("error", "?"), err.get("message", "")
    except ValueError:
        code, msg = "?", f"HTTP {status}"
    print(f"pocket-secret: {code}: {msg}", file=sys.stderr)
    if code in TEMPFAIL:
        return 75
    if code in NOPERM:
        return 77
    return 2 if code == "bad_request" else 1


def parse_wait(value: str) -> int:
    m = re.fullmatch(r"(\d+)([smh]?)", value or "")
    if not m:
        raise argparse.ArgumentTypeError("Dauer wie 90s, 10m, 1h")
    secs = int(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600}[m.group(2)]
    return min(secs, MAX_WAIT)


def wait_ready(seconds: int) -> bool:
    end = time.monotonic() + seconds
    while True:
        try:
            status, _h, data = call("GET", "/v1/status")
            if status == 200 and json.loads(data).get("vault") == "ready":
                return True
        except (Unreachable, ValueError):
            pass
        if time.monotonic() >= end:
            return False
        time.sleep(min(5, max(0.1, end - time.monotonic())))


def cmd_http(a) -> int:
    headers = {}
    for h in a.header or []:
        name, sep, value = h.partition(":")
        if not sep or not name.strip():
            print("pocket-secret: --header 'Name: Wert'", file=sys.stderr)
            return 2
        headers[name.strip()] = value.strip()
    body = b""
    if a.data_file:
        try:
            with open(a.data_file, "rb") as f:
                body = f.read()
        except OSError as e:
            print(f"pocket-secret: Datei nicht lesbar: {e.strerror}", file=sys.stderr)
            return 2
    req = {"X-PKB-Secret": a.name, "X-PKB-Method": a.method.upper(), "X-PKB-Target": a.url,
           "X-PKB-Headers": json.dumps(headers, ensure_ascii=True), "Content-Type": "application/octet-stream"}
    deadline = time.monotonic() + (a.wait or 0)
    while True:
        status, h, data = call("POST", "/v1/http", body=body, headers=req)
        if status == 200 or h.get("x-pkb-error") not in ("sealed", "unavailable", "uninitialized") or not a.wait:
            break
        left = int(deadline - time.monotonic())
        if left <= 0 or not wait_ready(left):
            break
    if status != 200:
        return fail(status, h, data)
    up = int(h.get("x-pkb-status", "0") or 0)
    if a.output:
        with open(a.output, "wb") as f:
            f.write(data)
    else:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    note = " (Antwort gekürzt)" if h.get("x-pkb-truncated") == "1" else ""
    print(f"HTTP {up}{note}", file=sys.stderr)
    if a.verbose:
        try:
            for k, v in json.loads(h.get("x-pkb-upstream-headers", "{}")).items():
                print(f"< {k}: {v}", file=sys.stderr)
        except ValueError:
            pass
    return 0 if 200 <= up < 400 else 1


def cmd_request(a) -> int:
    body = json.dumps({"secret": a.name, "purpose": a.zweck, "duration": a.dauer}).encode()
    status, h, data = call("POST", "/v1/request", body=body, headers={"Content-Type": "application/json"})
    if status != 200:
        return fail(status, h, data)
    r = json.loads(data)
    print(f"Anfrage #{r['id']} {'aktualisiert' if r.get('updated') else 'gestellt'}: wartet auf Freigabe durch den Nutzer.")
    return 0


def cmd_list(_a) -> int:
    status, h, data = call("GET", "/v1/list")
    if status != 200:
        return fail(status, h, data)
    d = json.loads(data)
    print(f"Identität: {d['identity']}")
    print("Freigaben:")
    for g in d["grants"]:
        until = time.strftime("%Y-%m-%d %H:%M", time.localtime(g["expires"])) if g["expires"] else "bis Widerruf"
        print(f"  {g['secret']:<28} benutzen  bis {until}")
    if not d["grants"]:
        print("  (keine)")
    print("Anfragen:")
    for r in d["requests"]:
        print(f"  #{r['id']:<4} {r['secret']:<28} {r['state']}{' – ' + r['reason'] if r.get('reason') else ''}")
    if not d["requests"]:
        print("  (keine)")
    print("Geheimnisse (Namen):")
    for s in d["secrets"]:
        attrs = f"  Platzhalter: {', '.join('{' + x + '}' for x in s['attributes'])}" if s["attributes"] else ""
        print(f"  {s['name']:<28} {','.join(s['methods'])} {' '.join(s['paths'])}{attrs}")
    return 0


def cmd_status(_a) -> int:
    status, h, data = call("GET", "/v1/status")
    if status != 200:
        return fail(status, h, data)
    d = json.loads(data)
    print(f"Identität: {d['identity']}  Tresor: {d['vault']}  Sperre: {'aktiv' if d['locked'] else 'aus'}")
    return 0 if d["vault"] == "ready" and not d["locked"] else 75


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="pocket-secret", description="Geheimnisse über den Rechte-Broker nutzen")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("request", help="Zugang zu einem Geheimnis anfragen")
    r.add_argument("name")
    r.add_argument("--zweck", "--purpose", required=True)
    r.add_argument("--dauer", "--for", default="7d")
    sub.add_parser("list", help="eigene Freigaben und Anfragen")
    sub.add_parser("status", help="Tresor und Sperre")
    h = sub.add_parser("http", help="HTTP-Request mit eingesetztem Geheimnis")
    h.add_argument("name")
    h.add_argument("method")
    h.add_argument("url")
    h.add_argument("--data-file")
    h.add_argument("--header", "-H", action="append")
    h.add_argument("-o", "--output")
    h.add_argument("--wait", type=parse_wait, default=0)
    h.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)
    try:
        return {"request": cmd_request, "list": cmd_list, "status": cmd_status, "http": cmd_http}[a.cmd](a)
    except Unreachable as e:
        print(f"pocket-secret: {e}", file=sys.stderr)
        return 69


if __name__ == "__main__":
    sys.exit(main())
