import logging
from typing import Any

import httpx

from app.config import Settings
from app.models import LeadRecord
from app.utils import normalize_indian_phone, now_ist

logger = logging.getLogger(__name__)


class MetaService:
    """Adapter for Meta Lead Ads Graph API and WhatsApp Cloud API."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base_url = f"https://graph.facebook.com/{settings.meta_graph_api_version}"

    @property
    def is_lead_api_configured(self) -> bool:
        return bool(self.settings.meta_page_access_token)

    @property
    def is_whatsapp_configured(self) -> bool:
        return bool(self.settings.whatsapp_phone_number_id and self.settings.whatsapp_access_token)

    async def fetch_lead_details(self, leadgen_id: str) -> LeadRecord | None:
        """Fetch full lead details from Meta Graph API for a leadgen_id."""
        if not self.is_lead_api_configured:
            logger.warning("META_PAGE_ACCESS_TOKEN not configured (pending). Cannot fetch leadgen_id=%s", leadgen_id)
            return None

        url = f"{self.base_url}/{leadgen_id}"
        params = {
            "access_token": self.settings.meta_page_access_token,
            "fields": "id,created_time,field_data,ad_name,campaign_name,form_id",
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        return self.parse_graph_lead(data)

    @staticmethod
    def parse_graph_lead(data: dict[str, Any]) -> LeadRecord:
        """Parse Meta Graph API lead payload into a normalized LeadRecord."""
        lead_id = str(data.get("id", ""))
        created_time = data.get("created_time") or now_ist().isoformat()
        campaign = data.get("campaign_name") or data.get("ad_name") or ""

        field_map: dict[str, str] = {}
        extra_answers: list[str] = []
        for item in data.get("field_data", []):
            fname = str(item.get("name", "")).lower().strip()
            values = item.get("values") or []
            val = str(values[0]).strip() if values else ""
            field_map[fname] = val
            if fname not in {"full_name", "first_name", "name", "phone_number", "phone", "email"} and val:
                extra_answers.append(f"{fname}: {val}")

        name = field_map.get("full_name") or field_map.get("first_name") or field_map.get("name") or "Prospect"
        raw_phone = field_map.get("phone_number") or field_map.get("phone") or ""
        try:
            phone = normalize_indian_phone(raw_phone)
        except ValueError:
            phone = raw_phone  # Preserve raw value if invalid so it is still logged for review

        return LeadRecord(
            lead_id=lead_id,
            timestamp=created_time,
            name=name,
            phone=phone,
            campaign=campaign,
            form_answer="; ".join(extra_answers),
        )

    async def send_whatsapp_template(
        self,
        to_phone: str,
        template_name: str,
        body_params: list[str] | None = None,
    ) -> dict[str, Any]:
        """Send a WhatsApp Cloud API template message."""
        if not self.is_whatsapp_configured:
            logger.warning("WhatsApp Cloud API not configured (pending). Skipping message to %s", to_phone)
            return {"status": "skipped_pending_credentials", "to": to_phone, "template": template_name}

        normalized_phone = normalize_indian_phone(to_phone).lstrip("+")
        url = f"{self.base_url}/{self.settings.whatsapp_phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.settings.whatsapp_access_token}",
            "Content-Type": "application/json",
        }

        components: list[dict[str, Any]] = []
        if body_params:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(p)} for p in body_params],
                }
            )

        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "to": normalized_phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": self.settings.whatsapp_template_lang},
            },
        }
        if components:
            payload["template"]["components"] = components

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            result = resp.json()
            logger.info("Sent WhatsApp template=%s to %s", template_name, normalized_phone)
            return result
