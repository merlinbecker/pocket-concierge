"""Werkzeug am Server (Spec 023): Status, Geräte und Matrix ohne Web-Seite.

    python -m pocket_karten.cli status
    python -m pocket_karten.cli geraet list|add --name N --art web|playdate|r1|g1|app|picpak [--zugang Z]|sperren ID|entsperren ID
    python -m pocket_karten.cli matrix heute <geraet> an|aus   (Spec 041: nur die Tageskarte)
    python -m pocket_karten.cli pruefen            Protokollkette prüfen

Arbeitet direkt auf der Datenbank (gleiche Kennung wie der Dienst); Akteur im Protokoll ``admin``.
Schlüssel erscheinen nur einmal bei ``geraet add``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys

from . import frische
from .config import Config
from .core import PICPAK_PROFILE, KartenError, Verteiler


def fmt(ts) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%d.%m. %H:%M") if ts else "–"


PULL_WARN_AFTER = 3 * 3600


def pull_line(v: Verteiler, d: dict, mode: str, now: float | None = None) -> str:
    """Spec 039 (A012): letzter Bild-Abruf des Rahmens; Warnung nach 3 h ohne Abruf, nur zwischen erster und letzter
    Zeit seines Profils. Leer, solange es weder einen Abruf-Schlüssel noch den Modus pull gibt."""
    if not d.get("abruf_schluessel") and mode != "pull":
        return ""
    now = v.clock() if now is None else now
    last = d.get("letzter_abruf") or {}
    text = (f"letzter Abruf {fmt(last['ts'])} ({last.get('status')}, Ansicht {last.get('ansicht')})"
            if last.get("ts") else "noch kein Abruf")
    if not d.get("abruf_schluessel"):
        return text + " – WARNUNG: Modus pull, aber kein Abruf-Schlüssel (auf /karten/ ausstellen)"
    prof = d.get("aktualisierung") or {}
    times = sorted(prof.get("zeiten") or []) if prof.get("art") == "zeitplan" else []
    times = times or PICPAK_PROFILE["zeiten"]
    day = v.frame_day(now)
    h, m = (int(x) for x in times[0].split(":"))
    first = frische._at(day, h, m, v.tz).timestamp()   # noqa: SLF001
    in_window = now >= first and not frische.after_start(times[-1], now, v.tz)
    if in_window and now - max(last.get("ts") or 0, first) > PULL_WARN_AFTER:
        text += " – WARNUNG: seit über 3 h kein Abruf (PikPakFeeder, Netz oder Schlüssel prüfen)"
    return text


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
                if d["art"] == "picpak":
                    line = pull_line(v, d, o["modus"]["picpak"])
                    if line:
                        print(f"    {line}")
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
