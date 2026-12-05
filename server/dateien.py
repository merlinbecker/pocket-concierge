"""Ablage für Dateien (Spec 058): ein festes Verzeichnis auf dem Server, das Web-UI und Rollen teilen.

Nur Standardbibliothek. Pfade kommen immer relativ zur Wurzel (``a/b/datei.pdf``); jeder Teil wird einzeln
geprüft, Symlinks und versteckte Einträge (Punkt am Anfang) gibt es für die Web-UI nicht. Hochgeladen wird in
eine versteckte temporäre Datei im Zielordner, die nach vollständigem Empfang per Hardlink unter dem endgültigen
Namen erscheint (``os.link`` überschreibt nie).
"""
from __future__ import annotations

import os
import secrets
import stat
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

NAME_BYTES = 200          # höchstens so viele Bytes UTF-8 je Name
MAX_DEPTH = 8             # Ordnerebenen unter der Wurzel
PART_PREFIX = ".upload-"
PART_SUFFIX = ".part"
PART_MAX_AGE = 24 * 3600  # Reste abgebrochener Uploads
FILE_MODE = 0o660
DIR_MODE = 0o2770


class FilesError(Exception):
    """Fehler mit HTTP-Status für die Web-UI."""

    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def clean_name(raw: str) -> str:
    """Säubert einen Datei- oder Ordnernamen: NFC, keine Steuerzeichen, kein ``/`` oder ``\\``, kein führender
    Punkt oder Leerraum, höchstens ``NAME_BYTES`` Bytes (Endung bleibt), leer wird ``datei``."""
    name = unicodedata.normalize("NFC", raw or "")
    name = "".join("_" if ch in "/\\" or unicodedata.category(ch)[0] == "C" else ch for ch in name)
    name = name.strip().lstrip(". ").rstrip(" ")
    if not name or name in (".", ".."):
        return "datei"
    if len(name.encode()) > NAME_BYTES:
        stem, dot, ext = name.rpartition(".")
        ext = (dot + ext) if dot and stem and len(ext.encode()) <= 16 else ""
        stem = name[: len(name) - len(ext)] if ext else name
        while len((stem + ext).encode()) > NAME_BYTES:
            stem = stem[:-1]
        name = stem.rstrip(" .") + ext
    return name or "datei"


def split_rel(rel: str) -> list[str]:
    """Relativer Pfad → Teile; jeder Teil muss schon sauber sein (sonst 400). Leerer Pfad = Wurzel."""
    rel = (rel or "").strip("/")
    if not rel:
        return []
    if len(rel) > 2048 or "\\" in rel:
        raise FilesError(400, "Pfad ungültig")
    parts = rel.split("/")
    for p in parts:
        if not p or p in (".", "..") or clean_name(p) != p:
            raise FilesError(400, "Pfad ungültig")
    return parts


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024
    return f"{n} B"


@dataclass
class Upload:
    """Laufender Upload: temporäre Datei im Zielordner."""
    folder: Path
    rel_folder: str
    name: str
    tmp: Path
    fh: object
    size: int = 0


class Store:
    def __init__(self, root: str | os.PathLike | None):
        self.root = Path(root).resolve() if root else None

    @property
    def ready(self) -> bool:
        return bool(self.root and self.root.is_dir())

    def _require(self) -> Path:
        if not self.ready:
            raise FilesError(503, "Ablage nicht eingerichtet")
        return self.root

    def _walk(self, parts: list[str], want_dir: bool) -> Path:
        """Pfad unter der Wurzel; jeder Teil per lstat geprüft (keine Symlinks, keine fremden Typen)."""
        root = self._require()
        cur = root
        for i, part in enumerate(parts):
            cur = cur / part
            try:
                st = os.lstat(cur)
            except FileNotFoundError:
                raise FilesError(404, "nicht gefunden") from None
            last = i == len(parts) - 1
            if stat.S_ISLNK(st.st_mode):
                raise FilesError(404, "nicht gefunden")
            if not last or want_dir:
                if not stat.S_ISDIR(st.st_mode):
                    raise FilesError(404, "nicht gefunden")
            elif not stat.S_ISREG(st.st_mode):
                raise FilesError(404, "nicht gefunden")
        real = Path(os.path.realpath(cur))
        if real != root and root not in real.parents:
            raise FilesError(404, "nicht gefunden")
        return cur

    def folder(self, rel: str) -> Path:
        parts = split_rel(rel)
        if len(parts) > MAX_DEPTH:
            raise FilesError(400, "zu tief")
        return self._walk(parts, want_dir=True)

    def file(self, rel: str) -> Path:
        parts = split_rel(rel)
        if not parts:
            raise FilesError(400, "Pfad fehlt")
        return self._walk(parts, want_dir=False)

    def rel(self, path: Path) -> str:
        return path.relative_to(self._require()).as_posix()

    def listing(self, rel: str) -> list[dict]:
        folder = self.folder(rel)
        self.sweep(folder)
        dirs, files = [], []
        with os.scandir(folder) as it:
            for e in it:
                if e.name.startswith(".") or e.is_symlink():
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                item = {"name": e.name, "geaendert": int(st.st_mtime)}
                if stat.S_ISDIR(st.st_mode):
                    dirs.append({**item, "typ": "ordner"})
                elif stat.S_ISREG(st.st_mode):
                    files.append({**item, "typ": "datei", "groesse": st.st_size})
        key = lambda x: (-x["geaendert"], x["name"])  # noqa: E731
        return sorted(dirs, key=key) + sorted(files, key=key)

    def sweep(self, folder: Path) -> None:
        """Reste abgebrochener Uploads (älter als 24 h) entfernen."""
        limit = time.time() - PART_MAX_AGE
        try:
            with os.scandir(folder) as it:
                for e in it:
                    if e.name.startswith(PART_PREFIX) and e.name.endswith(PART_SUFFIX) and e.is_file(
                            follow_symlinks=False) and e.stat(follow_symlinks=False).st_mtime < limit:
                        with _quiet():
                            os.unlink(e.path)
        except OSError:
            pass

    def free_bytes(self) -> int:
        try:
            st = os.statvfs(self._require())
        except OSError:
            return 0
        return st.f_bavail * st.f_frsize

    def begin_upload(self, rel_folder: str, raw_name: str) -> Upload:
        folder = self.folder(rel_folder)
        name = clean_name(raw_name)
        tmp = folder / f"{PART_PREFIX}{secrets.token_hex(8)}{PART_SUFFIX}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, FILE_MODE)
        with _quiet():
            os.fchmod(fd, FILE_MODE)
        return Upload(folder, self.rel(folder) if folder != self.root else "", name, tmp, os.fdopen(fd, "wb"))

    @staticmethod
    def write(up: Upload, chunk: bytes) -> None:
        up.fh.write(chunk)
        up.size += len(chunk)

    @staticmethod
    def abort(up: Upload) -> None:
        with _quiet():
            up.fh.close()
        with _quiet():
            os.unlink(up.tmp)

    def finish_upload(self, up: Upload) -> str:
        """Temporäre Datei unter einem freien Namen ablegen; liefert den relativen Pfad."""
        up.fh.flush()
        os.fsync(up.fh.fileno())
        up.fh.close()
        try:
            stem, dot, ext = up.name.rpartition(".")
            if not dot or not stem:
                stem, ext = up.name, ""
            else:
                ext = "." + ext
            for n in range(1, 1000):
                candidate = up.name if n == 1 else clean_name(f"{stem} ({n}){ext}")
                try:
                    os.link(up.tmp, up.folder / candidate)
                except FileExistsError:
                    continue
                return f"{up.rel_folder}/{candidate}" if up.rel_folder else candidate
            raise FilesError(409, "kein freier Name")
        finally:
            with _quiet():
                os.unlink(up.tmp)

    def delete(self, rel: str) -> tuple[str, int]:
        """Datei oder leeren Ordner löschen; liefert (Art, Bytes)."""
        parts = split_rel(rel)
        if not parts:
            raise FilesError(400, "Pfad fehlt")
        path = self._walk(parts[:-1], want_dir=True) / parts[-1]
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            raise FilesError(404, "nicht gefunden") from None
        if stat.S_ISDIR(st.st_mode):
            try:
                os.rmdir(path)
            except OSError:
                raise FilesError(409, "Ordner ist nicht leer") from None
            return "ordner", 0
        if not stat.S_ISREG(st.st_mode):
            raise FilesError(404, "nicht gefunden")
        os.unlink(path)
        return "datei", st.st_size

    def mkdir(self, rel_folder: str, raw_name: str) -> str:
        folder = self.folder(rel_folder)
        if len(split_rel(rel_folder)) >= MAX_DEPTH:
            raise FilesError(400, "zu tief")
        name = clean_name(raw_name)
        path = folder / name
        try:
            os.mkdir(path, DIR_MODE)
        except FileExistsError:
            raise FilesError(409, "gibt es schon") from None
        with _quiet():
            os.chmod(path, DIR_MODE)   # umask des Dienstes ignorieren, setgid behalten
        return self.rel(path)

    def describe(self, rels: list[str]) -> list[tuple[str, int, str]]:
        """(relativer Pfad, Bytes, absoluter Pfad) für vorhandene Dateien; anderes fällt still weg."""
        out = []
        for rel in rels[:100]:
            try:
                p = self.file(str(rel))
                out.append((self.rel(p), p.stat().st_size, str(p)))
            except (FilesError, OSError):
                continue
        return out


def notice_text(files: list[tuple[str, int, str]], zone: str, root: str) -> str:
    """Hinweis an den Concierge (FR-012): nur Namen, Größen und Pfade."""
    lines = [f"Neue Dateien in der Ablage (hochgeladen über die Web-UI, Zone {zone}):", ""]
    lines += [f"- {rel} ({human_size(size)}): {path}" for rel, size, path in files]
    lines += ["", f"Ablage: {root} (Rollen: $POCKET_FILES_DIR). Nur zur Kenntnis; bei Bedarf einordnen oder an "
                  "eine Rolle weitergeben. Keine Karte nötig."]
    return "\n".join(lines) + "\n"


class _quiet:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return exc[0] is not None and issubclass(exc[0], OSError)
