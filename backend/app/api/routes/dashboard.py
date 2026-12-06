from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.database.session import get_db
from app.models.admin_user import AdminUser
from app.schemas.call import CallOut
from app.schemas.dashboard import DashboardOverviewResponse, DashboardStats
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_stats(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> DashboardStats:
    return dashboard_service.get_dashboard_stats(db)


@router.get("/recent-calls", response_model=list[CallOut])
def get_recent_calls(
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> list[CallOut]:
    return dashboard_service.get_recent_calls(db, limit=limit)


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_overview(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> DashboardOverviewResponse:
    return dashboard_service.get_dashboard_overview(db)
