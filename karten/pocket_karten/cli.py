"""Werkzeug am Server (Spec 023): Status, Geräte und Matrix ohne Web-Seite.

    python -m pocket_karten.cli status
    python -m pocket_karten.cli geraet list|add --name N --art web|playdate|picpak [--zugang Z]|sperren ID|entsperren ID
    python -m pocket_karten.cli matrix heute|abend <geraet> an|aus   (Spec 040: nur diese zwei)
    python -m pocket_karten.cli pruefen            Protokollkette prüfen

Arbeitet direkt auf der Datenbank (gleiche Kennung wie der Dienst); Akteur im Protokoll ``admin``.
Schlüssel erscheinen nur einmal bei ``geraet add``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys

from .config import Config
from .core import KartenError, Verteiler


def fmt(ts) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%d.%m. %H:%M") if ts else "–"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pocket-karten")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    g = sub.add_parser("geraet")
    g.add_argument("aktion", choices=["list", "add", "sperren", "entsperren"])
    g.add_argument("id", nargs="?")
    g.add_argument("--name", default="")
    g.add_argument("--art", default="playdate")
    g.add_argument("--zugang", default="")
    m = sub.add_parser("matrix")
    m.add_argument("typ")
    m.add_argument("geraet")
    m.add_argument("wert", choices=["an", "aus"])
    sub.add_parser("pruefen")
    a = p.parse_args(argv)
    cfg = Config.from_env()
    if not (cfg.data / "karten.db").exists():
        # Nie hier anlegen: die Bestandsübernahme braucht die Umgebung des Dienstes (PDC_TOKEN, Rahmen)
        print("Kartenverteiler: noch keine Daten (Dienst pocket-karten noch nicht gestartet)")
        return 0 if a.cmd == "status" else 1
    v = Verteiler(cfg)
    try:
        if a.cmd == "status":
            o = v.overview()
            print(f"Kartenverteiler: {len(o['geraete'])} Geräte, PicPak {o['modus']['picpak']}")
            for d in o["geraete"]:
                warn = " (gemeinsames Token aktiv: neu koppeln und sperren)" if d["gemeinsames_token"] else ""
                print(f"  {d['name']} [{d['art']}] {d['zustand']}, {'online' if d['online'] else 'offline'}, "
                      f"zuletzt {fmt(d['zuletzt'])}, nächstes Aufwachen {fmt(d['naechstes_wecken'])}{warn}")
        elif a.cmd == "geraet" and a.aktion == "list":
            for d in v.overview()["geraete"]:
                print(f"{d['id']}  {d['name']}  {d['art']}  {d['freigabe']}  {d['zustand']}")
        elif a.cmd == "geraet" and a.aktion == "add":
            dev, key = v.create_device("admin", a.name, a.art, zugang=a.zugang)
            print(f"Gerät {dev} angelegt.")
            if key:
                print(f"Schlüssel (nur jetzt sichtbar): {key}")
        elif a.cmd == "geraet":
            if not a.id:
                print("Geräte-ID fehlt", file=sys.stderr)
                return 2
            v.update_device("admin", a.id, zustand="gesperrt" if a.aktion == "sperren" else "aktiv")
            print(f"Gerät {a.id}: {a.aktion}")
        elif a.cmd == "matrix":
            v.set_matrix("admin", a.typ, a.geraet, a.wert == "an")
            print(f"{a.typ} × {a.geraet}: {a.wert}")
        elif a.cmd == "pruefen":
            print(f"Protokoll: {v.store.verify()}")
    except KartenError as e:
        print(f"Fehler: {e.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
