"""Spec 065: Tailnet-Tür nicht fälschbar. Mit PDC_FRONTDOOR_SOCKET gilt die Tailscale-Identität nur über den
Unix-Socket der Frontdoor (serve.py prüft die Gegenseite), nie über TCP 127.0.0.1."""
import asyncio
import os
import socket
import threading
import time

import pytest
from conftest import LOGIN, TOKEN


def via_frontdoor(app):
    """ASGI-Hülle wie serve.frontdoor_protocol nach erfolgreicher Prüfung der Gegenseite."""
    async def wrapped(scope, receive, send):
        if scope["type"] == "http":
            scope = dict(scope, pdc_frontdoor=True)
        return await app(scope, receive, send)
    return wrapped


@pytest.fixture
def strict(server, tmp_path):
    main, client = server(PDC_FRONTDOOR_SOCKET=str(tmp_path / "frontdoor.sock"))
    return main, client


def test_without_switch_tcp_identity_still_counts(server):
    main, client = server()
    assert main.FRONTDOOR_SOCKET == ""
    assert client.get("/inbox").status_code == 200


def test_strict_tcp_identity_rejected(strict):
    main, client = strict
    # gefälschte Tailscale-Kopfzeile über TCP (jede Rolle könnte das): kein Tailnet
    assert client.get("/inbox").status_code == 403
    assert client.get("/concierge/api/inbox").status_code == 403
    r = client.get("/auth/check", headers={"X-PDC-Zone": "tailnet", "X-Original-URI": "/broker/",
                                           "X-Original-Method": "GET", "X-PDC-Site": "broker"})
    assert r.status_code in (401, 403)


def test_strict_frontdoor_socket_identity_counts(strict):
    from fastapi.testclient import TestClient
    main, _ = strict
    c = TestClient(via_frontdoor(main.app), client=("127.0.0.1", 50000))
    c.headers.update({"Tailscale-User-Login": LOGIN, "X-Token": TOKEN, "X-PDC-Zone": "tailnet"})
    assert c.get("/inbox").status_code == 200
    assert c.get("/concierge/api/inbox").status_code == 200
    assert c.get("/concierge/api/inbox", headers={"Tailscale-User-Login": "fremd@example.org"}).status_code == 403


def test_strict_frontdoor_socket_without_identity_unknown(strict):
    from fastapi.testclient import TestClient
    main, _ = strict
    c = TestClient(via_frontdoor(main.app), client=("127.0.0.1", 50000))
    assert c.get("/inbox", headers={"X-Token": TOKEN}).status_code == 403
    assert c.get("/health").status_code == 403          # über die Frontdoor nie die lokale Ausnahme


def test_strict_local_without_headers_unchanged(strict):
    from fastapi.testclient import TestClient
    main, _ = strict
    c = TestClient(main.app, client=("127.0.0.1", 50000))
    assert c.get("/health").status_code == 200           # pocket-status, pocket-card, Kartenverteiler
    assert c.get("/inbox", headers={"X-Token": TOKEN}).status_code == 403


def test_strict_public_port_unchanged(strict):
    from conftest import PUBLIC_URL
    from fastapi.testclient import TestClient
    main, _ = strict
    c = TestClient(main.app, base_url=PUBLIC_URL, client=("127.0.0.1", 50000))
    assert c.get("/inbox", headers={"Tailscale-User-Login": LOGIN, "X-Token": TOKEN}).status_code == 404


@pytest.mark.parametrize("scope,headers,expect", [
    ({"server": ("/run/x.sock", None), "pdc_frontdoor": True}, {b"tailscale-user-login": b"a"}, "tailnet"),
    ({"server": ("127.0.0.1", 8000), "client": ("127.0.0.1", 1)}, {b"tailscale-user-login": b"a"}, "unknown"),
    ({"server": ("127.0.0.1", 8000), "client": ("127.0.0.1", 1), "pdc_frontdoor": "ja"},
     {b"tailscale-user-login": b"a"}, "unknown"),                       # nur genau True zählt
    ({"server": ("/run/x.sock", None), "pdc_frontdoor": True},
     {b"tailscale-user-login": b"a", b"tailscale-funnel-request": b"?1"}, "public"),
    ({"server": ("/run/x.sock", None), "pdc_frontdoor": True}, {b"x-pdc-zone": b"public"}, "public"),
    ({"server": ("127.0.0.1", 8000), "client": ("127.0.0.1", 1)}, {}, "local"),
])
def test_entrance_of_strict(strict, scope, headers, expect):
    main, _ = strict
    assert main.entrance_of(scope, headers) == expect


# ---------- serve.py: Wächter am Socket der Frontdoor ----------

class Who:
    def __init__(self, identity):
        self.identity = identity


def _serve(tmp_path, identity):
    import uvicorn

    import serve

    async def app(scope, receive, send):
        body = b"frontdoor" if scope.get("pdc_frontdoor") is True else b"tcp"
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"%d" % len(body))]})
        await send({"type": "http.response.body", "body": body})

    path = str(tmp_path / "fd.sock")
    unix = serve.bind_unix(path)
    tcp = serve.bind("127.0.0.1", 0)
    port = tcp.getsockname()[1]
    who = {"id": identity}
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off",
                                           http=serve.frontdoor_protocol("dienst:pocket-frontdoor",
                                                                         identify=lambda s: Who(who["id"]))))
    t = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[tcp, unix])), daemon=True)
    t.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.02)
    return server, t, path, port, who


def _get_unix(path):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(3)
    s.connect(path)
    s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
    data = b""
    try:
        while chunk := s.recv(4096):
            data += chunk
    except OSError:
        pass
    s.close()
    return data


def test_serve_socket_only_frontdoor(tmp_path):
    import urllib.request
    server, t, path, port, who = _serve(tmp_path, "dienst:pocket-frontdoor")
    try:
        assert oct(os.stat(path).st_mode & 0o777) == "0o666"
        assert _get_unix(path).endswith(b"frontdoor")
        assert urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3).read() == b"tcp"
        for other in ("rolle:bauen", "nutzer:1000", "dienst:pocket-server", "unbekannt:0"):
            who["id"] = other
            assert _get_unix(path) == b"", other                 # Verbindung sofort geschlossen
        assert urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3).read() == b"tcp"
    finally:
        server.should_exit = True
        t.join(5)


def test_serve_rejects_relative_socket(monkeypatch):
    import serve
    monkeypatch.setenv("PDC_FRONTDOOR_SOCKET", "relativ.sock")
    monkeypatch.setenv("PDC_PORT", "1")
    monkeypatch.delenv("PDC_PUBLIC_PORT", raising=False)
    assert serve.main() == 1
