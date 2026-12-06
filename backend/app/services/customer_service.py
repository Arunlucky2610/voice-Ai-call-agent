from datetime import datetime, timezone
import math
from typing import Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.customer import CallConsentRecord, Customer
from app.schemas.customer import (
    ConsentUpdateRequest,
    CustomerCreate,
    CustomerListResponse,
    CustomerOut,
    CustomerUpdate,
)


def _enrich_customer_stats(db: Session, customers: list[Customer]) -> list[CustomerOut]:
    if not customers:
        return []
    customer_ids = [c.id for c in customers]

    # Aggregate call count and latest call timestamp per customer
    agg_rows = (
        db.query(
            Call.customer_id,
            func.count(Call.id).label("total_calls"),
            func.max(Call.created_at).label("last_call_at"),
        )
        .filter(Call.customer_id.in_(customer_ids))
        .group_by(Call.customer_id)
        .all()
    )
    counts_map = {row.customer_id: (row.total_calls, row.last_call_at) for row in agg_rows}

    # Fetch latest call status for each customer that has calls
    latest_status_map: dict[uuid.UUID, str] = {}
    if counts_map:
        subq = (
            db.query(
                Call.customer_id,
                Call.status,
                func.row_number()
                .over(partition_by=Call.customer_id, order_by=Call.created_at.desc())
                .label("rn"),
            )
            .filter(Call.customer_id.in_(list(counts_map.keys())))
            .subquery()
        )
        latest_rows = db.query(subq.c.customer_id, subq.c.status).filter(subq.c.rn == 1).all()
        latest_status_map = {row.customer_id: row.status for row in latest_rows}

    results: list[CustomerOut] = []
    for c in customers:
        total_calls, last_call_at = counts_map.get(c.id, (0, None))
        results.append(
            CustomerOut.from_orm_with_stats(
                c,
                total_calls=total_calls,
                last_call_at=last_call_at,
                last_call_status=latest_status_map.get(c.id),
            )
        )
    return results


def list_customers(
    db: Session,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> CustomerListResponse:
    query = db.query(Customer)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Customer.first_name.ilike(term),
                Customer.mobile_number.ilike(term),
                Customer.email.ilike(term),
            )
        )

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size

    customers = (
        query.order_by(Customer.created_at.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )
    items = _enrich_customer_stats(db, customers)
    return CustomerListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_customer_or_404(db: Session, customer_id: uuid.UUID) -> Customer:
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found.",
        )
    return customer


def get_customer_detail(db: Session, customer_id: uuid.UUID) -> CustomerOut:
    customer = get_customer_or_404(db, customer_id)
    return _enrich_customer_stats(db, [customer])[0]


def create_customer(
    db: Session,
    payload: CustomerCreate,
    admin_id: Optional[uuid.UUID] = None,
) -> CustomerOut:
    existing = (
        db.query(Customer)
        .filter(Customer.mobile_number == payload.mobile_number)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A customer with mobile number {payload.mobile_number} already exists ({existing.first_name}).",
        )

    now = datetime.now(timezone.utc)
    customer = Customer(
        first_name=payload.first_name,
        mobile_number=payload.mobile_number,
        email=payload.email,
        notes=payload.notes,
        preferred_language=payload.preferred_language or "auto",
        call_consent_given=payload.call_consent_given,
        consent_updated_at=now,
        dnd_status=payload.dnd_status,
        is_eligible_for_calls=payload.is_eligible_for_calls,
    )
    db.add(customer)
    db.flush()

    consent_record = CallConsentRecord(
        customer_id=customer.id,
        consent_type="outbound_ai_voice",
        consent_given=payload.call_consent_given,
        source=payload.consent_source or "admin_portal",
        notes="Initial consent status recorded during customer creation.",
        recorded_by_admin_id=admin_id,
    )
    db.add(consent_record)
    db.commit()
    db.refresh(customer)
    return CustomerOut.from_orm_with_stats(customer)


def update_customer(
    db: Session,
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    admin_id: Optional[uuid.UUID] = None,
) -> CustomerOut:
    customer = get_customer_or_404(db, customer_id)
    update_data = payload.model_dump(exclude_unset=True)

    if "mobile_number" in update_data and update_data["mobile_number"] != customer.mobile_number:
        duplicate = (
            db.query(Customer)
            .filter(
                Customer.mobile_number == update_data["mobile_number"],
                Customer.id != customer.id,
            )
            .first()
        )
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Mobile number {update_data['mobile_number']} is already assigned to {duplicate.first_name}.",
            )

    consent_changed = (
        "call_consent_given" in update_data
        and update_data["call_consent_given"] != customer.call_consent_given
    )

    for key, value in update_data.items():
        setattr(customer, key, value)

    if consent_changed:
        customer.consent_updated_at = datetime.now(timezone.utc)
        db.add(
            CallConsentRecord(
                customer_id=customer.id,
                consent_type="outbound_ai_voice",
                consent_given=customer.call_consent_given,
                source="admin_portal_edit",
                notes="Consent status updated via customer edit.",
                recorded_by_admin_id=admin_id,
            )
        )

    db.commit()
    db.refresh(customer)
    return _enrich_customer_stats(db, [customer])[0]


def update_customer_consent(
    db: Session,
    customer_id: uuid.UUID,
    payload: ConsentUpdateRequest,
    admin_id: Optional[uuid.UUID] = None,
) -> CustomerOut:
    customer = get_customer_or_404(db, customer_id)
    customer.call_consent_given = payload.consent_given
    customer.consent_updated_at = datetime.now(timezone.utc)
    if payload.dnd_status is not None:
        customer.dnd_status = payload.dnd_status

    db.add(
        CallConsentRecord(
            customer_id=customer.id,
            consent_type="outbound_ai_voice",
            consent_given=payload.consent_given,
            source=payload.source,
            notes=payload.notes,
            recorded_by_admin_id=admin_id,
        )
    )
    db.commit()
    db.refresh(customer)
    return _enrich_customer_stats(db, [customer])[0]


def delete_customer(db: Session, customer_id: uuid.UUID) -> None:
    customer = get_customer_or_404(db, customer_id)
    db.delete(customer)
    db.commit()
