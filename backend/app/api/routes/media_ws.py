import json
import logging
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import joinedload

from app.database.session import SessionLocal
from app.integrations.lyzr.voice_agent import lyzr_voice_service
from app.models.call import Call, CallStatus
from app.services.call_service import _get_active_agent_config

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Media Bridge"])


@router.websocket("/ws/telephony/media/{call_id}")
async def telephony_media_stream(websocket: WebSocket, call_id: str) -> None:
    """
    Bidirectional WebSocket endpoint passed as `StreamUrl` to Exotel Connect Voice AI API.
    Handles Exotel media events (`connected`, `start`, `media`, `dtmf`, `stop`) and
    supports text/transcript turn forwarding to Lyzr Voice Agent without storing audio secrets.
    """
    await websocket.accept()
    logger.info("Telephony media WebSocket connected for call_id=%s", call_id)

    db = SessionLocal()
    transcript_lines: list[str] = []
    call = None
    try:
        call_uuid = uuid.UUID(call_id)
        call = (
            db.query(Call)
            .options(joinedload(Call.customer))
            .filter(Call.id == call_uuid)
            .first()
        )
        if call and call.status in (CallStatus.INITIATING.value, CallStatus.RINGING.value):
            call.status = CallStatus.IN_PROGRESS.value
            db.commit()

        cfg = _get_active_agent_config(db, call.agent_config_id if call else None)
        customer_name = call.customer.first_name if call and call.customer else "Customer"

        while True:
            raw_msg = await websocket.receive_text()
            try:
                data = json.loads(raw_msg)
            except json.JSONDecodeError:
                continue

            event = data.get("event")
            if event == "start":
                logger.info("Media stream started for call_id=%s", call_id)
            elif event == "utterance" and data.get("text"):
                # Optional bridged STT text event -> Lyzr inference response
                user_text = str(data["text"]).strip()
                transcript_lines.append(f"{customer_name}: {user_text}")
                reply = await lyzr_voice_service.run_conversation_turn(
                    call_id=call_id,
                    customer_name=customer_name,
                    customer_utterance=user_text,
                    business_name=cfg.business_name,
                    call_purpose=cfg.call_purpose,
                    base_prompt=cfg.system_prompt,
                    agent_id_override=cfg.lyzr_agent_id,
                )
                if reply.success and reply.response_text:
                    transcript_lines.append(f"AI Assistant: {reply.response_text}")
                    await websocket.send_json(
                        {"event": "assistant_reply", "text": reply.response_text}
                    )
            elif event == "stop":
                logger.info("Media stream stopped for call_id=%s", call_id)
                break
    except WebSocketDisconnect:
        logger.info("Telephony media WebSocket disconnected for call_id=%s", call_id)
    except Exception:
        logger.exception("Error in telephony media WebSocket for call_id=%s", call_id)
    finally:
        if call and transcript_lines:
            existing = (call.transcript or "").strip()
            new_part = "\n".join(transcript_lines)
            call.transcript = f"{existing}\n{new_part}".strip() if existing else new_part
            db.commit()
        db.close()
