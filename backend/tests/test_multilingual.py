import httpx
import pytest

from app.core.config import settings
from app.core.languages import (
    SUPPORTED_LANGUAGES,
    detect_text_language,
    resolve_turn_language,
)
from app.integrations.lyzr.client import LyzrClient
from app.integrations.lyzr.voice_agent import LyzrVoiceAgentService


def test_multilingual_detection_all_configured_languages():
    samples = {
        "te-IN": "నమస్కారం, నాకు వివరాలు కావాలి",
        "en-IN": "Hello, please share the appointment details",
        "hi-IN": "नमस्ते, मुझे जानकारी चाहिए",
        "ta-IN": "வணக்கம், எனக்கு விவரங்கள் வேண்டும்",
        "kn-IN": "ನಮಸ್ಕಾರ, ನನಗೆ ಮಾಹಿತಿ ಬೇಕು",
        "ml-IN": "നമസ്കാരം, എനിക്ക് വിവരങ്ങൾ വേണം",
    }
    for expected_code, text in samples.items():
        assert expected_code in SUPPORTED_LANGUAGES
        detected, conf = detect_text_language(text)
        assert detected == expected_code
        assert conf >= 0.45

    uncertain_code, _ = detect_text_language("12345 ???")
    assert uncertain_code is None


def test_mid_call_language_switching_transitions():
    # Turn 1: Telugu
    t1 = resolve_turn_language("నమస్కారం, ఇప్పుడు మాట్లాడవచ్చు")
    assert t1["active_language"] == "te-IN"
    assert t1["switched"] is False
    assert t1["uncertain"] is False

    # Turn 2: Telugu -> English
    t2 = resolve_turn_language(
        "Actually let us continue in English please",
        current_language=str(t1["active_language"]),
    )
    assert t2["active_language"] == "en-IN"
    assert t2["switched"] is True

    # Turn 3: English -> Hindi
    t3 = resolve_turn_language(
        "अब आप हिंदी में बात कर सकते हैं",
        current_language=str(t2["active_language"]),
    )
    assert t3["active_language"] == "hi-IN"
    assert t3["switched"] is True

    # Turn 4: Hindi -> Telugu
    t4 = resolve_turn_language(
        "సరే, మళ్ళీ తెలుగులో మాట్లాడుదాం",
        current_language=str(t3["active_language"]),
    )
    assert t4["active_language"] == "te-IN"
    assert t4["switched"] is True

    # Uncertain input with no prior language prompts polite clarification
    uncertain = resolve_turn_language("...")
    assert uncertain["uncertain"] is True
    assert uncertain["active_language"] is None


@pytest.mark.asyncio
async def test_lyzr_multilingual_turns_preserve_session_mocked(monkeypatch):
    captured_turns = []

    class MockResp:
        status_code = 200
        headers = {"content-type": "application/json"}
        text = "{}"

        def json(self):
            return {"response": "Acknowledged"}

    async def mock_post(self, url, **kwargs):
        captured_turns.append(kwargs["json"])
        return MockResp()

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)
    monkeypatch.setattr(settings, "LYZR_API_KEY", "lyzr-test-key")
    monkeypatch.setattr(settings, "LYZR_AGENT_ID", "agent-multi-1")

    svc = LyzrVoiceAgentService(client=LyzrClient(api_key="lyzr-test-key"))

    # Telugu -> English -> Hindi -> Telugu on same call_id
    await svc.run_conversation_turn(
        call_id="multi-99",
        customer_name="Kiran",
        customer_utterance="నమస్కారం",
        business_name="Acme",
        call_purpose="Support",
        base_prompt="Be polite",
        current_language=None,
    )
    await svc.run_conversation_turn(
        call_id="multi-99",
        customer_name="Kiran",
        customer_utterance="Switch to English please",
        business_name="Acme",
        call_purpose="Support",
        base_prompt="Be polite",
        current_language="te-IN",
    )
    await svc.run_conversation_turn(
        call_id="multi-99",
        customer_name="Kiran",
        customer_utterance="अब हिंदी में बताइए",
        business_name="Acme",
        call_purpose="Support",
        base_prompt="Be polite",
        current_language="en-IN",
    )

    assert len(captured_turns) == 3
    assert all(t["session_id"] == "call_multi-99" for t in captured_turns)
    assert "Current Active Language: te-IN" in captured_turns[0]["message"]
    assert "Current Active Language: en-IN" in captured_turns[1]["message"]
    assert "Current Active Language: hi-IN" in captured_turns[2]["message"]


def test_customer_preferred_language_and_integrations_matrix(client, auth_headers):
    created = client.post(
        "/api/customers",
        headers=auth_headers,
        json={
            "first_name": "Meera",
            "mobile_number": "9876511122",
            "preferred_language": "hi-IN",
        },
    )
    assert created.status_code == 201
    assert created.json()["preferred_language"] == "hi-IN"

    integ = client.get("/api/settings/integrations", headers=auth_headers)
    assert integ.status_code == 200
    langs = integ.json()["audio_pipeline"]["supported_languages"]
    codes = {item["code"] for item in langs}
    assert {"te-IN", "en-IN", "hi-IN", "ta-IN", "kn-IN", "ml-IN"}.issubset(codes)
    # Honest verification status: real audio is false until live audio tests run
    assert all(item["verified_real_audio"] is False for item in langs)
