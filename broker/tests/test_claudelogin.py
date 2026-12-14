"""Spec 061: Claude-Anmeldung im Broker (Tresor, Spool-Marke, Erinnerungen, Status, „Claude neu anmelden“)."""
import json
import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import HOST, LOGIN, files_text
from pocket_broker import claudelogin
from pocket_broker.core import BrokerError
from pocket_broker.web import create_app

FAKE = Path(__file__).resolve().parent / "fake_claude.sh"
TOKEN = "sk-ant-oat01-HANDhandHAND0123456789_eingetragenesTokenAusSetupToken-xyz"
FLOW_TOKEN = ("sk-ant-oat01-FAKEfakeFAKEfake0123456789_abcdefghijklmnopqrstuvwxyz-"
              "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789AA")
DAY = 86400


def outbox(broker):
    return sorted(p.name for p in broker.cfg.outbox.iterdir())


def everything(broker, *extra) -> bytes:
    """Alles, was der Broker außerhalb des Tresors hinterlässt: Datenbank, Hinweise, Statusdatei."""
    broker.write_status()
    data = files_text(broker.cfg.notify_dir, broker.cfg.run_dir)
    data += broker.cfg.db_path.read_bytes()
    for p in broker.cfg.data_dir.glob("broker.db*"):
        data += p.read_bytes()
    return data + b"".join(x if isinstance(x, bytes) else x.encode() for x in extra)


# ---------------- Verwaltung ----------------

def test_set_token_vault_spool_status(broker, vault, clock):
    st = broker.claude.set_token("tailnet:" + LOGIN, TOKEN)
    assert vault.data["claude-anmeldung"] == {"value": TOKEN}
    assert (broker.cfg.outbox / "claude-anmeldung").read_text() == TOKEN
    assert st["state"] == "gueltig" and st["source"] == "eingetragen"
    assert st["expires"] == int(clock() + 365 * DAY)
    ev = broker.store.audit_entries(10, "", "", "")
    assert ev[0]["event"] == "claude-anmeldung-eingetragen"
    # der Wert steht nirgends außer im Tresor und in der Spool-Marke für root
    (broker.cfg.outbox / "claude-anmeldung").unlink()
    assert TOKEN.encode() not in everything(broker, json.dumps(broker.status()))
    assert broker.status()["claude"]["state"] == "gueltig"


def test_replace_and_expiry_date(broker, clock):
    broker.claude.set_token("nutzer", TOKEN)
    st = broker.claude.set_token("nutzer", "CLAUDE_CODE_OAUTH_TOKEN=" + TOKEN + "2", "2027-12-01")
    assert st["expires"] > clock() and broker.store.audit_entries(1, "", "", "")[0]["event"] == "claude-anmeldung-ersetzt"
    st = broker.claude.set_expires("nutzer", "2027-06-30")
    assert claudelogin.ClaudeLogin._day(st["expires"]) == "2027-06-30"
    assert broker.vault.data["claude-anmeldung"]["value"] == TOKEN + "2"     # Wert bleibt
    for bad in ("gestern", "2020-01-01", "2099-01-01"):
        with pytest.raises(BrokerError):
            broker.claude.set_expires("nutzer", bad)


@pytest.mark.parametrize("value", ["", "kurz", "sk-ant-api03-" + "a" * 40, "mit leerzeichen " + "a" * 30,
                                   "a" * 30 + "\nANTHROPIC_API_KEY=x"])
def test_bad_tokens_rejected(broker, value):
    with pytest.raises(BrokerError) as e:
        broker.claude.set_token("nutzer", value)
    assert e.value.code == "bad_request"
    assert not broker.cfg.outbox.joinpath("claude-anmeldung").exists()


def test_sealed_no_file(broker, vault):
    vault.seal()
    with pytest.raises(BrokerError) as e:
        broker.claude.set_token("nutzer", TOKEN)
    assert e.value.code == "sealed"
    assert outbox(broker) == []
    assert broker.claude.status()["state"] == "fehlt"


def test_delete(broker, vault):
    with pytest.raises(BrokerError):
        broker.claude.delete("nutzer")
    broker.claude.set_token("nutzer", TOKEN)
    broker.claude.delete("nutzer")
    assert "claude-anmeldung" not in vault.data
    assert "claude-anmeldung.delete" in outbox(broker)
    assert broker.claude.status()["state"] == "fehlt"


def test_reserved_name(broker):
    with pytest.raises(BrokerError):
        broker.put_secret("nutzer", {"kind": "http", "name": "claude-anmeldung", "value": "x" * 20,
                                     "base_url": "http://127.0.0.1:9", "methods": ["GET"], "paths": ["/"]})


def test_reminders_once_per_stage(broker, clock):
    broker.claude.set_token("nutzer", TOKEN, "")
    notes = lambda: sorted(p.read_text() for p in broker.cfg.notify_dir.iterdir())   # noqa: E731
    broker.tick()
    assert notes() == []
    clock.advance(365 * DAY - 14 * DAY + 60)
    broker.tick()
    broker.tick()
    assert len(notes()) == 1 and "läuft am" in notes()[0] and "Claude neu anmelden" in notes()[0]
    assert broker.claude.status()["state"] == "bald"
    clock.advance(11 * DAY)
    broker.tick()
    assert len(notes()) == 2
    clock.advance(3 * DAY)
    broker.tick()
    broker.tick()
    assert len(notes()) == 3 and any("abgelaufen" in n for n in notes())
    assert broker.claude.status()["state"] == "abgelaufen"
    assert TOKEN not in "".join(notes())
    # neues Datum setzt die Stufen zurück
    broker.claude.set_expires("nutzer", claudelogin.ClaudeLogin._day(clock() + 100 * DAY))
    broker.tick()
    assert len(notes()) == 3 and broker.claude.status()["state"] == "gueltig"


def test_status_file_has_claude_without_value(broker):
    broker.claude.set_token("nutzer", TOKEN)
    st = json.loads(json.dumps(broker.write_status()))
    assert st["claude"]["state"] == "gueltig"
    assert TOKEN not in broker.cfg.status_file.read_text()


# ---------------- Anmeldevorgang mit nachgebautem claude ----------------

@pytest.fixture
def fake_claude(broker, tmp_path, monkeypatch):
    versions = tmp_path / "versions"
    versions.mkdir()
    for v in ("2.1.9", "2.1.10"):
        shutil.copy(FAKE, versions / v)
        (versions / v).chmod(0o755)
    (versions / "2.1.10.tmp").write_text("x")
    broker.cfg.claude_bin = str(versions)
    log = tmp_path / "fake.log"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))      # erreicht das Kind nicht: Umgebung ist schlank
    yield versions
    broker.claude.cancel("test")


def test_resolve_bin(tmp_path, fake_claude):
    assert claudelogin.resolve_bin(str(fake_claude)).endswith("/2.1.10")
    assert claudelogin.resolve_bin(str(fake_claude / "2.1.9")).endswith("/2.1.9")
    assert claudelogin.resolve_bin("") == ""
    assert claudelogin.resolve_bin(str(tmp_path / "fehlt")) == ""


def test_flow_success(broker, vault, fake_claude):
    v = broker.claude.start("tailnet:" + LOGIN)
    assert v["state"] == "wartet-auf-code"
    assert v["url"] == "https://claude.ai/oauth/authorize?Xy12AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
    homes = list(broker.cfg.data_dir.glob("claude-anmeldung-*"))
    assert len(homes) == 1 and oct(homes[0].stat().st_mode & 0o777) == "0o700"
    assert broker.claude.start("tailnet:" + LOGIN)["state"] == "wartet-auf-code"     # kein zweiter Prozess
    broker.claude.submit_code("tailnet:" + LOGIN, "gut#state123")
    v = broker.claude.wait(20)
    assert v["state"] == "fertig", v
    assert vault.data["claude-anmeldung"]["value"] == FLOW_TOKEN
    assert (broker.cfg.outbox / "claude-anmeldung").read_text() == FLOW_TOKEN
    st = broker.claude.status()
    assert st["source"] == "anmeldung" and st["state"] == "gueltig"
    assert list(broker.cfg.data_dir.glob("claude-anmeldung-*")) == []       # temporäres HOME weg
    assert broker.claude.flow.pid == 0 and not broker.claude.flow.buf
    (broker.cfg.outbox / "claude-anmeldung").unlink()
    assert FLOW_TOKEN.encode() not in everything(broker, json.dumps(broker.claude.view()))


def test_flow_env_is_lean(broker, fake_claude, tmp_path, monkeypatch):
    """Das Kind bekommt nur die schlanke Umgebung, nie ANTHROPIC_* aus dem Broker."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-nie")
    log = tmp_path / "kind.log"
    wrapper = tmp_path / "w" / "9.9.9"
    wrapper.parent.mkdir()
    wrapper.write_text(f'#!/bin/bash\nexport FAKE_CLAUDE_LOG={log}\nexec {fake_claude / "2.1.10"} "$@"\n')
    wrapper.chmod(0o755)
    broker.cfg.claude_bin = str(wrapper.parent)
    assert broker.claude.start("nutzer")["state"] == "wartet-auf-code"
    text = log.read_text()
    assert "args=setup-token" in text and "ANTHROPIC" not in text
    assert "home=" + str(broker.cfg.data_dir) in text


def test_flow_wrong_code(broker, vault, fake_claude):
    broker.claude.start("nutzer")
    broker.claude.submit_code("nutzer", "falsch#state")
    v = broker.claude.wait(20)
    assert v["state"] == "fehler" and "wasn't accepted" in v["error"]
    assert "claude-anmeldung" not in vault.data and outbox(broker) == []
    assert list(broker.cfg.data_dir.glob("claude-anmeldung-*")) == []
    # danach neu starten geht
    assert broker.claude.start("nutzer")["state"] == "wartet-auf-code"


def test_flow_program_ends_without_token(broker, fake_claude):
    broker.claude.start("nutzer")
    broker.claude.submit_code("nutzer", "ende#state123")
    v = broker.claude.wait(20)
    assert v["state"] == "fehler" and "ohne ein Token" in v["error"]


def test_flow_timeout_and_cancel(broker, fake_claude):
    broker.claude.timeout = 1.5
    broker.claude.start("nutzer")
    broker.claude.submit_code("nutzer", "still#state123")
    import time
    time.sleep(2.5)
    v = broker.claude.view()
    assert v["state"] == "fehler" and "Zeitgrenze" in v["error"]
    broker.claude.timeout = 600
    broker.claude.start("nutzer")
    v = broker.claude.cancel("nutzer")
    assert v["state"] == "abgebrochen" and broker.claude.flow.pid == 0


def test_flow_no_link(broker, fake_claude, tmp_path):
    wrapper = tmp_path / "w2" / "1.0.0"
    wrapper.parent.mkdir()
    wrapper.write_text(f'#!/bin/bash\nexport FAKE_CLAUDE_MODE=kein-link\nexec {fake_claude / "2.1.10"} "$@"\n')
    wrapper.chmod(0o755)
    broker.cfg.claude_bin = str(wrapper.parent)
    v = broker.claude.start("nutzer", wait=5)
    if v["state"] == "startet":
        import time
        time.sleep(2)
        v = broker.claude.view()
    assert v["state"] == "fehler" and "von Hand" in v["error"]


def test_flow_needs_binary_and_vault(broker, vault):
    with pytest.raises(BrokerError) as e:
        broker.claude.start("nutzer")
    assert e.value.code == "unavailable" and "PKB_CLAUDE_BIN" in e.value.message
    vault.seal()
    with pytest.raises(BrokerError) as e:
        broker.claude.start("nutzer")
    assert e.value.code == "sealed"


def test_code_needs_waiting_flow(broker):
    with pytest.raises(BrokerError) as e:
        broker.claude.submit_code("nutzer", "gut#state123")
    assert e.value.code == "conflict"
    with pytest.raises(BrokerError):
        broker.claude.submit_code("nutzer", "mit leerzeichen")


def test_clean_output_masks_tokens():
    raw = b"\x1b[1mYour\x1b[1Ctoken:\x1b[22m sk-ant-oat01-ABCDEFGHIJKLMNOPQRSTUVWXYZ\r\n\x1b]8;;\x07"
    out = claudelogin.clean_output(raw)
    assert "sk-ant" not in out and "Your token:" in out


def test_find_url_only_known_hosts():
    assert claudelogin.find_url(b"go https://evil.example/oauth?x=1 ") == ""
    assert claudelogin.find_url(b"\x1b]8;;https://claude.ai/oauth/authorize?abc\x07") == \
        "https://claude.ai/oauth/authorize?abc"


# ---------------- Seite ----------------

def tailnet(c, path, body=None, method="POST"):
    h = {"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST, "X-PKB-CSRF": c.token}
    if method == "GET":
        return c.get(path, headers=h)
    return c.post(path, json=body or {}, headers=h)


@pytest.fixture
def ui(broker, clock):
    c = TestClient(create_app(broker, now=clock), base_url="https://" + HOST)
    r = c.get("/broker/api/state", headers={"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST})
    c.token = r.json()["csrf"]
    return c


def test_web_token_roundtrip(ui, broker):
    r = tailnet(ui, "/broker/api/claude/token", {"token": TOKEN, "expires": ""})
    assert r.status_code == 200 and TOKEN not in r.text
    st = tailnet(ui, "/broker/api/state", method="GET").json()
    assert st["claude"]["status"]["state"] == "gueltig" and TOKEN not in json.dumps(st)
    assert st["status"]["claude"]["state"] == "gueltig"
    r = tailnet(ui, "/broker/api/claude/expires", {"expires": "2027-12-24"})
    assert r.json()["claude"]["state"] in ("gueltig", "bald")
    r = tailnet(ui, "/broker/api/claude/token", {"token": "sk-ant-api03-" + "x" * 40})
    assert r.status_code == 400
    assert tailnet(ui, "/broker/api/claude/delete").json()["claude"]["state"] == "fehlt"
    assert tailnet(ui, "/broker/api/claude/delete").status_code == 404


def test_web_flow(ui, broker, fake_claude):
    r = tailnet(ui, "/broker/api/claude/anmeldung/start")
    assert r.json()["flow"]["url"].startswith("https://claude.ai/")
    r = tailnet(ui, "/broker/api/claude/anmeldung/code", {"code": "gut#state123"})
    assert r.json()["flow"]["state"] == "fertig" and FLOW_TOKEN not in r.text
    assert r.json()["claude"]["state"] == "gueltig"
    r = tailnet(ui, "/broker/api/claude/anmeldung", method="GET")
    assert r.json()["flow"]["state"] == "fertig"


def test_web_public_with_h1_read_only(ui, broker):
    broker.cfg.hardening = True
    h = {"X-PDC-Zone": "public", "Host": HOST, "X-PKB-CSRF": ui.token}
    r = ui.post("/broker/api/claude/token", json={"token": TOKEN}, headers=h)
    assert r.status_code == 403 and "claude-anmeldung" not in broker.vault.data


def test_web_needs_csrf(ui):
    r = ui.post("/broker/api/claude/token", json={"token": TOKEN},
                headers={"X-PDC-Zone": "tailnet", "Tailscale-User-Login": LOGIN, "Host": HOST})
    assert r.status_code == 403


def test_static_claude_js(ui):
    r = tailnet(ui, "/broker/static/claude.js", method="GET")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    os.environ.pop("FAKE_CLAUDE_LOG", None)
