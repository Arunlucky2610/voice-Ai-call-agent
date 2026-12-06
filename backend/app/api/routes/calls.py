from datetime import date
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.database.session import get_db
from app.models.admin_user import AdminUser
from app.schemas.call import (
    CallInitiateRequest,
    CallListResponse,
    CallOut,
    MockProgressRequest,
)
from app.services import call_service

router = APIRouter(prefix="/calls", tags=["Calls"])


@router.post("/{customer_id}/initiate", response_model=CallOut, status_code=status.HTTP_201_CREATED)
async def initiate_call(
    customer_id: uuid.UUID,
    payload: Optional[CallInitiateRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
) -> CallOut:
    req = payload or CallInitiateRequest()
    return await call_service.initiate_customer_call(
        db=db,
        customer_id=customer_id,
        payload=req,
        admin_id=current_admin.id,
    )


@router.get("", response_model=CallListResponse)
def list_calls(
    search: Optional[str] = Query(default=None, max_length=120),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    customer_id: Optional[uuid.UUID] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> CallListResponse:
    return call_service.list_calls(
        db=db,
        search=search,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
        customer_id=customer_id,
        page=page,
        page_size=page_size,
    )


@router.get("/{call_id}", response_model=CallOut)
def get_call(
    call_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> CallOut:
    return call_service.get_call_detail(db, call_id)


@router.post("/{call_id}/cancel", response_model=CallOut)
async def cancel_call(
    call_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> CallOut:
    return await call_service.cancel_call(db, call_id)


@router.post("/{call_id}/mock-progress", response_model=CallOut)
def progress_mock_call(
    call_id: uuid.UUID,
    payload: Optional[MockProgressRequest] = None,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> CallOut:
    req = payload or MockProgressRequest()
    return call_service.progress_mock_call(
        db=db,
        call_id=call_id,
        scenario=req.scenario,
        auto_complete=req.auto_complete,
    )
