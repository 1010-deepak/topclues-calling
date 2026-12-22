from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_reports_pending_keys():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert isinstance(data["pending_api_keys"], list)


def test_removed_endpoints_return_404():
    assert client.get("/webhooks/meta-leads").status_code == 404
    assert client.post("/webhooks/elevenlabs-post-call", json={}).status_code == 404
    assert client.get("/api/cron/process-retries").status_code == 404
    assert client.get("/api/leads").status_code == 404
    assert client.get("/mcp").status_code == 404
