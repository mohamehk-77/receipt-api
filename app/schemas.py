"""Pydantic schemas for request validation and response serialization."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer

Role = Literal["reception", "admin"]
PaymentMethod = Literal["cash", "card", "bank_transfer", "insurance"]
CaseStatus = Literal["active", "void"]

# Money arrives as a decimal with at most two places and must be greater than zero.
PositiveAmount = Annotated[Decimal, Field(gt=0, decimal_places=2)]


class HealthResponse(BaseModel):
    """Response payload for the service health endpoint."""

    status: str
    database: str


class TokenResponse(BaseModel):
    """Access token returned by POST /auth/login."""

    access_token: str
    token_type: str


class UserCreate(BaseModel):
    """Payload for creating a reception or admin account."""

    full_name: Annotated[str, Field(min_length=1, max_length=120)]
    username: Annotated[str, Field(min_length=3, max_length=60)]
    password: Annotated[str, Field(min_length=6, max_length=128)]
    role: Role = "reception"
    is_active: bool = True


class UserRead(BaseModel):
    """Public representation of a staff account (never the password hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    username: str
    role: str
    is_active: bool
    created_at: str | None


class PatientCreate(BaseModel):
    """Payload for registering a patient."""

    full_name: Annotated[str, Field(min_length=1, max_length=120)]
    phone: Annotated[str | None, Field(default=None, max_length=30)] = None
    age: Annotated[int | None, Field(default=None, ge=0, le=120)] = None


class PatientRead(BaseModel):
    """Patient record returned by the patients endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    phone: str | None
    age: int | None
    created_at: str | None


class PatientPage(BaseModel):
    """One page of patients matching a name search."""

    items: list[PatientRead]
    total: int
    page: int
    size: int


class ServiceCreate(BaseModel):
    """Payload for creating a medical service with day and night prices."""

    name: Annotated[str, Field(min_length=1, max_length=120)]
    day_price_cents: Annotated[int, Field(ge=0)] = 0
    night_price_cents: Annotated[int, Field(ge=0)] = 0
    is_active: bool = True


class ServiceUpdate(BaseModel):
    """Partial update payload for a service; every field is optional."""

    name: Annotated[str | None, Field(default=None, min_length=1, max_length=120)] = None
    day_price_cents: Annotated[int | None, Field(default=None, ge=0)] = None
    night_price_cents: Annotated[int | None, Field(default=None, ge=0)] = None
    is_active: bool | None = None


class ServiceRead(BaseModel):
    """Service record returned by the services endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    day_price_cents: int
    night_price_cents: int
    is_active: bool


class CaseCreate(BaseModel):
    """Payload for registering a paid case and issuing its voucher."""

    patient_id: int
    doctor_name: Annotated[str | None, Field(default=None, max_length=120)] = None
    service_id: int | None = None
    amount: PositiveAmount
    payment_method: PaymentMethod
    notes: Annotated[str | None, Field(default=None, max_length=500)] = None


class CaseRead(BaseModel):
    """A registered case with its voucher number, as the API returns it."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    voucher_no: int
    patient_id: int
    patient_name: str
    doctor_name: str | None
    service_id: int | None
    service_name: str
    amount_cents: int
    amount: Decimal
    payment_method: str
    notes: str | None
    period: str
    status: str
    created_by: int
    created_at: str

    @field_serializer("amount")
    def _amount_as_text(self, value: Decimal) -> str:
        """Always render money as a two-decimal string, never a float."""
        return f"{value:.2f}"


class CasePage(BaseModel):
    """One page of cases, newest first."""

    items: list[CaseRead]
    total: int
    page: int
    size: int
