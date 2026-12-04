"""Opus-Aufnahmen des Playdate (Spec 049): Container PDOP → 16-Bit-WAV für die Transkription.

Dekodiert über ctypes mit der System-libopus (Debian/Ubuntu: Paket ``libopus0``, installiert
``host/setup-host.sh``). Fehlt sie, meldet ``available()`` False; pocket-server lehnt dann ``done``
mit ``format: "opus"`` mit 415 ab (die Aufnahme bleibt im Puffer des Geräts) und schreibt eine
Zeile ins Journal. Pfad überschreiben (Entwicklung, Tests): ``PDC_LIBOPUS=/pfad/libopus.so.0``.

Format PDOP v1 (big-endian), siehe ``playdate/kern/c/opusrec_core.h``:
``"PDOP" | u8 Version 1 | u8 Rahmen-ms | u32 Rate | u16 reserviert``, dann je Paket
``u16 Länge`` + Daten. Bit 15 der Länge: Rückfall-Paket mit PCM (signed 8 Bit, halbe Rate),
wenn der Encoder während der Aufnahme scheiterte. Ein abgeschnittenes letztes Paket (Absturz
während der Aufnahme) fällt weg.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import struct
import threading
import wave
from pathlib import Path

MAGIC = b"PDOP"
HEADER = struct.Struct(">4sBBIH")
MAX_SECONDS = 15 * 60          # Schutz gegen übergroße Dateien
MAX_FRAME = 5760               # 120 ms bei 48 kHz, größtes Opus-Paket
OPUS_APPLICATION_VOIP = 2048
OPUS_SET_BITRATE_REQUEST = 4002
OPUS_SET_BANDWIDTH_REQUEST = 4008
OPUS_BANDWIDTH_WIDEBAND = 1103

_lib = None
_lib_error = ""
_lock = threading.Lock()


class OpusError(ValueError):
    """Datei kaputt oder nicht dekodierbar."""


class OpusUnavailable(RuntimeError):
    """libopus fehlt auf dem Server."""


def _load():
    global _lib, _lib_error
    with _lock:
        if _lib is not None or _lib_error:
            return _lib
        path = os.environ.get("PDC_LIBOPUS") or ctypes.util.find_library("opus") or "libopus.so.0"
        try:
            lib = ctypes.CDLL(path)
            lib.opus_decoder_create.restype = ctypes.c_void_p
            lib.opus_decoder_create.argtypes = [ctypes.c_int32, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
            lib.opus_decode.restype = ctypes.c_int
            lib.opus_decode.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int32,
                                        ctypes.POINTER(ctypes.c_int16), ctypes.c_int, ctypes.c_int]
            lib.opus_decoder_destroy.argtypes = [ctypes.c_void_p]
            lib.opus_encoder_create.restype = ctypes.c_void_p
            lib.opus_encoder_create.argtypes = [ctypes.c_int32, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
            lib.opus_encode.restype = ctypes.c_int32
            lib.opus_encode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_int,
                                        ctypes.c_char_p, ctypes.c_int32]
            lib.opus_encoder_destroy.argtypes = [ctypes.c_void_p]
            lib.opus_get_version_string.restype = ctypes.c_char_p
            _lib = lib
        except (OSError, AttributeError) as e:
            _lib_error = f"libopus nicht gefunden ({type(e).__name__}); Paket libopus0 installieren"
        return _lib


def available() -> bool:
    return _load() is not None


def problem() -> str:
    _load()
    return _lib_error


def version() -> str:
    lib = _load()
    return lib.opus_get_version_string().decode() if lib else ""


def parse(data: bytes) -> tuple[int, int, list[tuple[bool, bytes]]]:
    """PDOP → (Rate, Rahmen-ms, [(ist_pcm, Daten)]). Abgeschnittenes Ende fällt weg."""
    if len(data) < HEADER.size:
        raise OpusError("Datei zu kurz")
    magic, ver, frame_ms, rate, _ = HEADER.unpack_from(data)
    if magic != MAGIC or ver != 1:
        raise OpusError("kein PDOP v1")
    if rate not in (8000, 12000, 16000, 24000, 48000) or not 2 <= frame_ms <= 120:
        raise OpusError("Rate oder Rahmen ungültig")
    packets, pos = [], HEADER.size
    while pos + 2 <= len(data):
        (n,) = struct.unpack_from(">H", data, pos)
        pcm, size = bool(n & 0x8000), n & 0x7FFF
        if pos + 2 + size > len(data):
            break
        packets.append((pcm, data[pos + 2:pos + 2 + size]))
        pos += 2 + size
    return rate, frame_ms, packets


def decode(data: bytes) -> tuple[bytes, int]:
    """PDOP → (PCM s16le mono, Rate)."""
    lib = _load()
    if lib is None:
        raise OpusUnavailable(_lib_error)
    rate, frame_ms, packets = parse(data)
    err = ctypes.c_int(0)
    dec = lib.opus_decoder_create(rate, 1, ctypes.byref(err))
    if err.value != 0 or not dec:
        raise OpusError(f"Decoder: Fehler {err.value}")
    buf = (ctypes.c_int16 * MAX_FRAME)()
    out = bytearray()
    limit = rate * MAX_SECONDS * 2
    try:
        for pcm, payload in packets:
            if pcm:
                out += _pcm8_up(payload)
            else:
                n = lib.opus_decode(dec, payload, len(payload), buf, MAX_FRAME, 0)
                if n < 0:   # kaputtes Paket: Verlustverdeckung statt Abbruch
                    n = lib.opus_decode(dec, None, 0, buf, rate * frame_ms // 1000, 0)
                if n > 0:
                    out += bytes(memoryview(buf).cast("B")[: n * 2])
            if len(out) > limit:
                raise OpusError("Aufnahme zu lang")
    finally:
        lib.opus_decoder_destroy(dec)
    return bytes(out), rate


def _pcm8_up(payload: bytes) -> bytes:
    """Rückfall-Paket: signed 8 Bit mit halber Rate → s16le, linear verdoppelt."""
    vals = [(b - 256 if b > 127 else b) << 8 for b in payload]
    out = bytearray()
    for i, v in enumerate(vals):
        nxt = vals[i + 1] if i + 1 < len(vals) else v
        out += struct.pack("<hh", v, (v + nxt) // 2)
    return bytes(out)


def to_wav(src: Path, wav: Path) -> int:
    """PDOP-Datei → WAV (16 Bit mono, Rate aus der Datei). Liefert die Zahl der Samples."""
    pcm, rate = decode(src.read_bytes())
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return len(pcm) // 2


def encode(pcm16: bytes, rate: int = 16000, bitrate: int = 12000, frame_ms: int = 20,
           pcm_from: int | None = None) -> bytes:
    """PCM s16le → PDOP (für Tests und Werkzeuge). Ab Rahmen ``pcm_from`` Rückfall-Pakete wie
    beim Encoder-Fehler auf dem Gerät."""
    lib = _load()
    if lib is None:
        raise OpusUnavailable(_lib_error)
    err = ctypes.c_int(0)
    enc = lib.opus_encoder_create(rate, 1, OPUS_APPLICATION_VOIP, ctypes.byref(err))
    if err.value != 0 or not enc:
        raise OpusError(f"Encoder: Fehler {err.value}")
    ctl = lib.opus_encoder_ctl
    ctl(ctypes.c_void_p(enc), OPUS_SET_BITRATE_REQUEST, ctypes.c_int32(bitrate))
    ctl(ctypes.c_void_p(enc), OPUS_SET_BANDWIDTH_REQUEST, ctypes.c_int32(OPUS_BANDWIDTH_WIDEBAND))
    n = rate * frame_ms // 1000
    out = bytearray(HEADER.pack(MAGIC, 1, frame_ms, rate, 0))
    pkt = ctypes.create_string_buffer(1500)
    samples = struct.unpack(f"<{len(pcm16) // 2}h", pcm16[: len(pcm16) // 2 * 2])
    try:
        for k, i in enumerate(range(0, len(samples), n)):
            frame = list(samples[i:i + n]) + [0] * max(0, n - len(samples[i:i + n]))
            if pcm_from is not None and k >= pcm_from:
                half = bytes(((frame[2 * j] + frame[2 * j + 1]) // 2 >> 8) & 0xFF for j in range(n // 2))
                out += struct.pack(">H", 0x8000 | len(half)) + half
                continue
            arr = (ctypes.c_int16 * n)(*frame)
            size = lib.opus_encode(enc, arr, n, pkt, len(pkt))
            if size < 0:
                raise OpusError(f"opus_encode: {size}")
            out += struct.pack(">H", size) + pkt.raw[:size]
    finally:
        lib.opus_encoder_destroy(enc)
    return bytes(out)
