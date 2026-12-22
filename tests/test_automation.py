import pytest
from fastapi.testclient import TestClient

from app.automation import LeadAutomationOrchestrator
from app.config import Settings
from app.main import app
from app.models import AutomationLead, AutomationStatus, NewLeadPayload
from app.services.fast2sms import Fast2SMSService
from app.services.lead_sheet import LEAD_SHEET_HEADERS, LeadSheetService, phone_key
from app.services.summarizer import PostCallSummarizer
from app.prompts import build_voice_system_prompt
from app.utils import verify_twilio_signature
from bridge.prompts import build_greeting, build_voice_system_prompt as build_bridge_prompt

client = TestClient(app)


class FakeWorksheet:
    def __init__(self) -> None:
        self.rows: list[list[str]] = [list(LEAD_SHEET_HEADERS)]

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


def _configured_sheet_with_fake_ws(fake_ws: FakeWorksheet) -> LeadSheetService:
    cfg = Settings(google_sheet_id="sheet-123", google_service_account_json='{"type":"service_account"}')
    svc = LeadSheetService(cfg)
    svc._worksheet = fake_ws
    return svc


class FakeFast2SMS:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_template_message(self, to_phone: str, lead_name: str, lead_id: str = "", variables_values=None):
        self.sent.append({"to_phone": to_phone, "lead_name": lead_name, "lead_id": lead_id})
        return {"status": "sent", "provider": "fast2sms", "request_id": "W_TEST_1"}


class FakeTwilio:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def trigger_outbound_call(self, to_phone: str, lead_phone: str = "", lead_name: str = "", lead_interest: str = ""):
        self.calls.append({"to_phone": to_phone, "lead_name": lead_name, "lead_interest": lead_interest})
        return {"status": "dispatched", "provider": "twilio", "call_sid": "CA_TEST_1"}


def test_lead_sheet_append_and_update_by_phone():
    fake_ws = FakeWorksheet()
    sheets = _configured_sheet_with_fake_ws(fake_ws)

    lead = AutomationLead(
        timestamp="2026-12-22 10:30:00 IST",
        name="Rahul Patel",
        phone="+919876543210",
        interest="3BHK Apartment",
    )
    assert sheets.append_lead(lead) is True
    assert sheets.append_lead(lead) is False

    found = sheets.get_lead_by_phone("9876543210")
    assert found is not None
    assert found.name == "Rahul Patel"
    assert found.status == AutomationStatus.NEW
    assert phone_key("+91 98765 43210") == "9876543210"

    assert sheets.update_lead_by_phone(
        "919876543210",
        {"status": AutomationStatus.WA_SENT, "wa_sent_at": "2026-12-22 10:30:12 IST"},
    ) is True
    updated = sheets.get_lead_by_phone("+919876543210")
    assert updated is not None
    assert updated.status == AutomationStatus.WA_SENT
    assert updated.wa_sent_at == "2026-12-22 10:30:12 IST"


@pytest.mark.asyncio
async def test_full_fast2sms_twilio_automation_lifecycle():
    fake_ws = FakeWorksheet()
    sheets = _configured_sheet_with_fake_ws(fake_ws)
    fake_wa = FakeFast2SMS()
    fake_twilio = FakeTwilio()
    orchestrator = LeadAutomationOrchestrator(
        settings=sheets.settings,
        sheets=sheets,
        fast2sms=fake_wa,
        twilio=fake_twilio,
    )

    new_res = await orchestrator.handle_new_lead(
        NewLeadPayload(name="Rahul Patel", phone="9876543210", interest="3BHK Apartment")
    )
    assert new_res["status"] == "wa_sent"
    assert fake_wa.sent[0]["lead_name"] == "Rahul Patel"

    lead = sheets.get_lead_by_phone("9876543210")
    assert lead is not None
    assert lead.status == AutomationStatus.WA_SENT
    assert lead.wa_sent_at != ""

    callback = await orchestrator.handle_fast2sms_webhook(
        {
            "webhook_type": "incoming_message",
            "from": "919876543210",
            "message_type": "button",
            "button_text": "Request Call Back",
            "body": "",
        }
    )
    assert callback["status"] == "call_triggered"
    assert fake_twilio.calls[0]["to_phone"] == "+919876543210"
    assert sheets.get_lead_by_phone("9876543210").status == AutomationStatus.CALL_TRIGGERED

    # Duplicate button tap is ignored (no second call)
    dup = await orchestrator.handle_fast2sms_webhook(
        {"from": "919876543210", "button_text": "Request Call Back"}
    )
    assert dup["status"] == "ignored"
    assert len(fake_twilio.calls) == 1

    # Twilio ringing -> CALL_IN_PROGRESS
    ringing = await orchestrator.handle_call_status({"To": "+919876543210", "CallStatus": "in-progress"})
    assert ringing["phase"] == "in_progress"
    assert sheets.get_lead_by_phone("9876543210").status == AutomationStatus.CALL_IN_PROGRESS

    # Completed call -> Gemini fallback summary -> Sheets update
    done = await orchestrator.handle_call_status(
        {
            "To": "+919876543210",
            "CallStatus": "completed",
            "CallDuration": "165",
            "RecordingUrl": "https://api.twilio.com/rec/abc",
            "transcript": (
                "Agent: Namaste Rahul ji, aapki 3BHK inquiry ke baare mein baat kar sakti hoon?\n"
                "User: Yes I am interested, budget 85 lakh, please send details and site visit Saturday."
            ),
        }
    )
    assert done["phase"] == "completed"
    assert done["summary"]["intent"] == "Hot"
    final_lead = sheets.get_lead_by_phone("9876543210")
    assert final_lead is not None
    assert final_lead.status == AutomationStatus.COMPLETED
    assert final_lead.call_duration_sec == 165
    assert final_lead.intent == "Hot"
    assert "interest" in final_lead.ai_remark.lower()
    assert final_lead.recording_url == "https://api.twilio.com/rec/abc"


def test_fast2sms_parse_webhook_standard_and_meta_direct():
    standard = Fast2SMSService.parse_webhook(
        {
            "webhook_type": "incoming_message",
            "from": "919811112222",
            "message_type": "button",
            "button_text": "Request Call Back",
            "button_payload": "callback",
        }
    )
    assert standard["normalized_phone"] == "+919811112222"
    assert standard["is_callback_button"] is True

    meta_direct = Fast2SMSService.parse_webhook(
        {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "contacts": [{"wa_id": "919900001111"}],
                                "messages": [
                                    {
                                        "from": "919900001111",
                                        "type": "interactive",
                                        "interactive": {
                                            "button_reply": {"id": "request_callback", "title": "Request Call Back"}
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                }
            ]
        }
    )
    assert meta_direct["normalized_phone"] == "+919900001111"
    assert meta_direct["is_callback_button"] is True

    status_update = Fast2SMSService.parse_webhook(
        {"webhook_type": "status_update", "from": "919811112222", "body": "delivered"}
    )
    assert status_update["is_callback_button"] is False


def test_twilio_signature_verification():
    token = "twilio_auth_token"
    url = "https://example.com/api/call-status"
    params = {"CallStatus": "completed", "To": "+919876543210", "CallDuration": "30"}
    import base64
    import hashlib
    import hmac

    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    sig = base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    assert verify_twilio_signature(url, params, sig, token) is True
    assert verify_twilio_signature(url, params, "bad", token) is False
    assert verify_twilio_signature(url, params, None, "") is True


@pytest.mark.asyncio
async def test_summarizer_fallback_intents():
    summarizer = PostCallSummarizer(Settings())
    no_answer = await summarizer.summarize("", 0, "no-answer")
    assert no_answer.intent == "Warm"
    assert "not answered" in no_answer.summary.lower()

    cold = await summarizer.summarize("User: Not interested, wrong number, don't call again.", 40)
    assert cold.intent == "Cold"

    warm = await summarizer.summarize("User: I am busy, call me back tomorrow evening.", 35)
    assert warm.intent == "Warm"
    assert warm.intent == "Warm"


def test_new_automation_endpoints_without_credentials():
    resp = client.post("/api/new-lead", json={"name": "Test Lead", "phone": "9876543210", "interest": "2BHK"})
    assert resp.status_code == 200
    assert resp.json()["result"]["status"] == "skipped_pending_credentials"

    resp_cb = client.post(
        "/api/fast2sms-webhook",
        json={"from": "919876543210", "message_type": "button", "button_text": "Request Call Back"},
    )
    assert resp_cb.status_code == 200
    assert resp_cb.json()["result"]["status"] == "skipped_pending_credentials"

    resp_status = client.post(
        "/api/call-status",
        data={"To": "+919876543210", "CallStatus": "completed", "CallDuration": "45"},
    )
    assert resp_status.status_code == 200
    assert resp_status.json()["result"]["status"] == "skipped_pending_credentials"

    resp_twiml = client.get("/api/twilio-voice", params={"lead_phone": "+919876543210"})
    assert resp_twiml.status_code == 200
    assert "<Response>" in resp_twiml.text

    resp_poll = client.get("/api/cron/poll-new-leads")
    assert resp_poll.status_code == 200
    assert resp_poll.json()["status"] == "skipped_pending_credentials"

    resp_leads = client.get("/api/automation/leads")
    assert resp_leads.status_code == 200
    assert resp_leads.json()["configured"] is False


def test_health_reports_fast2sms_and_twilio_pending_keys(monkeypatch):
    monkeypatch.setattr("app.main.get_settings", lambda: Settings(_env_file=None))
    resp = client.get("/health")
    assert resp.status_code == 200
    pending = resp.json()["pending_api_keys"]
    assert "FAST2SMS_API_KEY" in pending
    assert "TWILIO_ACCOUNT_SID" in pending
    assert "VOICE_STREAM_WSS_URL" in pending


def test_dashboard_page_and_summary_without_credentials():
    page = client.get("/dashboard")
    assert page.status_code == 200
    assert "TopClues AI Calling" in page.text
    assert "Failed Events" in page.text
    assert 'name="viewport"' in page.text

    summary = client.get("/api/dashboard/summary")
    assert summary.status_code == 200
    data = summary.json()
    assert data["sheet_configured"] is False
    assert data["leads"] == []
    assert data["failures"] == []
    assert data["usage"]["total_leads"] == 0
    assert "usage" in data and "pending_api_keys" in data

    failures = client.get("/api/dashboard/failures")
    assert failures.status_code == 200
    assert failures.json()["count"] == 0

    call_resp = client.post("/api/dashboard/leads/%2B919876543210/call")
    assert call_resp.status_code == 200
    assert call_resp.json()["result"]["status"] == "skipped_pending_credentials"

    wa_resp = client.post("/api/dashboard/leads/%2B919876543210/whatsapp")
    assert wa_resp.status_code == 200
    assert wa_resp.json()["result"]["status"] == "skipped_pending_credentials"


def test_lead_sheet_failure_recording_and_orchestrator_error():
    fake_ws = FakeWorksheet()
    sheets = _configured_sheet_with_fake_ws(fake_ws)
    sheets.record_failure("+919876543210", "Rahul", "whatsapp_send", "Fast2SMS timeout")
    failures = sheets.get_failures()
    assert len(failures) == 1
    assert failures[0]["stage"] == "whatsapp_send"
    assert failures[0]["phone"] == "+919876543210"
    assert "timeout" in failures[0]["error"]


@pytest.mark.asyncio
async def test_orchestrator_records_failure_and_dashboard_actions():
    fake_ws = FakeWorksheet()
    sheets = _configured_sheet_with_fake_ws(fake_ws)

    class BrokenFast2SMS:
        async def send_template_message(self, *args, **kwargs):
            raise RuntimeError("Fast2SMS rejected template")

    orchestrator = LeadAutomationOrchestrator(
        settings=sheets.settings,
        sheets=sheets,
        fast2sms=BrokenFast2SMS(),
        twilio=FakeTwilio(),
    )
    res = await orchestrator.handle_new_lead(NewLeadPayload(name="Dr. Rao", phone="9811112222", interest="Clinic ads"))
    assert res["status"] == "whatsapp_failed"
    failures = sheets.get_failures()
    assert failures[0]["stage"] == "whatsapp_send"
    assert "rejected template" in failures[0]["error"]

    # Retry with working fake services for dashboard actions
    orchestrator.fast2sms = FakeFast2SMS()
    wa = await orchestrator.resend_whatsapp_for_phone("9811112222")
    assert wa["status"] == "wa_sent"
    call = await orchestrator.trigger_call_for_phone("9811112222")
    assert call["status"] == "call_triggered"
    assert sheets.get_lead_by_phone("9811112222").status == AutomationStatus.CALL_TRIGGERED


def test_voice_prompt_injects_topclues_plan_knowledge():
    system_prompt = build_voice_system_prompt("Dr. Mehta", "dental clinic marketing")
    for phrase in [
        "Starter Dose",
        "Growth Dose",
        "Digital Surgery",
        "Premium Visibility",
        "₹10,000 + GST",
        "₹15,000 + GST",
        "₹30,000 + GST",
        "Drugs and Magic Remedies Act, 1954",
        "100+ clients",
        "TopClues Solutions",
    ]:
        assert phrase in system_prompt
    assert "Doctor" in build_greeting("Mehta")
    assert "Starter Dose" in build_bridge_prompt("Dr. Mehta")
