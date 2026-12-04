"""Kern des Kartenverteilers (Spec 023): Einliefern, Auswahl, Geräte, Zustellung, Abgleich, Präsenz.

Alle öffentlichen Methoden sind threadsicher (Store-Lock) und werfen bei schlechten Eingaben ``KartenError``
mit HTTP-Status und Code, nie andere Ausnahmen nach außen. Karteninhalte und Schlüssel stehen nie im Journal
oder im Protokoll.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import http.client
import json
import logging
import re
import secrets
import socket
import sqlite3
import subprocess
import threading
import time
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import aufbewahrung, frische, livesperre, secrets_scan, typen
from .config import Config, server_modules
from .store import Store

log = logging.getLogger("pkk")

RANK = {"offen": 0, "vertraulich": 1}
# Vorgabe des Nutzers (2026-12-01, Nachtrag Spec 023): der Bilderrahmen zeigt nur die Tageskarte, keine Rotation
PICPAK_TYPES = ("heute",)   # Spec 041: nur die Tageskarte; Abschluss = heute in Phase abend (Profil „abschluss“)
# Spec 027/030 (Vorgabe des Nutzers 2026-12-01): Start 05:30, stündlich 06:00–18:00, Abschluss 19:00, nachts nichts
PICPAK_PROFILE = {"art": "zeitplan", "zeiten": ["05:30"] + [f"{h:02d}:00" for h in range(6, 20)],
                  "rotation": ["heute"], "takt_min": 0, "sofort_bei_abhaken": False, "abschluss": "heute"}
# Art → (Profil, interaktiv, Zustellweg, Aktualisierungsprofil)
ARTS = {
    "web": ("playdate-400x240", 1, "push-sse", {"art": "live"}),
    "playdate": ("playdate-400x240", 1, "pull", {"art": "live"}),
    # Rabbit R1 (Spec 028 B): Creation als Webseite, Push per SSE wie Web, eigenes Profil hochkant
    "r1": ("r1-240x282", 1, "push-sse", {"art": "live"}),
    # Even Realities G1 (Spec 050): Begleit-App auf dem Telefon holt Hüllen tiles-1 und schickt das Bild an die Brille
    "g1": ("g1-576x136", 1, "push-sse", {"art": "live"}),
    # Weitere App (Spec 054): holt nur Datenpakete (/geraet/v1/paket/…), keine Karten; nicht interaktiv, also nie
    # Fenster (Overlays), und alle Schalter der Matrix beim Anlegen aus (NO_CARD_ARTS)
    "app": ("playdate-400x240", 0, "pull", {"art": "live"}),
    "picpak": ("picpak-400x300", 0, "push-broker",
               PICPAK_PROFILE),
}
NO_CARD_ARTS = ("app",)   # Spec 054: Arten ohne Kartentypen ab Werk (der Eigentümer kann sie einschalten)
DEFAULT_TYPES = ("heute", "erinnerung", "quota", "antwort", "frage", "test", "eingang")   # Spec 041: ohne abend
# Spec 025: Typen, die bei interaktiven Geräten von Anfang an AN sind (Ausnahme von „neue Typen zunächst aus“):
# Quittungen der Eingangs-Queue gehen nur an das Herkunftsgerät und sind dessen einzige Rückmeldung.
INTERACTIVE_ON = ("eingang",)
TYPE_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
ID_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
TIME_RE = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
CONCIERGE = "rolle:concierge"
LEGACY_WINDOW = 2 * 86400          # Bestandsübernahme: nur Karten der letzten 48 h (Aufbewahrung: aufbewahrung.py)
AUDIT_RETENTION = 90 * 86400
REQUEST_PAUSE = 30 * 60            # nur noch für Regeln ohne {T} (Altfälle), Spec 039
REFILL_PAUSE = 3600                # Spec 039: „Termine nachfüllen“ höchstens stündlich
PULL_SUFFIX = "#abruf"             # Spec 039: Zustand des Bild-Abrufs je Rahmen in upload_zustand
DERIVED_PAUSE = 60                 # Spec 039: höchstens eine abgeleitete Fassung je Karte und Minute
CLOSING_RULE = "abschluss"         # Spec 041: Regel in PKK_AUFFRISCHEN für den Abschluss der Tageskarte
CLOSING_MARK = "#abschluss"        # Spec 041: Vermerk in anforderungen (<heute-T>#abschluss)
MAX_PAIRINGS = 5
PAIRING_TTL = 600
MAX_BODY = 64 * 1024
# Spec 042 (contracts/tile-raster.md § 3): Formatweiche; ohne Kopf bleibt alles wie bisher („alt“)
TILES = "tiles-1"
RASTER_CACHE = 512                 # gerenderte Hüllen je (seq, profil), nur im Speicher


def wire_format(value) -> str:
    """Kopf ``X-PDC-Format`` bzw. ``?format=`` → ``tiles-1`` oder ``alt`` (alles Unbekannte = alt)."""
    return TILES if str(value or "").strip().lower() == TILES else "alt"


@dataclass
class CheckResult:
    """Ergebnis von ``Verteiler.check`` (Spec 039): angeforderte bzw. fehlende Schlüssel, neue abgeleitete Fassung."""
    asked: list[str]
    derived: int | None


class KartenError(Exception):
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(message or code)
        self.status, self.code, self.message = status, code, message or code


def sha(text: str | bytes) -> str:
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def new_id() -> str:
    return "g" + base64.b32encode(secrets.token_bytes(10)).decode().lower()[:10]


def new_key(device: str) -> str:
    return f"pkd_{device}_{secrets.token_urlsafe(32)}"


def stricter(a: str, b: str | None) -> str:
    if b not in RANK:
        return a
    return a if RANK[a] >= RANK[b] else b


def derive_type(card: dict) -> str:
    key = str(card.get("key") or "")
    layout = card.get("layout")
    if layout in ("day", "day-summary") or key.startswith(("heute-", "abend-")):   # Spec 041: keine Abendkarte
        return "heute"
    if key.startswith("remind-"):
        return "erinnerung"
    if key.startswith("quota"):
        return "quota"
    if key.startswith("eingang-"):
        return "eingang"
    return "antwort"


def mark_item(body: dict, item: str, done: bool) -> dict | None:
    """Neue Darstellung mit vorgemerktem Eintrag (``done``, ``pending``); None, wenn nichts zu ändern ist."""
    new = json.loads(json.dumps(body))
    hit = False
    for e in new.get("elements", []) or []:
        if isinstance(e, dict) and e.get("t") == "checklist":
            for it in e.get("items", []) or []:
                if isinstance(it, dict) and it.get("id") == item:
                    hit = hit or bool(it.get("done")) != done or not it.get("pending")
                    it["done"], it["pending"] = done, True
    day = new.get("day")
    if isinstance(day, dict):
        for it in day.get("todos", []) or []:
            if isinstance(it, dict) and it.get("id") == item:
                hit = hit or bool(it.get("done")) != done or not it.get("pending")
                it["done"], it["pending"] = done, True
    return new if hit else None


class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float):
        super().__init__("localhost", timeout=timeout)
        self.unix_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.unix_path)


class Verteiler:
    def __init__(self, cfg: Config, clock=time.time, run=subprocess.run, forward=None):
        self.cfg, self.clock, self.run = cfg, clock, run
        self.cards = server_modules(cfg)
        self.store = Store(cfg.data / "karten.db")
        self.forward = forward or self._forward_http
        self.changed = threading.Condition()
        self.versions: dict[str, int] = {}
        self.streams: dict[str, int] = {}
        self.removals: dict[str, list[dict]] = {}
        self.listeners: list = []          # Rückrufe bei neuen Fassungen (PicPak-Adapter)
        self.last_image: dict[str, tuple[str, bytes]] = {}   # Spec 040: zuletzt geliefertes Bild je Gerät, nur RAM
        self.raster_cache: OrderedDict[tuple[int, str], dict] = OrderedDict()   # Spec 042: LRU der Hüllen
        self.raster_lock = threading.Lock()
        try:
            self.tz = ZoneInfo(cfg.tz)
        except (ZoneInfoNotFoundError, ValueError):
            self.tz = ZoneInfo("Europe/Berlin")
        self._setup()

    # ================= Einrichtung und Bestand =================

    def _setup(self) -> None:
        now = self.clock()
        for t in DEFAULT_TYPES:
            self.store.x("INSERT OR IGNORE INTO typen (name, quelle, erstmals) VALUES (?,?,?)", (t, "karten", now))
        self.store.x("INSERT OR IGNORE INTO quellen (id, vorgabe, erstmals) VALUES (?,?,?)", (CONCIERGE, "offen", now))
        if not self.store.meta("bestand_uebernommen"):
            self.migrate()
        if not self.store.meta("typ_eingang_an"):
            self._interactive_defaults()
        if not self.store.meta("picpak_nur_heute"):
            self._picpak_only_today()
        if not self.store.meta("picpak_stuendlich"):
            self._picpak_fixed_times()
        typen.migrate_matrix(self)          # Spec 040: Matrix nur Tageskarten, Overlays nach Art des Geräts
        typen.migrate_only_today(self)      # Spec 041: abend stillgelegt, Abschluss = heute in Phase abend
        aufbewahrung.drop_images(self)      # Spec 040: keine PNGs mehr in der Datenbank
        self.floor_seq()
        self._withdraw_all()                # Spec 045: was nach der Einstellung nicht mehr zusteht, vom Gerät nehmen

    def _picpak_only_today(self) -> None:
        """Nachtrag Spec 023, einmalig: vorhandene PicPak-Geräte auf PICPAK_TYPES setzen (Vorgabe des Nutzers:
        nur die Tageskarte, keine anderen Karten, keine Rotation). Spätere Änderungen auf /karten/ bleiben."""
        n = 0
        with self.store.tx():
            for dev in self.store.q("SELECT id, aktualisierung FROM geraete WHERE art='picpak'"):
                for r in self.store.q("SELECT typ FROM matrix WHERE geraet=? AND an=1", (dev["id"],)):
                    if r["typ"] not in PICPAK_TYPES:
                        self.store.x("UPDATE matrix SET an=0 WHERE typ=? AND geraet=?", (r["typ"], dev["id"]))
                        n += 1
                for t in PICPAK_TYPES:
                    self.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES (?,?,1)", (t, dev["id"]))
                try:
                    prof = json.loads(dev["aktualisierung"] or "{}")
                except ValueError:
                    prof = {}
                if isinstance(prof, dict) and isinstance(prof.get("rotation"), list):
                    keep = PICPAK_PROFILE["rotation"]
                    rot = [t for t in prof["rotation"] if t in keep] or list(keep)
                    if rot != prof["rotation"]:
                        prof["rotation"] = rot
                        self.store.x("UPDATE geraete SET aktualisierung=? WHERE id=?", (json.dumps(prof), dev["id"]))
                        n += 1
            self.store.set_meta("picpak_nur_heute", str(self.clock()))
        if n:
            self.store.audit("karten", "matrix-vorgabe", typen=list(PICPAK_TYPES), art="picpak", eintraege=n)

    def _picpak_fixed_times(self) -> None:
        """Spec 027/030, einmalig: vorhandene PicPak-Geräte auf das Standardprofil (Start, stündlich, Abschluss) und
        die Typen PICPAK_TYPES setzen (Vorgabe des Nutzers). Spätere Änderungen auf /karten/ bleiben."""
        n = 0
        with self.store.tx():
            for dev in self.store.q("SELECT id FROM geraete WHERE art='picpak'"):
                self.store.x("UPDATE geraete SET aktualisierung=? WHERE id=?",
                             (json.dumps(PICPAK_PROFILE), dev["id"]))
                for t in PICPAK_TYPES:
                    self.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES (?,?,1)", (t, dev["id"]))
                n += 1
            self.store.set_meta("picpak_stuendlich", str(self.clock()))
        if n:
            self.store.audit("karten", "aktualisierung-vorgabe", art="picpak", geraete=n,
                             zeiten=PICPAK_PROFILE["zeiten"])

    def _interactive_defaults(self) -> None:
        """Spec 025, einmalig: Typen aus INTERACTIVE_ON bei vorhandenen interaktiven Geräten AN, sofern dort
        noch nichts eingestellt ist (eine bewusste Einstellung des Nutzers bleibt)."""
        n = 0
        with self.store.tx():
            for dev in self.store.q("SELECT id FROM geraete WHERE interaktiv=1"):
                for t in INTERACTIVE_ON:
                    if not self.store.one("SELECT 1 FROM matrix WHERE typ=? AND geraet=?", (t, dev["id"])):
                        self.store.x("INSERT INTO matrix (typ, geraet, an) VALUES (?,?,1)", (t, dev["id"]))
                        n += 1
            self.store.set_meta("typ_eingang_an", str(self.clock()))
        if n:
            self.store.audit("karten", "matrix-vorgabe", typen=list(INTERACTIVE_ON), eintraege=n)

    def migrate(self) -> None:
        """Bestandsübernahme (FR-013): gemeinsames Token, Web-UI, Bilderrahmen, vorhandene Karten."""
        now = self.clock()
        on_types = [t for t in DEFAULT_TYPES if t != "test"]
        made = []
        with self.store.tx():
            if self.cfg.legacy_token:
                made.append(self._insert_device("Playdate (Bestand)", "playdate", sha(self.cfg.legacy_token),
                                                "vertraulich", bestand=1))
            made.append(self._insert_device("Web (Bestand)", "web", "", "vertraulich", bestand=1))
            for zugang in self.cfg.frame_push:
                made.append(self._insert_device(f"PicPak {zugang}", "picpak", "", "offen", bestand=1, zugang=zugang,
                                                aktualisierung=dict(PICPAK_PROFILE)))
            for dev in made:
                picpak = self.store.one("SELECT art FROM geraete WHERE id=?", (dev,))["art"] == "picpak"
                for t in (PICPAK_TYPES if picpak else on_types):
                    self.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES (?,?,1)", (t, dev))
            imported = self._import_legacy_cards(made)
            self.store.set_meta("bestand_uebernommen", str(now))
        self.store.audit("karten", "bestand-uebernommen", geraete=len(made), karten=imported,
                         gemeinsames_token=bool(self.cfg.legacy_token))

    def _import_legacy_cards(self, devices: list[str]) -> int:
        rows = self._legacy_rows("SELECT seq, job, body, ts FROM cards WHERE ts > ? ORDER BY seq",
                                 (self.clock() - LEGACY_WINDOW,))
        n = 0
        for r in rows:
            try:
                card = json.loads(r[2])
            except (TypeError, ValueError):
                continue
            if not isinstance(card, dict):
                continue
            typ = derive_type(card)
            kid = self._karte_for(card.get("key"), CONCIERGE, typ, card.get("topic", ""), r[1] or "")
            card.setdefault("key", self.store.one("SELECT schluessel FROM karten WHERE id=?", (kid,))["schluessel"])
            nummer = (self.store.one("SELECT MAX(nummer) m FROM fassungen WHERE karte=?", (kid,))["m"] or 0) + 1
            self.store.x("INSERT OR IGNORE INTO fassungen (seq, karte, nummer, body, vertraulichkeit, abgeleitet, ts) "
                         "VALUES (?,?,?,?,?,0,?)", (r[0], kid, nummer, json.dumps(card, ensure_ascii=False),
                                                    "offen", r[3]))
            self.store.x("UPDATE karten SET aktuell=? WHERE id=?", (r[0], kid))
            for dev in devices:
                self.store.x("INSERT OR IGNORE INTO zustellungen (seq, geraet, ergebnis, grund, ts) VALUES (?,?,?,?,?)",
                             (r[0], dev, "zugestellt", "bestand", r[3]))
            n += 1
        return n

    def _legacy_rows(self, sql: str, args=()) -> list:
        db = self.cfg.legacy_db
        if not db or not db.exists():
            return []
        livesperre.guard(db, "Bestands-Datenbank von pocket-server")
        try:
            con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
            try:
                return con.execute(sql, args).fetchall()
            finally:
                con.close()
        except sqlite3.Error:
            return []

    def floor_seq(self) -> None:
        """Cursor-Untergrenze: eigene Nummern liegen nie unter denen von pocket-server (Wechsel ohne Lücke)."""
        rows = self._legacy_rows("SELECT MAX(seq) FROM cards")
        legacy = rows[0][0] if rows and rows[0][0] else 0
        with self.store.tx():
            cur = self.store.one("SELECT seq FROM sqlite_sequence WHERE name='fassungen'")
            if cur is None:
                if legacy:
                    self.store.x("INSERT INTO sqlite_sequence (name, seq) VALUES ('fassungen', ?)", (legacy,))
            elif cur["seq"] < legacy:
                self.store.x("UPDATE sqlite_sequence SET seq=? WHERE name='fassungen'", (legacy,))

    # ================= Geräte =================

    def _insert_device(self, name: str, art: str, key_hash: str, freigabe: str, bestand: int = 0, zugang: str = "",
                       gaeste: int = 0, aktualisierung: dict | None = None) -> str:
        profil, interaktiv, weg, upd = ARTS[art]
        dev = new_id()
        self.store.x("INSERT INTO geraete (id, name, art, profil, interaktiv, weg, freigabe, zustand, schluessel_hash, "
                     "zugang, bestand, gaeste, aktualisierung, angelegt) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (dev, name[:40], art, profil, interaktiv, weg, freigabe, "aktiv", key_hash, zugang, bestand,
                      gaeste, json.dumps(aktualisierung or upd), self.clock()))
        return dev

    def device(self, dev: str):
        return self.store.one("SELECT * FROM geraete WHERE id=?", (dev,))

    def device_by_key(self, key: str | None):
        if not key or len(key) > 200:
            return None
        row = self.store.one("SELECT * FROM geraete WHERE schluessel_hash=?", (sha(key),))
        if row and hmac.compare_digest(row["schluessel_hash"], sha(key)):
            return row
        return None

    def web_device(self, cookie: str | None, role: str):
        """Browser: Gerätecookie, sonst (nur im Modus karten genutzt) Bestand bzw. Gäste."""
        if cookie:
            return self.device_by_key(cookie)
        if role == "eigentuemer":
            return self.store.one("SELECT * FROM geraete WHERE art='web' AND bestand=1 AND gaeste=0 "
                                  "AND schluessel_hash='' ORDER BY angelegt LIMIT 1")
        return self.store.one("SELECT * FROM geraete WHERE art='web' AND gaeste=1 ORDER BY angelegt LIMIT 1")

    def create_device(self, actor: str, name: str, art: str, vorlage: str = "", zugang: str = "",
                      freigabe: str = "", gaeste: bool = False) -> tuple[str, str]:
        if art not in ARTS:
            raise KartenError(400, "art", "Art unbekannt (web, playdate, r1, g1, app, picpak)")
        name = (name or "").strip()[:40] or art
        key = ""
        if art == "picpak":
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", zugang or ""):
                raise KartenError(400, "zugang", "Broker-Zugang fehlt oder ist ungültig")
        freigabe = freigabe if freigabe in RANK else ("offen" if art == "picpak" else "vertraulich")
        with self.store.tx():
            dev = self._insert_device(name, art, "", freigabe, zugang=zugang if art == "picpak" else "",
                                      gaeste=int(bool(gaeste) and art == "web"))
            if art != "picpak":
                key = new_key(dev)
                self.store.x("UPDATE geraete SET schluessel_hash=? WHERE id=?", (sha(key), dev))
            # Spec 040/041: heute an, eine Vorlage überträgt nur diesen Schalter; Overlays folgen der Art
            for t in typen.MATRIX_TYPES:
                self.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES (?,?,?)",
                             (t, dev, int(art not in NO_CARD_ARTS)))
            if vorlage and self.device(vorlage) and art not in NO_CARD_ARTS:
                for t in typen.MATRIX_TYPES:
                    self.store.x("UPDATE matrix SET an=? WHERE typ=? AND geraet=?",
                                 (int(self.is_on(t, vorlage)), t, dev))
        self.store.audit(actor, "geraet-angelegt", geraet=dev, art=art, name=name, freigabe=freigabe,
                         vorlage=vorlage or "", zugang=zugang or "")
        self._backfill(dev)
        return dev, key

    def update_device(self, actor: str, dev: str, **fields) -> dict:
        row = self.device(dev)
        if not row:
            raise KartenError(404, "geraet")
        changes = {}
        if "name" in fields and fields["name"]:
            changes["name"] = str(fields["name"]).strip()[:40]
        if "freigabe" in fields and fields["freigabe"] is not None:
            if fields["freigabe"] not in RANK:
                raise KartenError(400, "freigabe")
            changes["freigabe"] = fields["freigabe"]
        if "zustand" in fields and fields["zustand"] is not None:
            if fields["zustand"] not in ("aktiv", "gesperrt"):
                raise KartenError(400, "zustand")
            changes["zustand"] = fields["zustand"]
        if "aktualisierung" in fields and fields["aktualisierung"] is not None:
            changes["aktualisierung"] = json.dumps(self._check_update_profile(fields["aktualisierung"]))
        if not changes:
            return {"ok": True}
        with self.store.tx():
            for k, v in changes.items():
                self.store.x(f"UPDATE geraete SET {k}=? WHERE id=?", (v, dev))
        old = {k: row[k] for k in changes}
        event = {"zustand": "geraet-gesperrt" if changes.get("zustand") == "gesperrt" else "geraet-entsperrt"}
        self.store.audit(actor, event.get("zustand") if "zustand" in changes else "geraet-geaendert",
                         geraet=dev, alt=old, neu={k: (json.loads(v) if k == "aktualisierung" else v)
                                                    for k, v in changes.items()})
        if "freigabe" in changes or changes.get("zustand") == "gesperrt":
            self._withdraw(dev)
        if "freigabe" in changes or changes.get("zustand") == "aktiv":
            self._backfill(dev)
        self.bump(dev)
        return {"ok": True}

    @staticmethod
    def _check_update_profile(p) -> dict:
        if not isinstance(p, dict) or p.get("art") not in ("live", "zeitplan"):
            raise KartenError(400, "aktualisierung", "art muss live oder zeitplan sein")
        if p["art"] == "live":
            return {"art": "live"}
        times = [t for t in p.get("zeiten", []) if isinstance(t, str) and TIME_RE.fullmatch(t)][:48]
        rot = [t for t in p.get("rotation", []) if isinstance(t, str) and TYPE_RE.fullmatch(t)][:12]
        try:
            takt = max(0, min(int(p.get("takt_min", 0) or 0), 24 * 60))
        except (TypeError, ValueError):
            takt = 0
        out = {"art": "zeitplan", "zeiten": sorted(set(times)), "rotation": rot, "takt_min": takt,
               "sofort_bei_abhaken": bool(p.get("sofort_bei_abhaken", True))}
        closing = p.get("abschluss")     # Spec 030: Kartentyp für die letzte Zeit (Abschluss), sonst nie gezeigt
        if isinstance(closing, str) and TYPE_RE.fullmatch(closing):
            out["abschluss"] = closing
        return out

    def issue_pull_key(self, actor: str, dev: str) -> str:
        """Spec 039 (FR-021): Abruf-Schlüssel ``pkd_…`` für einen Bilderrahmen; nur einmal sichtbar, als Hash
        gespeichert, neu ausstellen ersetzt den alten sofort."""
        row = self.device(dev)
        if not row:
            raise KartenError(404, "geraet")
        if row["art"] != "picpak":
            raise KartenError(400, "art", "Abruf-Schlüssel nur für Bilderrahmen (picpak)")
        key = new_key(dev)
        self.store.x("UPDATE geraete SET schluessel_hash=? WHERE id=?", (sha(key), dev))
        self.store.audit(actor, "abruf-schluessel", geraet=dev, ersetzt=bool(row["schluessel_hash"]))
        return key

    def pull_state(self, dev: str) -> dict:
        """Spec 039 (FR-023): letzter Bild-Abruf des Rahmens (Zeit, Status, Ansicht, ETag-Anfang) oder {}."""
        row = self.store.one("SELECT zustand FROM upload_zustand WHERE geraet=?", (dev + PULL_SUFFIX,))
        try:
            return json.loads(row["zustand"]) if row else {}
        except ValueError:
            return {}

    def delete_device(self, actor: str, dev: str) -> None:
        if not self.device(dev):
            raise KartenError(404, "geraet")
        with self.store.tx():
            self.store.x("DELETE FROM matrix WHERE geraet=?", (dev,))
            self.store.x("DELETE FROM geraete WHERE id=?", (dev,))
            self.store.x("DELETE FROM upload_zustand WHERE geraet IN (?, ?)", (dev, dev + PULL_SUFFIX))
        self.store.audit(actor, "geraet-entfernt", geraet=dev)
        self.bump(dev)

    def set_matrix(self, actor: str, typ: str, dev: str, on: bool) -> None:
        if not TYPE_RE.fullmatch(typ or "") or not self.device(dev):
            raise KartenError(404, "matrix")
        if typ not in typen.MATRIX_TYPES:   # Spec 040/041: nur heute ist schaltbar
            raise KartenError(400, "typ_fest", "Nur heute ist schaltbar; Overlays folgen der Art des Geräts")
        old = self.store.one("SELECT an FROM matrix WHERE typ=? AND geraet=?", (typ, dev))
        with self.store.tx():
            self.store.x("INSERT OR IGNORE INTO typen (name, quelle, erstmals) VALUES (?,?,?)",
                         (typ, "karten:ui", self.clock()))
            self.store.x("INSERT OR REPLACE INTO matrix (typ, geraet, an) VALUES (?,?,?)", (typ, dev, int(bool(on))))
        self.store.audit(actor, "matrix", typ=typ, geraet=dev, alt=bool(old and old["an"]), neu=bool(on))
        if not on:
            self._withdraw(dev)
        else:
            self._backfill(dev)
        self.bump(dev)

    def set_source(self, actor: str, source: str, vorgabe: str) -> None:
        if vorgabe not in RANK or not re.fullmatch(r"[a-z]+:[A-Za-z0-9_.@:-]{1,80}", source or ""):
            raise KartenError(400, "quelle")
        old = self.source_default(source)
        self.store.x("INSERT INTO quellen (id, vorgabe, erstmals) VALUES (?,?,?) "
                     "ON CONFLICT(id) DO UPDATE SET vorgabe=excluded.vorgabe", (source, vorgabe, self.clock()))
        self.store.audit(actor, "quelle-vorgabe", quelle=source, alt=old, neu=vorgabe)

    def source_default(self, source: str) -> str:
        row = self.store.one("SELECT vorgabe FROM quellen WHERE id=?", (source,))
        return row["vorgabe"] if row else "vertraulich"

    def is_on(self, typ: str, dev: str) -> bool:
        if typen.is_retired(typ):   # Spec 041: Abendkarte geht an kein Gerät mehr
            return False
        if typen.is_overlay(typ):   # Spec 040: Overlays an interaktiven Geräten immer an, sonst immer aus
            if "*" not in self.cfg.device_overlays and typ not in self.cfg.device_overlays:
                return False        # Spec 045: vorerst nur Tageskarte und Quittung (PKK_GERAETE_FENSTER)
            row = self.store.one("SELECT interaktiv FROM geraete WHERE id=?", (dev,))
            return bool(row and row["interaktiv"])
        row = self.store.one("SELECT an FROM matrix WHERE typ=? AND geraet=?", (typ, dev))
        return bool(row and row["an"])

    # ================= Einliefern =================

    def ingest(self, source: str, body: bytes, job: str = "", typ: str = "", vertraulichkeit: str = "",
               thema: str = "", text: bool = False, ziel: str = "") -> dict:
        if len(body) > MAX_BODY:
            raise KartenError(413, "zu_gross")
        raw_text = body.decode("utf-8", "replace")
        if not raw_text.strip():
            raise KartenError(400, "leer")
        found = secrets_scan.find(raw_text)
        if found:
            self.store.audit(source, "geheimnis-abgelehnt", art=found, job=job or "")
            raise KartenError(422, "geheimnis", f"Karte abgelehnt: sieht aus wie ein Geheimnis ({found})")
        if job and not ID_RE.fullmatch(job):
            raise KartenError(400, "job")
        if typ and not TYPE_RE.fullmatch(typ):
            raise KartenError(400, "typ")
        if vertraulichkeit and vertraulichkeit not in RANK:
            raise KartenError(400, "vertraulichkeit")
        if ziel:
            if source not in self.cfg.target_sources:
                self.store.audit(source, "ziel-abgelehnt", job=job or "")
                raise KartenError(403, "ziel", "Diese Quelle darf keine Karte an ein einzelnes Gerät richten")
            if not ID_RE.fullmatch(ziel):
                raise KartenError(400, "ziel")
        items, repaired = self._parse(raw_text, text)
        self.store.x("INSERT OR IGNORE INTO quellen (id, vorgabe, erstmals) VALUES (?,?,?)",
                     (source, "vertraulich", self.clock()))
        base = self.source_default(source)
        out = []
        for card, meta in items:
            t = meta.get("typ") if TYPE_RE.fullmatch(str(meta.get("typ") or "")) else (typ or derive_type(card))
            if typen.is_retired(t):   # Spec 041: alte Abendkarte (--typ abend) = Abschluss der Tageskarte
                t = "heute"
                key = card.get("key")
                if isinstance(key, str) and key.startswith("abend-"):
                    card["key"] = "heute-" + key[len("abend-"):]
            asked = meta.get("vertraulichkeit") if meta.get("vertraulichkeit") in RANK else (vertraulichkeit or None)
            eff = stricter(base, asked)
            if asked and RANK[asked] < RANK[base]:
                self.store.audit(source, "lockerung-ignoriert", typ=t, angabe=asked, vorgabe=base)
            out.append(self._accept(source, card, t, eff, meta.get("thema") or thema or card.get("topic", ""), job,
                                    ziel))
        return {"ok": True, "quelle": source, "karten": out, "repariert": repaired}

    def _parse(self, text: str, plain: bool) -> tuple[list[tuple[dict, dict]], list[str]]:
        report = self.cards.Report()
        items: list[tuple[dict, dict]] = []
        data = None
        if not plain and text.strip()[:1] in ("{", "["):
            try:
                data = json.loads(text)
            except (ValueError, RecursionError):
                data = None
        if data is not None:
            if isinstance(data, dict) and isinstance(data.get("cards"), list):
                env = {k: data.get(k) for k in ("typ", "vertraulichkeit", "thema")}
                data = [dict({k: v for k, v in env.items() if v}, **c) if isinstance(c, dict) else c
                        for c in data["cards"]]
            for raw in data if isinstance(data, list) else [data]:
                meta = {}
                if isinstance(raw, dict):
                    meta = {k: raw.get(k) for k in ("typ", "vertraulichkeit", "thema")}
                    raw = {k: v for k, v in raw.items() if k not in meta}
                try:
                    card = self.cards.validate_card(raw, report)
                except Exception as e:  # noqa: BLE001  Prüfung darf nie abbrechen
                    report.add(f"Prüfung fehlgeschlagen: {type(e).__name__}")
                    card = None
                if card:
                    items.append((card, {k: v for k, v in meta.items() if isinstance(v, str)}))
            items = items[: self.cards.MAX_CARDS]
        if not items:
            cards, rep = self.cards.parse_payload(text)
            return [(c, {}) for c in cards], report.items + rep
        return items, report.items

    def _karte_for(self, key, source: str, typ: str, thema: str, job: str) -> int:
        if isinstance(key, str) and self.cards.KEY_RE.fullmatch(key):
            row = self.store.one("SELECT id FROM karten WHERE schluessel=?", (key,))
            if row:
                self.store.x("UPDATE karten SET quelle=?, typ=?, thema=?, job=?, vorgerollt='' WHERE id=?",
                             (source, typ, thema, job, row["id"]))
                return row["id"]
            return self.store.x("INSERT INTO karten (schluessel, quelle, typ, thema, job) VALUES (?,?,?,?,?)",
                                (key, source, typ, thema, job))
        kid = self.store.x("INSERT INTO karten (schluessel, quelle, typ, thema, job) VALUES (?,?,?,?,?)",
                           (None, source, typ, thema, job))
        self.store.x("UPDATE karten SET schluessel=? WHERE id=?", (f"kv-{kid}", kid))
        return kid

    def _accept(self, source: str, card: dict, typ: str, eff: str, thema: str, job: str, ziel: str = "") -> dict:
        now = self.clock()
        new_type = False
        unknown_target = False
        with self.store.tx():
            if not self.store.one("SELECT 1 FROM typen WHERE name=?", (typ,)):
                self.store.x("INSERT INTO typen (name, quelle, erstmals) VALUES (?,?,?)", (typ, source, now))
                new_type = True
            kid = self._karte_for(card.get("key"), source, typ, str(thema)[:24], job)
            if ziel:
                # Spec 025: Zielgerät gilt für alle weiteren Fassungen dieser Karte (auch ohne erneute Angabe);
                # unbekanntes Gerät: heutiger Weg, alle Geräte nach Matrix
                unknown_target = not self.device(ziel)
                self.store.x("UPDATE karten SET ziel=? WHERE id=?", ("" if unknown_target else ziel, kid))
            krow = self.store.one("SELECT * FROM karten WHERE id=?", (kid,))
            card["key"] = krow["schluessel"]
            body = json.dumps(card, ensure_ascii=False, sort_keys=True)
            cur = self.store.one("SELECT * FROM fassungen WHERE seq=?", (krow["aktuell"],)) if krow["aktuell"] else None
            if cur and not cur["abgeleitet"] and cur["body"] == body and cur["vertraulichkeit"] == eff:
                return {"id": kid, "seq": cur["seq"], "schluessel": krow["schluessel"], "typ": typ,
                        "vertraulichkeit": eff, "unveraendert": True, "zugestellt": [], "zurueckgehalten": {}}
            seq = self._new_version(kid, body, eff, derived=False)
            result = self._distribute(seq, kid, typ, eff)
        if new_type:
            self.store.audit(source, "typ-neu", typ=typ)
        if unknown_target:
            self.store.audit(source, "ziel-unbekannt", karte=kid)
        self._notify(result["zugestellt"] + list(result["entfernt"]), seq)
        return {"id": kid, "seq": seq, "schluessel": krow["schluessel"], "typ": typ, "vertraulichkeit": eff,
                "zugestellt": result["zugestellt"], "zurueckgehalten": result["zurueckgehalten"]}

    def _new_version(self, kid: int, body: str, eff: str, derived: bool) -> int:
        nummer = (self.store.one("SELECT MAX(nummer) m FROM fassungen WHERE karte=?", (kid,))["m"] or 0) + 1
        seq = self.store.x("INSERT INTO fassungen (karte, nummer, body, vertraulichkeit, abgeleitet, ts) "
                           "VALUES (?,?,?,?,?,?)", (kid, nummer, body, eff, int(derived), self.clock()))
        if derived:
            self.store.x("UPDATE karten SET aktuell=? WHERE id=?", (seq, kid))
        else:
            self.store.x("UPDATE karten SET aktuell=?, geliefert=? WHERE id=?", (seq, self.clock(), kid))
        return seq

    def allowed(self, dev, typ: str, eff: str) -> str:
        """Leer = zustellen, sonst Grund."""
        if dev["zustand"] != "aktiv":
            return "gesperrt"
        if not self.is_on(typ, dev["id"]):
            return "typ-aus"
        if RANK[eff] > RANK.get(dev["freigabe"], 0):
            return "vertraulichkeit"
        return ""

    def _distribute(self, seq: int, kid: int, typ: str, eff: str, only: set[str] | None = None) -> dict:
        now = self.clock()
        given, held, removed = [], {}, {}
        krow = self.store.one("SELECT schluessel, ziel FROM karten WHERE id=?", (kid,))
        key, target = krow["schluessel"], krow["ziel"] or ""
        for dev in self.store.q("SELECT * FROM geraete"):
            if only is not None and dev["id"] not in only:
                continue
            # Spec 025: Karte an genau ein Gerät; die Matrix gilt dort trotzdem (Sperre, Schalter, Freigabe)
            why = "anderes-geraet" if target and dev["id"] != target else self.allowed(dev, typ, eff)
            if not why and typ == "eingang" and not target and not dev["bestand"]:
                # Spec 051: Quittung ohne bekanntes Herkunftsgerät stammt vom Bestandsweg (gemeinsames Token,
                # Browser ohne Gerätecookie); nie an gekoppelte Geräte, die fremde Quittungen nur stören
                why = "anderes-geraet"
            if not why and self.store.one("SELECT 1 FROM geschlossen WHERE karte=? AND geraet=?", (kid, dev["id"])):
                why = "geschlossen"   # Spec 045: einmal weggeklickt oder beantwortet, kommt nie wieder
            if why == "vertraulichkeit" and target and dev["id"] == target:
                why = ""   # Nachtrag 01.12.: die eigene Quittung (Zielgerät, nur Dienste) geht immer an dieses Gerät
            if not why:
                self.store.x("INSERT OR REPLACE INTO zustellungen (seq, geraet, ergebnis, grund, ts) "
                             "VALUES (?,?,?,?,?)", (seq, dev["id"], "zugestellt", "", now))
                self.store.x("UPDATE geraete SET letzte_zustellung=? WHERE id=?", (now, dev["id"]))
                given.append(dev["id"])
                continue
            held[dev["id"]] = why
            self.store.x("INSERT OR REPLACE INTO zustellungen (seq, geraet, ergebnis, grund, ts) VALUES (?,?,?,?,?)",
                         (seq, dev["id"], "zurueckgehalten", why, now))
            prev = self.store.q("SELECT z.seq FROM zustellungen z JOIN fassungen f ON f.seq=z.seq "
                                "WHERE f.karte=? AND z.geraet=? AND z.ergebnis='zugestellt' AND z.seq<>?",
                                (kid, dev["id"], seq))
            if prev:
                self.store.x("UPDATE zustellungen SET ergebnis='entfernt', grund=? WHERE geraet=? AND seq IN "
                             f"({','.join('?' * len(prev))})", (why, dev["id"], *[p["seq"] for p in prev]))
                self.removals.setdefault(dev["id"], []).append({"key": key, "id": prev[-1]["seq"]})
                removed[dev["id"]] = why
        if only is None:
            # Nachtrag Spec 040 (02.12.): ältere Fassungen sofort weg, außer ein Bilderrahmen zeigt sie noch
            aufbewahrung.prune_card(self, kid)
        return {"zugestellt": given, "zurueckgehalten": held, "entfernt": removed}

    def _withdraw(self, dev_id: str) -> None:
        """Rechte-Minderung: aktuelle Karten, die nicht mehr zustehen, vom Gerät nehmen (FR-018)."""
        dev = self.device(dev_id)
        if not dev:
            return
        rows = self.store.q("SELECT f.seq, k.typ, f.vertraulichkeit, k.schluessel FROM zustellungen z "
                            "JOIN fassungen f ON f.seq=z.seq JOIN karten k ON k.id=f.karte "
                            "WHERE z.geraet=? AND z.ergebnis='zugestellt' AND k.aktuell=f.seq", (dev_id,))
        for r in rows:
            why = self.allowed(dev, r["typ"], r["vertraulichkeit"])
            if why:
                self.store.x("UPDATE zustellungen SET ergebnis='entfernt', grund=? WHERE seq=? AND geraet=?",
                             (why, r["seq"], dev_id))
                self.removals.setdefault(dev_id, []).append({"key": r["schluessel"], "id": r["seq"]})

    def _withdraw_all(self) -> None:
        for dev in self.store.q("SELECT id FROM geraete"):
            before = len(self.removals.get(dev["id"], []))
            self._withdraw(dev["id"])
            if len(self.removals.get(dev["id"], [])) > before:
                self.bump(dev["id"])

    def close(self, dev_id: str, kid: int) -> int:
        """Spec 045: Fenster auf diesem Gerät schließen. Alle Zustellungen der Karte dort gelten als entfernt
        (Bestand ohne sie), und keine spätere Fassung der Karte geht mehr an dieses Gerät. Rückgabe: entfernte."""
        self.store.x("INSERT OR IGNORE INTO geschlossen (karte, geraet, ts) VALUES (?,?,?)", (kid, dev_id, self.clock()))
        return self.store.db.execute(
            "UPDATE zustellungen SET ergebnis='entfernt', grund='geschlossen' WHERE geraet=? AND ergebnis='zugestellt' "
            "AND seq IN (SELECT seq FROM fassungen WHERE karte=?)", (dev_id, kid)).rowcount

    def _backfill(self, dev_id: str) -> None:
        """Neues oder erweitertes Gerät: die aktuelle Tageskarte nachliefern (Nachtrag 01.12.).

        Zugestellt wird sonst nur beim Einliefern; ein danach angelegtes Gerät sah bis zur nächsten Fassung nichts."""
        dev = self.device(dev_id)
        if not dev or dev["zustand"] != "aktiv":
            return
        for typ in typen.MATRIX_TYPES:
            row = self.store.one("SELECT k.id kid, k.aktuell seq, f.vertraulichkeit eff FROM karten k "
                                 "JOIN fassungen f ON f.seq=k.aktuell WHERE k.typ=? ORDER BY k.aktuell DESC LIMIT 1",
                                 (typ,))
            if not row or self.store.one("SELECT 1 FROM zustellungen WHERE seq=? AND geraet=? AND ergebnis='zugestellt'",
                                         (row["seq"], dev_id)):
                continue
            with self.store.tx():
                result = self._distribute(row["seq"], row["kid"], typ, row["eff"], only={dev_id})
            self._notify(result["zugestellt"], row["seq"])

    # ================= Benachrichtigen =================

    def bump(self, dev: str) -> None:
        with self.changed:
            self.versions[dev] = self.versions.get(dev, 0) + 1
            self.changed.notify_all()

    def _notify(self, devices, seq: int) -> None:
        for d in set(devices):
            self.bump(d)
        for cb in list(self.listeners):
            try:
                cb(seq)
            except Exception:  # noqa: BLE001
                log.exception("Rückruf nach neuer Fassung gescheitert")

    def pop_removals(self, dev: str) -> list[dict]:
        with self.changed:
            return self.removals.pop(dev, [])

    # ================= Zustellung an Geräte =================

    def card_out(self, row, dev, fmt: str = "alt", profil: str = "") -> dict:
        if fmt == TILES:
            return self.envelope(row, dev, profil or dev["profil"])
        card = json.loads(row["body"])
        card.update({"id": row["seq"], "ts": int(row["ts"])})
        if row["job"]:
            card["job"] = row["job"]
        if not dev["interaktiv"]:
            card.pop("choices", None)
        return card

    def envelope(self, row, dev, profil: str) -> dict:
        """Spec 042: Hülle ``{id, key, job?, ansicht, r}`` mit dem Raster der Fassung im Profil (Vertrag § 3).
        ``render`` ist rein und die Fassung unveränderlich: LRU je ``(seq, profil)``."""
        tag = (int(row["seq"]), profil)
        with self.raster_lock:
            hit = self.raster_cache.get(tag)
            if hit is not None:
                self.raster_cache.move_to_end(tag)
                return dict(hit)
        import tileraster  # noqa: PLC0415  (server/, nur Standardbibliothek)
        card = json.loads(row["body"])
        if not dev["interaktiv"]:
            card.pop("choices", None)
        out = {"id": row["seq"], "key": card.get("key") or row["schluessel"] or ""}
        if row["job"]:
            out["job"] = row["job"]
        out["ansicht"] = tileraster.ansicht(card)
        out["r"] = tileraster.to_wire(tileraster.render(card, profil))
        with self.raster_lock:
            self.raster_cache[tag] = out
            while len(self.raster_cache) > RASTER_CACHE:
                self.raster_cache.popitem(last=False)
        return dict(out)

    def device_profile(self, dev, wanted: str = "") -> str:
        """Profil aus ``geraete.profil``; nur die Web-Vorschau (Art web) darf per ``X-PDC-Profil`` abweichen."""
        if wanted and dev["art"] == "web":
            import tileraster  # noqa: PLC0415
            if wanted in tileraster.PROFILES:
                return wanted
        return dev["profil"]

    def note_format(self, dev, fmt: str) -> None:
        """Spec 042 (FR-005): zuletzt genutztes Format je Gerät für /karten/ (nur bei Änderung schreiben)."""
        if (dev["format"] if "format" in dev.keys() else "") != fmt:
            self.store.x("UPDATE geraete SET format=? WHERE id=?", (fmt, dev["id"]))

    def inbox(self, dev, since: int, limit: int = 10, fmt: str = "alt", profil: str = "") -> dict:
        limit = max(1, min(int(limit), 20))
        top = self.store.one("SELECT MAX(seq) m FROM zustellungen WHERE geraet=? AND ergebnis='zugestellt'",
                             (dev["id"],))["m"] or 0
        sql = ("SELECT f.seq, f.body, f.ts, k.job, k.schluessel FROM zustellungen z JOIN fassungen f ON f.seq=z.seq "
               "JOIN karten k ON k.id=f.karte WHERE z.geraet=? AND z.ergebnis='zugestellt' ")
        if since > top:   # Cursor aus der Zukunft (z. B. Wechsel vom Bestandsstrom): letzte Karten, gültiger Cursor
            rows = list(reversed(self.store.q(sql + "ORDER BY f.seq DESC LIMIT ?", (dev["id"], limit))))
            return {"cards": [self.card_out(r, dev, fmt, profil) for r in rows], "next": top,
                    "bestand": self.bestand(dev["id"])}
        rows = self.store.q(sql + "AND f.seq>? ORDER BY f.seq LIMIT ?", (dev["id"], since, limit))
        return {"cards": [self.card_out(r, dev, fmt, profil) for r in rows],
                "next": rows[-1]["seq"] if rows else since, "bestand": self.bestand(dev["id"])}

    def bestand(self, dev_id: str) -> list[int]:
        """Spec 044: Fassungen, die dieses Gerät gerade zeigen darf (aufsteigend). Alles andere verwirft der Client.

        Seit ADR 79 gibt es je Gerät und Karte nur eine Zustellung; zurückgehaltene, entfernte und gelöschte
        Fassungen fehlen hier, also auch alles, was ``aufbewahrung`` aufgeräumt hat."""
        return [r["seq"] for r in self.store.q(
            "SELECT z.seq FROM zustellungen z JOIN fassungen f ON f.seq=z.seq "
            "WHERE z.geraet=? AND z.ergebnis='zugestellt' ORDER BY z.seq", (dev_id,))]

    # ================= Präsenz und Aktivieren =================

    def touch(self, dev_id: str, wake: float | None = None) -> bool:
        """Lebenszeichen; True, wenn das Gerät damit neu aktiv wird (offline → online)."""
        dev = self.device(dev_id)
        if not dev:
            return False
        was = self.online(dev)
        now = self.clock()
        if not dev["zuletzt"] or now - dev["zuletzt"] > 5 or wake:
            self.store.x("UPDATE geraete SET zuletzt=?, naechstes_wecken=COALESCE(?, naechstes_wecken) WHERE id=?",
                         (now, wake, dev_id))
        return not was

    def stream_open(self, dev_id: str, delta: int) -> None:
        with self.changed:
            self.streams[dev_id] = max(0, self.streams.get(dev_id, 0) + delta)

    def online(self, dev) -> bool:
        now = self.clock()
        if self.streams.get(dev["id"]):
            return True
        if dev["weg"] == "push-broker":
            return bool(dev["naechstes_wecken"] and now < dev["naechstes_wecken"] + 600
                        and dev["zuletzt"] and now - dev["zuletzt"] < 86400)
        return bool(dev["zuletzt"] and now - dev["zuletzt"] < self.cfg.online_s)

    def frame_day(self, now: float | None = None) -> dt.date:
        local = dt.datetime.fromtimestamp(self.clock() if now is None else now, self.tz).replace(tzinfo=None)
        return (local - dt.timedelta(hours=5, minutes=30)).date()

    # ================= Prüfung beim Abruf (Spec 039) =================

    def activate(self, dev_id: str) -> list[str]:
        """Gerät wird aktiv (Spec 023, FR-040): seit Spec 039 nur noch ein Aufruf von ``check``; Rückgabe wie
        bisher die Schlüssel fehlender Karten (für ``pending_request``)."""
        return self.check(dev_id).asked

    def check(self, dev_id: str, now: float | None = None, eta: float | None = None) -> CheckResult:
        """Spec 039 (FR-001 bis FR-005): Ein Gerät meldet sich. Tageskarte deterministisch auffrischen (abgeleitete
        Fassung, sofort verteilt) und fehlenden Inhalt höchstens einmal je Anlass beim Concierge anfordern.
        Wartet nie auf den Concierge. ``eta`` (nächste Weckzeit) ist für den Bilderrahmen gedacht und ändert die
        Prüfung selbst nicht; die Präsenz setzt ``touch``."""
        dev = self.device(dev_id)
        if not dev or dev["zustand"] != "aktiv":
            return CheckResult([], None)
        now = self.clock() if now is None else now
        day = self.frame_day(now)
        try:
            # Nachtrag 02.12.: ohne Tageskarte des Concierge die letzte auf heute vorrollen (frische.roll_forward)
            rolled = frische.roll_forward(self, day, now, self.cfg.refresh_rules.get("heute", "heute-{T}")
                                          .replace("{T}", day.isoformat()))
            derived = self.refresh_today(day, now) or rolled
        except Exception:  # noqa: BLE001  Auffrischung darf den Abruf nie scheitern lassen
            log.exception("Auffrischen der Tageskarte gescheitert")
            derived = None
        return CheckResult(self._requests(dev, day, now), derived)

    def refresh_today(self, day: dt.date, now: float) -> int | None:
        """FR-003: abgeleitete Fassung der Tageskarte ``heute-T`` anlegen, wenn sich etwas ändert; Nummer oder None.
        Höchstens eine abgeleitete Fassung je Karte und Minute."""
        key = self.cfg.refresh_rules.get("heute", "heute-{T}").replace("{T}", day.isoformat())
        with self.store.tx():
            krow = self.store.one("SELECT * FROM karten WHERE schluessel=?", (key,))
            if not krow or not krow["aktuell"] or krow["quelle"] != CONCIERGE:
                return None     # nur die Tageskarte des Concierge auffrischen; eine fremde heute-T zählt nicht
            cur = self.store.one("SELECT * FROM fassungen WHERE seq=?", (krow["aktuell"],))
            if not cur:
                return None
            last = self.store.one("SELECT MAX(ts) t FROM fassungen WHERE karte=? AND abgeleitet=1", (krow["id"],))["t"]
            if last and now - last < DERIVED_PAUSE:
                return None
            body = json.loads(cur["body"])
            if not isinstance(body.get("day"), dict) or body["day"].get("date") != day.isoformat():
                return None
            # Nachtrag Spec 040: ältere Fassungen sind gelöscht, die Zeit der letzten Lieferung steht in der Karte
            content = krow["geliefert"] or self.store.one(
                "SELECT MAX(ts) t FROM fassungen WHERE karte=? AND abgeleitet=0", (krow["id"],))["t"]
            new = frische.refresh_day(body, self.cards, now, self.tz, day, content, self.cfg.event_minutes)
            if new is body:
                return None
            seq = self._new_version(krow["id"], json.dumps(new, ensure_ascii=False, sort_keys=True),
                                    cur["vertraulichkeit"], derived=True)
            result = self._distribute(seq, krow["id"], krow["typ"], cur["vertraulichkeit"])
        log.info("Tageskarte %s aufgefrischt (#%s)", key, seq)
        self._notify(result["zugestellt"] + list(result["entfernt"]), seq)
        return seq

    def _rule_start(self, dev, typ: str) -> str:
        """Startzeit der Regel für ``typ``: beim Bilderrahmen mit Abschluss im Profil für die Regel ``abschluss`` die
        letzte Zeit seines Profils (Spec 030, ADR 68; Spec 041), sonst aus ``PKK_AUFFRISCHEN``."""
        try:
            prof = json.loads(dev["aktualisierung"] or "{}")
        except ValueError:
            prof = {}
        if (isinstance(prof, dict) and prof.get("art") == "zeitplan" and prof.get("abschluss")
                and typ == CLOSING_RULE and prof.get("zeiten")):
            return sorted(prof["zeiten"])[-1]
        return self.cfg.refresh_start.get(typ, "")

    def _requests(self, dev, day: dt.date, now: float) -> list[str]:
        """FR-005: fehlende Karten anfordern (Tageskarte und Abschluss je 1 am Tag, Nachfüllen höchstens stündlich).
        Rückgabe: Schlüssel fehlender Karten bzw. ``heute-T#abschluss`` (angefordert jetzt oder früher)."""
        asked = []
        T = day.isoformat()
        closing_key = self._closing_request(dev, day, now, asked)
        for typ, pattern in self.cfg.refresh_rules.items():
            if typ == CLOSING_RULE or not self.is_on(typ, dev["id"]):
                continue
            start = self._rule_start(dev, typ)
            if start and not frische.after_start(start, now, self.tz):
                continue
            key = pattern.replace("{T}", T)
            if key == closing_key or (frische.valid_today(self, key) if typ == "heute" else   # Nachtrag 02.12.
                                      self.store.one("SELECT 1 FROM karten WHERE schluessel=?", (key,))):
                continue   # Spec 041: am Abend deckt der Auftrag „Abschluss“ eine fehlende Tageskarte mit ab
            asked.append(key)
            prev = self.store.one("SELECT ts FROM anforderungen WHERE schluessel=?", (key,))
            if prev and ("{T}" in pattern and self.frame_day(prev["ts"]) == day
                         or "{T}" not in pattern and now - prev["ts"] < REQUEST_PAUSE):
                continue
            text = (f"Kartenverteiler: Das Gerät „{dev['name']}“ hat sich gemeldet und es fehlt die aktuelle Karte "
                    f"„{key}“ (Typ {typ}). Bitte jetzt liefern: pocket-card --typ {typ} … mit Schlüssel {key}. Bis "
                    "dahin zeigt das Gerät die letzte vorhandene Karte.")
            self._ask(dev, typ, key, now, text)
        heute = self.cfg.refresh_rules.get("heute")
        if heute and self.is_on("heute", dev["id"]):
            key = heute.replace("{T}", T)
            row = self.store.one("SELECT f.body FROM karten k JOIN fassungen f ON f.seq=k.aktuell "
                                 "WHERE k.schluessel=?", (key,))
            card = json.loads(row["body"]) if row else None
            n, more = frische.open_events(card) if card else (1, 0)
            nk = f"{key}#nachfuellen"
            prev = self.store.one("SELECT ts FROM anforderungen WHERE schluessel=?", (nk,))
            if n == 0 and more > 0 and not (prev and now - prev["ts"] < REFILL_PAUSE):
                text = (f"Kartenverteiler: Auf der Tageskarte „{key}“ sind alle Termine vorbei, es gibt aber {more} "
                        f"weitere. Bitte die Tageskarte mit den nächsten Terminen neu liefern: pocket-card --typ heute "
                        f"… mit Schlüssel {key}.")
                self._ask(dev, "heute", nk, now, text)
        return asked

    def has_closing(self, key: str) -> bool:
        """Spec 041: Trägt die aktuelle Fassung der Karte ``key`` schon den Abschluss (``day.done``/``postponed``)?"""
        row = self.store.one("SELECT f.body FROM karten k JOIN fassungen f ON f.seq=k.aktuell WHERE k.schluessel=?",
                             (key,))
        try:
            day = json.loads(row["body"]).get("day") if row else None
        except ValueError:
            return False
        return isinstance(day, dict) and ("done" in day or "postponed" in day)

    def _closing_request(self, dev, day: dt.date, now: float, asked: list) -> str:
        """Spec 041 (ersetzt die Abendkarte aus Spec 039): Ab der Startzeit der Regel ``abschluss`` einmal je
        Rahmentag „Abschluss für heute-T“ anfordern, solange die Tageskarte kein ``done``/``postponed`` trägt.
        Rückgabe: Schlüssel der Tageskarte, wenn der Abschluss jetzt fällig ist (sonst leer)."""
        pattern = self.cfg.refresh_rules.get(CLOSING_RULE)
        if not pattern or not self.is_on("heute", dev["id"]):
            return ""
        start = self._rule_start(dev, CLOSING_RULE)
        if start and not frische.after_start(start, now, self.tz):
            return ""
        key = pattern.replace("{T}", day.isoformat())
        if self.has_closing(key):
            return ""
        mark = key + CLOSING_MARK
        asked.append(mark)
        prev = self.store.one("SELECT ts FROM anforderungen WHERE schluessel=?", (mark,))
        if prev and self.frame_day(prev["ts"]) == day:
            return key
        text = (f"Kartenverteiler: Das Gerät „{dev['name']}“ hat sich gemeldet, der Tag geht zu Ende. Bitte den "
                f"Abschluss für {key} liefern: pocket-card --typ heute … mit Schlüssel {key}, Phase abend, in day.done "
                "das Erledigte und in day.postponed das Verschobene (mit to), dazu wie immer die kommenden Termine und "
                "now. Bis dahin zeigt das Gerät die Tageskarte.")
        self._ask(dev, "heute", mark, now, text)
        return key

    def _ask(self, dev, typ: str, key: str, now: float, text: str) -> None:
        """Auftrag an die Quelle der letzten Karte dieses Typs (sonst Concierge) und Anforderung vermerken."""
        last = self.store.one("SELECT quelle FROM karten WHERE typ=? AND quelle LIKE 'rolle:%' "
                              "ORDER BY id DESC LIMIT 1", (typ,))
        source = last["quelle"] if last and typ != "heute" else CONCIERGE   # Nachtrag 02.12.: Tageskarte nur Concierge
        self.store.x("INSERT OR REPLACE INTO anforderungen (schluessel, quelle, geraet, ts, frist) VALUES (?,?,?,?,?)",
                     (key, source, dev["id"], now, now + self.cfg.request_deadline_s))
        ok = self._inbox(source.split(":", 1)[1], text)
        log.info("Anforderung %s an %s (%s)", key, source, "ok" if ok else "gescheitert")

    def pending_request(self, keys: list[str]) -> bool:
        """Wartet noch eine Anforderung (Frist nicht abgelaufen, Karte noch nicht da)?"""
        now = self.clock()
        for key in keys:
            row = self.store.one("SELECT frist FROM anforderungen WHERE schluessel=?", (key,))
            if not row or now >= row["frist"]:
                continue
            if key.endswith(CLOSING_MARK):   # Spec 041: erfüllt, sobald die Tageskarte den Abschluss trägt
                if not self.has_closing(key[:-len(CLOSING_MARK)]):
                    return True
            elif not self.store.one("SELECT 1 FROM karten WHERE schluessel=?", (key,)):
                return True
        return False

    def _inbox(self, role: str, text: str) -> bool:
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", role):
            return False
        try:
            return self.run([*self.cfg.inbox_cmd, "--to", role, "--from", "karten", "--kind", "inbox", text],
                            capture_output=True, timeout=30, check=False).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    # ================= Interaktion und Abgleich =================

    @staticmethod
    def _close_choice(body, value) -> bool:
        """Spec 052: Ist `value` eine Auswahl mit `action: close` (z. B. „Okay“ der Quittung)?"""
        try:
            card = json.loads(body or "{}")
        except (TypeError, ValueError):
            return False
        return isinstance(card, dict) and isinstance(value, str) and any(
            isinstance(c, dict) and c.get("action") == "close" and c.get("value") == value
            for c in card.get("choices") or [])

    def interaction(self, dev, data: dict) -> dict:
        if not isinstance(data, dict):
            raise KartenError(400, "bad_json")
        if dev["zustand"] != "aktiv":
            raise KartenError(401, "gesperrt")
        if not dev["interaktiv"]:
            raise KartenError(403, "nicht_interaktiv")
        iid = str(data.get("id") or secrets.token_hex(6))
        if not ID_RE.fullmatch(iid):
            raise KartenError(400, "bad id")
        action = data.get("action", "choose")
        if action not in ("choose", "check", "uncheck", "close"):
            raise KartenError(400, "bad action")
        if self.store.one("SELECT 1 FROM interaktionen WHERE id=?", (iid,)):
            return {"job": iid, "already": True}
        try:
            seq = int(data.get("card"))
        except (TypeError, ValueError):
            raise KartenError(404, "karte") from None
        row = self.store.one("SELECT f.*, k.id kid, k.quelle, k.typ, k.schluessel, k.aktuell, k.thema FROM zustellungen z "
                             "JOIN fassungen f ON f.seq=z.seq JOIN karten k ON k.id=f.karte "
                             "WHERE z.seq=? AND z.geraet=? AND z.ergebnis IN ('zugestellt','entfernt')",
                             (seq, dev["id"]))
        stale = False
        if not row:
            row = self._superseded(seq, dev["id"])
            if row is None:
                raise KartenError(404, "karte", "Karte diesem Gerät nicht zugestellt")
            if not row:
                # Spec 044: Karte gelöscht oder nie gewesen: nichts weitergeben, Gerät verwirft sie (410)
                raise KartenError(410, "geloescht", "Karte gibt es nicht mehr")
            if action == "choose":
                # Auswahl auf einer ersetzten Fassung beantwortet eine Frage, die so nicht mehr steht
                raise KartenError(409, "veraltet", "Karte inzwischen ersetzt")
            stale = True   # Abhaken wirkt ohnehin auf die aktuelle Fassung (mark_item)
        overlay = typen.is_overlay(row["typ"])
        if action == "choose" and self._close_choice(row["body"], data.get("value")):
            action = "close"    # Spec 052: „Okay“ von Geräten im Altformat schließt nur, nichts an die Queue
        if action == "close":
            # Spec 045: Fenster weggeklickt. Nur für dieses Gerät, geht an niemanden weiter
            if not overlay:
                raise KartenError(400, "basis", "Die Tageskarte lässt sich nicht schließen")
            with self.store.tx():
                self.close(dev["id"], row["kid"])
                self.store.x("INSERT OR IGNORE INTO interaktionen (id, geraet, seq, karte, aktion, eintrag, wert, ziel, "
                             "ergebnis, ts) VALUES (?,?,?,?,?,?,?,?,?,?)",
                             (iid, dev["id"], seq, row["kid"], action, "", "", "", "geschlossen", self.clock()))
            self.touch(dev["id"])
            self.bump(dev["id"])
            return {"job": iid, "geschlossen": True}
        item = self.cards.clean(data.get("item", ""), 64)
        value = self.cards.clean(data.get("value", ""), 64)
        now = self.clock()
        with self.store.tx():
            if self.store.one("SELECT 1 FROM interaktionen WHERE id=?", (iid,)):
                return {"job": iid, "already": True}
            # Karten mit eigenem Rückkanal (Spec 025) zeigen nach jeder Antwort eine neue Fassung mit neuen
            # Knöpfen: dort gilt „einmal beantwortet“ je Fassung, sonst je Karte
            own = row["quelle"] in self.cfg.answer_targets
            if action == "choose" and not value.startswith("remind:") and self.store.one(
                    "SELECT 1 FROM interaktionen WHERE " + ("seq=?" if own else "karte=?") +
                    " AND aktion='choose' AND ergebnis<>'schon-beantwortet'", (seq if own else row["kid"],)):
                self.store.x("INSERT INTO interaktionen (id, geraet, seq, karte, aktion, eintrag, wert, ziel, ergebnis, ts)"
                             " VALUES (?,?,?,?,?,?,?,?,?,?)", (iid, dev["id"], seq, row["kid"], action, item, value,
                                                               "", "schon-beantwortet", now))
                if overlay:
                    self.close(dev["id"], row["kid"])   # Spec 045: Auswahl schließt das Fenster auch am Server
                return {"job": iid, "already": "beantwortet"}
            self.store.x("INSERT INTO interaktionen (id, geraet, seq, karte, aktion, eintrag, wert, ziel, ergebnis, ts) "
                         "VALUES (?,?,?,?,?,?,?,?,?,?)", (iid, dev["id"], seq, row["kid"], action, item, value,
                                                          row["quelle"], "weitergegeben", now))
            if action == "choose" and overlay:
                self.close(dev["id"], row["kid"])       # Spec 045: Auswahl schließt das Fenster auch am Server
            derived = None
            if action in ("check", "uncheck") and item:
                cur = self.store.one("SELECT * FROM fassungen WHERE seq=?", (row["aktuell"],))
                new = mark_item(json.loads(cur["body"]), item, action == "check")
                if new is not None:
                    derived = self._new_version(row["kid"], json.dumps(new, ensure_ascii=False, sort_keys=True),
                                                cur["vertraulichkeit"], derived=True)
                    result = self._distribute(derived, row["kid"], row["typ"], cur["vertraulichkeit"])
        self.touch(dev["id"])
        if derived:
            self._notify(result["zugestellt"] + list(result["entfernt"]), derived)
        card = json.loads(row["body"])
        card.update({"id": seq, "key": row["schluessel"], "topic": card.get("topic") or row["thema"]})
        payload = {"id": iid, "action": action, "item": item, "value": value, "card": card,
                   "geraet": dev["name"], "geraet_id": dev["id"], "quelle": row["quelle"], "typ": row["typ"]}
        threading.Thread(target=self._deliver_answer, args=(iid, row["quelle"], payload), daemon=True).start()
        out = {"job": iid}
        if derived:
            out["vorgemerkt"] = derived
        if stale:
            out["veraltet"] = True
        return out

    def _superseded(self, seq: int, dev_id: str):
        """Nachtrag Spec 040: Antwort auf eine gelöschte oder nicht mehr zugestellte Fassung. Rückgabe: Zeile der
        aktuellen Fassung (wie in ``interaction``), ``{}`` = Karte gelöscht oder unbekannt (Spec 044: 410),
        ``None`` = Karte besteht, wurde diesem Gerät aber nie zugestellt (404)."""
        hit = (self.store.one("SELECT karte FROM fassungen WHERE seq=?", (seq,))
               or self.store.one("SELECT karte FROM abgeloest WHERE seq=?", (seq,)))
        if not hit:
            return {}
        row = self.store.one("SELECT f.*, k.id kid, k.quelle, k.typ, k.schluessel, k.aktuell, k.thema FROM karten k "
                             "JOIN fassungen f ON f.seq=k.aktuell WHERE k.id=?", (hit["karte"],))
        if not row:
            return {}
        if not self.store.one("SELECT 1 FROM zustellungen z JOIN fassungen f ON f.seq=z.seq WHERE f.karte=? "
                              "AND z.geraet=? AND z.ergebnis IN ('zugestellt','entfernt')", (row["kid"], dev_id)):
            return None
        return row

    def _deliver_answer(self, iid: str, source: str, payload: dict) -> None:
        try:
            ok = self.forward(source, payload)
        except Exception as e:  # noqa: BLE001
            log.warning("Antwort %s an %s gescheitert: %s", iid, source, type(e).__name__)
            ok = False
        if not ok:
            self.store.x("UPDATE interaktionen SET ergebnis='fehler:weitergabe' WHERE id=?", (iid,))

    def _forward_http(self, source: str, payload: dict) -> bool:
        """Concierge, Dienste und unbekannte Quellen über pocket-server (Job, Quota-Pause); andere Rollen per Inbox;
        Dienste mit eigenem Rückkanal (Spec 025, ``answer_targets``) direkt an deren Rollen-Socket."""
        if source in self.cfg.answer_targets:
            return self._forward_unix(self.cfg.answer_targets[source], payload)
        if source.startswith("rolle:") and source != CONCIERGE:
            card = payload["card"]
            what = (f"Eintrag {payload['item']} {'abgehakt' if payload['action'] == 'check' else 'wieder geöffnet'}"
                    if payload["action"] in ("check", "uncheck") else f"Auswahl {payload['value']}")
            text = (f"Interaktion auf Karte „{card.get('title', '')}“ (Schlüssel {card.get('key')}, Typ "
                    f"{payload['typ']}, Gerät {payload['geraet']}): {what}. Kennung {payload['id']}.")
            return self._inbox(source.split(":", 1)[1], text)
        if not self.cfg.card_token:
            log.warning("PDC_CARD_TOKEN fehlt: Antwort kann nicht an pocket-server")
            return False
        req = urllib.request.Request(f"{self.cfg.server_url}/internal/karten/interaktion",
                                     data=json.dumps(payload, ensure_ascii=False).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "X-Card-Token": self.cfg.card_token})
        with urllib.request.urlopen(req, timeout=15) as r:   # noqa: S310  nur 127.0.0.1
            return 200 <= r.status < 300

    @staticmethod
    def _forward_unix(path: str, payload: dict, timeout: float = 15) -> bool:
        """POST /v1/karten/antwort an einen Rollen-Socket; dort gilt der Kartenverteiler als dienst:pocket-karten."""
        livesperre.guard(path, "Antwort-Socket")
        conn = _UnixHTTP(path, timeout)
        try:
            conn.request("POST", "/v1/karten/antwort", body=json.dumps(payload, ensure_ascii=False).encode(),
                         headers={"Content-Type": "application/json", "Host": "dienst"})
            return 200 <= conn.getresponse().status < 300
        finally:
            conn.close()

    # ================= Kopplung =================

    def pairing_start(self, art: str, name: str = "") -> dict:
        art = art if art in ARTS and art != "picpak" else "playdate"
        now = self.clock()
        self.store.x("UPDATE kopplungen SET zustand='abgelaufen', schluessel='' WHERE ablauf<? AND zustand IN "
                     "('offen','bestaetigt')", (now,))
        if self.store.one("SELECT COUNT(*) n FROM kopplungen WHERE zustand='offen'")["n"] >= MAX_PAIRINGS:
            raise KartenError(429, "zu_viele", "Zu viele offene Kopplungen")
        if self.store.one("SELECT COUNT(*) n FROM kopplungen WHERE ts>?", (now - 3600,))["n"] >= 10:
            raise KartenError(429, "bremse", "Zu viele Kopplungen in der letzten Stunde")
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        secret = secrets.token_urlsafe(32)
        self.store.x("INSERT INTO kopplungen (id, code_hash, geheim_hash, art, name, zustand, ablauf, ts) "
                     "VALUES (?,?,?,?,?,?,?,?)", (secrets.token_hex(8), sha(code), sha(secret), art,
                                                  (name or "")[:40], "offen", now + PAIRING_TTL, now))
        return {"kopplung": secret, "code": code, "ablauf": PAIRING_TTL, "intervall": 5}

    def pairing_confirm(self, actor: str, code: str, name: str = "", art: str = "", vorlage: str = "",
                        freigabe: str = "") -> str:
        code = re.sub(r"[\s-]", "", code or "").upper()
        row = self.store.one("SELECT * FROM kopplungen WHERE code_hash=? AND zustand='offen' AND ablauf>?",
                             (sha(code), self.clock()))
        if not row:
            raise KartenError(404, "code", "Code unbekannt oder abgelaufen")
        dev, key = self.create_device(actor, name or row["name"] or "Gerät", art or row["art"], vorlage,
                                      freigabe=freigabe)
        self.store.x("UPDATE kopplungen SET zustand='bestaetigt', geraet=?, schluessel=? WHERE id=?",
                     (dev, key, row["id"]))
        self.store.audit(actor, "kopplung", geraet=dev)
        return dev

    def pairing_fetch(self, secret: str) -> tuple[int, dict]:
        row = self.store.one("SELECT * FROM kopplungen WHERE geheim_hash=?", (sha(secret or ""),))
        if not row or row["zustand"] in ("abgeholt", "abgelaufen") or row["ablauf"] < self.clock():
            return 410, {"error": "abgelaufen"}
        if row["zustand"] == "offen":
            return 202, {"zustand": "offen"}
        dev = self.device(row["geraet"])
        self.store.x("UPDATE kopplungen SET zustand='abgeholt', schluessel='' WHERE id=?", (row["id"],))
        return 200, {"schluessel": row["schluessel"], "geraet": row["geraet"], "name": dev["name"] if dev else ""}

    # ================= Testkarte, Übersicht, Verlauf =================

    def test_card(self, actor: str, dev_id: str) -> int:
        dev = self.device(dev_id)
        if not dev:
            raise KartenError(404, "geraet")
        stamp = dt.datetime.fromtimestamp(self.clock(), self.tz).strftime("%H:%M:%S")
        card = {"v": 1, "title": "Testkarte", "kind": "status",
                "elements": [{"t": "text", "s": f"Testkarte für {dev['name'][:24]}"}, {"t": "text", "s": stamp}]}
        card = self.cards.validate_card(card) or card
        with self.store.tx():
            kid = self._karte_for(None, "karten:ui", "test", "test", "")
            card["key"] = f"kv-{kid}"
            seq = self._new_version(kid, json.dumps(card, ensure_ascii=False, sort_keys=True), "offen", False)
            ok = dev["zustand"] == "aktiv"
            self.store.x("INSERT INTO zustellungen (seq, geraet, ergebnis, grund, ts) VALUES (?,?,?,?,?)",
                         (seq, dev_id, "zugestellt" if ok else "zurueckgehalten", "" if ok else "gesperrt",
                          self.clock()))
        self.store.audit(actor, "testkarte", geraet=dev_id)
        self._notify([dev_id], seq)
        return seq

    def device_view(self, dev) -> dict:
        return {"id": dev["id"], "name": dev["name"], "art": dev["art"], "profil": dev["profil"],
                "interaktiv": bool(dev["interaktiv"]), "weg": dev["weg"], "freigabe": dev["freigabe"],
                "zustand": dev["zustand"], "bestand": bool(dev["bestand"]), "gaeste": bool(dev["gaeste"]),
                "gemeinsames_token": bool(dev["bestand"] and dev["schluessel_hash"] and dev["art"] != "picpak"),
                "abruf_schluessel": bool(dev["art"] == "picpak" and dev["schluessel_hash"]),
                "letzter_abruf": self.pull_state(dev["id"]) if dev["art"] == "picpak" else {},
                "zugang": dev["zugang"] or "", "online": self.online(dev), "zuletzt": dev["zuletzt"],
                "naechstes_wecken": dev["naechstes_wecken"], "letzte_zustellung": dev["letzte_zustellung"],
                "aktualisierung": json.loads(dev["aktualisierung"] or "{}"),
                "format": (dev["format"] if "format" in dev.keys() else "") or ""}

    def overview(self) -> dict:
        devices = [self.device_view(d) for d in self.store.q("SELECT * FROM geraete ORDER BY angelegt")]
        matrix: dict[str, dict[str, bool]] = {}
        for r in self.store.q("SELECT typ, geraet, an FROM matrix WHERE an=1"):
            if r["typ"] in typen.MATRIX_TYPES:
                matrix.setdefault(r["typ"], {})[r["geraet"]] = True
        rows = [dict(r) for r in self.store.q("SELECT name, quelle, erstmals FROM typen ORDER BY name")]
        return {"geraete": devices,
                "typen": [r for r in rows if r["name"] in typen.MATRIX_TYPES],
                "overlays": [r for r in rows if typen.is_overlay(r["name"])],   # Spec 040: nur zur Anzeige
                "quellen": [dict(r) for r in self.store.q("SELECT id, vorgabe FROM quellen ORDER BY id")],
                "matrix": matrix,
                "kopplungen": self.store.one("SELECT COUNT(*) n FROM kopplungen WHERE zustand='offen' AND ablauf>?",
                                             (self.clock(),))["n"],
                "modus": {"picpak": self.cfg.picpak_mode}}

    def history(self, dev_id: str, before: int = 0, n: int = 50) -> dict:
        n = max(1, min(int(n), 200))
        rows = self.store.q("SELECT z.seq, z.ergebnis, z.grund, z.bild, z.ts, f.vertraulichkeit, f.abgeleitet, "
                            "k.typ, k.quelle, k.schluessel, json_extract(f.body, '$.title') title FROM zustellungen z "
                            "JOIN fassungen f ON f.seq=z.seq JOIN karten k ON k.id=f.karte WHERE z.geraet=? "
                            + ("AND z.seq<? " if before else "") + "ORDER BY z.seq DESC LIMIT ?",
                            (dev_id, before, n) if before else (dev_id, n))
        out = [dict(r) for r in rows]
        return {"eintraege": out, "weiter": out[-1]["seq"] if len(out) == n else None}

    def version(self, seq: int) -> dict | None:
        row = self.store.one("SELECT f.*, k.job FROM fassungen f JOIN karten k ON k.id=f.karte WHERE f.seq=?", (seq,))
        if not row:
            return None
        card = json.loads(row["body"])
        card.update({"id": row["seq"], "ts": int(row["ts"])})
        return card

    def protocol(self, n: int = 100) -> dict:
        rows = self.store.q("SELECT id, ts, akteur, ereignis, daten FROM protokoll ORDER BY id DESC LIMIT ?",
                            (max(1, min(int(n), 500)),))
        return {"eintraege": [dict(r, daten=json.loads(r["daten"])) for r in rows], "kette": self.store.verify()}

    # ================= Aufräumen =================

    def cleanup(self) -> dict:
        """Spec 040 (Nachtrag 02.12.): nur aktuelle Fassungen, letzte Tageskarte, offene Overlays
        (``aufbewahrung.cleanup``); Protokoll 90 Tage."""
        return aufbewahrung.cleanup(self, AUDIT_RETENTION)
