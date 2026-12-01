"""Spec 029: Voxtral über den Rechte-Broker (pocket-secret als Attrappe, kein Netz, kein Key beim Dienst)."""
import json
import stat
import struct
import time

import httpx
import pytest

import stt

FAKE_SECRET = r'''#!/usr/bin/env python3
import json, os, shutil, sys
out = os.environ["FAKE_DIR"]
n = len([f for f in os.listdir(out) if f.endswith(".args")])
with open(os.path.join(out, f"{n}.args"), "w") as f:
    json.dump(sys.argv[1:], f)
a = sys.argv[1:]
mode = os.environ.get("FAKE_MODE", "ok")
if a[0] == "request":
    print("Anfrage #7 gestellt: wartet auf Freigabe durch den Nutzer.")
    sys.exit(0)
if "--data-file" in a:
    shutil.copy(a[a.index("--data-file") + 1], os.path.join(out, f"{n}.body"))
if mode == "ok":
    with open(a[a.index("-o") + 1], "w") as f:
        f.write(os.environ.get("FAKE_ANSWER", json.dumps({"text": " Hallo Broker "})))
    print("HTTP 200", file=sys.stderr)
    sys.exit(0)
if mode == "http401":
    print("HTTP 401", file=sys.stderr)
    sys.exit(1)
codes = {"sealed": (75, "sealed"), "rate": (75, "rate_limited"), "nogrant": (77, "no_grant"),
         "binding": (77, "binding"), "down": (69, None)}
rc, code = codes[mode]
print(f"pocket-secret: {code}: Meldung des Brokers mit sk-geheim" if code else "pocket-secret: Broker nicht erreichbar",
      file=sys.stderr)
sys.exit(rc)
'''


def script(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return p


@pytest.fixture
def broker_env(tmp_path, monkeypatch):
    calls = tmp_path / "secret-calls"
    calls.mkdir()
    inbox = tmp_path / "inbox-calls"
    inbox.mkdir()
    secret = script(tmp_path, "pocket-secret", FAKE_SECRET)
    fake_inbox = script(tmp_path, "pocket-inbox", f'#!/usr/bin/env bash\nn=$(find "{inbox}" -name "*.args" | wc -l)\n'
                                                   f'printf "%s\\n" "$@" > "{inbox}/$n.args"\n')
    for k in ("MISTRAL_API_KEY", "PDC_STT_STATE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("FAKE_DIR", str(calls))
    monkeypatch.setenv("FAKE_MODE", "ok")
    monkeypatch.setenv("PDC_STT", "voxtral")
    monkeypatch.setenv("PDC_VOXTRAL_ZUGANG", "mistral")
    monkeypatch.setenv("PDC_SECRET_CMD", str(secret))
    monkeypatch.setenv("PDC_INBOX_CMD", str(fake_inbox))
    monkeypatch.setenv("PDC_DATA", str(tmp_path / "data"))
    return calls, inbox


def make_wav(tmp_path):
    import wave
    p = tmp_path / "a.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x01\x02" * 1600)
    return p


def args(calls):
    return [json.loads(p.read_text()) for p in sorted(calls.glob("*.args"), key=lambda p: int(p.stem))]


def inbox_texts(inbox):
    return [p.read_text() for p in sorted(inbox.glob("*.args"))]


def test_broker_request_format(tmp_path, broker_env, monkeypatch):
    calls, _ = broker_env
    monkeypatch.setenv("PDC_LANG", "de")
    assert stt.transcribe(make_wav(tmp_path)) == "Hallo Broker"
    a = args(calls)[0]
    assert a[:4] == ["http", "mistral", "POST", "/v1/audio/transcriptions"]
    ctype = a[a.index("--header") + 1]
    assert ctype.startswith("Content-Type: multipart/form-data; boundary=")
    assert not any("authorization" in x.lower() or "bearer" in x.lower() for x in a)
    body = (calls / "0.body").read_bytes()
    boundary = ctype.split("boundary=", 1)[1].encode()
    assert boundary in body
    assert b'name="model"' in body and stt.VOXTRAL_MODEL.encode() in body
    assert b'name="language"' in body and b"\r\nde\r\n" in body
    assert b'name="file"; filename="audio.wav"' in body and b"RIFF" in body and b"\x01\x02" * 100 in body
    # der Broker-Weg setzt keinen Key und braucht keinen
    assert stt.route() == "broker:mistral"


def test_multipart_parsable(tmp_path):
    """Der Body lässt sich mit der boundary wieder zerlegen (wie es Mistral tut)."""
    from email.parser import BytesParser
    body, ctype = stt.multipart(make_wav(tmp_path), "m1", "de")
    msg = BytesParser().parsebytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body)
    parts = {p.get_param("name", header="content-disposition"): p for p in msg.get_payload()}
    assert set(parts) == {"model", "language", "file"}
    assert parts["file"].get_payload(decode=True).startswith(b"RIFF")


def test_broker_custom_path_and_model(tmp_path, broker_env, monkeypatch):
    calls, _ = broker_env
    monkeypatch.setenv("PDC_VOXTRAL_URL", "https://api.mistral.ai/v2/audio/transcriptions")
    monkeypatch.setenv("PDC_VOXTRAL_MODEL", "anderes-modell")
    stt.transcribe(make_wav(tmp_path))
    assert args(calls)[0][3] == "/v2/audio/transcriptions"
    assert b"anderes-modell" in (calls / "0.body").read_bytes()


def test_broker_ignores_env_key(tmp_path, broker_env, monkeypatch, caplog):
    calls, _ = broker_env
    monkeypatch.setenv("MISTRAL_API_KEY", "sk-geheim-1234567890")
    assert stt.transcribe(make_wav(tmp_path)) == "Hallo Broker"
    assert "sk-geheim" not in json.dumps(args(calls)) and "sk-geheim" not in caplog.text
    assert b"sk-geheim" not in (calls / "0.body").read_bytes()


@pytest.mark.parametrize("mode,msg", [
    ("http401", "HTTP 401"), ("rate", "zu viele Anfragen"), ("down", "nicht erreichbar"),
    ("binding", "nicht erlaubt (binding)"),
])
def test_broker_errors_safe(tmp_path, broker_env, monkeypatch, mode, msg):
    monkeypatch.setenv("FAKE_MODE", mode)
    with pytest.raises(stt.SttError) as e:
        stt.transcribe(make_wav(tmp_path))
    assert msg in str(e.value) and "sk-geheim" not in str(e.value) and "Meldung" not in str(e.value)


def test_no_grant_requests_once_and_notifies_once(tmp_path, broker_env, monkeypatch):
    calls, inbox = broker_env
    monkeypatch.setenv("FAKE_MODE", "nogrant")
    for _ in range(3):
        with pytest.raises(stt.SttError, match="Freigabe"):
            stt.transcribe(make_wav(tmp_path))
    reqs = [a for a in args(calls) if a[0] == "request"]
    assert len(reqs) == 1 and reqs[0][1] == "mistral" and "unbefristet" in reqs[0]
    texts = inbox_texts(inbox)
    assert len(texts) == 1 and "dienst:pocket-server" in texts[0] and "#7" in texts[0]
    # Erfolg setzt zurück: ein späterer Fehler wird wieder gemeldet
    monkeypatch.setenv("FAKE_MODE", "ok")
    stt.transcribe(make_wav(tmp_path))
    monkeypatch.setenv("FAKE_MODE", "nogrant")
    with pytest.raises(stt.SttError):
        stt.transcribe(make_wav(tmp_path))
    assert len([a for a in args(calls) if a[0] == "request"]) == 2 and len(inbox_texts(inbox)) == 2


def test_sealed_notifies_once(tmp_path, broker_env, monkeypatch):
    _, inbox = broker_env
    monkeypatch.setenv("FAKE_MODE", "sealed")
    for _ in range(2):
        with pytest.raises(stt.SttError, match="versiegelt"):
            stt.transcribe(make_wav(tmp_path))
    texts = inbox_texts(inbox)
    assert len(texts) == 1 and "/broker/" in texts[0] and "--to\nconcierge" in texts[0]


def test_bad_answer_and_invalid_name(tmp_path, broker_env, monkeypatch):
    monkeypatch.setenv("FAKE_ANSWER", "kein json")
    with pytest.raises(stt.SttError, match="unlesbar"):
        stt.transcribe(make_wav(tmp_path))
    monkeypatch.setenv("PDC_VOXTRAL_ZUGANG", "Böse Name")
    with pytest.raises(stt.SttNotConfigured):
        stt.transcribe(make_wav(tmp_path))


def test_too_large_stays_local(tmp_path, broker_env, monkeypatch):
    calls, _ = broker_env
    monkeypatch.setattr(stt, "BROKER_MAX_UPLOAD", 100)
    with pytest.raises(stt.SttError, match="zu lang"):
        stt.transcribe(make_wav(tmp_path))
    assert args(calls) == []


def test_without_zugang_old_path_unchanged(tmp_path, broker_env, monkeypatch):
    calls, _ = broker_env
    monkeypatch.delenv("PDC_VOXTRAL_ZUGANG")
    monkeypatch.setenv("MISTRAL_API_KEY", "sk-geheim-1234567890")
    seen = {}

    def handler(req):
        seen["auth"] = req.headers["authorization"]
        return httpx.Response(200, json={"text": "direkt"})

    assert stt.transcribe(make_wav(tmp_path), transport=httpx.MockTransport(handler)) == "direkt"
    assert seen["auth"].startswith("Bearer ") and args(calls) == []
    assert stt.route() == "umgebung"


def test_server_card_via_broker(server, tmp_path, broker_env):
    calls, _ = broker_env
    main, c = server(PDC_STT="voxtral", PDC_VOXTRAL_ZUGANG="mistral", PDC_SECRET_CMD=str(tmp_path / "pocket-secret"),
                     PDC_INBOX_CMD=str(tmp_path / "pocket-inbox"))
    assert c.get("/health").json()["stt_route"] == "broker:mistral"
    pcm = b"".join(struct.pack("<h", (i * 37) % 2000 - 1000) for i in range(8000))
    c.put("/rec/rb1/chunk/0", content=pcm)
    c.post("/rec/rb1/done", content=json.dumps({"rate": 16000, "chunks": 1, "format": "s16le"}))
    end = time.time() + 5
    while time.time() < end and not c.get("/inbox").json()["cards"]:
        time.sleep(0.05)
    card = c.get("/inbox").json()["cards"][0]
    assert card["title"] == "Verstanden" and "Hallo Broker" in card["elements"][0]["s"]
    assert pcm[:200] in (calls / "0.body").read_bytes()
