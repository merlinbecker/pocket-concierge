"""Sperre gegen Live-Daten in Tests (Nachtrag Spec 039, 02.12.).

Ein Testlauf hatte eine Tageskarte über den echten Socket des Kartenverteilers eingeliefert, weil ihm die
Test-Isolation fehlte. Die autouse-Fixtures in den ``conftest.py`` biegen HOME, PATH und Sockets um; diese Sperre
ist die zweite Linie: Läuft der Code unter pytest (``PYTEST_CURRENT_TEST``) und zeigt ein Pfad auf Live-Daten,
bricht er mit klarer Meldung ab, statt zu lesen oder zu schreiben.

Live-Daten sind die Sockets unter ``/run/pocket-*/`` und die Daten unter ``~/.local/share/pocket-concierge/`` des
echten Benutzers. Das echte HOME kommt aus der Passwortdatenbank, nicht aus ``$HOME``, weil die Fixtures HOME umbiegen.

Dieselbe Datei liegt in ``server/``, ``karten/pocket_karten/`` und ``eingang/pocket_eingang/`` (die Pakete laufen
getrennt); ``server/tests/test_livesperre.py`` prüft, dass alle Kopien gleich sind.
"""
from __future__ import annotations

import os
import pwd

RUN_PREFIX = "/run/pocket-"
DATA_SUFFIX = os.path.join(".local", "share", "pocket-concierge")


class LiveDataError(BaseException):
    """Ein Test wollte Live-Daten anfassen. Absichtlich ``BaseException``: Rückfallwege mit ``except Exception``
    (Kartenverteiler nicht erreichbar → alter Weg) dürfen die Sperre nicht schlucken."""


def real_home() -> str:
    """HOME des laufenden Benutzers laut Passwortdatenbank (unabhängig von ``$HOME``)."""
    try:
        return pwd.getpwuid(os.getuid()).pw_dir
    except KeyError:
        return ""


def _norm(path) -> str:
    return os.path.realpath(os.path.abspath(os.path.expanduser(str(path))))


def live_roots() -> list[str]:
    """Präfixe der Live-Daten: Sockets und Datenordner (auch über Symlinks aufgelöst)."""
    roots = []
    home = real_home()
    if home:
        roots.append(os.path.join(home, DATA_SUFFIX))
        roots.append(_norm(os.path.join(home, DATA_SUFFIX)))
    return sorted(set(roots))


def is_live(path) -> bool:
    """Zeigt ``path`` auf Live-Daten?"""
    if path is None or str(path) == "":
        return False
    raw = os.path.abspath(os.path.expanduser(str(path)))
    for p in {raw, _norm(path)}:
        if p.startswith(RUN_PREFIX):
            return True
        for root in live_roots():
            if p == root or p.startswith(root + os.sep):
                return True
    return False


def under_test() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST"))


def guard(path, what: str = "Pfad") -> None:
    """Unter pytest: Abbruch, wenn ``path`` auf Live-Daten zeigt. Sonst nichts."""
    if under_test() and is_live(path):
        raise LiveDataError(f"Sperre: {what} zeigt im Test auf Live-Daten ({path}). Tests brauchen einen "
                            "ausdrücklich gesetzten Testpfad (tmp_path), nie die echten Sockets oder Daten.")
