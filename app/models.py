"""SQLAlchemy ORM models defining the five core database tables."""

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base, utc_now_iso


class ReceptionUser(Base):
    """Reception and admin staff accounts."""

    __tablename__ = "reception_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1"), default=1
    )
    created_at: Mapped[str | None] = mapped_column(
        Text, nullable=True, default=utc_now_iso
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('reception', 'admin')",
            name="ck_reception_users_role",
        ),
    )


class Patient(Base):
    """Hospital patients associated with receipt vouchers."""

    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str | None] = mapped_column(
        Text, nullable=True, default=utc_now_iso
    )

    __table_args__ = (
        CheckConstraint("age BETWEEN 0 AND 120", name="ck_patients_age"),
        Index("ix_patients_full_name", "full_name"),
    )


class Service(Base):
    """Medical services with day and night pricing in integer cents."""

    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    day_price_cents: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    night_price_cents: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    is_active: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1"), default=1
    )

    __table_args__ = (
        CheckConstraint(
            "day_price_cents >= 0",
            name="ck_services_day_price_cents",
        ),
        CheckConstraint(
            "night_price_cents >= 0",
            name="ck_services_night_price_cents",
        ),
    )


class Case(Base):
    """Paid reception case and issued receipt voucher."""

    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    voucher_no: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    patient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("patients.id"), nullable=False
    )
    doctor_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    service_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("services.id"), nullable=True
    )
    service_name: Mapped[str] = mapped_column(Text, nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_method: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    period: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int] = mapped_column(
        Integer, ForeignKey("reception_users.id"), nullable=False
    )
    created_at: Mapped[str] = mapped_column(
        Text, nullable=False, default=utc_now_iso
    )
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'active'"), default="active"
    )
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    voided_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    voided_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("reception_users.id"), nullable=True
    )

    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="ck_cases_amount_cents"),
        CheckConstraint(
            "payment_method IN ('cash', 'card', 'bank_transfer', 'insurance')",
            name="ck_cases_payment_method",
        ),
        CheckConstraint("period IN ('day', 'night')", name="ck_cases_period"),
        CheckConstraint("status IN ('active', 'void')", name="ck_cases_status"),
        Index("ix_cases_created_at", "created_at"),
        Index("ix_cases_created_by_created_at", "created_by", "created_at"),
    )


class AppSetting(Base):
    """Key-value configuration and sequential voucher counter storage."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
