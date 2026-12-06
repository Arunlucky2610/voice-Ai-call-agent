import json
import logging
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import joinedload

from app.database.session import SessionLocal
from app.integrations.lyzr.voice_agent import lyzr_voice_service
from app.integrations.telephony.exotel_media import (
    ExotelStreamSession,
    build_exotel_clear_frame,
)
from app.models.call import Call, CallStatus
from app.services.call_service import _get_active_agent_config

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Media Bridge"])


@router.websocket("/ws/telephony/media/{call_id}")
async def telephony_media_stream(websocket: WebSocket, call_id: str) -> None:
    """
    Bidirectional WebSocket endpoint passed as `StreamUrl` to Exotel Connect Voice AI API.
    Implements Exotel AgentStream JSON protocol (`connected`, `start`, `media`, `dtmf`, `stop`, `clear`)
    for 16-bit LE mono PCM audio (8kHz/16kHz/24kHz) and forwards transcript/utterance turns to Lyzr.
    """
    await websocket.accept()
    logger.info("Telephony media WebSocket connected for call_id=%s", call_id)

    db = SessionLocal()
    session = ExotelStreamSession(call_id=call_id)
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
            if event == "connected":
                logger.info("Exotel AgentStream connected for call_id=%s", call_id)
            elif event == "start":
                session.handle_start(data)
                logger.info(
                    "Media stream started for call_id=%s stream_sid=%s sample_rate=%s",
                    call_id,
                    session.stream_sid,
                    session.sample_rate,
                )
            elif event == "media":
                session.handle_media(data)
            elif event == "barge_in" and session.stream_sid:
                await websocket.send_json(build_exotel_clear_frame(session.stream_sid))
            elif event == "utterance" and data.get("text"):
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
                logger.info(
                    "Media stream stopped for call_id=%s inbound_bytes=%d speech_frames=%d",
                    call_id,
                    session.inbound_bytes,
                    session.speech_frames_detected,
                )
                break
    except WebSocketDisconnect:
        logger.info("Telephony media WebSocket disconnected for call_id=%s", call_id)
    except Exception:
        logger.exception("Error in telephony media WebSocket for call_id=%s", call_id)
    finally:
        if call:
            if transcript_lines:
                existing = (call.transcript or "").strip()
                new_part = "\n".join(transcript_lines)
                call.transcript = f"{existing}\n{new_part}".strip() if existing else new_part
            call.metadata_json = {
                **(call.metadata_json or {}),
                "exotel_stream": {
                    "stream_sid": session.stream_sid,
                    "sample_rate": session.sample_rate,
                    "inbound_bytes": session.inbound_bytes,
                    "speech_frames_detected": session.speech_frames_detected,
                },
            }
            db.commit()
        db.close()
