from collections import Counter
import json
import logging
from typing import Any
from urllib.parse import parse_qsl

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.automation import LeadAutomationOrchestrator
from app.config import Settings, get_settings
from app.dashboard import DASHBOARD_HTML
from app.models import NewLeadPayload
from app.services.fast2sms import Fast2SMSService
from app.services.lead_sheet import LeadSheetService
from app.services.summarizer import PostCallSummarizer
from app.services.twilio_voice import TwilioVoiceService, build_stream_twiml
from app.utils import is_within_calling_hours, now_ist, verify_twilio_signature

settings = get_settings()
logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)


def build_automation(cfg: Settings) -> LeadAutomationOrchestrator:
    sheets = LeadSheetService(cfg)
    fast2sms = Fast2SMSService(cfg)
    twilio = TwilioVoiceService(cfg)
    summarizer = PostCallSummarizer(cfg)
    return LeadAutomationOrchestrator(
        settings=cfg,
        sheets=sheets,
        fast2sms=fast2sms,
        twilio=twilio,
        summarizer=summarizer,
    )


app = FastAPI(
    title="TopClues AI Voice Calling & WhatsApp Automation",
    version="1.0.0",
    description="Fast2SMS WhatsApp -> Twilio outbound AI call + Media Streams -> Gemini 2.5 Flash -> ElevenLabs Flash v2.5 -> Google Sheets write-back",
)


@app.get("/")
@app.get("/health")
async def health_check() -> dict[str, Any]:
    cfg = get_settings()
    missing = cfg.missing_keys()
    return {
        "status": "ok",
        "environment": cfg.app_env,
        "within_calling_hours_ist": is_within_calling_hours(
            start_hour=cfg.calling_start_hour,
            start_minute=cfg.calling_start_minute,
            end_hour=cfg.calling_end_hour,
            end_minute=cfg.calling_end_minute,
        ),
        "ist_time": now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
        "pending_api_keys": missing,
    }


# =============================================================================
# Fast2SMS + Twilio + ElevenLabs Flash v2.5 + Gemini Automation Endpoints
# =============================================================================


@app.post("/api/new-lead")
async def create_new_lead(payload: NewLeadPayload) -> dict[str, Any]:
    """Ingest a new lead, append to Google Sheets (Status=NEW), and send WhatsApp template."""
    cfg = get_settings()
    orchestrator = build_automation(cfg)
    result = await orchestrator.handle_new_lead(payload)
    return {"status": "ok", "result": result}


@app.api_route("/api/fast2sms-webhook", methods=["GET", "POST"])
async def handle_fast2sms_webhook(request: Request) -> dict[str, Any]:
    """Fast2SMS inbound WhatsApp webhook; triggers Twilio outbound call on Request Call Back."""
    if request.method == "GET":
        return {"status": "ok", "endpoint": "fast2sms-webhook"}

    payload = await _parse_webhook_payload(request)
    cfg = get_settings()
    result = await build_automation(cfg).handle_fast2sms_webhook(payload)
    return {"status": "ok", "result": result}


@app.api_route("/api/twilio-voice", methods=["GET", "POST"])
async def twilio_voice_twiml(request: Request) -> Response:
    """Return TwiML connecting the outbound Twilio call to the Media Stream audio bridge."""
    cfg = get_settings()
    lead_phone = request.query_params.get("lead_phone", "")
    lead_name = request.query_params.get("lead_name", "")
    lead_interest = request.query_params.get("lead_interest", "")

    if request.method == "POST":
        form = await request.form()
        lead_phone = lead_phone or str(form.get("lead_phone", "") or form.get("To", ""))
        lead_name = lead_name or str(form.get("lead_name", ""))
        lead_interest = lead_interest or str(form.get("lead_interest", ""))

    if cfg.voice_stream_wss_url:
        twiml = build_stream_twiml(
            wss_url=cfg.voice_stream_wss_url,
            lead_phone=lead_phone,
            lead_name=lead_name,
            lead_interest=lead_interest,
        )
    else:
        twiml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response><Say>Voice agent is not configured yet. Goodbye.</Say></Response>"
        )
    return Response(content=twiml, media_type="application/xml", status_code=200)


@app.post("/api/call-status")
async def handle_call_status(request: Request) -> dict[str, Any]:
    """Twilio status callback or audio-bridge transcript completion -> Gemini summary -> Sheets."""
    cfg = get_settings()
    content_type = request.headers.get("content-type", "").lower()
    source = "twilio"
    transcript = ""

    if "application/json" in content_type:
        source = "bridge"
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Invalid JSON payload")
        if cfg.bridge_shared_secret:
            bridge_token = request.headers.get("X-Bridge-Token", "")
            if bridge_token != cfg.bridge_shared_secret:
                raise HTTPException(status_code=403, detail="Invalid bridge token")
        payload: dict[str, Any] = body
        transcript = str(body.get("transcript") or "")
    else:
        form = await request.form()
        payload = {key: str(value) for key, value in form.items()}
        if cfg.twilio_auth_token and cfg.twilio_validate_signature:
            signature = request.headers.get("X-Twilio-Signature")
            url = _twilio_request_url(request)
            if not verify_twilio_signature(url, payload, signature, cfg.twilio_auth_token):
                raise HTTPException(status_code=403, detail="Invalid Twilio signature")
        transcript = str(payload.get("transcript") or "")

    result = await build_automation(cfg).handle_call_status(
        payload=payload,
        transcript=transcript,
        source=source,
    )
    return {"status": "ok", "result": result}


@app.api_route("/api/cron/poll-new-leads", methods=["GET", "POST"])
async def poll_new_leads(
    limit: int = Query(default=10, ge=1, le=50),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Cron/Apps Script alternative: poll Google Sheets for Status=NEW leads and send WhatsApp."""
    cfg = get_settings()
    if cfg.cron_secret:
        if authorization != f"Bearer {cfg.cron_secret}":
            raise HTTPException(status_code=401, detail="Unauthorized cron request")
    result = await build_automation(cfg).poll_new_leads(limit=limit)
    return result


@app.get("/api/automation/leads")
async def list_automation_leads(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    """List leads and stats from the Fast2SMS/Twilio Google Sheets schema."""
    cfg = get_settings()
    sheets = LeadSheetService(cfg)
    return {
        "configured": sheets.is_configured,
        "stats": sheets.get_stats(),
        "leads": [lead.model_dump() for lead in sheets.get_all_leads(limit=limit)],
    }


# =============================================================================
# Control Panel / Dashboard
# =============================================================================


def _require_dashboard_auth(request: Request, cfg: Settings) -> None:
    if not cfg.dashboard_token:
        return
    header = request.headers.get("Authorization", "")
    query_token = request.query_params.get("token", "")
    if header != f"Bearer {cfg.dashboard_token}" and query_token != cfg.dashboard_token:
        raise HTTPException(status_code=401, detail="Unauthorized dashboard request")


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page() -> HTMLResponse:
    """Mobile-responsive interactive control panel for the AI calling agent."""
    return HTMLResponse(DASHBOARD_HTML)


@app.get("/api/dashboard/summary")
async def dashboard_summary(request: Request) -> dict[str, Any]:
    """Aggregated usage, leads, remarks, pipeline stats, and failures for the dashboard."""
    cfg = get_settings()
    _require_dashboard_auth(request, cfg)
    sheets = LeadSheetService(cfg)
    leads = sheets.get_all_leads(limit=500)
    failures = sheets.get_failures(limit=100)
    stats = sheets.get_stats()
    by_status = stats.get("by_status", {}) or {}
    by_intent = stats.get("by_intent", {}) or {}

    total = len(leads)
    durations = [lead.call_duration_sec for lead in leads if lead.call_duration_sec > 0]
    total_talk = sum(durations)
    completed = int(by_status.get("COMPLETED", 0))
    whatsapp_sent = sum(
        1
        for lead in leads
        if lead.wa_sent_at
        or lead.status.value in {"WA_SENT", "CALL_TRIGGERED", "CALL_IN_PROGRESS", "COMPLETED"}
    )
    calls_triggered = sum(
        1 for lead in leads if lead.status.value in {"CALL_TRIGGERED", "CALL_IN_PROGRESS", "COMPLETED"}
    )
    interests = Counter(lead.interest.strip() for lead in leads if lead.interest and lead.interest.strip())

    usage = {
        "total_leads": total,
        "new_leads": int(by_status.get("NEW", 0)),
        "whatsapp_sent": whatsapp_sent,
        "calls_triggered": calls_triggered,
        "calls_in_progress": int(by_status.get("CALL_IN_PROGRESS", 0)),
        "completed": completed,
        "completion_rate": round((completed / total) * 100, 1) if total else 0,
        "hot": int(by_intent.get("Hot", 0)),
        "warm": int(by_intent.get("Warm", 0)),
        "cold": int(by_intent.get("Cold", 0)),
        "failed_events": len(failures),
        "total_talk_seconds": total_talk,
        "avg_call_seconds": int(round(total_talk / len(durations))) if durations else 0,
    }

    return {
        "configured": sheets.is_configured,
        "sheet_configured": sheets.is_configured,
        "pending_api_keys": cfg.missing_keys(),
        "ist_time": now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
        "within_calling_hours": is_within_calling_hours(
            start_hour=cfg.calling_start_hour,
            start_minute=cfg.calling_start_minute,
            end_hour=cfg.calling_end_hour,
            end_minute=cfg.calling_end_minute,
        ),
        "usage": usage,
        "stats": stats,
        "leads": [lead.model_dump() for lead in leads],
        "failures": failures,
        "top_interests": [{"interest": k, "count": v} for k, v in interests.most_common(5)],
    }


@app.get("/api/dashboard/leads")
async def dashboard_leads(
    request: Request,
    status: str = Query(default=""),
    intent: str = Query(default=""),
    q: str = Query(default=""),
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, Any]:
    cfg = get_settings()
    _require_dashboard_auth(request, cfg)
    sheets = LeadSheetService(cfg)
    leads = sheets.get_all_leads(limit=500)
    query = q.strip().lower()
    filtered = []
    for lead in leads:
        if status and lead.status.value.upper() != status.upper():
            continue
        if intent and lead.intent.upper() != intent.upper():
            continue
        if query:
            haystack = " ".join(
                [lead.name, lead.phone, lead.interest, lead.ai_remark, lead.intent, lead.status.value]
            ).lower()
            if query not in haystack:
                continue
        filtered.append(lead.model_dump())
    return {
        "configured": sheets.is_configured,
        "count": len(filtered[:limit]),
        "leads": filtered[:limit],
    }


@app.get("/api/dashboard/failures")
async def dashboard_failures(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    cfg = get_settings()
    _require_dashboard_auth(request, cfg)
    sheets = LeadSheetService(cfg)
    failures = sheets.get_failures(limit=limit)
    return {"configured": sheets.is_configured, "count": len(failures), "failures": failures}


@app.post("/api/dashboard/leads/{phone}/call")
async def dashboard_call_lead(phone: str, request: Request) -> dict[str, Any]:
    cfg = get_settings()
    _require_dashboard_auth(request, cfg)
    result = await build_automation(cfg).trigger_call_for_phone(phone)
    return {"status": "ok", "result": result}


@app.post("/api/dashboard/leads/{phone}/whatsapp")
async def dashboard_whatsapp_lead(phone: str, request: Request) -> dict[str, Any]:
    cfg = get_settings()
    _require_dashboard_auth(request, cfg)
    result = await build_automation(cfg).resend_whatsapp_for_phone(phone)
    return {"status": "ok", "result": result}


async def _parse_webhook_payload(request: Request) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        raw_body = await request.body()
        try:
            parsed = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
        if not isinstance(parsed, dict):
            raise HTTPException(status_code=400, detail="Invalid JSON payload")
        return parsed
    if "form" in content_type:
        form = await request.form()
        return {key: str(value) for key, value in form.items()}
    raw_body = await request.body()
    if raw_body:
        try:
            parsed = json.loads(raw_body.decode("utf-8"))
            if isinstance(parsed, dict):
                return parsed
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
        return {key: value for key, value in parse_qsl(raw_body.decode("utf-8", errors="ignore"))}
    return {}


def _twilio_request_url(request: Request) -> str:
    proto = request.headers.get("X-Forwarded-Proto") or request.url.scheme
    host = request.headers.get("X-Forwarded-Host") or request.headers.get("Host") or request.url.netloc
    path = request.url.path
    query = request.url.query
    url = f"{proto}://{host}{path}"
    if query:
        url += f"?{query}"
    return url
