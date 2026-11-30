"""Keine Geheimnisse in Karten (Spec 023, FR-005): bekannte Token-Muster im Rohtext finden.

Gemeldet wird nur die Art, nie der Wert. Die Muster sind bewusst eng, damit normale Texte nicht hängen bleiben.
"""
import re

PATTERNS = [
    ("github", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}", re.I)),
    ("privater-schluessel", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("api-schluessel", re.compile(r"\b(sk-[A-Za-z0-9_-]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}"
                                  r"|AKIA[0-9A-Z]{16}|glpat-[A-Za-z0-9_-]{20,})\b")),
    ("geraeteschluessel", re.compile(r"\bpkd_[a-z0-9]{6,16}_[A-Za-z0-9_-]{30,}")),
    ("tailscale", re.compile(r"\btskey-[A-Za-z0-9-]{20,}")),
]


def find(text: str) -> str:
    """Art des ersten Funds oder leer."""
    for kind, pat in PATTERNS:
        if pat.search(text or ""):
            return kind
    return ""
