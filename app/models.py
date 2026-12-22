from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class AutomationStatus(str, Enum):
    NEW = "NEW"
    WA_SENT = "WA_SENT"
    CALL_TRIGGERED = "CALL_TRIGGERED"
    CALL_IN_PROGRESS = "CALL_IN_PROGRESS"
    COMPLETED = "COMPLETED"


class AutomationLead(BaseModel):
    timestamp: str = ""
    name: str = ""
    phone: str = ""
    interest: str = ""
    status: AutomationStatus = AutomationStatus.NEW
    wa_sent_at: str = ""
    call_duration_sec: int = 0
    intent: str = ""
    ai_remark: str = ""
    recording_url: str = ""


class NewLeadPayload(BaseModel):
    name: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=3)
    interest: str = ""
    city: str = ""
    timestamp: Optional[str] = None


class PostCallSummary(BaseModel):
    intent: Literal["Hot", "Warm", "Cold"] = "Warm"
    budget: str = "N/A"
    summary: str = Field(..., description="2-line concise call remark.")
    next_action: str = ""


class CallStatus(str, Enum):
    PENDING = "PENDING"
    CALLING = "CALLING"
    COMPLETED = "COMPLETED"
    RETRY = "RETRY"


class CallDisposition(str, Enum):
    QUALIFIED = "QUALIFIED"
    CALLBACK_REQUESTED = "CALLBACK_REQUESTED"
    NOT_INTERESTED = "NOT_INTERESTED"
    NO_ANSWER = "NO_ANSWER"


class LeadRecord(BaseModel):
    lead_id: str
    timestamp: str
    name: str
    phone: str
    campaign: str = ""
    form_answer: str = ""
    call_status: CallStatus = CallStatus.PENDING
    attempts: int = 0
    last_called_at: str = ""
    disposition: str = ""
    ai_summary: str = ""
    next_action: str = ""
    recording_url: str = ""


class PostCallClassification(BaseModel):
    disposition: CallDisposition
    ai_summary: str = Field(..., description="Concise 2-line summary of the call.")
    next_action: str = Field(default="", description="Requested callback slot or next action.")


class ElevenLabsTranscriptTurn(BaseModel):
    role: str
    message: Optional[str] = None
    time_in_call_secs: Optional[int] = None


class ElevenLabsPostCallPayload(BaseModel):
    """Flexible payload model for ElevenLabs Conversational AI post-call webhook."""

    type: Optional[str] = None
    event_timestamp: Optional[int] = None
    data: dict[str, Any] = Field(default_factory=dict)

    # Fallback flat fields in case of custom/direct test payloads
    conversation_id: Optional[str] = None
    lead_id: Optional[str] = None
    transcript: Optional[list[ElevenLabsTranscriptTurn]] = None
    duration_secs: Optional[int] = None
    recording_url: Optional[str] = None
    status: Optional[str] = None
