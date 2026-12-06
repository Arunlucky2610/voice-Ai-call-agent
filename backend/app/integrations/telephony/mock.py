from datetime import datetime, timezone
import uuid
from typing import Dict, Tuple

from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.schemas import (
    CancelCallResult,
    OutboundCallRequest,
    OutboundCallResult,
)
from app.models.call import CallStatus


class MockTelephonyProvider(TelephonyProvider):
    """
    Safe development/testing telephony provider.
    Never dials real phone numbers or spends telephony/AI credits.
    Generates deterministic, clearly labeled mock call IDs and optional bilingual simulation scripts.
    """

    provider_name = "mock"
    is_mock = True
    supports_cancel = True

    async def initiate_outbound_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        mock_sid = f"mock_call_{uuid.uuid4().hex[:14]}"
        return OutboundCallResult(
            provider_name=self.provider_name,
            provider_call_id=mock_sid,
            is_mock=True,
            status=CallStatus.INITIATING.value,
            raw_response={
                "mock": True,
                "provider_call_id": mock_sid,
                "destination_masked": f"***{request.destination_number[-4:]}",
                "note": "Mock telephony simulation initiated. No real PSTN call placed.",
            },
        )

    async def cancel_call(self, provider_call_id: str) -> CancelCallResult:
        return CancelCallResult(
            supported=True,
            cancelled=True,
            message=f"Mock call {provider_call_id} cancelled cleanly.",
        )

    @staticmethod
    def build_mock_outcome(
        customer_name: str,
        business_name: str,
        call_purpose: str,
        scenario: str = "completed_bilingual",
    ) -> Tuple[str, int, str, str, str, Dict[str, str]]:
        """
        Return (status, duration_seconds, transcript, ai_summary, call_outcome, metadata)
        for testing UI & workflows without spending credits.
        """
        if scenario == "no_answer":
            return (
                CallStatus.NO_ANSWER.value,
                0,
                "",
                "[MOCK SIMULATION] Customer did not pick up after ringing. No conversation occurred.",
                "No Answer",
                {"mock_scenario": scenario},
            )
        if scenario == "busy":
            return (
                CallStatus.BUSY.value,
                0,
                "",
                "[MOCK SIMULATION] Customer line was busy. Suggested retry later.",
                "Line Busy",
                {"mock_scenario": scenario},
            )
        if scenario == "failed":
            return (
                CallStatus.FAILED.value,
                0,
                "",
                "[MOCK SIMULATION] Simulated carrier connection failure.",
                "Connection Failed",
                {"mock_scenario": scenario},
            )
        if scenario == "completed_english":
            transcript = (
                f"[MOCK TRANSCRIPT - SIMULATION ONLY]\n"
                f"AI Assistant: Hello {customer_name}, good afternoon! I am an AI calling assistant calling on behalf of {business_name}. Is this a convenient time to speak for a minute?\n"
                f"{customer_name}: Yes, sure. Please go ahead.\n"
                f"AI Assistant: Thank you! I am calling regarding {call_purpose}. Would you like me to share a quick update or assist with any questions?\n"
                f"{customer_name}: Yes, please share the details and send a confirmation message too.\n"
                f"AI Assistant: Certainly, {customer_name}. I have noted your request and our team will follow up with the confirmation. Thank you for your time and have a great day!"
            )
            summary = (
                f"[MOCK AI SUMMARY] Customer {customer_name} answered the call and confirmed it was a convenient time. "
                f"Discussed '{call_purpose}' in English. Customer requested details and a follow-up confirmation. Call ended politely."
            )
            return (
                CallStatus.COMPLETED.value,
                42,
                transcript,
                summary,
                "Positive - Follow-up Requested",
                {"mock_scenario": scenario, "language_detected": "en-IN"},
            )

        # Default: completed_bilingual (Telugu + English code-switching)
        transcript = (
            f"[MOCK TRANSCRIPT - SIMULATION ONLY]\n"
            f"AI Assistant: నమస్కారం {customer_name} గారు! Hello, I am an AI calling assistant calling on behalf of {business_name}. ఇప్పుడు మాట్లాడటానికి మీకు convenient గా ఉందా?\n"
            f"{customer_name}: ఆ, చెప్పండి. I have a couple of minutes, తెలుగు లేదా English లో మాట్లాడవచ్చు.\n"
            f"AI Assistant: ధన్యవాదాలు {customer_name} గారు. మేము '{call_purpose}' గురించి call చేస్తున్నాము. మీకు దీనిపై ఏవైనా questions ఉన్నాయా లేదా callback కావాలా?\n"
            f"{customer_name}: అవును, నాకు details WhatsApp లేదా email లో పంపిస్తే బాగుంటుంది. Next week లో మళ్ళీ call చేయండి.\n"
            f"AI Assistant: తప్పకుండా {customer_name} గారు. మీ preference నేను note చేసుకున్నాను. మా team మీకు details share చేస్తుంది. మీ సమయానికి చాలా ధన్యవాదాలు, శుభ దినం!"
        )
        summary = (
            f"[MOCK AI SUMMARY] Bilingual Telugu-English conversation with {customer_name} on behalf of {business_name}. "
            f"Customer confirmed availability, engaged in natural Telugu-English code-switching regarding '{call_purpose}', "
            f"and requested details via message with a follow-up call next week."
        )
        return (
            CallStatus.COMPLETED.value,
            54,
            transcript,
            summary,
            "Completed - Callback Next Week",
            {"mock_scenario": scenario, "language_detected": "te-IN / en-IN"},
        )
