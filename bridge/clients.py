"""Minimal REST clients for Gemini 2.5 Flash (STT + chat) and ElevenLabs Flash v2.5 TTS."""

import base64
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
ELEVENLABS_TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"


async def transcribe_audio(
    wav_bytes: bytes,
    api_key: str,
    model: str = "gemini-2.5-flash",
    timeout: float = 30.0,
) -> str:
    """Transcribe a short WAV utterance using Gemini's native audio understanding."""
    if not api_key:
        return ""
    url = GEMINI_URL.format(model=model)
    payload: dict[str, Any] = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Transcribe the following phone call audio verbatim in its original language. "
                            "Return only the spoken words, no notes. If there is no intelligible speech, return an empty string."
                        )
                    },
                    {
                        "inline_data": {
                            "mime_type": "audio/wav",
                            "data": base64.b64encode(wav_bytes).decode("ascii"),
                        }
                    },
                ],
            }
        ],
        "generationConfig": {"temperature": 0.0},
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, params={"key": api_key}, json=payload)
        resp.raise_for_status()
        data = resp.json()

    text = _extract_gemini_text(data).strip()
    if text.lower() in {"empty", '""', "''"}:
        return ""
    return text


async def generate_reply(
    system_prompt: str,
    history: list[dict[str, str]],
    user_text: str,
    api_key: str,
    model: str = "gemini-2.5-flash",
    timeout: float = 20.0,
) -> str:
    """Generate the next short spoken agent reply with Gemini 2.5 Flash."""
    if not api_key:
        return ""
    url = GEMINI_URL.format(model=model)
    contents: list[dict[str, Any]] = []
    for turn in history:
        role = "model" if turn.get("role") == "model" else "user"
        contents.append({"role": role, "parts": [{"text": turn.get("text", "")}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    payload: dict[str, Any] = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 120},
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, params={"key": api_key}, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return _extract_gemini_text(data).strip()


async def synthesize_ulaw(
    text: str,
    api_key: str,
    voice_id: str,
    model_id: str = "eleven_flash_v2_5",
    timeout: float = 25.0,
) -> bytes:
    """Synthesize speech as 8 kHz mu-law audio (ulaw_8000) ready for Twilio Media Streams."""
    if not api_key or not voice_id or not text.strip():
        return b""
    url = ELEVENLABS_TTS_URL.format(voice_id=voice_id)
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/basic",
    }
    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, params={"output_format": "ulaw_8000"}, headers=headers, json=payload)
        resp.raise_for_status()
        return resp.content


def _extract_gemini_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(str(part.get("text") or "") for part in parts)
