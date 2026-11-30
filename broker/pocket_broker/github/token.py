"""Token-Quelle (A11): heute das PAT aus OpenBao, später austauschbar (GitHub App, Phase 7).

Das Token lebt nur im Speicher des Brokers, höchstens ``TTL`` Sekunden (FR-002), und wird bei Sperre,
Ersetzen oder Löschen sofort vergessen. Es verlässt den Broker nur in Richtung GitHub (``upstream``).
"""
import threading
import time

TOKEN_NAME = "github-pat"
TTL = 60.0
PREFIXES = ("github_pat_", "ghp_", "gho_", "ghu_", "ghs_", "ghr_")


def token_kind(value: str) -> str:
    if value.startswith("github_pat_"):
        return "fine-grained"
    if value.startswith("ghp_"):
        return "classic"
    if value.startswith(("ghs_", "ghu_")):
        return "app"
    return "unbekannt"


class PatSource:
    """Liest ``github-pat`` aus dem Tresor über den Broker (Siegel, Anmeldung, Fehler wie bei allen Geheimnissen)."""

    kind = "pat"

    def __init__(self, broker, now=time.monotonic):
        self.b = broker
        self.now = now
        self.lock = threading.Lock()
        self._value = ""
        self._at = 0.0

    def available(self) -> bool:
        return bool(self.b.secret(TOKEN_NAME))

    def get(self) -> str:
        """Token oder BrokerError (not_found, sealed, unavailable)."""
        from ..core import BrokerError
        with self.lock:
            if self._value and self.now() - self._at < TTL:
                return self._value
            self._value = ""
        if not self.available():
            raise BrokerError("not_found", "Kein GitHub-Zugang im Broker (Nutzer trägt ihn auf /broker/ ein)")
        value = self.b._vault_call(self.b.vault.read, TOKEN_NAME).get("value", "")
        if not value:
            raise BrokerError("unavailable", "GitHub-Zugang fehlt im Tresor")
        with self.lock:
            self._value, self._at = value, self.now()
        return value

    def forget(self) -> None:
        with self.lock:
            self._value, self._at = "", 0.0
