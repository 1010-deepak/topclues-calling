import logging
from typing import Any

import httpx

from app.config import Settings
from app.utils import normalize_indian_phone

logger = logging.getLogger(__name__)


class WatiService:
    """Adapter for Wati WhatsApp Business API template messaging."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.wati_api_endpoint and self.settings.wati_api_token)

    async def send_template_message(
        self,
        to_phone: str,
        template_name: str,
        parameters: list[dict[str, str]] | None = None,
        broadcast_name: str = "",
    ) -> dict[str, Any]:
        """Send an approved WhatsApp template message via Wati API."""
        normalized_phone = normalize_indian_phone(to_phone).lstrip("+")

        if not self.is_configured:
            logger.warning(
                "Wati credentials not configured (pending). Skipping WhatsApp message to %s",
                normalized_phone,
            )
            return {
                "status": "skipped_pending_credentials",
                "provider": "wati",
                "to": normalized_phone,
                "template": template_name,
            }

        base_url = self.settings.wati_api_endpoint.rstrip("/")
        url = f"{base_url}/api/v1/sendTemplateMessage"
        params = {"whatsappNumber": normalized_phone}

        token = self.settings.wati_api_token.strip()
        auth_header = token if token.lower().startswith("bearer ") else f"Bearer {token}"
        headers = {
            "Authorization": auth_header,
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "template_name": template_name,
            "broadcast_name": broadcast_name or self.settings.wati_broadcast_name,
            "parameters": parameters or [],
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, params=params, headers=headers, json=payload)
            resp.raise_for_status()
            result = resp.json()
            logger.info("Sent Wati template=%s to %s", template_name, normalized_phone)
            return result
