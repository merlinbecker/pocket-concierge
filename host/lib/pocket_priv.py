#!/usr/bin/env python3
"""pocket-priv: privilegierte Aktion beim Rechte-Broker anfragen (Spec 016, nur mit Härtung H1).

    pocket-priv request <aktion> [param …] --zweck "wozu" [--wait 10m] [-- param …]
    pocket-priv status <nummer> [--wait 10m]
    pocket-priv list
    pocket-priv katalog

Der Broker erkennt die Rolle selbst (cgroup). Der Nutzer sieht den Befehl wörtlich auf /broker/ und gibt ihn
nach einer frischen Anmeldung über GitHub frei; ein root-Helfer führt ihn ohne Shell aus. Ausgabe der Aktion nach stdout, Meldungen nach stderr.
Parameter nur aus Buchstaben, Ziffern und @ % + = : , . / _ - (keine Leerzeichen, keine Shell-Zeichen).

Exit-Codes: 0 ausgeführt mit Exit 0, 1 ausgeführt mit anderem Exit-Code oder fehlgeschlagen, 2 Aufruf falsch,
69 Broker nicht erreichbar, 75 wartet noch auf Freigabe (später: pocket-priv status <nummer>),
77 abgelehnt, gesperrt, verfallen oder ohne Härtung H1.

Nur Standardbibliothek; Aufruf mit ``python3 -I``.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pocket_secret as ps  # noqa: E402

DONE = {"ausgeführt", "fehlgeschlagen", "abgelehnt", "verfallen", "abgebrochen"}
NOPERM = {"locked", "forbidden", "not_found", "priv_off", "denied"}


def err(text: str) -> None:
    print(f"pocket-priv: {text}", file=sys.stderr)


def api(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    status, _h, raw = ps.call(method, path, data, {"Content-Type": "application/json"} if data else None)
    try:
        obj = json.loads(raw or b"{}")
    except ValueError:
        obj = {"error": "?", "message": f"HTTP {status}"}
    return status, obj


def failed(obj: dict) -> int:
    code = obj.get("error", "?")
    err(f"{code}: {obj.get('message', '')}")
    if code == "bad_request":
        return 2
    if code in NOPERM:
        return 77
    return 75


def finish(r: dict) -> int:
    state = r.get("state")
    if state == "ausgeführt":
        out = r.get("output") or ""
        sys.stdout.write(out if out.endswith("\n") or not out else out + "\n")
        if r.get("truncated"):
            err("Ausgabe gekürzt (höchstens 64 KB)")
        err(f"#{r['id']} ausgeführt, Exit {r.get('exit_code')}")
        return 0 if r.get("exit_code") == 0 else 1
    if state == "fehlgeschlagen":
        err(f"#{r['id']} nicht ausgeführt: {r.get('reason') or 'Fehler'}")
        return 1
    if state in ("abgelehnt", "verfallen", "abgebrochen"):
        err(f"#{r['id']} {state}{': ' + r['reason'] if r.get('reason') else ''}")
        return 77
    err(f"#{r['id']} {state}: wartet auf Freigabe des Nutzers auf /broker/ (später: pocket-priv status {r['id']})")
    return 75


def wait_for(rid: int, seconds: int) -> int:
    deadline = time.monotonic() + seconds
    pause = 2.0
    while True:
        status, r = api("GET", f"/v1/priv/{rid}")
        if status != 200:
            return failed(r)
        if r.get("state") in DONE or time.monotonic() >= deadline:
            return finish(r)
        time.sleep(min(pause, max(0.5, deadline - time.monotonic())))
        pause = min(pause * 1.5, 15.0)


def cmd_request(a) -> int:
    status, r = api("POST", "/v1/priv/request", {"action": a.aktion, "params": a.params, "purpose": a.zweck})
    if status != 200:
        return failed(r)
    once = "nur einmalig" if r.get("once_only") else "einmalig oder für eine Zeitspanne"
    err(f"Anfrage #{r['id']} ({r.get('klass')}, {once}): {r.get('command')}")
    err(f"Hash {r.get('hash')}")
    if r.get("state") in DONE:
        return finish(r)
    if a.wait:
        return wait_for(r["id"], a.wait)
    return finish(r)


def cmd_status(a) -> int:
    if a.wait:
        return wait_for(a.nummer, a.wait)
    status, r = api("GET", f"/v1/priv/{a.nummer}")
    if status != 200:
        return failed(r)
    return finish(r)


def cmd_list(_a) -> int:
    status, r = api("GET", "/v1/priv")
    if status != 200:
        return failed(r)
    print(f"Identität: {r.get('identity')}")
    for g in r.get("grants", []):
        until = time.strftime("%Y-%m-%d %H:%M", time.localtime(g["expires"]))
        print(f"Freigabe #{g['id']}: {g['action']} (Hash {g['hash'][:16]}…) bis {until}")
    for q in r.get("requests", []):
        code = f", Exit {q['exit_code']}" if q.get("exit_code") is not None else ""
        print(f"#{q['id']} {q['state']}{code}: {q['action']} {' '.join(q.get('params') or [])}")
    return 0


def cmd_catalog(_a) -> int:
    import pocket_privd as pd    # nur zur Anzeige; ausführen und prüfen tut der Helfer selbst
    for a in pd.CATALOG.values():
        once = "nur einmalig" if a.once_only else "einmalig oder Zeitspanne"
        print(f"{a.usage():<48} {pd.CLASS_LABEL[a.klass]}, {once}: {a.title}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="pocket-priv", description="Privilegierte Aktion über den Broker (H1)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("request")
    r.add_argument("aktion")
    r.add_argument("params", nargs="*")
    r.add_argument("--zweck", "--purpose", dest="zweck", required=True)
    r.add_argument("--wait", type=ps.parse_wait, default=0)
    s = sub.add_parser("status")
    s.add_argument("nummer", type=int)
    s.add_argument("--wait", type=ps.parse_wait, default=0)
    sub.add_parser("list")
    sub.add_parser("katalog")
    argv = list(sys.argv[1:] if argv is None else argv)
    tail: list[str] = []
    if "--" in argv:             # alles nach -- sind Parameter (auch mit -), z. B. für raw
        i = argv.index("--")
        argv, tail = argv[:i], argv[i + 1:]
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if tail:
        if a.cmd != "request":
            err("-- nur bei request")
            return 2
        a.params = list(a.params) + tail
    try:
        return {"request": cmd_request, "status": cmd_status, "list": cmd_list, "katalog": cmd_catalog}[a.cmd](a)
    except ps.Unreachable as e:
        err(str(e))
        return 69
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
