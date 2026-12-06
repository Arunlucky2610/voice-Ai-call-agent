import json
import logging
from typing import Optional

from app.core.config import settings
from app.core.languages import SUPPORTED_LANGUAGES, resolve_turn_language
from app.integrations.lyzr.client import LyzrClient
from app.integrations.lyzr.schemas import (
    LyzrAgentStatus,
    LyzrCallSummaryResult,
    LyzrChatRequest,
    LyzrChatResponse,
)

logger = logging.getLogger(__name__)


class LyzrVoiceAgentService:
    """
    Modular orchestration wrapper around Lyzr AI for customer voice calls.
    - Separates AI intelligence (Lyzr) from telephony transport (Exotel / Mock).
    - Never falls back to OpenAI.
    - Handles session context building, live turn inference, and post-call summarization.
    """

    def __init__(self, client: Optional[LyzrClient] = None) -> None:
        self.client = client or LyzrClient()

    def build_call_instructions(
        self,
        *,
        customer_name: str,
        business_name: str,
        call_purpose: str,
        base_prompt: str,
        language_hint: str = "auto",
        customer_preferred_language: Optional[str] = None,
        active_language: Optional[str] = None,
    ) -> str:
        supported = ", ".join(
            f"{p.name} ({p.code})" for p in SUPPORTED_LANGUAGES.values()
        )
        pref = customer_preferred_language or language_hint or "auto"
        current_lang = active_language or (pref if pref != "auto" else "auto-detect")
        return (
            f"{base_prompt.strip()}\n\n"
            f"--- CALL CONTEXT ---\n"
            f"Business Name: {business_name}\n"
            f"Call Purpose: {call_purpose}\n"
            f"Customer Name: {customer_name}\n"
            f"Supported Languages: {supported}\n"
            f"Customer Language Preference: {pref}\n"
            f"Current Active Language: {current_lang}\n"
            f"Language Behavior: Automatically detect the customer's spoken language, respond in the same language, "
            f"support seamless mid-call switching (e.g., Telugu -> English -> Hindi) while preserving context, "
            f"and if uncertain about the language, politely ask the customer which language they prefer.\n"
            f"Remember: You are speaking directly to the customer ({customer_name}), not to an administrator."
        )

    async def verify_agent(self, agent_id_override: Optional[str] = None) -> LyzrAgentStatus:
        agent_id = (agent_id_override or settings.LYZR_AGENT_ID or "").strip()
        if not settings.LYZR_API_KEY or not agent_id:
            return LyzrAgentStatus(
                configured=False,
                reachable=False,
                agent_id=agent_id or None,
                error_message="Lyzr credentials missing: set LYZR_API_KEY and LYZR_AGENT_ID in backend .env.",
            )
        return await self.client.get_voice_agent(agent_id)

    async def run_conversation_turn(
        self,
        *,
        call_id: str,
        customer_name: str,
        customer_utterance: str,
        business_name: str,
        call_purpose: str,
        base_prompt: str,
        agent_id_override: Optional[str] = None,
        current_language: Optional[str] = None,
        customer_preferred_language: Optional[str] = None,
    ) -> LyzrChatResponse:
        agent_id = (agent_id_override or settings.LYZR_AGENT_ID or "").strip()
        if not settings.LYZR_API_KEY or not agent_id:
            return LyzrChatResponse(
                success=False,
                error_message="Lyzr AI is not configured (LYZR_API_KEY / LYZR_AGENT_ID missing).",
            )

        lang_resolution = resolve_turn_language(
            utterance=customer_utterance,
            current_language=current_language,
            customer_preferred_language=customer_preferred_language,
        )
        active_lang = lang_resolution["active_language"]
        uncertain_note = (
            "\n[Note: Spoken language detection is uncertain; politely ask the customer which language they prefer.]"
            if lang_resolution["uncertain"]
            else ""
        )

        user_id = settings.LYZR_USER_ID or settings.DEFAULT_ADMIN_EMAIL
        prompt_message = (
            f"[System Instructions]\n"
            f"{self.build_call_instructions(customer_name=customer_name, business_name=business_name, call_purpose=call_purpose, base_prompt=base_prompt, customer_preferred_language=customer_preferred_language, active_language=str(active_lang) if active_lang else None)}"
            f"{uncertain_note}\n\n"
            f"[Customer said]\n{customer_utterance}"
        )
        return await self.client.inference_chat(
            LyzrChatRequest(
                user_id=user_id,
                agent_id=agent_id,
                message=prompt_message,
                session_id=f"call_{call_id}",
            )
        )

    async def summarize_transcript(
        self,
        *,
        call_id: str,
        customer_name: str,
        transcript: str,
        agent_id_override: Optional[str] = None,
    ) -> LyzrCallSummaryResult:
        if not transcript or not transcript.strip():
            return LyzrCallSummaryResult(
                generated_by_lyzr=False,
                error_message="No transcript available to summarize.",
            )

        agent_id = (agent_id_override or settings.LYZR_AGENT_ID or "").strip()
        if not settings.LYZR_API_KEY or not agent_id:
            return LyzrCallSummaryResult(
                generated_by_lyzr=False,
                error_message="Lyzr credentials unavailable for automatic AI summarization.",
            )

        user_id = settings.LYZR_USER_ID or settings.DEFAULT_ADMIN_EMAIL
        message = (
            "Summarize the following customer voice call transcript in 2-4 concise sentences in English. "
            "Also classify a short call outcome label (e.g., Interested, Callback Requested, Not Interested, Resolved). "
            'Return strict JSON: {"summary": "...", "outcome": "..."}.\n\n'
            f"Customer Name: {customer_name}\n"
            f"Transcript:\n{transcript}"
        )

        resp = await self.client.inference_chat(
            LyzrChatRequest(
                user_id=user_id,
                agent_id=agent_id,
                message=message,
                session_id=f"summary_{call_id}",
            )
        )
        if not resp.success or not resp.response_text:
            return LyzrCallSummaryResult(
                generated_by_lyzr=False,
                error_message=resp.error_message or "Empty response from Lyzr summarization.",
            )

        text = resp.response_text.strip()
        try:
            # Handle markdown fenced JSON if returned
            if text.startswith("```"):
                text = text.strip("`")
                if text.startswith("json"):
                    text = text[4:].strip()
            parsed = json.loads(text)
            return LyzrCallSummaryResult(
                generated_by_lyzr=True,
                summary=str(parsed.get("summary") or resp.response_text),
                outcome=str(parsed.get("outcome") or "Completed"),
            )
        except Exception:
            return LyzrCallSummaryResult(
                generated_by_lyzr=True,
                summary=resp.response_text.strip(),
                outcome="Completed",
            )


lyzr_voice_service = LyzrVoiceAgentService()
