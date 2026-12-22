import pytest

from mcp_server.server import (
    get_lead_details,
    get_pipeline_stats,
    get_system_status,
    list_leads,
    mcp,
)


@pytest.mark.asyncio
async def test_mcp_tools_registered():
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert {
        "get_system_status",
        "get_pipeline_stats",
        "list_leads",
        "get_lead_details",
        "trigger_call_for_lead",
        "send_whatsapp_followup",
        "update_lead_status",
        "process_retry_queue",
    }.issubset(tool_names)


def test_mcp_get_system_status():
    res = get_system_status()
    assert res["status"] == "ok"
    assert "pending_api_keys" in res
    assert "within_calling_hours_ist" in res


def test_mcp_sheets_pending_graceful_responses():
    stats = get_pipeline_stats()
    assert stats["configured"] is False
    leads = list_leads()
    assert leads["count"] == 0
    details = get_lead_details("lead_123")
    assert details["found"] is False
