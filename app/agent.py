import json
import logging
import os
from typing import Any

from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner
from google.genai import types

from app.config import Settings
from app.models import CallDisposition, CallStatus, LeadRecord, PostCallClassification
from app.services.elevenlabs import ElevenLabsService
from app.services.meta import MetaService
from app.services.sheets import GoogleSheetsService
from app.services.wati import WatiService
from app.utils import now_ist

logger = logging.getLogger(__name__)


class LeadOrchestrator:
    """Google ADK-powered orchestrator for outbound calling, post-call classification, and WhatsApp follow-ups."""

    def __init__(
        self,
        settings: Settings,
        sheets: GoogleSheetsService,
        meta: MetaService,
        elevenlabs: ElevenLabsService,
        wati: WatiService | None = None,
    ) -> None:
        self.settings = settings
        self.sheets = sheets
        self.meta = meta
        self.elevenlabs = elevenlabs
        self.wati = wati or WatiService(settings)
        self._agent = self._build_adk_agent()

    def _build_adk_agent(self) -> Agent:
        """Build the Google ADK Agent with the three blueprint tools."""
        if self.settings.gemini_api_key and not os.environ.get("GOOGLE_API_KEY"):
            os.environ["GOOGLE_API_KEY"] = self.settings.gemini_api_key

        def trigger_ai_call(lead_id: str, name: str, phone: str, campaign: str = "") -> dict[str, Any]:
            """Tool A: Trigger an outbound AI voice call for a lead via ElevenLabs + Twilio."""
            return {
                "action": "trigger_ai_call",
                "lead_id": lead_id,
                "name": name,
                "phone": phone,
                "campaign": campaign,
            }

        def get_pending_leads(max_attempts: int = 3) -> list[dict[str, Any]]:
            """Fetch all PENDING or RETRY leads from Google Sheets."""
            leads = self.sheets.get_pending_or_retry_leads(max_attempts=max_attempts)
            return [lead.model_dump() for lead in leads]

        def mark_lead_status(lead_id: str, call_status: str) -> dict[str, Any]:
            """Update a lead's Call Status (PENDING, CALLING, RETRY, COMPLETED) in Google Sheets."""
            updated = self.sheets.update_lead_by_id(lead_id, {"call_status": call_status})
            return {"updated": updated, "lead_id": lead_id, "call_status": call_status}

        def update_lead_remark(
            lead_id: str,
            disposition: str,
            ai_summary: str,
            next_action: str = "",
            recording_url: str = "",
            call_status: str = "",
        ) -> dict[str, Any]:
            """Tool B: Write post-call disposition, 2-line AI summary, and optional status to Google Sheets."""
            updates: dict[str, Any] = {
                "disposition": disposition,
                "ai_summary": ai_summary,
                "next_action": next_action,
                "recording_url": recording_url,
            }
            if call_status:
                updates["call_status"] = call_status
            updated = self.sheets.update_lead_by_id(lead_id, updates)
            return {"updated": updated, "lead_id": lead_id}

        def send_whatsapp_followup(phone: str, template_name: str, lead_name: str = "") -> dict[str, Any]:
            """Tool C: Queue a WhatsApp Cloud API template follow-up."""
            return {
                "action": "send_whatsapp_followup",
                "phone": phone,
                "template_name": template_name,
                "lead_name": lead_name,
            }

        return Agent(
            name="topclues_lead_qualifier",
            model=self.settings.gemini_model,
            description="Manages Google Sheets lead statuses (PENDING/CALLING/RETRY/COMPLETED), remarks, and follow-ups.",
            instruction=(
                "You are an outbound sales qualification analyst. Given a call transcript and duration, "
                "classify the lead into exactly one disposition: QUALIFIED, CALLBACK_REQUESTED, "
                "NOT_INTERESTED, or NO_ANSWER. Return ONLY valid JSON with keys: "
                "disposition, ai_summary (max 2 concise lines), and next_action."
            ),
            tools=[
                get_pending_leads,
                mark_lead_status,
                trigger_ai_call,
                update_lead_remark,
                send_whatsapp_followup,
            ],
        )

    async def dispatch_outbound_call(self, lead: LeadRecord) -> dict[str, Any]:
        """Mark lead as CALLING, increment attempts, and trigger ElevenLabs outbound call."""
        next_attempts = lead.attempts + 1
        called_at = now_ist().strftime("%Y-%m-%d %H:%M:%S IST")

        self.sheets.update_lead_by_id(
            lead.lead_id,
            {
                "call_status": CallStatus.CALLING,
                "attempts": next_attempts,
                "last_called_at": called_at,
            },
        )

        try:
            call_resp = await self.elevenlabs.trigger_outbound_call(
                lead_id=lead.lead_id,
                lead_name=lead.name,
                phone=lead.phone,
                campaign=lead.campaign,
            )
            return {"status": "dispatched", "attempts": next_attempts, "elevenlabs": call_resp}
        except Exception as exc:
            logger.exception("Failed outbound call for lead_id=%s", lead.lead_id)
            retry_status = CallStatus.RETRY if next_attempts < self.settings.max_call_attempts else CallStatus.COMPLETED
            self.sheets.update_lead_by_id(
                lead.lead_id,
                {
                    "call_status": retry_status,
                    "ai_summary": f"Call dispatch failed: {str(exc)[:180]}",
                },
            )
            return {"status": "error", "error": str(exc)}

    async def classify_transcript(
        self,
        transcript_text: str,
        duration_secs: int,
        call_status_hint: str = "",
    ) -> PostCallClassification:
        """Classify call transcript using Google ADK (Gemini 2.5 Flash), with deterministic fallback."""
        if not transcript_text.strip() or duration_secs < 5 or call_status_hint.lower() in {"no-answer", "busy", "failed"}:
            return PostCallClassification(
                disposition=CallDisposition.NO_ANSWER,
                ai_summary="Call was not answered or ended before conversation.\nScheduled for automatic retry during calling hours.",
                next_action="Retry outbound call",
            )

        if not self.settings.gemini_api_key:
            logger.warning("GEMINI_API_KEY not configured (pending). Using deterministic fallback classifier.")
            return self._fallback_classify(transcript_text)

        try:
            runner = InMemoryRunner(agent=self._agent, app_name="topclues-calling")
            session = await runner.session_service.create_session(
                app_name="topclues-calling",
                user_id="system",
            )
            prompt = (
                f"Call duration: {duration_secs}s.\n"
                f"Transcript:\n{transcript_text}\n\n"
                "Respond with JSON only: {\"disposition\": ..., \"ai_summary\": ..., \"next_action\": ...}"
            )
            content = types.Content(role="user", parts=[types.Part(text=prompt)])

            raw_text = ""
            async for event in runner.run_async(
                user_id="system",
                session_id=session.id,
                new_message=content,
            ):
                if event.is_final_response() and event.content and event.content.parts:
                    raw_text = "".join(part.text or "" for part in event.content.parts)

            cleaned = raw_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            return PostCallClassification(
                disposition=CallDisposition(parsed["disposition"]),
                ai_summary=parsed.get("ai_summary", "").strip(),
                next_action=parsed.get("next_action", "").strip(),
            )
        except Exception:
            logger.exception("ADK classification failed; falling back to keyword classifier.")
            return self._fallback_classify(transcript_text)

    @staticmethod
    def _fallback_classify(transcript_text: str) -> PostCallClassification:
        lower = transcript_text.lower()
        if any(kw in lower for kw in ["not interested", "don't call", "stop calling", "wrong number", "nahi chahiye"]):
            return PostCallClassification(
                disposition=CallDisposition.NOT_INTERESTED,
                ai_summary="Prospect declined the offer during the call.\nNo further follow-up required.",
                next_action="Close lead",
            )
        if any(kw in lower for kw in ["call back", "callback", "busy", "later", "tomorrow", "evening", "baad mein"]):
            return PostCallClassification(
                disposition=CallDisposition.CALLBACK_REQUESTED,
                ai_summary="Prospect requested a callback at a later time.\nInterested but unavailable to talk right now.",
                next_action="Schedule callback",
            )
        return PostCallClassification(
            disposition=CallDisposition.QUALIFIED,
            ai_summary="Prospect engaged with the AI agent and expressed interest.\nReady for WhatsApp follow-up and sales handoff.",
            next_action="Send WhatsApp brochure & booking link",
        )

    async def process_post_call(
        self,
        lead_id: str,
        transcript_text: str,
        duration_secs: int,
        recording_url: str = "",
        call_status_hint: str = "",
    ) -> dict[str, Any]:
        """Classify call, write back to Google Sheets, and send WhatsApp follow-up if applicable."""
        classification = await self.classify_transcript(transcript_text, duration_secs, call_status_hint)
        existing = self.sheets.get_lead_by_id(lead_id) if self.sheets.is_configured else None
        attempts = existing.attempts if existing else 1

        if classification.disposition == CallDisposition.NO_ANSWER and attempts < self.settings.max_call_attempts:
            next_status = CallStatus.RETRY
        else:
            next_status = CallStatus.COMPLETED

        self.sheets.update_lead_by_id(
            lead_id,
            {
                "call_status": next_status,
                "disposition": classification.disposition.value,
                "ai_summary": classification.ai_summary,
                "next_action": classification.next_action,
                "recording_url": recording_url,
            },
        )

        whatsapp_result: dict[str, Any] | None = None
        if existing and existing.phone:
            try:
                if classification.disposition == CallDisposition.QUALIFIED:
                    whatsapp_result = await self.wati.send_template_message(
                        to_phone=existing.phone,
                        template_name=self.settings.whatsapp_template_qualified,
                        parameters=[{"name": "name", "value": existing.name}],
                    )
                elif classification.disposition == CallDisposition.CALLBACK_REQUESTED:
                    whatsapp_result = await self.wati.send_template_message(
                        to_phone=existing.phone,
                        template_name=self.settings.whatsapp_template_callback,
                        parameters=[
                            {"name": "name", "value": existing.name},
                            {"name": "slot", "value": classification.next_action or "shortly"},
                        ],
                    )
            except Exception as exc:
                logger.exception("Wati WhatsApp follow-up failed for lead_id=%s", lead_id)
                whatsapp_result = {"status": "error", "error": str(exc)}

        return {
            "lead_id": lead_id,
            "call_status": next_status.value,
            "classification": classification.model_dump(),
            "whatsapp": whatsapp_result,
        }
