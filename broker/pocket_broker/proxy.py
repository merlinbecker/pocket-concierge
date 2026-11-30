"""Stellvertretender HTTP-Request: Ziel-Bindung prüfen, Geheimnis einsetzen, Antwort bereinigen.

Regeln (Spec 005, FR-012, FR-021 bis FR-024):
- nur das gebundene Ziel: gleiches Schema, gleicher Host, gleicher Port, Pfad passt auf ein Muster
- nur HTTPS (in Tests ``http://127.0.0.1`` mit ``PKB_ALLOW_HTTP_LOCAL=1``), keine Weiterleitungen
- die Rolle darf Authorization, Cookie, Proxy-*, Host und die Kopfzeile der Schablone nicht setzen
- Zeit- und Größengrenzen; schreibende Requests werden nie wiederholt
- Geheimniswerte (auch kodiert) und Tokens mit demselben Präfix werden aus Antwort und Kopfzeilen entfernt
"""
import base64
import re
import urllib.parse
from dataclasses import dataclass, field

import httpx

METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE")
HEADER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}")
FORBIDDEN_HEADERS = {"authorization", "cookie", "host", "content-length", "transfer-encoding", "connection",
                     "upgrade", "te", "trailer", "keep-alive", "expect"}
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]{0,30})\}")
PREFIX = re.compile(r"^([A-Za-z][A-Za-z0-9]{1,7}[_-])")
REDACTED = "[entfernt]"
DROP_RESPONSE_HEADERS = {"set-cookie", "transfer-encoding", "connection", "keep-alive", "content-encoding",
                         "content-length"}

# In Tests durch httpx.MockTransport ersetzbar; None = echtes Netz.
TRANSPORT: httpx.BaseTransport | None = None


class ProxyError(Exception):
    """``kind``: binding | bad_request | too_large | upstream | timeout."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass
class Binding:
    base_url: str
    methods: list[str]
    paths: list[str]
    header: str                      # z. B. "Authorization: Bearer {secret}"
    attributes: dict[str, str] = field(default_factory=dict)


# ---------- Prüfen beim Anlegen ----------

def check_base_url(url: str, allow_http_local: bool = False) -> str:
    u = urllib.parse.urlsplit((url or "").strip())
    if u.username or u.password or u.query or u.fragment or not u.hostname:
        raise ProxyError("bad_request", "Basis-URL: nur Schema, Host, optional Port und Pfad")
    if u.scheme == "http" and allow_http_local and u.hostname in ("127.0.0.1", "localhost"):
        pass
    elif u.scheme != "https":
        raise ProxyError("bad_request", "Basis-URL muss mit https:// beginnen")
    try:
        u.port
    except ValueError:
        raise ProxyError("bad_request", "Basis-URL: Port ungültig") from None
    path = u.path.rstrip("/")
    if ".." in path or "%" in path:
        raise ProxyError("bad_request", "Basis-URL: Pfad ungültig")
    netloc = u.hostname.lower() + (f":{u.port}" if u.port else "")
    return f"{u.scheme}://{netloc}{path}"


def check_header_template(tmpl: str) -> tuple[str, str]:
    name, sep, value = (tmpl or "").partition(":")
    name, value = name.strip(), value.strip()
    if not sep or not HEADER_NAME.fullmatch(name) or "{secret}" not in value:
        raise ProxyError("bad_request", "Kopfzeile: Form 'Name: Wert mit {secret}'")
    if any(ch in value for ch in "\r\n"):
        raise ProxyError("bad_request", "Kopfzeile: keine Zeilenumbrüche")
    return name, value


def check_paths(paths: list[str]) -> list[str]:
    out = []
    for p in paths:
        p = p.strip()
        if not p:
            continue
        if not p.startswith("/") or ".." in p or any(ch in p for ch in "?#% \t"):
            raise ProxyError("bad_request", f"Pfadmuster ungültig: {p[:60]}")
        out.append(p)
    if not out:
        raise ProxyError("bad_request", "mindestens ein Pfadmuster")
    return out


def check_methods(methods: list[str]) -> list[str]:
    out = sorted({m.strip().upper() for m in methods if m.strip()})
    if not out or any(m not in METHODS for m in out):
        raise ProxyError("bad_request", f"Methoden: {', '.join(METHODS)}")
    return out


# ---------- Muster ----------

def pattern_regex(pattern: str, attributes: dict[str, str]) -> re.Pattern:
    """Pfadmuster → Regex. ``{attr}`` = Wert des Attributs, ``*`` = ein Segment, ``**`` am Ende = Rest."""
    out = ""
    i = 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out += r"(?:[^?#]*)"
            i += 2
        elif pattern[i] == "*":
            out += r"[^/?#]+"
            i += 1
        elif pattern[i] == "{":
            m = PLACEHOLDER.match(pattern, i)
            if not m:
                out += re.escape("{")
                i += 1
                continue
            val = attributes.get(m.group(1))
            out += re.escape(urllib.parse.quote(val, safe="")) if val is not None else r"[^/?#]+"
            i = m.end()
        else:
            out += re.escape(pattern[i])
            i += 1
    return re.compile(out)


def fill(path: str, attributes: dict[str, str]) -> str:
    """Platzhalter ``{attr}`` in einem Pfad der Rolle durch Attribute ersetzen (URL-kodiert)."""
    def sub(m):
        if m.group(1) not in attributes:
            raise ProxyError("bad_request", f"Platzhalter {{{m.group(1)}}} unbekannt")
        return urllib.parse.quote(attributes[m.group(1)], safe="")
    return PLACEHOLDER.sub(sub, path)


def resolve(binding: Binding, method: str, target: str, allow_http_local: bool = False) -> str:
    """Prüft Methode und Ziel und liefert die vollständige URL. Sonst ProxyError(binding)."""
    method = (method or "").upper()
    if method not in binding.methods:
        raise ProxyError("binding", f"Methode {method[:10]} nicht freigegeben")
    base = urllib.parse.urlsplit(binding.base_url)
    target = fill(target or "", binding.attributes)
    if target.startswith("/"):
        u = urllib.parse.urlsplit(binding.base_url + target)     # Pfad relativ zur Basis-URL
    else:
        u = urllib.parse.urlsplit(target)
    if u.scheme != base.scheme or (u.hostname or "").lower() != (base.hostname or "").lower() \
            or (u.port or None) != (base.port or None) or u.username or u.password or u.fragment:
        raise ProxyError("binding", "Ziel passt nicht zur Freigabe (Schema, Host oder Port)")
    path = u.path or "/"
    decoded = urllib.parse.unquote(path)
    if ".." in decoded.split("/") or "\\" in decoded or any(not ch.isprintable() for ch in decoded):
        raise ProxyError("binding", "Pfad ungültig")
    if base.path and not (path == base.path or path.startswith(base.path + "/")):
        raise ProxyError("binding", "Pfad liegt außerhalb der Basis-URL")
    rel = path[len(base.path):] if base.path else path
    if not any(pattern_regex(p, binding.attributes).fullmatch(rel) for p in binding.paths):
        raise ProxyError("binding", "Pfad passt auf kein freigegebenes Muster")
    return urllib.parse.urlunsplit((u.scheme, u.netloc, path, u.query, ""))


# ---------- Bereinigung ----------

def redaction_patterns(values: list[str], extra_prefix: str = "") -> list[re.Pattern]:
    pats: list[re.Pattern] = []
    literals: set[str] = set()
    for v in values:
        if not v or len(v) < 4:
            continue
        literals |= {v, urllib.parse.quote(v, safe=""), urllib.parse.quote_plus(v)}
        for enc in (base64.b64encode(v.encode()).decode(), base64.urlsafe_b64encode(v.encode()).decode()):
            literals.add(enc)
            literals.add(enc.rstrip("="))
        m = PREFIX.match(v)
        if m:
            pats.append(re.compile(re.escape(m.group(1)) + r"[A-Za-z0-9_\-]{6,}"))
    if extra_prefix:
        pats.append(re.compile(re.escape(extra_prefix) + r"[A-Za-z0-9_\-]{6,}"))
    for lit in sorted(literals, key=len, reverse=True):
        pats.insert(0, re.compile(re.escape(lit)))
    return pats


def redact_text(text: str, patterns: list[re.Pattern]) -> str:
    for p in patterns:
        text = p.sub(REDACTED, text)
    return text


def redact_bytes(data: bytes, patterns: list[re.Pattern]) -> bytes:
    text = data.decode("latin-1")    # verlustfrei Byte für Byte
    return redact_text(text, patterns).encode("latin-1")


def cut_partial(data: bytes, value: str) -> bytes:
    """Nach dem Kürzen: einen angeschnittenen Geheimniswert am Ende entfernen."""
    v = value.encode()
    for k in range(len(v) - 1, 3, -1):
        if data.endswith(v[:k]):
            return data[:-k] + REDACTED.encode()
    return data


# ---------- Ausführen ----------

@dataclass
class Result:
    status: int
    headers: dict[str, str]
    body: bytes
    truncated: bool
    upstream_size: int


def execute(binding: Binding, secret_value: str, method: str, url: str, role_headers: dict[str, str],
            body: bytes, timeout: float, max_response: int, redact_prefix: str = "") -> Result:
    tmpl_name, tmpl_value = check_header_template(binding.header)
    headers = {}
    for k, v in (role_headers or {}).items():
        lk = k.strip().lower()
        if not HEADER_NAME.fullmatch(k.strip()) or lk in FORBIDDEN_HEADERS or lk.startswith("proxy-") \
                or lk == tmpl_name.lower() or any(ch in str(v) for ch in "\r\n"):
            raise ProxyError("binding", f"Kopfzeile {k[:40]} nicht erlaubt")
        headers[k.strip()] = str(v)
    headers[tmpl_name] = tmpl_value.replace("{secret}", secret_value)
    headers.setdefault("User-Agent", "pocket-broker")
    patterns = redaction_patterns([secret_value], redact_prefix)
    try:
        with httpx.Client(transport=TRANSPORT, timeout=timeout, follow_redirects=False, trust_env=False) as c:
            with c.stream(method, url, headers=headers, content=body if body else None) as r:
                chunks, size, truncated = [], 0, False
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > max_response:
                        truncated = True
                        keep = max_response - (size - len(chunk))
                        if keep > 0:
                            chunks.append(chunk[:keep])
                        break
                    chunks.append(chunk)
                status, raw_headers = r.status_code, list(r.headers.items())
    except httpx.TimeoutException:
        raise ProxyError("timeout", "Zeitlimit beim Ziel überschritten") from None
    except httpx.HTTPError as e:
        raise ProxyError("upstream", redact_text(f"Ziel nicht erreichbar: {type(e).__name__}", patterns)) from None
    finally:
        headers.clear()
    data = redact_bytes(b"".join(chunks), patterns)
    if truncated:
        data = cut_partial(data, secret_value)
    out_headers = {}
    for k, v in raw_headers:
        if k.lower() in DROP_RESPONSE_HEADERS:
            continue
        out_headers[redact_text(k, patterns)] = redact_text(v, patterns)[:2000]
    return Result(status, out_headers, data, truncated, size)
