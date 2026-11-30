"""Ziel-Bindung, Kopfzeilen, Bereinigung und Ausführung (mit httpx.MockTransport, kein Netz)."""
import base64

import httpx
import pytest

from pocket_broker import proxy
from pocket_broker.proxy import Binding, ProxyError

from conftest import TOKEN

B = Binding("https://frame.example", ["PUT", "GET"], ["/api/push/v1/frames/{frame_id}/image", "/api/items/*"],
            "Authorization: Bearer {secret}", {"frame_id": "r1"})


def test_base_url_rules():
    assert proxy.check_base_url("https://Frame.Example/") == "https://frame.example"
    assert proxy.check_base_url("https://frame.example:8443/x/") == "https://frame.example:8443/x"
    for bad in ("http://frame.example", "ftp://x", "https://u:p@x", "https://x?a=1", "https:///p", "https://x/../y"):
        with pytest.raises(ProxyError):
            proxy.check_base_url(bad)
    assert proxy.check_base_url("http://127.0.0.1:8000", allow_http_local=True) == "http://127.0.0.1:8000"
    with pytest.raises(ProxyError):
        proxy.check_base_url("http://10.0.0.1", allow_http_local=True)


@pytest.mark.parametrize("target", [
    "/api/push/v1/frames/{frame_id}/image",
    "/api/push/v1/frames/r1/image",
    "https://frame.example/api/push/v1/frames/r1/image",
    "/api/items/abc",
])
def test_resolve_allowed(target):
    url = proxy.resolve(B, "PUT", target)
    assert url.startswith("https://frame.example/api/")


@pytest.mark.parametrize("method,target", [
    ("DELETE", "/api/push/v1/frames/r1/image"),                  # Methode nicht frei
    ("PUT", "/api/push/v1/frames/r2/image"),                     # andere Rahmen-ID
    ("PUT", "https://evil.example/api/push/v1/frames/r1/image"),  # fremder Host
    ("PUT", "http://frame.example/api/push/v1/frames/r1/image"),  # Schema
    ("PUT", "https://frame.example:444/api/items/a"),            # Port
    ("PUT", "/api/items/a/b"),                                    # * = ein Segment
    ("PUT", "/api/items/../push/v1/frames/r1/image"),            # Pfad-Trick
    ("PUT", "/api/items/%2e%2e"),
    ("PUT", "//evil.example/api/items/a"),
    ("PUT", "https://user@frame.example/api/items/a"),
])
def test_resolve_denied(method, target):
    with pytest.raises(ProxyError) as e:
        proxy.resolve(B, method, target)
    assert e.value.kind in ("binding", "bad_request")


def test_unknown_placeholder():
    with pytest.raises(ProxyError):
        proxy.resolve(B, "PUT", "/api/push/v1/frames/{other}/image")


def test_header_template():
    assert proxy.check_header_template("X-Api-Key: {secret}") == ("X-Api-Key", "{secret}")
    for bad in ("Authorization Bearer {secret}", "Authorization: Bearer", "Bad Name: {secret}"):
        with pytest.raises(ProxyError):
            proxy.check_header_template(bad)


def test_redaction_literal_encoded_and_prefix():
    pats = proxy.redaction_patterns([TOKEN])
    b64 = base64.b64encode(TOKEN.encode()).decode()
    other = "tok_ANDERESTOKEN987654"
    text = f"a {TOKEN} b {b64} c {other} d tok_"
    out = proxy.redact_text(text, pats)
    assert TOKEN not in out and b64 not in out and other not in out
    assert out.count(proxy.REDACTED) == 3 and out.endswith("d tok_")


def test_cut_partial():
    assert proxy.cut_partial(b"abc " + TOKEN[:10].encode(), TOKEN).endswith(proxy.REDACTED.encode())
    assert proxy.cut_partial(b"abc", TOKEN) == b"abc"


def run(handler, binding=B, headers=None, max_response=1000):
    proxy.TRANSPORT = httpx.MockTransport(handler)
    try:
        url = proxy.resolve(binding, "PUT", "/api/push/v1/frames/{frame_id}/image")
        return proxy.execute(binding, TOKEN, "PUT", url, headers or {}, b"PNG", 5, max_response)
    finally:
        proxy.TRANSPORT = None


def test_execute_sets_header_and_redacts_echo():
    seen = {}

    def handler(req):
        seen["auth"] = req.headers["authorization"]
        seen["body"] = req.content
        return httpx.Response(200, headers={"X-Echo": TOKEN, "Set-Cookie": "a=b"}, text=f"echo {TOKEN}")

    res = run(handler)
    assert seen == {"auth": f"Bearer {TOKEN}", "body": b"PNG"}
    assert res.status == 200 and TOKEN.encode() not in res.body
    assert all(TOKEN not in v for v in res.headers.values()) and "set-cookie" not in res.headers


def test_no_redirects_followed():
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(302, headers={"Location": "https://evil.example/steal"})

    res = run(handler)
    assert res.status == 302 and len(calls) == 1


@pytest.mark.parametrize("name", ["Authorization", "cookie", "Host", "Proxy-Authorization", "Content-Length"])
def test_forbidden_role_headers(name):
    with pytest.raises(ProxyError) as e:
        run(lambda r: httpx.Response(200), headers={name: "x"})
    assert e.value.kind == "binding"


def test_response_truncated():
    res = run(lambda r: httpx.Response(200, content=b"x" * 5000), max_response=1000)
    assert res.truncated and len(res.body) == 1000 and res.upstream_size >= 1000


def test_upstream_error_without_token():
    def handler(req):
        raise httpx.ConnectError(f"boom {TOKEN}")
    with pytest.raises(ProxyError) as e:
        run(handler)
    assert e.value.kind == "upstream" and TOKEN not in str(e.value)
