"""Start des Brokers: Rollen-Socket (Thread), Web-Socket (uvicorn), Hintergrundprüfung alle 30 s.

    python -m pocket_broker.serve

Beide Sockets liegen in ``/run/pocket-broker`` (RuntimeDirectory, 0755) mit Modus 0666; wer was darf,
entscheidet der Broker (Rollen-Socket: SO_PEERCRED; Web-Socket: Frontdoor-Kopfzeilen; von außen nur der Eigentümer, Spec 034). Mit Härtung
H1 (``PKB_HARDENING=1``) nimmt der Web-Socket nur Verbindungen aus der cgroup der Frontdoor an (``guarded_http``).
"""
import logging
import os
import socket
import threading

import uvicorn

from uvicorn.protocols.http.h11_impl import H11Protocol

from . import peer
from .config import Config
from .core import Broker
from .roleapi import make_server, serve_in_thread
from .web import create_app

log = logging.getLogger("pkb")


def background(broker: Broker, stop: threading.Event, interval: float = 30.0) -> None:
    while not stop.is_set():
        try:
            broker.tick()
        except Exception:
            log.exception("Hintergrundprüfung fehlgeschlagen")
        stop.wait(interval)


def guarded_http(allowed: str, identify=peer.from_socket):
    """HTTP-Protokoll von uvicorn, das Verbindungen fremder Prozesse sofort schließt (SO_PEERCRED + cgroup)."""

    class Guarded(H11Protocol):
        def connection_made(self, transport):
            super().connection_made(transport)
            try:
                who = identify(transport.get_extra_info("socket")).identity
            except Exception:
                who = "unbekannt"
            if who != allowed:
                log.warning("Web-Socket: Verbindung von %s abgewiesen (nur %s)", who, allowed)
                transport.close()

    return Guarded


def start_github(broker: Broker, cfg) -> list:
    """Spec 022: API-Eingang gh.sock und Git-Gateway auf 127.0.0.1 (``PKB_GITHUB=0`` schaltet beide ab).

    Beide nehmen nur Verbindungen bekannter Rollen und Dienste an; ohne Token im Broker antworten sie mit 503.
    Am Alltag ändert das nichts, solange die Rollen direkt mit GitHub sprechen (``pocket-github-mode``).
    """
    if not cfg.github:
        return []
    from .github import api
    servers = []
    try:
        srv = api.make_server(broker, str(cfg.gh_socket))
        api.serve_in_thread(srv)
        servers.append(srv)
    except OSError as e:
        log.error("gh.sock nicht gestartet: %s", e)
    try:
        from .github import gateway
        gw = gateway.make_server(broker, "127.0.0.1", cfg.git_port)
        gateway.serve_in_thread(gw)
        servers.append(gw)
    except (OSError, ImportError) as e:
        log.error("Git-Gateway nicht gestartet: %s", e)
    return servers


def web_socket(path: str) -> socket.socket:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(path)
    os.chmod(path, 0o666)
    sock.listen(64)
    return sock


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)   # keine URLs im Journal
    os.umask(0o077)
    cfg = Config.from_env()
    cfg.run_dir.mkdir(parents=True, exist_ok=True)
    broker = Broker(cfg)
    broker.store.audit("broker", "start", detail=f"Version {__import__('pocket_broker').__version__}"
                       + (", Härtung H1" if cfg.hardening else ""))
    broker.priv.recover()
    try:
        broker.mcp.apply_proposals(cfg.mcp_proposals)     # Spec 059: offene Anfragen aus der Konfiguration
    except Exception:
        log.exception("MCP: Vorschläge aus PKB_MCP_VORSCHLAG nicht angelegt")
    stop = threading.Event()
    role = make_server(broker, str(cfg.role_socket))
    serve_in_thread(role)
    extra_servers = start_github(broker, cfg)
    threading.Thread(target=background, args=(broker, stop), name="tick", daemon=True).start()
    sock = web_socket(str(cfg.web_socket))
    log.info("Broker läuft: Rollen %s, Web %s%s", cfg.role_socket, cfg.web_socket,
             f", GitHub {cfg.gh_socket} und 127.0.0.1:{cfg.git_port}" if cfg.github else "")
    try:
        extra = {"http": guarded_http(cfg.web_peer)} if cfg.web_peer else {}
        uvicorn.run(create_app(broker), fd=sock.fileno(), access_log=False, log_level="warning",
                    proxy_headers=False, server_header=False, **extra)
    finally:
        stop.set()
        role.shutdown()
        for srv in extra_servers:
            srv.shutdown()


if __name__ == "__main__":
    main()
