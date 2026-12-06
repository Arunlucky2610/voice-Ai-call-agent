from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel


class OutboundCallRequest(BaseModel):
    call_id: str
    customer_id: str
    customer_name: str
    destination_number: str  # Verified E.164 number from DB
    business_name: str
    call_purpose: str
    system_prompt: str
    status_callback_url: str
    media_stream_url: Optional[str] = None
    record_call: bool = True
    lyzr_agent_id: Optional[str] = None


class OutboundCallResult(BaseModel):
    provider_name: str
    provider_call_id: str
    is_mock: bool
    status: str  # Canonical CallStatus value
    raw_response: Dict[str, Any] = {}
    error_message: Optional[str] = None


class CancelCallResult(BaseModel):
    supported: bool
    cancelled: bool
    message: str


class NormalizedTelephonyWebhook(BaseModel):
    provider_name: str
    provider_call_id: str
    internal_call_id: Optional[str] = None
    status: str  # Canonical CallStatus value
    duration_seconds: Optional[int] = None
    recording_url: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    raw_payload: Dict[str, Any] = {}
