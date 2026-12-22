from enum import Enum
from typing import Literal, Optional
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
