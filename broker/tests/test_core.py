"""Regeln: Anfragen, Freigaben, Ablauf, Entziehen, Sperre, Nutzung, Siegel, Auslieferung, keine Lecks."""
import json
import logging

import httpx
import pytest

from pocket_broker import proxy
from pocket_broker.config import Config
from pocket_broker.core import BrokerError

from conftest import TOKEN, UNSEAL_KEY, files_text, http_secret

ROLE = "rolle:bauen"


@pytest.fixture
def upstream():
    calls = []

    def handler(req):
        calls.append(req)
        if req.headers.get("authorization") != f"Bearer {TOKEN}":
            return httpx.Response(401, text="nein")
        return httpx.Response(200, json={"ok": True, "echo": req.headers["authorization"]})

    proxy.TRANSPORT = httpx.MockTransport(handler)
    yield calls
    proxy.TRANSPORT = None


def notices(cfg):
    return [p.read_text() for p in sorted(cfg.notify_dir.glob("*.txt"))]


def use(broker, identity=ROLE, target="/api/push/v1/frames/{frame_id}/image"):
    return broker.use_http(identity, "bilderrahmen", "PUT", target, {"Content-Type": "image/png"}, b"PNG")


def test_request_grant_use_revoke(broker, cfg, upstream, clock):
    http_secret(broker)
    r = broker.create_request(ROLE, "bilderrahmen", "Tagesbild hochladen", "30d")
    assert r["state"] == "offen"
    assert any("Anfrage #" in n and ROLE in n for n in notices(cfg))
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "no_grant"
    out = broker.decide("nutzer", r["id"], True, "7d")
    assert out["grant"]["expires"] == clock() + 7 * 86400
    res = use(broker)
    assert res.status == 200 and TOKEN.encode() not in res.body
    assert len(upstream) == 1
    broker.revoke("nutzer", out["grant"]["id"])
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "no_grant"


def test_other_role_has_no_access(broker, upstream):
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1h")
    with pytest.raises(BrokerError) as e:
        use(broker, identity="rolle:wissen")
    assert e.value.code == "no_grant"


def test_grant_expires(broker, upstream, clock):
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1h")
    use(broker)
    clock.advance(3601)
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "no_grant"
    assert broker.store.audit_entries(event="freigabe-abgelaufen")


def test_deny_and_limits(broker, cfg):
    http_secret(broker)
    r = broker.create_request(ROLE, "bilderrahmen", "zweck", "1d")
    broker.decide("nutzer", r["id"], False, reason="nicht nötig")
    assert broker.requests(ROLE)[0]["state"] == "abgelehnt"
    again = broker.create_request(ROLE, "x-1", "zweck", "1d")
    assert broker.create_request(ROLE, "x-1", "neuer zweck", "1d") == {"id": again["id"], "state": "offen", "updated": True}
    for i in range(2, 11):
        broker.create_request(ROLE, f"x-{i}", "zweck", "1d")
    with pytest.raises(BrokerError) as e:
        broker.create_request(ROLE, "x-11", "zweck", "1d")
    assert e.value.code == "too_many"
    with pytest.raises(BrokerError):
        broker.create_request("nutzer:1000", "x", "zweck", "1d")


def test_requests_expire_after_seven_days(broker, clock):
    broker.create_request(ROLE, "neu", "zweck", "1d")
    clock.advance(8 * 86400)
    broker.expire()
    assert broker.requests(ROLE)[0]["state"] == "verfallen"


def test_lock_blocks_use(broker, upstream, cfg):
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    broker.set_lock("nutzer", True)
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "locked"
    broker.set_lock("nutzer", False)
    assert use(broker).status == 200


def test_binding_violation_sends_nothing(broker, upstream):
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    for target in ("https://evil.example/api/info", "/api/push/v1/frames/x/image", "/api/other"):
        with pytest.raises(BrokerError) as e:
            broker.use_http(ROLE, "bilderrahmen", "PUT", target, {}, b"")
        assert e.value.code == "binding"
    with pytest.raises(BrokerError):
        broker.use_http(ROLE, "bilderrahmen", "PUT", "/api/info", {"Authorization": "x"}, b"")
    assert upstream == []


def test_rate_limit(broker, upstream, cfg):
    cfg.rate_per_minute = 2
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    use(broker)
    use(broker)
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "rate_limited"


def test_upload_limit(broker, upstream, cfg):
    cfg.max_upload = 10
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    with pytest.raises(BrokerError) as e:
        broker.use_http(ROLE, "bilderrahmen", "PUT", "/api/info", {}, b"x" * 11)
    assert e.value.code == "too_large"


def test_delete_secret_ends_grants(broker, upstream):
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    broker.delete_secret("nutzer", "bilderrahmen")
    assert broker.grants() == []
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "not_found"


def test_replace_value_used_next_call(broker, vault, upstream):
    http_secret(broker, value="tok_ALT1234567890abcdef")
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    assert use(broker).status == 401
    http_secret(broker, replace=True)
    assert use(broker).status == 200
    http_secret(broker, value="", replace=True, methods=["PUT"])     # nur Bindung ändern, Wert bleibt
    assert vault.data["bilderrahmen"]["value"] == TOKEN


def test_secret_validation(broker):
    with pytest.raises(BrokerError):
        http_secret(broker, name="Bad Name")
    with pytest.raises(BrokerError):
        http_secret(broker, value="kurz")
    with pytest.raises(Exception):
        http_secret(broker, base="ftp://x")
    http_secret(broker)
    with pytest.raises(BrokerError) as e:
        http_secret(broker)
    assert e.value.code == "conflict"


def test_sealed_fails_fast_and_notifies_once(broker, vault, cfg, upstream):
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    vault.seal()
    for _ in range(3):
        with pytest.raises(BrokerError) as e:
            use(broker)
        assert e.value.code == "sealed" and e.value.status == 503
    broker.tick()
    sealed = [n for n in notices(cfg) if "versiegelt" in n]
    assert len(sealed) == 1 and "Broker entsperren" in sealed[0] and UNSEAL_KEY not in sealed[0]
    assert broker.status()["vault"] == "sealed"
    # Anfragen, Freigaben, Sperre und Protokoll gehen auch versiegelt
    broker.create_request("rolle:wissen", "bilderrahmen", "zweck", "1d")
    broker.set_lock("nutzer", True)
    broker.set_lock("nutzer", False)
    out = broker.unseal("nutzer", UNSEAL_KEY)
    assert out == {"sealed": False, "state": "ready"}
    assert any("entsperrt" in n for n in notices(cfg))
    assert use(broker).status == 200
    # neue Episode (z. B. Neu-Versiegeln) → wieder genau ein Hinweis
    vault.seal()
    broker.tick()
    broker.tick()
    assert len([n for n in notices(cfg) if "versiegelt" in n]) == 2


def test_new_boot_notifies_again(broker, vault, cfg):
    vault.seal()
    broker.tick()
    broker.boot = "anderer-boot"
    broker.tick()
    assert len([n for n in notices(cfg) if "versiegelt" in n]) == 2


def test_unavailable_and_uninitialized(broker, vault, upstream):
    http_secret(broker)
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    vault.up = False
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "unavailable"
    vault.up, vault.initialized = True, False
    with pytest.raises(BrokerError) as e:
        use(broker)
    assert e.value.code == "uninitialized"


def test_unseal_wrong_key_pause(broker, vault, cfg, clock):
    vault.seal()
    for _ in range(5):
        with pytest.raises(BrokerError) as e:
            broker.unseal("nutzer", "falsch-falsch-falsch")
        assert e.value.code == "bad_key"
    with pytest.raises(BrokerError) as e:
        broker.unseal("nutzer", UNSEAL_KEY)
    assert e.value.code == "paused"
    assert any("5 falsche Versuche" in n for n in notices(cfg))
    clock.advance(15 * 60 + 1)
    assert broker.unseal("nutzer", UNSEAL_KEY)["sealed"] is False


def test_initialize_returns_key_once_and_delivers_approle(cfg, vault, clock):
    from pocket_broker.core import Broker
    vault.initialized, vault.sealed = False, True
    b = Broker(cfg, vault=vault, now=clock)
    assert b.status()["vault"] == "uninitialized"
    key = b.initialize("nutzer")
    assert key == UNSEAL_KEY
    assert b.status()["vault"] == "ready"
    approle = json.loads((cfg.outbox / "pocket-broker--openbao-approle").read_text())
    assert approle == vault.approle
    with pytest.raises(BrokerError) as e:
        b.initialize("nutzer")
    assert e.value.code == "conflict"
    assert UNSEAL_KEY.encode() not in files_text(cfg.data_dir, cfg.run_dir)


def test_approle_from_credentials_dir(cfg, vault, clock, tmp_path):
    from pocket_broker.core import Broker
    creds = tmp_path / "creds"
    creds.mkdir()
    (creds / "pocket-broker.openbao-approle").write_text(json.dumps(vault.approle))
    cfg.credentials_dir = str(creds)
    b = Broker(cfg, vault=vault, now=clock)
    assert b.vault_state().state == "ready"
    cfg.credentials_dir = ""
    b2 = Broker(cfg, vault=vault, now=clock)
    vault.token = ""
    assert b2.vault_state().state == "no_login"


def test_service_secret_delivered_and_revoked(broker, cfg, vault):
    fields = {"PDC_GITHUB_CLIENT_ID": "Iv1.clientid", "PDC_GITHUB_CLIENT_SECRET": "cs_SECRET1234567890",
              "PDC_GITHUB_ALLOWED_ID": "12345"}
    s = broker.put_secret("nutzer", {"kind": "service", "name": "github-oauth", "service": "pocket-server",
                                     "credential": "github-oauth", "fields": fields})
    assert s["fields"] == sorted(fields) and "cs_SECRET" not in json.dumps(s)
    out = (cfg.outbox / "pocket-server--github-oauth").read_text()
    assert "PDC_GITHUB_CLIENT_SECRET=cs_SECRET1234567890" in out
    g = broker.grants("dienst:pocket-server")[0]
    assert g["mode"] == "deliver" and g["expires"] is None
    # Ersetzen liefert neu aus
    (cfg.outbox / "pocket-server--github-oauth").unlink()
    broker.put_secret("nutzer", {"kind": "service", "name": "github-oauth", "service": "pocket-server",
                                 "credential": "github-oauth", "fields": dict(fields, PDC_GITHUB_ALLOWED_ID="999"),
                                 "replace": True})
    assert "PDC_GITHUB_ALLOWED_ID=999" in (cfg.outbox / "pocket-server--github-oauth").read_text()
    broker.revoke("nutzer", g["id"])
    assert (cfg.outbox / "pocket-server--github-oauth.delete").exists()
    # nie an Rollen, nie an fremde Dienste
    with pytest.raises(BrokerError):
        broker.grant("nutzer", ROLE, "github-oauth", "1d", mode="deliver")
    with pytest.raises(BrokerError):
        broker.put_secret("nutzer", {"kind": "service", "name": "x", "service": "ssh", "credential": "x",
                                     "fields": {"A": "b"}})
    # Werte nicht in DB, Protokoll, Hinweisen
    db = broker.cfg.db_path.read_bytes() + files_text(cfg.notify_dir)
    assert b"cs_SECRET" not in db


def test_drive_service_secret_for_pocket_drived(broker, cfg):
    """Spec 057: Dienst-Zugang für pocket-drived; die ausgelieferte Datei liest pocket-drived so, wie sie ist."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "host" / "lib"))
    import pocket_drived
    token = ('{"access_token":"ya29.a0Af-xyz","token_type":"Bearer","refresh_token":"1//0g-refresh_ABC",'
             '"expiry":"2026-12-05T20:00:00.123+01:00"}')
    fields = {"TOKEN": token, "ROOT_FOLDER_ID": "1AbCdEfGhIjKlMnOpQrStUvWxYz012345",
              "CLIENT_ID": "123-abc.apps.googleusercontent.com", "CLIENT_SECRET": "GOCSPX-geheim_123"}
    with pytest.raises(BrokerError):     # erst Auslieferungsziel, wenn der Schalter an ist
        broker.put_secret("nutzer", {"kind": "service", "name": "google-drive", "service": "pocket-drived",
                                     "credential": "drive", "fields": fields})
    cfg.deliver_targets.append("pocket-drived")
    s = broker.put_secret("nutzer", {"kind": "service", "name": "google-drive", "service": "pocket-drived",
                                     "credential": "drive", "fields": fields})
    assert "refresh" not in json.dumps(s) and "GOCSPX" not in json.dumps(s)
    out = cfg.outbox / "pocket-drived--drive"
    cred = pocket_drived.read_credential(str(out))
    assert cred == {"token": token, "folder": fields["ROOT_FOLDER_ID"], "client_id": fields["CLIENT_ID"],
                    "client_secret": fields["CLIENT_SECRET"]}
    assert broker.grants("dienst:pocket-drived")[0]["mode"] == "deliver"
    assert b"refresh_ABC" not in broker.cfg.db_path.read_bytes()
    assert Config.from_env({"PKB_DELIVER_TARGETS": "pocket-server pocket-drived"}).deliver_targets == \
        ["pocket-server", "pocket-drived"]


def test_no_secret_in_db_logs_notices_or_answers(broker, cfg, upstream, caplog):
    caplog.set_level(logging.DEBUG)
    http_secret(broker)
    r = broker.create_request(ROLE, "bilderrahmen", "Tagesbild", "1d")
    broker.decide("nutzer", r["id"], True, "1d")
    res = use(broker)
    vault_seen = broker.vault.data["bilderrahmen"]["value"] == TOKEN
    assert vault_seen
    blob = files_text(cfg.data_dir, cfg.run_dir) + res.body + json.dumps(res.headers).encode()
    blob += json.dumps(broker.secrets()).encode() + json.dumps(broker.store.audit_entries()).encode()
    blob += caplog.text.encode()
    broker.write_status()
    blob += cfg.status_file.read_bytes()
    assert TOKEN.encode() not in blob
    assert broker.store.verify_audit()[0]
    events = [e["event"] for e in broker.store.audit_entries()]
    for ev in ("geheimnis-angelegt", "anfrage", "freigabe", "nutzung"):
        assert ev in events


def test_upstream_401_hint(broker, cfg, vault):
    http_secret(broker, value="tok_FALSCH1234567890abcdef")
    broker.grant("nutzer", ROLE, "bilderrahmen", "1d")
    proxy.TRANSPORT = httpx.MockTransport(lambda r: httpx.Response(401))
    try:
        assert use(broker).status == 401
        assert use(broker).status == 401
    finally:
        proxy.TRANSPORT = None
    assert len([n for n in notices(cfg) if "HTTP 401" in n]) == 1


def test_status_file_has_no_names(broker, cfg):
    http_secret(broker)
    st = broker.write_status()
    assert "bilderrahmen" not in cfg.status_file.read_text()
    assert st["vault"] == "ready" and st["audit_ok"]
