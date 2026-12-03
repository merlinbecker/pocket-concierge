"""Spec 048: Netztest-Endpunkte /rec/probe, Rest alter Puffer-Einträge als ein Chunk, Netz-Diagnose."""
import json
import logging

from conftest import public_client


def test_probe_upload_liest_und_verwirft(server):
    main, c = server()
    r = c.put("/rec/probe", content=b"\x00" * (128 * 1024))
    assert r.status_code == 200 and r.json() == {"ok": True, "bytes": 128 * 1024}
    assert c.put("/rec/probe", content=b"").json() == {"ok": True, "bytes": 0}
    assert c.put("/rec/probe", content=b"\x00" * (512 * 1024)).json()["bytes"] == 512 * 1024
    assert c.put("/rec/probe", content=b"\x00" * (512 * 1024 + 1)).status_code == 413
    # nichts gespeichert, kein Auftrag
    assert not (main.DATA / "rec" / "probe").exists()
    assert main.q("SELECT id FROM jobs WHERE id='probe'") == []


def test_probe_download(server):
    _, c = server()
    r = c.get("/rec/probe?n=65536")
    assert r.status_code == 200 and r.content == bytes(65536)
    assert r.headers["content-type"] == "application/octet-stream"
    assert len(c.get("/rec/probe").content) == 65536          # Vorgabe 64 KB
    assert c.get("/rec/probe?n=0").content == b""
    assert c.get("/rec/probe?n=524289").status_code == 400
    assert c.get("/rec/probe?n=-1").status_code == 400


def test_probe_nur_mit_schluessel(server):
    main, c = server()
    c.headers.pop("X-Token")
    assert c.put("/rec/probe", content=b"x").status_code == 401
    assert c.get("/rec/probe?n=8").status_code == 401
    c.headers["X-Token"] = "falsch"
    assert c.get("/rec/probe?n=8").status_code == 401
    # von außen ohne Schalter gar nicht, mit gemeinsamem Token nie
    p = public_client(main)
    p.headers["X-Token"] = "geraet-test"
    assert p.put("/rec/probe", content=b"x").status_code in (401, 404)
    assert p.get("/rec/probe?n=8").status_code in (401, 404)


def test_alter_eintrag_rest_als_ein_chunk(server):
    """0.5 hat 15 Chunks zu 8 KB gesendet; 0.6.1 schickt den Rest als Chunk 15 und meldet chunks = 16.
    Der Server setzt nach Index sortiert zusammen: Ergebnis byte-gleich mit der Datei."""
    main, c = server()
    data = bytes((i * 7 + i // 300) % 256 for i in range(265000))
    for n in range(15):
        assert c.put(f"/rec/alt1/chunk/{n}", content=data[n * 8192:(n + 1) * 8192]).status_code == 200
    assert c.get("/rec/alt1").json()["have"] == list(range(15))
    assert c.put("/rec/alt1/chunk/15", content=data[15 * 8192:]).status_code == 200
    assert c.post("/rec/alt1/done", content=json.dumps({"rate": 8820, "chunks": 15})).status_code == 409
    assert c.post("/rec/alt1/done", content=json.dumps({"rate": 8820, "chunks": 16})).json()["ok"]
    main.assemble("alt1", 8820)
    assert (main.DATA / "rec" / "alt1" / "audio.raw").read_bytes() == data


def test_netz_diagnose_im_journal(server, caplog):
    _, c = server()
    caplog.set_level(logging.INFO)
    body = {"why": "netztest", "http8": 23, "http32": 61, "http128": 98, "down64": 310, "tcp32": -1,
            "tcp128": 120, "extra": 1, "zu_viel": 2}
    assert c.post("/rec/diag", content=json.dumps(body)).json() == {"ok": True}
    line = [r.getMessage() for r in caplog.records if "Netz-Diagnose" in r.getMessage()]
    assert line and '"http8": 23' in line[0] and '"tcp32": -1' in line[0] and "zu_viel" not in line[0]
    c.post("/rec/diag", content=json.dumps({"why": "upload_fail", "status": 0, "err": "Zeit<über>", "try": 2}))
    assert any("Netz-Diagnose" in r.getMessage() and "Zeitber" in r.getMessage() for r in caplog.records)
