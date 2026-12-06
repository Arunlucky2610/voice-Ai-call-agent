import hashlib
import hmac
import json

import httpx
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.integrations.telephony.asterisk import AsteriskTelephonyProvider
from app.integrations.telephony.provider import get_telephony_provider
from app.integrations.telephony.schemas import OutboundCallRequest


def test_provider_selection_and_allow_live_calls_safety(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_LIVE_CALLS", False)
    assert get_telephony_provider("mock").provider_name == "mock"

    for mode in ("asterisk", "exotel", "livekit_sip"):
        with pytest.raises(HTTPException) as exc:
            get_telephony_provider(mode)
        assert exc.value.status_code == 400
        assert "ALLOW_LIVE_CALLS=false" in exc.value.detail

    monkeypatch.setattr(settings, "ALLOW_LIVE_CALLS", True)
    monkeypatch.setattr(settings, "ASTERISK_ARI_URL", "http://localhost:8088/ari")
    monkeypatch.setattr(settings, "ASTERISK_ARI_USERNAME", "voicepulse")
    monkeypatch.setattr(settings, "ASTERISK_ARI_PASSWORD", "secret")
    monkeypatch.setattr(settings, "ASTERISK_SIP_ENDPOINT", "PJSIP/1001")
    assert get_telephony_provider("asterisk").provider_name == "asterisk"


def test_asterisk_endpoint_resolution(monkeypatch):
    monkeypatch.setattr(settings, "ASTERISK_ARI_URL", "http://localhost:8088/ari")
    monkeypatch.setattr(settings, "ASTERISK_ARI_USERNAME", "voicepulse")
    monkeypatch.setattr(settings, "ASTERISK_ARI_PASSWORD", "secret")

    monkeypatch.setattr(settings, "ASTERISK_SIP_ENDPOINT", "PJSIP/1001")
    p1 = AsteriskTelephonyProvider()
    assert p1.resolve_dial_endpoint("+919876543210") == "PJSIP/1001"

    monkeypatch.setattr(settings, "ASTERISK_SIP_ENDPOINT", "PJSIP/{number}@india_trunk")
    p2 = AsteriskTelephonyProvider()
    assert p2.resolve_dial_endpoint("+919876543210") == "PJSIP/+919876543210@india_trunk"


@pytest.mark.asyncio
async def test_asterisk_ari_connectivity_originate_hangup_and_external_media(monkeypatch):
    class MockARIResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.headers = {"content-type": "application/json"}
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError("HTTP error")

    async def mock_get(self, url, **kwargs):
        assert url.endswith("/asterisk/info")
        assert kwargs["auth"] == ("voicepulse", "secret")
        return MockARIResp(200, {"build": {"version": "20.7.0"}})

    async def mock_post(self, url, **kwargs):
        if url.endswith("/channels"):
            assert kwargs["params"]["endpoint"] == "PJSIP/1001"
            assert kwargs["params"]["app"] == "voicepulse"
            return MockARIResp(200, {"id": "vp-call-1", "state": "Down"})
        if url.endswith("/channels/externalMedia"):
            assert kwargs["params"]["format"] == "slin16"
            assert kwargs["params"]["encapsulation"] == "rtp"
            return MockARIResp(200, {"id": "ext-media-1"})
        return MockARIResp(404, {})

    async def mock_delete(self, url, **kwargs):
        assert url.endswith("/channels/vp-call-1")
        return MockARIResp(204, {})

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)
    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(httpx.AsyncClient, "delete", mock_delete)

    monkeypatch.setattr(settings, "ASTERISK_ARI_URL", "http://localhost:8088/ari")
    monkeypatch.setattr(settings, "ASTERISK_ARI_USERNAME", "voicepulse")
    monkeypatch.setattr(settings, "ASTERISK_ARI_PASSWORD", "secret")
    monkeypatch.setattr(settings, "ASTERISK_SIP_ENDPOINT", "PJSIP/1001")
    monkeypatch.setattr(settings, "ASTERISK_APP_NAME", "voicepulse")

    provider = AsteriskTelephonyProvider()

    health = await provider.check_connectivity()
    assert health["connected"] is True
    assert health["version"] == "20.7.0"

    init_res = await provider.initiate_outbound_call(
        OutboundCallRequest(
            call_id="call-1",
            customer_id="cust-1",
            customer_name="Suresh",
            destination_number="+919876543210",
            business_name="VoicePulse",
            call_purpose="Check-in",
            system_prompt="Be polite",
            status_callback_url="http://localhost:8000/api/webhooks/asterisk",
        )
    )
    assert init_res.provider_name == "asterisk"
    assert init_res.provider_call_id == "vp-call-1"
    assert init_res.status == "Initiating"

    ext_media = await provider.create_external_media_channel("127.0.0.1:40000")
    assert ext_media["id"] == "ext-media-1"

    hangup = await provider.cancel_call("vp-call-1")
    assert hangup.cancelled is True


def test_asterisk_ari_webhook_lifecycle_and_signature(client, auth_headers, db_session):
    from app.models.call import Call, CallStatus
    from app.models.customer import Customer

    cust = Customer(first_name="AsteriskUser", mobile_number="+919876512345")
    db_session.add(cust)
    db_session.flush()

    call = Call(
        customer_id=cust.id,
        provider_name="asterisk",
        provider_call_id="vp-ast-100",
        is_mock=False,
        status=CallStatus.INITIATING.value,
    )
    db_session.add(call)
    db_session.commit()

    old_secret = settings.ASTERISK_WEBHOOK_SECRET
    settings.ASTERISK_WEBHOOK_SECRET = "ast-secret"
    try:
        ev1 = json.dumps(
            {
                "type": "StasisStart",
                "channel": {"id": "vp-ast-100", "state": "Up"},
                "args": [str(call.id)],
            }
        ).encode("utf-8")
        sig1 = hmac.new(b"ast-secret", ev1, hashlib.sha256).hexdigest()

        bad = client.post(
            "/api/webhooks/asterisk",
            content=ev1,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": "sha256=bad"},
        )
        assert bad.status_code == 401

        r1 = client.post(
            "/api/webhooks/asterisk",
            content=ev1,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": f"sha256={sig1}"},
        )
        assert r1.status_code == 200
        assert r1.json()["call_status"] == "In Progress"

        ev2 = json.dumps(
            {
                "type": "ChannelDestroyed",
                "channel": {"id": "vp-ast-100", "state": "Up"},
                "cause_txt": "Normal Clearing",
            }
        ).encode("utf-8")
        sig2 = hmac.new(b"ast-secret", ev2, hashlib.sha256).hexdigest()
        r2 = client.post(
            "/api/webhooks/asterisk",
            content=ev2,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": f"sha256={sig2}"},
        )
        assert r2.status_code == 200
        assert r2.json()["call_status"] == "Completed"
    finally:
        settings.ASTERISK_WEBHOOK_SECRET = old_secret


def test_local_only_asterisk_test_endpoint_blocks_external_numbers(client, auth_headers, monkeypatch):
    # External / Indian mobile numbers MUST be rejected
    bad = client.post(
        "/api/settings/asterisk/local-test-call",
        headers=auth_headers,
        json={"extension": "+919876543210"},
    )
    assert bad.status_code == 400
    assert "only permits internal extensions" in bad.json()["detail"]

    bad2 = client.post(
        "/api/settings/asterisk/local-test-call",
        headers=auth_headers,
        json={"extension": "9999"},
    )
    assert bad2.status_code == 400

    # Allowed internal extension 1001 with mocked ARI response
    class MockARI:
        status_code = 200
        headers = {"content-type": "application/json"}

        def json(self):
            return {"id": "local-test-chan-1"}

    async def mock_post(self, url, **kwargs):
        assert kwargs["params"]["endpoint"] == "PJSIP/1001"
        return MockARI()

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(settings, "ASTERISK_ARI_URL", "http://127.0.0.1:8088/ari")
    monkeypatch.setattr(settings, "ASTERISK_ARI_USERNAME", "voicepulse")
    monkeypatch.setattr(settings, "ASTERISK_ARI_PASSWORD", "secret")

    ok = client.post(
        "/api/settings/asterisk/local-test-call",
        headers=auth_headers,
        json={"extension": "1001"},
    )
    assert ok.status_code == 200
    assert ok.json()["initiated"] is True
    assert ok.json()["channel_id"] == "local-test-chan-1"


@pytest.mark.asyncio
async def test_rtp_echo_server_and_packet_parser():
    import asyncio
    import socket
    import struct
    from app.integrations.telephony.rtp_bridge import RtpEchoBridgeServer, parse_rtp_packet

    # Build a valid 12-byte RTP header (version=2, pt=118/slin16, seq=42, ts=320, ssrc=999) + 320-byte PCM
    header = struct.pack("!BBHII", 0x80, 118, 42, 320, 999)
    pcm = b"\x01\x02" * 160
    pkt = header + pcm

    parsed = parse_rtp_packet(pkt)
    assert parsed is not None
    assert parsed.version == 2
    assert parsed.payload_type == 118
    assert parsed.sequence_number == 42
    assert parsed.payload == pcm

    srv = RtpEchoBridgeServer(listen_host="127.0.0.1", listen_port=0)
    await srv.start()
    try:
        sock = srv._transport.get_extra_info("sockname")
        port = sock[1]

        client_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client_sock.settimeout(2.0)
        client_sock.sendto(pkt, ("127.0.0.1", port))
        await asyncio.sleep(0.05)
        echoed, _ = client_sock.recvfrom(2048)
        client_sock.close()

        echoed_parsed = parse_rtp_packet(echoed)
        assert echoed_parsed is not None
        assert echoed_parsed.payload == pcm
        assert echoed_parsed.payload_type == 118
        assert echoed_parsed.ssrc != 999
        assert echoed_parsed.sequence_number == 1
        assert srv.packets_received == 1
        assert srv.packets_sent == 1
    finally:
        srv.stop()


@pytest.mark.asyncio
async def test_ari_stasis_bridge_lifecycle_mocked(monkeypatch):
    from app.integrations.telephony.asterisk_ari_listener import AsteriskAriEventManager

    calls_made = []

    class MockResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    async def mock_post(self, url, **kwargs):
        calls_made.append(("POST", url, kwargs.get("params")))
        if url.endswith("/bridges"):
            return MockResp({"id": "bridge-1"})
        if url.endswith("/channels/externalMedia"):
            return MockResp({"id": "ext-rtp-1"})
        return MockResp({})

    async def mock_delete(self, url, **kwargs):
        calls_made.append(("DELETE", url, None))
        return MockResp({})

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(httpx.AsyncClient, "delete", mock_delete)
    monkeypatch.setattr(settings, "ASTERISK_ARI_URL", "http://127.0.0.1:8088/ari")
    monkeypatch.setattr(settings, "ASTERISK_ARI_USERNAME", "voicepulse")
    monkeypatch.setattr(settings, "ASTERISK_ARI_PASSWORD", "secret")
    monkeypatch.setattr(settings, "ASTERISK_APP_NAME", "voicepulse")

    mgr = AsteriskAriEventManager()

    # UnicastRTP channel entering Stasis should be ignored
    await mgr.handle_event(
        {"type": "StasisStart", "channel": {"id": "ext-rtp-1", "name": "UnicastRTP/127.0.0.1:40000"}}
    )
    assert len(mgr.active_bridges) == 0

    # PJSIP/1001 entering Stasis should create mixing bridge + externalMedia
    await mgr.handle_event(
        {"type": "StasisStart", "channel": {"id": "pjsip-1001-1", "name": "PJSIP/1001-0001"}}
    )
    assert "pjsip-1001-1" in mgr.active_bridges
    assert any(c[0] == "POST" and c[1].endswith("/bridges") for c in calls_made)
    assert any(c[0] == "POST" and c[1].endswith("/channels/externalMedia") for c in calls_made)

    # StasisEnd cleans up bridge and externalMedia channel
    await mgr.handle_event({"type": "StasisEnd", "channel": {"id": "pjsip-1001-1"}})
    assert "pjsip-1001-1" not in mgr.active_bridges
    assert any(c[0] == "DELETE" and c[1].endswith("/channels/ext-rtp-1") for c in calls_made)
    assert any(c[0] == "DELETE" and c[1].endswith("/bridges/bridge-1") for c in calls_made)


def test_rtp_stats_endpoint(client, auth_headers):
    res = client.get("/api/settings/asterisk/rtp-stats", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    assert "ari_ws_connected" in body
    assert "rtp" in body
