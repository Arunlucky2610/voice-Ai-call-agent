from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.integrations.telephony.schemas import NormalizedTelephonyWebhook
from app.models.call import CallStatus

_STATUS_MAPPING = {
    "queued": CallStatus.INITIATING.value,
    "initiated": CallStatus.INITIATING.value,
    "initiating": CallStatus.INITIATING.value,
    "ringing": CallStatus.RINGING.value,
    "in-progress": CallStatus.IN_PROGRESS.value,
    "in_progress": CallStatus.IN_PROGRESS.value,
    "in progress": CallStatus.IN_PROGRESS.value,
    "answered": CallStatus.IN_PROGRESS.value,
    "completed": CallStatus.COMPLETED.value,
    "failed": CallStatus.FAILED.value,
    "no-answer": CallStatus.NO_ANSWER.value,
    "no_answer": CallStatus.NO_ANSWER.value,
    "no answer": CallStatus.NO_ANSWER.value,
    "busy": CallStatus.BUSY.value,
    "canceled": CallStatus.CANCELLED.value,
    "cancelled": CallStatus.CANCELLED.value,
}


def map_provider_status(raw_status: Optional[str]) -> str:
    if not raw_status:
        return CallStatus.INITIATING.value
    return _STATUS_MAPPING.get(raw_status.strip().lower(), CallStatus.FAILED.value)


def _parse_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value)))
    except (ValueError, TypeError):
        return None


def _parse_datetime(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            dt = datetime.strptime(value.strip(), fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def normalize_telephony_webhook(payload: Dict[str, Any]) -> NormalizedTelephonyWebhook:
    """
    Normalize Exotel StatusCallback or generic telephony webhook payloads
    into our canonical NormalizedTelephonyWebhook schema.
    """
    provider_call_id = str(
        payload.get("CallSid")
        or payload.get("provider_call_id")
        or payload.get("call_sid")
        or ""
    ).strip()

    internal_call_id = (
        payload.get("CustomField")
        or payload.get("internal_call_id")
        or payload.get("call_id")
    )
    if internal_call_id is not None:
        internal_call_id = str(internal_call_id).strip() or None

    raw_status = str(
        payload.get("Status")
        or payload.get("CallStatus")
        or payload.get("status")
        or ""
    )

    duration = _parse_int(
        payload.get("ConversationDuration")
        or payload.get("Duration")
        or payload.get("duration_seconds")
    )

    recording_url = (
        payload.get("RecordingUrl")
        or payload.get("recording_url")
    )
    if recording_url is not None:
        recording_url = str(recording_url).strip() or None

    error_message = payload.get("ErrorMessage") or payload.get("error_message")
    if error_message is not None:
        error_message = str(error_message).strip() or None

    provider_name = str(payload.get("provider_name") or "exotel").lower()

    return NormalizedTelephonyWebhook(
        provider_name=provider_name,
        provider_call_id=provider_call_id,
        internal_call_id=internal_call_id,
        status=map_provider_status(raw_status),
        duration_seconds=duration,
        recording_url=recording_url,
        error_message=error_message,
        started_at=_parse_datetime(payload.get("StartTime") or payload.get("started_at")),
        ended_at=_parse_datetime(payload.get("EndTime") or payload.get("ended_at")),
        raw_payload=payload,
    )


def normalize_asterisk_event(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert an Asterisk ARI Stasis/Channel event JSON into canonical fields
    compatible with `normalize_telephony_webhook`.
    """
    event_type = str(payload.get("type") or "").strip()
    channel = payload.get("channel") or {}
    channel_id = str(channel.get("id") or payload.get("channel_id") or "").strip()
    channel_state = str(channel.get("state") or "").strip()
    args = payload.get("args") or []
    internal_call_id = str(args[0]).strip() if args else None
    if not internal_call_id and channel_id.startswith("vp-"):
        internal_call_id = channel_id[len("vp-"):]

    cause_txt = str(payload.get("cause_txt") or "").lower()
    mapped_status = "initiating"
    if event_type == "StasisStart":
        mapped_status = "in-progress" if channel_state.lower() == "up" else "ringing"
    elif event_type == "ChannelStateChange":
        state_l = channel_state.lower()
        if state_l == "ringing":
            mapped_status = "ringing"
        elif state_l == "up":
            mapped_status = "in-progress"
    elif event_type in ("ChannelDestroyed", "StasisEnd"):
        if "busy" in cause_txt:
            mapped_status = "busy"
        elif "no answer" in cause_txt or "no user responding" in cause_txt:
            mapped_status = "no-answer"
        elif "cancel" in cause_txt:
            mapped_status = "cancelled"
        elif "fail" in cause_txt or "rejected" in cause_txt:
            mapped_status = "failed"
        else:
            mapped_status = "completed"
    elif event_type == "ChannelHangupRequest":
        mapped_status = "cancelled"

    return {
        "provider_name": "asterisk",
        "provider_call_id": channel_id,
        "internal_call_id": internal_call_id,
        "status": mapped_status,
        "timestamp": payload.get("timestamp"),
        "error_message": payload.get("cause_txt") if mapped_status == "failed" else None,
        "asterisk_event_type": event_type,
        "raw_event": payload,
    }
