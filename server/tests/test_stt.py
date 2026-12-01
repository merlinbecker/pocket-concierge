"""User Story 3: Voxtral mit HTTP-Attrappe, kein Netz, kein Key in Ausgaben."""
import json
import struct
import time

import httpx
import pytest

import stt

KEY = "sk-geheim-1234567890"


def make_wav(tmp_path):
    import wave
    p = tmp_path / "a.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 1600)
    return p


def test_voxtral_request_format(tmp_path, monkeypatch):
    monkeypatch.setenv("PDC_STT", "voxtral")
    monkeypatch.setenv("MISTRAL_API_KEY", KEY)
    monkeypatch.setenv("PDC_LANG", "de")
    seen = {}

    def handler(req: httpx.Request):
        seen["url"] = str(req.url)
        seen["auth"] = req.headers["authorization"]
        seen["body"] = req.read()
        seen["ctype"] = req.headers["content-type"]
        return httpx.Response(200, json={"model": "voxtral-mini-transcribe-3", "text": " Hallo Welt ", "language": None,
                                         "usage": {}})

    text = stt.transcribe(make_wav(tmp_path), transport=httpx.MockTransport(handler))
    assert text == "Hallo Welt"
    assert seen["url"] == "https://api.mistral.ai/v1/audio/transcriptions"
    assert seen["auth"] == f"Bearer {KEY}"
    assert seen["ctype"].startswith("multipart/form-data")
    body = seen["body"]
    assert b'name="model"' in body and b"voxtral-mini-transcribe-3" in body
    assert b'name="language"' in body and b"\r\nde\r\n" in body
    assert b'name="file"; filename="audio.wav"' in body and b"RIFF" in body


def test_voxtral_model_configurable(tmp_path, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", KEY)
    monkeypatch.setenv("PDC_VOXTRAL_MODEL", "anderes-modell")
    seen = {}

    def handler(req):
        seen["body"] = req.read()
        return httpx.Response(200, json={"text": "x"})

    stt.transcribe_voxtral(make_wav(tmp_path), "de", transport=httpx.MockTransport(handler))
    assert b"anderes-modell" in seen["body"]


def test_voxtral_error_hides_key_and_body(tmp_path, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", KEY)

    def handler(req):
        return httpx.Response(401, json={"detail": f"invalid key {KEY}"})

    with pytest.raises(stt.SttError) as e:
        stt.transcribe_voxtral(make_wav(tmp_path), "de", transport=httpx.MockTransport(handler))
    assert KEY not in str(e.value) and "401" in str(e.value)


def test_voxtral_timeout(tmp_path, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", KEY)

    def handler(req):
        raise httpx.ReadTimeout("zu langsam", request=req)

    with pytest.raises(stt.SttError, match="Zeitüberschreitung"):
        stt.transcribe_voxtral(make_wav(tmp_path), "de", transport=httpx.MockTransport(handler))


def test_voxtral_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    with pytest.raises(stt.SttNotConfigured):
        stt.transcribe_voxtral(make_wav(tmp_path), "de")


def upload(c, rec, pcm, chunk=32 * 1024):
    parts = [pcm[i:i + chunk] for i in range(0, len(pcm), chunk)]
    for n, p in enumerate(parts):
        assert c.put(f"/rec/{rec}/chunk/{n}", content=p).status_code == 200
    return len(parts)


def wait_cards(c, n, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        cards = c.get("/inbox").json()["cards"]
        if len(cards) >= n:
            return cards
        time.sleep(0.05)
    return c.get("/inbox").json()["cards"]


def test_browser_upload_voxtral_to_concierge(server, fake_inbox, monkeypatch, caplog):
    script, out = fake_inbox
    main, c = server(PDC_AGENT="concierge", PDC_INBOX_CMD=str(script), PDC_STT="voxtral", MISTRAL_API_KEY=KEY)
    seen = {}

    def handler(req):
        seen["body"] = req.read()
        return httpx.Response(200, json={"text": "Spülmaschine ausräumen"})

    real = stt.transcribe_voxtral
    monkeypatch.setattr(stt, "transcribe_voxtral",
                        lambda wav, lang, transport=None: real(wav, lang, transport=httpx.MockTransport(handler)))
    pcm = b"".join(struct.pack("<h", (i * 37) % 2000 - 1000) for i in range(40000))
    n = upload(c, "rec1", pcm)
    assert c.get("/rec/rec1").json()["have"] == list(range(n))
    assert c.post("/rec/rec1/done", content=json.dumps({"rate": 16000, "chunks": n, "format": "s16le"})).json()["ok"]
    cards = wait_cards(c, 1)
    assert cards[0]["title"] == "Verstanden" and "Spülmaschine" in cards[0]["elements"][0]["s"]
    wav = seen["body"]
    assert b"RIFF" in wav and pcm[:200] in wav
    main.process_next()
    assert "Spülmaschine" in (out / "0.body").read_text()
    assert KEY not in caplog.text
    for card in c.get("/inbox").json()["cards"]:
        assert KEY not in json.dumps(card)


def test_voice_without_stt_gives_hint_and_no_network(server, monkeypatch):
    main, c = server(PDC_STT="none")
    monkeypatch.setattr(stt, "transcribe_voxtral", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Netz")))
    n = upload(c, "rec2", b"\x00\x01" * 1000)
    c.post("/rec/rec2/done", content=json.dumps({"rate": 16000, "chunks": n, "format": "s16le"}))
    card = wait_cards(c, 1)[0]
    assert card["kind"] == "error" and "Spracherkennung nicht eingerichtet" in card["elements"][0]["s"]


def test_voxtral_missing_key_card(server):
    main, c = server(PDC_STT="voxtral")
    n = upload(c, "rec3", b"\x00\x01" * 1000)
    c.post("/rec/rec3/done", content=json.dumps({"rate": 16000, "chunks": n, "format": "s16le"}))
    card = wait_cards(c, 1)[0]
    assert card["kind"] == "error" and card["choices"][0]["value"] == "again"


def test_done_validation(server):
    _, c = server()
    assert c.post("/rec/unbekannt/done", content="{}").status_code == 404
    c.put("/rec/r4/chunk/0", content=b"\x00")
    assert c.post("/rec/r4/done", content='{"format":"mp3"}').status_code == 400
    assert c.post("/rec/r4/done", content='{"chunks":2}').status_code == 409
    assert c.post("/rec/r4/done", content="kein json").status_code == 400


def test_buffered_upload_resent_after_done_is_one_job(server, fake_inbox, monkeypatch):
    """Ausgangspuffer der Clients: dieselbe Aufnahme (gleiche ID) nach einem Verbindungsabbruch noch einmal ganz
    gesendet ergibt genau einen Auftrag; der Server meldet „already“."""
    script, out = fake_inbox
    main, c = server(PDC_AGENT="concierge", PDC_INBOX_CMD=str(script), PDC_STT="voxtral", MISTRAL_API_KEY=KEY)
    monkeypatch.setattr(stt, "transcribe_voxtral", lambda wav, lang, transport=None: "Einkaufen")
    pcm = b"".join(struct.pack("<h", (i * 37) % 2000 - 1000) for i in range(20000))
    meta = json.dumps({"rate": 16000, "format": "s16le"})
    n = upload(c, "puffer1", pcm)
    assert c.post("/rec/puffer1/done", content=meta).json() == {"ok": True}
    wait_cards(c, 1)
    # Client hat die Antwort nicht gesehen und sendet alles erneut
    assert upload(c, "puffer1", pcm) == n
    again = c.post("/rec/puffer1/done", content=meta).json()
    assert again["ok"] and again["already"]
    main.process_next()
    main.process_next()
    assert len(list(out.glob("*.body"))) == 1
