"""Startet den Server mit einem privaten und optional einem öffentlichen Socket (Spec 008).

    PDC_HOST=127.0.0.1 PDC_PORT=8000 PDC_PUBLIC_PORT=8001 python serve.py

Privat: dahinter `tailscale serve` (Tailnet). Öffentlich: dahinter `tailscale funnel`; main.py erkennt
diesen Eingang am lokalen Port des Sockets und lässt dort nur die Web-UI zu. Ohne PDC_PUBLIC_PORT
gibt es keinen öffentlichen Socket. proxy_headers ist aus: main.py wertet X-Forwarded-For selbst aus.

Tailnet-Tür (Spec 065): Mit PDC_FRONTDOOR_SOCKET lauscht der Server zusätzlich an einem Unix-Socket nur für die
Frontdoor. Dort nimmt er nur Verbindungen der Identität PDC_FRONTDOOR_PEER an (SO_PEERCRED und cgroup, Standard
``dienst:pocket-frontdoor``) und markiert die Anfrage im Scope (``pdc_frontdoor``); main.py glaubt die
Tailscale-Identität dann nur noch dort, nie mehr über TCP.
"""
import logging
import os
import socket
import sys

import uvicorn
from uvicorn.protocols.http.h11_impl import H11Protocol

import peer

log = logging.getLogger("pdc")
FRONTDOOR_PEER = "dienst:pocket-frontdoor"


def bind(host: str, port: int) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.set_inheritable(True)
    return sock


def bind_unix(path: str) -> socket.socket:
    """Unix-Socket für die Frontdoor (Spec 065). Modus 0666: Wer verbinden darf, entscheidet die Identität."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(path)
    os.chmod(path, 0o666)
    sock.set_inheritable(True)
    return sock


def frontdoor_protocol(allowed: str, identify=peer.from_socket):
    """HTTP-Protokoll: Verbindungen am Unix-Socket nur von <allowed>, dann Scope ``pdc_frontdoor``; TCP unverändert."""

    class FromFrontdoor(H11Protocol):
        def connection_made(self, transport):
            super().connection_made(transport)
            sock = transport.get_extra_info("socket")
            if sock is None or sock.family != socket.AF_UNIX:
                return
            try:
                who = identify(sock).identity
            except Exception:  # noqa: BLE001
                who = "unbekannt"
            if who != allowed:
                log.warning("Socket der Frontdoor: Verbindung von %s abgewiesen (nur %s)", who, allowed)
                transport.close()
                return
            inner = self.app

            async def app(scope, receive, send):
                scope["pdc_frontdoor"] = True
                return await inner(scope, receive, send)

            self.app = app

    return FromFrontdoor


def main() -> int:
    host = os.environ.get("PDC_HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "::1", "localhost"):
        print("PDC_HOST muss 127.0.0.1 oder ::1 sein (Spec 008, FR-004).", file=sys.stderr)
        return 1
    port = int(os.environ.get("PDC_PORT", "8000"))
    public = int(os.environ.get("PDC_PUBLIC_PORT") or 0)
    if public == port:
        print("PDC_PUBLIC_PORT darf nicht gleich PDC_PORT sein.", file=sys.stderr)
        return 1
    fd_socket = os.environ.get("PDC_FRONTDOOR_SOCKET", "").strip()
    if fd_socket and not fd_socket.startswith("/"):
        print("PDC_FRONTDOOR_SOCKET muss ein absoluter Pfad sein (Spec 065).", file=sys.stderr)
        return 1
    sockets = [bind(host, port)] + ([bind(host, public)] if public else [])
    extra = {}
    if fd_socket:
        os.makedirs(os.path.dirname(fd_socket), exist_ok=True)
        sockets.append(bind_unix(fd_socket))
        extra["http"] = frontdoor_protocol(os.environ.get("PDC_FRONTDOOR_PEER", "").strip() or FRONTDOOR_PEER)
    config = uvicorn.Config("main:app", proxy_headers=False, access_log=False, server_header=False, **extra)
    uvicorn.Server(config).run(sockets=sockets)
    return 0


if __name__ == "__main__":
    sys.exit(main())
