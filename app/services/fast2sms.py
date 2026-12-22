import logging
from typing import Any

import httpx

from app.config import Settings
from app.services.lead_sheet import normalize_lead_phone
from app.utils import normalize_indian_phone

logger = logging.getLogger(__name__)


class Fast2SMSService:
    """Adapter for Fast2SMS WhatsApp Template API (Quick Reply supported at template level)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.fast2sms_api_key and self.settings.fast2sms_template_id)

    async def send_template_message(
        self,
        to_phone: str,
        lead_name: str,
        lead_id: str = "",
        variables_values: str | None = None,
    ) -> dict[str, Any]:
        """Send the approved WhatsApp template containing the `Request Call Back` button."""
        try:
            numbers = normalize_indian_phone(to_phone).lstrip("+")
        except ValueError:
            numbers = normalize_lead_phone(to_phone).lstrip("+")

        if not self.is_configured:
            logger.warning(
                "Fast2SMS credentials not configured (pending). Skipping WhatsApp message to %s",
                numbers,
            )
            return {
                "status": "skipped_pending_credentials",
                "provider": "fast2sms",
                "to": numbers,
                "template_id": self.settings.fast2sms_template_id,
            }

        payload: dict[str, Any] = {
            "message_id": self.settings.fast2sms_template_id,
            "numbers": numbers,
            "variables_values": variables_values if variables_values is not None else lead_name,
        }
        if self.settings.fast2sms_phone_number_id:
            payload["phone_number_id"] = self.settings.fast2sms_phone_number_id
        if lead_id:
            payload["udf1"] = lead_id

        headers = {
            "authorization": self.settings.fast2sms_api_key,
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(self.settings.fast2sms_api_url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            if data.get("return") is False:
                logger.error("Fast2SMS rejected message to %s: %s", numbers, data)
                return {"status": "error", "provider": "fast2sms", "response": data}
            logger.info("Sent Fast2SMS template to %s request_id=%s", numbers, data.get("request_id"))
            return {
                "status": "sent",
                "provider": "fast2sms",
                "to": numbers,
                "request_id": data.get("request_id"),
                "response": data,
            }

    @staticmethod
    def parse_webhook(payload: dict[str, Any]) -> dict[str, Any]:
        """Extract phone, message text and callback-button intent from a Fast2SMS webhook.

        Supports both the Standard Webhook body and META DIRECT (Meta WhatsApp Cloud API) payloads.
        """
        data = payload or {}
        phone = str(
            data.get("from")
            or data.get("phone")
            or data.get("numbers")
            or data.get("sender")
            or data.get("mobile")
            or ""
        )

        button_text = str(data.get("button_text") or data.get("button_title") or data.get("button_id") or "")
        button_payload = str(data.get("button_payload") or "")
        message_type = str(data.get("message_type") or data.get("type") or "").lower()
        body = str(data.get("body") or data.get("text") or "")

        # META DIRECT format: entry[].changes[].value.messages[] / contacts[]
        for entry in data.get("entry", []) or []:
            for change in entry.get("changes", []) or []:
                value = change.get("value", {}) or {}
                messages = value.get("messages") or []
                contacts = value.get("contacts") or []
                if not phone and contacts:
                    phone = str(contacts[0].get("wa_id") or "")
                if messages:
                    msg = messages[0]
                    if not phone:
                        phone = str(msg.get("from") or "")
                    message_type = str(msg.get("type") or message_type).lower()
                    if not body:
                        body = str((msg.get("text") or {}).get("body") or msg.get("button", {}).get("text") or "")
                    interactive = msg.get("interactive") or {}
                    reply = interactive.get("button_reply") or interactive.get("list_reply") or {}
                    if reply:
                        button_id = str(reply.get("id") or "")
                        button_title = str(reply.get("title") or "")
                        button_text = button_text or button_title
                        button_payload = button_payload or button_id
                    button = msg.get("button") or {}
                    if button:
                        button_text = button_text or str(button.get("text") or "")
                        button_payload = button_payload or str(button.get("payload") or "")

        webhook_type = str(data.get("webhook_type") or "").lower()
        haystack = " ".join([button_text, button_payload, body]).lower()
        normalized_haystack = haystack.replace("_", " ").replace("-", " ")
        callback_keywords = ("call back", "callback", "request call")
        is_callback_button = any(kw in normalized_haystack for kw in callback_keywords)
        if not is_callback_button and message_type in {"button", "interactive"} and (button_text or button_payload):
            is_callback_button = True

        is_status_update = webhook_type == "status_update"
        if is_status_update:
            is_callback_button = False

        return {
            "phone": phone,
            "normalized_phone": normalize_lead_phone(phone) if phone else "",
            "message": body,
            "button_text": button_text,
            "button_payload": button_payload,
            "message_type": message_type,
            "webhook_type": webhook_type,
            "message_id": str(data.get("message_id") or ""),
            "is_callback_button": is_callback_button,
        }
