"""Weiche zur Eingangs-Queue (Spec 024, contracts/server-weiche.md).

PDC_EINGANG_MODE = inbox (Standard, heutiger Weg) | queue (Geräte-Eingaben gehen in den Dienst pocket-eingang).
Umstellen nur der Nutzer: `sudo pocket-eingang-mode queue|inbox`. pocket-server gilt am Socket als
dienst:pocket-server und darf dort nur ablegen und Transkripte melden.
"""
from __future__ import annotations

import json
import logging
import os

import livesperre

log = logging.getLogger("pdc.eingang")


def mode() -> str:
    m = (os.environ.get("PDC_EINGANG_MODE") or "inbox").strip()
    return m if m in ("inbox", "queue") else "inbox"


def socket_path() -> str:
    path = os.environ.get("PDC_EINGANG_SOCKET") or "/run/pocket-eingang/rolle.sock"
    livesperre.guard(path, "PDC_EINGANG_SOCKET")
    return path


class Unreachable(Exception):
    """Queue nicht erreichbar oder verweigert: pocket-server nimmt den heutigen Weg."""


class Gone(Unreachable):
    """Spec 044: Die Queue kennt den Eintrag nicht (404 ``unbekannt``); kein Rückfall, das Gerät bekommt 410."""


def request(method: str, path: str, body: dict | None = None, timeout: float = 5.0) -> dict:
    import httpx  # noqa: PLC0415
    sock = socket_path()   # Sperre außerhalb von try: im Test kein stiller Rückfall
    try:
        transport = httpx.HTTPTransport(uds=sock)
        with httpx.Client(transport=transport, base_url="http://eingang", timeout=timeout) as c:
            r = c.request(method, path, content=json.dumps(body).encode() if body is not None else None,
                          headers={"Content-Type": "application/json"} if body is not None else {})
    except Exception as e:  # noqa: BLE001
        raise Unreachable(type(e).__name__) from None
    try:
        out = r.json()
    except ValueError:
        out = {}
    if r.status_code == 409:
        return {**out, "konflikt": True}
    if r.status_code == 404 and out.get("error") == "unbekannt":
        raise Gone("HTTP 404 unbekannt")
    if r.status_code != 200:
        raise Unreachable(f"HTTP {r.status_code} {out.get('error', '')}".strip())
    return out


def submit(entry: dict) -> dict:
    return request("POST", "/v1/eingaben", entry)


def transcript(entry_id: str, text: str | None = None, error: str = "", final: bool = False) -> dict:
    body = {"text": text} if text is not None else {"fehler": error, "endgueltig": final}
    return request("POST", f"/v1/eingaben/{entry_id}/transkript", body)


def answer(payload: dict) -> dict:
    """Spec 025 (W4): Knopf auf einer Quittungskarte (Bestandsweg ohne Kartenverteiler) an die Queue."""
    return request("POST", "/v1/karten/antwort", payload)


def open_audio(min_age: float = 120) -> list[dict]:
    return request("GET", f"/v1/intern/offen?min_alter={int(min_age)}").get("eintraege", [])
