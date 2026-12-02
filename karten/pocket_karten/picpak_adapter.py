"""Zustell-Adapter PicPak (Spec 023, FR-022, FR-038): Bild über den Broker auf den E-Ink-Rahmen.

Übernimmt die Regeln von ``pocket-frame-push`` (Spec 020, ``server/framepush.py``): Rahmentag mit Wechsel 05:30,
höchstens ein Upload je 60 s und Rahmen, nur bei geändertem SHA-256, Fehlerwege und Hinweise, beim Start werden
Wartezeiten außer ``Retry-After`` verworfen. Neu: 5 s Sammelzeit nach einer Änderung, Aktualisierungsprofil
(``live`` = jede Änderung, ``zeitplan`` = Zeiten mit Rotation, Takt, sofort beim Abhaken) und Präsenz über
``next_poll_eta``. Spec 027: Im Zeitplan ohne „sofort beim Abhaken“ lädt der Adapter nur in Zeitfenstern ab
den Zeiten des Profils hoch (je Fenster höchstens ein Upload, Nachholen bis zur nächsten Zeit), und eine Karte
ohne eigene Tagesphase bekommt die Phase der Uploadzeit. Schalter ``POCKET_CONCIERGE_KARTEN_PICPAK``: ``schatten`` (Standard) rendert und vermerkt nur,
``upload`` lädt hoch, ``pull`` (Spec 039) lädt nie hoch: Der Rahmen holt sein Bild über ``pull`` selbst ab
(PikPakFeeder → ``GET /geraet/v1/picpak/bild``, Vertrag ``specs/039-karte-bei-abruf/contracts/picpak-pull.md``).
Identität beim Broker: ``dienst:pocket-karten``.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import re
import subprocess
import tempfile
import threading
from pathlib import Path

from . import frische
from .core import PICPAK_PROFILE, PULL_SUFFIX, Verteiler

log = logging.getLogger("pkk.picpak")

DEBOUNCE = 5.0
MIN_INTERVAL = 60.0
SECRET_TIMEOUT = 180
DATE_KEY = re.compile(r"^(heute|abend)-(\d{4}-\d{2}-\d{2})$")   # abend: Altbestand (Spec 041)
PURPOSE = "Karten auf den Bilderrahmen laden (Kartenverteiler, Spec 023)"
IDENTITY = "dienst:pocket-karten"
PROFILE = "picpak-400x300"   # Spec 042: Profil des Rahmens im Tile-Raster
PULL_MEMORY = 30.0        # Spec 039: höchstens ein Rendern je Rahmen und 30 s, sonst dieselbe Antwort


def framepush():
    import framepush as fp  # noqa: PLC0415  server/framepush.py (gleiche Fehlerwege)
    return fp


def frame_png(body: dict, stamp: str = "") -> bytes:
    """Spec 042 (FR-008): Bild des Rahmens nur aus dem Tile-Raster, Farbvariante aus ``PDC_PICPAK_THEME``."""
    import tileraster  # noqa: PLC0415  (server/, Pillow erst in to_png)
    return tileraster.to_png(tileraster.render(body, PROFILE, stamp=stamp), tileraster.variant_for(PROFILE))


def parse_eta(value, now: float) -> float | None:
    """``next_poll_eta`` des Rahmendienstes: Sekunden ab jetzt, Zeitstempel oder ISO-Zeit."""
    if isinstance(value, (int, float)):
        return float(value) if value > 1e9 else now + float(value)
    if isinstance(value, str):
        try:
            return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


class FrameAdapter:
    def __init__(self, v: Verteiler):
        self.v = v
        self.fp = framepush()
        self.lock = threading.Lock()
        self.dirty: dict[str, float] = {}
        self.cache: dict[tuple[int, str], tuple[str, bytes | None]] = {}   # (seq, picpak@Uploadzeit)
        self.pulled: dict[str, tuple[float, int, str, bytes, str]] = {}   # Spec 039: Gerät → letzte Antwort
        v.listeners.append(self.on_version)
        now = v.clock()
        for dev in self.devices():
            fs = self.state(dev["id"])
            if fs["not_before"] > now and fs.get("wait") != "retry_after":
                fs["not_before"] = 0      # Neustart: Wartezeit verwerfen (Spec 020, FR-012)
            elif fs["not_before"] > now:
                fs["not_before"] = min(fs["not_before"], now + self.fp.RETRY_AFTER_MAX)
            self.save(dev["id"], fs)

    # ---------- Zustand ----------
    def devices(self):
        return self.v.store.q("SELECT * FROM geraete WHERE weg='push-broker' AND zustand='aktiv'")

    def state(self, dev: str) -> dict:
        row = self.v.store.one("SELECT zustand FROM upload_zustand WHERE geraet=?", (dev,))
        base = {**self.fp.new_frame_state(), "shown": 0, "rotation_index": 0, "next_slot": 0, "next_takt": 0,
                "slot_keys": [], "slot_due": 0, "shown_seq": 0, "slot_open": 0, "slot_at": 0}
        if row:
            try:
                base.update(json.loads(row["zustand"]))
            except ValueError:
                pass
        return base

    def save(self, dev: str, fs: dict) -> None:
        self.v.store.x("INSERT OR REPLACE INTO upload_zustand (geraet, zustand) VALUES (?,?)",
                       (dev, json.dumps(fs, sort_keys=True)))

    def on_version(self, seq: int) -> None:
        now = self.v.clock()
        for r in self.v.store.q("SELECT z.geraet FROM zustellungen z JOIN geraete g ON g.id=z.geraet "
                                "WHERE z.seq=? AND g.weg='push-broker'", (seq,)):
            with self.lock:
                self.dirty[r["geraet"]] = now

    # ---------- Auswahl ----------
    def candidates(self, dev: str, now: float) -> list:
        day = self.v.frame_day(now).isoformat()
        rows = self.v.store.q("SELECT k.id, k.typ, k.schluessel, f.seq, f.body FROM karten k "
                              "JOIN fassungen f ON f.seq=k.aktuell JOIN zustellungen z ON z.seq=f.seq AND z.geraet=? "
                              "WHERE z.ergebnis='zugestellt' ORDER BY f.seq DESC", (dev,))
        out = []
        for r in rows:
            m = DATE_KEY.match(r["schluessel"] or "")
            if m and m.group(2) != day:
                continue
            out.append(r)
        return out

    def next_time(self, times: list[str], now: float) -> float:
        local = dt.datetime.fromtimestamp(now, self.v.tz)
        best = 0.0
        for days in range(0, 3):
            for t in times:
                h, m = (int(x) for x in t.split(":"))
                cand = dt.datetime.combine(local.date() + dt.timedelta(days=days), dt.time(h, m),
                                           tzinfo=self.v.tz).timestamp()
                if cand > now and (not best or cand < best):
                    best = cand
            if best:
                return best
        return now + 86400

    def slot_start(self, prof: dict, now: float) -> float:
        """Beginn des laufenden Zeitfensters (letzte Zeit des Profils ≤ now)."""
        times = self.fp.parse_times(",".join(prof.get("zeiten") or ["05:30"]), [])
        return self.fp.slot_bounds(now, self.v.tz, times)[0]

    def view(self, prof: dict, at: float) -> str:
        """Spec 030: Ansicht zur Uploadzeit ``at`` (erste Zeit morgen, letzte abend = Abschluss, sonst mittag)."""
        times = self.fp.parse_times(",".join(prof.get("zeiten") or ["05:30"]), [])
        start, _ = self.fp.slot_bounds(at, self.v.tz, times)
        return self.fp.slot_view(start, self.v.tz, times)

    def choose(self, dev, fs: dict, now: float, rotate: bool, view: str | None = None):
        """Karte, die der Rahmen jetzt zeigen soll (Zeile aus candidates) oder None. ``view`` (Spec 039, Abruf)
        ersetzt die Ansicht aus dem Zeitfenster."""
        prof = json.loads(dev["aktualisierung"] or "{}")
        # Spec 041: keine Abendkarte mehr; der Abschluss ist die Tageskarte in Phase abend (image/stamped)
        cands = [c for c in self.candidates(dev["id"], now) if c["typ"] != "abend"]
        if not cands:
            return None
        if prof.get("art") != "zeitplan" or not prof.get("rotation"):
            return cands[0]
        if not rotate:
            for c in cands:
                if c["id"] == fs["shown"]:
                    return c
        rot = prof["rotation"]
        for i in range(len(rot)):
            idx = (fs["rotation_index"] + i) % len(rot)
            hit = next((c for c in cands if c["typ"] == rot[idx]), None)
            if hit:
                fs["rotation_index"] = (idx + 1) % len(rot) if rotate else idx
                return hit
        return cands[0]

    # ---------- Abruf durch den Rahmen (Spec 039) ----------
    def pull_times(self, prof: dict) -> list[dt.time]:
        raw = prof.get("zeiten") if prof.get("art") == "zeitplan" and prof.get("zeiten") else PICPAK_PROFILE["zeiten"]
        return self.fp.parse_times(",".join(raw), []) or self.fp.parse_times(",".join(PICPAK_PROFILE["zeiten"]), [])

    def view_for_pull(self, prof: dict, now: float, eta: float | None) -> str:
        """FR-022: Ansicht beim Abruf. Abschluss (``abend``), wenn jetzt ≥ letzte Zeit des Profils (im Rahmentag)
        oder wenn die nächste Weckzeit nach dem nächsten Tageswechsel liegt und jetzt Phase „abend“ ist; sonst die
        Ansicht des Zeitfensters der Abrufzeit (erste Zeit morgen, sonst mittag)."""
        times = self.pull_times(prof)
        if len(times) > 1 and frische.after_start(times[-1].strftime("%H:%M"), now, self.v.tz):
            return "abend"
        if eta and eta >= self.fp.next_morning(now, self.v.tz, frische.DAY_START) \
                and self.v.cards._phase_now(dt.datetime.fromtimestamp(now, self.v.tz)) == "abend":  # noqa: SLF001
            return "abend"
        start, _ = self.fp.slot_bounds(now, self.v.tz, times)
        return self.fp.slot_view(start, self.v.tz, times)

    def pull(self, dev, now: float, eta: float | None = None, if_none_match: str = "") \
            -> tuple[int, str, bytes, str]:
        """FR-022/023: (Status, ETag, PNG, Ansicht) für den Abruf des Rahmens. 200 mit Bild (Stempel „Stand HH:MM“),
        304, wenn ``if_none_match`` passt (ETag = SHA-256 ohne Stempel), 204 ohne Karte. Höchstens ein Rendern je
        Gerät und 30 s; dazwischen dieselbe Antwort. Ergebnis im Zustand ``<gerät>#abruf`` (``abgeholt``)."""
        with self.lock:
            memo = self.pulled.get(dev["id"])
        if memo and memo[2] and 0 <= now - memo[0] < PULL_MEMORY:   # „keine Karte“ nicht merken
            _, seq, etag, png, view = memo
        else:
            prof = json.loads(dev["aktualisierung"] or "{}")
            view = self.view_for_pull(prof, now, eta)
            card = self.choose(dev, self.state(dev["id"]), now, False, view)
            image = self.image(card, now, view) if card is not None else None
            if image is None:
                seq, etag, png = 0, "", b""
            else:
                seq, etag = card["seq"], image[0]
                png = self.stamped(card, now, view, now) or image[1]
                self.record(dev["id"], seq, etag, png, "abgeholt", now)
            with self.lock:
                self.pulled[dev["id"]] = (now, seq, etag, png, view)
        if not etag:
            status = 204
        elif if_none_match and etag in if_none_match:
            status = 304
        else:
            status = 200
        self.v.store.x("INSERT OR REPLACE INTO upload_zustand (geraet, zustand) VALUES (?,?)",
                       (dev["id"] + PULL_SUFFIX, json.dumps({"ts": now, "status": status, "ansicht": view,
                                                             "etag": etag[:12], "seq": seq,
                                                             "ergebnis": "abgeholt"}, sort_keys=True)))
        log.info("PicPak %s: Abruf %s, Ansicht %s, ETag %s", dev["id"], status, view, etag[:12] or "–")
        return status, etag, png, view

    # ---------- Durchlauf ----------
    def step(self, now: float | None = None) -> None:
        if self.v.cfg.picpak_mode == "pull":    # Spec 039: der Rahmen holt selbst ab, kein Upload, kein Takt
            return
        now = self.v.clock() if now is None else now
        for dev in self.devices():
            try:
                self._step(dev, now)
            except Exception:  # noqa: BLE001  ein Rahmen darf die anderen nicht aufhalten
                log.exception("PicPak %s: Durchlauf gescheitert", dev["id"])

    def _step(self, dev, now: float) -> None:
        fs = self.state(dev["id"])
        prof = json.loads(dev["aktualisierung"] or "{}")
        with self.lock:
            dirty = self.dirty.get(dev["id"], 0)
        rotate = False
        strict = prof.get("art") == "zeitplan" and not prof.get("sofort_bei_abhaken", True)   # Spec 027
        if prof.get("art") == "zeitplan":
            if not fs["next_slot"]:
                fs["next_slot"] = self.next_time(prof.get("zeiten") or ["05:30"], now)
                rotate = not fs["shown"]
                if rotate:
                    fs["slot_open"], fs["slot_at"] = 1, now
            if now >= fs["next_slot"] and not fs["slot_due"]:
                fs["slot_keys"] = self.v.activate(dev["id"])           # fehlende Karten anfordern (FR-040)
                fs["slot_due"] = now
            if fs["slot_due"]:
                if self.v.pending_request(fs["slot_keys"]):
                    self.save(dev["id"], fs)
                    return
                rotate, fs["slot_due"], fs["slot_keys"] = True, 0, []
                fs["slot_open"], fs["slot_at"] = 1, self.slot_start(prof, now)
                fs["next_slot"] = self.next_time(prof.get("zeiten") or ["05:30"], now)
            takt = int(prof.get("takt_min") or 0) * 60
            if takt and now >= max(fs["next_takt"], dev["naechstes_wecken"] or 0):
                if fs["next_takt"]:
                    rotate = True
                    fs["slot_open"], fs["slot_at"] = 1, now
                fs["next_takt"] = now + takt
        card = self.choose(dev, fs, now, rotate)
        if card is None:
            self.save(dev["id"], fs)
            return
        if strict and not fs["slot_open"]:     # zwischen den Uploadzeiten kein Upload (Spec 027)
            self.save(dev["id"], fs)
            return
        image = self.image(card, fs["slot_at"] if strict else 0, self.view(prof, fs["slot_at"]) if strict else None)
        if image is None:
            self.save(dev["id"], fs)
            return
        digest, png = image
        fs["shown"], fs["shown_seq"] = card["id"], card["seq"]
        if digest == fs["hash"]:
            fs["slot_open"] = 0
            self.save(dev["id"], fs)
            return
        due = max(fs["not_before"], fs["last_success"] + MIN_INTERVAL if fs["last_success"] else 0, dirty + DEBOUNCE)
        if now < due:
            self.save(dev["id"], fs)
            return
        png = self.stamped(card, fs["slot_at"] if strict else 0, self.view(prof, fs["slot_at"]) if strict else None,
                           now) or png    # Spec 036: mit „Stand HH:MM“, Hash ohne
        self.deliver(dev, fs, card, digest, png, now, fs["next_slot"] if strict else 0)
        if fs["hash"] == digest:
            fs["slot_open"] = 0
        self.save(dev["id"], fs)

    def image(self, card, at: float = 0, view: str | None = None) -> tuple[str, bytes] | None:
        """PNG der Karte; mit ``at`` (Uploadzeit) bekommt eine Karte ohne eigene Tagesphase die Phase der Ansicht
        ``view`` bzw. der Uhrzeit, im Abschluss (``view == "abend"``, Spec 041) jede Tageskarte die Phase abend."""
        tag = (card["seq"], f"picpak@{int(at)}:{view or ''}")
        cached = self.cache.get(tag)
        if cached:
            return (cached[0], cached[1]) if cached[1] else None
        try:
            import cards as cardlib  # noqa: PLC0415
            body = json.loads(card["body"])
            if at:
                body = cardlib.phase_at(body, dt.datetime.fromtimestamp(at, self.v.tz), view, force=view == "abend")
            png = frame_png(body)
        except Exception as e:  # noqa: BLE001  kaputte Karte: nicht jede Sekunde neu versuchen
            log.warning("Karte %s (#%s) nicht darstellbar: %s", card["schluessel"], card["seq"], type(e).__name__)
            self.cache[tag] = ("", None)
            return None
        digest = hashlib.sha256(png).hexdigest()
        if len(self.cache) > 64:
            self.cache.clear()
        self.cache[tag] = (digest, png)
        return digest, png

    def stamped(self, card, at: float, view: str | None, now: float) -> bytes | None:
        """Spec 036: PNG für den Upload mit „Stand HH:MM“ (Ortszeit) rechts in der Fußzeile, ohne Cache."""
        try:
            import cards as cardlib  # noqa: PLC0415
            body = json.loads(card["body"])
            if at:
                body = cardlib.phase_at(body, dt.datetime.fromtimestamp(at, self.v.tz), view, force=view == "abend")
            return frame_png(body, self.fp.stamp_text(now, self.v.tz))
        except Exception:  # noqa: BLE001
            return None

    def record(self, dev: str, seq: int, digest: str, png: bytes, result: str, now: float) -> None:
        # Spec 040: kein PNG in der Datenbank, nur das zuletzt gelieferte je Gerät im Speicher (Vorschau /karten/)
        self.v.last_image[dev] = (digest, png)
        self.v.store.x("UPDATE zustellungen SET bild=?, grund=?, ts=? WHERE seq=? AND geraet=?",
                       (digest, result[:60], now, seq, dev))
        self.v.store.x("UPDATE geraete SET letzte_zustellung=? WHERE id=?", (now, dev))

    def deliver(self, dev, fs: dict, card, digest: str, png: bytes, now: float, slot_end: float = 0) -> None:
        name = dev["zugang"]
        label = f"{card['schluessel']} (#{card['seq']}), sha256 {digest[:12]}"
        if self.v.cfg.picpak_mode != "upload":
            fs.update(hash=digest, card=f"{card['schluessel']}#{card['seq']}", last_success=now,
                      last_result="schatten", failures=0)
            self.record(dev["id"], card["seq"], digest, png, "schatten", now)
            log.info("PicPak %s (Schatten): %s", name, label)
            return
        with tempfile.TemporaryDirectory(prefix="pkk-picpak-") as td:
            img, out = Path(td) / "karte.png", Path(td) / "antwort"
            img.write_bytes(png)
            cmd = [*self.v.cfg.secret_cmd, "http", name, "PUT", self.v.cfg.frame_path, "--data-file", str(img),
                   "--header", "Content-Type: image/png", "-v", "-o", str(out)]
            try:
                p = self.v.run(cmd, capture_output=True, timeout=SECRET_TIMEOUT, check=False)
                rc, err = p.returncode, p.stderr.decode("utf-8", "replace")
            except (OSError, subprocess.TimeoutExpired) as e:
                rc, err = 69, f"pocket-secret: unavailable: {type(e).__name__}\n"
            try:
                answer = json.loads(out.read_bytes() or b"{}") if out.exists() else {}
            except ValueError:
                answer = {}
        done = self.v.clock()
        res = self.fp.classify(rc, err, fs["failures"], done)
        fs["last_attempt"], fs["last_result"] = done, res.detail
        if res.kind == "ok":
            fs.update(hash=digest, card=f"{card['schluessel']}#{card['seq']}", last_success=done, failures=0,
                      notified=None, requested=False, not_before=0, wait="")
            self.record(dev["id"], card["seq"], digest, png, f"hochgeladen {res.detail}", done)
            eta = parse_eta(answer.get("next_poll_eta"), done) if isinstance(answer, dict) else None
            self.v.touch(dev["id"], wake=eta)
            log.info("PicPak %s: %s, Karte %s", name, res.detail, label)
            return
        fs["failures"] += 1
        fs["not_before"] = done + res.wait
        if slot_end and res.kind != "retry_after":    # Spec 027: nachholen höchstens bis zur nächsten Uploadzeit
            fs["not_before"] = min(fs["not_before"], slot_end)
        fs["wait"] = f"noperm:{res.code}" if res.kind == "noperm" else res.kind
        log.info("PicPak %s: %s, Karte %s, nächster Versuch in %d s", name, res.detail, label, int(res.wait))
        if res.kind == "sealed":
            self.notify(fs, "sealed", f"Kartenverteiler: Der Upload auf den Bilderrahmen „{name}“ wartet, weil der "
                                      "Rechte-Broker versiegelt bzw. nicht bereit ist. Nach dem Entsperren lädt der "
                                      "Kartenverteiler das neueste Bild von selbst hoch.")
        elif res.kind == "noperm":
            extra = ""
            if res.code == "no_grant" and not fs["requested"]:
                extra = self.request(name, fs)
            self.notify(fs, f"noperm:{res.code}",
                        f"Kartenverteiler: Für den Bilderrahmen „{name}“ fehlt die Freigabe ({res.code or '?'}) für "
                        f"{IDENTITY}. {extra or ''} Bitte den Nutzer, sie auf /broker/ freizugeben.")

    def request(self, name: str, fs: dict) -> str:
        cmd = [*self.v.cfg.secret_cmd, "request", name, "--zweck", PURPOSE, "--dauer", "unbefristet"]
        try:
            p = self.v.run(cmd, capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        if p.returncode != 0:
            return ""
        fs["requested"] = True
        return "Eine Anfrage ist gestellt."

    def notify(self, fs: dict, kind: str, text: str) -> None:
        if fs["notified"] == kind:
            return
        if self.v._inbox("concierge", text):   # noqa: SLF001
            fs["notified"] = kind
