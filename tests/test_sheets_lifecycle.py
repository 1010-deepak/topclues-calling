import pytest
from fastapi.testclient import TestClient

from app.agent import LeadOrchestrator
from app.config import Settings
from app.main import app
from app.models import CallStatus, LeadRecord
from app.services.elevenlabs import ElevenLabsService
from app.services.meta import MetaService
from app.services.sheets import SHEET_HEADERS, GoogleSheetsService


class FakeWorksheet:
    """In-memory mock of a gspread Worksheet to verify Sheet read/write lifecycle."""

    def __init__(self) -> None:
        self.rows: list[list[str]] = [list(SHEET_HEADERS)]

    def row_values(self, row_idx: int) -> list[str]:
        if 1 <= row_idx <= len(self.rows):
            return list(self.rows[row_idx - 1])
        return []

    def col_values(self, col_idx: int) -> list[str]:
        return [r[col_idx - 1] if len(r) >= col_idx else "" for r in self.rows]

    def get_all_values(self) -> list[list[str]]:
        return [list(r) for r in self.rows]

    def append_row(self, values: list, value_input_option: str = "USER_ENTERED") -> None:
        self.rows.append([str(v) for v in values])

    def update_cells(self, cells: list, value_input_option: str = "USER_ENTERED") -> None:
        for cell in cells:
            while len(self.rows[cell.row - 1]) < cell.col:
                self.rows[cell.row - 1].append("")
            self.rows[cell.row - 1][cell.col - 1] = str(cell.value)


def _make_configured_sheets(fake_ws: FakeWorksheet) -> GoogleSheetsService:
    cfg = Settings(google_sheet_id="fake-sheet-id", google_service_account_json='{"type":"service_account"}')
    svc = GoogleSheetsService(cfg)
    svc._worksheet = fake_ws
    return svc


@pytest.mark.asyncio
async def test_sheet_pending_and_ai_agent_remark_lifecycle():
    fake_ws = FakeWorksheet()
    sheets = _make_configured_sheets(fake_ws)
    cfg = sheets.settings
    orchestrator = LeadOrchestrator(
        settings=cfg,
        sheets=sheets,
        meta=MetaService(cfg),
        elevenlabs=ElevenLabsService(cfg),
    )

    # 1. Append new lead -> stored in Sheet as PENDING
    lead = LeadRecord(
        lead_id="lead_sheet_101",
        timestamp="2026-12-19T11:00:00+05:30",
        name="Anita Verma",
        phone="+919876543210",
        campaign="Winter Launch",
        form_answer="City: Pune",
    )
    assert sheets.append_lead(lead) is True
    assert sheets.append_lead(lead) is False  # Duplicate Lead ID prevented

    pending = sheets.get_pending_or_retry_leads()
    assert len(pending) == 1
    assert pending[0].call_status == CallStatus.PENDING

    # 2. AI agent dispatches call -> Sheet status becomes CALLING, Attempts = 1
    await orchestrator.dispatch_outbound_call(pending[0])
    updated_calling = sheets.get_lead_by_id("lead_sheet_101")
    assert updated_calling is not None
    assert updated_calling.call_status == CallStatus.CALLING
    assert updated_calling.attempts == 1
    assert updated_calling.last_called_at != ""

    # 3. Post-call webhook -> AI agent classifies, writes remark & sets COMPLETED
    post_res = await orchestrator.process_post_call(
        lead_id="lead_sheet_101",
        transcript_text="agent: Hello Anita.\nuser: Yes, I am interested. Please send brochure.",
        duration_secs=65,
        recording_url="https://example.com/rec101.mp3",
    )
    assert post_res["call_status"] == "COMPLETED"
    final_row = sheets.get_lead_by_id("lead_sheet_101")
    assert final_row is not None
    assert final_row.call_status == CallStatus.COMPLETED
    assert final_row.disposition == "QUALIFIED"
    assert "interested" in final_row.ai_summary.lower() or "engaged" in final_row.ai_summary.lower()
    assert final_row.recording_url == "https://example.com/rec101.mp3"

    stats = sheets.get_pipeline_stats()
    assert stats["total_leads"] == 1
    assert stats["by_status"]["COMPLETED"] == 1
    assert stats["by_disposition"]["QUALIFIED"] == 1


@pytest.mark.asyncio
async def test_no_answer_transitions_to_retry_until_max_attempts():
    fake_ws = FakeWorksheet()
    sheets = _make_configured_sheets(fake_ws)
    cfg = sheets.settings
    orchestrator = LeadOrchestrator(
        settings=cfg,
        sheets=sheets,
        meta=MetaService(cfg),
        elevenlabs=ElevenLabsService(cfg),
    )

    lead = LeadRecord(
        lead_id="lead_sheet_102",
        timestamp="2026-12-19T11:05:00+05:30",
        name="Vikram Rao",
        phone="+919811112222",
    )
    sheets.append_lead(lead)
    await orchestrator.dispatch_outbound_call(lead)

    res = await orchestrator.process_post_call(
        lead_id="lead_sheet_102",
        transcript_text="",
        duration_secs=0,
        call_status_hint="no-answer",
    )
    assert res["call_status"] == "RETRY"
    retry_leads = sheets.get_pending_or_retry_leads(max_attempts=3)
    assert len(retry_leads) == 1
    assert retry_leads[0].lead_id == "lead_sheet_102"
    assert retry_leads[0].disposition == "NO_ANSWER"


def test_api_leads_endpoints():
    client = TestClient(app)
    resp_all = client.get("/api/leads")
    assert resp_all.status_code == 200
    assert "leads" in resp_all.json()

    resp_pending = client.get("/api/leads/pending")
    assert resp_pending.status_code == 200
    assert "leads" in resp_pending.json()
