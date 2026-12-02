"""Tageskarte als Vorschau auf /karten/ (Spec 043): aktuelle Fassung von ``heute`` als Tile-Raster je Profil.

Nur lesen: keine Prüfung (``Verteiler.check``), kein Auftrag, nichts gespeichert. Die Bilder liefert der vorhandene
Endpunkt ``/karten/api/vorschau/<seq>?profil=…``; er rendert dieselbe Fassung mit derselben Funktion, darum passen
Raster und Bild Zelle für Zelle.
"""
from __future__ import annotations

import json

# Reihenfolge auf der Seite; Titel nur zur Anzeige
PROFILES = (("playdate-400x240", "Playdate und Web"), ("r1-240x282", "Rabbit R1"), ("picpak-400x300", "PicPak"))


def today_version(v):
    """Aktuelle Fassung der Tageskarte: ``heute-T`` des Rahmentags (gleich welche Quelle, auch vorgerollt), sonst
    die jüngste Fassung irgendeiner Karte vom Typ ``heute``. Zeile oder None."""
    key = v.cfg.refresh_rules.get("heute", "heute-{T}").replace("{T}", v.frame_day().isoformat())
    return v.store.one("SELECT k.schluessel, k.quelle, k.vorgerollt, f.seq, f.ts, f.body, f.abgeleitet "
                       "FROM karten k JOIN fassungen f ON f.seq=k.aktuell WHERE k.typ='heute' "
                       "ORDER BY (k.schluessel=?) DESC, f.seq DESC LIMIT 1", (key,)), key


def _labels(tm, cells) -> dict[str, dict]:
    out = {}
    for n in sorted(set(cells)):
        if n in tm.char_of:
            ch, bold = tm.char_of[n]
            out[str(n)] = {"zeichen": ch, "fett": bold}
        elif n in tm.name_of:
            out[str(n)] = {"glyph": tm.name_of[n]}
    return out


def day_preview(v) -> dict:
    import tileraster  # noqa: PLC0415  (server/, nur Standardbibliothek)
    from tileraster.tilemap import tilemap  # noqa: PLC0415
    row, key = today_version(v)
    tm = tilemap()
    out = {"tag": v.frame_day().isoformat(), "zelle": list(tm.cell), "karte": None, "profile": []}
    if row is None:
        out["hinweis"] = ("Noch keine Tageskarte. Sobald der Concierge eine Karte „heute“ liefert, erscheint sie "
                          "hier in allen Profilen.")
        return out
    card = json.loads(row["body"])
    card.update({"id": row["seq"], "ts": int(row["ts"])})   # wie Verteiler.version (Vorschau-Endpunkt)
    out["karte"] = {"seq": row["seq"], "schluessel": row["schluessel"] or "", "quelle": row["quelle"],
                    "vorgerollt": row["vorgerollt"] or "", "abgeleitet": bool(row["abgeleitet"]),
                    "ts": int(row["ts"]), "von_heute": row["schluessel"] == key}
    if row["schluessel"] != key:
        out["hinweis"] = f"Für heute ({out['tag']}) gibt es noch keine Tageskarte; gezeigt wird die letzte."
    for name, title in PROFILES:
        prof = tileraster.PROFILES[name]
        r = tileraster.render(card, name)
        out["profile"].append({
            "profil": name, "titel": title, "variante": tileraster.variant_for(name),
            "bildschirm": list(prof.screen), "versatz": list(prof.offset),
            "raster": tileraster.to_wire(r), "bild": f"vorschau/{row['seq']}?profil={name}",
            "zeichen": _labels(tm, (t & 0x0FFF for t in r.t)),
        })
    return out
