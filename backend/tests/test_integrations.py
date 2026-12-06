import pytest
import httpx

from app.core.config import settings
from app.integrations.lyzr.client import LyzrClient
from app.integrations.lyzr.voice_agent import LyzrVoiceAgentService
from app.integrations.telephony.exotel import ExotelTelephonyProvider
from app.integrations.telephony.schemas import OutboundCallRequest


def test_agent_config_and_integrations_endpoint(client, auth_headers):
    cfg = client.get("/api/settings/agent", headers=auth_headers)
    assert cfg.status_code == 200
    assert "Telugu" in cfg.json()["system_prompt"]

    updated = client.put(
        "/api/settings/agent",
        headers=auth_headers,
        json={
            "business_name": "Sunrise Health Clinic",
            "call_purpose": "Appointment reminder in Telugu and English",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["business_name"] == "Sunrise Health Clinic"

    integ = client.get("/api/settings/integrations", headers=auth_headers)
    assert integ.status_code == 200
    body = integ.json()
    assert body["telephony"]["active_provider"] == "mock"
    assert body["telephony"]["allow_live_calls"] is False
    assert "LYZR_API_KEY" in body["lyzr"]["missing_requirements"]


def test_customer_consent_endpoint(client, auth_headers):
    cust = client.post(
        "/api/customers",
        headers=auth_headers,
        json={
            "first_name": "Lakshmi",
            "mobile_number": "9876500009",
            "call_consent_given": False,
        },
    ).json()
    assert cust["call_consent_given"] is False

    upd = client.post(
        f"/api/customers/{cust['id']}/consent",
        headers=auth_headers,
        json={
            "consent_given": True,
            "dnd_status": False,
            "source": "ivr_opt_in",
            "notes": "Customer opted in via web form",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["call_consent_given"] is True


@pytest.mark.asyncio
async def test_lyzr_client_and_summary_mocked(monkeypatch):
    class MockResponse:
        status_code = 200
        headers = {"content-type": "application/json"}
        text = "{}"

        def json(self):
            return {
                "response": '{"summary": "Discussed appointment in Telugu and English.", "outcome": "Confirmed"}'
            }

    async def mock_post(self, url, **kwargs):
        assert url.endswith("/v3/inference/chat/")
        assert kwargs["headers"]["x-api-key"] == "lyzr-test-key"
        return MockResponse()

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(settings, "LYZR_API_KEY", "lyzr-test-key")
    monkeypatch.setattr(settings, "LYZR_AGENT_ID", "agent-123")

    svc = LyzrVoiceAgentService(client=LyzrClient(api_key="lyzr-test-key"))
    res = await svc.summarize_transcript(
        call_id="call-1",
        customer_name="Sita",
        transcript="AI Assistant: నమస్కారం\nSita: Hello",
    )
    assert res.generated_by_lyzr is True
    assert res.outcome == "Confirmed"
    assert "Telugu" in res.summary


@pytest.mark.asyncio
async def test_exotel_provider_mocked(monkeypatch):
    class MockExotelResp:
        status_code = 200
        headers = {"content-type": "application/json"}
        text = "{}"

        def json(self):
            return {"Call": {"Sid": "exo_sid_999"}}

    async def mock_post(self, url, **kwargs):
        assert "Calls/connect.json" in url
        assert kwargs["data"]["StreamType"] == "bidirectional"
        assert kwargs["data"]["From"] == "+919876543210"
        return MockExotelResp()

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(settings, "EXOTEL_ACCOUNT_SID", "acc_123")
    monkeypatch.setattr(settings, "EXOTEL_API_KEY", "key_123")
    monkeypatch.setattr(settings, "EXOTEL_API_TOKEN", "tok_123")
    monkeypatch.setattr(settings, "EXOTEL_CALLER_ID", "0401234567")

    provider = ExotelTelephonyProvider()
    res = await provider.initiate_outbound_call(
        OutboundCallRequest(
            call_id="c1",
            customer_id="u1",
            customer_name="Arjun",
            destination_number="+919876543210",
            business_name="Acme",
            call_purpose="Check-in",
            system_prompt="Be polite",
            status_callback_url="https://example.com/api/webhooks/telephony",
            media_stream_url="wss://example.com/ws/telephony/media/c1",
        )
    )
    assert res.provider_name == "exotel"
    assert res.provider_call_id == "exo_sid_999"
    assert res.is_mock is False
