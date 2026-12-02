"""Tilemap `pocket` laden und Text in Zell-IDs übersetzen (Spec 042, Vertrag § 1).

Alle Nummern kommen aus `assets/tilemap/pocket.json`; hier steht keine Zell-ID fest im Code.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def assets_dir() -> Path:
    return Path(os.path.expanduser(os.environ.get("PDC_ASSETS_DIR") or str(ROOT / "assets"))).resolve()


class Tilemap:
    def __init__(self, meta: dict, folder: Path):
        self.meta = meta
        self.folder = folder
        self.chars = meta["chars"]
        self.index = {c: i for i, c in enumerate(self.chars)}
        self.fonts = meta["fonts"]
        self.glyphs = meta["glyphs"]
        self.icons = meta["icons"]
        self.variants = meta["variants"]
        self.columns = meta["columns"]
        self.cell = tuple(meta["cell"])
        self.fallback = self.index.get("�", self.index.get("?", 0))
        # Rückwärts: Zell-ID → (Zeichen, fett) für die Textansicht der Golden-Tests
        self.char_of = {}
        for font in ("regular", "bold"):
            for i, ch in enumerate(self.chars):
                self.char_of[self.fonts[font] + i] = (ch, font == "bold")
        self.name_of = {n: name for name, rows in self.glyphs.items() for r in rows for n in r}

    def char(self, ch: str, bold: bool = False) -> int:
        i = self.index.get(ch)
        if i is None:
            base = unicodedata.normalize("NFD", ch)[:1]
            i = self.index.get(base, self.fallback)
        return self.fonts["bold" if bold else "regular"] + i

    def glyph(self, name: str) -> list[list[int]]:
        return self.glyphs[name]

    def icon(self, n) -> str:
        try:
            k = int(n)
        except (TypeError, ValueError):
            k = 1
        return self.icons[k - 1] if 1 <= k <= len(self.icons) else self.icons[0]

    @property
    def image(self) -> Path:
        return self.folder / "tilemap" / self.meta["image"]


@lru_cache(maxsize=4)
def _load(folder: str) -> Tilemap:
    path = Path(folder) / "tilemap" / "pocket.json"
    return Tilemap(json.loads(path.read_text(encoding="utf-8")), Path(folder))


def tilemap() -> Tilemap:
    return _load(str(assets_dir()))


# ---------- Text ----------

_SPACE = re.compile("[\t   ]")
_INVISIBLE = re.compile("[\u0000-\u001f\u007f-\u009f​-‍⁠︎️]")


def to_str(v) -> str:
    if v is None or isinstance(v, (dict, list)):
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def clean(s) -> str:
    return _INVISIBLE.sub("", _SPACE.sub(" ", to_str(s)))


def bare(s) -> str:
    """Text ohne Formatierungszeichen und mit einfachen Leerzeichen."""
    return re.sub(r" +", " ", re.sub(r"[*_]", "", clean(s))).strip()


def fit(s: str, n: int) -> str:
    """Höchstens n Zeichen, gekürzt mit „…“."""
    if n <= 0:
        return ""
    if len(s) <= n:
        return s
    return s[:n - 1].rstrip() + "…"


def wrap(s: str, n: int, lines: int) -> list[str]:
    out: list[str] = []
    for word in s.split(" "):
        if not word:
            continue
        if out and len(out[-1]) + 1 + len(word) <= n:
            out[-1] += " " + word
        else:
            out.append(fit(word, n))
    if len(out) > lines:
        del out[lines:]
        out[-1] = fit(out[-1] + " …", n)
    return out


def runs(text) -> list[tuple[str, bool]]:
    """*fett* → fett; _kursiv_ wird normal gesetzt (kein Unterstreichen in tiles-1)."""
    out, bold = [], False
    for ch in clean(text):
        if ch == "*":
            bold = not bold
        elif ch != "_":
            out.append((ch, bold))
    return out


def rich_wrap(text, n: int, lines: int = 64) -> list[list[tuple[str, bool]]]:
    """Text mit *fett* in Zeilen zu höchstens n Zeichen, Umbruch an Leerzeichen."""
    words: list[list[tuple[str, bool]]] = []
    cur: list[tuple[str, bool]] = []
    for ch, b in runs(text):
        if ch == " ":
            if cur:
                words.append(cur)
            cur = []
        else:
            cur.append((ch, b))
    if cur:
        words.append(cur)
    out: list[list[tuple[str, bool]]] = []
    for w in words:
        if len(w) > n:
            w = w[:n - 1] + [("…", w[n - 1][1])]
        if out and len(out[-1]) + 1 + len(w) <= n:
            out[-1] += [(" ", False)] + w
        else:
            out.append(list(w))
    if len(out) > lines:
        del out[lines:]
        last = out[-1]
        out[-1] = (last[:n - 2] if len(last) > n - 2 else last) + [(" ", False), ("…", False)]
    return out
