import asyncio
import math
import struct
from unittest.mock import AsyncMock, patch

import pytest

from app.core.config import settings
from app.integrations.lyzr.schemas import LyzrChatResponse
from app.integrations.telephony.asterisk import AsteriskTelephonyProvider
from app.integrations.telephony.rtp_bridge import (
    RtpEchoBridgeServer,
    VAD_BARGE_IN_FRAMES,
    VAD_MIN_SPEECH_FRAMES,
    VAD_SILENCE_END_FRAMES,
)
from app.services.speech.lyzr_voice_pipeline import (
    CreditSafeLyzrBrain,
    pcm16_8k_to_ulaw,
    pcm16_to_ulaw_8k,
    ulaw_to_pcm16_16k,
    ulaw_to_pcm16_8k,
)


def _make_ulaw_tone(samples: int = 160, amplitude: int = 12000) -> bytes:
    pcm = b"".join(
        struct.pack("<h", int(amplitude * math.sin(2 * math.pi * 440 * i / 8000)))
        for i in range(samples)
    )
    return pcm16_8k_to_ulaw(pcm)


def _make_ulaw_silence(samples: int = 160) -> bytes:
    return b"\xff" * samples


def test_ulaw_pcm16_roundtrip_lengths():
    ulaw_in = _make_ulaw_tone(160)
    assert len(ulaw_in) == 160

    pcm8k = ulaw_to_pcm16_8k(ulaw_in)
    assert len(pcm8k) == 320

    pcm16k = ulaw_to_pcm16_16k(ulaw_in)
    assert 636 <= len(pcm16k) <= 640
    assert len(pcm16k) % 2 == 0

    ulaw_out = pcm16_to_ulaw_8k(pcm8k, source_rate=8000, channels=1)
    assert len(ulaw_out) == 160


def test_vad_ignores_short_noise_burst():
    srv = RtpEchoBridgeServer()
    srv.configure_session(mode="ai_voice", call_id="test-short")
    srv._greeted = True
    scheduled = []
    srv._schedule_turn = lambda buf: scheduled.append(buf)

    loud = _make_ulaw_tone(160, amplitude=10000)
    quiet = _make_ulaw_silence(160)

    for _ in range(5):
        srv.handle_ai_voice_packet(loud, 0, ("127.0.0.1", 10000))
    for _ in range(VAD_SILENCE_END_FRAMES):
        srv.handle_ai_voice_packet(quiet, 0, ("127.0.0.1", 10000))

    assert scheduled == []


def test_vad_triggers_turn_after_speech_and_silence():
    srv = RtpEchoBridgeServer()
    srv.configure_session(mode="ai_voice", call_id="test-turn")
    srv._greeted = True
    scheduled = []
    srv._schedule_turn = lambda buf: scheduled.append(buf)

    loud = _make_ulaw_tone(160, amplitude=10000)
    quiet = _make_ulaw_silence(160)

    for _ in range(VAD_MIN_SPEECH_FRAMES + 3):
        srv.handle_ai_voice_packet(loud, 0, ("127.0.0.1", 10000))
    for _ in range(VAD_SILENCE_END_FRAMES):
        srv.handle_ai_voice_packet(quiet, 0, ("127.0.0.1", 10000))

    assert len(scheduled) == 1
    assert len(scheduled[0]) == (VAD_MIN_SPEECH_FRAMES + 3 + VAD_SILENCE_END_FRAMES) * 160


@pytest.mark.asyncio
async def test_barge_in_cancels_active_playback_task():
    srv = RtpEchoBridgeServer()
    srv.configure_session(mode="ai_voice", call_id="test-barge")
    srv._greeted = True
    srv._allow_barge_in = True

    async def dummy_playback():
        await asyncio.sleep(5)

    task = asyncio.create_task(dummy_playback())
    srv._playback_task = task

    loud = _make_ulaw_tone(160, amplitude=12000)
    for _ in range(VAD_BARGE_IN_FRAMES):
        srv.handle_ai_voice_packet(loud, 0, ("127.0.0.1", 10000))

    await asyncio.sleep(0)
    assert task.cancelled() or task.cancelling() > 0


@pytest.mark.asyncio
async def test_credit_safe_lyzr_brain_guards_and_turn_flow(monkeypatch):
    brain = CreditSafeLyzrBrain()
    monkeypatch.setattr(settings, "LYZR_API_KEY", "test-key")
    monkeypatch.setattr(settings, "LYZR_AGENT_ID", "6b157282906b7e7b383facfb")

    mock_turn = AsyncMock(
        return_value=LyzrChatResponse(
            success=True,
            response_text="**Sure!** We can book that for you. - Item 1. Extra third sentence.",
        )
    )

    with patch("app.services.speech.lyzr_voice_pipeline.lyzr_voice_service.run_conversation_turn", new=mock_turn):
        # Empty, noise, and 1-word filler must NOT spend a Lyzr credit
        for noise in ("", "   ", "...", "um", "uhh"):
            res = await brain.generate_reply(call_id="c1", user_text=noise)
            assert res is None
        # Short greeting gets local spoken response with 0 Lyzr credits
        greet_reply = await brain.generate_reply(call_id="c1", user_text="Hello.")
        assert greet_reply is not None and "hear you clearly" in greet_reply
        assert brain.lyzr_calls_made == 0
        assert mock_turn.await_count == 0

        # Meaningful utterance calls Lyzr once with scoped session and plain-text 2-sentence reply
        reply = await brain.generate_reply(
            call_id="c1",
            user_text="Can you tell me your pricing?",
            detected_language="en",
        )
        assert brain.lyzr_calls_made == 1
        assert mock_turn.await_count == 1
        assert mock_turn.await_args.kwargs["call_id"] == "6b157282906b7e7b383facfb-c1"
        assert "*" not in reply
        assert reply == "Sure! We can book that for you."


@pytest.mark.asyncio
async def test_originate_local_extension_ai_voice_app_args(monkeypatch):
    monkeypatch.setattr(settings, "ASTERISK_ARI_URL", "http://127.0.0.1:8088/ari")
    monkeypatch.setattr(settings, "ASTERISK_ARI_USERNAME", "voicepulse")
    monkeypatch.setattr(settings, "ASTERISK_ARI_PASSWORD", "secret")
    monkeypatch.setattr(settings, "ASTERISK_APP_NAME", "voicepulse")

    captured = {}

    class FakeResp:
        status_code = 200
        headers = {"content-type": "application/json"}

        def json(self):
            return {"id": "chan-1002"}

    async def fake_post(url, params=None, auth=None):
        captured["url"] = url
        captured["params"] = params
        return FakeResp()

    with patch("app.integrations.telephony.asterisk.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.post.side_effect = fake_post
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        res = await AsteriskTelephonyProvider().originate_local_extension("1002", mode="ai_voice")
        assert res["initiated"] is True
        assert res["mode"] == "ai_voice"
        assert captured["params"]["appArgs"] == "ai_voice"
        assert captured["params"]["endpoint"] == "PJSIP/1002"
