"""OpenBao über den Unix-Socket: Siegel, Einrichtung, AppRole und KV Version 2 unter ``pocket/``.

Die Klasse kennt keine Regeln (die stehen in ``core``). Fehlermeldungen enthalten nie Werte, Schlüssel
oder Tokens; der Unseal-Schlüssel und das Root-Token leben nur in lokalen Variablen eines Aufrufs.
"""
import json
import logging
import re

import httpx

log = logging.getLogger("pkb.vault")

MOUNT = "pocket"
POLICY = "pocket-broker"
APPROLE = "pocket-broker"
POLICY_HCL = (
    'path "pocket/data/*" { capabilities = ["create", "read", "update", "delete"] }\n'
    'path "pocket/metadata/*" { capabilities = ["read", "delete", "list"] }\n'
)
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


class VaultError(Exception):
    """Fehler im Gespräch mit OpenBao. ``kind``: unavailable | sealed | uninitialized | denied | failed."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


class OpenBao:
    def __init__(self, socket_path: str, timeout: float = 10.0, transport: httpx.BaseTransport | None = None):
        self.socket_path = socket_path
        self.timeout = timeout
        self.transport = transport
        self.token = ""          # Token des Brokers (AppRole), nur im Speicher

    # ---------- Grundlagen ----------

    def _client(self) -> httpx.Client:
        transport = self.transport or httpx.HTTPTransport(uds=self.socket_path)
        return httpx.Client(transport=transport, base_url="http://openbao", timeout=self.timeout,
                            follow_redirects=False)

    def _call(self, method: str, path: str, body: dict | None = None, token: str | None = None,
              ok=(200, 204)) -> dict:
        headers = {}
        tok = self.token if token is None else token
        if tok:
            headers["X-Vault-Token"] = tok
        try:
            with self._client() as c:
                r = c.request(method, "/v1/" + path, headers=headers,
                              content=json.dumps(body) if body is not None else None)
        except httpx.HTTPError:
            raise VaultError("unavailable", "OpenBao nicht erreichbar") from None
        if r.status_code in ok:
            try:
                return r.json() if r.content else {}
            except ValueError:
                return {}
        text = ""
        try:
            errs = r.json().get("errors") or []
            text = "; ".join(str(e) for e in errs)[:200]
        except (ValueError, AttributeError):
            pass
        if r.status_code == 503 and "sealed" in text.lower():
            raise VaultError("sealed", "Tresor versiegelt")
        if r.status_code == 503 and "not initialized" in text.lower():
            raise VaultError("uninitialized", "Tresor nicht eingerichtet")
        if r.status_code == 403:
            raise VaultError("denied", "OpenBao: keine Berechtigung")
        if r.status_code == 404:
            raise VaultError("missing", "OpenBao: nicht gefunden")
        if r.status_code == 400:
            raise VaultError("bad_request", "OpenBao: Anfrage abgelehnt")
        raise VaultError("failed", f"OpenBao: HTTP {r.status_code}")

    # ---------- Siegel ----------

    def status(self) -> dict:
        """{initialized, sealed, t, n, progress} oder VaultError(unavailable)."""
        data = self._call("GET", "sys/seal-status", token="")
        return {k: data.get(k) for k in ("initialized", "sealed", "t", "n", "progress")}

    def unseal(self, key: str) -> dict:
        """Reicht den Schlüssel unverändert an sys/unseal. Falscher Schlüssel → VaultError(failed)."""
        try:
            data = self._call("PUT", "sys/unseal", {"key": key}, token="")
        except VaultError as e:
            if e.kind == "bad_request":
                raise VaultError("bad_key", "Schlüssel falsch oder ungültig") from None
            raise
        return {k: data.get(k) for k in ("sealed", "t", "n", "progress")}

    # ---------- Einrichtung (einmal, mit Root-Token nur im Speicher) ----------

    def initialize(self, audit_file: str) -> tuple[str, dict]:
        """Init 1 von 1, entsiegeln, KV/Audit/AppRole einrichten, Root-Token widerrufen.

        Ergebnis: (Unseal-Schlüssel, {role_id, secret_id}). Der Aufrufer zeigt den Schlüssel genau einmal an.
        Scheitert ein Schritt nach dem Init, kommt der Schlüssel trotzdem zurück (``partial``-Fehler im dict).
        """
        data = self._call("PUT", "sys/init", {"secret_shares": 1, "secret_threshold": 1}, token="")
        key = (data.get("keys_base64") or [""])[0]
        root = data.get("root_token") or ""
        if not key or not root:
            raise VaultError("failed", "OpenBao: Init ohne Schlüssel oder Token")
        approle: dict = {}
        try:
            self.unseal(key)
            self._call("POST", f"sys/mounts/{MOUNT}", {"type": "kv", "options": {"version": "2"}}, token=root)
            if audit_file:
                try:
                    self._call("PUT", "sys/audit/file", {"type": "file", "options": {"file_path": audit_file}},
                               token=root)
                except VaultError as e:
                    log.warning("Audit-Gerät von OpenBao nicht aktiv: %s", e)
            self._call("POST", "sys/auth/approle", {"type": "approle"}, token=root)
            self._call("PUT", f"sys/policies/acl/{POLICY}", {"policy": POLICY_HCL}, token=root)
            self._call("POST", f"auth/approle/role/{APPROLE}", {
                "token_policies": [POLICY], "token_ttl": "1h", "token_max_ttl": "24h", "token_type": "service",
                "secret_id_ttl": "0", "secret_id_num_uses": 0}, token=root)
            role_id = self._call("GET", f"auth/approle/role/{APPROLE}/role-id", token=root)["data"]["role_id"]
            secret_id = self._call("POST", f"auth/approle/role/{APPROLE}/secret-id", {}, token=root)["data"]["secret_id"]
            approle = {"role_id": role_id, "secret_id": secret_id}
        except (VaultError, KeyError, TypeError) as e:
            approle = {"error": f"Einrichtung unvollständig: {e}"}
        finally:
            try:
                self._call("POST", "auth/token/revoke-self", {}, token=root)
            except VaultError:
                log.warning("Root-Token konnte nicht widerrufen werden")
            root = ""
        return key, approle

    # ---------- AppRole ----------

    def login(self, role_id: str, secret_id: str) -> None:
        data = self._call("POST", "auth/approle/login", {"role_id": role_id, "secret_id": secret_id}, token="")
        token = (data.get("auth") or {}).get("client_token") or ""
        if not token:
            raise VaultError("denied", "AppRole-Anmeldung ohne Token")
        self.token = token

    def logout(self) -> None:
        self.token = ""

    # ---------- KV v2 ----------

    def write(self, name: str, data: dict[str, str]) -> None:
        self._check(name)
        self._call("POST", f"{MOUNT}/data/{name}", {"data": data})

    def read(self, name: str) -> dict[str, str]:
        self._check(name)
        data = self._call("GET", f"{MOUNT}/data/{name}")
        return dict(((data.get("data") or {}).get("data") or {}))

    def delete(self, name: str) -> None:
        self._check(name)
        try:
            self._call("DELETE", f"{MOUNT}/metadata/{name}")
        except VaultError as e:
            if e.kind != "missing":
                raise

    @staticmethod
    def _check(name: str) -> None:
        if not NAME.fullmatch(name or ""):
            raise VaultError("failed", "ungültiger Name")
