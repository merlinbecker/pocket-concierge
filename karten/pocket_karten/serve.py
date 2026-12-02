"""Start des Kartenverteilers: Rollen-Socket und Web-Socket (uvicorn), Hintergrund-Takt.

    python -m pocket_karten.serve

Rollen-Socket: Identität je Verbindung aus SO_PEERCRED + cgroup (``peer.py``) und im ASGI-Scope als
``pkk_peer``; Angaben des Aufrufers zählen nie. Web-Socket: für die Frontdoor (UI ``/karten/``); mit
``PKK_WEB_PEER`` (H1) nur Verbindungen dieser Identität.
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
import threading
import time

import uvicorn
from uvicorn.protocols.http.h11_impl import H11Protocol

from . import livesperre, peer
from .app import create_role_app, create_web_app
from .config import Config
from .core import Verteiler
from .picpak_adapter import FrameAdapter

log = logging.getLogger("pkk")
CLEANUP_EVERY = 15 * 60   # Nachtrag Spec 040: holt nach, was beim Anlegen geschützt war


def identity_protocol(identify=peer.from_socket, allowed: str = ""):
    """HTTP-Protokoll, das die Identität der Gegenseite je Verbindung in den Scope legt."""

    class WithPeer(H11Protocol):
        def connection_made(self, transport):
            super().connection_made(transport)
            try:
                who = identify(transport.get_extra_info("socket")).identity
            except Exception:  # noqa: BLE001
                who = "unbekannt"
            if allowed and who != allowed:
                log.warning("Web-Socket: Verbindung von %s abgewiesen (nur %s)", who, allowed)
                transport.close()
                return
            inner = self.app

            async def app(scope, receive, send):
                scope["pkk_peer"] = who
                return await inner(scope, receive, send)

            self.app = app

    return WithPeer


def unix_socket(path: str) -> socket.socket:
    livesperre.guard(path, "Socket")
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(path)
    os.chmod(path, 0o666)
    sock.listen(64)
    return sock


def background(v: Verteiler, frames: FrameAdapter, stop: threading.Event) -> None:
    last_cleanup = 0.0
    while not stop.is_set():
        try:
            frames.step()
            if time.time() - last_cleanup > CLEANUP_EVERY:
                v.cleanup()
                last_cleanup = time.time()
        except Exception:  # noqa: BLE001
            log.exception("Hintergrund-Takt gescheitert")
        stop.wait(1.0)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    os.umask(0o077)
    cfg = Config.from_env()
    cfg.role_socket.parent.mkdir(parents=True, exist_ok=True)
    v = Verteiler(cfg)
    v.store.audit("karten", "start", picpak=cfg.picpak_mode)
    frames = FrameAdapter(v)
    stop = threading.Event()
    threading.Thread(target=background, args=(v, frames, stop), name="takt", daemon=True).start()
    role_sock, web_sock = unix_socket(str(cfg.role_socket)), unix_socket(str(cfg.web_socket))
    common = {"access_log": False, "log_level": "warning", "proxy_headers": False, "server_header": False}
    role = uvicorn.Server(uvicorn.Config(create_role_app(v, frames=frames), http=identity_protocol(), **common))
    web = uvicorn.Server(uvicorn.Config(create_web_app(v), http=identity_protocol(allowed=cfg.web_peer), **common))
    log.info("Kartenverteiler läuft: Rollen %s, Web %s, PicPak %s", cfg.role_socket, cfg.web_socket, cfg.picpak_mode)

    async def run():
        await asyncio.gather(role.serve(sockets=[role_sock]), web.serve(sockets=[web_sock]))

    try:
        asyncio.run(run())
    finally:
        stop.set()


if __name__ == "__main__":
    main()
