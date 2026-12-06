from datetime import datetime
from typing import List, Optional
import uuid
from pydantic import BaseModel

from app.schemas.call import CallOut
from app.schemas.customer import CustomerOut


class StatusCount(BaseModel):
    status: str
    count: int


class DailyCallPoint(BaseModel):
    date: str
    total: int
    completed: int
    failed: int


class DashboardStats(BaseModel):
    total_customers: int
    eligible_customers: int
    total_calls: int
    successful_calls: int
    failed_calls: int
    active_calls: int
    total_duration_seconds: int
    mock_calls_count: int
    live_calls_count: int
    status_breakdown: List[StatusCount]
    daily_activity: List[DailyCallPoint]
    telephony_mode: str
    allow_live_calls: bool
    lyzr_configured: bool
    exotel_configured: bool


class DashboardOverviewResponse(BaseModel):
    stats: DashboardStats
    recent_calls: List[CallOut]
    recent_customers: List[CustomerOut]
