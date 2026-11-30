"""Verbindung zu GitHub: Ziel-URLs (in Tests auf eine lokale Attrappe umgelenkt) und httpx-Client ohne Umgebung."""
import base64

import httpx

API_HOST = "api.github.com"
UPLOAD_HOST = "uploads.github.com"
GIT_HOST = "github.com"
TOKEN_HOSTS = {API_HOST, UPLOAD_HOST}
# Ziele von Weiterleitungen (signierte URLs): nur GET/HEAD, nie mit Token (FR-032, research.md Abschnitt 12)
CONTENT_HOSTS = {"codeload.github.com", "objects.githubusercontent.com", "raw.githubusercontent.com",
                 "release-assets.githubusercontent.com", "github-releases.githubusercontent.com"}
CONTENT_SUFFIXES = (".actions.githubusercontent.com", ".blob.core.windows.net")

# In Tests durch httpx.MockTransport ersetzbar; None = echtes Netz. Git hat einen eigenen Transport, weil die
# Tests dort ein echtes ``git http-backend`` auf 127.0.0.1 nutzen.
TRANSPORT: httpx.BaseTransport | None = None
GIT_TRANSPORT: httpx.BaseTransport | None = None


def is_content_host(host: str) -> bool:
    return host in CONTENT_HOSTS or any(host.endswith(s) and len(host) > len(s) for s in CONTENT_SUFFIXES)


def base(cfg, host: str) -> str:
    """https://<host>, in Tests (nur mit PKB_ALLOW_HTTP_LOCAL) die Attrappe."""
    if cfg.allow_http_local and host in cfg.github_upstream:
        return cfg.github_upstream[host].rstrip("/")
    return f"https://{host}"


def client(timeout: float = 60.0, git: bool = False) -> httpx.Client:
    return httpx.Client(transport=GIT_TRANSPORT if git else TRANSPORT, timeout=timeout, follow_redirects=False,
                        trust_env=False)


def api_auth(token: str) -> str:
    return f"token {token}"


def git_auth(token: str) -> str:
    return "Basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()
