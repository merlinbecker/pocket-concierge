"""Kern der Eingangs-Queue (Spec 024): Ablegen, Zustände mit Verlauf, Themen und Ordnung, Batches, Eingriffe,
Zeitgrenze, Aufbewahrung, Benachrichtigung, Übersicht.

Kein Modellaufruf hier; die Triage (``triage.py``) liefert nur ein geprüftes Ergebnis, das ``apply_triage``
übernimmt. Alle Texte werden vor dem Speichern maskiert (``secrets_scan.py``).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
import unicodedata
import uuid
from pathlib import Path

from . import secrets_scan, triage
from .config import Config
from .store import Store

STATES = ("received", "transcribed", "triaged", "queued", "in_progress", "done", "parked", "error")
TRANSITIONS = {
    None: {"received"},
    "received": {"transcribed", "triaged", "error"},
    "transcribed": {"triaged", "error"},
    "triaged": {"queued"},
    "queued": {"in_progress", "parked", "done"},
    "in_progress": {"done", "parked", "error", "queued"},
    "parked": {"queued", "done", "error"},
    "error": {"queued", "done", "received"},   # received: Sprache erneut transkribieren (Durchstich 01.12.)
    "done": set(),
}
ARTS = ("text", "sprache", "interaktion", "nachtrag", "chat")
PARK_REASONS = ("rueckfrage", "bestaetigung", "quota", "spaeter")
OPEN = ("received", "transcribed", "triaged", "queued", "in_progress", "parked", "error")
WAITING = ("triaged", "queued")
MOVABLE = ("received", "transcribed", "triaged", "queued", "parked")
MERGEABLE = ("triaged", "queued", "parked")
FIXED_THEMES = (("allgemein", "Allgemein"), ("erinnerungen", "Erinnerungen"))
ID_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")
MAX_TEXT = 4000


class QueueError(Exception):
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(message or code)
        self.status, self.code, self.message = status, code, message or code


def slug(name: str) -> str:
    s = (name or "").strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:40].strip("-")


def clean(text, limit: int) -> str:
    t = "".join(ch for ch in str(text or "") if ch.isprintable() or ch in "\n\t").strip()
    return t[:limit]


class Queue:
    def __init__(self, cfg: Config, clock=time.time):
        self.cfg = cfg
        self.now = clock
        self.store = Store(cfg.data / "eingang.db")
        with self.store.tx():
            for i, (name, title) in enumerate(FIXED_THEMES):
                self.store.x("INSERT OR IGNORE INTO themen VALUES (?,?,?,?)", (name, title, float(i), self.now()))

    # ---------- Hilfen ----------
    def row(self, entry_id: str):
        r = self.store.one("SELECT * FROM eintraege WHERE id=?", (entry_id,))
        if not r:
            raise QueueError(404, "unbekannt", f"Eintrag {entry_id} gibt es nicht")
        return r

    def _move(self, r, to: str, reason: str, actor: str, **fields) -> None:
        frm = r["zustand"]
        if to != frm and to not in TRANSITIONS.get(frm, set()):
            raise QueueError(409, "uebergang", f"{frm} → {to} nicht erlaubt")
        now = self.now()
        sets = {"zustand": to, "geaendert": now, **fields}
        if to != frm:
            sets["seit"] = now
        cols = ", ".join(f"{k}=?" for k in sets)
        self.store.x(f"UPDATE eintraege SET {cols} WHERE id=?", (*sets.values(), r["id"]))
        self.store.x("INSERT INTO verlauf (eintrag, ts, von, nach, grund, akteur) VALUES (?,?,?,?,?,?)",
                     (r["id"], now, frm, to, reason, actor))

    def _log(self, entry_id: str, reason: str, actor: str, state: str) -> None:
        """Eingriff ohne Zustandswechsel im Verlauf (umordnen, Priorität, Notiz)."""
        self.store.x("INSERT INTO verlauf (eintrag, ts, von, nach, grund, akteur) VALUES (?,?,?,?,?,?)",
                     (entry_id, self.now(), state, state, reason, actor))

    def ensure_theme(self, name: str, title: str = "") -> str:
        s = slug(name) or "allgemein"
        if self.store.one("SELECT 1 FROM themen WHERE name=?", (s,)):
            return s
        for t in self.store.q("SELECT name, titel FROM themen"):
            if (t["titel"] or "").strip().lower() == (title or name or "").strip().lower():
                return t["name"]
        top = self.store.one("SELECT MAX(pos) AS m FROM themen")["m"] or 0
        self.store.x("INSERT INTO themen VALUES (?,?,?,?)", (s, clean(title or name, 40) or s, top + 1, self.now()))
        return s

    def themes(self) -> list[dict]:
        return [dict(t) for t in self.store.q("SELECT name, titel, pos FROM themen ORDER BY pos, name")]

    def _end_pos(self, theme: str) -> float:
        r = self.store.one("SELECT MAX(pos) AS m FROM eintraege WHERE thema=?", (theme,))
        return (r["m"] or 0) + 1

    def ordered(self, states=WAITING, theme: str = "") -> list:
        marks = ",".join("?" * len(states))
        sql = (f"SELECT e.* FROM eintraege e LEFT JOIN themen t ON t.name = e.thema WHERE e.zustand IN ({marks})"
               + (" AND e.thema = ?" if theme else "") + " ORDER BY t.pos, e.pos, e.seq")
        return self.store.q(sql, (*states, theme) if theme else tuple(states))

    def place(self, r) -> int | None:
        if r["zustand"] not in WAITING:
            return None
        ids = [x["id"] for x in self.ordered(WAITING, r["thema"] or "allgemein")]
        return ids.index(r["id"]) + 1 if r["id"] in ids else None

    def as_dict(self, r, with_place: bool = True) -> dict:
        d = dict(r)
        d["meta"] = json.loads(d.get("meta") or "{}")
        d["dringend"] = bool(d.get("dringend"))
        d.pop("inhalt_hash", None)
        if with_place:
            d["platz"] = self.place(r)
        return d

    # ---------- Ablegen ----------
    def submit(self, actor: str, data: dict) -> dict:
        if not isinstance(data, dict):
            raise QueueError(400, "bad_request", "JSON-Objekt erwartet")
        art = data.get("art")
        if art not in ARTS:
            raise QueueError(400, "art", f"art: {', '.join(ARTS)}")
        entry_id = str(data.get("id") or uuid.uuid4().hex[:12])
        if not ID_RE.fullmatch(entry_id):
            raise QueueError(400, "id", "id: [A-Za-z0-9_-]{1,40}")
        text, found = secrets_scan.mask(clean(data.get("text"), MAX_TEXT))
        audio = clean(data.get("audio"), 300)
        meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
        if len(json.dumps(meta, ensure_ascii=False)) > 2000:
            meta = {}
        if art in ("text", "chat", "interaktion", "nachtrag") and not text:
            raise QueueError(400, "leer", "Text fehlt")
        if art == "sprache" and not (audio or text):
            raise QueueError(400, "leer", "Aufnahme fehlt")
        geraet = clean(data.get("geraet") or "", 40) or actor.split(":", 1)[-1]
        geraet_id = clean(data.get("geraet_id"), 40)
        if geraet_id and ID_RE.fullmatch(geraet_id):
            meta["geraet_id"] = geraet_id    # Spec 025: Quittung nur an dieses Gerät des Kartenverteilers
        preset_theme = clean(data.get("thema"), 40)
        if preset_theme:
            meta["thema_vorgabe"] = preset_theme
        dringend = 1 if data.get("dringend") else 0
        h = hashlib.sha256(json.dumps([art, text, audio, meta], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        warn = ",".join(f"geheimnis:{k}" for k in found)
        with self.store.tx():
            old = self.store.one("SELECT * FROM eintraege WHERE id=?", (entry_id,))
            if old:
                if old["inhalt_hash"] != h:
                    raise QueueError(409, "konflikt", "gleiche ID, anderer Inhalt")
                return {"id": entry_id, "seq": old["seq"], "zustand": old["zustand"], "neu": False,
                        **({"warnung": old["warnung"]} if old["warnung"] else {})}
            seq = (self.store.one("SELECT MAX(seq) AS m FROM eintraege")["m"] or 0) + 1
            now = self.now()
            self.store.x(
                "INSERT INTO eintraege (id, seq, art, quelle, geraet, erstellt, text, audio, meta, zustand, versuche,"
                " dringend, warnung, inhalt_hash, geaendert, seit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (entry_id, seq, art, actor, geraet, now, text, audio, json.dumps(meta, ensure_ascii=False),
                 "received", 0, dringend, warn, h, now, now))
            r = self.row(entry_id)
            self.store.x("INSERT INTO verlauf (eintrag, ts, von, nach, grund, akteur) VALUES (?,?,?,?,?,?)",
                         (entry_id, now, None, "received", "abgelegt" + (f" ({warn})" if warn else ""), actor))
            if art == "sprache" and text:
                self._move(r, "transcribed", "Transkript mitgeliefert", actor)
            elif art in ("interaktion", "nachtrag"):
                self.apply_triage(entry_id, triage.rules(art, text, meta, self.cfg.concierge_role), "regel", actor)
            r = self.row(entry_id)
        out = {"id": entry_id, "seq": seq, "zustand": r["zustand"], "neu": True}
        if warn:
            out["warnung"] = warn
        return out

    def transcript(self, actor: str, entry_id: str, text: str | None = None, error: str = "",
                   final: bool = False) -> dict:
        with self.store.tx():
            r = self.row(entry_id)
            if r["zustand"] != "received" or r["art"] != "sprache":
                return {"id": entry_id, "zustand": r["zustand"], "ignoriert": True}
            if text is not None and clean(text, MAX_TEXT):
                masked, found = secrets_scan.mask(clean(text, MAX_TEXT))
                warn = ",".join([w for w in (r["warnung"] or "").split(",") if w] +
                                [f"geheimnis:{k}" for k in found])
                self._move(r, "transcribed", "transkribiert", actor, text=masked, warnung=warn)
            else:
                tries = (r["versuche"] or 0) + 1
                reason = clean(error, 120) or "nichts verstanden"
                if final or tries >= self.cfg.max_attempts:
                    self._move(r, "error", f"Transkription: {reason}", actor, versuche=tries)
                else:
                    self.store.x("UPDATE eintraege SET versuche=?, geaendert=? WHERE id=?",
                                 (tries, self.now(), entry_id))
                    self._log(entry_id, f"Transkription gescheitert ({tries}): {reason}", actor, "received")
            r = self.row(entry_id)
        return {"id": entry_id, "zustand": r["zustand"]}

    def open_audio(self, min_age: float = 0) -> list[dict]:
        limit = self.now() - min_age
        return [{"id": r["id"], "audio": r["audio"], "versuche": r["versuche"]} for r in self.store.q(
            "SELECT id, audio, versuche, geaendert FROM eintraege WHERE zustand='received' AND art='sprache' "
            "AND geaendert <= ? ORDER BY seq", (limit,))]

    # ---------- Triage ----------
    def triage_pending(self) -> list:
        return self.store.q("SELECT * FROM eintraege WHERE (zustand='transcribed') OR (zustand='received' AND "
                            "art IN ('text','chat')) ORDER BY seq")

    def apply_triage(self, entry_id: str, result: dict, how: str, actor: str = "triage") -> dict:
        with self.store.tx():
            r = self.row(entry_id)
            if r["zustand"] not in ("received", "transcribed"):
                return {"id": entry_id, "zustand": r["zustand"], "ignoriert": True}
            meta = json.loads(r["meta"] or "{}")
            preset = meta.get("thema_vorgabe")
            theme = self.ensure_theme(preset or result.get("thema") or "allgemein",
                                      preset or result.get("thema_titel") or result.get("thema") or "")
            fields = {"thema": theme, "projekt": clean(result.get("projekt") or "", 40) or None,
                      "typ": result.get("art") or "aufgabe",
                      "dringend": 1 if (r["dringend"] or result.get("dringlichkeit") == "dringend") else 0,
                      "ziel_rolle": result.get("ziel_rolle") or self.cfg.concierge_role,
                      "kurz": secrets_scan.mask(clean(result.get("kurz") or "", 80))[0],
                      "einordnung": "manuell" if preset and how == "triage" else how,
                      "pos": self._end_pos(theme)}
            label = {"triage": "eingeordnet", "rueckfall": "Rückfall-Einordnung", "regel": "nach Regel eingeordnet",
                     "manuell": "eingeordnet (Thema vorgegeben)"}.get(fields["einordnung"], how)
            self._move(r, "triaged", f"{label}: {theme}", actor, **fields)
            self._move(self.row(entry_id), "queued", "eingereiht", actor)
            r = self.row(entry_id)
        return self.as_dict(r)

    # ---------- Abarbeiten ----------
    def next_batch(self, max_n: int = 0, theme: str = "", mode: str = "normal") -> list:
        max_n = max(1, min(max_n or self.cfg.batch_max, 50))
        cand = self.ordered(("queued",), slug(theme) if theme else "")
        urgent = [r for r in cand if r["dringend"]]
        if urgent:
            return urgent[:max_n]
        if mode == "save" or not cand:
            return []
        first = cand[0]["thema"]
        return [r for r in cand if r["thema"] == first][:max_n]

    def claim(self, actor: str, max_n: int = 0, theme: str = "", mode: str = "normal") -> dict:
        if mode == "paused":
            raise QueueError(423, "quota", "Quota-Pause: nichts gezogen")
        with self.store.tx():
            batch = self.next_batch(max_n, theme, mode)
            if not batch:
                hint = "Sparbetrieb: nur dringende" if mode == "save" else "nichts wartet"
                return {"batch": None, "eintraege": [], "hinweis": hint}
            bid = "b" + uuid.uuid4().hex[:10]
            ids = [r["id"] for r in batch]
            self.store.x("INSERT INTO batches VALUES (?,?,?,?)", (bid, self.now(), actor, json.dumps(ids)))
            for r in batch:
                self._move(r, "in_progress", f"gezogen (Batch {bid})", actor, batch=bid)
            self.store.set_meta("claimed_at", str(self.now()))
            return {"batch": bid, "eintraege": [self.as_dict(self.row(i), False) for i in ids]}

    def action(self, actor: str, entry_id: str, what: str, reason: str = "", value: str = "",
               note: str = "") -> dict:
        with self.store.tx():
            r = self.row(entry_id)
            if what == "done":
                self._move(r, "done", clean(note, 200) or "erledigt", actor,
                           **({"notiz": secrets_scan.mask(clean(note, 500))[0]} if note else {}))
            elif what == "park":
                if reason not in PARK_REASONS:
                    raise QueueError(400, "grund", f"grund: {', '.join(PARK_REASONS)}")
                if r["zustand"] in ("received", "transcribed", "triaged"):
                    raise QueueError(409, "uebergang", "erst nach der Einordnung parkbar")
                self._move(r, "parked", f"geparkt: {reason}" + (f" ({clean(note, 120)})" if note else ""), actor,
                           park_grund=reason)
            elif what == "requeue":
                if r["zustand"] not in ("parked", "error", "in_progress"):
                    raise QueueError(409, "uebergang", f"{r['zustand']} lässt sich nicht neu einreihen")
                if r["zustand"] == "error" and r["art"] == "sprache" and not r["text"] and r["audio"]:
                    # Transkription gescheitert, Audio liegt noch: erneut transkribieren (pocket-server nimmt
                    # Aufnahmen in „received“ nach spätestens 2 Minuten wieder auf)
                    self._move(r, "received", "erneut transkribieren", actor, versuche=0)
                    return {"ok": True, "id": entry_id, "zustand": "received"}
                self._move(r, "queued", "wieder eingereiht", actor, park_grund=None, batch=None,
                           thema=r["thema"] or "allgemein", pos=r["pos"] if r["pos"] is not None else
                           self._end_pos(r["thema"] or "allgemein"))
            elif what == "error":
                self._move(r, "error", clean(reason, 200) or "Fehler", actor)
            elif what == "prio":
                if value not in ("dringend", "normal"):
                    raise QueueError(400, "wert", "wert: dringend oder normal")
                if r["zustand"] == "done":
                    raise QueueError(409, "uebergang", "erledigt")
                self.store.x("UPDATE eintraege SET dringend=?, geaendert=? WHERE id=?",
                             (1 if value == "dringend" else 0, self.now(), entry_id))
                self._log(entry_id, f"Priorität: {value}", actor, r["zustand"])
            elif what == "note":
                text = secrets_scan.mask(clean(note or value, 500))[0]
                self.store.x("UPDATE eintraege SET notiz=?, geaendert=? WHERE id=?", (text, self.now(), entry_id))
                self._log(entry_id, "Notiz", actor, r["zustand"])
            else:
                raise QueueError(400, "aktion", "aktion: done, park, requeue, error, prio, note")
            return {"ok": True, "id": entry_id, "zustand": self.row(entry_id)["zustand"]}

    def reorder(self, actor: str, entry_id: str, before: str = "", after: str = "", place: int = 0,
                theme: str = "") -> dict:
        with self.store.tx():
            r = self.row(entry_id)
            if r["zustand"] not in MOVABLE:
                raise QueueError(409, "uebergang", f"{r['zustand']}: nicht verschiebbar")
            anchor = self.row(before or after) if (before or after) else None
            if theme:
                target = self.ensure_theme(theme, theme)
            elif anchor is not None:
                target = anchor["thema"] or "allgemein"
            else:
                target = r["thema"] or "allgemein"
            rest = [x for x in self.store.q(
                "SELECT id FROM eintraege WHERE thema=? AND zustand IN ('received','transcribed','triaged','queued',"
                "'parked','in_progress') AND id<>? ORDER BY pos, seq", (target, entry_id))]
            ids = [x["id"] for x in rest]
            if anchor is not None and anchor["id"] in ids:
                idx = ids.index(anchor["id"]) + (1 if after else 0)
            elif place:
                waiting = [x["id"] for x in self.ordered(WAITING, target) if x["id"] != entry_id]
                idx = ids.index(waiting[place - 1]) if 0 < place <= len(waiting) else len(ids)
            else:
                idx = len(ids)
            ids.insert(idx, entry_id)
            for i, x in enumerate(ids):
                self.store.x("UPDATE eintraege SET pos=? WHERE id=?", (float(i + 1), x))
            self.store.x("UPDATE eintraege SET thema=?, geaendert=? WHERE id=?", (target, self.now(), entry_id))
            moved = f"verschoben nach {target}" if target != r["thema"] else "umgeordnet"
            self._log(entry_id, moved, actor, r["zustand"])
            return {"ok": True, "thema": target, "platz": self.place(self.row(entry_id))}

    def theme_update(self, actor: str, name: str, place: int = 0, title: str = "") -> dict:
        s = slug(name)
        with self.store.tx():
            if not self.store.one("SELECT 1 FROM themen WHERE name=?", (s,)):
                raise QueueError(404, "thema", f"Thema {name} gibt es nicht")
            if title:
                self.store.x("UPDATE themen SET titel=? WHERE name=?", (clean(title, 40), s))
            if place:
                names = [t["name"] for t in self.store.q("SELECT name FROM themen ORDER BY pos, name") if t["name"] != s]
                names.insert(max(0, min(place - 1, len(names))), s)
                for i, n in enumerate(names):
                    self.store.x("UPDATE themen SET pos=? WHERE name=?", (float(i), n))
        return {"ok": True, "thema": s}

    def merge(self, actor: str, target: str, ids: list[str]) -> dict:
        ids = [i for i in dict.fromkeys(ids) if i != target]
        if not ids:
            raise QueueError(400, "ids", "nichts zum Zusammenlegen")
        with self.store.tx():
            t = self.row(target)
            parts, urgent = [t["text"] or ""], t["dringend"]
            for i in ids:
                r = self.row(i)
                if r["zustand"] not in MERGEABLE:
                    raise QueueError(409, "uebergang", f"{i} ({r['zustand']}) lässt sich nicht zusammenlegen")
            if t["zustand"] not in MERGEABLE:
                raise QueueError(409, "uebergang", f"{target} ({t['zustand']}) lässt sich nicht zusammenlegen")
            for i in ids:
                r = self.row(i)
                parts.append(f"— zusammengelegt aus {i} —\n{r['text'] or ''}")
                urgent = urgent or r["dringend"]
                self._move(r, "done", f"zusammengelegt in {target}", actor, zusammengelegt_in=target)
            self.store.x("UPDATE eintraege SET text=?, dringend=?, geaendert=? WHERE id=?",
                         ("\n\n".join(parts)[:MAX_TEXT * 4], 1 if urgent else 0, self.now(), target))
            self._log(target, f"zusammengelegt mit {', '.join(ids)}", actor, t["zustand"])
        return {"ok": True, "id": target}

    # ---------- Takt ----------
    def timeouts(self) -> list[str]:
        changed = []
        limit = self.now() - self.cfg.max_work_s
        with self.store.tx():
            for r in self.store.q("SELECT * FROM eintraege WHERE zustand='in_progress' AND seit < ?", (limit,)):
                tries = (r["versuche"] or 0) + 1
                if tries >= self.cfg.max_attempts:
                    self._move(r, "error", f"Zeitüberschreitung ({tries} Versuche)", "takt", versuche=tries)
                else:
                    self._move(r, "queued", f"Zeitüberschreitung, wieder eingereiht ({tries})", "takt",
                               versuche=tries, batch=None)
                changed.append(r["id"])
        return changed

    def purge(self) -> dict:
        limit = self.now() - self.cfg.keep_days * 86400
        gone = self.store.q("SELECT id, audio FROM eintraege WHERE zustand IN ('done','error') AND seit < ?",
                            (limit,))
        with self.store.tx():
            for r in gone:
                self.store.x("DELETE FROM verlauf WHERE eintrag=?", (r["id"],))
                self.store.x("DELETE FROM eintraege WHERE id=?", (r["id"],))
            n_out = self.store.x("DELETE FROM ausgang WHERE status IN ('besprochen','entschieden') AND geaendert < ?",
                                 (limit,))
            live = {r["batch"] for r in self.store.q("SELECT DISTINCT batch FROM eintraege WHERE batch IS NOT NULL")}
            for b in self.store.q("SELECT id FROM batches WHERE erstellt < ?", (limit,)):
                if b["id"] not in live:
                    self.store.x("DELETE FROM batches WHERE id=?", (b["id"],))
        audio = 0
        root = self.cfg.audio_root.resolve() if self.cfg.audio_root else None
        for r in gone:
            if not root:
                break
            d = (root / r["id"]).resolve()
            if d.parent == root and d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
                audio += 1
        self.store.set_meta("last_purge", str(self.now()))
        return {"eintraege": len(gone), "ausgang": n_out, "aufnahmen": audio}

    def pending_notification(self, mode: str) -> dict | None:
        """Benachrichtigung für den Concierge fällig? → {text, dringend, seq} oder None (FR-017)."""
        if mode == "paused" or self.store.one("SELECT 1 FROM eintraege WHERE zustand='in_progress'"):
            return None
        queued = self.ordered(("queued",))
        if mode == "save":
            queued = [r for r in queued if r["dringend"]]
        if not queued:
            return None
        now = self.now()
        seen = int(self.store.meta("notified_seq", "0") or 0)
        at = float(self.store.meta("notified_at", "0") or 0)
        claimed = float(self.store.meta("claimed_at", "0") or 0)
        new = [r for r in queued if r["seq"] > seen]
        urgent = any(r["dringend"] for r in new)
        if new:
            due = urgent or now - max(r["seit"] for r in new) >= self.cfg.collect_s \
                or now - min(r["seit"] for r in new) >= self.cfg.collect_max_s
        else:
            due = (claimed >= at > 0 and now - claimed >= self.cfg.collect_s) or now - at >= self.cfg.remind_s
        if not due:
            return None
        counts: dict[str, int] = {}
        for r in queued:
            counts[r["thema"]] = counts.get(r["thema"], 0) + 1
        n_urgent = sum(1 for r in queued if r["dringend"])
        parts = ", ".join(f"{k}: {v}" for k, v in counts.items())
        text = (f"Eingangs-Queue: {len(queued)} {'Eintrag wartet' if len(queued) == 1 else 'Einträge warten'} "
                f"({parts})" + (f", davon {n_urgent} dringend" if n_urgent else "") + ".\n"
                "Abholen: pocket-queue claim (Vorschau: pocket-queue next, Überblick: pocket-queue list). "
                "Je Eintrag danach pocket-queue done|park. Auf diese Nachricht nicht antworten.\n")
        return {"text": text, "dringend": bool(n_urgent), "seq": max(r["seq"] for r in queued)}

    def mark_notified(self, seq: int) -> None:
        self.store.set_meta("notified_seq", str(max(seq, int(self.store.meta("notified_seq", "0") or 0))))
        self.store.set_meta("notified_at", str(self.now()))

    # ---------- Lesen ----------
    def show(self, entry_id: str) -> dict:
        r = self.row(entry_id)
        d = self.as_dict(r)
        d["verlauf"] = [dict(v) for v in self.store.q(
            "SELECT ts, von, nach, grund, akteur FROM verlauf WHERE eintrag=? ORDER BY id", (entry_id,))]
        return d

    def listing(self, state: str = "", theme: str = "", all_: bool = False) -> list[dict]:
        if state:
            if state not in STATES:
                raise QueueError(400, "zustand", f"zustand: {', '.join(STATES)}")
            states: tuple = (state,)
        else:
            states = STATES if all_ else OPEN
        return [self.as_dict(r) for r in self.ordered(states, slug(theme) if theme else "")]

    def status(self) -> dict:
        counts = {s: 0 for s in STATES}
        for r in self.store.q("SELECT zustand, COUNT(*) AS n FROM eintraege GROUP BY zustand"):
            counts[r["zustand"]] = r["n"]
        themes: dict[str, int] = {}
        for r in self.ordered(("queued",)):
            themes[r["thema"]] = themes.get(r["thema"], 0) + 1
        batch = self.store.q("SELECT DISTINCT batch FROM eintraege WHERE zustand='in_progress'")
        return {"zustaende": counts, "themen": themes, "batch": [b["batch"] for b in batch],
                "triage_offen": len(self.triage_pending()),
                "dringend": sum(1 for r in self.ordered(("queued",)) if r["dringend"])}

    def overview(self) -> dict:
        themes = []
        entries = self.ordered(OPEN)
        by: dict[str, list] = {}
        for r in entries:
            by.setdefault(r["thema"] or "", []).append(self.as_dict(r))
        for t in self.themes():
            themes.append({**t, "eintraege": by.pop(t["name"], [])})
        if by.get(""):
            themes.insert(0, {"name": "", "titel": "Noch nicht eingeordnet", "pos": -1, "eintraege": by.pop("")})
        done = [self.as_dict(r, False) for r in self.store.q(
            "SELECT * FROM eintraege WHERE zustand='done' ORDER BY seit DESC LIMIT 20")]
        return {"themen": themes, "erledigt": done, "status": self.status()}

