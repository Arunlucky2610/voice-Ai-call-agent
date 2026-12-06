from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, Field


class CallInitiateRequest(BaseModel):
    mode: Optional[str] = Field(
        default=None,
        description="Optional override: 'mock' to force safe simulation, or 'live' when live calling is enabled.",
    )
    mock_scenario: Optional[str] = Field(
        default="completed_bilingual",
        description="Used only for mock calls: completed_bilingual | completed_english | no_answer | busy | failed",
    )
    agent_config_id: Optional[uuid.UUID] = None


class CallCustomerSummary(BaseModel):
    id: uuid.UUID
    first_name: str
    mobile_number: str
    masked_mobile_number: str
    email: Optional[str] = None


class CallOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    customer: Optional[CallCustomerSummary] = None
    agent_config_id: Optional[uuid.UUID] = None
    provider_name: str
    provider_call_id: Optional[str] = None
    is_mock: bool
    status: str
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    recording_url: Optional[str] = None
    transcript: Optional[str] = None
    ai_summary: Optional[str] = None
    call_outcome: Optional[str] = None
    error_message: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
    has_transcript: bool = False
    has_recording: bool = False

    model_config = {"from_attributes": True}


class CallListResponse(BaseModel):
    items: List[CallOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class MockProgressRequest(BaseModel):
    scenario: str = Field(
        default="completed_bilingual",
        description="completed_bilingual | completed_english | no_answer | busy | failed",
    )
    auto_complete: bool = True
