from typing import Any, Dict, Optional
from pydantic import BaseModel


class LyzrAgentStatus(BaseModel):
    configured: bool
    reachable: bool
    agent_id: Optional[str] = None
    agent_name: Optional[str] = None
    details: Dict[str, Any] = {}
    error_message: Optional[str] = None


class LyzrChatRequest(BaseModel):
    user_id: str
    agent_id: str
    message: str
    session_id: Optional[str] = None


class LyzrChatResponse(BaseModel):
    success: bool
    response_text: str = ""
    session_id: Optional[str] = None
    raw_response: Dict[str, Any] = {}
    error_message: Optional[str] = None


class LyzrCallSummaryResult(BaseModel):
    generated_by_lyzr: bool
    summary: Optional[str] = None
    outcome: Optional[str] = None
    error_message: Optional[str] = None
