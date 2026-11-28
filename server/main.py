"""POC-Server von Pocket Concierge: Ingest, Transkription, Agent-Anbindung, Karten, Web-UI.

Start:  PDC_TOKEN=geheim PDC_AGENT=echo PDC_ALLOW_LOCAL=1 uvicorn main:app --host 127.0.0.1 --port 8000
Konfiguration über Umgebungsvariablen, siehe .env.example. Zugang: siehe check_access().
"""
import asyncio
import contextlib
import hmac
import json
import logging
import os
import re
import shlex
import sqlite3
import subprocess
import threading
import time
import uuid
import wave
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import cards as cardlib
import stt

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pdc")

TOKEN = os.environ.get("PDC_TOKEN", "change-me")
CARD_TOKEN = os.environ.get("PDC_CARD_TOKEN", "").strip()
ALLOWED_LOGINS = {s.strip().lower() for s in os.environ.get("PDC_ALLOWED_LOGINS", "").split(",") if s.strip()}
ALLOW_LOCAL = os.environ.get("PDC_ALLOW_LOCAL", "0") == "1"
DATA = Path(os.path.expanduser(os.environ.get("PDC_DATA", "./data"))).resolve()
AGENT = os.environ.get("PDC_AGENT", "echo")  # echo | concierge | claude
AGENT_DIR = os.path.expanduser(os.environ.get("PDC_AGENT_DIR", "~"))
AGENT_PROMPT = os.environ.get("PDC_AGENT_PROMPT", str(Path(__file__).with_name("agent_prompt.example.md")))
INBOX_CMD = shlex.split(os.environ.get("PDC_INBOX_CMD", "pocket-inbox"))
CONCIERGE_ROLE = "concierge"
DEVICE = os.environ.get("PDC_DEVICE_NAME", "web")
WORKER = os.environ.get("PDC_WORKER", "1") == "1"
WEB_DIR = Path(__file__).with_name("web")
CHUNK_MAX = 64 * 1024
BODY_MAX = 64 * 1024

DATA.mkdir(parents=True, exist_ok=True)
(DATA / "rec").mkdir(exist_ok=True)
(DATA / "assets").mkdir(exist_ok=True)

db = sqlite3.connect(DATA / "pdc.db", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, kind TEXT, input TEXT, status TEXT, created REAL);
CREATE TABLE IF NOT EXISTS cards (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT, body TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, v TEXT);
""")
with contextlib.suppress(sqlite3.OperationalError):
    db.execute("ALTER TABLE jobs ADD COLUMN meta TEXT")
lock = threading.Lock()
wakeup = threading.Event()


# ---------- Zugang ----------

LOCAL_HOSTS = {"127.0.0.1", "::1"}
LOCAL_PATHS = {"/health", "/internal/cards"}
TS_HEADERS = (b"tailscale-user-login", b"tailscale-user-name")
FORWARD_HEADERS = (b"x-forwarded-for", b"forwarded")


def check_access(path: str, client_host: str, headers: dict[bytes, bytes]) -> str | None:
    """Gibt None zurück, wenn die Anfrage durch darf, sonst den Grund für 403.

    1. Mit Tailscale-User-Login (von `tailscale serve` gesetzt, Fremdwerte entfernt es):
       Login muss in PDC_ALLOWED_LOGINS stehen; /internal/* nie.
    2. Ohne: nur von localhost ohne Weiterleitungs-Kopfzeilen, nur /health und /internal/cards,
       mit PDC_ALLOW_LOCAL=1 alles (lokale Entwicklung).
    """
    login = headers.get(b"tailscale-user-login")
    if login is not None:
        if path.startswith("/internal/"):
            return "intern"
        if not ALLOWED_LOGINS:
            return "Zugang gesperrt: PDC_ALLOWED_LOGINS leer"
        if login.decode("latin-1").strip().lower() in ALLOWED_LOGINS:
            return None
        return "Login nicht freigegeben"
    proxied = any(h in headers for h in TS_HEADERS + FORWARD_HEADERS)
    if client_host in LOCAL_HOSTS and not proxied:
        if path in LOCAL_PATHS or ALLOW_LOCAL:
            return None
    return "Zugang nur über tailscale serve"


class AccessMiddleware:
    """Reine ASGI-Middleware, damit Streams (SSE) unverändert durchlaufen."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        client = (scope.get("client") or ("", 0))[0]
        reason = check_access(scope.get("path", ""), client, headers)
        if reason:
            log.warning("403 %s: %s", scope.get("path", "")[:60], reason)
            resp = JSONResponse({"detail": reason}, status_code=403)
            return await resp(scope, receive, send)
        return await self.app(scope, receive, send)


# ---------- Hilfsfunktionen ----------

def auth(token: str | None):
    if not hmac.compare_digest((token or "").encode(), TOKEN.encode()):
        raise HTTPException(401, "bad token")


def safe_id(rec_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", rec_id or ""):
        raise HTTPException(400, "bad id")
    return rec_id


def q(sql: str, args=()):
    with lock:
        cur = db.execute(sql, args)
        db.commit()
        return cur.fetchall()


def set_status(job: str, status: str):
    q("UPDATE jobs SET status=? WHERE id=?", (status, job))


def emit(job: str, card: dict):
    q("INSERT INTO cards (job, body, ts) VALUES (?,?,?)", (job, json.dumps(card, ensure_ascii=False), time.time()))


def status_card(title: str, line: str, kind: str = "status", choices=None) -> dict:
    card = {"v": 1, "title": cardlib.clean(title, 30), "kind": kind,
            "elements": [{"t": "text", "s": cardlib.clean(line, 120) or "…"}]}
    if choices:
        card["choices"] = choices
    return card


def error_card(title: str, line: str) -> dict:
    return status_card(title, line, "error", [{"label": "Nochmal", "value": "again"}])


def card_out(row) -> dict:
    c = json.loads(row["body"])
    c.update({"id": row["seq"], "job": row["job"], "ts": int(row["ts"])})
    return c


def get_card(seq) -> dict | None:
    try:
        rows = q("SELECT seq, job, body, ts FROM cards WHERE seq=?", (int(seq),))
    except (TypeError, ValueError):
        return None
    return card_out(rows[0]) if rows else None


# ---------- Audio ----------

def raw_to_wav(raw: Path, wav: Path, rate: int, fmt: str = "u8", signed: bool = False):
    """Rohdaten → 16 Bit signed WAV. fmt: u8 (Playdate, signed optional) oder s16le (Browser)."""
    data = raw.read_bytes()
    if fmt == "s16le":
        frames = data[: len(data) - len(data) % 2]
    else:
        out = bytearray()
        for b in data:
            v = ((b - 256 if b > 127 else b) if signed else (b - 128)) << 8
            out += v.to_bytes(2, "little", signed=True)
        frames = bytes(out)
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)


def finish_recording(rec_id: str, rate: int, fmt: str = "u8", signed: bool = False):
    rdir = DATA / "rec" / rec_id
    chunks = sorted(rdir.glob("*.chunk"), key=lambda p: int(p.stem))
    raw = rdir / "audio.raw"
    with raw.open("wb") as f:
        for c in chunks:
            f.write(c.read_bytes())
    wav = rdir / "audio.wav"
    raw_to_wav(raw, wav, rate, fmt, signed)
    try:
        text = stt.transcribe(wav)
    except stt.SttNotConfigured as e:
        emit(rec_id, error_card("Keine Spracherkennung", f"{e}. Bitte Texteingabe nutzen."))
        set_status(rec_id, "error")
        return
    except stt.SttError as e:
        emit(rec_id, error_card("Transkription", str(e)))
        set_status(rec_id, "error")
        return
    except Exception as e:  # noqa: BLE001  nie Details eines fremden Dienstes auf die Karte
        log.error("Transkription fehlgeschlagen: %s", type(e).__name__)
        emit(rec_id, error_card("Transkription", "Transkription fehlgeschlagen"))
        set_status(rec_id, "error")
        return
    if not text:
        emit(rec_id, error_card("Nichts verstanden", "Bitte nochmal sprechen."))
        set_status(rec_id, "error")
        return
    emit(rec_id, status_card("Verstanden", text))
    enqueue(rec_id, "voice", text)


# ---------- Agent ----------

KIND_LABEL = {"text": "Text", "voice": "Sprache", "interaction": "Interaktion"}


def concierge_task(job_id: str, kind: str, text: str) -> str:
    return (
        f"Eingabe vom Gerät „{DEVICE}“ (Job {job_id}, {KIND_LABEL.get(kind, kind)}):\n\n"
        f"{text}\n\n"
        "Antworte mit Karten für das Gerät (Karten-DSL v1, docs/karten-dsl.md):\n"
        f"  pocket-card --job {job_id} <<'EOF'\n"
        '  {"v":1,"title":"…","kind":"result","elements":[{"t":"text","s":"…"}],'
        '"choices":[{"label":"…","value":"…"}]}\n'
        "  EOF\n"
        f'Kurz: pocket-card --job {job_id} --text "Antwort". Bitte immer antworten, auch wenn nur quittiert wird.\n'
    )


def handoff_concierge(job) -> None:
    """Legt den Auftrag per pocket-inbox in die Inbox des Concierge. Ruft kein claude auf."""
    body = concierge_task(job["id"], job["kind"], job["input"])
    cmd = INBOX_CMD + ["--to", CONCIERGE_ROLE, "--from", DEVICE, "-"]
    try:
        r = subprocess.run(cmd, input=body, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("pocket-inbox nicht nutzbar: %s", type(e).__name__)
        raise RuntimeError("Concierge nicht erreichbar") from None
    if r.returncode != 0:
        log.error("pocket-inbox Code %s: %s", r.returncode, (r.stderr or "")[-200:])
        raise RuntimeError("Concierge nicht erreichbar")


def echo_agent(job) -> list[dict]:
    meta = json.loads(job["meta"] or "{}") if "meta" in job.keys() else {}
    if job["kind"] == "interaction":
        card = get_card(meta.get("card")) if meta.get("card") is not None else None
        action = meta.get("action", "choose")
        if card and action in ("check", "uncheck"):
            for e in card.get("elements", []):
                if e.get("t") == "checklist":
                    for it in e.get("items", []):
                        if it.get("id") == meta.get("item"):
                            it["done"] = action == "check"
            for k in ("id", "job", "ts"):
                card.pop(k, None)
            return [card]
        return [{"v": 1, "title": "Gewählt", "kind": "result",
                 "elements": [{"t": "icon", "tile": 2}, {"t": "text", "s": f"Wert: *{meta.get('value', '')}*"}],
                 "choices": [{"label": "OK", "value": "ok"}]}]
    text = job["input"]
    return [{"v": 1, "title": "Echo", "kind": "result", "key": "echo", "topic": "test",
             "elements": [{"t": "icon", "tile": 2}, {"t": "text", "s": "Du hast gesagt:"},
                          {"t": "text", "s": f"*{text[:80]}*"},
                          {"t": "checklist", "items": [{"id": "1", "s": text[:40] or "Eintrag", "done": False},
                                                       {"id": "2", "s": "Beispiel abhaken", "done": False}]}],
             "choices": [{"label": "Erinnere mich morgen", "value": "remind-tomorrow"},
                         {"label": "Erledigt", "value": "done"}, {"label": "Später", "value": "later"}]}]


def claude_agent(prompt: str) -> list[dict]:
    system = Path(AGENT_PROMPT).read_text(encoding="utf-8") if Path(AGENT_PROMPT).exists() else ""
    cmd = ["claude", "-p", prompt, "--output-format", "json"]
    if system:
        cmd += ["--append-system-prompt", system]
    session = q("SELECT v FROM state WHERE k='session'")
    if session:
        cmd += ["--resume", session[0]["v"]]
    r = subprocess.run(cmd, cwd=AGENT_DIR, capture_output=True, text=True, timeout=3600)
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        return [error_card("Agent-Fehler", "Keine lesbare Antwort vom Agenten")]
    if out.get("session_id"):
        q("INSERT OR REPLACE INTO state VALUES ('session', ?)", (out["session_id"],))
    text = out.get("result", "") or ""
    lines = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("CARD:")]
    if lines:
        result = []
        for ln in lines:
            result += cardlib.parse_payload(ln)[0]
        return result[: cardlib.MAX_CARDS]
    return cardlib.parse_payload(text)[0]


def process_next() -> bool:
    """Bearbeitet den ältesten wartenden Job. False, wenn keiner da war."""
    rows = q("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1")
    if not rows:
        return False
    job = rows[0]
    set_status(job["id"], "running")
    try:
        if AGENT == "concierge":
            emit(job["id"], status_card("An Concierge übergeben", job["input"][:80]))
            handoff_concierge(job)
            q("UPDATE jobs SET status='waiting' WHERE id=? AND status='running'", (job["id"],))
            return True
        emit(job["id"], status_card("Arbeite daran", job["input"][:80]))
        result = echo_agent(job) if AGENT == "echo" else claude_agent(job["input"])
        for c in result:
            for v in cardlib.parse_payload(json.dumps(c), job["id"])[0]:
                emit(job["id"], v)
        set_status(job["id"], "done")
    except RuntimeError as e:
        emit(job["id"], error_card("Fehler", str(e)))
        set_status(job["id"], "error")
    except Exception as e:  # noqa: BLE001
        log.exception("Job %s fehlgeschlagen", job["id"])
        emit(job["id"], error_card("Fehler", type(e).__name__))
        set_status(job["id"], "error")
    return True


def worker():
    q("UPDATE jobs SET status='queued' WHERE status='running'")  # nach Neustart fortsetzen
    while True:
        try:
            if process_next():
                continue
        except Exception:  # noqa: BLE001
            log.exception("Worker")
        wakeup.wait(5)
        wakeup.clear()


def enqueue(job_id: str, kind: str, text: str, meta: dict | None = None):
    q("INSERT OR REPLACE INTO jobs (id, kind, input, status, created, meta) VALUES (?,?,?,?,?,?)",
      (job_id, kind, text, "queued", time.time(), json.dumps(meta or {}, ensure_ascii=False)))
    wakeup.set()


@contextlib.asynccontextmanager
async def lifespan(_app):
    if not ALLOWED_LOGINS:
        log.warning("Zugang gesperrt: PDC_ALLOWED_LOGINS ist leer. Über tailscale serve gibt es nur 403.")
    if TOKEN in ("change-me", "bitte-aendern"):
        log.warning("PDC_TOKEN ist ein Beispielwert. Bitte ein eigenes Token setzen.")
    if AGENT == "concierge" and not CARD_TOKEN:
        log.warning("PDC_CARD_TOKEN fehlt: pocket-card kann keine Karten liefern.")
    if WORKER:
        threading.Thread(target=worker, daemon=True).start()
    yield


app = FastAPI(title="pocket-concierge-poc", lifespan=lifespan)
app.add_middleware(AccessMiddleware)


# ---------- API ----------

@app.get("/health")
def health():
    return {"ok": True, "agent": AGENT, "stt": stt.provider(), "access": "open" if ALLOWED_LOGINS else "closed"}


@app.put("/rec/{rec_id}/chunk/{n}")
async def put_chunk(rec_id: str, n: int, req: Request, x_token: str | None = Header(None)):
    auth(x_token)
    rec_id = safe_id(rec_id)
    body = await req.body()
    if len(body) > CHUNK_MAX or n < 0 or n > 10000:
        raise HTTPException(413)
    rdir = DATA / "rec" / rec_id
    rdir.mkdir(exist_ok=True)
    (rdir / f"{n}.chunk").write_bytes(body)  # idempotent: gleicher Chunk überschreibt sich selbst
    q("INSERT OR IGNORE INTO jobs (id, kind, input, status, created) VALUES (?,?,?,?,?)",
      (rec_id, "voice", "", "uploading", time.time()))
    return {"ok": True, "n": n}


@app.get("/rec/{rec_id}")
def get_rec(rec_id: str, x_token: str | None = Header(None)):
    auth(x_token)
    rdir = DATA / "rec" / safe_id(rec_id)
    have = sorted(int(p.stem) for p in rdir.glob("*.chunk")) if rdir.exists() else []
    row = q("SELECT status FROM jobs WHERE id=?", (rec_id,))
    return {"have": have, "status": row[0]["status"] if row else None}


@app.post("/rec/{rec_id}/done")
async def rec_done(rec_id: str, req: Request, x_token: str | None = Header(None)):
    auth(x_token)
    rec_id = safe_id(rec_id)
    try:
        meta = json.loads((await req.body()) or b"{}")
        rate = int(meta.get("rate", 8820))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(400, "bad meta") from None
    fmt = meta.get("format", "u8")
    if fmt not in ("u8", "s16le") or not 4000 <= rate <= 48000:
        raise HTTPException(400, "bad format")
    expected = meta.get("chunks")
    have = len(list((DATA / "rec" / rec_id).glob("*.chunk")))
    if expected is not None and have != int(expected):
        raise HTTPException(409, f"have {have} of {expected}")
    row = q("SELECT status FROM jobs WHERE id=?", (rec_id,))
    if not row:
        raise HTTPException(404, "unknown recording")
    if row[0]["status"] != "uploading":
        return {"ok": True, "already": row[0]["status"]}  # doppeltes done ignorieren
    set_status(rec_id, "transcribing")
    threading.Thread(target=finish_recording, args=(rec_id, rate, fmt, bool(meta.get("signed"))), daemon=True).start()
    return {"ok": True}


@app.post("/task-text")
async def task_text(req: Request, x_token: str | None = Header(None)):
    auth(x_token)
    text = (await req.body()).decode("utf-8", "replace").strip()[:2000]
    if not text:
        raise HTTPException(400, "empty")
    job = uuid.uuid4().hex[:12]
    enqueue(job, "text", text)
    return {"job": job}


def interaction_text(data: dict, card: dict | None) -> str:
    action = data.get("action", "choose")
    value = cardlib.clean(data.get("value", ""), 64)
    item_id = cardlib.clean(data.get("item", ""), 64)
    seq = data.get("card")
    if seq is not None and card is None:
        ref = f"Karte {cardlib.clean(seq, 12)} (nicht mehr vorhanden)"
    elif card:
        parts = [f"Karte {card['id']}"]
        if card.get("key"):
            parts.append(f"Schlüssel {card['key']}")
        if card.get("topic"):
            parts.append(f"Thema {card['topic']}")
        ref = f"Karte „{card.get('title', '')}“ ({', '.join(parts)})"
    else:
        ref = "ohne Kartenbezug"
    if action in ("check", "uncheck"):
        label = item_id
        for e in (card or {}).get("elements", []):
            for it in e.get("items", []) if e.get("t") == "checklist" else []:
                if it.get("id") == item_id:
                    label = f"„{it.get('s', '')}“ ({item_id})"
        verb = "abgehakt" if action == "check" else "wieder geöffnet"
        return f"Interaktion auf {ref}: Eintrag {label} {verb}."
    label = value
    for ch in (card or {}).get("choices", []):
        if ch.get("value") == value:
            label = f"„{ch.get('label', '')}“ (Wert {value})"
    return f"Interaktion auf {ref}: Auswahl {label}."


@app.post("/interaction")
async def interaction(req: Request, x_token: str | None = Header(None)):
    auth(x_token)
    try:
        data = json.loads(await req.body())
        assert isinstance(data, dict)
    except (ValueError, AssertionError):
        raise HTTPException(400, "bad json") from None
    job = safe_id(str(data.get("id") or uuid.uuid4().hex[:12]))
    if q("SELECT 1 FROM jobs WHERE id=?", (job,)):
        return {"job": job, "already": True}
    action = data.get("action", "choose")
    if action not in ("choose", "check", "uncheck"):
        raise HTTPException(400, "bad action")
    card = get_card(data.get("card")) if data.get("card") is not None else None
    meta = {"card": data.get("card"), "action": action, "item": data.get("item"), "value": data.get("value")}
    enqueue(job, "interaction", interaction_text(data, card), meta)
    return {"job": job}


@app.get("/inbox")
def inbox(since: int = 0, limit: int = 10, x_token: str | None = Header(None)):
    auth(x_token)
    rows = q("SELECT seq, job, body, ts FROM cards WHERE seq>? ORDER BY seq LIMIT ?", (since, max(1, min(limit, 20))))
    return {"cards": [card_out(r) for r in rows], "next": rows[-1]["seq"] if rows else since}


@app.get("/events")
async def events(request: Request, since: int = 0, once: int = 0, x_token: str | None = Header(None),
                 last_event_id: str | None = Header(None)):
    """Server-Sent Events: je Karte ein Ereignis mit id = seq; fortsetzbar über since bzw. Last-Event-ID."""
    auth(x_token)
    if last_event_id and last_event_id.isdigit():
        since = max(since, int(last_event_id))

    async def stream():
        last, ticks = since, 0
        yield "retry: 3000\n\n"
        while True:
            rows = q("SELECT seq, job, body, ts FROM cards WHERE seq>? ORDER BY seq LIMIT 20", (last,))
            for r in rows:
                last = r["seq"]
                yield f"id: {last}\nevent: card\ndata: {json.dumps(card_out(r), ensure_ascii=False)}\n\n"
            if once or await request.is_disconnected():
                break
            if not rows:
                await asyncio.sleep(0.5)
                ticks += 1
                if ticks % 30 == 0:
                    yield ": ping\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/internal/cards")
async def internal_cards(req: Request, job: str = "", x_card_token: str | None = Header(None)):
    """Karten vom Concierge (pocket-card). Nur localhost, eigenes Token."""
    if not CARD_TOKEN or not hmac.compare_digest((x_card_token or "").encode(), CARD_TOKEN.encode()):
        raise HTTPException(403, "card token")
    client = req.client.host if req.client else ""
    if client not in LOCAL_HOSTS or any(h.decode() in req.headers for h in TS_HEADERS + FORWARD_HEADERS):
        raise HTTPException(403, "local only")
    body = await req.body()
    if len(body) > BODY_MAX:
        raise HTTPException(413)
    job_id = safe_id(job) if job else "concierge"
    result, repaired = cardlib.parse_payload(body, job_id)
    for c in result:
        emit(job_id, c)
    q("UPDATE jobs SET status='done' WHERE id=? AND status IN ('running','waiting')", (job_id,))
    return {"ok": True, "cards": len(result), "repaired": repaired}


@app.get("/assets/{name}")
def asset(name: str, x_token: str | None = Header(None)):
    auth(x_token)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}(\.[a-z]{2,4})?", name):
        raise HTTPException(400, "bad name")
    p = DATA / "assets" / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
