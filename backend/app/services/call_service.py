from datetime import date, datetime, timedelta, timezone
import logging
import math
from typing import Any, Dict, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.rate_limit import call_rate_limiter
from app.integrations.lyzr.voice_agent import lyzr_voice_service
from app.integrations.telephony.mock import MockTelephonyProvider
from app.integrations.telephony.provider import get_telephony_provider
from app.integrations.telephony.schemas import OutboundCallRequest
from app.integrations.telephony.webhooks import map_provider_status, normalize_telephony_webhook
from app.models.agent_config import AgentConfiguration, DEFAULT_SYSTEM_PROMPT
from app.models.call import ACTIVE_CALL_STATUSES, Call, CallStatus, TERMINAL_CALL_STATUSES, WebhookEvent
from app.models.customer import Customer
from app.schemas.call import CallInitiateRequest, CallListResponse, CallOut
from app.services.customer_service import get_customer_or_404
from app.services.dashboard_service import serialize_call

logger = logging.getLogger(__name__)


def _check_customer_eligibility(db: Session, customer: Customer) -> None:
    if not customer.is_eligible_for_calls:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{customer.first_name} is marked as ineligible for outbound calls.",
        )
    if settings.REQUIRE_CALL_CONSENT and not customer.call_consent_given:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"{customer.first_name} has not granted outbound calling consent. "
                "Update consent before placing a call."
            ),
        )
    if settings.BLOCK_DND_NUMBERS and customer.dnd_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"{customer.first_name}'s number is marked as DND (Do Not Disturb). "
                "TRAI compliance blocks automated outbound calls to DND numbers."
            ),
        )

    # Duplicate active call prevention
    active_call = (
        db.query(Call)
        .filter(
            Call.customer_id == customer.id,
            Call.status.in_(list(ACTIVE_CALL_STATUSES)),
        )
        .first()
    )
    if active_call:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"An active call ({active_call.status}) is already in progress for "
                f"{customer.first_name}. Please wait for it to finish or cancel it."
            ),
        )

    # Cooldown window check to prevent accidental double-clicks
    if settings.ACTIVE_CALL_COOLDOWN_SECONDS > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.ACTIVE_CALL_COOLDOWN_SECONDS)
        recent_call = (
            db.query(Call)
            .filter(
                Call.customer_id == customer.id,
                Call.created_at >= cutoff,
                Call.status != CallStatus.CANCELLED.value,
            )
            .order_by(Call.created_at.desc())
            .first()
        )
        if recent_call:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"A call to {customer.first_name} was initiated recently. "
                    f"Please wait {settings.ACTIVE_CALL_COOLDOWN_SECONDS}s before calling again."
                ),
            )


def _get_active_agent_config(db: Session, config_id: Optional[uuid.UUID] = None) -> AgentConfiguration:
    if config_id:
        cfg = db.query(AgentConfiguration).filter(AgentConfiguration.id == config_id).first()
        if not cfg:
            raise HTTPException(status_code=404, detail="Agent configuration not found.")
        return cfg

    cfg = (
        db.query(AgentConfiguration)
        .filter(AgentConfiguration.is_active.is_(True))
        .order_by(AgentConfiguration.updated_at.desc())
        .first()
    )
    if not cfg:
        cfg = AgentConfiguration(
            name="Bilingual Telugu & English Voice Assistant",
            business_name="Your Business",
            call_purpose="Polite customer check-in and assistance in Telugu and English",
            system_prompt=DEFAULT_SYSTEM_PROMPT,
            default_language="te-IN / en-IN",
            lyzr_agent_id=settings.LYZR_AGENT_ID or None,
            is_active=True,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


async def initiate_customer_call(
    db: Session,
    customer_id: uuid.UUID,
    payload: CallInitiateRequest,
    admin_id: uuid.UUID,
) -> CallOut:
    # 1. Rate limit check
    allowed, retry_after = call_rate_limiter.check_and_consume(
        f"admin:{admin_id}",
        max_requests=settings.CALL_RATE_LIMIT_PER_MINUTE,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Call initiation rate limit exceeded. Try again in {retry_after}s.",
        )

    # 2. Verify customer exists & retrieve saved phone number from DB (never from frontend)
    customer = get_customer_or_404(db, customer_id)
    verified_number = customer.mobile_number

    # 3. Verify calling eligibility & prevent duplicate calls
    _check_customer_eligibility(db, customer)

    # 4. Resolve provider safely (mock vs exotel)
    provider = get_telephony_provider(payload.mode)

    # 5. Resolve active AI agent config
    agent_cfg = _get_active_agent_config(db, payload.agent_config_id)
    system_prompt = lyzr_voice_service.build_call_instructions(
        customer_name=customer.first_name,
        business_name=agent_cfg.business_name,
        call_purpose=agent_cfg.call_purpose,
        base_prompt=agent_cfg.system_prompt,
        language_hint=agent_cfg.default_language,
        customer_preferred_language=customer.preferred_language,
    )

    # 6. Create Call record in Pending state
    now = datetime.now(timezone.utc)
    call = Call(
        customer_id=customer.id,
        agent_config_id=agent_cfg.id,
        initiated_by_admin_id=admin_id,
        provider_name=provider.provider_name,
        is_mock=provider.is_mock,
        status=CallStatus.PENDING.value,
        started_at=now,
        metadata_json={
            "business_name": agent_cfg.business_name,
            "call_purpose": agent_cfg.call_purpose,
            "mock_scenario": payload.mock_scenario if provider.is_mock else None,
            "lyzr_agent_id": agent_cfg.lyzr_agent_id or settings.LYZR_AGENT_ID or None,
        },
    )
    db.add(call)
    db.commit()
    db.refresh(call)

    # 7. Invoke Telephony Provider
    base_http = settings.PUBLIC_BASE_URL.rstrip("/")
    ws_base = base_http.replace("https://", "wss://").replace("http://", "ws://")
    outbound_req = OutboundCallRequest(
        call_id=str(call.id),
        customer_id=str(customer.id),
        customer_name=customer.first_name,
        destination_number=verified_number,
        business_name=agent_cfg.business_name,
        call_purpose=agent_cfg.call_purpose,
        system_prompt=system_prompt,
        status_callback_url=f"{base_http}{settings.API_PREFIX}/webhooks/telephony",
        media_stream_url=f"{ws_base}/ws/telephony/media/{call.id}?sample-rate={settings.EXOTEL_DEFAULT_SAMPLE_RATE}",
        record_call=settings.EXOTEL_RECORD_CALLS,
        lyzr_agent_id=agent_cfg.lyzr_agent_id or settings.LYZR_AGENT_ID or None,
    )

    result = await provider.initiate_outbound_call(outbound_req)

    call.provider_call_id = result.provider_call_id or None
    call.status = result.status
    call.error_message = result.error_message
    call.metadata_json = {
        **(call.metadata_json or {}),
        "provider_init_response": result.raw_response,
    }
    if result.status in TERMINAL_CALL_STATUSES:
        call.ended_at = datetime.now(timezone.utc)

    db.commit()
    call = (
        db.query(Call)
        .options(joinedload(Call.customer))
        .filter(Call.id == call.id)
        .first()
    )
    return serialize_call(call)


def progress_mock_call(
    db: Session,
    call_id: uuid.UUID,
    scenario: str = "completed_bilingual",
    auto_complete: bool = True,
) -> CallOut:
    """
    Advance a mock call through its simulated lifecycle (Initiating -> Ringing -> In Progress -> Terminal).
    Strictly restricted to calls with is_mock=True.
    """
    call = (
        db.query(Call)
        .options(joinedload(Call.customer))
        .filter(Call.id == call_id)
        .first()
    )
    if not call:
        raise HTTPException(status_code=404, detail="Call record not found.")
    if not call.is_mock:
        raise HTTPException(
            status_code=400,
            detail="Cannot mock-progress a real telephony call.",
        )
    if call.status in TERMINAL_CALL_STATUSES:
        return serialize_call(call)

    if not auto_complete:
        next_map = {
            CallStatus.PENDING.value: CallStatus.INITIATING.value,
            CallStatus.INITIATING.value: CallStatus.RINGING.value,
            CallStatus.RINGING.value: CallStatus.IN_PROGRESS.value,
        }
        if call.status in next_map:
            call.status = next_map[call.status]
            db.commit()
            db.refresh(call)
            return serialize_call(call)

    meta = call.metadata_json or {}
    effective_scenario = scenario or meta.get("mock_scenario") or "completed_bilingual"
    business_name = meta.get("business_name") or "Your Business"
    call_purpose = meta.get("call_purpose") or "customer assistance"
    customer_name = call.customer.first_name if call.customer else "Customer"

    final_status, duration, transcript, ai_summary, outcome, extra_meta = (
        MockTelephonyProvider.build_mock_outcome(
            customer_name=customer_name,
            business_name=business_name,
            call_purpose=call_purpose,
            scenario=effective_scenario,
        )
    )

    now = datetime.now(timezone.utc)
    if not call.started_at:
        call.started_at = now - timedelta(seconds=duration)
    call.status = final_status
    call.ended_at = now
    call.duration_seconds = duration
    call.transcript = transcript or None
    call.ai_summary = ai_summary
    call.call_outcome = outcome
    call.metadata_json = {**meta, **extra_meta}

    db.commit()
    db.refresh(call)
    return serialize_call(call)


async def cancel_call(db: Session, call_id: uuid.UUID) -> CallOut:
    call = (
        db.query(Call)
        .options(joinedload(Call.customer))
        .filter(Call.id == call_id)
        .first()
    )
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")
    if call.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Call is already in terminal state '{call.status}'.",
        )

    provider = get_telephony_provider("mock" if call.is_mock else call.provider_name)
    if not provider.supports_cancel:
        raise HTTPException(
            status_code=400,
            detail=f"Provider '{provider.provider_name}' does not support REST call cancellation.",
        )

    res = await provider.cancel_call(call.provider_call_id or str(call.id))
    if not res.cancelled:
        raise HTTPException(status_code=400, detail=res.message)

    call.status = CallStatus.CANCELLED.value
    call.ended_at = datetime.now(timezone.utc)
    call.call_outcome = "Cancelled by Admin"
    db.commit()
    db.refresh(call)
    return serialize_call(call)


def cleanup_timed_out_calls(db: Session) -> int:
    """Mark stale non-mock active calls exceeding CALL_TIMEOUT_SECONDS as Failed."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.CALL_TIMEOUT_SECONDS)
    stale = (
        db.query(Call)
        .filter(
            Call.is_mock.is_(False),
            Call.status.in_(list(ACTIVE_CALL_STATUSES)),
            Call.created_at < cutoff,
        )
        .all()
    )
    if not stale:
        return 0
    now = datetime.now(timezone.utc)
    for call in stale:
        call.status = CallStatus.FAILED.value
        call.ended_at = now
        call.error_message = call.error_message or "Call timed out awaiting provider completion."
    db.commit()
    return len(stale)


def list_calls(
    db: Session,
    search: Optional[str] = None,
    status_filter: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    customer_id: Optional[uuid.UUID] = None,
    page: int = 1,
    page_size: int = 20,
) -> CallListResponse:
    cleanup_timed_out_calls(db)
    query = db.query(Call).join(Customer, Call.customer_id == Customer.id).options(joinedload(Call.customer))

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Customer.first_name.ilike(term),
                Customer.mobile_number.ilike(term),
                Call.provider_call_id.ilike(term),
                Call.ai_summary.ilike(term),
            )
        )
    if status_filter and status_filter.strip() and status_filter != "All":
        query = query.filter(Call.status == status_filter.strip())
    if customer_id:
        query = query.filter(Call.customer_id == customer_id)
    if date_from:
        start_dt = datetime.combine(date_from, datetime.min.time(), tzinfo=timezone.utc)
        query = query.filter(Call.created_at >= start_dt)
    if date_to:
        end_dt = datetime.combine(date_to, datetime.max.time(), tzinfo=timezone.utc)
        query = query.filter(Call.created_at <= end_dt)

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size

    calls = (
        query.order_by(Call.created_at.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    return CallListResponse(
        items=[serialize_call(c) for c in calls],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_call_detail(db: Session, call_id: uuid.UUID) -> CallOut:
    call = (
        db.query(Call)
        .options(joinedload(Call.customer))
        .filter(Call.id == call_id)
        .first()
    )
    if not call:
        raise HTTPException(status_code=404, detail="Call record not found.")
    return serialize_call(call)


async def process_telephony_webhook(
    db: Session,
    payload: Dict[str, Any],
    signature_valid: bool,
) -> Dict[str, Any]:
    normalized = normalize_telephony_webhook(payload)

    call: Optional[Call] = None
    if normalized.provider_call_id:
        call = (
            db.query(Call)
            .options(joinedload(Call.customer))
            .filter(Call.provider_call_id == normalized.provider_call_id)
            .first()
        )
    if not call and normalized.internal_call_id:
        try:
            call_uuid = uuid.UUID(normalized.internal_call_id)
            call = (
                db.query(Call)
                .options(joinedload(Call.customer))
                .filter(Call.id == call_uuid)
                .first()
            )
        except ValueError:
            call = None

    event = WebhookEvent(
        call_id=call.id if call else None,
        source=normalized.provider_name,
        event_type=normalized.status,
        external_event_id=normalized.provider_call_id or None,
        signature_valid=signature_valid,
        payload=payload,
        processed=False,
    )
    db.add(event)
    db.flush()

    if not call:
        event.error_message = "Matching call record not found."
        event.processed = True
        event.processed_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "ignored", "reason": "matching_call_not_found"}

    # Idempotency: ignore duplicate already-processed events for same call, source, and status
    if normalized.provider_call_id:
        duplicate_event = (
            db.query(WebhookEvent.id)
            .filter(
                WebhookEvent.id != event.id,
                WebhookEvent.call_id == call.id,
                WebhookEvent.source == normalized.provider_name,
                WebhookEvent.event_type == normalized.status,
                WebhookEvent.external_event_id == normalized.provider_call_id,
                WebhookEvent.processed.is_(True),
            )
            .first()
        )
        if duplicate_event:
            event.error_message = "Duplicate webhook event ignored."
            event.processed = True
            event.processed_at = datetime.now(timezone.utc)
            db.commit()
            return {"status": "duplicate_ignored", "call_id": str(call.id), "call_status": call.status}

    # Prevent out-of-order non-terminal webhook from regressing a terminal call
    if call.status in TERMINAL_CALL_STATUSES and normalized.status not in TERMINAL_CALL_STATUSES:
        event.error_message = f"Ignored out-of-order status '{normalized.status}' for terminal call '{call.status}'."
        event.processed = True
        event.processed_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "ignored_out_of_order", "call_id": str(call.id), "call_status": call.status}

    call.status = normalized.status
    if normalized.started_at:
        call.started_at = normalized.started_at
    if normalized.ended_at:
        call.ended_at = normalized.ended_at
    elif normalized.status in TERMINAL_CALL_STATUSES and not call.ended_at:
        call.ended_at = datetime.now(timezone.utc)

    if normalized.duration_seconds is not None:
        call.duration_seconds = normalized.duration_seconds
    elif call.started_at and call.ended_at and call.duration_seconds is None:
        call.duration_seconds = max(0, int((call.ended_at - call.started_at).total_seconds()))

    if normalized.recording_url:
        call.recording_url = normalized.recording_url
    if normalized.error_message:
        call.error_message = normalized.error_message

    # If transcript was already captured via WS or webhook and summary is missing, ask Lyzr to summarize
    if payload.get("transcript") and not call.transcript:
        call.transcript = str(payload["transcript"])

    if call.transcript and not call.ai_summary and settings.is_lyzr_configured:
        customer_name = call.customer.first_name if call.customer else "Customer"
        summary_res = await lyzr_voice_service.summarize_transcript(
            call_id=str(call.id),
            customer_name=customer_name,
            transcript=call.transcript,
        )
        if summary_res.generated_by_lyzr and summary_res.summary:
            call.ai_summary = summary_res.summary
            call.call_outcome = summary_res.outcome

    event.processed = True
    event.processed_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "processed", "call_id": str(call.id), "call_status": call.status}


async def process_lyzr_webhook(
    db: Session,
    payload: Dict[str, Any],
    signature_valid: bool,
) -> Dict[str, Any]:
    call_id_raw = payload.get("call_id") or payload.get("session_id") or ""
    if isinstance(call_id_raw, str) and call_id_raw.startswith("call_"):
        call_id_raw = call_id_raw[len("call_"):]

    call: Optional[Call] = None
    if call_id_raw:
        try:
            call = (
                db.query(Call)
                .options(joinedload(Call.customer))
                .filter(Call.id == uuid.UUID(str(call_id_raw)))
                .first()
            )
        except ValueError:
            call = None

    event = WebhookEvent(
        call_id=call.id if call else None,
        source="lyzr",
        event_type=str(payload.get("event_type") or payload.get("event") or "post_call"),
        external_event_id=str(payload.get("session_id") or "") or None,
        signature_valid=signature_valid,
        payload=payload,
        processed=False,
    )
    db.add(event)
    db.flush()

    if not call:
        event.error_message = "Matching call record not found for Lyzr webhook."
        event.processed = True
        event.processed_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "ignored", "reason": "matching_call_not_found"}

    if payload.get("transcript"):
        call.transcript = str(payload["transcript"])
    if payload.get("summary") or payload.get("ai_summary"):
        call.ai_summary = str(payload.get("summary") or payload.get("ai_summary"))
    if payload.get("call_outcome") or payload.get("outcome"):
        call.call_outcome = str(payload.get("call_outcome") or payload.get("outcome"))
    if payload.get("status"):
        call.status = map_provider_status(str(payload["status"]))

    if call.transcript and not call.ai_summary and settings.is_lyzr_configured:
        customer_name = call.customer.first_name if call.customer else "Customer"
        summary_res = await lyzr_voice_service.summarize_transcript(
            call_id=str(call.id),
            customer_name=customer_name,
            transcript=call.transcript,
        )
        if summary_res.generated_by_lyzr and summary_res.summary:
            call.ai_summary = summary_res.summary
            call.call_outcome = summary_res.outcome or call.call_outcome

    event.processed = True
    event.processed_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "processed", "call_id": str(call.id)}
