import json
import logging
import os
from typing import Any

import gspread
from google.oauth2.service_account import Credentials

from app.config import Settings
from app.models import CallStatus, LeadRecord

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SHEET_HEADERS = [
    "Lead ID",
    "Timestamp",
    "Name",
    "Phone (+91...)",
    "Campaign / Ad Name",
    "Form Answer",
    "Call Status",
    "Attempts",
    "Last Called At",
    "Disposition",
    "AI Summary (2 lines)",
    "Next Action / Slot",
    "Recording URL",
]

HEADER_TO_FIELD = {
    "Lead ID": "lead_id",
    "Timestamp": "timestamp",
    "Name": "name",
    "Phone (+91...)": "phone",
    "Campaign / Ad Name": "campaign",
    "Form Answer": "form_answer",
    "Call Status": "call_status",
    "Attempts": "attempts",
    "Last Called At": "last_called_at",
    "Disposition": "disposition",
    "AI Summary (2 lines)": "ai_summary",
    "Next Action / Slot": "next_action",
    "Recording URL": "recording_url",
}


class GoogleSheetsService:
    """Google Sheets CRM adapter matching rows strictly by Lead ID."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._worksheet: gspread.Worksheet | None = None

    @property
    def is_configured(self) -> bool:
        has_creds = bool(self.settings.google_service_account_json) or os.path.exists(
            self.settings.google_service_account_file
        )
        return bool(self.settings.google_sheet_id and has_creds)

    def _get_worksheet(self) -> gspread.Worksheet:
        if self._worksheet is not None:
            return self._worksheet

        if not self.is_configured:
            raise RuntimeError("Google Sheets credentials or GOOGLE_SHEET_ID are not configured.")

        if self.settings.google_service_account_json:
            info = json.loads(self.settings.google_service_account_json)
            creds = Credentials.from_service_account_info(info, scopes=SCOPES)
        else:
            creds = Credentials.from_service_account_file(
                self.settings.google_service_account_file,
                scopes=SCOPES,
            )

        client = gspread.authorize(creds)
        sheet = client.open_by_key(self.settings.google_sheet_id)
        worksheet = sheet.sheet1

        existing_headers = worksheet.row_values(1)
        if not existing_headers:
            worksheet.append_row(SHEET_HEADERS, value_input_option="USER_ENTERED")

        self._worksheet = worksheet
        return worksheet

    def find_row_by_lead_id(self, lead_id: str) -> int | None:
        """Return 1-based row index for a Lead ID, or None if not found."""
        ws = self._get_worksheet()
        lead_ids = ws.col_values(1)
        for idx, value in enumerate(lead_ids, start=1):
            if idx == 1:
                continue  # skip header
            if str(value).strip() == str(lead_id).strip():
                return idx
        return None

    def get_lead_by_id(self, lead_id: str) -> LeadRecord | None:
        """Fetch a single LeadRecord by Lead ID."""
        ws = self._get_worksheet()
        row_idx = self.find_row_by_lead_id(lead_id)
        if row_idx is None:
            return None
        values = ws.row_values(row_idx)
        padded = values + [""] * (len(SHEET_HEADERS) - len(values))
        return self._row_to_record(padded)

    def append_lead(self, lead: LeadRecord) -> bool:
        """Append a lead if its Lead ID does not already exist (idempotent).

        Returns True if appended, False if duplicate or unconfigured.
        """
        if not self.is_configured:
            logger.warning("Sheets not configured (pending API key). Skipping append for lead_id=%s", lead.lead_id)
            return False

        if self.find_row_by_lead_id(lead.lead_id) is not None:
            logger.info("Duplicate lead_id=%s detected; skipping append.", lead.lead_id)
            return False

        ws = self._get_worksheet()
        row = [
            lead.lead_id,
            lead.timestamp,
            lead.name,
            lead.phone,
            lead.campaign,
            lead.form_answer,
            lead.call_status.value if isinstance(lead.call_status, CallStatus) else str(lead.call_status),
            lead.attempts,
            lead.last_called_at,
            lead.disposition,
            lead.ai_summary,
            lead.next_action,
            lead.recording_url,
        ]
        ws.append_row(row, value_input_option="USER_ENTERED")
        logger.info("Appended lead_id=%s to Google Sheet.", lead.lead_id)
        return True

    def update_lead_by_id(self, lead_id: str, updates: dict[str, Any]) -> bool:
        """Update specific columns for a row matched by Lead ID."""
        if not self.is_configured:
            logger.warning("Sheets not configured (pending API key). Skipping update for lead_id=%s", lead_id)
            return False

        ws = self._get_worksheet()
        row_idx = self.find_row_by_lead_id(lead_id)
        if row_idx is None:
            logger.warning("Cannot update lead_id=%s: not found in sheet.", lead_id)
            return False

        field_to_col = {field: idx + 1 for idx, header in enumerate(SHEET_HEADERS) if (field := HEADER_TO_FIELD.get(header))}
        cells_to_update = []
        for field, value in updates.items():
            col_idx = field_to_col.get(field)
            if col_idx is None:
                continue
            val_str = value.value if isinstance(value, CallStatus) else str(value) if value is not None else ""
            cells_to_update.append(gspread.Cell(row=row_idx, col=col_idx, value=val_str))

        if cells_to_update:
            ws.update_cells(cells_to_update, value_input_option="USER_ENTERED")
            logger.info("Updated lead_id=%s fields=%s", lead_id, list(updates.keys()))
        return True

    def get_pending_or_retry_leads(self, max_attempts: int = 3) -> list[LeadRecord]:
        """Return leads with Call Status PENDING or RETRY under max_attempts."""
        if not self.is_configured:
            logger.warning("Sheets not configured (pending API key). Returning empty queue.")
            return []

        ws = self._get_worksheet()
        all_rows = ws.get_all_values()
        results: list[LeadRecord] = []
        for row in all_rows[1:]:
            padded = row + [""] * (len(SHEET_HEADERS) - len(row))
            record = self._row_to_record(padded)
            if record.call_status in {CallStatus.PENDING, CallStatus.RETRY} and record.attempts < max_attempts:
                results.append(record)
        return results

    def get_all_leads(
        self,
        status_filter: str = "",
        disposition_filter: str = "",
        limit: int = 50,
    ) -> list[LeadRecord]:
        """Return leads from Google Sheets with optional status/disposition filters."""
        if not self.is_configured:
            logger.warning("Sheets not configured (pending API key). Returning empty lead list.")
            return []

        ws = self._get_worksheet()
        all_rows = ws.get_all_values()
        results: list[LeadRecord] = []
        for row in reversed(all_rows[1:]):  # Most recent first
            padded = row + [""] * (len(SHEET_HEADERS) - len(row))
            record = self._row_to_record(padded)
            if status_filter and record.call_status.value.upper() != status_filter.upper():
                continue
            if disposition_filter and record.disposition.upper() != disposition_filter.upper():
                continue
            results.append(record)
            if len(results) >= limit:
                break
        return results

    def get_pipeline_stats(self) -> dict[str, Any]:
        """Compute summary counts by Call Status and Disposition."""
        if not self.is_configured:
            return {"configured": False, "total_leads": 0, "by_status": {}, "by_disposition": {}}

        ws = self._get_worksheet()
        all_rows = ws.get_all_values()
        by_status: dict[str, int] = {}
        by_disposition: dict[str, int] = {}
        total = 0
        for row in all_rows[1:]:
            if not row or not row[0]:
                continue
            total += 1
            padded = row + [""] * (len(SHEET_HEADERS) - len(row))
            record = self._row_to_record(padded)
            st = record.call_status.value
            by_status[st] = by_status.get(st, 0) + 1
            disp = record.disposition or "UNCLASSIFIED"
            by_disposition[disp] = by_disposition.get(disp, 0) + 1

        return {
            "configured": True,
            "total_leads": total,
            "by_status": by_status,
            "by_disposition": by_disposition,
        }

    @staticmethod
    def _row_to_record(row: list[str]) -> LeadRecord:
        try:
            attempts = int(row[7]) if row[7] else 0
        except ValueError:
            attempts = 0
        try:
            status = CallStatus(row[6]) if row[6] else CallStatus.PENDING
        except ValueError:
            status = CallStatus.PENDING

        return LeadRecord(
            lead_id=row[0],
            timestamp=row[1],
            name=row[2],
            phone=row[3],
            campaign=row[4],
            form_answer=row[5],
            call_status=status,
            attempts=attempts,
            last_called_at=row[8],
            disposition=row[9],
            ai_summary=row[10],
            next_action=row[11],
            recording_url=row[12],
        )
