"""Transactional case registration and query services."""

from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AppSetting, Case, Patient, ReceptionUser, Service
from app.schemas import CaseCreate, CaseOut, CaseStatus, PaymentMethod, ShiftPeriod

NEXT_VOUCHER_KEY = "next_voucher_no"
DAY_SHIFT_START_HOUR = 8
NIGHT_SHIFT_START_HOUR = 20


def get_app_timezone() -> tzinfo:
    """Return the configured hospital timezone with a Windows-safe fallback."""
    try:
        return ZoneInfo(settings.TIMEZONE)
    except ZoneInfoNotFoundError:
        if settings.TIMEZONE == "Africa/Cairo":
            return timezone(timedelta(hours=2))
        return timezone.utc


def resolve_current_period(now: datetime | None = None) -> ShiftPeriod:
    """Resolve 'day' (08:00-19:59) or 'night' (20:00-07:59) in hospital local time."""
    tz = get_app_timezone()
    local_dt = now.astimezone(tz) if now is not None else datetime.now(tz)
    if DAY_SHIFT_START_HOUR <= local_dt.hour < NIGHT_SHIFT_START_HOUR:
        return "day"
    return "night"


def _begin_immediate_if_sqlite(db: Session) -> None:
    """Acquire SQLite's RESERVED write lock upfront to serialize voucher allocation."""
    bind = db.get_bind()
    if bind.dialect.name != "sqlite":
        return

    conn = db.connection()
    driver_conn = getattr(conn.connection, "driver_connection", None)
    if driver_conn is not None and not getattr(driver_conn, "in_transaction", False):
        conn.exec_driver_sql("BEGIN IMMEDIATE")


def allocate_next_voucher_no(db: Session) -> int:
    """Atomically read and increment the sequential receipt voucher counter."""
    bind = db.get_bind()
    stmt = select(AppSetting).where(AppSetting.key == NEXT_VOUCHER_KEY)
    if bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()

    setting = db.scalar(stmt)
    if setting is None:
        max_voucher = db.scalar(select(func.max(Case.voucher_no))) or 0
        voucher_no = max_voucher + 1
        db.add(AppSetting(key=NEXT_VOUCHER_KEY, value=str(voucher_no + 1)))
        return voucher_no

    try:
        voucher_no = int(setting.value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid next_voucher_no setting value",
        ) from exc

    if voucher_no <= 0:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid next_voucher_no setting value",
        )

    setting.value = str(voucher_no + 1)
    return voucher_no


def _to_case_out(
    case: Case,
    patient_name: str | None,
    created_by_name: str | None,
) -> CaseOut:
    """Build a CaseOut schema from ORM Case plus joined display names."""
    return CaseOut(
        id=case.id,
        voucher_no=case.voucher_no,
        patient_id=case.patient_id,
        patient_name=patient_name,
        doctor_name=case.doctor_name,
        service_id=case.service_id,
        service_name=case.service_name,
        amount_cents=case.amount_cents,
        payment_method=case.payment_method,
        notes=case.notes,
        period=case.period,
        created_by=case.created_by,
        created_by_name=created_by_name,
        created_at=case.created_at,
        status=case.status,
        void_reason=case.void_reason,
        voided_at=case.voided_at,
        voided_by=case.voided_by,
    )


def register_case(
    db: Session,
    payload: CaseCreate,
    current_user: ReceptionUser,
) -> CaseOut:
    """Register a paid case and issue the next sequential voucher in one transaction."""
    actor_id = current_user.id
    actor_name = current_user.full_name

    # Close any prior read-only implicit transaction so SQLite can enter BEGIN IMMEDIATE.
    if db.in_transaction() and not db.new and not db.dirty and not db.deleted:
        db.commit()

    _begin_immediate_if_sqlite(db)

    try:
        patient = db.get(Patient, payload.patient_id)
        if patient is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )

        period: ShiftPeriod = payload.period or resolve_current_period()
        service_id = payload.service_id

        if service_id is not None:
            service = db.get(Service, service_id)
            if service is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Service not found",
                )
            if service.is_active != 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Service is inactive",
                )
            resolved_service_name = service.name
            resolved_amount_cents = (
                payload.amount_cents
                if payload.amount_cents is not None
                else (
                    service.day_price_cents
                    if period == "day"
                    else service.night_price_cents
                )
            )
            if resolved_amount_cents <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Resolved service amount must be greater than 0",
                )
        else:
            assert payload.service_name is not None
            assert payload.amount_cents is not None
            resolved_service_name = payload.service_name
            resolved_amount_cents = payload.amount_cents

        voucher_no = allocate_next_voucher_no(db)
        patient_name = patient.full_name

        case = Case(
            voucher_no=voucher_no,
            patient_id=patient.id,
            doctor_name=payload.doctor_name,
            service_id=service_id,
            service_name=resolved_service_name,
            amount_cents=resolved_amount_cents,
            payment_method=payload.payment_method,
            notes=payload.notes,
            period=period,
            created_by=actor_id,
            status="active",
        )
        db.add(case)
        db.commit()
        db.refresh(case)
        return _to_case_out(
            case,
            patient_name=patient_name,
            created_by_name=actor_name,
        )
    except Exception:
        db.rollback()
        raise


def list_cases(
    db: Session,
    *,
    case_status: CaseStatus | None = None,
    period: ShiftPeriod | None = None,
    payment_method: PaymentMethod | None = None,
    patient_id: int | None = None,
    voucher_no: int | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[CaseOut]:
    """List cases with optional filters ordered by newest voucher first."""
    stmt = (
        select(Case, Patient.full_name, ReceptionUser.full_name)
        .join(Patient, Case.patient_id == Patient.id)
        .join(ReceptionUser, Case.created_by == ReceptionUser.id)
        .order_by(Case.id.desc())
    )

    if case_status is not None:
        stmt = stmt.where(Case.status == case_status)
    if period is not None:
        stmt = stmt.where(Case.period == period)
    if payment_method is not None:
        stmt = stmt.where(Case.payment_method == payment_method)
    if patient_id is not None:
        stmt = stmt.where(Case.patient_id == patient_id)
    if voucher_no is not None:
        stmt = stmt.where(Case.voucher_no == voucher_no)
    if q is not None and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Patient.full_name.ilike(term),
                Case.service_name.ilike(term),
                Case.doctor_name.ilike(term),
            )
        )

    rows = db.execute(stmt.offset(offset).limit(limit)).all()
    return [
        _to_case_out(case, patient_name=patient_name, created_by_name=creator_name)
        for case, patient_name, creator_name in rows
    ]


def get_case_by_id(db: Session, case_id: int) -> CaseOut:
    """Retrieve a single case with patient and staff display names."""
    stmt = (
        select(Case, Patient.full_name, ReceptionUser.full_name)
        .join(Patient, Case.patient_id == Patient.id)
        .join(ReceptionUser, Case.created_by == ReceptionUser.id)
        .where(Case.id == case_id)
    )
    row = db.execute(stmt).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Case not found",
        )
    case, patient_name, creator_name = row
    return _to_case_out(case, patient_name=patient_name, created_by_name=creator_name)
