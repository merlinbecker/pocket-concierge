"""Raster aus Tile-IDs und Kartenprofile (Spec 042, Vertrag § 2 und § 4)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .tilemap import Tilemap, fit

# Stile (Vertrag § 5)
NORMAL, INVERT, ACCENT, ACCENT_AREA, MARKED, TODAY = 0, 1, 2, 3, 5, 7


@dataclass(frozen=True)
class Profile:
    name: str
    screen: tuple[int, int]
    size: tuple[int, int]          # Raster in Zellen
    offset: tuple[int, int]        # Versatz in Pixeln
    window: tuple[int, int, int, int] | None   # Breite, Höhe, x, y in Zellen
    variant: str
    colors: int
    interactive: bool
    back: bool = False             # ohne Zurück-Taste: Fenster bekommt ein Fokusziel „Zurück“
    idle: tuple[str, ...] = ()
    hint: str = ""


PROFILES = {
    "playdate-400x240": Profile("playdate-400x240", (400, 240), (50, 15), (0, 0), (46, 13, 2, 1), "mono", 2, True,
                                idle=("A halten und sprechen", "Kurbel: Einträge wählen"), hint="A wählen · B schließen"),
    "r1-240x282": Profile("r1-240x282", (240, 282), (30, 17), (0, 5), (28, 15, 1, 1), "r1", 2, True, back=True,
                          idle=("Taste halten und sprechen", "Rad: Karten und Einträge"), hint="Rad wählen · Taste ok"),
    "picpak-400x300": Profile("picpak-400x300", (400, 300), (46, 17), (16, 14), None, "picpak-rot", 4, False,
                              idle=("Keine Karte",)),
    # Even Realities G1 (Spec 050): 576×136, 1 Bit, leuchtende Pixel = Tinte von `mono`. Sichtbar sind 72×8 Zellen;
    # die Tageskarte ist zwei Seiten hoch (16 Zeilen), die App blättert seitenweise (Vertrag § 4).
    "g1-576x136": Profile("g1-576x136", (576, 136), (72, 8), (0, 4), (72, 8, 0, 0), "mono", 2, True, back=True,
                          idle=("Pocket Concierge", "Keine Karte"), hint="Wischen blättern · Tippen ok"),
}
ALIASES = {"playdate": "playdate-400x240", "web": "playdate-400x240", "r1": "r1-240x282", "picpak": "picpak-400x300",
           "g1": "g1-576x136"}


def profile(name) -> Profile:
    name = ALIASES.get(name, name) if isinstance(name, str) else None
    return PROFILES.get(name) or PROFILES["playdate-400x240"]


@dataclass
class Raster:
    tm: Tilemap
    prof: Profile
    w: int
    h: int
    t: list[int] = field(default_factory=list)
    f: list[dict] = field(default_factory=list)
    st: list[int] | None = None
    fix: list[int] | None = None
    window: bool = False

    def __post_init__(self):
        if not self.t:
            self.t = [0] * (self.w * self.h)

    # -- Grundlagen --

    def style(self, s: int) -> int:
        """Profile mit zwei Farben kennen nur Stil 0 und 1 (Vertrag § 5)."""
        return (s & 1 if self.prof.colors == 2 else s) & 7

    def put(self, x: int, y: int, cell: int, s: int = NORMAL) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.t[y * self.w + x] = (cell & 0x0FFF) | self.style(s) << 12

    def get(self, x: int, y: int) -> int:
        return self.t[y * self.w + x]

    def fill(self, x: int, y: int, w: int, h: int, s: int) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.put(xx, yy, 0, s)

    def restyle(self, x: int, y: int, w: int, h: int, s: int) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                if 0 <= xx < self.w and 0 <= yy < self.h:
                    self.put(xx, yy, self.get(xx, yy) & 0x0FFF, s)

    def glyph(self, x: int, y: int, name: str, s: int = NORMAL, rows: int | None = None) -> None:
        for r, row in enumerate(self.tm.glyph(name)[:rows]):
            for c, cell in enumerate(row):
                self.put(x + c, y + r, cell, s)

    def text(self, x: int, y: int, s: str, bold: bool = False, st: int = NORMAL, n: int | None = None) -> int:
        """Text ab (x, y), gekürzt auf n Zellen (Standard: bis zum Rand). Rückgabe: x nach dem Text."""
        s = fit(s, self.w - x if n is None else n)
        for i, ch in enumerate(s):
            self.put(x + i, y, self.tm.char(ch, bold), st)
        return x + len(s)

    def rich(self, x: int, y: int, line: list[tuple[str, bool]], st: int = NORMAL) -> int:
        for i, (ch, b) in enumerate(line):
            self.put(x + i, y, self.tm.char(ch, b), st)
        return x + len(line)

    def right(self, y: int, s: str, bold: bool = False, st: int = NORMAL, end: int | None = None) -> int:
        """Text rechtsbündig bis vor `end` (Standard: rechter Rand). Rückgabe: x des Textanfangs."""
        end = self.w if end is None else end
        x = max(0, end - len(s))
        self.text(x, y, s, bold, st, end - x)
        return x

    def center(self, y: int, s: str, bold: bool = False) -> None:
        s = fit(s, self.w)
        self.text((self.w - len(s)) // 2, y, s, bold)

    def hline(self, x: int, y: int, w: int, name: str = "rule-mid", s: int = NORMAL) -> None:
        for xx in range(x, x + w):
            self.glyph(xx, y, name, s)

    def target(self, y: int, x: int, w: int, **kw) -> None:
        if self.prof.interactive:
            self.f.append({"y": y, "x": x, "w": w, **kw})


def to_wire(r: Raster) -> dict:
    out = {"v": 1, "w": r.w, "h": r.h, "t": list(r.t)}
    if r.f:
        out["f"] = [dict(t) for t in r.f]
    if r.st:
        out["st"] = list(r.st)
    if r.fix and r.fix != [0, 0]:
        out["fix"] = list(r.fix)
    return out
