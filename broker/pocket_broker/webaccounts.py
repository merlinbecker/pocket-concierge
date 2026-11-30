"""GitHub-Konten mit Zugang zur Webseite (Spec 017): Liste, Auflösen, Änderungen, Übernahme, Auslieferung.

Die Liste ist kein Geheimnis und liegt in der Broker-SQLite (``web_accounts``). Jede Änderung steht im Protokoll,
geht als Hinweis an den Concierge und wird als Credential-Datei ``github-accounts`` (JSON) an pocket-server
ausgeliefert, der sie bei Änderung ohne Neustart neu liest (``server/ghauth.py``, ``AccountsFile``).

Regeln: numerische Konto-ID entscheidet (Login nur Anzeige); genau ein Eigentümer, immer mit allen Seiten, nicht
entfernbar, übertragbar; das erste Konto wird Eigentümer; das letzte Konto bleibt; Seiten „alle“ (``*``) oder
eine Auswahl, nie ``broker`` (``/broker/`` gehört nur dem Eigentümer, und öffentlich gibt es die Seite nicht).
Übernahme: Ist die Liste leer und gibt es den Dienst-Zugang ``github-oauth`` mit ``PDC_GITHUB_ALLOWED_ID``, wird
diese ID (bei entsperrtem Tresor) als Eigentümer übernommen.
"""
import json
import re
from pathlib import Path

import httpx

from .core import BrokerError
from .store import clip

SERVICE = "pocket-server"
CREDENTIAL = "github-accounts"
LEGACY_CREDENTIAL = "github-oauth"
LEGACY_FIELD = "PDC_GITHUB_ALLOWED_ID"
MAX_ACCOUNTS = 50
MAX_SITES = 50
OWNER_ONLY = "broker"
SITE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?")
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
API = "https://api.github.com"

# In Tests durch httpx.MockTransport ersetzt; None = echtes Netz.
TRANSPORT: httpx.BaseTransport | None = None


def clean_sites(value):
    """'*' oder Liste gültiger Seitennamen (ohne Doppelte, ohne broker)."""
    if value in ("*", None, "alle"):
        return "*"
    if isinstance(value, str):
        value = [v for v in re.split(r"[,\s]+", value) if v]
    if not isinstance(value, list) or len(value) > MAX_SITES:
        raise BrokerError("bad_request", "Seiten: „*“ oder eine Liste von Namen")
    out = []
    for v in value:
        v = str(v).strip().lower().strip("/")
        if v == OWNER_ONLY:
            raise BrokerError("bad_request", "/broker/ gehört nur dem Eigentümer und lässt sich nicht freigeben")
        if not SITE.fullmatch(v):
            raise BrokerError("bad_request", f"Seitenname ungültig: {clip(v, 40)}")
        if v not in out:
            out.append(v)
    if not out:
        raise BrokerError("bad_request", "Mindestens eine Seite oder „alle“")
    return out


def account_id(value) -> int:
    if isinstance(value, bool):
        raise BrokerError("bad_request", "Konto-ID: positive Zahl")
    try:
        n = int(str(value).strip())
    except ValueError:
        raise BrokerError("bad_request", "Konto-ID: positive Zahl") from None
    if n <= 0 or n > 2 ** 53:
        raise BrokerError("bad_request", "Konto-ID: positive Zahl")
    return n


class WebAccounts:
    def __init__(self, broker):
        self.b = broker
        self.store = broker.store

    # ---------- Lesen ----------

    @staticmethod
    def _public(row: dict) -> dict:
        sites = row["sites"]
        return {"id": row["id"], "login": row["login"] or "", "owner": bool(row["owner"]),
                "sites": "*" if sites == "*" else json.loads(sites or "[]"),
                "created": row["created"], "updated": row["updated"]}

    def accounts(self) -> list[dict]:
        rows = self.store.q("SELECT * FROM web_accounts ORDER BY owner DESC, created, id")
        if not rows:
            self.migrate()
            rows = self.store.q("SELECT * FROM web_accounts ORDER BY owner DESC, created, id")
        return [self._public(r) for r in rows]

    def get(self, aid: int) -> dict | None:
        row = self.store.one("SELECT * FROM web_accounts WHERE id=?", (aid,))
        return self._public(row) if row else None

    def known_sites(self) -> list[str]:
        """Seitennamen der Frontdoor (sites.json) und concierge, ohne broker; für die Auswahl auf der Seite."""
        names = ["concierge"]
        try:
            data = json.loads(Path(self.b.cfg.sites_file).read_text(encoding="utf-8"))
            for s in data.get("sites", []) if isinstance(data, dict) else []:
                n = str(s.get("name", "")) if isinstance(s, dict) else ""
                if SITE.fullmatch(n) and n != OWNER_ONLY and n not in names:
                    names.append(n)
        except (OSError, ValueError):
            pass
        return names

    def legacy_present(self) -> bool:
        return bool(self.store.one("SELECT name FROM secrets WHERE kind='service' AND service=? AND credential=?",
                                   (SERVICE, LEGACY_CREDENTIAL)))

    # ---------- Auflösen ----------

    def resolve(self, query) -> dict:
        """Login oder ID über die öffentliche GitHub-API auflösen (ohne Token). Gespeichert wird nur, was der
        Nutzer danach hinzufügt."""
        q = str(query or "").strip().lstrip("@")
        if q.isdigit():
            url = f"{API}/user/{account_id(q)}"
        elif LOGIN.fullmatch(q):
            url = f"{API}/users/{q}"
        else:
            raise BrokerError("bad_request", "GitHub-Login oder Konto-ID eingeben")
        try:
            with httpx.Client(transport=TRANSPORT, timeout=10.0, follow_redirects=False,
                              headers={"User-Agent": "pocket-concierge", "Accept": "application/vnd.github+json"}) as c:
                r = c.get(url)
        except httpx.HTTPError:
            raise BrokerError("upstream", "GitHub nicht erreichbar") from None
        if r.status_code == 404:
            raise BrokerError("not_found", "Konto bei GitHub nicht gefunden")
        if r.status_code in (403, 429):
            raise BrokerError("rate_limited", "GitHub-Ratenlimit erreicht, später erneut oder die ID direkt eingeben")
        try:
            data = r.json() if r.status_code == 200 else None
        except ValueError:
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("id"), int) or isinstance(data.get("id"), bool):
            raise BrokerError("upstream", f"Unerwartete Antwort von GitHub (HTTP {r.status_code})")
        login = str(data.get("login") or "")
        return {"id": data["id"], "login": login if LOGIN.fullmatch(login) else ""}

    # ---------- Ändern ----------

    def _check_target(self) -> None:
        if SERVICE not in self.b.cfg.deliver_targets:
            raise BrokerError("forbidden", f"{SERVICE} ist kein Auslieferungsziel (PKB_DELIVER_TARGETS)")

    def add(self, actor: str, aid, login="", sites="*") -> dict:
        self._check_target()
        aid = account_id(aid)
        login = str(login or "").strip().lstrip("@")
        if login and not LOGIN.fullmatch(login):
            raise BrokerError("bad_request", "Login ungültig")
        sites = clean_sites(sites)
        with self.b.lock:
            current = self.accounts()
            if any(a["id"] == aid for a in current):
                raise BrokerError("conflict", "Dieses Konto steht schon in der Liste")
            if len(current) >= MAX_ACCOUNTS:
                raise BrokerError("too_many", f"Höchstens {MAX_ACCOUNTS} Konten")
            owner = not current
            now = self.b.now()
            self.store.x("INSERT INTO web_accounts(id, login, owner, sites, created, updated) VALUES(?,?,?,?,?,?)",
                         (aid, login, int(owner), "*" if owner or sites == "*" else json.dumps(sites), now, now))
            self._deliver()
        self.store.audit(actor, "webkonto-hinzugefügt", target=f"github:{aid}",
                         detail=f"{login or '-'}, {'Eigentümer, ' if owner else ''}Seiten {self._label(sites, owner)}")
        self.b.notify(f"Rechte-Broker: GitHub-Konto {login or aid} (ID {aid}) hat jetzt Zugang zur Webseite "
                      f"(Seiten {self._label(sites, owner)}), eingetragen von {actor}.")
        return self.get(aid)

    def remove(self, actor: str, aid) -> None:
        aid = account_id(aid)
        with self.b.lock:
            current = self.accounts()
            acc = next((a for a in current if a["id"] == aid), None)
            if not acc:
                raise BrokerError("not_found", "Konto nicht in der Liste")
            if len(current) <= 1:
                raise BrokerError("bad_request", "Mindestens ein Konto muss bleiben (sonst sperrst du dich aus)")
            if acc["owner"]:
                raise BrokerError("bad_request", "Den Eigentümer erst auf ein anderes Konto übertragen")
            self._check_target()
            self.store.x("DELETE FROM web_accounts WHERE id=?", (aid,))
            self._deliver()
        self.store.audit(actor, "webkonto-entfernt", target=f"github:{aid}", detail=acc["login"] or "-")
        self.b.notify(f"Rechte-Broker: GitHub-Konto {acc['login'] or aid} (ID {aid}) hat keinen Zugang zur Webseite "
                      f"mehr; seine Sitzungen enden. Entfernt von {actor}.")

    def set_sites(self, actor: str, aid, sites) -> dict:
        aid = account_id(aid)
        sites = clean_sites(sites)
        with self.b.lock:
            acc = self.get(aid)
            if not acc:
                raise BrokerError("not_found", "Konto nicht in der Liste")
            if acc["owner"] and sites != "*":
                raise BrokerError("bad_request", "Der Eigentümer hat immer alle Seiten")
            self._check_target()
            self.store.x("UPDATE web_accounts SET sites=?, updated=? WHERE id=?",
                         ("*" if sites == "*" else json.dumps(sites), self.b.now(), aid))
            self._deliver()
        self.store.audit(actor, "webkonto-seiten", target=f"github:{aid}", detail=self._label(sites, False))
        return self.get(aid)

    def set_owner(self, actor: str, aid) -> dict:
        aid = account_id(aid)
        with self.b.lock:
            acc = self.get(aid)
            if not acc:
                raise BrokerError("not_found", "Konto nicht in der Liste")
            if acc["owner"]:
                return acc
            self._check_target()
            now = self.b.now()
            self.store.x("UPDATE web_accounts SET owner=0, updated=? WHERE owner=1", (now,))
            self.store.x("UPDATE web_accounts SET owner=1, sites='*', updated=? WHERE id=?", (now, aid))
            self._deliver()
        self.store.audit(actor, "webkonto-eigentümer", target=f"github:{aid}", detail=acc["login"] or "-")
        self.b.notify(f"Rechte-Broker: Eigentümer der Webseite ist jetzt das GitHub-Konto {acc['login'] or aid} "
                      f"(ID {aid}); nur es darf öffentlich nach /broker/ (gesetzt von {actor}).")
        return self.get(aid)

    # ---------- Übernahme und Auslieferung ----------

    def migrate(self) -> bool:
        """Leere Liste + Dienst-Zugang github-oauth mit PDC_GITHUB_ALLOWED_ID: ID als Eigentümer übernehmen.
        Braucht einen entsperrten Tresor; sonst später erneut (beim nächsten Anzeigen)."""
        if self.store.one("SELECT id FROM web_accounts LIMIT 1"):
            return False
        s = self.store.one("SELECT name FROM secrets WHERE kind='service' AND service=? AND credential=?",
                           (SERVICE, LEGACY_CREDENTIAL))
        if not s or SERVICE not in self.b.cfg.deliver_targets:
            return False
        try:
            fields = self.b._vault_call(self.b.vault.read, s["name"])
        except BrokerError:
            return False
        value = str(fields.get(LEGACY_FIELD, "")).strip()
        fields.clear()
        if not value.isdigit() or int(value) <= 0:
            return False
        aid, now = int(value), self.b.now()
        with self.b.lock:
            if self.store.one("SELECT id FROM web_accounts LIMIT 1"):
                return False
            self.store.x("INSERT INTO web_accounts(id, login, owner, sites, created, updated) VALUES(?,?,1,'*',?,?)",
                         (aid, "", now, now))
            self._deliver()
        self.store.audit("broker", "webkonto-übernommen", target=f"github:{aid}",
                         detail=f"aus {LEGACY_FIELD} (Eigentümer, alle Seiten)")
        return True

    def _deliver(self) -> None:
        rows = self.store.q("SELECT * FROM web_accounts ORDER BY owner DESC, created, id")
        if not rows:
            self.b._deliver(SERVICE, CREDENTIAL, None)
            return
        doc = {"version": 1, "updated": int(self.b.now()),
               "accounts": [{"id": r["id"], "login": r["login"] or "", "owner": bool(r["owner"]),
                             "sites": "*" if r["sites"] == "*" else json.loads(r["sites"])} for r in rows]}
        self.b._deliver(SERVICE, CREDENTIAL, (json.dumps(doc, ensure_ascii=False) + "\n").encode())

    @staticmethod
    def _label(sites, owner: bool) -> str:
        return "alle" if owner or sites == "*" else ", ".join(sites)
