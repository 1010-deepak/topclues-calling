import logging
from typing import Any

from app.config import Settings
from app.models import (
    AutomationLead,
    AutomationStatus,
    NewLeadPayload,
    PostCallSummary,
)
from app.services.fast2sms import Fast2SMSService
from app.services.lead_sheet import LeadSheetService, normalize_lead_phone
from app.services.summarizer import PostCallSummarizer
from app.services.twilio_voice import TwilioVoiceService
from app.utils import now_ist

logger = logging.getLogger(__name__)


class LeadAutomationOrchestrator:
    """Fast2SMS WhatsApp -> Twilio AI call -> Gemini summary -> Google Sheets orchestrator."""

    def __init__(
        self,
        settings: Settings,
        sheets: LeadSheetService | None = None,
        fast2sms: Fast2SMSService | None = None,
        twilio: TwilioVoiceService | None = None,
        summarizer: PostCallSummarizer | None = None,
    ) -> None:
        self.settings = settings
        self.sheets = sheets or LeadSheetService(settings)
        self.fast2sms = fast2sms or Fast2SMSService(settings)
        self.twilio = twilio or TwilioVoiceService(settings)
        self.summarizer = summarizer or PostCallSummarizer(settings)

    @staticmethod
    def _now_ist_str() -> str:
        return now_ist().strftime("%Y-%m-%d %H:%M:%S IST")

    async def handle_new_lead(self, payload: NewLeadPayload) -> dict[str, Any]:
        """Append a NEW lead to Sheets and send the Fast2SMS WhatsApp template."""
        phone = normalize_lead_phone(payload.phone)
        if not phone:
            return {"status": "error", "error": "Invalid phone number"}

        if not self.sheets.is_configured:
            return {
                "status": "skipped_pending_credentials",
                "reason": "Google Sheets is not configured yet.",
                "lead": {"phone": phone, "name": payload.name},
                "whatsapp": {"status": "skipped_pending_credentials", "provider": "fast2sms"},
            }

        existing = self.sheets.get_lead_by_phone(phone)
        if existing is not None:
            if existing.status != AutomationStatus.NEW:
                return {
                    "status": "duplicate",
                    "reason": f"Lead already processed with status {existing.status.value}.",
                    "lead": existing.model_dump(),
                }
            updates: dict[str, Any] = {}
            if existing.name == "" and payload.name:
                updates["name"] = payload.name
            interest = payload.interest or payload.city
            if existing.interest == "" and interest:
                updates["interest"] = interest
            if updates:
                self.sheets.update_lead_by_phone(phone, updates)
                existing = existing.model_copy(update=updates)
            return await self._send_first_whatsapp(existing)

        title = payload.interest or payload.city
        lead = AutomationLead(
            timestamp=payload.timestamp or self._now_ist_str(),
            name=payload.name.strip(),
            phone=phone,
            interest=title.strip(),
            status=AutomationStatus.NEW,
        )
        self.sheets.append_lead(lead)
        return await self._send_first_whatsapp(lead)

    async def _send_first_whatsapp(self, lead: AutomationLead, preserve_status: bool = False) -> dict[str, Any]:
        try:
            wa_result = await self.fast2sms.send_template_message(
                to_phone=lead.phone,
                lead_name=lead.name,
                lead_id=lead.phone,
            )
        except Exception as exc:
            logger.exception("Fast2SMS send failed for phone=%s", lead.phone)
            self.sheets.record_failure(lead.phone, lead.name, "whatsapp_send", str(exc))
            return {
                "status": "whatsapp_failed",
                "error": str(exc),
                "lead": lead.model_dump(),
            }

        if wa_result.get("status") == "skipped_pending_credentials":
            return {
                "status": "wa_skipped_pending_credentials",
                "lead": lead.model_dump(),
                "whatsapp": wa_result,
            }
        if wa_result.get("status") != "sent":
            self.sheets.record_failure(
                lead.phone,
                lead.name,
                "whatsapp_send",
                str(wa_result.get("response") or wa_result),
            )
            return {
                "status": "whatsapp_failed",
                "lead": lead.model_dump(),
                "whatsapp": wa_result,
            }

        sent_at = self._now_ist_str()
        updates: dict[str, Any] = {"wa_sent_at": sent_at}
        if not preserve_status or lead.status == AutomationStatus.NEW:
            updates["status"] = AutomationStatus.WA_SENT
            lead.status = AutomationStatus.WA_SENT
        self.sheets.update_lead_by_phone(lead.phone, updates)
        lead.wa_sent_at = sent_at
        return {
            "status": "wa_sent",
            "lead": lead.model_dump(),
            "whatsapp": wa_result,
        }

    async def trigger_call_for_phone(self, phone: str) -> dict[str, Any]:
        """Dashboard action: manually trigger a Twilio call for a lead by phone."""
        if not self.sheets.is_configured:
            return {"status": "skipped_pending_credentials", "reason": "Google Sheets is not configured yet."}
        lead = self.sheets.get_lead_by_phone(phone)
        if lead is None:
            return {"status": "lead_not_found", "phone": phone}
        if lead.status == AutomationStatus.CALL_IN_PROGRESS:
            return {"status": "ignored", "reason": "call_already_in_progress", "lead": lead.model_dump()}
        try:
            call_result = await self.twilio.trigger_outbound_call(
                to_phone=lead.phone,
                lead_phone=lead.phone,
                lead_name=lead.name,
                lead_interest=lead.interest,
            )
        except Exception as exc:
            logger.exception("Manual Twilio call failed for phone=%s", lead.phone)
            self.sheets.record_failure(lead.phone, lead.name, "call_trigger", str(exc))
            return {"status": "call_failed", "error": str(exc), "lead": lead.model_dump()}
        if call_result.get("status") != "dispatched":
            return {"status": "call_skipped_pending_credentials", "lead": lead.model_dump(), "call": call_result}
        self.sheets.update_lead_by_phone(lead.phone, {"status": AutomationStatus.CALL_TRIGGERED})
        lead.status = AutomationStatus.CALL_TRIGGERED
        return {"status": "call_triggered", "lead": lead.model_dump(), "call": call_result}

    async def resend_whatsapp_for_phone(self, phone: str) -> dict[str, Any]:
        """Dashboard action: resend the Fast2SMS WhatsApp template to a lead by phone."""
        if not self.sheets.is_configured:
            return {"status": "skipped_pending_credentials", "reason": "Google Sheets is not configured yet."}
        lead = self.sheets.get_lead_by_phone(phone)
        if lead is None:
            return {"status": "lead_not_found", "phone": phone}
        return await self._send_first_whatsapp(lead, preserve_status=True)

    async def poll_new_leads(self, limit: int = 10) -> dict[str, Any]:
        """Poll Google Sheets for Status=NEW leads and send their first WhatsApp message."""
        if not self.sheets.is_configured:
            return {"status": "skipped_pending_credentials", "processed": 0, "results": []}

        new_leads = self.sheets.get_leads_by_status(AutomationStatus.NEW, limit=limit)
        results = []
        for lead in new_leads:
            if not lead.phone:
                continue
            res = await self._send_first_whatsapp(lead)
            results.append({"phone": lead.phone, "result": res})
        return {"status": "ok", "processed": len(results), "results": results}

    async def handle_fast2sms_webhook(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Process a Fast2SMS inbound webhook; trigger Twilio call on `Request Call Back`."""
        event = Fast2SMSService.parse_webhook(payload)
        if not event["phone"]:
            return {"status": "ignored", "reason": "missing_phone", "event": event}
        if not event["is_callback_button"]:
            return {"status": "ignored", "reason": "not_callback_button", "event": event}

        if not self.sheets.is_configured:
            return {
                "status": "skipped_pending_credentials",
                "reason": "Google Sheets is not configured yet.",
                "event": event,
            }

        lead = self.sheets.get_lead_by_phone(event["phone"])
        if lead is None:
            return {"status": "lead_not_found", "event": event}

        if lead.status in {AutomationStatus.CALL_TRIGGERED, AutomationStatus.CALL_IN_PROGRESS}:
            return {
                "status": "ignored",
                "reason": "call_already_triggered",
                "lead": lead.model_dump(),
            }

        try:
            call_result = await self.twilio.trigger_outbound_call(
                to_phone=lead.phone,
                lead_phone=lead.phone,
                lead_name=lead.name,
                lead_interest=lead.interest,
            )
        except Exception as exc:
            logger.exception("Twilio call trigger failed for phone=%s", lead.phone)
            self.sheets.record_failure(lead.phone, lead.name, "call_trigger", str(exc))
            return {
                "status": "call_failed",
                "error": str(exc),
                "lead": lead.model_dump(),
            }

        if call_result.get("status") != "dispatched":
            return {
                "status": "call_skipped_pending_credentials",
                "lead": lead.model_dump(),
                "call": call_result,
            }

        self.sheets.update_lead_by_phone(
            lead.phone,
            {"status": AutomationStatus.CALL_TRIGGERED},
        )
        lead.status = AutomationStatus.CALL_TRIGGERED
        return {
            "status": "call_triggered",
            "lead": lead.model_dump(),
            "call": call_result,
        }

    async def handle_call_status(
        self,
        payload: dict[str, Any],
        transcript: str = "",
        source: str = "twilio",
    ) -> dict[str, Any]:
        """Process Twilio status callback or bridge-completed transcript and write back to Sheets."""
        phone = str(
            payload.get("To")
            or payload.get("to")
            or payload.get("phone")
            or payload.get("lead_phone")
            or payload.get("From")
            or ""
        )
        call_status = str(
            payload.get("CallStatus")
            or payload.get("call_status")
            or payload.get("status")
            or ""
        ).lower()
        try:
            duration = int(
                float(
                    payload.get("CallDuration")
                    or payload.get("duration")
                    or payload.get("duration_secs")
                    or 0
                )
            )
        except (ValueError, TypeError):
            duration = 0
        recording_url = str(payload.get("RecordingUrl") or payload.get("recording_url") or "")

        if not phone:
            return {"status": "ignored", "reason": "missing_phone"}
        if not self.sheets.is_configured:
            return {
                "status": "skipped_pending_credentials",
                "reason": "Google Sheets is not configured yet.",
            }

        lead = self.sheets.get_lead_by_phone(phone)
        if lead is None:
            return {"status": "lead_not_found", "phone": phone}

        if call_status in {"initiated", "queued", "ringing"}:
            self.sheets.update_lead_by_phone(lead.phone, {"status": AutomationStatus.CALL_TRIGGERED})
            return {"status": "ok", "phase": "triggered", "phone": lead.phone}

        if call_status in {"in-progress", "answered", "in_progress"}:
            self.sheets.update_lead_by_phone(lead.phone, {"status": AutomationStatus.CALL_IN_PROGRESS})
            return {"status": "ok", "phase": "in_progress", "phone": lead.phone}

        if call_status in {"busy", "no-answer", "failed", "canceled", "cancelled"}:
            self.sheets.record_failure(
                lead.phone,
                lead.name,
                "call_outcome",
                f"Call ended with status: {call_status}",
            )

        effective_transcript = transcript or str(payload.get("transcript") or "")
        summary: PostCallSummary = await self.summarizer.summarize(
            transcript=effective_transcript,
            duration_secs=duration,
            call_status=call_status,
        )
        remark = summary.summary
        if summary.next_action:
            remark = f"{summary.summary}\nNext: {summary.next_action}"

        updates: dict[str, Any] = {
            "status": AutomationStatus.COMPLETED,
            "call_duration_sec": duration,
            "intent": summary.intent,
            "ai_remark": remark,
        }
        if recording_url:
            updates["recording_url"] = recording_url

        self.sheets.update_lead_by_phone(lead.phone, updates)
        return {
            "status": "ok",
            "phase": "completed",
            "phone": lead.phone,
            "source": source,
            "call_status": call_status or "completed",
            "summary": summary.model_dump(),
        }
