"""Werkzeuge unter tools/tilemap importierbar machen; Hilfen für synthetische PNGs."""
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
ROOT = HERE.parents[2]


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def make_png(width, height, rows, depth=8, ctype=6, extra=b"", interlace=0, filt=0):
    """rows: Bytes je Zeile ohne Filterbyte; filt: Filtertyp für alle Zeilen (Daten bleiben roh, nur 0 sinnvoll)."""
    raw = b"".join(bytes([filt]) + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, ctype, 0, 0, interlace))
            + extra + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
