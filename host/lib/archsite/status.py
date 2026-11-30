"""Lokaler Status für die Startseite (FR-030, FR-034, FR-036; GitHub-Teil zurückgestellt, Entscheidung 4).

Quellen: laufendes pocket-update (Prozess bzw. Sperre des Wartungsfensters) und die Zahlen aus dem Status
des Rechte-Brokers (/run/pocket-broker/status.json, für alle lesbar, ohne Namen oder Zweck).
Format wie contracts/status-json.md; nie Pfade, Namen von Geheimnissen oder Zweck-Texte.
"""
from __future__ import annotations

import fcntl
import json
import os
import time
from datetime import datetime, timezone

BROKER_STATUS = "/run/pocket-broker/status.json"
MAINT_LOCK = "/run/lock/pocket-maintenance.lock"
UPDATE_NAMES = {"pocket-update", "setup-host.sh"}
GITHUB_PENDING = "GitHub-Status folgt (GitHub nur über den Broker, Konzept in Arbeit)"


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def update_running(proc: str = "/proc") -> bool:
    try:
        pids = [p for p in os.listdir(proc) if p.isdigit()]
    except OSError:
        return False
    for pid in pids:
        try:
            with open(os.path.join(proc, pid, "cmdline"), "rb") as f:
                args = f.read(4096).split(b"\0")
        except OSError:
            continue
        for a in args[:3]:
            if os.path.basename(a.decode(errors="replace")) in UPDATE_NAMES:
                return True
    return False


def lock_held(path: str) -> bool:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        os.close(fd)


def collect(now: float | None = None, broker_status: str = BROKER_STATUS, proc: str = "/proc",
            maint_lock: str = MAINT_LOCK) -> dict:
    now = time.time() if now is None else now
    at = iso(now)
    running: list[dict] = []
    approvals: list[dict] = []
    sources = {"github": {"ok": False, "at": "", "problem": GITHUB_PENDING},
               "host": {"ok": True, "at": at, "problem": ""}}
    if update_running(proc):
        running.append({"kind": "pocket-update", "text": "pocket-update läuft", "link": ""})
    elif lock_held(maint_lock):
        running.append({"kind": "maintenance", "text": "Wartungsfenster läuft", "link": ""})
    try:
        with open(broker_status, encoding="utf-8") as f:
            b = json.load(f)
        if not isinstance(b, dict):
            raise ValueError("kein Objekt")
        updated = float(b.get("updated") or 0)
        problem = "Status älter als 10 Minuten" if now - updated > 600 else ""
        sources["broker"] = {"ok": not problem, "at": iso(updated) if updated else "", "problem": problem}
        n = _int(b.get("open_requests"))
        if n:
            approvals.append({"kind": "broker-request", "count": n,
                              "text": f"{n} offene Anfrage{'n' if n != 1 else ''} im Rechte-Broker", "link": "/broker/"})
        p = _int(b.get("priv_open"))
        if p:
            approvals.append({"kind": "priv-request", "count": p,
                              "text": f"{p} privilegierte Aktion{'en' if p != 1 else ''} wartet auf Freigabe", "link": "/broker/"})
        if b.get("locked") is True:
            approvals.append({"kind": "broker-locked", "text": "Broker gesperrt", "link": "/broker/"})
        if b.get("vault") == "sealed":
            approvals.append({"kind": "vault-sealed", "text": "Tresor versiegelt, bitte entsperren", "link": "/broker/"})
    except FileNotFoundError:
        sources["broker"] = {"ok": False, "at": "", "problem": "Broker nicht eingerichtet oder nicht gestartet"}
    except (OSError, ValueError, TypeError):
        sources["broker"] = {"ok": False, "at": "", "problem": "Status des Brokers nicht lesbar"}
    return {"version": 1, "generated": at, "sources": sources, "running": running, "approvals": approvals}


def _int(v) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 100000 else 0
