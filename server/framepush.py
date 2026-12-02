#!/usr/bin/env python3
"""pocket-frame-push: Tageskarte automatisch auf den Bilderrahmen laden (Spec 020).

Läuft als eigene Unit ``pocket-frame-push.service``; der Rechte-Broker erkennt den Dienst an seiner cgroup als
``dienst:pocket-frame-push`` (Spec 005) und setzt beim Upload das Token ein. Der Dienst sieht nie ein Token.

    framepush.py run       Dauerläufer: zu festen Zeiten die neueste Tageskarte hochladen (Spec 027)
    framepush.py once      ein Durchlauf (von Hand prüfen)
    framepush.py status    Zeilen für pocket-status

Auswahlregel: Rahmentag T = Datum von „jetzt minus 05:30“ in der Zeitzone der Instanz. Es gilt die neueste Karte
(höchste ``seq``) mit Schlüssel ``heute-T``; gibt es keine, bleibt das Bild auf dem Rahmen. Abendkarten gehen
nicht auf den Rahmen (Vorgabe des Nutzers 2026-12-01, Nachtrag Spec 020: nur die Tageskarte, keine Rotation).

Feste Zeiten (Spec 027, Takt Spec 030): Hochgeladen wird nur in Zeitfenstern, die an den Uploadzeiten beginnen
(``POCKET_CONCIERGE_FRAME_PUSH_TIMES``, Standard ``05:30,06:00-18:00/60,19:00``: Start, stündlich, Abschluss) und an
der nächsten enden; je Fenster höchstens ein
erfolgreicher Upload. Gibt es zur Uploadzeit noch keine Tageskarte oder scheitert der Upload, holt der Dienst ihn
im selben Fenster nach (Backoff wie bisher, höchstens bis zur nächsten Uploadzeit); dazwischen kein Upload.
Ansicht je Uploadzeit (Spec 030): die erste Zeit des Tages ist „morgen“ (Start), die letzte „abend“ (Abschluss),
alle dazwischen „mittag“. Hat die Tageskarte keine eigene Tagesphase, bekommt sie die Phase der Ansicht
(``cards.phase_at``); im Abschluss immer Phase „abend“, dann zeigt sie Erledigtes und Verschobenes (Spec 041, keine
Abendkarte mehr). Über Nacht (nach dem Abschluss bis zum Start)
kein weiterer Upload.
Nur bei geändertem SHA-256 des PNG, je Rahmen höchstens ein Upload in 60 s. Hochgeladen wird das Bild mit
„Stand HH:MM“ (Ortszeit des Uploads) rechts in der Fußzeile (Spec 036); der Hash für die Änderungsprüfung kommt
vom Bild ohne diesen Stempel, damit die Uhrzeit allein keinen Upload auslöst.

Wartezeiten: Beim Start verwirft der Dienst jeden gespeicherten Backoff (fehlende Freigabe, versiegelter Tresor,
Netz- und Zielfehler) und versucht sofort; nur ein ``Retry-After`` des Rahmendienstes (HTTP 429) gilt weiter.
Wartet er auf eine Freigabe (``no_grant``) oder einen entsperrten Tresor, fragt er jede Minute billig beim Broker
nach (``pocket-secret list`` bzw. ``status``) und lädt sofort hoch, sobald es geht.

Konfiguration (``/etc/pocket-concierge/pocket-concierge.env``, Vertrag: specs/020-bilderrahmen-upload/contracts):
``POCKET_CONCIERGE_FRAME_PUSH`` (Liste ``zugang[:profil]``, leer = aus), ``…_PROFILE``, ``…_PATH``, ``…_MORNING``,
``…_TIMES`` (Uploadzeiten ``HH:MM`` oder Reihen ``HH:MM-HH:MM/Minuten``, Standard ``05:30,06:00-18:00/60,19:00``),
``POCKET_CONCIERGE_TZ``. Im Journal stehen Zugang, Kartenschlüssel, Hash-Anfang und Ergebnis, nie Token oder Kartentext.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SERVICE = "pocket-frame-push"
IDENTITY = f"dienst:{SERVICE}"
PROFILES = {"picpak": "picpak-400x300", "picpak-400x300": "picpak-400x300"}
DEFAULT_PROFILE = "picpak-400x300"
DEFAULT_PATH = "/api/push/v1/frames/{frame_id}/image?dither=none"
DEFAULT_TZ = "Europe/Berlin"
DEFAULT_MORNING = "05:30"
DEFAULT_TIMES = "05:30,06:00-18:00/60,19:00"   # Spec 030: Start, stündlich, Abschluss (Annahme, konfigurierbar)
TIME_RE = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
RANGE_RE = re.compile(r"(\d{1,2}:\d{2})-(\d{1,2}:\d{2})/(\d{1,4})")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")          # wie SECRET_NAME im Broker
MIN_INTERVAL = 60          # Sekunden zwischen zwei erfolgreichen Uploads je Rahmen
POLL = 5                   # Sekunden zwischen zwei Blicken in die Datenbank
RETRY_AFTER_DEFAULT, RETRY_AFTER_MAX = 60, 3600
BACKOFF_SERVER, BACKOFF_SERVER_MAX = 60, 1800
BACKOFF_CLIENT, BACKOFF_CLIENT_MAX = 300, 3600
WAIT_SEALED, WAIT_NOPERM, WAIT_RATE, WAIT_USAGE = 300, 1800, 60, 3600
SECRET_TIMEOUT = 180
PROBE_INTERVAL, PROBE_TIMEOUT = 60, 30    # billige Nachfrage beim Broker, solange auf Freigabe/Tresor gewartet wird
PROBE_LIST, PROBE_STATUS = {"noperm:no_grant"}, {"sealed", "noperm:locked"}
PURPOSE = "Karten automatisch auf den Bilderrahmen laden (pocket-frame-push, Spec 020)"


@dataclass
class Config:
    frames: list[tuple[str, str]]
    path: str = DEFAULT_PATH
    tz: ZoneInfo = field(default_factory=lambda: ZoneInfo(DEFAULT_TZ))
    morning: dt.time = dt.time(5, 30)
    times: list[dt.time] = field(default_factory=lambda: [dt.time(5, 30), dt.time(12, 0), dt.time(17, 0)])
    db: Path = Path("pdc.db")
    state: Path = Path("frame-push.json")
    secret_cmd: list[str] = field(default_factory=lambda: ["pocket-secret"])
    inbox_cmd: list[str] = field(default_factory=lambda: ["pocket-inbox"])
    problems: list[str] = field(default_factory=list)


def load_config(env=None) -> Config:
    env = os.environ if env is None else env
    problems = []
    default_profile = PROFILES.get((env.get("POCKET_CONCIERGE_FRAME_PUSH_PROFILE") or DEFAULT_PROFILE).strip())
    if not default_profile:
        problems.append("POCKET_CONCIERGE_FRAME_PUSH_PROFILE unbekannt, nehme picpak-400x300")
        default_profile = DEFAULT_PROFILE
    frames, seen = [], set()
    for entry in re.split(r"[\s,]+", env.get("POCKET_CONCIERGE_FRAME_PUSH") or ""):
        if not entry:
            continue
        name, _, prof = entry.partition(":")
        profile = PROFILES.get(prof) if prof else default_profile
        if not NAME_RE.fullmatch(name):
            problems.append(f"Zugang „{entry[:40]}“ ungültig (klein, Ziffern, Bindestrich), übersprungen")
        elif not profile:
            problems.append(f"Profil „{prof[:40]}“ für {name} unbekannt (nur picpak-400x300), übersprungen")
        elif name not in seen:
            seen.add(name)
            frames.append((name, profile))
    tz_name = (env.get("POCKET_CONCIERGE_TZ") or DEFAULT_TZ).strip()
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        problems.append(f"Zeitzone „{tz_name[:40]}“ unbekannt, nehme {DEFAULT_TZ}")
        tz = ZoneInfo(DEFAULT_TZ)
    morning_raw = (env.get("POCKET_CONCIERGE_FRAME_PUSH_MORNING") or DEFAULT_MORNING).strip()
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", morning_raw)
    if not m:
        problems.append(f"POCKET_CONCIERGE_FRAME_PUSH_MORNING „{morning_raw[:20]}“ ist keine Uhrzeit, nehme 05:30")
        m = re.fullmatch(r"(\d+):(\d+)", DEFAULT_MORNING)
    times = parse_times(env.get("POCKET_CONCIERGE_FRAME_PUSH_TIMES") or DEFAULT_TIMES, problems)
    if not times:
        problems.append(f"POCKET_CONCIERGE_FRAME_PUSH_TIMES ohne gültige Zeit, nehme {DEFAULT_TIMES}")
        times = parse_times(DEFAULT_TIMES, [])
    path = (env.get("POCKET_CONCIERGE_FRAME_PUSH_PATH") or DEFAULT_PATH).strip()
    if not path.startswith("/") or any(c.isspace() for c in path):
        problems.append("POCKET_CONCIERGE_FRAME_PUSH_PATH muss mit / beginnen, nehme den Standard")
        path = DEFAULT_PATH
    home = Path(env.get("HOME") or Path.home())
    data = Path(os.path.expanduser(env.get("PDC_DATA") or str(home / ".local/share/pocket-concierge/server")))
    state = Path(os.path.expanduser(env.get("PDC_FRAME_PUSH_STATE")
                                    or str(home / ".local/state/pocket-concierge/frame-push.json")))
    return Config(frames=frames, path=path, tz=tz, morning=dt.time(int(m.group(1)), int(m.group(2))), times=times,
                  db=data / "pdc.db", state=state,
                  secret_cmd=shlex.split(env.get("PDC_FRAME_PUSH_SECRET_CMD") or "pocket-secret"),
                  inbox_cmd=shlex.split(env.get("PDC_FRAME_PUSH_INBOX_CMD") or "pocket-inbox"),
                  problems=problems)


# ---------- Zeit ----------

def parse_times(raw: str, problems: list[str]) -> list[dt.time]:
    """Uploadzeiten: ``HH:MM`` oder Reihe ``HH:MM-HH:MM/Minuten`` (beide Enden eingeschlossen), Komma getrennt."""
    out = set()

    def clock(s):
        m = TIME_RE.fullmatch(s)
        return dt.time(int(m.group(1)), int(m.group(2))) if m else None

    for t in re.split(r"[\s,]+", raw.strip()):
        if not t:
            continue
        r = RANGE_RE.fullmatch(t)
        if r and clock(r.group(1)) and clock(r.group(2)) and 5 <= int(r.group(3)) <= 1440:
            a, b, step = clock(r.group(1)), clock(r.group(2)), int(r.group(3))
            m, end = a.hour * 60 + a.minute, b.hour * 60 + b.minute
            while m <= end:
                out.add(dt.time(m // 60, m % 60))
                m += step
        elif clock(t):
            out.add(clock(t))
        else:
            problems.append(f"POCKET_CONCIERGE_FRAME_PUSH_TIMES: „{t[:20]}“ ist keine Uhrzeit, übersprungen")
    return sorted(out)


def slot_view(start: float, tz: ZoneInfo, times: list[dt.time]) -> str:
    """Spec 030: Ansicht eines Zeitfensters: erste Uploadzeit „morgen“, letzte „abend“ (Abschluss), sonst „mittag“."""
    t = dt.datetime.fromtimestamp(start, tz).time().replace(second=0, microsecond=0)
    if len(times) > 1 and t == times[-1]:
        return "abend"
    return "morgen" if t == times[0] else "mittag"


def frame_day(now: float, tz: ZoneInfo, morning: dt.time) -> dt.date:
    """Rahmentag: Datum von „jetzt minus Wechselzeit“ (Ortszeit). Vor 05:30 gilt noch der Vortag."""
    local = dt.datetime.fromtimestamp(now, tz).replace(tzinfo=None)
    return (local - dt.timedelta(hours=morning.hour, minutes=morning.minute)).date()


def next_morning(now: float, tz: ZoneInfo, morning: dt.time) -> float:
    """Nächster Wechsel des Rahmentags (Zeitstempel)."""
    local = dt.datetime.fromtimestamp(now, tz)
    for days in range(0, 3):
        cand = dt.datetime.combine(local.date() + dt.timedelta(days=days), morning, tzinfo=tz).timestamp()
        if cand > now:
            return cand
    return now + 86400


def slot_bounds(now: float, tz: ZoneInfo, times: list[dt.time]) -> tuple[float, float]:
    """Spec 027: Zeitfenster um ``now``: (Beginn = letzte Uploadzeit ≤ now, Ende = nächste Uploadzeit)."""
    local = dt.datetime.fromtimestamp(now, tz)
    cands = sorted(dt.datetime.combine(local.date() + dt.timedelta(days=d), t, tzinfo=tz).timestamp()
                   for d in (-1, 0, 1, 2) for t in times)
    start = max((c for c in cands if c <= now), default=now)
    end = min((c for c in cands if c > now), default=now + 86400)
    return start, end


# ---------- Karten ----------

@dataclass(frozen=True)
class Card:
    seq: int
    key: str
    body: str


def select_card(db: Path, day: dt.date) -> Card | None:
    """Neueste Karte heute-<T> (nur lesend). Seit Spec 041 auch zum Abschluss, keine Abendkarte mehr."""
    keys = [f"heute-{day.isoformat()}"]
    con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    try:
        for key in keys:
            row = con.execute("SELECT seq, json_extract(body, '$.key'), body FROM cards "
                              "WHERE json_extract(body, '$.key') = ? ORDER BY seq DESC LIMIT 1", (key,)).fetchone()
            if row:
                return Card(int(row[0]), str(row[1]), row[2])
    finally:
        con.close()
    return None


def stamp_text(now: float, tz: ZoneInfo) -> str:
    """Spec 036: „Stand HH:MM“ für die Fußzeile des hochgeladenen Bildes (Ortszeit)."""
    return "Stand " + dt.datetime.fromtimestamp(now, tz).strftime("%H:%M")


def render(card: Card, profile: str, at: dt.datetime | None = None, phase: str | None = None,
           stamp: str = "") -> bytes:
    """PNG der Karte; eine Karte ohne eigene Tagesphase bekommt ``phase`` (Ansicht) bzw. die Phase der Zeit ``at``,
    im Abschluss (``phase == "abend"``, Spec 041) auch eine Karte mit eigener Phase."""
    if profile != DEFAULT_PROFILE:
        raise ValueError(f"Profil {profile} unbekannt")
    import cards as cardlib  # noqa: PLC0415
    import tileraster  # Spec 042: Bild nur aus dem Tile-Raster; Pillow erst in to_png, status kommt ohne aus
    body = json.loads(card.body)
    if at or phase:
        body = cardlib.phase_at(body, at, phase, force=phase == "abend")
    return tileraster.to_png(tileraster.render(body, profile, stamp=stamp), tileraster.variant_for(profile))


# ---------- Ergebnis von pocket-secret ----------

@dataclass
class Outcome:
    kind: str            # ok, retry_after, server, client, sealed, rate_limited, noperm, usage
    detail: str
    wait: float = 0
    code: str = ""       # Fehlerart des Brokers (z. B. no_grant)
    http: int = 0


def parse_retry_after(value: str | None, now: float) -> float:
    if not value:
        return RETRY_AFTER_DEFAULT
    value = value.strip()
    if value.isdigit():
        secs = float(value)
    else:
        try:
            secs = email.utils.parsedate_to_datetime(value).timestamp() - now
        except (TypeError, ValueError, IndexError):
            secs = RETRY_AFTER_DEFAULT
    return min(max(secs, 1.0), RETRY_AFTER_MAX)


def classify(rc: int, stderr: str, failures: int, now: float) -> Outcome:
    """Exit-Code und stderr von ``pocket-secret http -v`` → Ergebnis und Wartezeit."""
    statuses = re.findall(r"^HTTP (\d{3})", stderr, re.M)
    http = int(statuses[-1]) if statuses else 0
    m = re.search(r"^pocket-secret: ([A-Za-z_?]+):", stderr, re.M)
    code = m.group(1) if m else ""
    ra = re.search(r"^< retry-after: (.+)$", stderr, re.M | re.I)
    if rc == 0:
        return Outcome("ok", f"ok HTTP {http or '?'}", http=http)
    if rc == 1 and http == 429:
        wait = parse_retry_after(ra.group(1) if ra else None, now)
        return Outcome("retry_after", f"HTTP 429, Retry-After {int(wait)} s", wait, http=http)
    if rc == 1 and 400 <= http < 500:
        return Outcome("client", f"HTTP {http}", min(BACKOFF_CLIENT * 2 ** failures, BACKOFF_CLIENT_MAX), http=http)
    if rc == 1 and http >= 500:
        return Outcome("server", f"HTTP {http}", min(BACKOFF_SERVER * 2 ** failures, BACKOFF_SERVER_MAX), http=http)
    if rc in (1, 69):
        what = code or ("Broker nicht erreichbar" if rc == 69 else "Netz")
        return Outcome("server", f"{what} (Exit-Code {rc})", min(BACKOFF_SERVER * 2 ** failures, BACKOFF_SERVER_MAX),
                       code=code)
    if rc == 75 and code == "rate_limited":
        return Outcome("rate_limited", "Rate-Limit des Brokers", WAIT_RATE, code=code)
    if rc == 75:
        return Outcome("sealed", f"Broker nicht bereit ({code or 'versiegelt'}, Exit-Code 75)", WAIT_SEALED, code=code)
    if rc == 77:
        return Outcome("noperm", f"nicht erlaubt ({code or '?'}, Exit-Code 77)", WAIT_NOPERM, code=code)
    return Outcome("usage", f"Aufruf abgelehnt (Exit-Code {rc}{', ' + code if code else ''})", WAIT_USAGE, code=code)


# ---------- Zustand ----------

def new_frame_state() -> dict:
    return {"hash": "", "card": "", "last_success": 0, "last_attempt": 0, "last_result": "", "not_before": 0,
            "failures": 0, "notified": None, "requested": False, "next": 0, "wait": "", "probe_at": 0, "slot": 0}


def load_state(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("frames"), dict):
            for name, fs in list(data["frames"].items()):
                data["frames"][name] = {**new_frame_state(), **fs} if isinstance(fs, dict) else new_frame_state()
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "frames": {}}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def granted(listing: str) -> set[str]:
    """Namen der aktiven Freigaben aus der Ausgabe von ``pocket-secret list`` (Abschnitt „Freigaben:“)."""
    names, inside = set(), False
    for line in listing.splitlines():
        if not line.startswith(" "):
            inside = line.strip() == "Freigaben:"
        elif inside and line.split() and line.split()[0] != "(keine)":
            names.add(line.split()[0])
    return names


# ---------- Dienst ----------

def _log(msg: str) -> None:
    print(msg, flush=True)


class Pusher:
    def __init__(self, cfg: Config, log=_log, clock=time.time):
        self.cfg, self.log, self.clock = cfg, log, clock
        self.state = load_state(cfg.state)
        self.saved = json.dumps(self.state, sort_keys=True)
        self.rendered: dict[str, tuple[tuple, str, bytes | None]] = {}   # Profil → ((seq, Fenster), hash, png)
        self.last_error = ""
        now = self.clock()
        for name, _ in cfg.frames:
            self._forget_backoff(name, self.state["frames"].setdefault(name, new_frame_state()), now)

    def _forget_backoff(self, name: str, fs: dict, now: float) -> None:
        """Beim Start: gespeicherten Backoff verwerfen, nur ein Retry-After des Rahmendienstes gilt weiter.

        Wer den Dienst neu startet, hat meist etwas behoben (Freigabe erteilt, Tresor entsperrt, Konfiguration
        geändert). Ein 429 dagegen ist die Ansage des Rahmendienstes; ihn ändert ein Neustart hier nicht. Er gilt
        bis zum gespeicherten Zeitpunkt, höchstens aber RETRY_AFTER_MAX ab jetzt (falls die Uhr gesprungen ist).
        """
        if fs["not_before"] <= now:
            return
        if fs["wait"] == "retry_after" or (not fs["wait"] and fs["last_result"].startswith("HTTP 429")):
            fs["not_before"] = min(fs["not_before"], now + RETRY_AFTER_MAX)
            return
        self.log(f"Start: Wartezeit für {name} verworfen ({fs['last_result'] or '?'}), versuche sofort")
        fs["not_before"], fs["probe_at"] = 0, 0

    # --- Durchlauf ---
    def step(self, now: float | None = None) -> float:
        """Ein Durchlauf; gibt zurück, wie lange bis zum nächsten gewartet werden soll.

        Spec 027: Je Rahmen höchstens ein erfolgreicher Upload je Zeitfenster (``fs["slot"]`` = Beginn des
        erledigten Fensters). Offen bleibt ein Fenster, bis hochgeladen ist oder das Bild schon stimmt."""
        now = self.clock() if now is None else now
        day = frame_day(now, self.cfg.tz, self.cfg.morning)
        start, end = slot_bounds(now, self.cfg.tz, self.cfg.times)
        view = slot_view(start, self.cfg.tz, self.cfg.times)
        try:
            card = select_card(self.cfg.db, day)
        except sqlite3.Error as e:
            self._error(f"Karten nicht lesbar ({type(e).__name__}: {str(e)[:80]}), neuer Versuch gleich")
            card = None
        else:
            self.last_error = ""
        wake = now + POLL
        for name, profile in self.cfg.frames:
            fs = self.state["frames"].setdefault(name, new_frame_state())
            if fs["slot"] >= start:              # Fenster erledigt: bis zur nächsten Uploadzeit nichts
                fs["next"] = end
                continue
            image = self._image(card, profile, start, view) if card else None
            if not image:                        # noch keine Tageskarte: im Fenster weiter nachsehen
                fs["next"] = fs["not_before"] if fs["not_before"] > now else end
                continue
            if image[1] == fs["hash"]:           # Bild stimmt schon
                fs["slot"], fs["next"] = start, end
                continue
            if fs["not_before"] > now and self._probe(name, fs, now):
                fs["not_before"] = 0
            due = max(fs["not_before"], fs["last_success"] + MIN_INTERVAL if fs["last_success"] else 0)
            if now < due:
                fs["next"] = due
                wake = min(wake, due)
                continue
            try:   # Spec 036: hochgeladen wird das Bild mit „Stand HH:MM“, verglichen wird ohne
                png = render(card, profile, dt.datetime.fromtimestamp(start, self.cfg.tz), view,
                             stamp_text(now, self.cfg.tz))
            except Exception:  # noqa: BLE001  ohne Stempel ist besser als gar nicht
                png = image[2]
            self._upload(name, fs, card, image[1], png, now, end)
            if fs["hash"] == image[1]:
                fs["slot"], fs["next"] = start, end
            else:
                fs["next"] = fs["not_before"]
        self._save()
        return max(0.5, min(wake, now + POLL) - now)

    def _image(self, card: Card, profile: str, slot: float, view: str | None = None):
        tag = (card.seq, slot, view)
        cached = self.rendered.get(profile)
        if cached and cached[0] == tag:
            return cached if cached[2] is not None else None
        try:
            png = render(card, profile, dt.datetime.fromtimestamp(slot, self.cfg.tz), view)
        except Exception as e:  # kaputte Karte: nicht jede 5 s neu versuchen
            self.log(f"Karte {card.key} (#{card.seq}) nicht darstellbar: {type(e).__name__}")
            self.rendered[profile] = (tag, "", None)
            return None
        entry = (tag, hashlib.sha256(png).hexdigest(), png)
        self.rendered[profile] = entry
        return entry

    # --- Nachfrage beim Broker, solange gewartet wird ---
    def _probe(self, name: str, fs: dict, now: float) -> bool:
        """Höchstens alle 60 s: Ist die Freigabe da bzw. der Tresor entsperrt? Nie Geheimnisse, nur Namen/Zustand."""
        if fs["wait"] not in PROBE_LIST | PROBE_STATUS or now < fs["probe_at"]:
            return False
        fs["probe_at"] = now + PROBE_INTERVAL
        what = "list" if fs["wait"] in PROBE_LIST else "status"
        try:
            p = subprocess.run([*self.cfg.secret_cmd, what], capture_output=True, timeout=PROBE_TIMEOUT, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return False
        if p.returncode != 0:
            return False
        if what == "list" and name not in granted(p.stdout.decode("utf-8", "replace")):
            return False
        self.log(f"{name}: {'Freigabe erteilt' if what == 'list' else 'Broker bereit'}, Upload sofort")
        return True

    def _error(self, msg: str) -> None:
        if msg != self.last_error:
            self.log(msg)
            self.last_error = msg

    # --- Upload ---
    def _upload(self, name: str, fs: dict, card: Card, digest: str, png: bytes, now: float,
                slot_end: float = 0) -> None:
        with tempfile.TemporaryDirectory(prefix="frame-push-") as td:
            img, out = Path(td) / "karte.png", Path(td) / "antwort"
            img.write_bytes(png)
            cmd = [*self.cfg.secret_cmd, "http", name, "PUT", self.cfg.path, "--data-file", str(img),
                   "--header", "Content-Type: image/png", "-v", "-o", str(out)]
            try:
                p = subprocess.run(cmd, capture_output=True, timeout=SECRET_TIMEOUT, check=False)
                rc, err = p.returncode, p.stderr.decode("utf-8", "replace")
            except (OSError, subprocess.TimeoutExpired) as e:
                rc, err = 69, f"pocket-secret: unavailable: {type(e).__name__}\n"
            try:
                answer = json.loads(out.read_bytes() or b"{}") if out.exists() else {}
            except ValueError:
                answer = {}
        done = self.clock()
        res = classify(rc, err, fs["failures"], done)
        fs["last_attempt"] = done
        fs["last_result"] = res.detail
        label = f"{card.key} (#{card.seq}), sha256 {digest[:12]}"
        if res.kind == "ok":
            fs.update(hash=digest, card=f"{card.key}#{card.seq}", last_success=done, failures=0, notified=None,
                      requested=False, not_before=0, wait="", probe_at=0)
            extra = ", ".join(f"{k} {str(answer[k])[:40]}" for k in ("etag", "applied_at", "next_poll_eta")
                              if isinstance(answer, dict) and k in answer)
            self.log(f"Upload {name}: {res.detail}, Karte {label}{', ' + extra if extra else ''}")
            return
        fs["failures"] += 1
        fs["not_before"] = done + res.wait
        if slot_end and res.kind != "retry_after":   # Spec 027: nachholen höchstens bis zur nächsten Uploadzeit
            fs["not_before"] = min(fs["not_before"], slot_end)
        fs["wait"] = f"noperm:{res.code}" if res.kind == "noperm" else res.kind
        fs["probe_at"] = done + PROBE_INTERVAL
        self.log(f"Upload {name}: {res.detail}, Karte {label}, nächster Versuch in {int(res.wait)} s")
        if res.kind == "sealed":
            self._notify(name, fs, "sealed",
                         f"Bilderrahmen: Der Upload für den Zugang „{name}“ wartet, weil der Rechte-Broker versiegelt "
                         f"bzw. nicht bereit ist ({res.code or 'sealed'}). Nach dem Entsperren auf /broker/ lädt pocket-frame-push "
                         "das neueste Bild von selbst hoch (Nachfrage jede Minute).")
        elif res.kind == "noperm":
            request = ""
            if res.code == "no_grant" and not fs["requested"]:
                request = self._request(name, fs)
            if res.code == "no_grant":
                text = (f"Bilderrahmen: Der Dienst pocket-frame-push (Identität {IDENTITY}) hat keine Freigabe für "
                        f"den Zugang „{name}“. {request or 'Eine Anfrage ist gestellt bzw. wird gestellt.'} "
                        "Bitte den Nutzer, sie auf /broker/ freizugeben (Dauer z. B. bis Widerruf); danach lädt der "
                        "Dienst innerhalb einer Minute von selbst hoch.")
            else:
                text = (f"Bilderrahmen: Der Upload für den Zugang „{name}“ ist nicht erlaubt ({res.code or '?'}): "
                        "Sperre, Ziel-Bindung oder Name auf /broker/ prüfen. pocket-frame-push versucht es alle "
                        "30 Minuten erneut, sofort nach einem Neustart des Dienstes.")
            self._notify(name, fs, f"noperm:{res.code}", text)

    def _request(self, name: str, fs: dict) -> str:
        cmd = [*self.cfg.secret_cmd, "request", name, "--zweck", PURPOSE, "--dauer", "unbefristet"]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        if p.returncode != 0:
            self.log(f"Anfrage für {name} gescheitert (Exit-Code {p.returncode})")
            return ""
        fs["requested"] = True
        m = re.search(r"#(\d+)", p.stdout.decode("utf-8", "replace"))
        self.log(f"Anfrage für {name} gestellt{' (#' + m.group(1) + ')' if m else ''}, Identität {IDENTITY}")
        return f"Anfrage #{m.group(1)} ist gestellt." if m else "Eine Anfrage ist gestellt."

    def _notify(self, name: str, fs: dict, kind: str, text: str) -> None:
        if fs["notified"] == kind:
            return
        cmd = [*self.cfg.inbox_cmd, "--to", "concierge", "--from", "concierge", "--kind", "inbox", text]
        try:
            ok = subprocess.run(cmd, capture_output=True, timeout=30, check=False).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        if ok:
            fs["notified"] = kind
            self.log(f"Hinweis an den Concierge: {name} ({kind})")
        else:
            self.log(f"Hinweis an den Concierge gescheitert, neuer Versuch beim nächsten Fehler: {name} ({kind})")

    def _save(self) -> None:
        text = json.dumps(self.state, sort_keys=True)
        if text != self.saved:
            try:
                save_state(self.cfg.state, self.state)
                self.saved = text
            except OSError as e:
                self._error(f"Zustand nicht schreibbar: {e.strerror}")


# ---------- Status ----------

def status_lines(cfg: Config, now: float | None = None) -> list[str]:
    now = time.time() if now is None else now
    if not cfg.frames and not cfg.state.exists():
        return []
    state = load_state(cfg.state)

    def when(ts) -> str:
        return dt.datetime.fromtimestamp(ts, cfg.tz).strftime("%d.%m. %H:%M") if ts else "noch keiner"

    lines = [f"  Hinweis: {p}" for p in cfg.problems]
    if not cfg.frames:
        return ["Bilderrahmen: aus (POCKET_CONCIERGE_FRAME_PUSH leer)"] + lines
    _, slot_end = slot_bounds(now, cfg.tz, cfg.times)
    for name, profile in cfg.frames:
        fs = state["frames"].get(name) or new_frame_state()
        nxt = fs["next"] if fs["next"] and fs["next"] > now else (fs["not_before"] if fs["not_before"] > now
                                                                   else slot_end)
        result = fs["last_result"] or "–"
        if fs["last_attempt"]:
            result += f" ({when(fs['last_attempt'])})"
        card = f", {fs['card'].split('#')[0]}" if fs["card"] else ""
        lines.append(f"  {name} ({profile}): letzter Upload {when(fs['last_success'])}{card}; "
                     f"Ergebnis {result}; nächster geplant {when(nxt)}")
    return lines


# ---------- Einstieg ----------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Karten automatisch auf den Bilderrahmen laden (Spec 020)")
    ap.add_argument("command", choices=["run", "once", "status"])
    args = ap.parse_args(argv)
    cfg = load_config()
    if args.command == "status":
        for line in status_lines(cfg):
            print(line)
        return 0
    for p in cfg.problems:
        _log(f"Konfiguration: {p}")
    if not cfg.frames:
        _log("Bilderrahmen-Upload aus: POCKET_CONCIERGE_FRAME_PUSH ist leer.")
        return 0
    pusher = Pusher(cfg)
    names = ", ".join(f"{n} ({p})" for n, p in cfg.frames)
    _log(f"pocket-frame-push: Rahmen {names}, Identität {IDENTITY}, Wechsel {cfg.morning.strftime('%H:%M')}, "
         f"Uploadzeiten {', '.join(t.strftime('%H:%M') for t in cfg.times)} {cfg.tz.key}")
    if args.command == "once":
        pusher.step()
        return 0
    while True:
        try:
            wait = pusher.step()
        except Exception as e:  # nie abstürzen, nächster Durchlauf in einer Minute
            _log(f"Fehler im Durchlauf: {type(e).__name__}: {str(e)[:120]}")
            wait = 60
        time.sleep(wait)


if __name__ == "__main__":
    sys.exit(main())
