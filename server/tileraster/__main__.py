"""python -m tileraster --card karte.json --profile … [--variant …] (-o bild.png [--full] | --dump | --wire) | --update-golden"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import dump, render, to_png, to_wire, variant_for
from .grid import PROFILES

GOLDEN = Path(__file__).resolve().parent / "tests" / "golden"
CARDS = Path(__file__).resolve().parent / "tests" / "cards"


def golden_cases():
    for src in sorted(CARDS.glob("*.json")):
        card = json.loads(src.read_text(encoding="utf-8"))
        for prof in PROFILES:
            yield f"{src.stem}-{prof}", card, prof
    for prof in PROFILES:
        yield f"leerlauf-{prof}", None, prof


def golden_render(card, prof):
    return render(card, prof, stamp="Stand 13:00" if prof.startswith("picpak") else "")


def update_golden() -> list[Path]:
    GOLDEN.mkdir(parents=True, exist_ok=True)
    out = []
    for name, card, prof in golden_cases():
        r = golden_render(card, prof)
        (GOLDEN / f"{name}.json").write_text(json.dumps(to_wire(r), separators=(",", ":")) + "\n", encoding="utf-8")
        (GOLDEN / f"{name}.txt").write_text(dump(r), encoding="utf-8")
        out.append(GOLDEN / f"{name}.txt")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Karte als Tile-Raster (Spec 042)")
    ap.add_argument("--card", help="Karte als JSON-Datei oder - (Standardeingabe)")
    ap.add_argument("--profile", default="playdate-400x240", choices=sorted(PROFILES))
    ap.add_argument("--variant", help="Farbvariante (Standard: die des Profils)")
    ap.add_argument("--stamp", default="")
    ap.add_argument("-o", "--output", help="PNG schreiben")
    ap.add_argument("--full", action="store_true", help="PNG so hoch wie das ganze Raster (z. B. G1, zwei Seiten)")
    ap.add_argument("--dump", action="store_true", help="Textansicht des Rasters")
    ap.add_argument("--wire", action="store_true", help="Raster als JSON (Vertrag § 2)")
    ap.add_argument("--update-golden", action="store_true", help="Golden-Dateien der Tests neu schreiben")
    a = ap.parse_args(argv)
    if a.update_golden:
        for p in update_golden():
            print(p)
        return 0
    card = None
    if a.card:
        text = sys.stdin.read() if a.card == "-" else Path(a.card).read_text(encoding="utf-8")
        card = json.loads(text)
    r = render(card, a.profile, stamp=a.stamp)
    if a.output:
        Path(a.output).write_bytes(to_png(r, a.variant or variant_for(a.profile), full=a.full))
    if a.dump:
        print(dump(r), end="")
    if a.wire:
        print(json.dumps(to_wire(r), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
