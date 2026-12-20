"""Pydantic schemas for request validation and response serialization."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

UserRole = Literal["reception", "admin"]
PaymentMethod = Literal["cash", "card", "bank_transfer", "insurance"]
ShiftPeriod = Literal["day", "night"]
CaseStatus = Literal["active", "void"]


def _strip_required(value: str, field_label: str) -> str:
    """Strip surrounding whitespace and reject blank strings."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} must not be blank")
    return cleaned


def _strip_optional(value: str | None) -> str | None:
    """Strip optional text fields and normalize empty strings to None."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class HealthResponse(BaseModel):
    """Response payload for the service health endpoint."""

    status: str
    database: str


class LoginRequest(BaseModel):
    """JSON credentials payload for user authentication."""

    username: str
    password: str

    @field_validator("username")
    @classmethod
    def _clean_username(cls, value: str) -> str:
        return _strip_required(value, "username")


class UserOut(BaseModel):
    """Serialized staff user account without password hashes."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    username: str
    role: UserRole
    is_active: bool
    created_at: str | None = None


class TokenResponse(BaseModel):
    """Bearer JWT response returned after successful login."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserCreate(BaseModel):
    """Payload to create a reception or admin user account."""

    full_name: str
    username: str
    password: str = Field(min_length=4, max_length=128)
    role: UserRole = "reception"
    is_active: bool = True

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        return _strip_required(value, "full_name")

    @field_validator("username")
    @classmethod
    def _clean_username(cls, value: str) -> str:
        cleaned = _strip_required(value, "username")
        if any(ch.isspace() for ch in cleaned):
            raise ValueError("username must not contain whitespace")
        return cleaned


class UserUpdate(BaseModel):
    """Payload to update an existing staff user account."""

    full_name: str | None = None
    password: str | None = Field(default=None, min_length=4, max_length=128)
    role: UserRole | None = None
    is_active: bool | None = None

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value, "full_name")


class PatientCreate(BaseModel):
    """Payload to register a patient record."""

    full_name: str
    phone: str | None = None
    age: int | None = Field(default=None, ge=0, le=120)

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str) -> str:
        return _strip_required(value, "full_name")

    @field_validator("phone")
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return _strip_optional(value)


class PatientUpdate(BaseModel):
    """Payload to update an existing patient record."""

    full_name: str | None = None
    phone: str | None = None
    age: int | None = Field(default=None, ge=0, le=120)

    @field_validator("full_name")
    @classmethod
    def _clean_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value, "full_name")

    @field_validator("phone")
    @classmethod
    def _clean_phone(cls, value: str | None) -> str | None:
        return _strip_optional(value)


class PatientOut(BaseModel):
    """Serialized patient record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    phone: str | None = None
    age: int | None = None
    created_at: str | None = None


class ServiceCreate(BaseModel):
    """Payload to create a billable medical service."""

    name: str
    day_price_cents: int = Field(ge=0)
    night_price_cents: int = Field(ge=0)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _strip_required(value, "name")


class ServiceUpdate(BaseModel):
    """Payload to update an existing medical service."""

    name: str | None = None
    day_price_cents: int | None = Field(default=None, ge=0)
    night_price_cents: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value, "name")


class ServiceOut(BaseModel):
    """Serialized medical service."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    day_price_cents: int
    night_price_cents: int
    is_active: bool


class CaseCreate(BaseModel):
    """Payload to register a paid reception case and issue a sequential voucher."""

    patient_id: int = Field(gt=0)
    doctor_name: str | None = None
    service_id: int | None = Field(default=None, gt=0)
    service_name: str | None = None
    amount_cents: int | None = Field(default=None, gt=0)
    payment_method: PaymentMethod
    notes: str | None = None
    period: ShiftPeriod | None = None

    @field_validator("doctor_name", "notes")
    @classmethod
    def _clean_optional_text(cls, value: str | None) -> str | None:
        return _strip_optional(value)

    @field_validator("service_name")
    @classmethod
    def _clean_service_name(cls, value: str | None) -> str | None:
        return _strip_optional(value)

    @model_validator(mode="after")
    def _validate_service_fields(self) -> "CaseCreate":
        if self.service_id is None:
            if not self.service_name:
                raise ValueError(
                    "service_name is required when service_id is not provided"
                )
            if self.amount_cents is None:
                raise ValueError(
                    "amount_cents is required when service_id is not provided"
                )
        return self


class CaseOut(BaseModel):
    """Serialized paid reception case and issued voucher details."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    voucher_no: int
    patient_id: int
    patient_name: str | None = None
    doctor_name: str | None = None
    service_id: int | None = None
    service_name: str
    amount_cents: int
    payment_method: PaymentMethod
    notes: str | None = None
    period: ShiftPeriod
    created_by: int
    created_by_name: str | None = None
    created_at: str
    status: CaseStatus
    void_reason: str | None = None
    voided_at: str | None = None
    voided_by: int | None = None
