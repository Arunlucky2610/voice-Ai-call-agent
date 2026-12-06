from datetime import datetime
from typing import List, Optional
import uuid
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.phone import mask_phone_number, normalize_phone_number


class CustomerBase(BaseModel):
    first_name: str = Field(min_length=1, max_length=120)
    mobile_number: str = Field(min_length=7, max_length=25)
    email: Optional[EmailStr] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    preferred_language: Optional[str] = Field(default="auto", max_length=20)
    call_consent_given: bool = True
    dnd_status: bool = False
    is_eligible_for_calls: bool = True

    @field_validator("first_name")
    @classmethod
    def clean_first_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("First name cannot be blank.")
        return cleaned

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return normalize_phone_number(v)

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("notes", mode="before")
    @classmethod
    def empty_notes_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v


class CustomerCreate(CustomerBase):
    consent_source: Optional[str] = Field(default="admin_portal", max_length=100)


class CustomerUpdate(BaseModel):
    first_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    mobile_number: Optional[str] = Field(default=None, min_length=7, max_length=25)
    email: Optional[EmailStr] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    preferred_language: Optional[str] = Field(default=None, max_length=20)
    call_consent_given: Optional[bool] = None
    dnd_status: Optional[bool] = None
    is_eligible_for_calls: Optional[bool] = None

    @field_validator("first_name")
    @classmethod
    def clean_first_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("First name cannot be blank.")
        return cleaned

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return normalize_phone_number(v)

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v


class ConsentUpdateRequest(BaseModel):
    consent_given: bool
    dnd_status: Optional[bool] = None
    source: str = Field(default="admin_portal", max_length=100)
    notes: Optional[str] = Field(default=None, max_length=500)


class CustomerConsentOut(BaseModel):
    id: uuid.UUID
    consent_type: str
    consent_given: bool
    source: str
    notes: Optional[str] = None
    recorded_at: datetime

    model_config = {"from_attributes": True}


class CustomerOut(BaseModel):
    id: uuid.UUID
    first_name: str
    mobile_number: str
    masked_mobile_number: str
    email: Optional[str] = None
    notes: Optional[str] = None
    preferred_language: Optional[str] = "auto"
    call_consent_given: bool
    consent_updated_at: Optional[datetime] = None
    dnd_status: bool
    is_eligible_for_calls: bool
    created_at: datetime
    updated_at: datetime
    total_calls: int = 0
    last_call_at: Optional[datetime] = None
    last_call_status: Optional[str] = None

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm_with_stats(
        cls,
        customer,
        total_calls: int = 0,
        last_call_at: Optional[datetime] = None,
        last_call_status: Optional[str] = None,
    ) -> "CustomerOut":
        return cls(
            id=customer.id,
            first_name=customer.first_name,
            mobile_number=customer.mobile_number,
            masked_mobile_number=mask_phone_number(customer.mobile_number),
            email=customer.email,
            notes=customer.notes,
            preferred_language=customer.preferred_language or "auto",
            call_consent_given=customer.call_consent_given,
            consent_updated_at=customer.consent_updated_at,
            dnd_status=customer.dnd_status,
            is_eligible_for_calls=customer.is_eligible_for_calls,
            created_at=customer.created_at,
            updated_at=customer.updated_at,
            total_calls=total_calls,
            last_call_at=last_call_at,
            last_call_status=last_call_status,
        )


class CustomerListResponse(BaseModel):
    items: List[CustomerOut]
    total: int
    page: int
    page_size: int
    total_pages: int
