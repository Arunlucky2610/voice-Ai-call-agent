from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.config import settings
from app.core.languages import list_supported_languages
from app.database.session import get_db
from app.integrations.lyzr.voice_agent import lyzr_voice_service
from app.integrations.telephony.asterisk import AsteriskTelephonyProvider
from app.integrations.telephony.asterisk_ari_listener import ari_event_manager
from app.integrations.telephony.exotel import ExotelTelephonyProvider
from app.integrations.telephony.livekit_sip import LiveKitSIPTelephonyProvider
from app.integrations.telephony.rtp_bridge import rtp_echo_server
from app.models.admin_user import AdminUser
from app.schemas.agent_config import AgentConfigOut, AgentConfigUpdate
from app.services.call_service import _get_active_agent_config

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("/agent", response_model=AgentConfigOut)
def get_active_agent_config(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> AgentConfigOut:
    cfg = _get_active_agent_config(db)
    return AgentConfigOut.model_validate(cfg)


class LocalExtensionTestRequest(BaseModel):
    extension: str
    mode: str = "echo"


@router.post("/asterisk/local-test-call")
async def trigger_local_asterisk_test_call(
    payload: LocalExtensionTestRequest,
    _: AdminUser = Depends(get_current_admin),
) -> dict:
    """
    Safely test FastAPI -> Asterisk ARI origination to internal extensions ('1001' or '1002')
    even while ALLOW_LIVE_CALLS=false. External phone numbers are strictly rejected.
    """
    try:
        result = await AsteriskTelephonyProvider().originate_local_extension(
            payload.extension,
            mode=payload.mode,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if not result["initiated"] and result["status_code"] == 400:
        raise HTTPException(status_code=400, detail=result["detail"])
    return result


@router.get("/asterisk/rtp-stats")
def get_asterisk_rtp_stats(
    _: AdminUser = Depends(get_current_admin),
) -> dict:
    return {
        "ari_ws_connected": ari_event_manager.connected,
        "active_bridges": len(ari_event_manager.active_bridges),
        "rtp": rtp_echo_server.stats(),
    }


@router.put("/agent", response_model=AgentConfigOut)
def update_active_agent_config(
    payload: AgentConfigUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> AgentConfigOut:
    cfg = _get_active_agent_config(db)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(cfg, key, value)
    db.commit()
    db.refresh(cfg)
    return AgentConfigOut.model_validate(cfg)


class LocalExtensionTestRequest(BaseModel):
    extension: str
    mode: str = "echo"


@router.post("/asterisk/local-test-call")
async def trigger_local_asterisk_test_call(
    payload: LocalExtensionTestRequest,
    _: AdminUser = Depends(get_current_admin),
) -> dict:
    """
    Safely test FastAPI -> Asterisk ARI origination to internal extensions ('1001' or '1002')
    even while ALLOW_LIVE_CALLS=false. External phone numbers are strictly rejected.
    """
    try:
        result = await AsteriskTelephonyProvider().originate_local_extension(
            payload.extension,
            mode=payload.mode,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if not result["initiated"] and result["status_code"] == 400:
        raise HTTPException(status_code=400, detail=result["detail"])
    return result


@router.get("/asterisk/rtp-stats")
def get_asterisk_rtp_stats(
    _: AdminUser = Depends(get_current_admin),
) -> dict:
    return {
        "ari_ws_connected": ari_event_manager.connected,
        "active_bridges": len(ari_event_manager.active_bridges),
        "rtp": rtp_echo_server.stats(),
    }


@router.get("/integrations")
async def get_integrations_status(
    verify_lyzr: bool = False,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> dict:
    cfg = _get_active_agent_config(db)
    lyzr_agent_id = (cfg.lyzr_agent_id or settings.LYZR_AGENT_ID or "").strip()

    lyzr_status = None
    exotel_conn = None
    livekit_conn = None
    asterisk_conn = None

    if verify_lyzr:
        if settings.is_lyzr_configured or (settings.LYZR_API_KEY and lyzr_agent_id):
            lyzr_status = (await lyzr_voice_service.verify_agent(lyzr_agent_id)).model_dump()
        if settings.is_exotel_configured:
            exotel_conn = await ExotelTelephonyProvider().check_account_connectivity()
        if settings.LIVEKIT_URL and settings.LIVEKIT_API_KEY and settings.LIVEKIT_API_SECRET:
            livekit_conn = await LiveKitSIPTelephonyProvider().check_connectivity()
        if settings.is_asterisk_configured:
            asterisk_conn = await AsteriskTelephonyProvider().check_connectivity()

    # Build 12-item Readiness Checklist with strict honest statuses
    lyzr_api_state = (
        "Connected"
        if (lyzr_status and lyzr_status.get("reachable"))
        else ("Failed" if lyzr_status else ("Configured" if settings.LYZR_API_KEY else "Missing Credentials"))
    )
    lyzr_agent_state = (
        "Connected"
        if (lyzr_status and lyzr_status.get("reachable"))
        else ("Failed" if lyzr_status else ("Configured" if lyzr_agent_id else "Missing Credentials"))
    )
    exotel_creds_state = "Configured" if settings.is_exotel_configured else "Missing Credentials"
    exotel_conn_state = (
        exotel_conn["status"]
        if exotel_conn
        else ("Configured" if settings.is_exotel_configured else "Missing Credentials")
    )
    exotel_caller_state = "Configured" if settings.EXOTEL_CALLER_ID else "Missing Credentials"
    exotel_feature_state = "Configured" if settings.is_exotel_configured else "Pending Manual Setup"
    asterisk_creds_state = "Configured" if settings.is_asterisk_configured else "Missing Credentials"
    asterisk_conn_state = (
        asterisk_conn["status"]
        if asterisk_conn
        else ("Configured" if settings.is_asterisk_configured else "Missing Credentials")
    )

    livekit_state = (
        livekit_conn["status"]
        if livekit_conn
        else (
            "Configured"
            if (settings.LIVEKIT_URL and settings.LIVEKIT_API_KEY and settings.LIVEKIT_API_SECRET)
            else "Missing Credentials"
        )
    )
    sip_trunk_state = (
        "Connected"
        if (livekit_conn and livekit_conn.get("sip_trunk_verified"))
        else ("Configured" if settings.LIVEKIT_SIP_TRUNK_ID else "Pending Manual Setup")
    )
    public_url_state = "Configured" if settings.is_public_https_configured else "Not Configured"
    languages = list_supported_languages()
    stt_tts_state = (
        "Tested"
        if any(l.get("verified_real_audio") for l in languages)
        else "Pending Manual Setup"
    )
    webhook_state = (
        "Configured"
        if (settings.EXOTEL_WEBHOOK_SECRET or settings.LYZR_WEBHOOK_SECRET)
        else "Not Configured"
    )

    blocking_reasons: list[str] = []
    if not settings.ALLOW_LIVE_CALLS:
        blocking_reasons.append("ALLOW_LIVE_CALLS is false (safe development mode).")
    if settings.TELEPHONY_PROVIDER.lower() == "mock":
        blocking_reasons.append("TELEPHONY_PROVIDER is set to 'mock'.")
    if not settings.LYZR_API_KEY or not lyzr_agent_id:
        blocking_reasons.append("Lyzr credentials (LYZR_API_KEY / LYZR_AGENT_ID) are missing.")
    if not settings.is_exotel_configured:
        blocking_reasons.append("Exotel credentials (SID, API Key/Token, Caller ID) are missing.")
    if not settings.is_livekit_sip_configured:
        blocking_reasons.append("LiveKit SIP credentials (LIVEKIT_URL, API Key/Secret, SIP Trunk ID) are missing.")
    if not settings.is_public_https_configured:
        blocking_reasons.append("PUBLIC_BASE_URL is not a public HTTPS URL reachable by Exotel webhooks.")

    overall_state = (
        "Connected"
        if (
            not blocking_reasons
            and lyzr_api_state == "Connected"
            and (exotel_conn_state == "Connected" or livekit_state == "Connected")
        )
        else ("Pending Manual Setup" if blocking_reasons else "Configured")
    )

    readiness_items = [
        {"key": "lyzr_api", "label": "Lyzr API Status", "status": lyzr_api_state},
        {"key": "lyzr_agent", "label": "Lyzr Voice Agent Status", "status": lyzr_agent_state},
        {"key": "exotel_creds", "label": "Exotel Credentials", "status": exotel_creds_state},
        {"key": "exotel_conn", "label": "Exotel Account Connectivity", "status": exotel_conn_state},
        {"key": "exotel_caller", "label": "Exotel Caller ID (ExoPhone)", "status": exotel_caller_state},
        {"key": "exotel_feature", "label": "Exotel vSIP / Connect Voice AI", "status": exotel_feature_state},
        {"key": "asterisk_creds", "label": "Asterisk ARI Credentials", "status": asterisk_creds_state},
        {"key": "asterisk_conn", "label": "Asterisk ARI Connectivity", "status": asterisk_conn_state},
        {"key": "livekit_conn", "label": "LiveKit Connection", "status": livekit_state},
        {"key": "sip_trunk", "label": "SIP Outbound Trunk", "status": sip_trunk_state},
        {"key": "public_url", "label": "Public HTTPS / WSS URL", "status": public_url_state},
        {"key": "stt_tts", "label": "Multilingual STT / TTS Audio", "status": stt_tts_state},
        {"key": "webhooks", "label": "Webhook HMAC Secrets", "status": webhook_state},
        {"key": "overall", "label": "Overall Real Calling Readiness", "status": overall_state},
    ]

    return {
        "telephony": {
            "active_provider": settings.TELEPHONY_PROVIDER.lower(),
            "allow_live_calls": settings.ALLOW_LIVE_CALLS,
            "exotel_configured": settings.is_exotel_configured,
            "exotel_subdomain": settings.EXOTEL_SUBDOMAIN,
            "exotel_caller_id_masked": (
                f"***{settings.EXOTEL_CALLER_ID[-4:]}"
                if len(settings.EXOTEL_CALLER_ID) >= 4
                else None
            ),
            "livekit_sip_configured": settings.is_livekit_sip_configured,
            "asterisk_configured": settings.is_asterisk_configured,
            "india_compliance": {
                "require_call_consent": settings.REQUIRE_CALL_CONSENT,
                "block_dnd_numbers": settings.BLOCK_DND_NUMBERS,
                "rate_limit_per_minute": settings.CALL_RATE_LIMIT_PER_MINUTE,
                "cooldown_seconds": settings.ACTIVE_CALL_COOLDOWN_SECONDS,
            },
        },
        "lyzr": {
            "configured": settings.is_lyzr_configured,
            "agent_id": lyzr_agent_id or None,
            "voice_base_url": settings.LYZR_VOICE_BASE_URL,
            "inference_base_url": settings.LYZR_BASE_URL,
            "verification": lyzr_status,
            "missing_requirements": [
                item
                for item, present in [
                    ("LYZR_API_KEY", bool(settings.LYZR_API_KEY)),
                    ("LYZR_AGENT_ID", bool(lyzr_agent_id)),
                ]
                if not present
            ],
        },
        "audio_pipeline": {
            "recommended_architecture": "Exotel vSIP (Digest Auth) <-> LiveKit SIP <-> Lyzr LiveKit Voice Agent (Mumbai Region)",
            "fallback_architecture": "Exotel Connect Voice AI WebSocket (16-bit LE PCM 8kHz/16kHz) -> /ws/telephony/media/{call_id}",
            "default_language_mode": settings.DEFAULT_LANGUAGE_MODE,
            "stt_provider": settings.MULTILINGUAL_STT_PROVIDER,
            "tts_provider": settings.MULTILINGUAL_TTS_PROVIDER,
            "supported_languages": languages,
            "livekit_sip_ready": settings.is_livekit_sip_configured,
            "exotel_ws_ready": settings.is_exotel_configured,
        },
        "readiness": {
            "overall_status": overall_state,
            "real_calling_ready": len(blocking_reasons) == 0,
            "blocking_reasons": blocking_reasons,
            "items": readiness_items,
        },
    }
