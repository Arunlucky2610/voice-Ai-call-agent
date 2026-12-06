from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.config import settings
from app.database.session import get_db
from app.integrations.lyzr.voice_agent import lyzr_voice_service
from app.models.admin_user import AdminUser
from app.models.agent_config import AgentConfiguration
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


@router.get("/integrations")
async def get_integrations_status(
    verify_lyzr: bool = False,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> dict:
    cfg = _get_active_agent_config(db)
    lyzr_agent_id = cfg.lyzr_agent_id or settings.LYZR_AGENT_ID
    lyzr_status = None
    if verify_lyzr and settings.is_lyzr_configured:
        lyzr_status = (await lyzr_voice_service.verify_agent(lyzr_agent_id)).model_dump()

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
    }
