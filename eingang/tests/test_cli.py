"""CLI gegen den echten Rollen-Socket (uvicorn, Identität als Attrappe): pocket-queue und pocket-ausgang."""
import asyncio
import threading
import time

import pytest
import uvicorn
from conftest import SERVER, make_cfg
from test_service import fake_run

from pocket_eingang import client
from pocket_eingang.app import create_role_app
from pocket_eingang.serve import identity_protocol, unix_socket
from pocket_eingang.worker import Service


class Who:
    def __init__(self, identity):
        self.identity = identity


@pytest.fixture
def running(tmp_path, monkeypatch, clock):
    svc = Service(make_cfg(tmp_path), run=fake_run(), clock=clock)
    who = {"id": "rolle:concierge"}
    path = str(tmp_path / "r.sock")
    sock = unix_socket(path)
    server = uvicorn.Server(uvicorn.Config(create_role_app(svc), log_level="warning",
                                           http=identity_protocol(identify=lambda s: Who(who["id"]))))
    t = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[sock])), daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.02)
    monkeypatch.setattr(client, "SOCKET", path)
    yield svc, who
    server.should_exit = True
    t.join(5)


def test_queue_ablauf(running, capsys):
    svc, who = running
    assert client.main(["queue", "add", "--thema", "Garten", "Rasen mähen"]) == 0
    svc.step()
    capsys.readouterr()
    assert client.main(["queue", "list"]) == 0
    out = capsys.readouterr().out
    assert "garten" in out and "Milch kaufen" in out
    assert client.main(["queue", "claim"]) == 0
    out = capsys.readouterr().out
    assert "Batch" in out
    eid = svc.queue.listing(state="in_progress")[0]["id"]
    assert client.main(["queue", "done", eid]) == 0
    assert client.main(["queue", "requeue", eid]) == 4
    assert client.main(["queue", "show", "fehlt"]) == 3
    who["id"] = "rolle:bauen"
    assert client.main(["queue", "claim"]) == 77
    assert client.main(["ausgang", "add", "--art", "frage", "Darf ich?"]) == 0
    capsys.readouterr()
    assert client.main(["ausgang", "kurz"]) == 0
    assert capsys.readouterr().out.strip() == "Ausgang: 1 offene Frage (bauen)"


def test_quota_pause_exit_75(running, monkeypatch):
    svc, who = running
    svc.quota = type(svc.quota)(svc.cfg, run=fake_run("paused"), clock=svc.now)
    svc.queue.submit(SERVER, {"art": "interaktion", "id": "i1", "text": "abgehakt"})
    assert client.main(["queue", "claim"]) == 75


def test_import_probelauf(running, tmp_path, capsys):
    f = tmp_path / "meldungen.md"
    f.write_text("- 2026-11-29 bauen: Fertig\n- Frage: weiter?\n")
    assert client.main(["ausgang", "import", str(f)]) == 0
    assert "Probelauf" in capsys.readouterr().out
    assert client.main(["ausgang", "import", str(f), "--ausfuehren"]) == 0
    assert client.main(["ausgang", "list"]) == 0
    assert "Fertig" in capsys.readouterr().out


def test_nicht_erreichbar(monkeypatch, tmp_path):
    monkeypatch.setattr(client, "SOCKET", str(tmp_path / "fehlt.sock"))
    assert client.main(["queue", "status"]) == 69
