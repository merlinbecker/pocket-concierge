"""Spec 062: volle Claude-Anmeldung (``claude auth login``) über den Broker, mit nachgebautem ``claude``."""
import json
import time

import pytest

from conftest import LOGIN
from pocket_broker import claudelogin
from pocket_broker.core import BrokerError
from test_claudelogin import everything, fake_claude, outbox, tailnet, ui  # noqa: F401  (Fixtures)

DAY = 86400
REFRESH = "sk-ant-ort01-FAKErefreshFAKErefresh0123456789"
ACCESS = "sk-ant-oat01-FAKEaccessFAKEaccess0123456789"
DEVICE = "FAKEtrustedDEVICEtoken0123456789"


def creds(now, **kw):
    o = {"accessToken": ACCESS, "refreshToken": REFRESH, "expiresAt": int(now * 1000) + 8 * 3600000,
         "refreshTokenExpiresAt": int(now * 1000) + 30 * DAY * 1000, "scopes": ["user:inference"],
         "subscriptionType": "max", "accountUuid": "00000000-0000-4000-8000-000000000001"}
    o.update(kw)
    return {"claudeAiOauth": o, "trustedDeviceToken": DEVICE}


# ---------------- Prüfung ----------------

def test_check_credentials_ok_and_rebuilt():
    now = time.time()
    out = claudelogin.check_credentials(json.dumps(creds(now)).encode(), now)
    assert set(out) == {"claudeAiOauth", "trustedDeviceToken"}
    assert out["claudeAiOauth"]["refreshToken"] == REFRESH


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d.update(ANTHROPIC_API_KEY="x"), "unerwartete Schlüssel"),
    (lambda d: d["claudeAiOauth"].update(extra=1), "unerwartete Felder"),
    (lambda d: d["claudeAiOauth"].pop("refreshToken"), "fehlt"),
    (lambda d: d["claudeAiOauth"].update(scopes=[]), "scopes"),
    (lambda d: d["claudeAiOauth"].update(expiresAt="morgen"), "expiresAt"),
    (lambda d: d["claudeAiOauth"].update(refreshTokenExpiresAt=1000), "unplausibel"),
    (lambda d: d["claudeAiOauth"].update(refreshToken="mit leer zeichen"), "refreshToken"),
    (lambda d: d.update(trustedDeviceToken=5), "trustedDeviceToken"),
])
def test_check_credentials_rejects(mutate, msg):
    now = time.time()
    d = creds(now)
    mutate(d)
    with pytest.raises(ValueError) as e:
        claudelogin.check_credentials(json.dumps(d).encode(), now)
    assert msg in str(e.value) and REFRESH not in str(e.value)


def test_check_credentials_bad_json_and_size():
    with pytest.raises(ValueError):
        claudelogin.check_credentials(b"{kaputt", time.time())
    with pytest.raises(ValueError):
        claudelogin.check_credentials(b" " * (claudelogin.CREDS_MAX + 1), time.time())


# ---------------- Anmeldevorgang ----------------

@pytest.fixture
def realtime(clock):
    """Das nachgebaute claude rechnet mit der echten Uhr."""
    clock.t = time.time()
    return clock


def test_full_login_success(broker, vault, fake_claude, realtime):  # noqa: F811
    v = broker.claude.start("tailnet:" + LOGIN, variant="login")
    assert v["state"] == "wartet-auf-code" and v["variant"] == "login"
    assert v["url"].startswith("https://claude.ai/oauth/authorize?")
    # zweiter Klick: derselbe Vorgang; andere Art: Konflikt
    assert broker.claude.start("tailnet:" + LOGIN, variant="login")["state"] == "wartet-auf-code"
    with pytest.raises(BrokerError) as e:
        broker.claude.start("tailnet:" + LOGIN)
    assert e.value.code == "conflict"
    broker.claude.submit_code("tailnet:" + LOGIN, "gut#state123")
    v = broker.claude.wait(20)
    assert v["state"] == "fertig", v
    mark = json.loads((broker.cfg.outbox / claudelogin.FULL).read_text())
    assert set(mark) == {"claudeAiOauth", "trustedDeviceToken"}
    assert mark["claudeAiOauth"]["refreshToken"] == REFRESH
    st = broker.claude.full_status()
    assert st["state"] == "gueltig" and st["subscription"] == "max" and 29 <= st["days"] <= 30
    # nichts im Tresor, temporäres HOME weg, Prozess weg
    assert "claude-anmeldung" not in vault.data and claudelogin.FULL not in vault.data
    assert list(broker.cfg.data_dir.glob("claude-anmeldung-*")) == []
    assert broker.claude.flow.pid == 0
    assert broker.claude.status()["state"] == "fehlt"         # Token (Spec 061) unberührt
    (broker.cfg.outbox / claudelogin.FULL).unlink()
    blob = everything(broker, json.dumps(broker.claude.view()), json.dumps(broker.status()))
    for secret in (REFRESH, ACCESS, DEVICE):
        assert secret.encode() not in blob
    assert broker.status()["claude_full"]["state"] == "gueltig"


def test_full_login_file_after_message(broker, fake_claude):  # noqa: F811
    broker.claude.start("nutzer", variant="login")
    broker.claude.submit_code("nutzer", "spaet#state123")
    assert broker.claude.wait(20)["state"] == "fertig"


def test_full_login_works_with_sealed_vault(broker, vault, fake_claude):  # noqa: F811
    vault.seal()
    assert broker.claude.start("nutzer", variant="login")["state"] == "wartet-auf-code"
    broker.claude.submit_code("nutzer", "gut#state123")
    assert broker.claude.wait(20)["state"] == "fertig"


@pytest.mark.parametrize("code,msg", [("extra#s1234567", "unerwartete Schlüssel"),
                                      ("abgelaufen#s1234567", "unplausibel"),
                                      ("falsch#s1234567", "Invalid code")])
def test_full_login_rejected(broker, fake_claude, code, msg):  # noqa: F811
    broker.claude.start("nutzer", variant="login")
    broker.claude.submit_code("nutzer", code)
    v = broker.claude.wait(20)
    assert v["state"] == "fehler" and msg in v["error"], v
    assert outbox(broker) == [] and broker.claude.full_status()["state"] == "fehlt"
    assert list(broker.cfg.data_dir.glob("claude-anmeldung-*")) == []
    assert "sk-ant" not in v["error"]


def test_full_login_args_and_env(broker, fake_claude, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-nie")
    log = tmp_path / "kind.log"
    wrapper = tmp_path / "w" / "9.9.9"
    wrapper.parent.mkdir()
    wrapper.write_text(f'#!/bin/bash\nexport FAKE_CLAUDE_LOG={log}\nexec {fake_claude / "2.1.10"} "$@"\n')
    wrapper.chmod(0o755)
    broker.cfg.claude_bin = str(wrapper.parent)
    assert broker.claude.start("nutzer", variant="login")["state"] == "wartet-auf-code"
    text = log.read_text()
    assert "args=auth login" in text and "ANTHROPIC" not in text
    with pytest.raises(BrokerError):
        broker.claude.start("nutzer", variant="boese")


def test_full_reminders(broker, clock):
    now = clock()
    broker.claude.set_full_login("nutzer", creds(now))
    notes = lambda: sorted(p.read_text() for p in broker.cfg.notify_dir.iterdir())   # noqa: E731
    broker.tick()
    assert notes() == []
    clock.advance(16 * DAY + 60)
    broker.tick()
    broker.tick()
    assert len(notes()) == 1 and "volle Claude-Anmeldung" in notes()[0] and "Remote Control" in notes()[0]
    clock.advance(11 * DAY)
    broker.tick()
    assert len(notes()) == 2
    clock.advance(3 * DAY)
    broker.tick()
    assert len(notes()) == 3 and broker.claude.full_status()["state"] == "abgelaufen"
    assert REFRESH not in "".join(notes())
    broker.claude.set_full_login("nutzer", creds(clock()))     # neue Anmeldung setzt zurück
    broker.tick()
    assert len(notes()) == 3 and broker.claude.full_status()["state"] == "gueltig"


# ---------------- Seite ----------------

def test_web_full_flow(ui, broker, fake_claude, realtime):  # noqa: F811
    r = tailnet(ui, "/broker/api/claude/anmeldung/start", {"art": "login"})
    assert r.json()["flow"]["variant"] == "login" and r.json()["flow"]["url"].startswith("https://claude.ai/")
    r = tailnet(ui, "/broker/api/claude/anmeldung/code", {"code": "gut#state123"})
    j = r.json()
    assert j["flow"]["state"] == "fertig" and j["full"]["state"] == "gueltig"
    assert REFRESH not in r.text and ACCESS not in r.text
    st = tailnet(ui, "/broker/api/state", method="GET").json()
    assert st["claude"]["full"]["state"] == "gueltig" and st["status"]["claude_full"]["subscription"] == "max"
    assert REFRESH not in json.dumps(st)


def test_web_static_has_full_button(ui):  # noqa: F811
    html = tailnet(ui, "/broker/", method="GET").text
    assert "claude-start-voll" in html and "Remote Control" in html
