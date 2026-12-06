from datetime import datetime
from typing import Optional
import uuid
from pydantic import BaseModel, Field


class AgentConfigUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    business_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    call_purpose: Optional[str] = Field(default=None, min_length=3, max_length=300)
    system_prompt: Optional[str] = Field(default=None, min_length=20)
    default_language: Optional[str] = Field(default=None, min_length=2, max_length=64)
    lyzr_agent_id: Optional[str] = Field(default=None, max_length=120)


class AgentConfigOut(BaseModel):
    id: uuid.UUID
    name: str
    business_name: str
    call_purpose: str
    system_prompt: str
    default_language: str
    lyzr_agent_id: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
