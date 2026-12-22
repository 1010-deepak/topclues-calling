import pytest

from app.config import Settings
from app.services.wati import WatiService


@pytest.mark.asyncio
async def test_wati_pending_credentials_skips_gracefully():
    svc = WatiService(Settings())
    res = await svc.send_template_message(
        to_phone="+919876543210",
        template_name="lead_qualified_followup",
        parameters=[{"name": "name", "value": "Rahul"}],
    )
    assert res["status"] == "skipped_pending_credentials"
    assert res["provider"] == "wati"
    assert res["to"] == "919876543210"
