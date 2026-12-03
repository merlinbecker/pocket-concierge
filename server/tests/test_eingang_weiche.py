"""Weiche zur Eingangs-Queue (Spec 024): PDC_EINGANG_MODE inbox (Standard) und queue, echter Dienst pocket-eingang
auf einem Unix-Socket im Test (Identität fest dienst:pocket-server, Befehle als Attrappen)."""
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest
from conftest import tailnet_client

ROOT = Path(__file__).resolve().parents[2]


class Who:
    identity = "dienst:pocket-server"


@pytest.fixture
def eingang(tmp_path):
    sys.path.insert(0, str(ROOT / "eingang"))
    import asyncio

    import uvicorn
    from pocket_eingang.app import create_role_app
    from pocket_eingang.config import Config
    from pocket_eingang.serve import identity_protocol, unix_socket
    from pocket_eingang.worker import Service

    run = Path(tempfile.mkdtemp(prefix="pqe", dir="/tmp"))
    cfg = Config(data=tmp_path / "eingang", role_socket=run / "r.sock", web_socket=run / "w.sock",
                 usage_file=tmp_path / "usage.jsonl", triage_dir=tmp_path / "triage", triage=False)
    svc = Service(cfg, run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "normal\n", ""))
    sock = unix_socket(str(cfg.role_socket))
    server = uvicorn.Server(uvicorn.Config(create_role_app(svc), log_level="warning",
                                           http=identity_protocol(identify=lambda s: Who())))
    t = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[sock])), daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.02)
    yield svc, str(cfg.role_socket)
    server.should_exit = True
    t.join(5)
    shutil.rmtree(run, ignore_errors=True)


def test_inbox_ist_standard(server, eingang, fake_inbox):
    svc, sock = eingang
    main, c = server(PDC_EINGANG_SOCKET=sock, PDC_INBOX_CMD=str(fake_inbox[0]))
    r = c.post("/task-text", content="Milch kaufen")
    assert "eingang" not in r.json()
    assert main.q("SELECT status FROM jobs")[0]["status"] == "queued"
    assert svc.queue.listing() == []


def test_text_geht_in_die_queue_mit_quittung(server, eingang):
    svc, sock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=sock)
    t0 = time.time()
    r = c.post("/task-text", content="Milch kaufen").json()
    assert time.time() - t0 < 1.0
    assert r["eingang"]["zustand"] == "received" and r["eingang"]["id"] == r["job"]
    e = svc.queue.show(r["job"])
    assert e["text"] == "Milch kaufen" and e["geraet"] == "geraet" and e["quelle"] == "dienst:pocket-server"
    assert main.q("SELECT status FROM jobs WHERE id=?", (r["job"],))[0]["status"] == "eingang"
    cards = c.get("/inbox?since=0").json()["cards"]
    assert cards[-1]["key"] == f"eingang-{r['job']}" and cards[-1]["title"] == "Abgelegt"
    # Web-UI: Herkunft web
    w = tailnet_client(main)
    from conftest import csrf
    r2 = w.post("/concierge/api/task-text", content="Brot", headers=csrf(w)).json()
    assert svc.queue.show(r2["job"])["geraet"] == "web"


def test_geheimnis_nicht_auf_der_karte(server, eingang):
    svc, sock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=sock)
    tok = "ghp_" + "B" * 36
    r = c.post("/task-text", content=f"Token {tok}").json()
    assert r["eingang"]["warnung"] == "geheimnis:github"
    assert tok not in str(c.get("/inbox?since=0").json())


def test_rueckfall_wenn_queue_fehlt(server, fake_inbox, tmp_path):
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=str(tmp_path / "fehlt.sock"),
                     PDC_INBOX_CMD=str(fake_inbox[0]))
    r = c.post("/task-text", content="Milch").json()
    assert "eingang" not in r
    assert main.q("SELECT status FROM jobs WHERE id=?", (r["job"],))[0]["status"] == "queued"


def test_interaktion_und_erinnerung(server, eingang, tmp_path):
    svc, sock = eingang
    remind = tmp_path / "pocket-remind"
    remind.write_text("#!/bin/sh\necho Erledigt.\n")
    remind.chmod(0o755)
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=sock, PDC_REMIND_CMD=str(remind))
    main.emit("j", {"v": 1, "title": "Liste", "topic": "Haushalt", "elements": [
        {"t": "checklist", "items": [{"id": "t1", "s": "Spülen"}]}]}, mirror=False)
    seq = c.get("/inbox?since=0").json()["cards"][-1]["id"]
    assert c.post("/interaction", json={"id": "i1", "card": seq, "action": "check", "item": "t1"}).json() == {"job": "i1"}
    e = svc.queue.show("i1")
    assert e["art"] == "interaktion" and e["zustand"] == "queued" and e["thema"] == "haushalt"
    assert c.post("/interaction", json={"id": "i1", "card": seq, "action": "check", "item": "t1"}).json()["already"]
    r = c.post("/interaction", json={"id": "i2", "action": "choose", "value": "remind:r1:1:done"}).json()
    assert r["remind"] == "ok"
    assert svc.queue.show("i2")["art"] == "nachtrag" and svc.queue.show("i2")["thema"] == "erinnerungen"


def test_sprache_quittung_vor_transkription(server, eingang, monkeypatch):
    svc, sock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=sock)
    started = threading.Event()
    release = threading.Event()

    def slow(wav, transport=None):
        started.set()
        release.wait(5)
        return "Hallo aus dem Playdate"
    monkeypatch.setattr(main.stt, "transcribe", slow)
    c.put("/rec/v1/chunk/0", content=bytes(range(256)) * 4)
    r = c.post("/rec/v1/done", json={"rate": 8820, "chunks": 1}).json()
    assert r["eingang"]["zustand"] == "received"
    assert started.wait(5)
    assert svc.queue.show("v1")["zustand"] == "received"
    release.set()
    for _ in range(100):
        if svc.queue.show("v1")["zustand"] == "transcribed":
            break
        time.sleep(0.05)
    e = svc.queue.show("v1")
    assert e["zustand"] == "transcribed" and e["text"] == "Hallo aus dem Playdate"
    assert c.post("/rec/v1/done", json={"rate": 8820, "chunks": 1}).json()["already"] == "eingang"


def test_sprache_ohne_stt_endgueltig_und_wiederaufnahme(server, eingang, monkeypatch):
    svc, sock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=sock)
    calls = []

    def boom(wav, transport=None):
        calls.append(1)
        raise main.stt.SttError("Dienst weg")
    monkeypatch.setattr(main.stt, "transcribe", boom)
    before = set(threading.enumerate())
    c.put("/rec/v2/chunk/0", content=b"\x80" * 100)
    c.post("/rec/v2/done", json={"rate": 8820, "chunks": 1})
    for _ in range(100):
        if calls and svc.queue.show("v2")["versuche"] == 1:
            break
        time.sleep(0.05)
    # den ersten Transkriptions-Thread ganz auslaufen lassen, sonst überschreibt sein Fehlerpfad den zweiten Versuch
    for t in set(threading.enumerate()) - before:
        t.join(5)
    assert svc.queue.show("v2")["zustand"] == "received"
    monkeypatch.setattr(main.stt, "transcribe", lambda wav, transport=None: "zweiter Versuch")
    monkeypatch.setattr(main.eingang_client, "open_audio", lambda min_age=120: [{"id": "v2"}])
    assert main.resume_transcriptions() == 1
    for _ in range(100):
        if svc.queue.show("v2")["zustand"] == "transcribed":
            break
        time.sleep(0.05)
    assert svc.queue.show("v2")["text"] == "zweiter Versuch"


def test_sprache_dauerhafter_fehler_sofort_sichtbar_mit_karte(server, eingang, monkeypatch):
    """Durchstich 01.12.: HTTP 402 (kein Guthaben) → sofort error in der Queue, Karte am Gerät; vorübergehende
    Fehler → Karte „Transkription wiederholt“ statt dauerhaft „wird transkribiert“."""
    svc, sock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=sock)

    def pay(wav, transport=None):
        raise main.stt.SttError("Transkription fehlgeschlagen (HTTP 402)")
    monkeypatch.setattr(main.stt, "transcribe", pay)
    c.put("/rec/v7/chunk/0", content=b"\x80" * 100)
    c.post("/rec/v7/done", json={"rate": 8820, "chunks": 1})
    for _ in range(100):
        if svc.queue.show("v7")["zustand"] == "error":
            break
        time.sleep(0.05)
    assert svc.queue.show("v7")["zustand"] == "error"
    cards = [x for x in c.get("/inbox").json()["cards"] if x.get("key") == "eingang-v7"]
    assert cards[-1]["kind"] == "error" and "402" in cards[-1]["elements"][0]["s"]

    def net(wav, transport=None):
        raise main.stt.SttError("Broker nicht erreichbar")
    monkeypatch.setattr(main.stt, "transcribe", net)
    c.put("/rec/v8/chunk/0", content=b"\x80" * 100)
    c.post("/rec/v8/done", json={"rate": 8820, "chunks": 1})
    for _ in range(100):
        if svc.queue.show("v8")["versuche"] == 1:
            break
        time.sleep(0.05)
    for _ in range(50):
        cards = [x for x in c.get("/inbox").json()["cards"] if x.get("key") == "eingang-v8"]
        if cards and cards[-1]["title"] == "Transkription wiederholt":
            break
        time.sleep(0.05)
    assert svc.queue.show("v8")["zustand"] == "received"
    assert cards[-1]["title"] == "Transkription wiederholt" and "2 Minuten" in cards[-1]["elements"][0]["s"]


def test_sprache_diagnose_des_geraets_in_meta(server, eingang, monkeypatch, tmp_path):
    """Fix R1-Diktat: die Diagnose des Geräts landet bereinigt in meta.json (nur kleine Werte)."""
    import json as _json
    svc, sock = eingang
    main, c = server(PDC_EINGANG_MODE="queue", PDC_EINGANG_SOCKET=sock)
    monkeypatch.setattr(main.stt, "transcribe", lambda wav, transport=None: "ok")
    c.put("/rec/v9/chunk/0", content=bytes(64))
    client = {"rate": 48000, "state": "suspended<x>", "held_ms": 4200, "got_ms": 600, "BAD": 1, "obj": {"a": 1}}
    assert c.post("/rec/v9/done", json={"rate": 16000, "chunks": 1, "format": "s16le", "client": client}).status_code == 200
    meta = _json.loads((tmp_path / "data" / "rec" / "v9" / "meta.json").read_text())
    assert meta["client"] == {"rate": 48000, "state": "suspendedx", "held_ms": 4200, "got_ms": 600}
    assert main.client_diag("kein dict") == {} and main.client_diag({"ok": True}) == {}


def test_diktat_diagnose_ohne_aufnahme_nur_ins_journal(server, caplog):
    """Fix R1-Diktat 03.12.: POST /rec/diag schreibt eine bereinigte Zeile ins Journal, legt nichts an."""
    import logging
    main, c = server()
    with caplog.at_level(logging.INFO, logger="pdc"):
        r = c.post("/rec/diag", json={"why": "timeout", "stage": "resume<x>", "ms": 5003, "gum_ms": 180,
                                      "ctx": "suspended", "err": "", "obj": {"a": 1}})
    assert r.status_code == 200 and r.json() == {"ok": True}
    line = [m for m in caplog.messages if m.startswith("Diktat-Diagnose")][-1]
    assert '"stage": "resumex"' in line and '"gum_ms": 180' in line and "obj" not in line
    assert c.post("/rec/diag", content=b"kein json").status_code == 400
