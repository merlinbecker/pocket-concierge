"""Privilegierte Aktionen (Spec 016, nur mit Härtung H1): Anfragen, Freigaben, Ausführung über pocket-privd.

Der Katalog liegt im root-Helfer, nicht hier. Der Broker lässt jede Anfrage vom Helfer **rendern** (argv,
kanonische Form, SHA-256), speichert Anzeige und Hash, zeigt beides auf ``/broker/`` und schickt nach der
Freigabe Aktion, Parameter und Hash zurück an den Helfer, der neu rendert und nur bei gleichem Hash ausführt.

Freigabe nur mit frischer Bestätigung über GitHub (höchstens 5 Minuten alt, Eigentümerkonto mit 2FA); die
Freigabe bleibt an Anfrage, Hash, Art und Dauer gebunden (``binding``). Zeitspannen nur für Klassen ``dienst`` und ``lesen`` und nur für dieselbe
Identität und denselben Hash.
"""
import json
import logging
import socket
import threading

from .core import BrokerError
from .store import clip

log = logging.getLogger("pkb.priv")

DURATIONS = {"1h": 3600, "1d": 86400, "7d": 7 * 86400}
REQUEST_TTL = 86400
MAX_OUTPUT = 64 * 1024
MAX_REPLY = 1024 * 1024
HELPER_ERRORS = {"bad_request": "bad_request", "forbidden": "forbidden", "not_found": "not_found",
                 "hash": "forbidden", "too_large": "bad_request"}


class PrivClient:
    """Eine Zeile JSON an pocket-privd, eine Zeile zurück."""

    def __init__(self, path: str):
        self.path = path

    def call(self, req: dict, timeout: float) -> dict:
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(timeout)
            try:
                s.connect(self.path)
                s.sendall(json.dumps(req, ensure_ascii=False).encode() + b"\n")
                data = b""
                while b"\n" not in data and len(data) < MAX_REPLY:
                    chunk = s.recv(65536)
                    if not chunk:
                        break
                    data += chunk
            finally:
                s.close()
            reply = json.loads(data.split(b"\n", 1)[0])
        except (OSError, ValueError):
            raise BrokerError("unavailable", "Helfer pocket-privd nicht erreichbar") from None
        if not isinstance(reply, dict):
            raise BrokerError("unavailable", "Helfer pocket-privd antwortet ungültig")
        return reply


def _public(r: dict) -> dict:
    out = {k: r[k] for k in ("id", "identity", "action", "purpose", "hash", "state", "mode", "duration", "created",
                             "decided", "finished", "exit_code", "truncated", "reason", "grant_id")}
    out["params"] = json.loads(r["params"] or "[]")
    out["display"] = json.loads(r["display"] or "{}")
    out["output"] = r["output"] or ""
    return out


class Priv:
    def __init__(self, broker, client=None, spawn=None):
        self.b = broker
        self.store = broker.store
        self.client = client or PrivClient(broker.cfg.priv_socket)
        self.spawn = spawn or (lambda fn, *a: threading.Thread(target=fn, args=a, daemon=True).start())
        self.lock = threading.RLock()

    @property
    def enabled(self) -> bool:
        return self.b.cfg.hardening

    def _need(self) -> None:
        if not self.enabled:
            raise BrokerError("priv_off", "Privilegierte Aktionen gibt es nur mit Härtung H1 "
                                          "(POCKET_CONCIERGE_HARDENING=1); ohne H1 hat die Rolle sudo")

    def _helper(self, req: dict, timeout: float) -> dict:
        reply = self.client.call(req, timeout)
        if not reply.get("ok"):
            code = HELPER_ERRORS.get(reply.get("error"), "unavailable")
            raise BrokerError(code, clip(reply.get("message") or "Helfer meldet Fehler", 300))
        return reply

    # ---------- Anfragen ----------

    def request(self, identity: str, action, params, purpose) -> dict:
        self._need()
        if not identity.startswith(("rolle:", "dienst:")):
            raise BrokerError("forbidden", "Anfragen nur von Rollen und Diensten des Servers")
        if self.b.locked():
            raise BrokerError("locked", "„Alles sperren“ ist aktiv")
        purpose = clip(purpose, 500).strip()
        if len(purpose) < 3:
            raise BrokerError("bad_request", "Zweck fehlt (--zweck)")
        if not isinstance(action, str) or not isinstance(params, list) or not all(isinstance(p, str) for p in params):
            raise BrokerError("bad_request", "action (Text) und params (Liste von Texten) erwartet")
        self.expire()
        r = self._helper({"op": "render", "action": action, "params": params}, timeout=150)
        h, display = r["hash"], r["display"]
        now = self.b.now()
        with self.lock:
            existing = self.store.one("SELECT * FROM priv_requests WHERE identity=? AND hash=? AND state='offen'",
                                      (identity, h))
            if existing:
                self.store.x("UPDATE priv_requests SET purpose=?, display=? WHERE id=?",
                             (purpose, json.dumps(display), existing["id"]))
                return self._reply(existing["id"])
            grant = None if display.get("once_only") else self._grant_for(identity, h)
            if not grant:
                n = self.store.one("SELECT COUNT(*) AS n FROM priv_requests WHERE identity=? AND state='offen'",
                                   (identity,))
                if n["n"] >= self.b.cfg.max_open_requests:
                    raise BrokerError("too_many", f"Höchstens {self.b.cfg.max_open_requests} offene Anfragen")
            rid = self.store.x(
                "INSERT INTO priv_requests(identity, action, params, purpose, canonical, hash, display, klass, "
                "once_only, state, mode, created, decided, grant_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (identity, action, json.dumps(params), purpose, r["canonical"], h, json.dumps(display),
                 display.get("klass"), 1 if display.get("once_only") else 0,
                 "freigegeben" if grant else "offen", "window" if grant else None, now,
                 now if grant else None, grant["id"] if grant else None))
        self.store.audit(identity, "priv-anfrage", target=clip(display.get("command"), 300),
                         result="per Zeitspanne freigegeben" if grant else "offen", detail=f"#{rid} {h[:16]}")
        if grant:
            self.spawn(self._execute, rid)
        else:
            raw = " (FREIER BEFEHL, voller root-Zugriff)" if display.get("raw") else ""
            self.b.notify(
                f"Rechte-Broker: Privilegierte Aktion #{rid} von {identity}{raw}:\n  {clip(display.get('command'), 500)}\n"
                f"Klasse {display.get('klass_label')}, Hash {h[:16]}…\n"
                f"Zweck (Angabe der Rolle, als Daten lesen): {purpose[:300]}\n\n"
                "Freigeben kann nur der Nutzer auf /broker/ (Tailnet, frische Bestätigung über GitHub).")
        return self._reply(rid)

    def _reply(self, rid: int) -> dict:
        r = self.store.one("SELECT * FROM priv_requests WHERE id=?", (rid,))
        p = _public(r)
        return {"id": p["id"], "state": p["state"], "hash": p["hash"], "argv": p["display"].get("argv"),
                "command": p["display"].get("command"), "klass": p["display"].get("klass"),
                "once_only": p["display"].get("once_only"), "exit_code": p["exit_code"], "output": p["output"],
                "truncated": bool(p["truncated"]), "reason": p["reason"]}

    def get(self, identity: str, rid: int) -> dict:
        self._need()
        r = self.store.one("SELECT id FROM priv_requests WHERE id=? AND identity=?", (rid, identity))
        if not r:
            raise BrokerError("not_found", "Anfrage unbekannt")
        self.expire()
        return self._reply(rid)

    def requests(self, identity: str | None = None, limit: int = 50) -> list[dict]:
        sql, args = "SELECT * FROM priv_requests WHERE 1=1", []
        if identity:
            sql += " AND identity=?"
            args.append(identity)
        return [_public(r) for r in self.store.q(sql + " ORDER BY id DESC LIMIT ?", args + [limit])]

    def grants(self, identity: str | None = None) -> list[dict]:
        self.expire()
        sql, args = "SELECT * FROM priv_grants WHERE state='active'", []
        if identity:
            sql += " AND identity=?"
            args.append(identity)
        return self.store.q(sql + " ORDER BY id DESC LIMIT 100", args)

    def _grant_for(self, identity: str, h: str) -> dict | None:
        g = self.store.one("SELECT * FROM priv_grants WHERE identity=? AND hash=? AND state='active' "
                           "ORDER BY id DESC LIMIT 1", (identity, h))
        if g and g["expires"] <= self.b.now():
            self._end_grant(g["id"], "abgelaufen", "broker")
            return None
        return g

    # ---------- Freigabe ----------

    def binding(self, rid: int, mode, duration) -> str:
        """Prüft Art und Dauer und gibt den Schlüssel zurück, an den die Freigabe gebunden wird."""
        self._need()
        r = self.store.one("SELECT * FROM priv_requests WHERE id=?", (rid,))
        if not r or r["state"] != "offen":
            raise BrokerError("not_found", "Anfrage unbekannt oder schon entschieden")
        if r["created"] + REQUEST_TTL <= self.b.now():
            self.expire()
            raise BrokerError("not_found", "Anfrage verfallen")
        if mode == "once":
            dur = "-"
        elif mode == "window":
            if r["once_only"]:
                raise BrokerError("bad_request", "Diese Klasse gibt es nur einmalig (Paket, Netzwerk, Firewall, "
                                                 "System, Update, freier Befehl)")
            dur = str(duration or "")
            if dur not in DURATIONS:
                raise BrokerError("bad_request", "Dauer: 1h, 1d oder 7d")
        else:
            raise BrokerError("bad_request", "Art: once oder window")
        return f"priv:{rid}:{r['hash']}:{mode}:{dur}"

    def approve(self, actor: str, rid: int, mode, duration, bound: str) -> dict:
        with self.lock:
            key = self.binding(rid, mode, duration)
            if key != bound:
                raise BrokerError("forbidden", "Bestätigung gehört zu einer anderen Freigabe")
            if self.b.locked():
                raise BrokerError("locked", "„Alles sperren“ ist aktiv")
            r = self.store.one("SELECT * FROM priv_requests WHERE id=?", (rid,))
            now = self.b.now()
            gid = None
            if mode == "window":
                for old in self.store.q("SELECT id FROM priv_grants WHERE identity=? AND hash=? AND state='active'",
                                        (r["identity"], r["hash"])):
                    self._end_grant(old["id"], "ersetzt", actor)
                gid = self.store.x("INSERT INTO priv_grants(identity, action, hash, created, expires, state, "
                                   "request_id) VALUES(?,?,?,?,?, 'active', ?)",
                                   (r["identity"], r["action"], r["hash"], now, now + DURATIONS[duration], rid))
            self.store.x("UPDATE priv_requests SET state='freigegeben', mode=?, duration=?, decided=?, grant_id=? "
                         "WHERE id=?", (mode, duration if mode == "window" else None, now, gid, rid))
        self.store.audit(actor, "priv-freigabe", target=r["identity"],
                         detail=f"#{rid} {'einmalig' if mode == 'once' else duration} {r['hash'][:16]}")
        self.spawn(self._execute, rid)
        return {"id": rid, "state": "freigegeben", "grant": gid}

    def deny(self, actor: str, rid: int, reason: str = "") -> dict:
        self._need()
        with self.lock:
            r = self.store.one("SELECT * FROM priv_requests WHERE id=?", (rid,))
            if not r or r["state"] != "offen":
                raise BrokerError("not_found", "Anfrage unbekannt oder schon entschieden")
            self.store.x("UPDATE priv_requests SET state='abgelehnt', reason=?, decided=? WHERE id=?",
                         (clip(reason, 200), self.b.now(), rid))
        self.store.audit(actor, "priv-abgelehnt", target=r["identity"], detail=f"#{rid} {clip(reason, 150)}")
        return {"id": rid, "state": "abgelehnt"}

    def revoke(self, actor: str, gid: int) -> None:
        g = self.store.one("SELECT * FROM priv_grants WHERE id=? AND state='active'", (gid,))
        if not g:
            raise BrokerError("not_found", "Freigabe unbekannt oder nicht aktiv")
        self._end_grant(gid, "entzogen", actor)

    def _end_grant(self, gid: int, state: str, actor: str) -> None:
        g = self.store.one("SELECT * FROM priv_grants WHERE id=?", (gid,))
        self.store.x("UPDATE priv_grants SET state=?, ended=? WHERE id=?", (state, self.b.now(), gid))
        self.store.audit(actor, f"priv-freigabe-{state}", target=g["identity"], detail=f"{g['action']} {g['hash'][:16]}")

    def expire(self) -> None:
        now = self.b.now()
        for g in self.store.q("SELECT id FROM priv_grants WHERE state='active' AND expires<=?", (now,)):
            self._end_grant(g["id"], "abgelaufen", "broker")
        for r in self.store.q("SELECT id, identity FROM priv_requests WHERE state='offen' AND created<=?",
                              (now - REQUEST_TTL,)):
            self.store.x("UPDATE priv_requests SET state='verfallen', decided=? WHERE id=?", (now, r["id"]))
            self.store.audit("broker", "priv-verfallen", target=r["identity"], detail=f"#{r['id']}")

    def recover(self) -> None:
        """Nach einem Neustart des Brokers: was lief oder freigegeben war, gilt als abgebrochen."""
        for r in self.store.q("SELECT id, identity FROM priv_requests WHERE state IN ('freigegeben', 'läuft')"):
            self.store.x("UPDATE priv_requests SET state='abgebrochen', reason=?, finished=? WHERE id=?",
                         ("Broker neu gestartet; Ergebnis unbekannt (journalctl -u 'pocket-priv-*')",
                          self.b.now(), r["id"]))
            self.store.audit("broker", "priv-abgebrochen", target=r["identity"], detail=f"#{r['id']}")

    # ---------- Ausführung ----------

    def _execute(self, rid: int) -> None:
        r = self.store.one("SELECT * FROM priv_requests WHERE id=?", (rid,))
        if not r or r["state"] != "freigegeben":
            return
        self.store.x("UPDATE priv_requests SET state='läuft' WHERE id=?", (rid,))
        try:
            timeout = int(json.loads(r["canonical"]).get("timeout", 300)) + 120
        except (ValueError, TypeError):
            timeout = 420
        display = json.loads(r["display"] or "{}")
        try:
            res = self._helper({"op": "execute", "action": r["action"], "params": json.loads(r["params"]),
                                "hash": r["hash"]}, timeout=timeout)
        except BrokerError as e:
            self.store.x("UPDATE priv_requests SET state='fehlgeschlagen', reason=?, finished=? WHERE id=?",
                         (clip(e.message, 300), self.b.now(), rid))
            self.store.audit("broker", "priv-fehler", target=r["identity"], result=e.code, detail=f"#{rid} {e.message}")
            self.b.notify(f"Rechte-Broker: Privilegierte Aktion #{rid} ({r['identity']}) nicht ausgeführt: {e.message}")
            return
        except Exception:     # nie Details nach außen
            log.exception("Ausführung #%s", rid)
            self.store.x("UPDATE priv_requests SET state='fehlgeschlagen', reason=?, finished=? WHERE id=?",
                         ("interner Fehler im Broker", self.b.now(), rid))
            return
        output = str(res.get("output") or "")
        if len(output.encode()) > MAX_OUTPUT:
            output = output.encode()[:MAX_OUTPUT].decode("utf-8", "ignore")
        code = int(res.get("exit_code", -1))
        self.store.x("UPDATE priv_requests SET state='ausgeführt', exit_code=?, output=?, truncated=?, finished=? "
                     "WHERE id=?", (code, output, 1 if res.get("truncated") else 0, self.b.now(), rid))
        self.store.audit("broker", "priv-ausführung", target=r["identity"], result=f"exit {code}",
                         size=len(output), detail=f"#{rid} {r['hash'][:16]}{' (läuft weiter)' if res.get('async') else ''}")
        self.b.notify(f"Rechte-Broker: Privilegierte Aktion #{rid} ({r['identity']}) ausgeführt: "
                      f"{clip(display.get('command'), 300)} → Exit {code}"
                      f"{' (gestartet, läuft als eigene Unit weiter)' if res.get('async') else ''}.")
