"""Bezeugter Absender für Inbox-Aufträge (Spec 069).

``pocket-inbox`` schickt Empfänger, Kennung und SHA-256 der fertigen Auftragsdatei (ohne die Zeile ``attest:``).
Den Absender bestimmt der Broker selbst am Socket (``peer``), nie aus Angaben des Aufrufers. Er unterschreibt
mit Ed25519 eine feste Aussage::

    pocket-inbox-attest-v1
    sender=<identität>
    to=<rolle>
    id=<kennung>
    at=<unix-sekunden>
    sha256=<hex>

und gibt die Zeile für den Kopf zurück: ``attest: v1 <identität> <at> <signatur base64>``. Geprüft wird mit dem
öffentlichen Schlüssel (``pocket-inbox verify``), auch wenn der Broker nicht läuft.

Signiert wird mit dem ``openssl``-Kommando (OpenSSL 3, ``pkeyutl -rawin``): keine neue Python-Abhängigkeit, und
Broker und Prüfer nutzen dasselbe Werkzeug. Der private Schlüssel liegt nur im Datenordner des Brokers (0600).
"""
import base64
import re
import subprocess
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

from .config import ROLE_NAME

VERSION = "v1"
MAGIC = "pocket-inbox-attest-v1"
MSG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
SHA256 = re.compile(r"[0-9a-f]{64}")
# Identitäten aus peer.py: rolle:<name>, dienst:<unit>, nutzer:<uid>, unbekannt:<uid>, admin – nie Leerzeichen
IDENTITY = re.compile(r"[a-z]+(:[A-Za-z0-9_.@-]{1,90})?")


class AttestError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def statement(sender: str, to: str, msg_id: str, at: int, sha256: str) -> bytes:
    """Die unterschriebene Aussage; Prüfer bauen sie genauso nach."""
    return (f"{MAGIC}\nsender={sender}\nto={to}\nid={msg_id}\nat={at}\nsha256={sha256}\n").encode()


class Attester:
    """Unterschreibt Aussagen „<identität> hat diesen Auftrag an <rolle> gelegt“."""

    def __init__(self, key: Path, openssl: str = "openssl", rate_per_minute: int = 120, now=time.time):
        self.key = Path(key)
        self.openssl = openssl
        self.rate_per_minute = rate_per_minute
        self.now = now
        self._rate: dict[str, deque] = {}
        self._lock = threading.Lock()

    def available(self) -> bool:
        try:
            return self.key.is_file()
        except OSError:
            return False

    def _limit(self, identity: str) -> None:
        t = self.now()
        with self._lock:
            q = self._rate.setdefault(identity, deque())
            while q and q[0] < t - 60:
                q.popleft()
            if len(q) >= self.rate_per_minute:
                raise AttestError("rate_limited", "zu viele Aufträge in einer Minute")
            q.append(t)

    def sign(self, identity: str, to: str, msg_id: str, sha256: str) -> dict:
        if not IDENTITY.fullmatch(identity or ""):
            raise AttestError("forbidden", "Aufrufer nicht erkennbar")
        if not ROLE_NAME.fullmatch(to or ""):
            raise AttestError("bad_request", "to: Name einer Rolle erwartet")
        if not MSG_ID.fullmatch(msg_id or ""):
            raise AttestError("bad_request", "id: Kennung des Auftrags erwartet")
        if not SHA256.fullmatch(sha256 or ""):
            raise AttestError("bad_request", "sha256: 64 Hex-Zeichen erwartet")
        if not self.available():
            raise AttestError("unavailable", "kein Schlüssel zum Bezeugen (pocket-update richtet ihn ein)")
        self._limit(identity)
        at = int(self.now())
        data = statement(identity, to, msg_id, at, sha256)
        with tempfile.TemporaryDirectory(prefix="pkb-attest-") as d:
            msg = Path(d) / "msg"
            msg.write_bytes(data)
            try:
                r = subprocess.run([self.openssl, "pkeyutl", "-sign", "-inkey", str(self.key), "-rawin",
                                    "-in", str(msg)], capture_output=True, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                raise AttestError("unavailable", "openssl nicht nutzbar") from None
        if r.returncode != 0 or len(r.stdout) != 64:
            raise AttestError("unavailable", "Unterschrift gescheitert")
        sig = base64.b64encode(r.stdout).decode()
        return {"sender": identity, "at": at, "attest": f"{VERSION} {identity} {at} {sig}"}
