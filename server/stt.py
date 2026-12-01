"""Spracherkennung als austauschbarer Provider (PDC_STT).

none            keine Spracherkennung (Standard auf dem Host, bis etwas eingerichtet ist)
faster-whisper  lokal, optional: pip install -r requirements-whisper.txt
whisper-cli     lokal über whisper.cpp
voxtral         Mistral-API; Audio verlässt den Server nur bei diesem Provider

Voxtral über den Rechte-Broker (Spec 029): Ist ``PDC_VOXTRAL_ZUGANG=<name>`` gesetzt (Vorschlag ``mistral``),
geht der Request per ``pocket-secret http <name> POST /v1/audio/transcriptions`` an den Broker. Er erkennt
pocket-server an der cgroup als ``dienst:pocket-server``, prüft die Freigabe und setzt den Key ein; der Dienst
sieht den Key nie. Ohne die Variable gilt der alte Weg mit ``MISTRAL_API_KEY`` aus der Umgebung (veraltet).

Fehlermeldungen enthalten nie den Key und nie den Antworttext eines fremden Dienstes.
"""
import json
import logging
import os
import re
import shlex
import subprocess
import tempfile
import threading
import urllib.parse
from pathlib import Path

VOXTRAL_URL = "https://api.mistral.ai/v1/audio/transcriptions"
VOXTRAL_MODEL = "voxtral-mini-transcribe-3"
ZUGANG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")    # wie SECRET_NAME im Broker
BROKER_MAX_UPLOAD = 20 * 1024 * 1024                # Grenze des Brokers (Standard von ``max_upload``)
SECRET_TIMEOUT = 150                                # der Broker wartet höchstens 60 s auf Mistral
PURPOSE = "Sprachaufnahmen mit Voxtral transkribieren (pocket-server, Spec 029)"
IDENTITY = "dienst:pocket-server"

log = logging.getLogger("pdc.stt")


class SttError(Exception):
    """Fehler mit einer Meldung, die gefahrlos auf eine Karte darf."""


class SttNotConfigured(SttError):
    pass


_whisper = None


def provider() -> str:
    return os.environ.get("PDC_STT", "none")


def voxtral_zugang() -> str:
    """Name des HTTP-Zugangs im Broker (leer = alter Weg über MISTRAL_API_KEY)."""
    return os.environ.get("PDC_VOXTRAL_ZUGANG", "").strip()


def route() -> str:
    """Für /health: über welchen Weg Voxtral geht (nie der Key)."""
    if provider() != "voxtral":
        return ""
    if voxtral_zugang():
        return f"broker:{voxtral_zugang()[:63]}"
    return "umgebung" if os.environ.get("MISTRAL_API_KEY") else "kein-key"


def transcribe(wav: Path, transport=None) -> str:
    name = provider()
    lang = os.environ.get("PDC_LANG", "de")
    if name == "none":
        raise SttNotConfigured("Spracherkennung nicht eingerichtet")
    if name == "voxtral":
        if voxtral_zugang():
            return transcribe_voxtral_broker(wav, lang)
        return transcribe_voxtral(wav, lang, transport=transport)
    if name == "whisper-cli":
        cli = os.environ.get("PDC_WHISPER_CLI", "whisper-cli")
        try:
            r = subprocess.run([cli, "-l", lang, "-nt", "-f", str(wav)], capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise SttError(f"whisper-cli nicht nutzbar ({type(e).__name__})") from None
        return r.stdout.strip()
    if name == "faster-whisper":
        global _whisper
        if _whisper is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                raise SttNotConfigured("faster-whisper nicht installiert") from None
            _whisper = WhisperModel(os.environ.get("PDC_WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        segments, _ = _whisper.transcribe(str(wav), language=lang, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()
    raise SttNotConfigured(f"Unbekannter Provider: {name[:20]}")


def transcribe_voxtral(wav: Path, lang: str, transport=None) -> str:
    """POST /v1/audio/transcriptions (Multipart: model, file, language) → Feld "text"."""
    import httpx

    key = os.environ.get("MISTRAL_API_KEY", "").strip()
    if not key:
        raise SttNotConfigured("Spracherkennung nicht eingerichtet (kein Key)")
    url = os.environ.get("PDC_VOXTRAL_URL", VOXTRAL_URL)
    model = os.environ.get("PDC_VOXTRAL_MODEL", VOXTRAL_MODEL)
    data = {"model": model}
    if lang:
        data["language"] = lang
    try:
        with httpx.Client(timeout=60, transport=transport) as client:
            with wav.open("rb") as f:
                r = client.post(url, headers={"Authorization": f"Bearer {key}"}, data=data,
                                files={"file": ("audio.wav", f, "audio/wav")})
    except httpx.TimeoutException:
        raise SttError("Transkription: Zeitüberschreitung") from None
    except httpx.HTTPError as e:
        raise SttError(f"Transkription: Verbindung fehlgeschlagen ({type(e).__name__})") from None
    if r.status_code != 200:
        raise SttError(f"Transkription fehlgeschlagen (HTTP {r.status_code})")
    try:
        text = r.json().get("text", "")
    except ValueError:
        raise SttError("Transkription: unlesbare Antwort") from None
    return text.strip() if isinstance(text, str) else ""


# ---------- Voxtral über den Rechte-Broker (Spec 029) ----------

_state_lock = threading.Lock()


def _state_path() -> Path:
    if os.environ.get("PDC_STT_STATE"):
        return Path(os.path.expanduser(os.environ["PDC_STT_STATE"]))
    return Path(os.path.expanduser(os.environ.get("PDC_DATA", "./data"))) / "stt-broker.json"


def _load_state() -> dict:
    try:
        d = json.loads(_state_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(d: dict) -> None:
    p = _state_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.tmp")
        tmp.write_text(json.dumps(d, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except OSError as e:
        log.warning("stt: Zustand nicht schreibbar (%s)", e.strerror)


def _cmd(var: str, default: str) -> list[str]:
    return shlex.split(os.environ.get(var) or default)


def multipart(wav: Path, model: str, lang: str) -> tuple[bytes, str]:
    """Body und Content-Type (mit boundary) wie beim direkten Weg: Felder model, language, file."""
    import httpx

    data = {"model": model}
    if lang:
        data["language"] = lang
    req = httpx.Request("POST", "http://broker.invalid/", data=data,
                        files={"file": ("audio.wav", wav.read_bytes(), "audio/wav")})
    return req.read(), req.headers["content-type"]


def broker_outcome(rc: int, stderr: str) -> tuple[str, str, int]:
    """Exit-Code und stderr von ``pocket-secret http`` → (Art, Fehlercode des Brokers, HTTP-Status des Ziels)."""
    m = re.search(r"^pocket-secret: ([A-Za-z_?]+):", stderr, re.M)
    code = m.group(1) if m else ""
    statuses = re.findall(r"^HTTP (\d{3})", stderr, re.M)
    http = int(statuses[-1]) if statuses else 0
    if rc == 1 and http:
        return "http", code, http
    if rc == 75:
        return ("rate_limited" if code == "rate_limited" else "sealed"), code, 0
    if rc == 77:
        return "noperm", code, 0
    if rc in (1, 69):
        return "unreachable", code, 0
    return "usage", code, 0


def transcribe_voxtral_broker(wav: Path, lang: str) -> str:
    """POST /v1/audio/transcriptions über ``pocket-secret http``; der Key bleibt im Broker."""
    name = voxtral_zugang()
    if not ZUGANG_RE.fullmatch(name):
        raise SttNotConfigured("Spracherkennung: PDC_VOXTRAL_ZUGANG ungültig")
    if os.environ.get("MISTRAL_API_KEY"):
        log.warning("stt: MISTRAL_API_KEY wird ignoriert (Zugang %s im Broker), bitte aus server.env entfernen", name)
    path = urllib.parse.urlsplit(os.environ.get("PDC_VOXTRAL_URL", VOXTRAL_URL)).path or "/v1/audio/transcriptions"
    model = os.environ.get("PDC_VOXTRAL_MODEL", VOXTRAL_MODEL)
    try:
        body, ctype = multipart(wav, model, lang)
    except OSError:
        raise SttError("Aufnahme nicht lesbar") from None
    if len(body) > BROKER_MAX_UPLOAD:
        raise SttError("Aufnahme zu lang für die Transkription (höchstens etwa 10 Minuten)")
    with tempfile.TemporaryDirectory(prefix="pdc-stt-") as td:
        src, out = Path(td) / "body", Path(td) / "antwort"
        src.write_bytes(body)
        cmd = [*_cmd("PDC_SECRET_CMD", "pocket-secret"), "http", name, "POST", path, "--data-file", str(src),
               "--header", f"Content-Type: {ctype}", "--header", "Accept: application/json", "-o", str(out)]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=SECRET_TIMEOUT, check=False)
            rc, err = p.returncode, p.stderr.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            raise SttError("Transkription: Zeitüberschreitung") from None
        except OSError:
            rc, err = 69, ""
        answer = out.read_bytes() if rc == 0 and out.exists() else b""
    if rc == 0:
        _settled(name)
        try:
            text = json.loads(answer or b"{}").get("text", "")
        except (ValueError, AttributeError):
            raise SttError("Transkription: unlesbare Antwort") from None
        return text.strip() if isinstance(text, str) else ""
    kind, code, http = broker_outcome(rc, err)
    log.warning("stt: Zugang %s: %s (Exit-Code %s%s%s)", name, kind, rc, f", {code}" if code else "",
                f", HTTP {http}" if http else "")
    if kind == "http":
        raise SttError(f"Transkription fehlgeschlagen (HTTP {http})")
    if kind == "rate_limited":
        raise SttError("Transkription: zu viele Anfragen, bitte gleich nochmal")
    if kind == "sealed":
        _notify(name, "sealed", "Transkription: Der Rechte-Broker ist versiegelt bzw. nicht bereit "
                f"({code or 'sealed'}). Sprachaufnahmen scheitern, bis der Tresor auf /broker/ entsperrt ist; "
                "danach die Aufnahme erneut senden.")
        raise SttError("Transkription wartet: Rechte-Broker versiegelt")
    if kind == "noperm" and code == "no_grant":
        req = _request(name)
        _notify(name, "no_grant", f"Transkription: pocket-server (Identität {IDENTITY}) hat keine Freigabe für den "
                f"Zugang „{name}“. {req or 'Eine Anfrage wird gestellt.'} Bitte den Nutzer, sie auf /broker/ zu "
                "bestätigen (Dauer bis Widerruf); danach geht die nächste Aufnahme durch.")
        raise SttError("Transkription: Freigabe für den Zugang fehlt (/broker/)")
    if kind == "noperm":
        _notify(name, f"noperm:{code}", f"Transkription: Der Zugang „{name}“ ist nicht nutzbar ({code or '?'}). "
                "Sperre, Name und Bindung (POST /v1/audio/transcriptions) auf /broker/ prüfen.")
        raise SttError(f"Transkription: Zugang nicht erlaubt ({code or '?'})")
    if kind == "unreachable":
        raise SttError("Transkription: Rechte-Broker nicht erreichbar")
    raise SttError("Transkription: Aufruf vom Broker abgelehnt")


def _settled(name: str) -> None:
    """Nach Erfolg: Anfrage und Hinweise vergessen, damit ein späterer Fehler wieder gemeldet wird."""
    with _state_lock:
        st = _load_state()
        if name in st:
            st.pop(name)
            _save_state(st)


def _request(name: str) -> str:
    """Höchstens eine Anfrage je Zugang an den Broker (bis zum nächsten Erfolg)."""
    with _state_lock:
        st = _load_state()
        z = st.setdefault(name, {})
        if z.get("requested"):
            return "Die Anfrage ist gestellt."
        cmd = [*_cmd("PDC_SECRET_CMD", "pocket-secret"), "request", name, "--zweck", PURPOSE,
               "--dauer", "unbefristet"]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        if p.returncode != 0:
            log.warning("stt: Anfrage für %s gescheitert (Exit-Code %s)", name, p.returncode)
            return ""
        z["requested"] = True
        _save_state(st)
        m = re.search(r"#(\d+)", p.stdout.decode("utf-8", "replace"))
        log.info("stt: Anfrage für %s gestellt%s, Identität %s", name, f" (#{m.group(1)})" if m else "", IDENTITY)
        return f"Anfrage #{m.group(1)} ist gestellt." if m else "Eine Anfrage ist gestellt."


def _notify(name: str, kind: str, text: str) -> None:
    """Höchstens ein Hinweis je Zugang und Fehlerart an den Concierge (bis zum nächsten Erfolg)."""
    with _state_lock:
        st = _load_state()
        z = st.setdefault(name, {})
        if z.get("notified") == kind:
            return
        cmd = [*_cmd("PDC_INBOX_CMD", "pocket-inbox"), "--to", "concierge", "--from", "concierge",
               "--kind", "inbox", text]
        try:
            ok = subprocess.run(cmd, capture_output=True, timeout=30, check=False).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        if ok:
            z["notified"] = kind
            _save_state(st)
            log.info("stt: Hinweis an den Concierge (%s, %s)", name, kind)
