import json
import logging
import os
import re

from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner
from google.genai import types

from app.config import Settings
from app.models import PostCallSummary
from app.prompts import POST_CALL_SUMMARY_INSTRUCTION, build_post_call_prompt

logger = logging.getLogger(__name__)


class PostCallSummarizer:
    """Gemini 2.5 Flash post-call summarizer (via Google ADK) with deterministic fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._agent: Agent | None = None

    def _build_agent(self) -> Agent:
        if self.settings.gemini_api_key and not os.environ.get("GOOGLE_API_KEY"):
            os.environ["GOOGLE_API_KEY"] = self.settings.gemini_api_key
        return Agent(
            name="topclues_post_call_summarizer",
            model=self.settings.gemini_model,
            description="Extracts lead intent, budget, 2-line remark, and next action from call transcripts.",
            instruction=POST_CALL_SUMMARY_INSTRUCTION,
        )

    async def summarize(
        self,
        transcript: str,
        duration_secs: int = 0,
        call_status: str = "",
    ) -> PostCallSummary:
        status_lower = (call_status or "").lower()
        no_answer = status_lower in {"no-answer", "busy", "failed", "canceled", "cancelled"}
        if no_answer or not transcript.strip() or duration_secs < 5:
            return self._fallback_summarize(transcript, duration_secs, call_status, call_answered=not no_answer and duration_secs >= 5)

        if not self.settings.gemini_api_key:
            logger.warning("GEMINI_API_KEY not configured (pending). Using fallback post-call summarizer.")
            return self._fallback_summarize(transcript, duration_secs, call_status, call_answered=True)

        try:
            if self._agent is None:
                self._agent = self._build_agent()
            runner = InMemoryRunner(agent=self._agent, app_name="topclues-fast2sms")
            session = await runner.session_service.create_session(
                app_name="topclues-fast2sms",
                user_id="system",
            )
            content = types.Content(
                role="user",
                parts=[types.Part(text=build_post_call_prompt(transcript, duration_secs))],
            )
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
            intent = parsed.get("intent", "Warm")
            if intent not in {"Hot", "Warm", "Cold"}:
                intent = "Warm"
            return PostCallSummary(
                intent=intent,
                budget=str(parsed.get("budget") or "N/A").strip() or "N/A",
                summary=str(parsed.get("summary") or "").strip(),
                next_action=str(parsed.get("next_action") or "").strip(),
            )
        except Exception:
            logger.exception("Gemini post-call summarization failed; using fallback.")
            return self._fallback_summarize(transcript, duration_secs, call_status, call_answered=True)

    @staticmethod
    def _extract_budget(transcript: str) -> str:
        match = re.search(
            r"budget[^0-9₹]{0,20}((?:₹|rs\.?|inr)?\s*[0-9][0-9,\.]*(?:\s*(?:lakhs?|lacs?|crores?|cr|k|thousand))?)",
            transcript.lower(),
        )
        if match:
            return match.group(1).strip().upper()
        match_plain = re.search(
            r"((?:₹|rs\.?|inr)\s*[0-9][0-9,\.]*(?:\s*(?:lakhs?|lacs?|crores?|cr|k|thousand))?)",
            transcript.lower(),
        )
        if match_plain:
            return match_plain.group(1).strip().upper()
        return "N/A"

    @classmethod
    def _fallback_summarize(
        cls,
        transcript: str,
        duration_secs: int,
        call_status: str,
        call_answered: bool,
    ) -> PostCallSummary:
        if not call_answered:
            return PostCallSummary(
                intent="Warm",
                budget="N/A",
                summary="Call was not answered or ended before conversation.\nLead needs a retry during calling hours.",
                next_action=f"Retry call ({call_status or 'no-answer'})",
            )

        lower = transcript.lower()
        budget = cls._extract_budget(transcript)

        if any(kw in lower for kw in ["not interested", "don't call", "dont call", "stop calling", "wrong number", "nahi chahiye", "no need"]):
            return PostCallSummary(
                intent="Cold",
                budget=budget,
                summary="Prospect declined the offer or is not the right contact.\nNo further sales follow-up needed.",
                next_action="Close lead",
            )

        if any(kw in lower for kw in ["call back", "callback", "busy", "later", "tomorrow", "evening", "baad mein", "sochna"]):
            return PostCallSummary(
                intent="Warm",
                budget=budget,
                summary="Prospect is interested but asked for a callback at a later time.\nConversation was positive but brief.",
                next_action="Schedule callback as requested",
            )

        if any(kw in lower for kw in ["interested", "site visit", "book", "demo", "brochure", "price", "details", "yes", "haan", "chahiye", "kitna", "send"]):
            return PostCallSummary(
                intent="Hot",
                budget=budget,
                summary="Prospect engaged well and showed clear interest in the offering.\nShared requirement details and asked for next steps.",
                next_action="Send details on WhatsApp and confirm site visit/demo slot",
            )

        return PostCallSummary(
            intent="Warm",
            budget=budget,
            summary="Call connected and prospect listened to the offer.\nInterest level is unclear and needs follow-up.",
            next_action="Share details on WhatsApp and follow up",
        )
