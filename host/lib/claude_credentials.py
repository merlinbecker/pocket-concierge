#!/usr/bin/env python3
"""Volle Claude-Anmeldung der Rollen-Kennung einspielen (Spec 062).

    claude_credentials.py install --src DATEI --user NUTZER [--home HOME]   (root, aus pocket-broker spool)
    claude_credentials.py check DATEI                                       nur prüfen, Ausgabe ohne Werte

Der Rechte-Broker liefert über den Spool die ``.credentials.json`` aus einer Anmeldung mit ``claude auth login``
(Seite /broker/, „Claude neu anmelden (volle Anmeldung …)“). root traut dem Broker nicht blind:

1. Die Spool-Datei muss eine echte Datei sein (kein Symlink) und höchstens ``MAX_SRC`` Bytes haben.
2. Inhalt: ein JSON-Objekt mit Schlüsseln nur aus ``TOP_KEYS``; ``claudeAiOauth`` nur mit Feldern aus ``OAUTH``
   und passenden Typen, ``scopes`` nicht leer, ``refreshTokenExpiresAt`` in der Zukunft (höchstens 400 Tage).
3. Geschrieben wird nicht die Spool-Datei, sondern das neu aufgebaute, geprüfte Objekt.

Danach legt das Skript die Rechte von root ab (Kennung der Rollen, ohne Zusatzgruppen) und ersetzt
``~/.claude/.credentials.json`` atomar: temporäre Datei im selben Ordner (0600), fsync, rename, fsync des Ordners.
Die vorige Datei bleibt als ``.credentials.json.vorher`` (harter Link, 0600) stehen, genau eine. Andere Schlüssel
der vorigen Datei (etwa Anmeldungen von MCP-Diensten) bleiben erhalten; ersetzt werden nur ``claudeAiOauth`` und
``trustedDeviceToken``. Ist ``~/.claude`` oder die Zieldatei ein Symlink, bricht es ab und ändert nichts.

Werte erscheinen nie in der Ausgabe; Meldungen nennen höchstens Feldnamen, Datum und Abo-Art.
Exit-Codes: 0 ok, 1 Fehler am Ziel, 2 Inhalt ungültig, 64 Aufruf falsch. Nur Python ohne Zusatzpakete, Aufruf mit ``python3 -I``.
"""
import json
import os
import pwd
import re
import stat
import sys
import time

MAX_SRC = 16 * 1024            # Spool-Datei: echte Anmeldungen haben um 1 KiB
MAX_OLD = 1024 * 1024          # vorige Datei im Home
MAX_AHEAD = 400 * 86400        # refreshTokenExpiresAt höchstens so weit in der Zukunft
TOP_KEYS = {"claudeAiOauth", "trustedDeviceToken"}
SECRET = re.compile(r"[A-Za-z0-9._~+/=:-]{10,8192}")
WORD = re.compile(r"[A-Za-z0-9._:-]{0,200}")
SCOPE = re.compile(r"[A-Za-z0-9._:-]{1,100}")
# Feld → (Prüfung, Pflicht)
OAUTH = {
    "accessToken": ("secret", True),
    "refreshToken": ("secret", True),
    "expiresAt": ("ms", True),
    "refreshTokenExpiresAt": ("ms", True),
    "scopes": ("scopes", True),
    "subscriptionType": ("word", False),
    "subscriptionTypeSource": ("word", False),
    "rateLimitTier": ("word", False),
    "accountUuid": ("word", False),
    "organizationUuid": ("word", False),
}
TARGET = ".credentials.json"
BACKUP = ".credentials.json.vorher"


class Invalid(Exception):
    """Inhalt ungültig (Text ohne Werte)."""


class TargetError(Exception):
    """Problem am Ziel (Text ohne Werte)."""


def _field(name: str, kind: str, v):
    if kind == "secret":
        if not isinstance(v, str) or not SECRET.fullmatch(v):
            raise Invalid(f"claudeAiOauth.{name}: kein gültiger Wert")
    elif kind == "ms":
        if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 10 ** 14:
            raise Invalid(f"claudeAiOauth.{name}: keine Zeit in Millisekunden")
    elif kind == "scopes":
        if not isinstance(v, list) or not v or len(v) > 50 \
                or not all(isinstance(s, str) and SCOPE.fullmatch(s) for s in v):
            raise Invalid(f"claudeAiOauth.{name}: leer oder ungültig")
    elif kind == "word":
        if v is not None and (not isinstance(v, str) or not WORD.fullmatch(v)):
            raise Invalid(f"claudeAiOauth.{name}: ungültig")


def validate(raw: bytes, now: float | None = None) -> dict:
    """Prüft den Inhalt und gibt ein neu aufgebautes Objekt nur mit erlaubten Schlüsseln zurück."""
    now = time.time() if now is None else now
    if len(raw) > MAX_SRC:
        raise Invalid("zu groß")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Invalid("kein JSON") from None
    if not isinstance(data, dict):
        raise Invalid("kein JSON-Objekt")
    extra = sorted(set(data) - TOP_KEYS)
    if extra:
        raise Invalid("unerwartete Schlüssel: " + ", ".join(k[:40] for k in extra[:5]))
    oauth = data.get("claudeAiOauth")
    if not isinstance(oauth, dict):
        raise Invalid("claudeAiOauth fehlt")
    extra = sorted(set(oauth) - set(OAUTH))
    if extra:
        raise Invalid("claudeAiOauth: unerwartete Felder: " + ", ".join(k[:40] for k in extra[:5]))
    clean = {}
    for name, (kind, required) in OAUTH.items():
        if name not in oauth:
            if required:
                raise Invalid(f"claudeAiOauth.{name} fehlt")
            continue
        _field(name, kind, oauth[name])
        clean[name] = list(oauth[name]) if kind == "scopes" else oauth[name]
    end = clean["refreshTokenExpiresAt"] / 1000
    if end <= now:
        raise Invalid("Anmeldung schon abgelaufen (refreshTokenExpiresAt)")
    if end > now + MAX_AHEAD:
        raise Invalid("refreshTokenExpiresAt unplausibel weit in der Zukunft")
    out = {"claudeAiOauth": clean}
    if "trustedDeviceToken" in data:
        t = data["trustedDeviceToken"]
        if t is not None and (not isinstance(t, str) or not SECRET.fullmatch(t)):
            raise Invalid("trustedDeviceToken: kein gültiger Wert")
        out["trustedDeviceToken"] = t
    return out


def read_src(path: str) -> bytes:
    """Spool-Datei lesen: kein Symlink, echte Datei, Größe begrenzt."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise Invalid("Spool-Datei fehlt oder ist ein Symlink") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise Invalid("Spool-Datei ist keine Datei")
        if st.st_size > MAX_SRC:
            raise Invalid("zu groß")
        return os.read(fd, MAX_SRC + 1)
    finally:
        os.close(fd)


def drop_to(user: str) -> pwd.struct_passwd:
    """Als root: Rechte der Rollen-Kennung annehmen (ohne Zusatzgruppen). Sonst muss man sie schon haben."""
    try:
        pw = pwd.getpwnam(user)
    except KeyError:
        raise TargetError("Nutzer unbekannt") from None
    if pw.pw_uid == 0:
        raise TargetError("Ziel darf nicht root sein")
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(pw.pw_gid)
        os.setuid(pw.pw_uid)
    elif os.geteuid() != pw.pw_uid:
        raise TargetError("ohne root nur für die eigene Kennung")
    return pw


def _read_old(dfd: int) -> tuple[dict, str]:
    """Vorige Datei (falls vorhanden): Objekt und accountUuid. Kaputt oder fremd → leer."""
    try:
        fd = os.open(TARGET, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dfd)
    except FileNotFoundError:
        return {}, ""
    except OSError:
        raise TargetError(f"{TARGET} ist ein Symlink oder nicht lesbar, nichts geändert") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise TargetError(f"{TARGET} ist keine Datei, nichts geändert")
        raw = os.read(fd, MAX_OLD + 1)
    finally:
        os.close(fd)
    try:
        old = json.loads(raw.decode("utf-8")) if len(raw) <= MAX_OLD else {}
    except (UnicodeDecodeError, ValueError):
        old = {}
    if not isinstance(old, dict):
        old = {}
    acc = old.get("claudeAiOauth", {}).get("accountUuid", "") if isinstance(old.get("claudeAiOauth"), dict) else ""
    return old, acc if isinstance(acc, str) else ""


def install(new: dict, home: str) -> list[str]:
    """Ersetzt ~/.claude/.credentials.json atomar (als Rollen-Kennung). Gibt Meldungen ohne Werte zurück."""
    notes = []
    try:
        hfd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise TargetError("Home fehlt oder ist ein Symlink") from None
    try:
        try:
            os.mkdir(".claude", 0o700, dir_fd=hfd)
        except FileExistsError:
            pass
        try:
            dfd = os.open(".claude", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=hfd)
        except OSError:
            raise TargetError("~/.claude ist ein Symlink oder kein Ordner, nichts geändert") from None
    finally:
        os.close(hfd)
    tmp = f".credentials.json.neu-{os.getpid()}"
    try:
        old, old_acc = _read_old(dfd)
        merged = {k: v for k, v in old.items() if k not in TOP_KEYS}
        merged.update(new)
        new_acc = new["claudeAiOauth"].get("accountUuid") or ""
        if old_acc and new_acc and old_acc != new_acc:
            notes.append("WARNUNG: anderes Konto als bisher (accountUuid weicht ab); ~/.claude.json bleibt unverändert")
        data = (json.dumps(merged, indent=2) + "\n").encode()
        try:
            os.unlink(tmp, dir_fd=dfd)
        except FileNotFoundError:
            pass
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=dfd)
        try:
            os.fchmod(fd, 0o600)
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
            data = b""
        # eine Sicherung der vorigen Datei (harter Link: gleiche Rechte 0600, kein Kopieren der Werte)
        if old or _exists(dfd, TARGET):
            try:
                os.unlink(BACKUP, dir_fd=dfd)
            except FileNotFoundError:
                pass
            os.link(TARGET, BACKUP, src_dir_fd=dfd, dst_dir_fd=dfd, follow_symlinks=False)
            bfd = os.open(BACKUP, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dfd)
            try:
                os.fchmod(bfd, 0o600)
            finally:
                os.close(bfd)
            notes.append(f"vorige Anmeldung als ~/.claude/{BACKUP} gesichert")
        os.rename(tmp, TARGET, src_dir_fd=dfd, dst_dir_fd=dfd)
        os.fsync(dfd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=dfd)
        except OSError:
            pass
        raise
    finally:
        os.close(dfd)
    return notes


def _exists(dfd: int, name: str) -> bool:
    try:
        os.stat(name, dir_fd=dfd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def summary(new: dict) -> str:
    o = new["claudeAiOauth"]
    end = time.strftime("%Y-%m-%d %H:%M", time.localtime(o["refreshTokenExpiresAt"] / 1000))
    sub = o.get("subscriptionType") or "?"
    return f"gültig bis {end}, Abo {sub}"


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "check":
        try:
            new = validate(read_src(argv[1]))
        except Invalid as e:
            print(f"ungültig: {e}")
            return 2
        print(f"in Ordnung: {summary(new)}")
        return 0
    if not argv or argv[0] != "install":
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 64
    opts = {}
    it = iter(argv[1:])
    for a in it:
        if a not in ("--src", "--user", "--home"):
            print("Aufruf: install --src DATEI --user NUTZER [--home HOME]", file=sys.stderr)
            return 64
        opts[a[2:]] = next(it, "")
    if not opts.get("src") or not opts.get("user"):
        print("Aufruf: install --src DATEI --user NUTZER [--home HOME]", file=sys.stderr)
        return 64
    try:
        new = validate(read_src(opts["src"]))       # als root: Spool-Datei gehört dem Broker
    except Invalid as e:
        print(f"Claude-Anmeldung (voll) verworfen: {e}")
        return 2
    try:
        pw = drop_to(opts["user"])
        notes = install(new, opts.get("home") or pw.pw_dir)
    except (TargetError, OSError) as e:
        msg = str(e) if isinstance(e, TargetError) else (e.strerror or "Fehler beim Schreiben")
        print(f"Claude-Anmeldung (voll) nicht eingespielt: {msg}")
        return 1
    for n in notes:
        print(n)
    print(f"Claude-Anmeldung (voll) eingespielt: ~/.claude/{TARGET} (0600), {summary(new)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
