"""Startet den Server mit einem privaten und optional einem öffentlichen Socket (Spec 008).

    PDC_HOST=127.0.0.1 PDC_PORT=8000 PDC_PUBLIC_PORT=8001 python serve.py

Privat: dahinter `tailscale serve` (Tailnet). Öffentlich: dahinter `tailscale funnel`; main.py erkennt
diesen Eingang am lokalen Port des Sockets und lässt dort nur die Web-UI zu. Ohne PDC_PUBLIC_PORT
gibt es keinen öffentlichen Socket. proxy_headers ist aus: main.py wertet X-Forwarded-For selbst aus.
"""
import os
import socket
import sys

import uvicorn


def bind(host: str, port: int) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.set_inheritable(True)
    return sock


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
    sockets = [bind(host, port)] + ([bind(host, public)] if public else [])
    config = uvicorn.Config("main:app", proxy_headers=False, access_log=False, server_header=False)
    uvicorn.Server(config).run(sockets=sockets)
    return 0


if __name__ == "__main__":
    sys.exit(main())
