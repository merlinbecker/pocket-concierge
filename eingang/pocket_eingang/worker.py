"""Dienst und Hintergrund-Takt der Eingangs-Queue (Spec 024): Triage, Karte, Benachrichtigung, Zeitgrenze, Aufräumen.

Alle Außenaufrufe (``claude``, ``pocket-card``, ``pocket-inbox``, ``pocket-quota``) laufen über ``run`` und sind
in Tests Attrappen. Der Quota-Modus wird kurz zwischengespeichert; ist ``pocket-quota`` nicht nutzbar, gilt
``normal`` (die Rollen selbst bleiben durch den Watcher geschützt).
"""
from __future__ import annotations

import json
import logging
import subprocess
import threading
import time

from . import triage
from .ausgang import Ausgang
from .config import Config
from .core import Queue, QueueError, clean

log = logging.getLogger("pqe")
ART_LABEL = {"idee": "Idee", "aufgabe": "Aufgabe", "termin": "Termin", "frage": "Frage"}
CARD_ARTS = ("text", "sprache")
# Spec 025: Knöpfe der Quittungskarte (Wert → Aktion der Queue) und welche Zustände sie zulassen
ANSWERS = {"eingang:dringend": ("prio", "dringend"), "eingang:normal": ("prio", "normal"),
           "eingang:parken": ("park", "spaeter"), "eingang:einreihen": ("requeue", ""),
           "eingang:zurueckziehen": ("done", "")}
ANSWER_STATES = {"eingang:dringend": ("queued",), "eingang:normal": ("queued",), "eingang:parken": ("queued",),
                 "eingang:einreihen": ("parked", "error"), "eingang:zurueckziehen": ("queued", "parked", "error")}
WITHDRAWN = "zurückgezogen am Gerät"
TITLE = {"in_progress": "In Arbeit", "parked": "Geparkt", "error": "Fehler", "done": "Erledigt"}
TIMEOUT_EVERY, PURGE_EVERY = 60.0, 6 * 3600.0


class Quota:
    """Quota-Modus und Kurzstand aus ``pocket-quota`` (Spec 003), mit Zwischenspeicher."""

    def __init__(self, cfg: Config, run=subprocess.run, clock=time.time):
        self.cfg, self.run, self.now = cfg, run, clock
        self._mode: tuple[float, str] = (0.0, "normal")
        self._status: tuple[float, dict] = (0.0, {})

    def _call(self, *args: str) -> str:
        try:
            r = self.run(self.cfg.quota_cmd + list(args), capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return r.stdout if r.returncode == 0 else ""

    def mode(self) -> str:
        if self.now() - self._mode[0] < 30:
            return self._mode[1]
        out = self._call("mode").strip()
        mode = out if out in ("paused", "save", "normal") else "normal"
        self._mode = (self.now(), mode)
        return mode

    def status(self) -> dict:
        if self.now() - self._status[0] < 60 and self._status[1]:
            return self._status[1]
        try:
            d = json.loads(self._call("status", "--json") or "{}")
        except ValueError:
            d = {}
        usage = d.get("usage") if isinstance(d.get("usage"), dict) else {}
        pause = d.get("pause") if isinstance(d.get("pause"), dict) else None

        def pct(k):
            v = usage.get(k)
            return round(v["pct"]) if isinstance(v, dict) and isinstance(v.get("pct"), (int, float)) else None
        out = {"modus": self.mode(), "pause_bis": pause.get("until") if pause else None,
               "woche": pct("seven_day"), "fuenf_h": pct("five_hour"), "triage_24h": self.triage_24h()}
        self._status = (self.now(), out)
        return out

    def triage_24h(self) -> dict:
        since, n, tokens, cost = self.now() - 86400, 0, 0, 0.0
        try:
            lines = self.cfg.usage_file.read_text(encoding="utf-8").splitlines()[-5000:]
        except OSError:
            lines = []
        for ln in lines:
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("ts", 0) < since:
                continue
            n += 1
            u = d.get("usage") or {}
            tokens += sum(int(u.get(k) or 0) for k in ("input_tokens", "output_tokens",
                                                       "cache_creation_input_tokens", "cache_read_input_tokens"))
            cost += float(d.get("cost_usd") or 0)
        return {"aufrufe": n, "token": tokens, "kosten_usd": round(cost, 4)}


class Service:
    def __init__(self, cfg: Config, run=subprocess.run, clock=time.time):
        self.cfg, self.run, self.now = cfg, run, clock
        self.queue = Queue(cfg, clock=clock)
        self.ausgang = Ausgang(self.queue.store, cfg.roles, cfg.concierge_role, clock=clock)
        self.quota = Quota(cfg, run=run, clock=clock)
        self.wake = threading.Event()
        self.last_timeout = self.last_purge = 0.0

    # ---------- Karte und Benachrichtigung ----------
    def card(self, e: dict) -> dict:
        theme = next((t["titel"] for t in self.queue.themes() if t["name"] == e["thema"]), e["thema"])
        state = e.get("zustand") or "queued"
        line2 = f"{ART_LABEL.get(e.get('typ'), 'Aufgabe')} · für {e.get('ziel_rolle') or self.cfg.concierge_role}"
        if e.get("dringend"):
            line2 += " · dringend"
        place = f", Platz {e.get('platz') or '?'}" if state in ("triaged", "queued") else ""
        elements = [{"t": "text", "s": f"Thema *{theme}*{place}"}, {"t": "text", "s": line2}]
        if e.get("kurz"):
            elements.append({"t": "text", "s": e["kurz"]})
        if e.get("warnung"):
            elements.append({"t": "text", "s": "Geheimnis maskiert: bitte über den Broker hinterlegen."})
        title = TITLE.get(state, "Abgelegt")
        if state == "done" and (e.get("notiz") or "").startswith(WITHDRAWN):
            title = "Zurückgezogen"
        card = {"v": 1, "title": title, "kind": "status", "key": f"eingang-{e['id']}", "topic": "eingang",
                "elements": elements}
        choices = self.choices(e)
        if choices:
            card["choices"] = choices
        return card

    @staticmethod
    def choices(e: dict) -> list[dict]:
        """Knöpfe passend zum Zustand (Spec 025, W4); die Antwort kommt über den Kartenverteiler zurück.

        Spec 052: vorn „Okay“ (schließt nur das Fenster, Aktion `close`), „Parken“ entfällt; die Queue nimmt
        `eingang:parken` von alten Quittungen weiter an."""
        state = e.get("zustand")
        okay = {"label": "Okay", "value": "close", "action": "close"}
        if state in ("triaged", "queued"):
            prio = ({"label": "Normal", "value": "eingang:normal"} if e.get("dringend")
                    else {"label": "Dringend", "value": "eingang:dringend"})
            return [okay, prio, {"label": "Zurückziehen", "value": "eingang:zurueckziehen"}]
        if state in ("parked", "error"):
            return [okay, {"label": "Einreihen", "value": "eingang:einreihen"},
                    {"label": "Zurückziehen", "value": "eingang:zurueckziehen"}]
        return []

    def answer(self, data: dict) -> dict:
        """Antwort vom Gerät auf eine Quittungskarte (Spec 025, W4): Eingriff wie in der UI, dann neue Karte.

        Passt der Knopf nicht mehr zum Zustand (z. B. inzwischen gezogen), bleibt der Eintrag unverändert und das
        Gerät bekommt die Karte mit dem aktuellen Stand."""
        card = data.get("card") if isinstance(data.get("card"), dict) else {}
        key = str(card.get("key") or "")
        value = str(data.get("value") or "")
        if not key.startswith("eingang-") or data.get("action", "choose") != "choose" or value not in ANSWERS:
            raise QueueError(400, "antwort", "keine Antwort auf eine Quittungskarte")
        entry_id = key[len("eingang-"):]
        actor = "geraet:" + (clean(data.get("geraet"), 40) or "unbekannt")
        e = self.queue.show(entry_id)
        what, arg = ANSWERS[value]
        applied, reason = False, ""
        if e["zustand"] in ANSWER_STATES[value]:
            try:
                if what == "prio":
                    self.queue.action(actor, entry_id, "prio", value=arg)
                elif what == "park":
                    self.queue.action(actor, entry_id, "park", reason=arg, note="am Gerät")
                elif what == "requeue":
                    self.queue.action(actor, entry_id, "requeue")
                else:
                    self.queue.action(actor, entry_id, "done", note=WITHDRAWN)
                applied = True
            except QueueError as ex:
                reason = ex.code
        else:
            reason = f"zustand:{e['zustand']}"
        e = self.queue.as_dict(self.queue.row(entry_id))
        self.send_card(e)
        self.wake.set()
        log.info("Antwort %s auf Eintrag %s: %s", value, entry_id, "übernommen" if applied else reason)
        return {"ok": applied, "id": entry_id, "zustand": e["zustand"], **({"grund": reason} if reason else {})}

    def send_card(self, e: dict) -> bool:
        cmd = self.cfg.card_cmd + ["--job", e["id"], "--typ", "eingang"]
        target = (e.get("meta") or {}).get("geraet_id")
        if target:
            cmd += ["--an-geraet", target]
        cmd += ["-"]
        try:
            r = self.run(cmd, input=json.dumps(self.card(e), ensure_ascii=False), capture_output=True, text=True,
                         timeout=30)
        except (OSError, subprocess.TimeoutExpired) as ex:
            log.warning("Karte für %s nicht zugestellt: %s", e["id"], type(ex).__name__)
            return False
        if r.returncode != 0:
            log.warning("Karte für %s nicht zugestellt: Code %s", e["id"], r.returncode)
        return r.returncode == 0

    def notify(self, mode: str) -> bool:
        n = self.queue.pending_notification(mode)
        if not n:
            return False
        cmd = self.cfg.inbox_cmd + ["--to", self.cfg.concierge_role, "--from", "eingang", "--kind", "web"]
        if n["dringend"]:
            cmd += ["--priority", "dringend"]
        try:
            r = self.run(cmd + ["-"], input=n["text"], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as ex:
            log.warning("Concierge nicht benachrichtigt: %s", type(ex).__name__)
            return False
        if r.returncode != 0:
            log.warning("Concierge nicht benachrichtigt: pocket-inbox Code %s", r.returncode)
            return False
        self.queue.mark_notified(n["seq"])
        log.info("Concierge benachrichtigt (bis Eingang %s%s)", n["seq"], ", dringend" if n["dringend"] else "")
        return True

    # ---------- Triage ----------
    def triage_one(self, mode: str) -> bool:
        pending = self.queue.triage_pending()
        if not pending:
            return False
        r = pending[0]
        if self.cfg.triage:
            if mode not in self.cfg.triage_modes:
                return False
            themes = [t["name"] for t in self.queue.themes()]
            result, how = triage.classify(self.cfg, r, themes, run=self.run, clock=self.now)
        else:
            result, how = triage.fallback(r["text"] or "", self.cfg.concierge_role), "regel"
        e = self.queue.apply_triage(r["id"], result, how)
        log.info("Eintrag %s eingeordnet (%s): %s", r["id"], how, e.get("thema"))
        if r["art"] in CARD_ARTS and not e.get("ignoriert"):
            self.send_card(e)
        return True

    def step(self) -> bool:
        """Ein Durchlauf; True, wenn es gleich weitergehen soll."""
        mode = self.quota.mode()
        busy = self.triage_one(mode)
        self.notify(mode)
        now = self.now()
        if now - self.last_timeout >= TIMEOUT_EVERY:
            self.last_timeout = now
            for i in self.queue.timeouts():
                log.warning("Eintrag %s: Zeitüberschreitung in Bearbeitung", i)
        if now - self.last_purge >= PURGE_EVERY:
            self.last_purge = now
            out = self.queue.purge()
            if any(out.values()):
                log.info("Aufbewahrung: %s Einträge, %s Ausgang, %s Aufnahmen gelöscht",
                         out["eintraege"], out["ausgang"], out["aufnahmen"])
        return busy

    def loop(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                if self.step():
                    continue
            except Exception:  # noqa: BLE001
                log.exception("Takt gescheitert")
            self.wake.wait(5.0)
            self.wake.clear()
