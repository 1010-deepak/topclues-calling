import argparse
from typing import Any

from mcp.server.mcpserver import MCPServer

from app.agent import LeadOrchestrator
from app.config import get_settings
from app.services.elevenlabs import ElevenLabsService
from app.services.meta import MetaService
from app.services.sheets import GoogleSheetsService
from app.services.wati import WatiService
from app.utils import is_within_calling_hours, now_ist

mcp = MCPServer(
    name="TopClues Calling Tracker",
    instructions=(
        "Track and manage Meta Lead Ads, AI voice calls (ElevenLabs + Twilio), "
        "Google Sheets CRM rows, and WhatsApp Cloud API follow-ups."
    ),
)


def _deps() -> tuple[Any, GoogleSheetsService, MetaService, ElevenLabsService, WatiService, LeadOrchestrator]:
    cfg = get_settings()
    sheets = GoogleSheetsService(cfg)
    meta = MetaService(cfg)
    elevenlabs = ElevenLabsService(cfg)
    wati = WatiService(cfg)
    orchestrator = LeadOrchestrator(settings=cfg, sheets=sheets, meta=meta, elevenlabs=elevenlabs, wati=wati)
    return cfg, sheets, meta, elevenlabs, wati, orchestrator


@mcp.tool()
def get_system_status() -> dict[str, Any]:
    """Check system health, IST calling-hours window, and which API keys are pending."""
    cfg, _, _, _, _, _ = _deps()
    return {
        "status": "ok",
        "environment": cfg.app_env,
        "ist_time": now_ist().strftime("%Y-%m-%d %H:%M:%S IST"),
        "within_calling_hours_ist": is_within_calling_hours(
            start_hour=cfg.calling_start_hour,
            start_minute=cfg.calling_start_minute,
            end_hour=cfg.calling_end_hour,
            end_minute=cfg.calling_end_minute,
        ),
        "calling_window": f"{cfg.calling_start_hour:02d}:{cfg.calling_start_minute:02d}-{cfg.calling_end_hour:02d}:{cfg.calling_end_minute:02d} IST",
        "pending_api_keys": cfg.missing_keys(),
    }


@mcp.tool()
def get_pipeline_stats() -> dict[str, Any]:
    """Get lead counts broken down by Call Status and AI Disposition from Google Sheets."""
    _, sheets, _, _, _, _ = _deps()
    return sheets.get_pipeline_stats()


@mcp.tool()
def list_leads(
    status_filter: str = "",
    disposition_filter: str = "",
    limit: int = 25,
) -> dict[str, Any]:
    """List recent leads from Google Sheets.

    Args:
        status_filter: Optional filter (PENDING, CALLING, COMPLETED, RETRY).
        disposition_filter: Optional filter (QUALIFIED, CALLBACK_REQUESTED, NOT_INTERESTED, NO_ANSWER).
        limit: Max number of leads to return (default 25).
    """
    _, sheets, _, _, _, _ = _deps()
    leads = sheets.get_all_leads(
        status_filter=status_filter,
        disposition_filter=disposition_filter,
        limit=max(1, min(limit, 100)),
    )
    return {
        "count": len(leads),
        "configured": sheets.is_configured,
        "leads": [lead.model_dump() for lead in leads],
    }


@mcp.tool()
def get_lead_details(lead_id: str) -> dict[str, Any]:
    """Get full CRM details, AI summary, and recording URL for a specific Lead ID."""
    _, sheets, _, _, _, _ = _deps()
    if not sheets.is_configured:
        return {"found": False, "error": "Google Sheets is not configured yet (pending API keys)."}
    lead = sheets.get_lead_by_id(lead_id)
    if not lead:
        return {"found": False, "lead_id": lead_id}
    return {"found": True, "lead": lead.model_dump()}


@mcp.tool()
async def trigger_call_for_lead(lead_id: str, force: bool = False) -> dict[str, Any]:
    """Manually trigger an outbound AI voice call for a Lead ID.

    Args:
        lead_id: Target Lead ID from Google Sheets.
        force: Set True to bypass the 9:30 AM - 8:00 PM IST calling-hours guard.
    """
    cfg, sheets, _, _, _, orchestrator = _deps()
    if not force and not is_within_calling_hours(
        start_hour=cfg.calling_start_hour,
        start_minute=cfg.calling_start_minute,
        end_hour=cfg.calling_end_hour,
        end_minute=cfg.calling_end_minute,
    ):
        return {"status": "blocked_outside_calling_hours", "hint": "Pass force=True to override."}

    if not sheets.is_configured:
        return {"status": "error", "error": "Google Sheets is not configured yet (pending API keys)."}

    lead = sheets.get_lead_by_id(lead_id)
    if not lead:
        return {"status": "not_found", "lead_id": lead_id}

    return await orchestrator.dispatch_outbound_call(lead)


@mcp.tool()
async def send_whatsapp_followup(lead_id: str, template_name: str = "") -> dict[str, Any]:
    """Send a Wati WhatsApp template follow-up to a lead by Lead ID."""
    cfg, sheets, _, _, wati, _ = _deps()
    if not sheets.is_configured:
        return {"status": "error", "error": "Google Sheets is not configured yet (pending API keys)."}

    lead = sheets.get_lead_by_id(lead_id)
    if not lead:
        return {"status": "not_found", "lead_id": lead_id}

    tpl = template_name or cfg.whatsapp_template_qualified
    return await wati.send_template_message(
        to_phone=lead.phone,
        template_name=tpl,
        parameters=[{"name": "name", "value": lead.name}],
    )


@mcp.tool()
def update_lead_status(
    lead_id: str,
    call_status: str = "",
    disposition: str = "",
    ai_summary: str = "",
    next_action: str = "",
) -> dict[str, Any]:
    """Update a lead's Call Status, Disposition, AI Summary, or Next Action in Google Sheets."""
    _, sheets, _, _, _, _ = _deps()
    updates: dict[str, Any] = {}
    if call_status:
        updates["call_status"] = call_status
    if disposition:
        updates["disposition"] = disposition
    if ai_summary:
        updates["ai_summary"] = ai_summary
    if next_action:
        updates["next_action"] = next_action

    if not updates:
        return {"updated": False, "error": "No fields provided to update."}

    ok = sheets.update_lead_by_id(lead_id, updates)
    return {"updated": ok, "lead_id": lead_id, "fields": list(updates.keys())}


@mcp.tool()
async def process_retry_queue() -> dict[str, Any]:
    """Immediately process PENDING and RETRY leads from Google Sheets (during IST calling hours)."""
    cfg, sheets, _, _, _, orchestrator = _deps()
    if not is_within_calling_hours(
        start_hour=cfg.calling_start_hour,
        start_minute=cfg.calling_start_minute,
        end_hour=cfg.calling_end_hour,
        end_minute=cfg.calling_end_minute,
    ):
        return {"status": "skipped_outside_calling_hours", "dispatched": 0}

    leads = sheets.get_pending_or_retry_leads(max_attempts=cfg.max_call_attempts)
    results = []
    for lead in leads[:10]:
        res = await orchestrator.dispatch_outbound_call(lead)
        results.append({"lead_id": lead.lead_id, "result": res})
    return {"status": "ok", "dispatched": len(results), "details": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="TopClues MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport: stdio (Claude Desktop) or streamable-http (ChatGPT/Claude remote)",
    )
    args = parser.parse_args()
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
