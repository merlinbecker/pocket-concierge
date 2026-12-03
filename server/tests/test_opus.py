"""Opus-Aufnahmen des Playdate (Spec 049): PDOP dekodieren, done mit format opus, 415 ohne libopus.

Die Rundreise (kodieren → PDOP → dekodieren) läuft mit der System-libopus über ctypes; ohne libopus
(lokal) werden diese Tests übersprungen, in der CI ist ``libopus0`` installiert. Der 415-Test braucht
keine libopus.
"""
import json
import math
import struct
import wave

import pytest

import opusdec

HAVE_OPUS = opusdec.available()   # vor dem server-Fixture: es leert PDC_* (auch PDC_LIBOPUS)
needs_opus = pytest.mark.skipif(not HAVE_OPUS, reason="libopus fehlt (apt install libopus0)")


def speechlike(seconds=1.0, rate=16000):
    """Grundton mit Obertönen und Hüllkurve, als s16le."""
    out = []
    for i in range(int(seconds * rate)):
        t = i / rate
        f0 = 140 + 20 * math.sin(2 * math.pi * 1.5 * t)
        v = sum(math.sin(2 * math.pi * f0 * k * t) / k for k in range(1, 8))
        env = 0.5 + 0.5 * math.sin(2 * math.pi * 3 * t)
        out.append(int(6000 * v * env))
    return struct.pack(f"<{len(out)}h", *out)


@needs_opus
def test_rundreise_dauer_und_inhalt():
    pcm = speechlike(1.0)
    data = opusdec.encode(pcm)
    assert data[:4] == b"PDOP" and data[4] == 1 and data[5] == 20
    assert len(data) < 3000                         # ~12 kbit/s: 1 s ≈ 1,5 KB
    out, rate = opusdec.decode(data)
    assert rate == 16000 and len(out) == len(pcm)   # 50 Rahmen zu 320 Samples
    a = struct.unpack(f"<{len(pcm) // 2}h", pcm)
    b = struct.unpack(f"<{len(out) // 2}h", out)
    # Energie bleibt in derselben Größenordnung (SILK erhält nicht die Wellenform)
    ea = sum(x * x for x in a[4000:]) / 12000
    eb = sum(x * x for x in b[4000:]) / 12000
    assert 0.3 < eb / ea < 3


@needs_opus
def test_abgeschnittenes_ende_und_rueckfall_pakete():
    pcm = speechlike(1.0)
    data = opusdec.encode(pcm)
    out, _ = opusdec.decode(data[:-3])              # Absturz mitten im letzten Paket
    assert len(out) == len(pcm) - 640
    mixed = opusdec.encode(pcm, pcm_from=25)        # Encoder scheitert ab Rahmen 25: Rest als PCM
    rate, _, packets = opusdec.parse(mixed)
    assert [p for p, _ in packets].count(True) == 25
    out, _ = opusdec.decode(mixed)
    assert len(out) == len(pcm)


def test_kaputte_datei():
    with pytest.raises(opusdec.OpusError):
        opusdec.parse(b"RIFF" + b"\0" * 20)
    with pytest.raises(opusdec.OpusError):
        opusdec.parse(b"PDOP")


@needs_opus
def test_done_mit_opus(server):
    main, c = server()
    data = opusdec.encode(speechlike(0.5))
    assert c.put("/rec/opus1/chunk/0", content=data).json() == {"ok": True, "n": 0}
    meta = {"format": "opus", "rate": 16000, "chunks": 1,
            "client": {"codec": "opus", "chunks": 1, "kb": 1, "chunk_kb": 1, "up_ms": 900, "fails": 0}}
    assert c.post("/rec/opus1/done", content=json.dumps(meta)).json()["ok"]
    wav = main.assemble("opus1", 16000, "opus")
    with wave.open(str(wav), "rb") as w:
        assert w.getframerate() == 16000 and w.getnframes() == 8000 and w.getsampwidth() == 2


def test_done_mit_opus_ohne_libopus(server, monkeypatch):
    main, c = server()
    monkeypatch.setattr(main.opusdec, "available", lambda: False)
    c.put("/rec/opus2/chunk/0", content=b"PDOP\x01\x14\x00\x00\x3e\x80\x00\x00")
    r = c.post("/rec/opus2/done", content=json.dumps({"format": "opus", "rate": 16000, "chunks": 1}))
    assert r.status_code == 415                     # Gerät behält die Aufnahme und versucht es später
    assert c.post("/rec/opus2/done", content=json.dumps({"format": "ogg", "rate": 16000})).status_code == 400


def test_diagnose_codec_und_grund():
    """Spec 049: codec und grund kommen im client von done mit (höchstens 8 Schlüssel)."""
    import main
    d = {"codec": "pcm", "grund": "kein_c", "chunks": 1, "kb": 120, "chunk_kb": 120, "up_ms": 5000, "fails": 0}
    assert main.client_diag(d) == d
