"""Regeln des Brokers: Geheimnisse, Anfragen, Freigaben, Sperre, Nutzung, Siegel, Hinweise, Auslieferung.

Wer etwas auslöst, steht als ``actor`` im Protokoll: ``nutzer`` (Broker-Seite), ``rolle:<name>``,
``dienst:<unit>``, ``admin`` (root am Terminal) oder ``broker`` (der Dienst selbst).

Werte von Geheimnissen verlassen diese Schicht nur auf zwei Wegen: eingesetzt in einen Request an das
gebundene Ziel (``use_http``) oder als Credential-Datei an einen freigegebenen Systemdienst (``deliver``).
"""
import json
import logging
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from . import proxy
from .config import APPROLE_CREDENTIAL, Config, SERVICE_NAME
from .store import Store, clip
from .vault import OpenBao, VaultError

log = logging.getLogger("pkb.core")

SECRET_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
FIELD_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
ATTR_NAME = re.compile(r"[a-z][a-z0-9_]{0,30}")
CRED_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")
IDENTITY = re.compile(r"(rolle:[a-z][a-z0-9-]{0,30}|dienst:[a-zA-Z0-9][a-zA-Z0-9_.@-]{0,80})")
DURATIONS = {"1h": 3600, "1d": 86400, "7d": 7 * 86400, "30d": 30 * 86400, "unbefristet": None}
DURATION = re.compile(r"([1-9][0-9]{0,3})([hd])")
UNSEAL_FAILS = 5
UNSEAL_WINDOW = 15 * 60
UNSEAL_PAUSE = 15 * 60
MODES = ("use", "deliver", "mcp")
MODE_LABEL = {"use": "benutzen", "deliver": "ausliefern", "mcp": "MCP-Werkzeuge"}
# Spec 059: Art der Freigabe je Typ des Geheimnisses
KIND_MODE = {"http": "use", "service": "deliver", "mcp": "mcp"}
# Felder eines HTTP-Zugangs, die das Protokoll beim Ersetzen und Bearbeiten als geändert nennt (nur Namen)
HTTP_FIELDS = (("base_url", "Basis-URL"), ("methods", "Methoden"), ("paths", "Pfadmuster"), ("header", "Kopfzeile"),
               ("attributes", "Attribute"), ("redact_prefix", "Präfix"))

# HTTP-Status der Fehler an Webseite und Rollen-Schnittstelle
ERROR_STATUS = {"sealed": 503, "unavailable": 503, "uninitialized": 503, "locked": 403, "no_grant": 403,
                "binding": 403, "not_found": 404, "bad_request": 400, "too_large": 413, "rate_limited": 429,
                "upstream": 502, "timeout": 504, "forbidden": 403, "conflict": 409,
                "bad_key": 400, "paused": 429, "too_many": 429, "priv_off": 403,
                "reconnect": 409, "invalid_grant": 502}


class BrokerError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    @property
    def status(self) -> int:
        return ERROR_STATUS.get(self.code, 400)


def parse_duration(value: str | None) -> tuple[str, int | None]:
    """('7d', Sekunden) bzw. ('unbefristet', None). Erlaubt: 1h, 1d, 7d, 30d, unbefristet, <n>h, <n>d."""
    v = (value or "").strip().lower() or "7d"
    if v in ("bis-widerruf", "unbegrenzt", "forever"):
        v = "unbefristet"
    if v in DURATIONS:
        return v, DURATIONS[v]
    m = DURATION.fullmatch(v)
    if not m:
        raise BrokerError("bad_request", "Dauer: 1h, 1d, 7d, 30d, unbefristet oder <Zahl>h/<Zahl>d")
    n, unit = int(m.group(1)), m.group(2)
    secs = n * (3600 if unit == "h" else 86400)
    if secs > 365 * 86400:
        raise BrokerError("bad_request", "Dauer höchstens 365 Tage")
    return v, secs


def boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return "unbekannt"


@dataclass
class VaultState:
    state: str              # ready | sealed | uninitialized | unavailable | no_login
    detail: str = ""


class Broker:
    def __init__(self, cfg: Config, store: Store | None = None, vault: OpenBao | None = None, now=time.time):
        self.cfg = cfg
        self.now = now
        self.store = store or Store(cfg.db_path, now=now)
        self.vault = vault or OpenBao(cfg.vault_socket)
        self.lock = threading.RLock()
        self.approle: dict | None = None        # nur im Speicher; dauerhaft als systemd-Credential
        self.unseal_fails: deque = deque()
        self.unseal_paused_until = 0.0
        self.rate: dict[int, deque] = {}
        self.token_hint_sent: dict[str, float] = {}
        self.boot = boot_id()
        for d in (cfg.outbox, cfg.notify_dir):
            d.mkdir(parents=True, exist_ok=True)
            os.chmod(d, 0o700)
        from .priv import Priv     # spät, weil priv.py BrokerError aus diesem Modul nutzt
        self.priv = Priv(self)
        from .webaccounts import WebAccounts
        self.web_accounts = WebAccounts(self)
        from .github.service import GitHub
        self.github = GitHub(self)          # Spec 022: GitHub über den Broker
        from .mcp import Gateway
        self.mcp = Gateway(self)            # Spec 059: MCP-Dienste Dritter
        from .claudelogin import ClaudeLogin
        self.claude = ClaudeLogin(self)     # Spec 061: Claude-Anmeldung der Rollen
        from .attest import Attester
        self.attest = Attester(cfg.attest_key, now=now)   # Spec 069: Absender von Inbox-Aufträgen bezeugen
        self.drop_passkeys()

    # ================= Hinweise und Auslieferung (Spool für root) =================

    def notify(self, text: str) -> None:
        """Hinweis an den Concierge ohne Geheimnis; zugestellt von pocket-broker spool (root, pocket-inbox)."""
        body = "".join(ch if ch.isprintable() or ch == "\n" else " " for ch in text)[:2000]
        name = f"{time.time_ns()}-{os.getpid()}.txt"
        self._atomic(self.cfg.notify_dir / name, body.encode())

    def _deliver(self, service: str, credential: str, content: bytes | None) -> None:
        """Credential-Datei für einen Systemdienst über den Spool; None = entfernen."""
        if service != "pocket-broker" and service not in self.cfg.deliver_targets:
            raise BrokerError("forbidden", f"Dienst {service} ist kein Auslieferungsziel (PKB_DELIVER_TARGETS)")
        name = f"{service}--{credential}"
        if content is None:
            self._atomic(self.cfg.outbox / (name + ".delete"), b"")
        else:
            self._atomic(self.cfg.outbox / name, content)

    def request_role_restart(self, role: str) -> None:
        """Spec 059: Rolle neu starten lassen, sobald sie frei ist (Spool → root → pocket-maintenance restart-idle)."""
        from .config import ROLE_NAME
        if ROLE_NAME.fullmatch(role or "") and (not self.cfg.roles or role in self.cfg.roles):
            self._atomic(self.cfg.outbox / f"rolle-neustart--{role}", b"")
            self.store.audit("broker", "rolle-neustart", target=f"rolle:{role}", result="angefordert")

    @staticmethod
    def _atomic(path: Path, data: bytes) -> None:
        tmp = path.with_name("." + path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        os.replace(tmp, path)

    # ================= Tresor =================

    def load_approle(self) -> dict | None:
        if self.approle:
            return self.approle
        if not self.cfg.credentials_dir:
            return None
        path = Path(self.cfg.credentials_dir) / APPROLE_CREDENTIAL
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return None
        if isinstance(data, dict) and data.get("role_id") and data.get("secret_id"):
            self.approle = {"role_id": str(data["role_id"]), "secret_id": str(data["secret_id"])}
        return self.approle

    def vault_state(self, login: bool = True) -> VaultState:
        try:
            st = self.vault.status()
        except VaultError:
            self.vault.logout()
            return VaultState("unavailable", "OpenBao nicht erreichbar")
        if not st.get("initialized"):
            return VaultState("uninitialized", "OpenBao ist noch nicht eingerichtet")
        if st.get("sealed"):
            self.vault.logout()
            return VaultState("sealed", "Tresor versiegelt")
        if not self.vault.token and login:
            creds = self.load_approle()
            if not creds:
                return VaultState("no_login", "Zugangsdaten des Brokers (AppRole) fehlen")
            try:
                self.vault.login(creds["role_id"], creds["secret_id"])
                self.store.audit("broker", "tresor-anmeldung", result="ok")
            except VaultError as e:
                return VaultState("no_login", f"AppRole-Anmeldung gescheitert ({e.kind})")
        return VaultState("ready" if self.vault.token else "no_login")

    def _need_vault(self) -> None:
        vs = self.vault_state()
        if vs.state == "ready":
            return
        code = {"sealed": "sealed", "uninitialized": "uninitialized"}.get(vs.state, "unavailable")
        if vs.state == "sealed":
            self.check_seal_notice(vs)
        raise BrokerError(code, vs.detail or "Tresor nicht bereit")

    def _vault_call(self, fn, *args):
        """Ruft OpenBao; bei abgelaufenem Token einmal neu anmelden."""
        self._need_vault()
        try:
            return fn(*args)
        except VaultError as e:
            if e.kind == "denied":
                self.vault.logout()
                self._need_vault()
                try:
                    return fn(*args)
                except VaultError as e2:
                    e = e2
            code = e.kind if e.kind in ("sealed", "uninitialized") else "unavailable"
            raise BrokerError(code, str(e)) from None

    def initialize(self, actor: str) -> str:
        """OpenBao einrichten (1 von 1). Liefert den Unseal-Schlüssel genau einmal zurück."""
        with self.lock:
            try:
                st = self.vault.status()
            except VaultError:
                raise BrokerError("unavailable", "OpenBao nicht erreichbar") from None
            if st.get("initialized"):
                raise BrokerError("conflict", "OpenBao ist schon eingerichtet")
            try:
                key, approle = self.vault.initialize(self.cfg.audit_file)
            except VaultError as e:
                self.store.audit(actor, "tresor-einrichtung", result=f"fehler: {e.kind}")
                raise BrokerError("unavailable", str(e)) from None
            if "error" in approle:
                self.store.audit(actor, "tresor-einrichtung", result="unvollständig", detail=approle["error"])
                self.notify("Rechte-Broker: OpenBao wurde initialisiert, die Einrichtung ist aber unvollständig. "
                            "Siehe docs/anleitung-broker.md, Abschnitt Notfall.")
                return key
            self.approle = approle
            self._deliver("pocket-broker", "openbao-approle", json.dumps(approle).encode())
            self.vault.logout()
            vs = self.vault_state()
            self.store.audit(actor, "tresor-einrichtung", result="ok" if vs.state == "ready" else vs.state,
                             detail="Shamir 1 von 1, Root-Token widerrufen")
            return key

    def unseal(self, actor: str, key: str) -> dict:
        """Schlüssel unverändert an sys/unseal; weder gespeichert noch protokolliert."""
        with self.lock:
            now = self.now()
            if now < self.unseal_paused_until:
                raise BrokerError("paused", "Zu viele Fehlversuche, Pause bis "
                                  + time.strftime("%H:%M", time.localtime(self.unseal_paused_until)))
            while self.unseal_fails and self.unseal_fails[0] < now - UNSEAL_WINDOW:
                self.unseal_fails.popleft()
            key = (key or "").strip()
            if not key or len(key) > 512:
                raise BrokerError("bad_request", "Schlüssel fehlt")
            try:
                res = self.vault.unseal(key)
            except VaultError as e:
                key = ""
                if e.kind == "bad_key":
                    self.unseal_fails.append(now)
                    self.store.audit(actor, "entsperren", result="falsch")
                    if len(self.unseal_fails) >= UNSEAL_FAILS:
                        self.unseal_paused_until = now + UNSEAL_PAUSE
                        self.unseal_fails.clear()
                        self.store.audit("broker", "entsperren-pause", result="15 min")
                        self.notify("Rechte-Broker: 5 falsche Versuche beim Entsperren in 15 Minuten. "
                                    "Das Entsperren pausiert 15 Minuten. War das der Nutzer?")
                    raise BrokerError("bad_key", "Schlüssel falsch") from None
                raise BrokerError("unavailable", str(e)) from None
            key = ""
            progress = f"{res.get('progress')}/{res.get('t')}"
            self.store.audit(actor, "entsperren", result="entsperrt" if not res.get("sealed") else "fortschritt",
                             detail=progress)
            if not res.get("sealed"):
                self.unseal_fails.clear()
                self.vault.logout()
                vs = self.vault_state()
                self.after_unseal()
                return {"sealed": False, "state": vs.state}
            return {"sealed": True, "progress": res.get("progress"), "t": res.get("t")}

    # ---------- Hinweis „versiegelt“ einmal je Episode ----------

    def check_seal_notice(self, vs: VaultState | None = None) -> None:
        vs = vs or self.vault_state(login=False)
        if vs.state != "sealed":
            return
        with self.lock:
            since = self.store.get_state("sealed_since")
            if not since or not since.startswith(self.boot + "|"):
                since = f"{self.boot}|{int(self.now())}"
                self.store.set_state("sealed_since", since)
            if self.store.get_state("sealed_notified") == since:
                return
            self.store.set_state("sealed_notified", since)
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(since.split("|")[1])))
            self.store.audit("broker", "versiegelt-hinweis", result="gesendet")
            self.notify(
                f"Rechte-Broker: Der Tresor (OpenBao) ist seit {when} versiegelt, z. B. nach einem Neustart. "
                "Rollen und Dienste bekommen bis zum Entsperren den Status „versiegelt“ (Exit-Code 75).\n\n"
                "Bitte schicke dem Nutzer eine Karte „Broker entsperren“: Auf der Broker-Seite /broker/ im "
                "Tailnet (oder von außen nach Bestätigung über GitHub) den Unseal-Schlüssel aus dem Passwortmanager einfügen. "
                "Den Schlüssel selbst nie erfragen oder weitergeben.")

    def after_unseal(self) -> None:
        since = self.store.get_state("sealed_since")
        if since:
            self.store.set_state("sealed_since", "")
            if self.store.get_state("sealed_notified") == since:
                self.store.set_state("sealed_notified", "")
                self.notify("Rechte-Broker: Tresor entsperrt, freigegebene Geheimnisse sind wieder nutzbar.")

    # ================= Sperre =================

    def locked(self) -> bool:
        return self.store.get_state("locked") == "1"

    def set_lock(self, actor: str, on: bool) -> None:
        self.store.set_state("locked", "1" if on else "0")
        if on:
            self.github.token.forget()
        self.store.audit(actor, "alles-sperren" if on else "sperre-aufheben")
        if on:
            self.notify(f"Rechte-Broker: „Alles sperren“ ist aktiv (ausgelöst von {actor}). "
                        "Keine Rolle kann Geheimnisse nutzen, bis der Nutzer die Sperre aufhebt.")

    # ================= Geheimnisse =================

    def secrets(self) -> list[dict]:
        out = []
        for s in self.store.q("SELECT * FROM secrets ORDER BY name"):
            out.append(self._public_secret(s))
        return out

    def secret(self, name: str) -> dict | None:
        return self.store.one("SELECT * FROM secrets WHERE name=?", (name,))

    @staticmethod
    def _public_secret(s: dict) -> dict:
        """Anzeige ohne Wert: nur Metadaten."""
        return {"name": s["name"], "kind": s["kind"], "base_url": s["base_url"],
                "methods": json.loads(s["methods"] or "[]"), "paths": json.loads(s["paths"] or "[]"),
                "header": (s["header"] or "").split(":", 1)[0], "attributes": json.loads(s["attributes"] or "{}"),
                "service": s["service"], "credential": s["credential"], "fields": json.loads(s["fields"] or "[]"),
                "hint": s["hint"] or "", "created": s["created"], "updated": s["updated"],
                "delivered": s["delivered"]}

    def put_secret(self, actor: str, data: dict, event: str | None = None) -> dict:
        """Anlegen oder ersetzen. Werte nur schreibend; ohne neuen Wert bleibt der alte (nur Ersetzen).

        Freigaben hängen am Namen, nicht an der Zeile: Ersetzen und Bearbeiten lassen sie stehen (Spec 056)."""
        name = str(data.get("name", "")).strip()
        if not SECRET_NAME.fullmatch(name):
            raise BrokerError("bad_request", "Name: a–z, 0–9 und '-', höchstens 63 Zeichen")
        from .claudelogin import NAME as CLAUDE_NAME
        if name == CLAUDE_NAME:
            raise BrokerError("bad_request", "Name ist reserviert (Claude-Anmeldung, eigener Bereich auf der Seite)")
        kind = data.get("kind", "http")
        old = self.secret(name)
        if old and not data.get("replace"):
            raise BrokerError("conflict", f"Geheimnis {name} gibt es schon (ersetzen)")
        if old and old["kind"] != kind:
            raise BrokerError("bad_request", "Typ lässt sich nicht ändern; löschen und neu anlegen")
        now = self.now()
        if kind == "http":
            try:
                row, value = self._check_http(data, old)
            except proxy.ProxyError as e:   # sonst 500 statt 400 auf der Seite
                raise BrokerError("bad_request", str(e)) from None
        elif kind == "service":
            row, value = self._check_service(data, old)
        elif kind == "github":
            row, value = self.github.check_secret(data, old)
        elif kind == "mcp":
            raise BrokerError("bad_request", "MCP-Dienste im Bereich „MCP-Dienste“ anlegen und verbinden")
        else:
            raise BrokerError("bad_request", "Typ: http (HTTP-Zugang), service (Dienst-Zugang) oder github")
        if value is not None:
            self._vault_call(self.vault.write, name, value)
        row.update(name=name, kind=kind, updated=now, created=old["created"] if old else now,
                   delivered=old["delivered"] if old else None)
        cols = ", ".join(row)
        self.store.x(f"INSERT OR REPLACE INTO secrets({cols}) VALUES({', '.join('?' * len(row))})",
                     tuple(row.values()))
        if kind == "github":
            self.github.token.forget()
        detail = "neuer Wert" if value is not None else "nur Bindung geändert"
        if old and kind == "http":
            changed = [label for col, label in HTTP_FIELDS if row.get(col) != old[col]]
            detail = ", ".join(changed or ["Bindung unverändert"]) + ("; neuer Wert" if value is not None
                                                                        else "; Wert unverändert")
        self.store.audit(actor, event or ("geheimnis-ersetzt" if old else "geheimnis-angelegt"), secret=name,
                         target=row.get("base_url") or f"dienst:{row.get('service')}", detail=detail)
        if kind == "service":
            if not old:
                self.grant(actor, f"dienst:{row['service']}", name, "unbefristet", mode="deliver")
            elif value is not None and self._active(f"dienst:{row['service']}", name, "deliver"):
                self._deliver_secret(actor, name)
        return self._public_secret(self.secret(name))

    def update_secret(self, actor: str, name: str, data: dict) -> dict:
        """HTTP-Zugang bearbeiten (Spec 056): Bindung ändern, ohne den Wert neu einzutragen.

        Fehlende Felder bleiben, wie sie sind; ein leerer oder fehlender Wert lässt den alten im Tresor.
        Freigaben bleiben unberührt. Protokoll ``geheimnis-geändert`` mit den geänderten Feldern, nie mit Werten."""
        old = self.secret(str(name or ""))
        if not old:
            raise BrokerError("not_found", "Geheimnis unbekannt")
        if old["kind"] != "http":
            raise BrokerError("bad_request", "Bearbeiten gibt es nur für HTTP-Zugänge; sonst ersetzen")
        merged = {"kind": "http", "name": old["name"], "replace": True,
                  "base_url": data.get("base_url") or old["base_url"],
                  "methods": data["methods"] if "methods" in data else json.loads(old["methods"] or "[]"),
                  "paths": data["paths"] if "paths" in data else json.loads(old["paths"] or "[]"),
                  "attributes": data["attributes"] if "attributes" in data
                  else json.loads(old["attributes"] or "{}"),
                  "value": data.get("value") or None}
        if data.get("header"):
            merged["header"] = data["header"]
        if "redact_prefix" in data:
            merged["redact_prefix"] = data["redact_prefix"]
        try:
            return self.put_secret(actor, merged, event="geheimnis-geändert")
        finally:
            merged.clear()

    def _check_http(self, data: dict, old: dict | None):
        base = proxy.check_base_url(str(data.get("base_url", "")), self.cfg.allow_http_local)
        methods = proxy.check_methods(list(data.get("methods") or []))
        paths = proxy.check_paths(list(data.get("paths") or []))
        # Kopfzeile und Präfix zeigt die Seite nicht ganz; fehlen sie beim Ersetzen, bleiben die alten (Spec 056)
        header = str(data.get("header") or (old["header"] if old else "") or "Authorization: Bearer {secret}")
        proxy.check_header_template(header)
        attrs = data.get("attributes") or {}
        if not isinstance(attrs, dict) or len(attrs) > 20:
            raise BrokerError("bad_request", "Attribute: höchstens 20")
        clean_attrs = {}
        for k, v in attrs.items():
            if not ATTR_NAME.fullmatch(str(k)) or not str(v).isprintable() or len(str(v)) > 200:
                raise BrokerError("bad_request", f"Attribut {str(k)[:30]} ungültig")
            clean_attrs[str(k)] = str(v)
        prefix = data["redact_prefix"] if "redact_prefix" in data else (old["redact_prefix"] if old else "")
        prefix = str(prefix or "").strip()
        if prefix and not re.fullmatch(r"[A-Za-z0-9_-]{2,12}", prefix):
            raise BrokerError("bad_request", "Präfix für die Bereinigung: 2 bis 12 Zeichen A–Z, 0–9, _ oder -")
        value = data.get("value")
        if value is None or value == "":
            if not old:
                raise BrokerError("bad_request", "Wert fehlt")
            vault_value, hint = None, old["hint"]
        else:
            value = str(value).strip()
            if len(value) < 8 or len(value) > 8192 or any(ch.isspace() or not ch.isprintable() for ch in value):
                raise BrokerError("bad_request", "Wert: 8 bis 8192 Zeichen ohne Leer- und Steuerzeichen")
            vault_value, hint = {"value": value}, ("…" + value[-4:]) if len(value) >= 16 else ""
        row = {"base_url": base, "methods": json.dumps(methods), "paths": json.dumps(paths), "header": header,
               "attributes": json.dumps(clean_attrs), "redact_prefix": prefix, "service": None,
               "credential": None, "fields": None, "hint": hint}
        return row, vault_value

    def _check_service(self, data: dict, old: dict | None):
        service = str(data.get("service") or "").strip()
        if not SERVICE_NAME.fullmatch(service) or service not in self.cfg.deliver_targets:
            raise BrokerError("bad_request", f"Dienst nicht erlaubt (PKB_DELIVER_TARGETS: "
                                             f"{', '.join(self.cfg.deliver_targets) or '-'})")
        credential = str(data.get("credential") or "").strip()
        if not CRED_NAME.fullmatch(credential):
            raise BrokerError("bad_request", "Credential-Name: a–z, 0–9 und '-'")
        if old and (old["service"] != service or old["credential"] != credential):
            raise BrokerError("bad_request", "Dienst und Credential lassen sich nicht ändern")
        fields = data.get("fields") or {}
        if not isinstance(fields, dict) or not fields or len(fields) > 20:
            raise BrokerError("bad_request", "Felder fehlen (höchstens 20)")
        clean = {}
        for k, v in fields.items():
            v = str(v).strip()
            if not FIELD_NAME.fullmatch(str(k)) or not v or len(v) > 4096 \
                    or any(not ch.isprintable() for ch in v):
                raise BrokerError("bad_request", f"Feld {str(k)[:30]} ungültig (Name A–Z/0–9/_, Wert druckbar)")
            clean[str(k)] = v
        row = {"base_url": None, "methods": None, "paths": None, "header": None, "attributes": None,
               "redact_prefix": None, "service": service, "credential": credential,
               "fields": json.dumps(sorted(clean)), "hint": ""}
        return row, clean

    def delete_secret(self, actor: str, name: str) -> None:
        s = self.secret(name)
        if not s:
            raise BrokerError("not_found", "Geheimnis unbekannt")
        if s["kind"] == "mcp":
            self.mcp.forget(actor, name)      # Token beim Dienst widerrufen (best effort), Sitzungen weg
        self._vault_call(self.vault.delete, name)
        for g in self.store.q("SELECT id FROM grants WHERE secret=? AND state='active'", (name,)):
            self._end_grant(g["id"], "verfallen", actor, "geheimnis gelöscht")
        if s["kind"] == "service":
            self._deliver(s["service"], s["credential"], None)
        if s["kind"] == "github":
            self.github.token.forget()
        self.store.x("DELETE FROM secrets WHERE name=?", (name,))
        self.store.audit(actor, "geheimnis-gelöscht", secret=name)

    def _deliver_secret(self, actor: str, name: str) -> None:
        s = self.secret(name)
        fields = self._vault_call(self.vault.read, name)
        lines = ["# Vom Rechte-Broker geliefert (Spec 005). Nicht von Hand ändern, Änderung auf /broker/."]
        lines += [f"{k}={fields[k]}" for k in sorted(fields)]
        self._deliver(s["service"], s["credential"], ("\n".join(lines) + "\n").encode())
        fields.clear()
        self.store.x("UPDATE secrets SET delivered=? WHERE name=?", (self.now(), name))
        self.store.audit(actor, "ausgeliefert", secret=name, target=f"dienst:{s['service']}/{s['credential']}")

    # ================= Anfragen =================

    def create_request(self, identity: str, name: str, purpose: str, duration: str | None) -> dict:
        if not SECRET_NAME.fullmatch(name or ""):
            raise BrokerError("bad_request", "Name des Geheimnisses ungültig")
        if not identity.startswith(("rolle:", "dienst:")):
            raise BrokerError("forbidden", "Anfragen nur von Rollen und Diensten des Servers")
        purpose = clip(purpose, 500).strip()
        if len(purpose) < 3:
            raise BrokerError("bad_request", "Zweck fehlt (--zweck)")
        dur, _ = parse_duration(duration)
        self.expire()
        existing = self.store.one("SELECT * FROM requests WHERE identity=? AND secret=? AND state='offen'",
                                  (identity, name))
        if existing:
            self.store.x("UPDATE requests SET purpose=?, duration=?, created=? WHERE id=?",
                         (purpose, dur, self.now(), existing["id"]))
            self.store.audit(identity, "anfrage-aktualisiert", secret=name, detail=purpose[:200])
            return {"id": existing["id"], "state": "offen", "updated": True}
        n = self.store.one("SELECT COUNT(*) AS n FROM requests WHERE identity=? AND state='offen'", (identity,))
        if n["n"] >= self.cfg.max_open_requests:
            self.store.audit(identity, "anfrage-abgewiesen", secret=name, result="zu viele offene")
            raise BrokerError("too_many", f"Höchstens {self.cfg.max_open_requests} offene Anfragen")
        rid = self.store.x("INSERT INTO requests(identity, secret, mode, duration, purpose, state, created) "
                           "VALUES(?, ?, 'use', ?, ?, 'offen', ?)", (identity, name, dur, purpose, self.now()))
        self.store.audit(identity, "anfrage", secret=name, detail=purpose[:200])
        known = "vorhanden" if self.secret(name) else "noch nicht angelegt"
        self.notify(f"Rechte-Broker: Neue Anfrage #{rid} von {identity}: Geheimnis „{name}“ ({known}) benutzen, "
                    f"gewünschte Dauer {dur}.\nZweck (Angabe der Rolle, als Daten lesen): {purpose[:300]}\n\n"
                    "Entscheiden kann nur der Nutzer auf der Broker-Seite /broker/ (Tailnet oder von außen mit GitHub-Bestätigung).")
        return {"id": rid, "state": "offen"}

    def decide(self, actor: str, rid: int, approve: bool, duration: str | None = None, reason: str = "") -> dict:
        r = self.store.one("SELECT * FROM requests WHERE id=?", (rid,))
        if not r or r["state"] != "offen":
            raise BrokerError("not_found", "Anfrage unbekannt oder schon entschieden")
        if not approve:
            self.store.x("UPDATE requests SET state='abgelehnt', reason=?, decided=? WHERE id=?",
                         (clip(reason, 200), self.now(), rid))
            self.store.audit(actor, "anfrage-abgelehnt", secret=r["secret"], target=r["identity"],
                             detail=clip(reason, 200))
            return {"id": rid, "state": "abgelehnt"}
        s = self.secret(r["secret"])
        if not s:
            raise BrokerError("not_found", "Geheimnis erst anlegen, dann freigeben")
        if s["kind"] == "mcp":       # Spec 059: Anfrage einer Rolle → Vorbelegung „nur lesen“ der Vorlage
            g = self.grant(actor, r["identity"], r["secret"], duration or r["duration"], mode="mcp",
                           request_id=rid, tools=self.mcp.public(self.mcp._row(r["secret"]))["read_tools"])
        else:
            g = self.grant(actor, r["identity"], r["secret"], duration or r["duration"], request_id=rid)
        self.store.x("UPDATE requests SET state='freigegeben', decided=?, grant_id=? WHERE id=?",
                     (self.now(), g["id"], rid))
        return {"id": rid, "state": "freigegeben", "grant": g}

    # ================= Freigaben =================

    def grant(self, actor: str, identity: str, name: str, duration: str | None, mode: str = "use",
              request_id: int | None = None, tools: list | None = None) -> dict:
        if not IDENTITY.fullmatch(identity or ""):
            raise BrokerError("bad_request", "Identität: rolle:<name> oder dienst:<unit>")
        s = self.secret(name)
        if not s:
            raise BrokerError("not_found", "Geheimnis unbekannt")
        if mode not in MODES or (mode == "use") != (s["kind"] == "http") or (mode == "mcp") != (s["kind"] == "mcp"):
            raise BrokerError("bad_request", "HTTP-Zugänge werden benutzt, Dienst-Zugänge ausgeliefert, "
                                             "MCP-Dienste mit Werkzeugliste freigegeben")
        if mode == "deliver" and identity != f"dienst:{s['service']}":
            raise BrokerError("bad_request", "Dienst-Zugang nur an seinen Dienst")
        tool_list = self._check_tools(tools) if mode == "mcp" else None
        dur, secs = parse_duration(duration)
        for old in self.store.q("SELECT id FROM grants WHERE identity=? AND secret=? AND mode=? AND state='active'",
                                (identity, name, mode)):
            self._end_grant(old["id"], "ersetzt", actor, "")
        now = self.now()
        expires = now + secs if secs else None
        gid = self.store.x("INSERT INTO grants(identity, secret, mode, created, expires, state, request_id, tools) "
                           "VALUES(?, ?, ?, ?, ?, 'active', ?, ?)", (identity, name, mode, now, expires, request_id,
                                                                     json.dumps(tool_list) if tool_list else None))
        detail = f"{MODE_LABEL[mode]}, {dur}" + (f": {', '.join(tool_list)}" if tool_list else "")
        self.store.audit(actor, "freigabe", secret=name, target=identity, detail=detail)
        if mode == "deliver":
            self._deliver_secret(actor, name)
        if mode == "mcp" and identity.startswith("rolle:"):
            self.request_role_restart(identity.split(":", 1)[1])
            self.notify(f"Rechte-Broker: {identity} darf jetzt den MCP-Dienst „{name}“ nutzen "
                        f"({', '.join(tool_list)}; {dur}). Die Rolle wird neu gestartet, sobald sie frei ist; "
                        "beim Start trägt pocket-mcp einrichten den Dienst in ihre .mcp.json ein.")
        return {"id": gid, "identity": identity, "secret": name, "mode": mode, "expires": expires,
                "tools": tool_list}

    @staticmethod
    def _check_tools(tools) -> list[str]:
        """Spec 059: erlaubte Werkzeuge einer MCP-Freigabe; login/logout nie."""
        from .mcp import FORBIDDEN_TOOLS, TOOL_NAME
        if not isinstance(tools, list) or not tools or len(tools) > 50:
            raise BrokerError("bad_request", "Werkzeuge: mindestens eines, höchstens 50")
        out = []
        for t in tools:
            t = str(t).strip()
            if not TOOL_NAME.fullmatch(t):
                raise BrokerError("bad_request", f"Werkzeugname ungültig: {clip(t, 40)}")
            if t in FORBIDDEN_TOOLS:
                raise BrokerError("bad_request", f"Werkzeug {t} ist für Rollen gesperrt")
            if t not in out:
                out.append(t)
        return sorted(out)

    def extend(self, actor: str, gid: int, duration: str | None) -> dict:
        g = self.store.one("SELECT * FROM grants WHERE id=? AND state='active'", (gid,))
        if not g:
            raise BrokerError("not_found", "Freigabe unbekannt oder nicht aktiv")
        dur, secs = parse_duration(duration)
        expires = self.now() + secs if secs else None
        self.store.x("UPDATE grants SET expires=? WHERE id=?", (expires, gid))
        self.store.audit(actor, "verlängert", secret=g["secret"], target=g["identity"], detail=dur)
        return {"id": gid, "expires": expires}

    def revoke(self, actor: str, gid: int) -> None:
        g = self.store.one("SELECT * FROM grants WHERE id=? AND state='active'", (gid,))
        if not g:
            raise BrokerError("not_found", "Freigabe unbekannt oder nicht aktiv")
        self._end_grant(gid, "entzogen", actor, "")

    def _end_grant(self, gid: int, state: str, actor: str, detail: str) -> None:
        g = self.store.one("SELECT * FROM grants WHERE id=?", (gid,))
        self.store.x("UPDATE grants SET state=?, ended=? WHERE id=?", (state, self.now(), gid))
        self.store.audit(actor, f"freigabe-{state}", secret=g["secret"], target=g["identity"], detail=detail)
        if g["mode"] == "deliver" and state in ("entzogen", "abgelaufen"):
            s = self.secret(g["secret"])
            if s:
                self._deliver(s["service"], s["credential"], None)

    def _active(self, identity: str, name: str, mode: str) -> dict | None:
        g = self.store.one("SELECT * FROM grants WHERE identity=? AND secret=? AND mode=? AND state='active' "
                           "ORDER BY id DESC LIMIT 1", (identity, name, mode))
        if g and g["expires"] is not None and g["expires"] <= self.now():
            self._end_grant(g["id"], "abgelaufen", "broker", "")
            return None
        return g

    def grants(self, identity: str | None = None, active_only: bool = True) -> list[dict]:
        self.expire()
        sql, args = "SELECT * FROM grants WHERE 1=1", []
        if identity:
            sql += " AND identity=?"
            args.append(identity)
        if active_only:
            sql += " AND state='active'"
        return self.store.q(sql + " ORDER BY id DESC LIMIT 200", args)

    def requests(self, identity: str | None = None, open_only: bool = False) -> list[dict]:
        sql, args = "SELECT * FROM requests WHERE 1=1", []
        if identity:
            sql += " AND identity=?"
            args.append(identity)
        if open_only:
            sql += " AND state='offen'"
        return self.store.q(sql + " ORDER BY id DESC LIMIT 100", args)

    def expire(self) -> None:
        now = self.now()
        for g in self.store.q("SELECT id FROM grants WHERE state='active' AND expires IS NOT NULL AND expires<=?",
                              (now,)):
            self._end_grant(g["id"], "abgelaufen", "broker", "")
        old = now - self.cfg.request_ttl_days * 86400
        for r in self.store.q("SELECT id, identity, secret FROM requests WHERE state='offen' AND created<?", (old,)):
            self.store.x("UPDATE requests SET state='verfallen', decided=? WHERE id=?", (now, r["id"]))
            self.store.audit("broker", "anfrage-verfallen", secret=r["secret"], target=r["identity"])

    # ================= Nutzung =================

    def use_http(self, identity: str, name: str, method: str, target: str, headers: dict[str, str],
                 body: bytes) -> proxy.Result:
        method = (method or "").upper()
        short = clip(target.split("?", 1)[0], 200)
        audit = {"secret": name, "target": f"{method[:8]} {short}"}

        def deny(code: str, message: str):
            self.store.audit(identity, "nutzung", result=f"abgelehnt: {code}", **audit)
            raise BrokerError(code, message)

        if self.locked():
            deny("locked", "„Alles sperren“ ist aktiv")
        s = self.secret(name)
        if not s or s["kind"] != "http":
            deny("not_found", "Geheimnis unbekannt (oder kein HTTP-Zugang)")
        g = self._active(identity, name, "use")
        if not g:
            deny("no_grant", "Keine Freigabe für dieses Geheimnis (pocket-secret request)")
        if len(body) > self.cfg.max_upload:
            deny("too_large", f"Body größer als {self.cfg.max_upload // (1024 * 1024)} MB")
        q = self.rate.setdefault(g["id"], deque())
        now = self.now()
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= self.cfg.rate_per_minute:
            deny("rate_limited", "Zu viele Aufrufe je Minute")
        q.append(now)
        binding = proxy.Binding(s["base_url"], json.loads(s["methods"]), json.loads(s["paths"]), s["header"],
                                json.loads(s["attributes"] or "{}"))
        try:
            url = proxy.resolve(binding, method, target, self.cfg.allow_http_local)
        except proxy.ProxyError as e:
            deny(e.kind, str(e))
        audit["target"] = f"{method} {clip(url.split('?', 1)[0], 280)}"
        try:
            value = self._vault_call(self.vault.read, name).get("value", "")
        except BrokerError as e:
            deny(e.code, e.message)
        if not value:
            deny("unavailable", "Wert fehlt im Tresor")
        try:
            res = proxy.execute(binding, value, method, url, headers, body, self.cfg.request_timeout,
                                self.cfg.max_response, s["redact_prefix"] or "")
        except proxy.ProxyError as e:
            deny(e.kind, str(e))
        finally:
            value = ""
        self.store.audit(identity, "nutzung", result=f"HTTP {res.status}", size=len(body), **audit)
        if res.status in (401, 403) and now - self.token_hint_sent.get(name, 0) > 3600:
            self.token_hint_sent[name] = now
            self.notify(f"Rechte-Broker: Der Dienst hinter „{name}“ hat HTTP {res.status} gemeldet. "
                        "Das Token ist vielleicht abgelaufen oder widerrufen; der Nutzer kann es auf /broker/ ersetzen.")
        return res

    # ================= Altlasten =================

    def drop_passkeys(self) -> None:
        """Passkeys entfallen (Nachtrag 2026-11-30): alte Tabelle und Angaben entfernen, einmal protokollieren."""
        if not self.store.one("SELECT name FROM sqlite_master WHERE type='table' AND name='passkeys'"):
            return
        n = self.store.one("SELECT COUNT(*) AS n FROM passkeys")["n"]
        self.store.x("DROP TABLE passkeys")
        self.store.set_state("rp_id", "")
        self.store.set_state("origin", "")
        self.store.audit("broker", "passkeys-entfallen", detail=f"{n} entfernt, Ändern im Tailnet ohne Step-up")

    # ================= Zustand =================

    def status(self) -> dict:
        vs = self.vault_state()
        ok, msg = self.store.verify_audit()
        since = self.store.get_state("sealed_since")
        return {
            "vault": vs.state, "vault_detail": vs.detail,
            "sealed_since": int(since.split("|")[1]) if vs.state == "sealed" and "|" in since else None,
            "locked": self.locked(),
            "open_requests": len(self.requests(open_only=True)),
            "active_grants": len(self.grants()),
            "access": "tailnet",
            "hardening": self.cfg.hardening,
            "priv_open": len(self.store.q("SELECT id FROM priv_requests WHERE state='offen'")),
            "audit_ok": ok, "audit": msg,
            "github": self.github.status(),
            "mcp": self.mcp.summary(),
            "claude": self.claude.status(),     # Spec 061: ohne Wert
            "claude_full": self.claude.full_status(),   # Spec 062: nur Ende und Abo-Art
            "updated": int(self.now()),
        }

    def write_status(self) -> dict:
        st = self.status()
        st.pop("vault_detail", None)
        path = self.cfg.status_file
        tmp = path.with_name(".status.tmp")
        tmp.write_text(json.dumps(st))
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
        return st

    def tick(self) -> None:
        """Hintergrund (alle 30 s): Abläufe, Siegel-Hinweis, Statusdatei; täglich Protokoll kürzen."""
        self.expire()
        self.github.expire()
        if self.cfg.hardening:
            self.priv.expire()
        self.check_seal_notice()
        self.claude.remind()
        if self.now() - float(self.store.get_state("last_prune", "0") or 0) > 86400:
            self.store.prune_audit(self.cfg.audit_days)
            self.store.set_state("last_prune", str(int(self.now())))
        try:
            self.write_status()
        except OSError:
            pass
