import logging
from typing import Any

import httpx

from app.config import Settings
from app.utils import normalize_indian_phone

logger = logging.getLogger(__name__)

ELEVENLABS_OUTBOUND_CALL_URL = "https://api.elevenlabs.io/v1/convai/twilio/outbound-call"


class ElevenLabsService:
    """Adapter for ElevenLabs Conversational AI + Twilio Outbound Calling."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def is_configured(self) -> bool:
        return bool(
            self.settings.elevenlabs_api_key
            and self.settings.elevenlabs_agent_id
            and self.settings.elevenlabs_agent_phone_number_id
        )

    async def trigger_outbound_call(
        self,
        lead_id: str,
        lead_name: str,
        phone: str,
        campaign: str = "",
    ) -> dict[str, Any]:
        """Initiate an outbound AI voice call via ElevenLabs Conversational AI + Twilio."""
        normalized_phone = normalize_indian_phone(phone)

        if not self.is_configured:
            logger.warning(
                "ElevenLabs credentials not configured (pending). Skipping call for lead_id=%s phone=%s",
                lead_id,
                normalized_phone,
            )
            return {
                "status": "skipped_pending_credentials",
                "lead_id": lead_id,
                "to_number": normalized_phone,
            }

        headers = {
            "xi-api-key": self.settings.elevenlabs_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "agent_id": self.settings.elevenlabs_agent_id,
            "agent_phone_number_id": self.settings.elevenlabs_agent_phone_number_id,
            "to_number": normalized_phone,
            "conversation_initiation_client_data": {
                "dynamic_variables": {
                    "lead_id": lead_id,
                    "lead_name": lead_name,
                    "campaign": campaign or "our recent offer",
                }
            },
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(ELEVENLABS_OUTBOUND_CALL_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            logger.info("Triggered ElevenLabs outbound call for lead_id=%s response=%s", lead_id, data)
            return data
