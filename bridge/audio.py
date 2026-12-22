"""Pure-Python G.711 mu-law helpers for Twilio Media Streams (8 kHz mono)."""

import io
import struct
import sys
import wave
from array import array

_ULAW_TABLE: list[int] = []
for _i in range(256):
    _u = ~_i & 0xFF
    _t = ((_u & 0x0F) << 3) + 0x84
    _t <<= (_u & 0x70) >> 4
    _t -= 0x84
    _ULAW_TABLE.append(-_t if (_u & 0x80) else _t)


def ulaw_to_pcm16(mulaw_bytes: bytes) -> bytes:
    samples = array("h", (_ULAW_TABLE[b] for b in mulaw_bytes))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples.tobytes()


def pcm16_rms(pcm_bytes: bytes) -> float:
    count = len(pcm_bytes) // 2
    if count == 0:
        return 0.0
    samples = array("h")
    samples.frombytes(pcm_bytes[: count * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    total = sum(abs(s) for s in samples)
    return total / count


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
    return buf.getvalue()
