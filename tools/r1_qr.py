#!/usr/bin/env python3
"""QR-Code für die R1-Creation (Spec 028 B): Inhalt im Format des Rabbit Creations SDK
(qr/final/js/app.js: JSON mit title, url, description, iconUrl, themeColor).

Die URL der Creation ist ``<adresse>/r1/#k=<geräteschlüssel>``: Der Schlüssel steht im Fragment, geht also
nie an den Server und in kein Protokoll; die Creation übernimmt ihn und entfernt ihn sofort aus der Adresse.

Der Schlüssel kommt über die Standardeingabe (nicht als Argument, damit er nicht in der Shell-Historie
oder in der Prozessliste steht). Gezeichnet wird mit ``qrencode``, falls vorhanden, sonst nur das JSON.
Nie einen Online-Generator nutzen: Der QR-Code enthält den Geräteschlüssel.

    python3 tools/r1_qr.py --url https://<host>/r1/            # fragt nach dem Schlüssel
    python3 tools/r1_qr.py --url https://<host>/r1/ --png r1.png < schluessel.txt
"""
import argparse
import getpass
import json
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

KEY_RE = re.compile(r"pkd_[A-Za-z0-9_-]{8,200}")


def payload(url: str, key: str, title: str = "Pocket Concierge") -> dict:
    """JSON für den QR-Code; wirft ValueError bei ungültiger URL oder ungültigem Schlüssel."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment:
        raise ValueError("URL muss https://<host>/r1/ sein (ohne Query und Fragment)")
    if not KEY_RE.fullmatch(key):
        raise ValueError("kein Geräteschlüssel (pkd_…)")
    base = url if url.endswith("/") else url + "/"
    return {"title": title[:40], "url": f"{base}#k={key}", "description": "Karten und Diktat",
            "iconUrl": "", "themeColor": "#000000"}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--url", required=True, help="Adresse der Creation, z. B. https://<host>/r1/")
    p.add_argument("--title", default="Pocket Concierge")
    p.add_argument("--png", help="QR-Code als PNG-Datei statt im Terminal (braucht qrencode)")
    p.add_argument("--json", action="store_true", help="nur das JSON ausgeben")
    a = p.parse_args(argv)
    key = (getpass.getpass("Geräteschlüssel (pkd_…): ") if sys.stdin.isatty() else sys.stdin.readline()).strip()
    try:
        data = json.dumps(payload(a.url, key, a.title), ensure_ascii=False, separators=(",", ":"))
    except ValueError as e:
        print(f"r1_qr: {e}", file=sys.stderr)
        return 2
    qrencode = shutil.which("qrencode")
    if a.json or not qrencode:
        print(data)
        if not a.json:
            print("r1_qr: qrencode fehlt (z. B. apt install qrencode); JSON oben selbst als QR-Code zeichnen, "
                  "nie mit einem Online-Generator.", file=sys.stderr)
        return 0
    cmd = [qrencode, "-l", "L", "-o", a.png] if a.png else [qrencode, "-l", "L", "-t", "ANSIUTF8"]
    return subprocess.run(cmd, input=data.encode(), check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
