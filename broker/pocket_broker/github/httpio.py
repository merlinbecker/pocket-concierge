"""Kleine HTTP-Hilfen für beide Eingänge: Request-Body lesen (Content-Length oder chunked), Kopfzeilen filtern,
Bereinigung von Token-Spuren (Spec 005, ``proxy.py``; für Git mit gleicher Länge, damit pkt-lines gültig bleiben).
"""
import re

from .. import proxy
from .token import PREFIXES
from .upstream import git_auth

HOP = {"connection", "keep-alive", "proxy-connection", "transfer-encoding", "te", "trailer", "upgrade", "expect",
       "host", "content-length"}
ROLE_DROP = HOP | {"authorization", "cookie", "accept-encoding"}
RESPONSE_DROP = HOP | {"set-cookie", "content-encoding", "x-oauth-scopes", "x-accepted-oauth-scopes",
                       "github-authentication-token-expiration", "x-accepted-github-permissions"}


class BodyError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def iter_body(rfile, headers, limit: int, chunk: int = 65536):
    """Liefert den Request-Body in Stücken; ``limit`` Bytes höchstens (sonst BodyError 413)."""
    te = (headers.get("Transfer-Encoding") or "").lower()
    total = 0
    if "chunked" in te:
        while True:
            line = rfile.readline(1024)
            if not line:
                raise BodyError(400, "Body abgebrochen")
            try:
                size = int(line.split(b";", 1)[0].strip(), 16)
            except ValueError:
                raise BodyError(400, "chunked ungültig") from None
            if size == 0:
                while rfile.readline(1024) not in (b"\r\n", b"\n", b""):
                    pass
                return
            total += size
            if total > limit:
                raise BodyError(413, "Body zu groß")
            left = size
            while left:
                data = rfile.read(min(chunk, left))
                if not data:
                    raise BodyError(400, "Body abgebrochen")
                left -= len(data)
                yield data
            rfile.readline(16)
        return
    try:
        n = int(headers.get("Content-Length") or 0)
    except ValueError:
        raise BodyError(400, "Content-Length ungültig") from None
    if n < 0:
        raise BodyError(400, "Content-Length ungültig")
    if n > limit:
        raise BodyError(413, "Body zu groß")
    while n:
        data = rfile.read(min(chunk, n))
        if not data:
            raise BodyError(400, "Body abgebrochen")
        n -= len(data)
        yield data


def read_body(rfile, headers, limit: int) -> bytes:
    return b"".join(iter_body(rfile, headers, limit))


def role_headers(headers) -> dict[str, str]:
    """Kopfzeilen der Rolle ohne Anmeldung, Cookies, Proxy- und Verbindungsangaben."""
    out = {}
    for k, v in headers.items():
        lk = k.lower()
        if lk in ROLE_DROP or lk.startswith("proxy-") or any(ch in v for ch in "\r\n"):
            continue
        out[k] = v
    return out


def patterns(token: str) -> list[re.Pattern]:
    pats = proxy.redaction_patterns([token, git_auth(token).split(" ", 1)[1]])
    pats += [re.compile(re.escape(p) + r"[A-Za-z0-9_]{6,}") for p in PREFIXES]
    return pats


def redact(data: bytes, pats) -> bytes:
    return proxy.redact_bytes(data, pats)


def redact_same_length(data: bytes, pats) -> bytes:
    """Wie ``redact``, aber jede Fundstelle wird durch gleich viele ``*`` ersetzt (pkt-line-Längen bleiben)."""
    text = data.decode("latin-1")
    for p in pats:
        text = p.sub(lambda m: "*" * len(m.group(0)), text)
    return text.encode("latin-1")


def response_headers(items, pats) -> list[tuple[str, str]]:
    out = []
    for k, v in items:
        if k.lower() in RESPONSE_DROP:
            continue
        out.append((proxy.redact_text(k, pats), proxy.redact_text(v, pats)[:4000]))
    return out
