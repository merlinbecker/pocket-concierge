"""Tageskarte als Vorschau auf /karten/ (Spec 043): aktuelle Fassung von ``heute`` als Tile-Raster je Profil.

Nur lesen: keine Prüfung (``Verteiler.check``), kein Auftrag, nichts gespeichert. Die Bilder liefert der vorhandene
Endpunkt ``/karten/api/vorschau/<seq>?profil=…``; er rendert dieselbe Fassung mit derselben Funktion, darum passen
Raster und Bild Zelle für Zelle.

Nachtrag 02.12.: das ganze Tileset der Tilemap als Bild je Farbvariante und Stil, mit Namen der Zellen.
"""
from __future__ import annotations

import json
from functools import lru_cache

# Reihenfolge auf der Seite; Titel nur zur Anzeige
PROFILES = (("playdate-400x240", "Playdate und Web"), ("r1-240x282", "Rabbit R1"), ("picpak-400x300", "PicPak"),
            ("g1-576x136", "Even G1"))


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
        # Spec 050: Die G1-Tageskarte ist zwei Seiten hoch; die Vorschau zeigt beide untereinander (Bild ``ganz``)
        full = r.h > prof.size[1]
        screen = [prof.screen[0], max(prof.screen[1], 2 * prof.offset[1] + r.h * tm.cell[1])] if full else prof.screen
        out["profile"].append({
            "profil": name, "titel": title, "variante": tileraster.variant_for(name),
            "bildschirm": list(screen), "versatz": list(prof.offset),
            "raster": tileraster.to_wire(r),
            "bild": f"vorschau/{row['seq']}?profil={name}" + ("&ganz=1" if full else ""),
            "zeichen": _labels(tm, (t & 0x0FFF for t in r.t)),
        })
    return out


# ---------- Tileset (Nachtrag 02.12.) ----------

def _variants(tm) -> list[str]:
    """mono und r1 (Profile mit zwei Farben), dann die PicPak-Varianten, wie ``variant_for`` sie kennt."""
    import tileraster  # noqa: PLC0415
    names = [tileraster.variant_for(n) for n, p in tileraster.PROFILES.items() if p.colors == 2]
    names += [tileraster.variant_for(n, theme) for n, p in tileraster.PROFILES.items() if p.colors > 2
              for theme in sorted(tileraster.THEMES, key=lambda t: (t != "rot", t))]
    return [n for i, n in enumerate(names) if n in tm.variants and n not in names[:i]]


def _styles(tm) -> dict[str, str]:
    raw = tm.meta.get("styles") or {"0": "normal", "1": "invertiert"}
    return {str(k): raw[k] for k in sorted(raw, key=int)}


def _all_labels(tm) -> dict[str, dict]:
    """Jede belegte Zelle: Zeichen mit Schrift (alle Schriften aus ``fonts``) oder Glyph-Name."""
    out: dict[str, dict] = {}
    for font, base in tm.fonts.items():
        for i, ch in enumerate(tm.chars):
            out.setdefault(str(base + i), {"zeichen": ch, "fett": font.startswith("bold"), "schrift": font})
    for n, name in tm.name_of.items():
        out[str(n)] = {"glyph": name}
    return dict(sorted(out.items(), key=lambda kv: int(kv[0])))


def tileset_info() -> dict:
    """Tileset der Tilemap für die Seite: Größe, Stile, Varianten mit Farben je Stil, Namen der Zellen."""
    from tileraster.tilemap import tilemap  # noqa: PLC0415
    tm = tilemap()
    styles = _styles(tm)
    variants = _variants(tm)
    return {"name": tm.meta.get("name", ""), "version": tm.meta.get("version", 0), "zelle": list(tm.cell),
            "spalten": tm.columns, "zeilen": tm.meta["rows"], "stile": styles,
            "varianten": [{"name": n, "farben": {s: tm.variants[n][s] for s in styles if s in tm.variants[n]}}
                          for n in variants],
            "standard": variants[0] if variants else "", "zeichen": _all_labels(tm), "bild": "tileset/bild"}


@lru_cache(maxsize=32)
def _tileset_png(image: str, variant: str, style: int) -> bytes:
    import tileraster  # noqa: PLC0415
    from tileraster.grid import Profile  # noqa: PLC0415
    from tileraster.tilemap import tilemap  # noqa: PLC0415
    tm = tilemap()
    cols, rows = tm.columns, tm.meta["rows"]
    cw, ch = tm.cell
    prof = Profile("tileset", (cols * cw, rows * ch), (cols, rows), (0, 0), None, variant, 4, False)
    r = tileraster.Raster(tm, prof, cols, rows, [n | style << 12 for n in range(1, cols * rows + 1)])
    return tileraster.to_png(r, variant)


def tileset_png(variant: str, style: str) -> bytes | None:
    """PNG der ganzen Tabelle in Variante und Stil (Zelle n als Tile-ID ``n | stil << 12``); None bei unbekannter
    Variante oder unbekanntem Stil. Nur im Speicher gehalten (LRU), nie auf Platte."""
    from tileraster.tilemap import tilemap  # noqa: PLC0415
    tm = tilemap()
    if variant not in _variants(tm) or style not in _styles(tm) or style not in tm.variants[variant]:
        return None
    return _tileset_png(str(tm.image), variant, int(style))
