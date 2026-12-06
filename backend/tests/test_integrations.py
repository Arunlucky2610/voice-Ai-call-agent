import pytest
import httpx

from app.core.config import settings
from app.integrations.lyzr.client import LyzrClient
from app.integrations.lyzr.voice_agent import LyzrVoiceAgentService
from app.integrations.telephony.exotel import ExotelTelephonyProvider
from app.integrations.telephony.exotel_media import (
    ExotelStreamSession,
    build_exotel_clear_frame,
    encode_exotel_media_frames,
)
from app.integrations.telephony.livekit_sip import LiveKitSIPTelephonyProvider
from app.integrations.telephony.provider import get_telephony_provider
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


@pytest.mark.asyncio
async def test_livekit_sip_provider_mocked(monkeypatch):
    class MockLKResp:
        status_code = 200
        headers = {"content-type": "application/json"}
        text = "{}"

        def json(self):
            return {
                "participant_id": "PA_cust_1",
                "sip_call_id": "SCL_exo_123",
            }

    async def mock_post(self, url, **kwargs):
        if "CreateSIPParticipant" in url:
            assert kwargs["json"]["sip_trunk_id"] == "ST_exotel_in"
            assert kwargs["json"]["sip_call_to"] == "+919876543210"
            assert kwargs["headers"]["Authorization"].startswith("Bearer ")
        elif "DeleteRoom" in url:
            assert "room" in kwargs["json"]
        return MockLKResp()

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(settings, "LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setattr(settings, "LIVEKIT_API_KEY", "lk_key_123")
    monkeypatch.setattr(settings, "LIVEKIT_API_SECRET", "lk_secret_1234567890")
    monkeypatch.setattr(settings, "LIVEKIT_SIP_TRUNK_ID", "ST_exotel_in")

    provider = LiveKitSIPTelephonyProvider()
    res = await provider.initiate_outbound_call(
        OutboundCallRequest(
            call_id="call_abc",
            customer_id="cust_1",
            customer_name="Prasad",
            destination_number="+919876543210",
            business_name="Acme",
            call_purpose="Check-in",
            system_prompt="Be polite",
            status_callback_url="https://example.com/api/webhooks/telephony",
        )
    )
    assert res.provider_name == "livekit_sip"
    assert res.provider_call_id == "SCL_exo_123"
    assert res.is_mock is False

    cancel_res = await provider.cancel_call("voicepulse-call_abc")
    assert cancel_res.supported is True
    assert cancel_res.cancelled is True


def test_exotel_media_bridge_framing_and_vad():
    import base64

    session = ExotelStreamSession(call_id="call_1")
    session.handle_start(
        {
            "event": "start",
            "stream_sid": "MZ_stream_1",
            "start": {
                "call_sid": "CA_1",
                "media_format": {"sample_rate": "16000"},
            },
        }
    )
    assert session.stream_sid == "MZ_stream_1"
    assert session.sample_rate == 16000

    # Non-zero 16-bit LE PCM samples -> triggers speech frame counter
    pcm = (b"\x00\x10" * 1600)
    decoded = session.handle_media(
        {"event": "media", "media": {"payload": base64.b64encode(pcm).decode("ascii")}}
    )
    assert len(decoded) == 3200
    assert session.inbound_bytes == 3200
    assert session.speech_frames_detected == 1

    # Outbound framing aligns to 320-byte multiples
    frames = encode_exotel_media_frames("MZ_stream_1", b"\x01\x02" * 2000)
    assert len(frames) == 1
    out_bytes = base64.b64decode(frames[0]["media"]["payload"])
    assert len(out_bytes) % 320 == 0

    clear_msg = build_exotel_clear_frame("MZ_stream_1")
    assert clear_msg == {"event": "clear", "stream_sid": "MZ_stream_1"}


def test_live_providers_blocked_when_allow_live_calls_false(monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(settings, "ALLOW_LIVE_CALLS", False)
    assert get_telephony_provider("mock").is_mock is True

    for live_mode in ("exotel", "livekit_sip"):
        with pytest.raises(HTTPException) as exc:
            get_telephony_provider(live_mode)
        assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_read_only_health_checks_mocked(monkeypatch):
    class MockResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = "{}"

        def json(self):
            return self._payload

    async def mock_get(self, url, **kwargs):
        return MockResp(200, {"Account": {"Sid": "acc_123"}})

    async def mock_post(self, url, **kwargs):
        if "ListRooms" in url:
            return MockResp(200, {"rooms": []})
        if "ListSIPOutboundTrunk" in url:
            return MockResp(200, {"items": [{"sip_trunk_id": "ST_exotel_in"}]})
        return MockResp(200, {})

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)
    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    monkeypatch.setattr(settings, "EXOTEL_ACCOUNT_SID", "acc_123")
    monkeypatch.setattr(settings, "EXOTEL_API_KEY", "key_123")
    monkeypatch.setattr(settings, "EXOTEL_API_TOKEN", "tok_123")
    monkeypatch.setattr(settings, "EXOTEL_CALLER_ID", "0401234567")

    exo_res = await ExotelTelephonyProvider().check_account_connectivity()
    assert exo_res["connected"] is True
    assert exo_res["status"] == "Connected"

    monkeypatch.setattr(settings, "LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setattr(settings, "LIVEKIT_API_KEY", "lk_key")
    monkeypatch.setattr(settings, "LIVEKIT_API_SECRET", "lk_secret")
    monkeypatch.setattr(settings, "LIVEKIT_SIP_TRUNK_ID", "ST_exotel_in")

    lk_res = await LiveKitSIPTelephonyProvider().check_connectivity()
    assert lk_res["livekit_connected"] is True
    assert lk_res["sip_trunk_verified"] is True


def test_call_timeout_cleanup_and_readiness_panel(client, auth_headers, db_session):
    from datetime import datetime, timedelta, timezone
    from app.models.call import Call, CallStatus
    from app.models.customer import Customer
    from app.services.call_service import cleanup_timed_out_calls

    cust = Customer(first_name="TimeoutUser", mobile_number="+919876599999")
    db_session.add(cust)
    db_session.flush()

    stale_call = Call(
        customer_id=cust.id,
        provider_name="exotel",
        provider_call_id="exo_stale_1",
        is_mock=False,
        status=CallStatus.RINGING.value,
        created_at=datetime.now(timezone.utc) - timedelta(hours=2),
    )
    db_session.add(stale_call)
    db_session.commit()

    updated_count = cleanup_timed_out_calls(db_session)
    assert updated_count == 1
    db_session.refresh(stale_call)
    assert stale_call.status == CallStatus.FAILED.value
    assert "timed out" in stale_call.error_message.lower()

    integ = client.get("/api/settings/integrations", headers=auth_headers)
    assert integ.status_code == 200
    readiness = integ.json()["readiness"]
    assert len(readiness["items"]) == 14
    assert readiness["real_calling_ready"] is False
    assert len(readiness["blocking_reasons"]) >= 1
