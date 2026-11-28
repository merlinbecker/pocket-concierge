"""Spracherkennung als austauschbarer Provider (PDC_STT).

none            keine Spracherkennung (Standard auf dem Host, bis etwas eingerichtet ist)
faster-whisper  lokal, optional: pip install -r requirements-whisper.txt
whisper-cli     lokal über whisper.cpp
voxtral         Mistral-API; Audio verlässt den Server nur bei diesem Provider

Fehlermeldungen enthalten nie den Key und nie den Antworttext eines fremden Dienstes.
"""
import os
import subprocess
from pathlib import Path

VOXTRAL_URL = "https://api.mistral.ai/v1/audio/transcriptions"
VOXTRAL_MODEL = "voxtral-mini-transcribe-3"


class SttError(Exception):
    """Fehler mit einer Meldung, die gefahrlos auf eine Karte darf."""


class SttNotConfigured(SttError):
    pass


_whisper = None


def provider() -> str:
    return os.environ.get("PDC_STT", "none")


def transcribe(wav: Path, transport=None) -> str:
    name = provider()
    lang = os.environ.get("PDC_LANG", "de")
    if name == "none":
        raise SttNotConfigured("Spracherkennung nicht eingerichtet")
    if name == "voxtral":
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
