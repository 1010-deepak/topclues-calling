import logging
from typing import Any
from xml.sax.saxutils import escape

import httpx

from app.config import Settings
from app.utils import normalize_indian_phone

logger = logging.getLogger(__name__)

TWILIO_API_BASE = "https://api.twilio.com/2010-04-01"


def build_stream_twiml(
    wss_url: str,
    lead_phone: str = "",
    lead_name: str = "",
    lead_interest: str = "",
) -> str:
    """Build TwiML that opens a bidirectional Media Stream to the audio bridge."""
    params = ""
    if lead_phone:
        params += f'<Parameter name="lead_phone" value="{escape(lead_phone)}" />'
    if lead_name:
        params += f'<Parameter name="lead_name" value="{escape(lead_name)}" />'
    if lead_interest:
        params += f'<Parameter name="lead_interest" value="{escape(lead_interest)}" />'
    safe_url = escape(wss_url, {'"': "&quot;"})
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<Response><Connect><Stream url="{safe_url}">{params}</Stream></Connect></Response>'
    )


class TwilioVoiceService:
    """Adapter for Twilio outbound calling + Media Streams TwiML."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def is_configured(self) -> bool:
        return bool(
            self.settings.twilio_account_sid
            and self.settings.twilio_auth_token
            and self.settings.twilio_phone_number
        )

    async def trigger_outbound_call(
        self,
        to_phone: str,
        lead_phone: str = "",
        lead_name: str = "",
        lead_interest: str = "",
    ) -> dict[str, Any]:
        """Start an outbound Twilio call whose TwiML connects audio to the bridge."""
        try:
            normalized = normalize_indian_phone(to_phone)
        except ValueError:
            normalized = to_phone.strip()

        if not self.is_configured or not self.settings.voice_stream_wss_url:
            logger.warning(
                "Twilio credentials or VOICE_STREAM_WSS_URL not configured (pending). Skipping call to %s",
                normalized,
            )
            return {
                "status": "skipped_pending_credentials",
                "provider": "twilio",
                "to": normalized,
            }

        twiml = build_stream_twiml(
            wss_url=self.settings.voice_stream_wss_url,
            lead_phone=lead_phone or normalized,
            lead_name=lead_name,
            lead_interest=lead_interest,
        )

        form: list[tuple[str, str]] = [
            ("From", self.settings.twilio_phone_number),
            ("To", normalized),
            ("Twiml", twiml),
            ("Record", "true"),
            ("Timeout", "25"),
        ]
        if self.settings.app_base_url:
            base = self.settings.app_base_url.rstrip("/")
            form.extend(
                [
                    ("StatusCallback", f"{base}/api/call-status"),
                    ("StatusCallbackMethod", "POST"),
                    ("StatusCallbackEvent", "initiated"),
                    ("StatusCallbackEvent", "ringing"),
                    ("StatusCallbackEvent", "answered"),
                    ("StatusCallbackEvent", "completed"),
                ]
            )

        url = f"{TWILIO_API_BASE}/Accounts/{self.settings.twilio_account_sid}/Calls.json"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                url,
                auth=(self.settings.twilio_account_sid, self.settings.twilio_auth_token),
                data=form,
            )
            resp.raise_for_status()
            data = resp.json()
            logger.info("Triggered Twilio call to %s CallSid=%s", normalized, data.get("sid"))
            return {
                "status": "dispatched",
                "provider": "twilio",
                "to": normalized,
                "call_sid": data.get("sid"),
                "twilio_status": data.get("status"),
                "response": data,
            }
