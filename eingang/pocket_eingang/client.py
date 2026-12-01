#!/usr/bin/env python3
"""Befehle `pocket-queue` und `pocket-ausgang` (Spec 024, contracts/cli.md). Nur Standardbibliothek.

    client.py queue <befehl> …       (host/bin/pocket-queue)
    client.py ausgang <befehl> …     (host/bin/pocket-ausgang)

Spricht HTTP mit dem Rollen-Socket der Eingangs-Queue (PQE_ROLE_SOCKET); die Identität ergibt sich dort aus
dem Prozess, nicht aus Angaben hier. Exit: 0 ok, 1 Fehler, 2 Aufruf, 3 nicht gefunden, 4 Konflikt,
69 Dienst nicht erreichbar, 75 Quota-Pause, 77 keine Berechtigung.
"""
from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import os
import socket
import sys
from urllib.parse import quote, urlencode

SOCKET = os.environ.get("PQE_ROLE_SOCKET") or "/run/pocket-eingang/rolle.sock"
STATE_LABEL = {"received": "abgelegt", "transcribed": "transkribiert", "triaged": "eingeordnet",
               "queued": "wartet", "in_progress": "in Arbeit", "done": "erledigt", "parked": "geparkt",
               "error": "Fehler"}
EXIT = {400: 2, 403: 77, 404: 3, 409: 4, 413: 2, 423: 75}


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 30):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class Failed(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def call(method: str, path: str, body: dict | None = None, query: dict | None = None) -> dict:
    if query:
        path += "?" + urlencode({k: v for k, v in query.items() if v not in (None, "", 0, False)})
    try:
        con = UnixConnection(SOCKET)
        data = json.dumps(body).encode() if body is not None else None
        con.request(method, path, body=data, headers={"Content-Type": "application/json"} if data else {})
        resp = con.getresponse()
        raw = resp.read()
    except OSError as e:
        raise Failed(69, f"Eingangs-Queue nicht erreichbar ({SOCKET}): {type(e).__name__}") from None
    try:
        out = json.loads(raw or b"{}")
    except ValueError:
        out = {}
    if resp.status != 200:
        msg = out.get("message") or out.get("error") or out.get("detail") or f"HTTP {resp.status}"
        raise Failed(EXIT.get(resp.status, 1), str(msg))
    return out


def when(ts) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%d.%m. %H:%M") if ts else "–"


def read_text(args_text: list[str]) -> str:
    if not args_text or args_text == ["-"]:
        return sys.stdin.read()
    return " ".join(args_text)


def line(e: dict) -> str:
    flag = "!" if e.get("dringend") else " "
    place = f"#{e['platz']}" if e.get("platz") else "  "
    what = e.get("kurz") or " ".join((e.get("text") or "").split())[:70]
    extra = f" [{e.get('park_grund')}]" if e.get("zustand") == "parked" else ""
    return (f"{flag} {e['id']:<14} {place:>3} {STATE_LABEL.get(e['zustand'], e['zustand']):<13} "
            f"{e.get('thema') or '-':<16} {e.get('typ') or '-':<8} {what}{extra}")


def show_entry(e: dict) -> None:
    print(f"Eintrag {e['id']} (#{e['seq']}, {e['art']}, von {e.get('geraet') or '?'}, {when(e.get('erstellt'))})")
    print(f"Zustand: {STATE_LABEL.get(e['zustand'], e['zustand'])}" +
          (f" ({e['park_grund']})" if e.get("park_grund") else "") + (f", Platz {e['platz']}" if e.get("platz") else ""))
    if e.get("thema"):
        print(f"Einordnung ({e.get('einordnung')}): Thema {e['thema']}, {e.get('typ')}, "
              f"{'dringend' if e.get('dringend') else 'normal'}, für {e.get('ziel_rolle')}")
    if e.get("warnung"):
        print(f"Warnung: {e['warnung']} (maskiert)")
    if e.get("notiz"):
        print(f"Notiz: {e['notiz']}")
    print("\n" + (e.get("text") or "(noch kein Text)"))
    if e.get("verlauf"):
        print("\nVerlauf:")
        for v in e["verlauf"]:
            print(f"  {when(v['ts'])}  {v.get('von') or '–'} → {v['nach']}  {v['grund']}  ({v['akteur']})")


def queue_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="pocket-queue", description="Eingangs-Queue steuern (Spec 024)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("list")
    s.add_argument("--zustand", default="")
    s.add_argument("--thema", default="")
    s.add_argument("--alle", action="store_true")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("show")
    s.add_argument("id")
    s.add_argument("--json", action="store_true")
    for name in ("next", "claim"):
        s = sub.add_parser(name)
        s.add_argument("--max", type=int, default=0)
        s.add_argument("--thema", default="")
        s.add_argument("--json", action="store_true")
    s = sub.add_parser("done")
    s.add_argument("ids", nargs="+")
    s.add_argument("--notiz", default="")
    s = sub.add_parser("park")
    s.add_argument("ids", nargs="+")
    s.add_argument("--grund", required=True, choices=["rueckfrage", "bestaetigung", "quota", "spaeter"])
    s.add_argument("--notiz", default="")
    s = sub.add_parser("requeue")
    s.add_argument("ids", nargs="+")
    s = sub.add_parser("error")
    s.add_argument("id")
    s.add_argument("--grund", required=True)
    s = sub.add_parser("prio")
    s.add_argument("id")
    s.add_argument("wert", choices=["dringend", "normal"])
    s = sub.add_parser("reorder")
    s.add_argument("id")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--vor", default="")
    g.add_argument("--nach", default="")
    g.add_argument("--platz", type=int, default=0)
    s.add_argument("--thema", default="")
    s = sub.add_parser("thema")
    s.add_argument("name")
    s.add_argument("--platz", type=int, default=0)
    s.add_argument("--titel", default="")
    s = sub.add_parser("merge")
    s.add_argument("ziel")
    s.add_argument("ids", nargs="+")
    s = sub.add_parser("add")
    s.add_argument("--thema", default="")
    s.add_argument("--dringend", action="store_true")
    s.add_argument("text", nargs="*")
    s = sub.add_parser("note")
    s.add_argument("id")
    s.add_argument("text", nargs="+")
    a = p.parse_args(argv)

    if a.cmd == "status":
        st = call("GET", "/v1/status")
        if a.json:
            print(json.dumps(st, ensure_ascii=False, indent=1))
            return 0
        if not st.get("steuern"):
            print(f"Eingangs-Queue erreichbar; {st.get('quelle')} darf sie nicht steuern (nur den Ausgang).")
            return 0
        z = st["zustaende"]
        print(f"Eingangs-Queue: {z['queued']} wartend ({st.get('dringend', 0)} dringend), {z['in_progress']} in Arbeit, "
              f"{z['parked']} geparkt, {z['error']} Fehler, {st['triage_offen']} vor der Triage, "
              f"{z['received'] + z['transcribed']} vor der Einordnung (Transkription bzw. Triage); "
              f"Quota {st.get('quota')}, Triage {st.get('triage')}")
        if st["themen"]:
            print("Wartend je Thema: " + ", ".join(f"{k} {v}" for k, v in st["themen"].items()))
        if st["batch"]:
            print("Offener Batch: " + ", ".join(st["batch"]))
        return 0
    if a.cmd == "list":
        out = call("GET", "/v1/eingaben", query={"zustand": a.zustand, "thema": a.thema, "alle": int(a.alle)})
        if a.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            for e in out["eintraege"]:
                print(line(e))
            if not out["eintraege"]:
                print("Nichts.")
        return 0
    if a.cmd == "show":
        e = call("GET", f"/v1/eingaben/{quote(a.id)}")
        print(json.dumps(e, ensure_ascii=False, indent=1)) if a.json else show_entry(e)
        return 0
    if a.cmd == "next":
        out = call("GET", "/v1/naechste", query={"max": a.max, "thema": a.thema})
        if a.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            print(f"Quota: {out['quota']}")
            for e in out["eintraege"]:
                print(line(e))
        return 0
    if a.cmd == "claim":
        out = call("POST", "/v1/claim", {"max": a.max, "thema": a.thema})
        if a.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return 0
        if not out["eintraege"]:
            print(f"Nichts gezogen: {out.get('hinweis', 'nichts wartet')}.")
            return 0
        print(f"Batch {out['batch']} mit {len(out['eintraege'])} Einträgen (danach je Eintrag: pocket-queue done|park):")
        for e in out["eintraege"]:
            print("\n---")
            show_entry(e)
        return 0
    if a.cmd in ("done", "park", "requeue"):
        for i in a.ids:
            body = {"aktion": a.cmd}
            if a.cmd == "park":
                body.update(grund=a.grund, notiz=a.notiz)
            if a.cmd == "done":
                body["notiz"] = a.notiz
            out = call("POST", f"/v1/eingaben/{quote(i)}/aktion", body)
            print(f"{i}: {STATE_LABEL.get(out['zustand'], out['zustand'])}")
        return 0
    if a.cmd == "error":
        call("POST", f"/v1/eingaben/{quote(a.id)}/aktion", {"aktion": "error", "grund": a.grund})
        print(f"{a.id}: Fehler")
        return 0
    if a.cmd == "prio":
        call("POST", f"/v1/eingaben/{quote(a.id)}/aktion", {"aktion": "prio", "wert": a.wert})
        print(f"{a.id}: {a.wert}")
        return 0
    if a.cmd == "note":
        call("POST", f"/v1/eingaben/{quote(a.id)}/aktion", {"aktion": "note", "notiz": " ".join(a.text)})
        print(f"{a.id}: Notiz gesetzt")
        return 0
    if a.cmd == "reorder":
        out = call("POST", "/v1/reorder", {"id": a.id, "vor": a.vor, "nach": a.nach, "platz": a.platz,
                                           "thema": a.thema})
        print(f"{a.id}: Thema {out['thema']}, Platz {out.get('platz') or '–'}")
        return 0
    if a.cmd == "thema":
        out = call("POST", "/v1/themen", {"name": a.name, "platz": a.platz, "titel": a.titel})
        print(f"Thema {out['thema']} geändert")
        return 0
    if a.cmd == "merge":
        call("POST", "/v1/merge", {"ziel": a.ziel, "ids": a.ids})
        print(f"In {a.ziel} zusammengelegt: {', '.join(a.ids)}")
        return 0
    if a.cmd == "add":
        text = read_text(a.text).strip()
        if not text:
            print("Leerer Text", file=sys.stderr)
            return 2
        out = call("POST", "/v1/eingaben", {"art": "chat", "text": text, "thema": a.thema, "dringend": a.dringend})
        warn = f" (Warnung: {out['warnung']})" if out.get("warnung") else ""
        print(f"Eingereiht als {out['id']}{warn}")
        return 0
    return 2


def ausgang_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="pocket-ausgang", description="Ausgang: Meldungen und Fragen an den Nutzer")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add")
    s.add_argument("--art", required=True, choices=["meldung", "frage"])
    s.add_argument("--thema", default="")
    s.add_argument("--bezug", default="")
    s.add_argument("--rolle", default="")
    s.add_argument("text", nargs="*")
    sub.add_parser("kurz")
    s = sub.add_parser("list")
    s.add_argument("--status", default="")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("show")
    s.add_argument("id")
    s = sub.add_parser("status")
    s.add_argument("id")
    s.add_argument("wert", choices=["offen", "besprochen", "entschieden"])
    s.add_argument("--notiz", default="")
    s = sub.add_parser("import")
    s.add_argument("datei")
    s.add_argument("--ausfuehren", action="store_true")
    s.add_argument("--rolle", default="")
    a = p.parse_args(argv)

    if a.cmd == "add":
        text = read_text(a.text).strip()
        if not text:
            print("Leerer Text", file=sys.stderr)
            return 2
        out = call("POST", "/v1/ausgang", {"art": a.art, "text": text, "thema": a.thema, "bezug": a.bezug,
                                           "rolle": a.rolle})
        print(out["id"] + ("" if out.get("neu", True) else " (schon vorhanden)"))
        return 0
    if a.cmd == "kurz":
        z = call("GET", "/v1/ausgang/kurz")["zeile"]
        if z:
            print(z)
        return 0
    if a.cmd == "list":
        out = call("GET", "/v1/ausgang", query={"status": a.status})
        if a.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return 0
        for e in out["eintraege"]:
            print(f"{e['id']}  {when(e['erstellt'])}  {e['rolle']:<12} {e['art']:<8} {e['status']:<12} "
                  f"{' '.join(e['text'].split())[:80]}")
        if not out["eintraege"]:
            print("Nichts offen.")
        return 0
    if a.cmd == "show":
        e = call("GET", f"/v1/ausgang/{quote(a.id)}")
        print(f"{e['id']} ({e['art']}, {e['rolle']}, {when(e['erstellt'])}): {e['status']}")
        print(e["text"])
        if e.get("notiz"):
            print(f"Notiz: {e['notiz']}")
        return 0
    if a.cmd == "status":
        call("POST", f"/v1/ausgang/{quote(a.id)}", {"status": a.wert, "notiz": a.notiz})
        print(f"{a.id}: {a.wert}")
        return 0
    if a.cmd == "import":
        try:
            with open(a.datei, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            print(f"Datei nicht lesbar: {e}", file=sys.stderr)
            return 1
        out = call("POST", "/v1/ausgang/import", {"text": text, "ausfuehren": a.ausfuehren, "rolle": a.rolle})
        for e in out["erkannt"]:
            mark = "=" if e.get("doppelt") else "+"
            print(f"{mark} {e['rolle']:<12} {e['art']:<8} {e['status']:<12} {' '.join(e['text'].split())[:70]}")
        verb = "übernommen" if out["ausgefuehrt"] else "würden übernommen (Probelauf; echt mit --ausfuehren)"
        print(f"{out['neu']} neu {verb}, {out['doppelt']} schon vorhanden.")
        return 0
    return 2


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in ("queue", "ausgang"):
        print("Aufruf: client.py queue|ausgang …", file=sys.stderr)
        return 2
    try:
        return (queue_main if argv[0] == "queue" else ausgang_main)(argv[1:])
    except Failed as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
