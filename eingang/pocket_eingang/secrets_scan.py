"""Keine Geheimnisse in der Queue (Spec 024, FR-005): bekannte Token-Muster maskieren.

Muster wie im Kartenverteiler (Spec 023). Anders als dort wird nicht abgelehnt, sondern ersetzt: Eine Eingabe
abzulehnen hieße, sie zu verlieren. Gemeldet wird nur die Art, nie der Wert.
"""
import re

PATTERNS = [
    ("github", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}", re.I)),
    ("privater-schluessel", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----|$)")),
    ("api-schluessel", re.compile(r"\b(sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}"
                                  r"|AKIA[0-9A-Z]{16}|glpat-[A-Za-z0-9_-]{20,})\b")),
    ("geraeteschluessel", re.compile(r"\bpkd_[a-z0-9]{6,16}_[A-Za-z0-9_-]{30,}")),
    ("tailscale", re.compile(r"\btskey-[A-Za-z0-9-]{20,}")),
]


def mask(text: str) -> tuple[str, list[str]]:
    """(maskierter Text, gefundene Arten in Reihenfolge, ohne Doppel)."""
    found: list[str] = []
    out = text or ""
    for kind, pat in PATTERNS:
        out, n = pat.subn(f"[maskiert: {kind}]", out)
        if n and kind not in found:
            found.append(kind)
    return out, found
