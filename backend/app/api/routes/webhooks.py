from typing import Any, Dict
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import verify_hmac_sha256_signature
from app.database.session import get_db
from app.integrations.telephony.webhooks import normalize_asterisk_event
from app.services import call_service

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


async def _parse_request_payload(request: Request) -> tuple[bytes, Dict[str, Any]]:
    raw_body = await request.body()
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        data = await request.json()
        return raw_body, data if isinstance(data, dict) else {"data": data}
    if "application/x-www-form-urlencoded" in content_type:
        parsed = parse_qs(raw_body.decode("utf-8"), keep_blank_values=True)
        return raw_body, {k: v[0] if len(v) == 1 else v for k, v in parsed.items()}
    # Fallback attempt JSON then query params
    try:
        import json
        data = json.loads(raw_body.decode("utf-8"))
        return raw_body, data if isinstance(data, dict) else {"data": data}
    except Exception:
        return raw_body, dict(request.query_params)


@router.post("/telephony")
async def telephony_webhook(
    request: Request,
    db: Session = Depends(get_db),
    x_webhook_signature: str | None = Header(default=None),
    x_exotel_signature: str | None = Header(default=None),
) -> Dict[str, Any]:
    raw_body, payload = await _parse_request_payload(request)

    secret = settings.EXOTEL_WEBHOOK_SECRET
    signature = x_exotel_signature or x_webhook_signature
    if secret:
        if not verify_hmac_sha256_signature(raw_body, signature, secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid telephony webhook signature.",
            )
        signature_valid = True
    elif settings.APP_ENV.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="EXOTEL_WEBHOOK_SECRET must be configured in production.",
        )
    else:
        signature_valid = False

    return await call_service.process_telephony_webhook(
        db=db,
        payload=payload,
        signature_valid=signature_valid,
    )


@router.post("/lyzr")
async def lyzr_webhook(
    request: Request,
    db: Session = Depends(get_db),
    x_webhook_signature: str | None = Header(default=None),
) -> Dict[str, Any]:
    raw_body, payload = await _parse_request_payload(request)

    secret = settings.LYZR_WEBHOOK_SECRET
    if secret:
        if not verify_hmac_sha256_signature(raw_body, x_webhook_signature, secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Lyzr webhook signature.",
            )
        signature_valid = True
    elif settings.APP_ENV.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="LYZR_WEBHOOK_SECRET must be configured in production.",
        )
    else:
        signature_valid = False

    return await call_service.process_lyzr_webhook(
        db=db,
        payload=payload,
        signature_valid=signature_valid,
    )


@router.post("/asterisk")
async def asterisk_ari_webhook(
    request: Request,
    db: Session = Depends(get_db),
    x_webhook_signature: str | None = Header(default=None),
) -> Dict[str, Any]:
    raw_body, payload = await _parse_request_payload(request)

    secret = settings.ASTERISK_WEBHOOK_SECRET
    if secret:
        if not verify_hmac_sha256_signature(raw_body, x_webhook_signature, secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Asterisk webhook signature.",
            )
        signature_valid = True
    elif settings.APP_ENV.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ASTERISK_WEBHOOK_SECRET must be configured in production.",
        )
    else:
        signature_valid = False

    canonical_payload = normalize_asterisk_event(payload)
    return await call_service.process_telephony_webhook(
        db=db,
        payload=canonical_payload,
        signature_valid=signature_valid,
    )
