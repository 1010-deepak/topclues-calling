from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_reports_pending_keys():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert isinstance(data["pending_api_keys"], list)
    assert "GEMINI_API_KEY" in data["pending_api_keys"]


def test_meta_webhook_verification():
    resp = client.get(
        "/webhooks/meta-leads",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "topclues-verify-token",
            "hub.challenge": "123456",
        },
    )
    assert resp.status_code == 200
    assert resp.text == "123456"

    bad_resp = client.get(
        "/webhooks/meta-leads",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong-token",
            "hub.challenge": "123456",
        },
    )
    assert bad_resp.status_code == 403


def test_meta_lead_synthetic_payload_without_keys(monkeypatch):
    monkeypatch.setattr("app.main.is_within_calling_hours", lambda **kwargs: True)
    resp = client.post(
        "/webhooks/meta-leads",
        json={
            "lead_id": "lead_test_001",
            "name": "Rahul Sharma",
            "phone": "9876543210",
            "campaign": "Diwali Promo",
            "form_answer": "Budget: 50k",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["processed"][0]["lead_id"] == "lead_test_001"
    assert body["processed"][0]["call_result"]["elevenlabs"]["status"] == "skipped_pending_credentials"


def test_elevenlabs_post_call_webhook_fallback_classifier():
    resp = client.post(
        "/webhooks/elevenlabs-post-call",
        json={
            "lead_id": "lead_test_001",
            "duration_secs": 95,
            "recording_url": "https://example.com/rec.mp3",
            "transcript": [
                {"role": "agent", "message": "Hi Rahul, calling about your inquiry."},
                {"role": "user", "message": "Yes I am interested, please share details on WhatsApp."},
            ],
        },
    )
    assert resp.status_code == 200
    result = resp.json()["result"]
    assert result["lead_id"] == "lead_test_001"
    assert result["classification"]["disposition"] == "QUALIFIED"
    assert result["call_status"] == "COMPLETED"


def test_invalid_json_returns_400():
    resp_meta = client.post(
        "/webhooks/meta-leads",
        content=b"{not-json",
        headers={"Content-Type": "application/json"},
    )
    assert resp_meta.status_code == 400

    resp_el = client.post(
        "/webhooks/elevenlabs-post-call",
        content=b"{not-json",
        headers={"Content-Type": "application/json"},
    )
    assert resp_el.status_code == 400
