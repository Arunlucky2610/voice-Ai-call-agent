import logging
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings
from app.integrations.lyzr.schemas import LyzrAgentStatus, LyzrChatRequest, LyzrChatResponse

logger = logging.getLogger(__name__)


class LyzrClient:
    """
    HTTP client for official Lyzr Studio APIs.
    Endpoints used (verified against docs.lyzr.ai):
      - Voice Agent Details: GET {LYZR_VOICE_BASE_URL}/v1/agents/{agentId}
      - Agent Chat Inference: POST {LYZR_BASE_URL}/v3/inference/chat/
      - Agent Webhooks API: POST {LYZR_SCHEDULER_BASE_URL}/agent-webhooks/
    All requests authenticate via the `x-api-key` header.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        voice_base_url: Optional[str] = None,
        scheduler_base_url: Optional[str] = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.LYZR_API_KEY).strip()
        self.base_url = (base_url or settings.LYZR_BASE_URL).rstrip("/")
        self.voice_base_url = (voice_base_url or settings.LYZR_VOICE_BASE_URL).rstrip("/")
        self.scheduler_base_url = (scheduler_base_url or settings.LYZR_SCHEDULER_BASE_URL).rstrip("/")

    def _headers(self) -> Dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
        }

    async def get_voice_agent(self, agent_id: str) -> LyzrAgentStatus:
        """
        Inspect an existing Lyzr Voice Agent via:
          GET https://voice-livekit.studio.lyzr.ai/v1/agents/{agentId}
        """
        if not self.api_key or not agent_id:
            return LyzrAgentStatus(
                configured=False,
                reachable=False,
                agent_id=agent_id or None,
                error_message="LYZR_API_KEY or LYZR_AGENT_ID is not configured.",
            )

        url = f"{self.voice_base_url}/v1/agents/{agent_id}"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(url, headers={"x-api-key": self.api_key})
            if resp.status_code == 200:
                payload = resp.json()
                return LyzrAgentStatus(
                    configured=True,
                    reachable=True,
                    agent_id=agent_id,
                    agent_name=payload.get("name") or payload.get("agent_name"),
                    details=payload if isinstance(payload, dict) else {"data": payload},
                )
            return LyzrAgentStatus(
                configured=True,
                reachable=False,
                agent_id=agent_id,
                error_message=f"Lyzr Voice API returned HTTP {resp.status_code}: {resp.text[:300]}",
            )
        except Exception as exc:
            logger.warning("Lyzr voice agent lookup failed: %s", exc)
            return LyzrAgentStatus(
                configured=True,
                reachable=False,
                agent_id=agent_id,
                error_message=f"Unable to reach Lyzr Voice API: {exc}",
            )

    async def inference_chat(self, payload: LyzrChatRequest) -> LyzrChatResponse:
        """
        Execute agent inference via official Lyzr v3 Chat API:
          POST https://agent-prod.studio.lyzr.ai/v3/inference/chat/
        """
        if not self.api_key:
            return LyzrChatResponse(
                success=False,
                error_message="LYZR_API_KEY is not configured.",
            )

        url = f"{self.base_url}/v3/inference/chat/"
        body: Dict[str, Any] = {
            "user_id": payload.user_id,
            "agent_id": payload.agent_id,
            "message": payload.message,
        }
        if payload.session_id:
            body["session_id"] = payload.session_id

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, headers=self._headers(), json=body)
            data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"raw": resp.text}
            if resp.status_code >= 400:
                return LyzrChatResponse(
                    success=False,
                    raw_response=data if isinstance(data, dict) else {"raw": str(data)},
                    error_message=f"Lyzr inference API error ({resp.status_code}): {data}",
                )

            response_text = ""
            if isinstance(data, dict):
                response_text = str(
                    data.get("response")
                    or data.get("message")
                    or data.get("output")
                    or ""
                )
            return LyzrChatResponse(
                success=True,
                response_text=response_text,
                session_id=payload.session_id,
                raw_response=data if isinstance(data, dict) else {"raw": str(data)},
            )
        except Exception as exc:
            logger.warning("Lyzr inference chat failed: %s", exc)
            return LyzrChatResponse(
                success=False,
                error_message=f"Lyzr inference request failed: {exc}",
            )

    async def create_agent_webhook(
        self,
        agent_id: str,
        user_id: str,
        description: str = "Outbound voice call workflow trigger",
    ) -> Dict[str, Any]:
        """
        Register an external webhook trigger via:
          POST https://scheduler.studio.lyzr.ai/agent-webhooks/
        """
        if not self.api_key:
            raise ValueError("LYZR_API_KEY is required to register a Lyzr webhook.")

        url = f"{self.scheduler_base_url}/agent-webhooks/"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                headers=self._headers(),
                json={
                    "agent_id": agent_id,
                    "user_id": user_id,
                    "description": description,
                },
            )
            resp.raise_for_status()
            return resp.json()
