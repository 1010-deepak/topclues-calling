import json
import logging
from typing import Any

import gspread
from google.oauth2.service_account import Credentials

from app.config import Settings
from app.models import AutomationLead, AutomationStatus
from app.utils import normalize_indian_phone, now_ist

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

LEAD_SHEET_HEADERS = [
    "Timestamp",
    "Name",
    "Phone",
    "Interest",
    "Status",
    "WA_Sent_At",
    "Call_Duration_Sec",
    "Intent",
    "AI_Remark",
    "Recording_URL",
]

HEADER_TO_FIELD = {
    "Timestamp": "timestamp",
    "Name": "name",
    "Phone": "phone",
    "Interest": "interest",
    "Status": "status",
    "WA_Sent_At": "wa_sent_at",
    "Call_Duration_Sec": "call_duration_sec",
    "Intent": "intent",
    "AI_Remark": "ai_remark",
    "Recording_URL": "recording_url",
}

FAILURE_SHEET_NAME = "Failures"
FAILURE_HEADERS = ["Timestamp", "Phone", "Name", "Stage", "Error"]


def phone_key(phone: str) -> str:
    """Return a comparable 10-digit suffix key for an Indian mobile number."""
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[-10:]
    elif len(digits) > 10 and digits.startswith("0"):
        digits = digits[-10:]
    return digits[-10:] if len(digits) >= 10 else digits


class LeadSheetService:
    """Google Sheets CRM adapter for the Fast2SMS + Twilio automation schema."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._worksheet: gspread.Worksheet | None = None
        self._failures_worksheet: gspread.Worksheet | None = None
        self._spreadsheet: Any = None
        self._local_failures: list[dict[str, str]] = []

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.google_sheet_id and self.settings.has_sheet_credentials)

    def _build_credentials(self) -> Credentials:
        if self.settings.google_service_account_json:
            info = json.loads(self.settings.google_service_account_json)
            return Credentials.from_service_account_info(info, scopes=SCOPES)

        if self.settings.google_service_account_email and self.settings.google_private_key:
            info = {
                "type": "service_account",
                "client_email": self.settings.google_service_account_email,
                "private_key": self.settings.google_private_key.replace("\\n", "\n"),
                "token_uri": "https://oauth2.googleapis.com/token",
            }
            return Credentials.from_service_account_info(info, scopes=SCOPES)

        return Credentials.from_service_account_file(
            self.settings.google_service_account_file,
            scopes=SCOPES,
        )

    def _get_worksheet(self) -> gspread.Worksheet:
        if self._worksheet is not None:
            return self._worksheet

        if not self.is_configured:
            raise RuntimeError("Google Sheets credentials or GOOGLE_SHEETS_ID are not configured.")

        creds = self._build_credentials()
        client = gspread.authorize(creds)
        sheet = client.open_by_key(self.settings.google_sheet_id)
        self._spreadsheet = sheet
        worksheet = sheet.sheet1

        existing_headers = worksheet.row_values(1)
        if not existing_headers:
            worksheet.append_row(LEAD_SHEET_HEADERS, value_input_option="USER_ENTERED")

        self._worksheet = worksheet
        return worksheet

    @staticmethod
    def _row_to_lead(row: list[str]) -> AutomationLead:
        padded = row + [""] * (len(LEAD_SHEET_HEADERS) - len(row))
        try:
            duration = int(float(padded[6])) if padded[6] else 0
        except ValueError:
            duration = 0
        try:
            status = AutomationStatus(padded[4]) if padded[4] else AutomationStatus.NEW
        except ValueError:
            status = AutomationStatus.NEW

        return AutomationLead(
            timestamp=padded[0],
            name=padded[1],
            phone=padded[2],
            interest=padded[3],
            status=status,
            wa_sent_at=padded[5],
            call_duration_sec=duration,
            intent=padded[7],
            ai_remark=padded[8],
            recording_url=padded[9],
        )

    def find_row_by_phone(self, phone: str) -> int | None:
        ws = self._get_worksheet()
        target = phone_key(phone)
        if not target:
            return None
        phones = ws.col_values(3)
        for idx, value in enumerate(phones, start=1):
            if idx == 1:
                continue
            if phone_key(value) == target:
                return idx
        return None

    def get_lead_by_phone(self, phone: str) -> AutomationLead | None:
        if not self.is_configured:
            return None
        ws = self._get_worksheet()
        row_idx = self.find_row_by_phone(phone)
        if row_idx is None:
            return None
        return self._row_to_lead(ws.row_values(row_idx))

    def append_lead(self, lead: AutomationLead) -> bool:
        """Append a lead if its phone number does not already exist (idempotent)."""
        if not self.is_configured:
            logger.warning("Lead sheet not configured (pending credentials). Skipping append.")
            return False

        if self.find_row_by_phone(lead.phone) is not None:
            logger.info("Duplicate lead phone=%s detected; skipping append.", lead.phone)
            return False

        ws = self._get_worksheet()
        status = lead.status.value if isinstance(lead.status, AutomationStatus) else str(lead.status)
        row = [
            lead.timestamp,
            lead.name,
            lead.phone,
            lead.interest,
            status,
            lead.wa_sent_at,
            lead.call_duration_sec,
            lead.intent,
            lead.ai_remark,
            lead.recording_url,
        ]
        ws.append_row(row, value_input_option="USER_ENTERED")
        logger.info("Appended lead phone=%s to Google Sheet.", lead.phone)
        return True

    def update_lead_by_phone(self, phone: str, updates: dict[str, Any]) -> bool:
        if not self.is_configured:
            logger.warning("Lead sheet not configured (pending credentials). Skipping update.")
            return False

        ws = self._get_worksheet()
        row_idx = self.find_row_by_phone(phone)
        if row_idx is None:
            logger.warning("Cannot update lead phone=%s: not found in sheet.", phone)
            return False

        field_to_col = {
            field: idx + 1
            for idx, header in enumerate(LEAD_SHEET_HEADERS)
            if (field := HEADER_TO_FIELD.get(header))
        }
        cells = []
        for field, value in updates.items():
            col_idx = field_to_col.get(field)
            if col_idx is None:
                continue
            if isinstance(value, AutomationStatus):
                val_str = value.value
            elif value is None:
                val_str = ""
            else:
                val_str = str(value)
            cells.append(gspread.Cell(row=row_idx, col=col_idx, value=val_str))

        if cells:
            ws.update_cells(cells, value_input_option="USER_ENTERED")
            logger.info("Updated lead phone=%s fields=%s", phone, list(updates.keys()))
        return True

    def get_leads_by_status(self, status: AutomationStatus | str, limit: int = 50) -> list[AutomationLead]:
        if not self.is_configured:
            return []
        target = status.value if isinstance(status, AutomationStatus) else str(status).upper()
        ws = self._get_worksheet()
        all_rows = ws.get_all_values()
        leads: list[AutomationLead] = []
        for row in all_rows[1:]:
            if not row or not row[0]:
                continue
            lead = self._row_to_lead(row)
            if lead.status.value.upper() == target:
                leads.append(lead)
                if len(leads) >= limit:
                    break
        return leads

    def get_all_leads(self, limit: int = 100) -> list[AutomationLead]:
        if not self.is_configured:
            return []
        ws = self._get_worksheet()
        all_rows = ws.get_all_values()
        leads = [self._row_to_lead(row) for row in all_rows[1:] if row and row[0]]
        return leads[-limit:]

    def get_stats(self) -> dict[str, Any]:
        if not self.is_configured:
            return {"configured": False, "total_leads": 0, "by_status": {}, "by_intent": {}}
        leads = self.get_all_leads(limit=5000)
        by_status: dict[str, int] = {}
        by_intent: dict[str, int] = {}
        for lead in leads:
            by_status[lead.status.value] = by_status.get(lead.status.value, 0) + 1
            intent = lead.intent or "UNCLASSIFIED"
            by_intent[intent] = by_intent.get(intent, 0) + 1
        return {
            "configured": True,
            "total_leads": len(leads),
            "by_status": by_status,
            "by_intent": by_intent,
        }

    def _get_failures_worksheet(self) -> Any | None:
        if self._failures_worksheet is not None:
            return self._failures_worksheet
        if self._spreadsheet is None:
            return None
        try:
            ws = self._spreadsheet.worksheet(FAILURE_SHEET_NAME)
        except Exception:
            try:
                ws = self._spreadsheet.add_worksheet(title=FAILURE_SHEET_NAME, rows=1000, cols=len(FAILURE_HEADERS))
            except Exception:
                logger.exception("Could not create Failures worksheet; failures kept in memory only.")
                return None
        try:
            if not ws.row_values(1):
                ws.append_row(FAILURE_HEADERS, value_input_option="USER_ENTERED")
        except Exception:
            pass
        self._failures_worksheet = ws
        return ws

    def record_failure(self, phone: str, name: str, stage: str, error: str) -> None:
        """Persist a failure event to the `Failures` sheet tab (falls back to memory)."""
        event = {
            "timestamp": now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
            "phone": str(phone or ""),
            "name": str(name or ""),
            "stage": str(stage or ""),
            "error": str(error or "")[:500],
        }
        self._local_failures.append(event)
        if len(self._local_failures) > 200:
            self._local_failures = self._local_failures[-200:]
        logger.warning("Failure recorded stage=%s phone=%s error=%s", stage, phone, error)

        if not self.is_configured:
            return
        try:
            ws = self._get_failures_worksheet()
            if ws is not None:
                ws.append_row(
                    [event["timestamp"], event["phone"], event["name"], event["stage"], event["error"]],
                    value_input_option="USER_ENTERED",
                )
        except Exception:
            logger.exception("Failed to append failure event to Google Sheet.")

    def get_failures(self, limit: int = 100) -> list[dict[str, str]]:
        """Return recent failure events (most recent first)."""
        rows: list[list[str]] = []
        if self.is_configured:
            try:
                ws = self._get_failures_worksheet()
                if ws is not None:
                    rows = ws.get_all_values()
            except Exception:
                logger.exception("Could not read Failures worksheet; using local memory.")
        if rows and len(rows) > 1:
            events = []
            for row in rows[1:]:
                padded = row + [""] * (len(FAILURE_HEADERS) - len(row))
                events.append(
                    {
                        "timestamp": padded[0],
                        "phone": padded[1],
                        "name": padded[2],
                        "stage": padded[3],
                        "error": padded[4],
                    }
                )
            return list(reversed(events))[:limit]
        return list(reversed(self._local_failures))[:limit]


def normalize_lead_phone(raw_phone: str) -> str:
    """Normalize to +91 E.164, falling back to raw digits if invalid."""
    try:
        return normalize_indian_phone(raw_phone)
    except ValueError:
        return raw_phone.strip()
