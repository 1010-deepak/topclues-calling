"""Companion WebSocket Audio Bridge for Twilio Media Streams.

Deploy this service on a long-lived container (Cloud Run / Render / Fly.io).
Vercel serverless functions cannot host persistent WebSocket connections.

Flow: Twilio Media Stream (mu-law 8k) -> Gemini 2.5 Flash STT -> Gemini conversation
-> ElevenLabs Flash v2.5 TTS (ulaw_8000) -> Twilio Media Stream -> post-call remark API.
"""

import asyncio
import base64
import json
import logging
import os
import time
from typing import Any

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

try:
    from bridge.audio import pcm16_rms, pcm16_to_wav, ulaw_to_pcm16
    from bridge.clients import generate_reply, synthesize_ulaw, transcribe_audio
    from bridge.prompts import build_greeting, build_voice_system_prompt
except ModuleNotFoundError:
    from audio import pcm16_rms, pcm16_to_wav, ulaw_to_pcm16
    from clients import generate_reply, synthesize_ulaw, transcribe_audio
    from prompts import build_greeting, build_voice_system_prompt

logging.basicConfig(level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO))
logger = logging.getLogger("topclues.bridge")

SPEECH_RMS_THRESHOLD = 350.0
SILENCE_END_MS = 650
MAX_UTTERANCE_BYTES = 8 * 8000 * 2  # 8 seconds of PCM16 @ 8 kHz
MEDIA_CHUNK_BYTES = 800  # 100 ms of mu-law @ 8 kHz

app = FastAPI(title="TopClues Voice Audio Bridge", version="1.0.0")


def _load_config() -> dict[str, str]:
    return {
        "gemini_api_key": os.getenv("GEMINI_API_KEY", ""),
        "gemini_model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        "elevenlabs_api_key": os.getenv("ELEVENLABS_API_KEY", ""),
        "elevenlabs_voice_id": os.getenv("ELEVENLABS_VOICE_ID", ""),
        "elevenlabs_tts_model": os.getenv("ELEVENLABS_TTS_MODEL", "eleven_flash_v2_5"),
        "app_base_url": os.getenv("APP_BASE_URL", "").rstrip("/"),
        "app_internal_url": os.getenv("APP_INTERNAL_URL", "").rstrip("/"),
        "bridge_shared_secret": os.getenv("BRIDGE_SHARED_SECRET", ""),
    }


@app.get("/")
@app.get("/health")
@app.get("/bridge")
@app.get("/bridge/health")
async def health() -> dict[str, Any]:
    cfg = _load_config()
    return {
        "status": "ok",
        "service": "topclues-voice-bridge",
        "gemini_configured": bool(cfg["gemini_api_key"]),
        "elevenlabs_configured": bool(cfg["elevenlabs_api_key"] and cfg["elevenlabs_voice_id"]),
        "post_call_callback_configured": bool(cfg["app_internal_url"] or cfg["app_base_url"]),
        "app_binding_configured": bool(cfg["app_internal_url"]),
    }


class CallSession:
    def __init__(self, websocket: WebSocket, cfg: dict[str, str]) -> None:
        self.ws = websocket
        self.cfg = cfg
        self.stream_sid = ""
        self.call_sid = ""
        self.lead_phone = ""
        self.lead_name = ""
        self.lead_interest = ""
        self.system_prompt = build_voice_system_prompt("", "")
        self.history: list[dict[str, str]] = []
        self.transcript_lines: list[str] = []
        self.pcm_buffer = bytearray()
        self.speech_started = False
        self.silence_ms = 0
        self.total_audio_ms = 0
        self.started_at = time.monotonic()
        self.finished = False
        self.send_lock = asyncio.Lock()
        self.processing_lock = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def handle_message(self, raw: str) -> None:
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Ignoring non-JSON WebSocket message")
            return

        event = message.get("event")
        if event == "start":
            start = message.get("start") or {}
            params = start.get("customParameters") or {}
            self.stream_sid = str(start.get("streamSid") or message.get("streamSid") or "")
            self.call_sid = str(start.get("callSid") or "")
            self.lead_phone = str(params.get("lead_phone") or "")
            self.lead_name = str(params.get("lead_name") or "")
            self.lead_interest = str(params.get("lead_interest") or "")
            self.system_prompt = build_voice_system_prompt(self.lead_name, self.lead_interest)
            self.started_at = time.monotonic()
            logger.info("Media stream started callSid=%s lead=%s", self.call_sid, self.lead_phone)
            self._spawn(self._greet())

        elif event == "media":
            media = message.get("media") or {}
            payload = media.get("payload")
            if not payload:
                return
            self.total_audio_ms += 20
            try:
                mulaw = base64.b64decode(payload)
            except Exception:
                return
            pcm = ulaw_to_pcm16(mulaw)
            self.pcm_buffer.extend(pcm)
            rms = pcm16_rms(pcm)
            if rms >= SPEECH_RMS_THRESHOLD:
                self.speech_started = True
                self.silence_ms = 0
            elif self.speech_started:
                self.silence_ms += 20

            if self.speech_started and (
                self.silence_ms >= SILENCE_END_MS or len(self.pcm_buffer) >= MAX_UTTERANCE_BYTES
            ):
                self._finalize_utterance()

        elif event == "stop":
            self._finalize_utterance()
            await self.finish()

        elif event in {"connected", "mark", "dtmf"}:
            return

    def _finalize_utterance(self) -> None:
        if not self.speech_started or len(self.pcm_buffer) < 3200:
            self.pcm_buffer.clear()
            self.speech_started = False
            self.silence_ms = 0
            return
        pcm = bytes(self.pcm_buffer)
        self.pcm_buffer.clear()
        self.speech_started = False
        self.silence_ms = 0
        self._spawn(self._process_utterance(pcm))

    async def _greet(self) -> None:
        greeting = build_greeting(self.lead_name, self.lead_interest)
        self.history.append({"role": "model", "text": greeting})
        self.transcript_lines.append(f"Agent: {greeting}")
        await self._speak(greeting)

    async def _process_utterance(self, pcm: bytes) -> None:
        async with self.processing_lock:
            if not self.cfg["gemini_api_key"]:
                logger.warning("GEMINI_API_KEY missing; cannot transcribe caller audio.")
                return
            try:
                user_text = await transcribe_audio(
                    pcm16_to_wav(pcm),
                    api_key=self.cfg["gemini_api_key"],
                    model=self.cfg["gemini_model"],
                )
            except Exception:
                logger.exception("Gemini transcription failed")
                return
            if not user_text:
                return

            self.transcript_lines.append(f"User: {user_text}")
            history_snapshot = list(self.history)
            reply = ""
            try:
                reply = await generate_reply(
                    system_prompt=self.system_prompt,
                    history=history_snapshot,
                    user_text=user_text,
                    api_key=self.cfg["gemini_api_key"],
                    model=self.cfg["gemini_model"],
                )
            except Exception:
                logger.exception("Gemini reply generation failed")
                return
            if not reply:
                return

            self.history.append({"role": "user", "text": user_text})
            self.history.append({"role": "model", "text": reply})
            self.transcript_lines.append(f"Agent: {reply}")
            await self._speak(reply)

    async def _send_json(self, payload: dict[str, Any]) -> None:
        async with self.send_lock:
            try:
                await self.ws.send_text(json.dumps(payload))
            except Exception:
                logger.debug("WebSocket send failed (call may have ended)")

    async def _speak(self, text: str) -> None:
        if not self.stream_sid or not text.strip():
            return
        if not (self.cfg["elevenlabs_api_key"] and self.cfg["elevenlabs_voice_id"]):
            logger.warning("ElevenLabs credentials missing; cannot synthesize reply audio.")
            return
        try:
            audio = await synthesize_ulaw(
                text=text,
                api_key=self.cfg["elevenlabs_api_key"],
                voice_id=self.cfg["elevenlabs_voice_id"],
                model_id=self.cfg["elevenlabs_tts_model"],
            )
        except Exception:
            logger.exception("ElevenLabs TTS failed")
            return
        if not audio:
            return

        await self._send_json({"event": "clear", "streamSid": self.stream_sid})
        for start in range(0, len(audio), MEDIA_CHUNK_BYTES):
            chunk = audio[start : start + MEDIA_CHUNK_BYTES]
            await self._send_json(
                {
                    "event": "media",
                    "streamSid": self.stream_sid,
                    "media": {"payload": base64.b64encode(chunk).decode("ascii")},
                }
            )
            await asyncio.sleep(0.08)
        await self._send_json(
            {
                "event": "mark",
                "streamSid": self.stream_sid,
                "mark": {"name": "agent_turn_end"},
            }
        )

    async def finish(self) -> None:
        if self.finished:
            return
        self.finished = True

        for task in list(self.tasks):
            if task is asyncio.current_task():
                continue
            task.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)

        duration_secs = int(round(time.monotonic() - self.started_at))
        if not duration_secs and self.total_audio_ms:
            duration_secs = self.total_audio_ms // 1000

        base_url = self.cfg["app_internal_url"] or self.cfg["app_base_url"]
        if not base_url or not self.lead_phone:
            logger.info(
                "Call finished without post-call callback (APP_INTERNAL_URL/APP_BASE_URL or lead_phone missing)."
            )
            return
        if not self.transcript_lines:
            logger.info("No transcript captured; skipping post-call callback.")
            return

        headers = {"Content-Type": "application/json"}
        if self.cfg["bridge_shared_secret"]:
            headers["X-Bridge-Token"] = self.cfg["bridge_shared_secret"]
        payload = {
            "phone": self.lead_phone,
            "call_status": "completed",
            "duration_secs": duration_secs,
            "transcript": "\n".join(self.transcript_lines),
            "recording_url": "",
            "call_sid": self.call_sid,
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(f"{base_url}/api/call-status", json=payload, headers=headers)
                resp.raise_for_status()
            logger.info("Posted post-call transcript to %s/api/call-status", base_url)
        except Exception:
            logger.exception("Failed to post post-call transcript")


@app.websocket("/media-stream")
@app.websocket("/bridge/media-stream")
async def media_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    cfg = _load_config()
    session = CallSession(websocket, cfg)
    try:
        while True:
            message = await websocket.receive_text()
            await session.handle_message(message)
    except WebSocketDisconnect:
        logger.info("Twilio WebSocket disconnected callSid=%s", session.call_sid)
    except Exception:
        logger.exception("Media stream error")
    finally:
        await session.finish()
