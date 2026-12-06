from datetime import datetime, timedelta, timezone
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.phone import mask_phone_number
from app.models.call import ACTIVE_CALL_STATUSES, Call, CallStatus
from app.models.customer import Customer
from app.schemas.call import CallCustomerSummary, CallOut
from app.schemas.dashboard import (
    DailyCallPoint,
    DashboardOverviewResponse,
    DashboardStats,
    StatusCount,
)
from app.services.customer_service import _enrich_customer_stats


def serialize_call(call: Call) -> CallOut:
    customer_summary = None
    if call.customer:
        customer_summary = CallCustomerSummary(
            id=call.customer.id,
            first_name=call.customer.first_name,
            mobile_number=call.customer.mobile_number,
            masked_mobile_number=mask_phone_number(call.customer.mobile_number),
            email=call.customer.email,
        )
    return CallOut(
        id=call.id,
        customer_id=call.customer_id,
        customer=customer_summary,
        agent_config_id=call.agent_config_id,
        provider_name=call.provider_name,
        provider_call_id=call.provider_call_id,
        is_mock=call.is_mock,
        status=call.status,
        started_at=call.started_at,
        ended_at=call.ended_at,
        duration_seconds=call.duration_seconds,
        recording_url=call.recording_url,
        transcript=call.transcript,
        ai_summary=call.ai_summary,
        call_outcome=call.call_outcome,
        error_message=call.error_message,
        metadata_json=call.metadata_json,
        created_at=call.created_at,
        updated_at=call.updated_at,
        has_transcript=bool(call.transcript and call.transcript.strip()),
        has_recording=bool(call.recording_url and call.recording_url.strip()),
    )


def get_dashboard_stats(db: Session) -> DashboardStats:
    total_customers = db.query(func.count(Customer.id)).scalar() or 0
    eligible_customers = (
        db.query(func.count(Customer.id))
        .filter(
            Customer.is_eligible_for_calls.is_(True),
            Customer.call_consent_given.is_(True),
            Customer.dnd_status.is_(False),
        )
        .scalar()
        or 0
    )

    total_calls = db.query(func.count(Call.id)).scalar() or 0
    successful_calls = (
        db.query(func.count(Call.id))
        .filter(Call.status == CallStatus.COMPLETED.value)
        .scalar()
        or 0
    )
    failed_calls = (
        db.query(func.count(Call.id))
        .filter(
            Call.status.in_(
                [
                    CallStatus.FAILED.value,
                    CallStatus.NO_ANSWER.value,
                    CallStatus.BUSY.value,
                ]
            )
        )
        .scalar()
        or 0
    )
    active_calls = (
        db.query(func.count(Call.id))
        .filter(Call.status.in_(list(ACTIVE_CALL_STATUSES)))
        .scalar()
        or 0
    )
    total_duration_seconds = (
        db.query(func.coalesce(func.sum(Call.duration_seconds), 0)).scalar() or 0
    )
    mock_calls_count = (
        db.query(func.count(Call.id)).filter(Call.is_mock.is_(True)).scalar() or 0
    )
    live_calls_count = (
        db.query(func.count(Call.id)).filter(Call.is_mock.is_(False)).scalar() or 0
    )

    status_rows = (
        db.query(Call.status, func.count(Call.id))
        .group_by(Call.status)
        .all()
    )
    status_breakdown = [StatusCount(status=s, count=c) for s, c in status_rows]

    # Build last 7 days activity
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=6)
    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)

    recent_calls_for_chart = (
        db.query(Call.created_at, Call.status)
        .filter(Call.created_at >= start_dt)
        .all()
    )
    day_buckets: dict[str, dict[str, int]] = {}
    for offset in range(7):
        day_str = (start_date + timedelta(days=offset)).isoformat()
        day_buckets[day_str] = {"total": 0, "completed": 0, "failed": 0}

    for created_at, status_val in recent_calls_for_chart:
        day_str = created_at.astimezone(timezone.utc).date().isoformat()
        if day_str in day_buckets:
            day_buckets[day_str]["total"] += 1
            if status_val == CallStatus.COMPLETED.value:
                day_buckets[day_str]["completed"] += 1
            elif status_val in (
                CallStatus.FAILED.value,
                CallStatus.NO_ANSWER.value,
                CallStatus.BUSY.value,
            ):
                day_buckets[day_str]["failed"] += 1

    daily_activity = [
        DailyCallPoint(
            date=day_str,
            total=vals["total"],
            completed=vals["completed"],
            failed=vals["failed"],
        )
        for day_str, vals in sorted(day_buckets.items())
    ]

    return DashboardStats(
        total_customers=total_customers,
        eligible_customers=eligible_customers,
        total_calls=total_calls,
        successful_calls=successful_calls,
        failed_calls=failed_calls,
        active_calls=active_calls,
        total_duration_seconds=int(total_duration_seconds),
        mock_calls_count=mock_calls_count,
        live_calls_count=live_calls_count,
        status_breakdown=status_breakdown,
        daily_activity=daily_activity,
        telephony_mode=settings.TELEPHONY_PROVIDER.lower(),
        allow_live_calls=settings.ALLOW_LIVE_CALLS,
        lyzr_configured=settings.is_lyzr_configured,
        exotel_configured=settings.is_exotel_configured,
    )


def get_recent_calls(db: Session, limit: int = 10) -> list[CallOut]:
    calls = (
        db.query(Call)
        .options(joinedload(Call.customer))
        .order_by(Call.created_at.desc())
        .limit(limit)
        .all()
    )
    return [serialize_call(c) for c in calls]


def get_dashboard_overview(db: Session) -> DashboardOverviewResponse:
    stats = get_dashboard_stats(db)
    recent_calls = get_recent_calls(db, limit=6)
    recent_cust_models = (
        db.query(Customer).order_by(Customer.created_at.desc()).limit(5).all()
    )
    recent_customers = _enrich_customer_stats(db, recent_cust_models)
    return DashboardOverviewResponse(
        stats=stats,
        recent_calls=recent_calls,
        recent_customers=recent_customers,
    )
