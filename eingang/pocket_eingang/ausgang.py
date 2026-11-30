"""Ausgangs-Queue (Spec 024, US5): Meldungen und Fragen der Rollen an den Nutzer.

Die Rolle kommt aus der Identität am Socket; nur Concierge, Admin und Nutzer am Terminal dürfen eine andere
angeben (z. B. beim Weiterreichen der Meldung eines Unteragenten). Der Concierge erwähnt nur die Zeile aus
``kurz()``; besprochen wird erst, wenn der Nutzer darauf eingeht.
"""
from __future__ import annotations

import hashlib
import re
import time
import uuid

from . import secrets_scan
from .core import QueueError, clean, slug
from .store import Store

ARTS = ("meldung", "frage")
STATUS = ("offen", "besprochen", "entschieden")
ITEM = re.compile(r"^\s{0,3}(?:[-*+]|\d{1,3}[.)])\s+(.*)$")
HEAD = re.compile(r"^#{2,4}\s+(.*)$")
CHECK = re.compile(r"^\[( |x|X)\]\s*")
DATE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
ROLE_TAG = re.compile(r"(?:\brolle:\s*([a-z][a-z0-9-]{0,30})|\[([a-z][a-z0-9-]{0,30})\])")
ROLE_LEAD = re.compile(r"^(?:\*\*)?([a-z][a-z0-9-]{0,30})(?:\*\*)?\s*:\s+")


class Ausgang:
    def __init__(self, store: Store, roles: list[str], concierge_role: str = "concierge", clock=time.time):
        self.store, self.roles, self.concierge_role, self.now = store, roles, concierge_role, clock

    def _hash(self, role: str, text: str) -> str:
        return hashlib.sha256(f"{role}\n{' '.join(text.split())}".encode()).hexdigest()

    def add(self, role: str, art: str, text: str, theme: str = "", ref: str = "", created: float | None = None,
            status: str = "offen") -> dict:
        if art not in ARTS:
            raise QueueError(400, "art", "art: meldung oder frage")
        if status not in STATUS:
            raise QueueError(400, "status", f"status: {', '.join(STATUS)}")
        masked, found = secrets_scan.mask(clean(text, 4000))
        if not masked:
            raise QueueError(400, "leer", "Text fehlt")
        h = self._hash(role, masked)
        old = self.store.one("SELECT id FROM ausgang WHERE hash=?", (h,))
        if old:
            return {"id": old["id"], "neu": False}
        oid = "a" + uuid.uuid4().hex[:10]
        now = self.now()
        self.store.x("INSERT INTO ausgang VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (oid, role, art, slug(theme) or None, masked, clean(ref, 40) or None, status, None,
                      created or now, now, h))
        out = {"id": oid, "neu": True}
        if found:
            out["warnung"] = ",".join(f"geheimnis:{k}" for k in found)
        return out

    def get(self, oid: str) -> dict:
        r = self.store.one("SELECT * FROM ausgang WHERE id=?", (oid,))
        if not r:
            raise QueueError(404, "unbekannt", f"Ausgang {oid} gibt es nicht")
        d = dict(r)
        d.pop("hash", None)
        return d

    def listing(self, status: str = "") -> list[dict]:
        if status and status not in STATUS:
            raise QueueError(400, "status", f"status: {', '.join(STATUS)}")
        if status:
            rows = self.store.q("SELECT * FROM ausgang WHERE status=? ORDER BY erstellt", (status,))
        else:
            rows = self.store.q("SELECT * FROM ausgang WHERE status<>'entschieden' ORDER BY "
                                "CASE status WHEN 'offen' THEN 0 ELSE 1 END, art DESC, erstellt")
        return [{k: v for k, v in dict(r).items() if k != "hash"} for r in rows]

    def set_status(self, oid: str, status: str, note: str = "") -> dict:
        if status not in STATUS:
            raise QueueError(400, "status", f"status: {', '.join(STATUS)}")
        self.get(oid)
        fields = [status, self.now()]
        sql = "UPDATE ausgang SET status=?, geaendert=?"
        if note:
            sql += ", notiz=?"
            fields.append(secrets_scan.mask(clean(note, 1000))[0])
        self.store.x(sql + " WHERE id=?", (*fields, oid))
        return {"ok": True, "id": oid, "status": status}

    def short_line(self) -> str:
        rows = self.store.q("SELECT rolle, art FROM ausgang WHERE status='offen'")
        notes = [r["rolle"] for r in rows if r["art"] == "meldung"]
        questions = [r["rolle"] for r in rows if r["art"] == "frage"]
        if not rows:
            return ""
        parts = []
        if notes:
            who = ", ".join(sorted(set(notes)))
            parts.append(f"{len(notes)} {'Meldung' if len(notes) == 1 else 'Meldungen'} ({who})")
        if questions:
            who = ", ".join(sorted(set(questions)))
            parts.append(f"{len(questions)} offene {'Frage' if len(questions) == 1 else 'Fragen'} ({who})")
        return "Ausgang: " + ", ".join(parts)

    def summary(self) -> dict:
        items = self.listing()
        return {"offen": sum(1 for i in items if i["status"] == "offen"),
                "fragen": sum(1 for i in items if i["art"] == "frage" and i["status"] != "entschieden"),
                "eintraege": items + [{k: v for k, v in dict(r).items() if k != "hash"} for r in self.store.q(
                    "SELECT * FROM ausgang WHERE status='entschieden' ORDER BY geaendert DESC LIMIT 10")]}

    # ---------- Import der bisherigen Meldungsdatei ----------
    def parse(self, text: str, default_role: str = "") -> list[dict]:
        blocks: list[list[str]] = []
        for line in (text or "").splitlines():
            m, h = ITEM.match(line), HEAD.match(line)
            if m or h:
                blocks.append([(m or h).group(1)])
            elif line.strip() and blocks and (line.startswith((" ", "\t")) or not line.lstrip().startswith("#")):
                blocks[-1].append(line.strip())
        out = []
        for b in blocks:
            body = " ".join(b).strip()
            status = "offen"
            c = CHECK.match(body)
            if c:
                status = "besprochen" if c.group(1).lower() == "x" else "offen"
                body = body[c.end():]
            if re.search(r"\bentschieden\b", body, re.I):
                status = "entschieden"
            date = DATE.search(body)
            created = None
            if date:
                try:
                    created = time.mktime(time.strptime(date.group(1), "%Y-%m-%d"))
                except ValueError:
                    created = None
                body = (body[:date.start()] + body[date.end():]).strip(" -–:·,")
            role = ""
            t = ROLE_TAG.search(body)
            if t and (t.group(1) or t.group(2)) in self.roles:
                role = t.group(1) or t.group(2)
                body = (body[:t.start()] + body[t.end():]).strip(" -–:·,")
            else:
                lead = ROLE_LEAD.match(body)
                if lead and lead.group(1) in self.roles:
                    role = lead.group(1)
                    body = body[lead.end():]
            body = body.strip()
            if not body:
                continue
            art = "frage" if (body.rstrip().endswith("?") or re.match(r"(?i)frage\b", body)) else "meldung"
            out.append({"rolle": role or default_role or self.concierge_role, "art": art, "text": body,
                        "status": status, "erstellt": created})
        return out

    def import_text(self, text: str, apply: bool, default_role: str = "") -> dict:
        found = self.parse(text, default_role)
        new = dup = 0
        for item in found:
            masked = secrets_scan.mask(clean(item["text"], 4000))[0]
            exists = self.store.one("SELECT 1 FROM ausgang WHERE hash=?", (self._hash(item["rolle"], masked),))
            if exists:
                dup += 1
                item["doppelt"] = True
                continue
            new += 1
            if apply:
                self.add(item["rolle"], item["art"], item["text"], created=item["erstellt"], status=item["status"])
        return {"erkannt": found, "neu": new, "doppelt": dup, "ausgefuehrt": apply}
