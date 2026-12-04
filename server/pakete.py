"""Datenpakete für gekoppelte Geräte (Spec 054, Vertrag ``specs/054-datenpakete/contracts/datenpakete.md``).

Ein Paket ist ein Verzeichnis auf dem Host, das der Eigentümer in ``server.env`` freigibt
(``PDC_PAKETE="name=/abs/verzeichnis;…"``). Geräte mit Geräteschlüssel ``pkd_…`` und einer Art aus
``PDC_PAKETE_ARTEN`` (Standard ``app``) holen daraus einzelne Dateien. Namen und Pfade stehen nur in der
Konfiguration des Servers, nie im Repo.

Ohne Fremdpakete; geprüft wird hier nur der Pfad, den Schlüssel prüft ``main.py`` beim Kartenverteiler.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import stat
import threading
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("pdc.pakete")

NAME_RE = re.compile(r"[a-z0-9-]{1,32}")
ART_RE = re.compile(r"[a-z0-9-]{1,32}")
MAX_BYTES = 2 * 1024 * 1024          # größere Dateien liefert der Server nicht aus (404)
MAX_PATH = 512
MAX_DEPTH = 16
# Nur diese Endungen; alles andere gilt als nicht vorhanden
TYPES = {
    ".json": "application/json",
    ".txt": "text/plain; charset=utf-8",
    ".png": "image/png",
    ".pdi": "application/octet-stream",
    ".bin": "application/octet-stream",
}
DEFAULT_ARTS = ("app",)


def parse_packages(raw: str | None) -> dict[str, Path]:
    """``name=/abs/dir;name2=/abs/dir2`` → {name: Path}. Ungültige Einträge fallen mit Warnung weg."""
    out: dict[str, Path] = {}
    for entry in (raw or "").split(";"):
        entry = entry.strip()
        if not entry:
            continue
        name, sep, path = entry.partition("=")
        name, path = name.strip(), path.strip()
        if not sep or not NAME_RE.fullmatch(name) or not path.startswith("/") or "\0" in path:
            log.warning("PDC_PAKETE: Eintrag ignoriert (Name [a-z0-9-]{1,32}, absoluter Pfad nötig)")
            continue
        if name in out:
            log.warning("PDC_PAKETE: Paket %s doppelt, der erste Eintrag gilt", name)
            continue
        out[name] = Path(path)
    return out


def parse_arts(raw: str | None) -> frozenset[str]:
    """Kommagetrennte (oder durch Leerzeichen getrennte) Liste der Geräte-Arten; leer = Standard ``app``."""
    arts = [a for a in re.split(r"[\s,]+", (raw or "").strip().lower()) if a]
    arts = [a for a in arts if ART_RE.fullmatch(a)]
    return frozenset(arts or DEFAULT_ARTS)


def safe_relative(rel: str) -> list[str] | None:
    """Teile eines relativen Pfads oder None: kein absoluter Pfad, kein ``..``/``.``, keine versteckten Teile,
    keine leeren Teile, kein Backslash und keine Steuerzeichen."""
    if not rel or len(rel) > MAX_PATH or rel.startswith("/") or "\\" in rel:
        return None
    if any(ord(c) < 32 or ord(c) == 127 for c in rel):
        return None
    parts = rel.split("/")
    if len(parts) > MAX_DEPTH:
        return None
    for p in parts:
        if not p or p.startswith("."):    # deckt auch "." und ".." ab
            return None
    return parts


@dataclass(frozen=True)
class Found:
    path: Path
    size: int
    stamp: tuple[int, int, int]   # (mtime_ns, Größe, Inode)
    media_type: str


class Packages:
    """Pakete aus der Konfiguration; ETags im Speicher je Datei (gültig, solange mtime, Größe und Inode gleich sind)."""

    def __init__(self, packages: dict[str, Path], arts: frozenset[str]):
        self.packages = packages
        self.arts = arts
        self._etags: dict[str, tuple[tuple[int, int, int], str]] = {}
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls, env=os.environ) -> Packages:
        return cls(parse_packages(env.get("PDC_PAKETE")), parse_arts(env.get("PDC_PAKETE_ARTEN")))

    @property
    def enabled(self) -> bool:
        return bool(self.packages)

    def allows(self, art: str) -> bool:
        return art in self.arts

    def find(self, name: str, rel: str) -> Found | None:
        """Datei im Paket oder None (unbekanntes Paket, ungültiger Pfad, Link nach draußen, keine reguläre Datei,
        falsche Endung, zu groß). Symlinks werden aufgelöst; das Ziel muss im Paketverzeichnis liegen."""
        base = self.packages.get(name)
        parts = safe_relative(rel)
        if base is None or parts is None:
            return None
        media_type = TYPES.get(Path(parts[-1]).suffix.lower())
        if not media_type:
            return None
        try:
            root = base.resolve(strict=True)
            target = root.joinpath(*parts).resolve(strict=True)
            st = target.stat()
        except (OSError, RuntimeError):
            return None
        if not target.is_relative_to(root) or target == root:
            return None
        inner = target.relative_to(root).parts
        if any(p.startswith(".") for p in inner) or TYPES.get(target.suffix.lower()) != media_type:
            return None       # Link auf eine versteckte Datei oder eine andere Endung
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
            return None
        return Found(target, st.st_size, (st.st_mtime_ns, st.st_size, st.st_ino), media_type)

    def cached_etag(self, found: Found) -> str | None:
        """ETag aus dem Speicher, wenn die Datei seitdem gleich geblieben ist (für 304 ohne Lesen)."""
        with self._lock:
            hit = self._etags.get(str(found.path))
        return hit[1] if hit and hit[0] == found.stamp else None

    def load(self, found: Found) -> tuple[str, bytes] | None:
        """Inhalt und starker ETag (Hash genau dieses Inhalts); None, wenn die Datei weg oder zu groß ist."""
        try:
            data = read_limited(found.path)
        except OSError:
            return None
        if data is None:
            return None
        etag = '"' + hashlib.sha256(data).hexdigest()[:32] + '"'
        with self._lock:
            if len(self._etags) > 4096:
                self._etags.clear()
            self._etags[str(found.path)] = (found.stamp, etag)
        return etag, data


def read_limited(path: Path) -> bytes | None:
    """Datei lesen, höchstens MAX_BYTES; None, wenn sie inzwischen größer ist."""
    with open(path, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    return None if len(data) > MAX_BYTES else data


def etag_matches(header: str | None, etag: str) -> bool:
    """``If-None-Match``: Liste von ETags oder ``*``; schwacher Vergleich (``W/`` zählt nicht)."""
    if not header:
        return False
    want = etag.removeprefix("W/")
    for tag in header[:1024].split(","):
        tag = tag.strip()
        if tag == "*" or tag.removeprefix("W/") == want:
            return True
    return False


def parse_range(header: str | None, size: int) -> tuple[int, int] | str | None:
    """Spec 055: ``Range: bytes=a-b`` (auch ``a-`` und ``-n``) → (start, ende einschließlich).

    None: kein oder nicht unterstützter Range (mehrere Bereiche, andere Einheit) → ganze Datei mit 200.
    ``"unerfuellbar"``: Start hinter dem Ende → 416."""
    if not header:
        return None
    h = header.strip()[:200]
    if not h.startswith("bytes=") or "," in h:
        return None
    spec = h[6:].strip()
    first, sep, last = spec.partition("-")
    if not sep:
        return None
    first, last = first.strip(), last.strip()
    if not (first.isdigit() or first == "") or not (last.isdigit() or last == "") or (first == last == ""):
        return None
    if first == "":                       # letzte n Bytes
        n = int(last)
        if n == 0:
            return "unerfuellbar"
        return max(0, size - n), size - 1 if size else -1
    start = int(first)
    end = int(last) if last else size - 1
    if last and end < start:
        return None
    if start >= size:
        return "unerfuellbar"
    return start, min(end, size - 1)


def if_range_ok(header: str | None, etag: str) -> bool:
    """``If-Range``: nur der starke ETag zählt (Datum nicht); ohne Kopfzeile gilt der Range."""
    if not header:
        return True
    return header.strip() == etag and not etag.startswith("W/")
