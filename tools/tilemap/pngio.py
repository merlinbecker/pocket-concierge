"""PNG lesen und schreiben, Bildtabellen und .fnt-Dateien im Playdate-Format.

Nur Standardbibliothek. Gelesen werden PNGs ohne Interlace in allen Farbtypen
(Graustufen, RGB, Palette, Graustufen mit Alpha, RGBA) und Bittiefen. Geschrieben
werden 1-Bit-Graustufen mit Transparenz (Weiß = durchsichtig) und 8-Bit-RGB.
Spec 010, research.md 3 und 8.
"""
from __future__ import annotations

import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

SIGNATURE = b"\x89PNG\r\n\x1a\n"
TABLE_RE = re.compile(r"^(?P<base>.+)-table-(?P<w>\d+)-(?P<h>\d+)\.png$")

BLACK, WHITE, CLEAR, OTHER = "black", "white", "clear", "other"


class PngError(ValueError):
    """Datei ist keine lesbare PNG; die Meldung ist für Menschen gedacht."""


@dataclass
class Image:
    width: int
    height: int
    pixels: list[tuple[int, int, int, int]]   # RGBA, 8 Bit je Kanal, zeilenweise
    info: dict = field(default_factory=dict)  # color_type, bit_depth, interlace

    def at(self, x: int, y: int) -> tuple[int, int, int, int]:
        return self.pixels[y * self.width + x]


def classify(px: tuple[int, int, int, int]) -> str:
    """black | white | clear | other (alles, was nicht 1 Bit ist)."""
    r, g, b, a = px
    if a == 0:
        return CLEAR
    if a == 255 and r == g == b == 0:
        return BLACK
    if a == 255 and r == g == b == 255:
        return WHITE
    return OTHER


def is_set(px: tuple[int, int, int, int]) -> bool:
    """Gesetzt = deckend und dunkel; Weiß und Durchsichtig sind leer."""
    r, g, b, a = px
    return a >= 128 and (r * 299 + g * 587 + b * 114) / 1000 < 128


# ---------- Lesen ----------

def _chunks(data: bytes):
    if not data.startswith(SIGNATURE):
        raise PngError("keine PNG-Datei (Signatur fehlt)")
    pos = len(SIGNATURE)
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if len(body) != length:
            raise PngError("PNG ist abgeschnitten")
        yield kind, body
        pos += 12 + length
        if kind == b"IEND":
            return
    raise PngError("PNG ist abgeschnitten (IEND fehlt)")


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw: bytes, height: int, stride: int, bpp: int) -> list[bytearray]:
    rows, prev, pos = [], bytearray(stride), 0
    for _ in range(height):
        if pos + 1 + stride > len(raw):
            raise PngError("Bilddaten zu kurz")
        ftype = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                up_left = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prev[i], up_left)) & 0xFF
        elif ftype != 0:
            raise PngError(f"unbekannter Zeilenfilter {ftype}")
        rows.append(line)
        prev = line
    return rows


def _samples(line: bytearray, count: int, depth: int) -> list[int]:
    if depth == 8:
        return list(line[:count])
    if depth == 16:
        return [line[2 * i] << 8 | line[2 * i + 1] for i in range(count)]
    out, mask, per = [], (1 << depth) - 1, 8 // depth
    for i in range(count):
        byte = line[i // per]
        shift = 8 - depth * (i % per + 1)
        out.append((byte >> shift) & mask)
    return out


CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
TYPE_NAMES = {0: "Graustufen", 2: "RGB", 3: "Palette", 4: "Graustufen+Alpha", 6: "RGBA"}


def read_png(source: str | Path | bytes) -> Image:
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    ihdr = plte = trns = None
    idat = []
    for kind, body in _chunks(data):
        if kind == b"IHDR":
            ihdr = body
        elif kind == b"PLTE":
            plte = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat.append(body)
    if not ihdr or len(ihdr) != 13:
        raise PngError("PNG ohne gültigen IHDR-Kopf")
    width, height, depth, ctype, comp, filt, interlace = struct.unpack(">IIBBBBB", ihdr)
    if ctype not in CHANNELS or depth not in DEPTHS[ctype]:
        raise PngError(f"Farbtyp {ctype} mit {depth} Bit wird nicht unterstützt")
    if comp or filt:
        raise PngError("unbekannte Kompression oder Filtermethode")
    if interlace:
        raise PngError("PNG ist mit Interlace (Adam7) gespeichert. Bitte ohne Interlace speichern "
                       "(im Editor: Interlace/Progressiv ausschalten).")
    if ctype == 3 and not plte:
        raise PngError("Palettenbild ohne Palette")
    if not width or not height:
        raise PngError("Bild hat keine Fläche")
    try:
        raw = zlib.decompress(b"".join(idat))
    except zlib.error as e:
        raise PngError(f"Bilddaten kaputt: {e}") from None
    ch = CHANNELS[ctype]
    bits = ch * depth
    stride = (width * bits + 7) // 8
    rows = _unfilter(raw, height, stride, max(1, bits // 8))
    maxv = (1 << depth) - 1
    scale = (lambda v: v * 255 // maxv) if depth != 8 else (lambda v: v)
    key = None
    if trns and ctype == 0 and len(trns) >= 2:
        key = struct.unpack(">H", trns[:2])[0]
    elif trns and ctype == 2 and len(trns) >= 6:
        key = struct.unpack(">HHH", trns[:6])
    pixels: list[tuple[int, int, int, int]] = []
    for line in rows:
        s = _samples(line, width * ch, depth)
        for x in range(width):
            v = s[x * ch:(x + 1) * ch]
            if ctype == 0:
                g = scale(v[0])
                pixels.append((g, g, g, 0 if key == v[0] else 255))
            elif ctype == 2:
                a = 0 if key == tuple(v) else 255
                pixels.append((scale(v[0]), scale(v[1]), scale(v[2]), a))
            elif ctype == 3:
                i = v[0]
                if 3 * i + 2 >= len(plte):
                    raise PngError(f"Palettenindex {i} außerhalb der Palette")
                a = trns[i] if trns and i < len(trns) else 255
                pixels.append((plte[3 * i], plte[3 * i + 1], plte[3 * i + 2], a))
            elif ctype == 4:
                g = scale(v[0])
                pixels.append((g, g, g, scale(v[1])))
            else:
                pixels.append((scale(v[0]), scale(v[1]), scale(v[2]), scale(v[3])))
    return Image(width, height, pixels, {"color_type": ctype, "bit_depth": depth,
                                         "type_name": TYPE_NAMES[ctype]})


# ---------- Schreiben ----------

def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def png_bytes(width: int, height: int, rows: list[bytes], depth: int, ctype: int, extra: bytes = b"") -> bytes:
    raw = b"".join(b"\x00" + r for r in rows)
    return (SIGNATURE + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, ctype, 0, 0, 0))
            + extra + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def mask_png(width: int, height: int, mask: list[list[bool]]) -> bytes:
    """1-Bit-Graustufen: gesetzt = Schwarz (0), sonst Weiß (1) und per tRNS durchsichtig."""
    rows = []
    for y in range(height):
        row = bytearray((width + 7) // 8)
        for x in range(width):
            if not mask[y][x]:
                row[x // 8] |= 0x80 >> (x % 8)
        rows.append(bytes(row))
    return png_bytes(width, height, rows, 1, 0, _chunk(b"tRNS", struct.pack(">H", 1)))


def rgb_png(width: int, height: int, pixels: list[tuple[int, int, int]]) -> bytes:
    rows = [bytes(v for px in pixels[y * width:(y + 1) * width] for v in px) for y in range(height)]
    return png_bytes(width, height, rows, 8, 2)


# ---------- Bildtabelle ----------

def cell_size(path: str | Path) -> tuple[int, int] | None:
    m = TABLE_RE.match(Path(path).name)
    return (int(m["w"]), int(m["h"])) if m else None


def companion(path: str | Path, suffix: str) -> Path:
    """std-table-16-16.png → std.json; pocket-8x16-table-8-16.png → pocket-8x16.fnt."""
    p = Path(path)
    m = TABLE_RE.match(p.name)
    base = m["base"] if m else p.stem
    return p.with_name(base + suffix)


@dataclass
class Table:
    cw: int
    ch: int
    columns: int
    rows: int
    mask: list[list[bool]]   # ganzes Bild, [y][x]

    @property
    def count(self) -> int:
        return self.columns * self.rows

    def cell(self, index: int) -> list[list[bool]]:
        """Zelle nach 0-basiertem Index (Playdate getImage(index + 1))."""
        x0, y0 = (index % self.columns) * self.cw, (index // self.columns) * self.ch
        return [row[x0:x0 + self.cw] for row in self.mask[y0:y0 + self.ch]]

    def empty(self, index: int) -> bool:
        return not any(any(r) for r in self.cell(index))


def load_table(path: str | Path, size: tuple[int, int] | None = None) -> Table:
    size = size or cell_size(path)
    if not size:
        raise PngError(f"{Path(path).name}: Dateiname ohne -table-<breite>-<höhe>.png")
    img = read_png(path)
    cw, ch = size
    if img.width % cw or img.height % ch:
        raise PngError(f"{Path(path).name}: {img.width}×{img.height} ist kein Vielfaches der Zelle {cw}×{ch}")
    mask = [[is_set(img.at(x, y)) for x in range(img.width)] for y in range(img.height)]
    return Table(cw, ch, img.width // cw, img.height // ch, mask)


def table_png(cells: list[list[list[bool]]], cw: int, ch: int, columns: int, rows: int | None = None) -> bytes:
    rows = rows or max(1, -(-len(cells) // columns))
    w, h = cw * columns, ch * rows
    mask = [[False] * w for _ in range(h)]
    for i, cell in enumerate(cells):
        x0, y0 = (i % columns) * cw, (i // columns) * ch
        for y in range(ch):
            for x in range(cw):
                if y < len(cell) and x < len(cell[y]) and cell[y][x]:
                    mask[y0 + y][x0 + x] = True
    return mask_png(w, h, mask)


# ---------- .fnt ----------

@dataclass
class Font:
    glyphs: list[tuple[str, int]]       # (Zeichen, Breite) in Zellreihenfolge
    tracking: int = 0
    kerning: list[tuple[str, int]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def glyph_name(token: str) -> str | None:
    if token == "space":
        return " "
    if re.fullmatch(r"[Uu]\+[0-9A-Fa-f]{1,6}", token):
        return chr(int(token[2:], 16))
    return None


def parse_fnt(text: str) -> Font:
    font = Font([])
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        m = re.fullmatch(r"tracking\s*=\s*(-?\d+)", s)
        if m:
            font.tracking = int(m[1])
            continue
        if re.fullmatch(r"[A-Za-z]+\s*=.*", s):
            continue   # datalen=, width= … (eingebettete Schrift, hier nicht genutzt)
        parts = s.split()
        if len(parts) != 2 or not re.fullmatch(r"-?\d+", parts[1]):
            font.errors.append(f"Zeile {n}: erwartet „Zeichen Breite“, gefunden „{s}“")
            continue
        tok, num = parts[0], int(parts[1])
        name = glyph_name(tok)
        if name is None:
            # Folge aus Zeichen, U+xxxx oder space: ein Zeichen = Glyph, zwei = Kerning-Paar
            chars = [glyph_name(t) or t for t in re.findall(r"[Uu]\+[0-9A-Fa-f]{1,6}|space|.", tok)]
            if len(chars) == 1:
                name = chars[0]
            elif len(chars) == 2:
                font.kerning.append(("".join(chars), num))
                continue
            else:
                font.errors.append(f"Zeile {n}: „{tok}“ ist weder ein Zeichen noch ein Kerning-Paar")
                continue
        font.glyphs.append((name, num))
    return font


def fnt_token(ch: str, ascii_names: bool = False) -> str:
    if ch == " ":
        return "space"
    cp = ord(ch)
    if cp < 33 or cp == 0x7F or (ascii_names and cp > 126) or cp == 0xFFFD or not ch.isprintable():
        return f"U+{cp:04X}"
    return ch


def format_fnt(glyphs: list[tuple[str, int]], tracking: int = 0, comments: list[str] | None = None,
               ascii_names: bool = False) -> str:
    out = [f"-- {c}" for c in comments or []]
    out.append(f"tracking={tracking}")
    out += [f"{fnt_token(ch, ascii_names)}\t{w}" for ch, w in glyphs]
    return "\n".join(out) + "\n"
