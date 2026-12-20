"""Case registration with guaranteed sequential vouchers, and case lookup."""

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db, utc_now_iso
from app.deps import get_current_user
from app.models import Case, Patient, ReceptionUser, Service
from app.schemas import CaseCreate, CasePage, CaseRead
from app.services.numbering import VoucherCounterMissing, allocate_voucher_no
from app.services.periods import local_day_bounds_utc, period_for
from app.services.search import escape_like

router = APIRouter(prefix="/cases", tags=["Cases"])

CENTS = Decimal(100)
CENT = Decimal("0.01")
CREATED_AT_FORMAT = "%Y-%m-%dT%H:%M:%S"


def _unprocessable(field: str, message: str) -> HTTPException:
    """Answer 422 for a body field that points at a record which does not exist."""
    return HTTPException(
        status_code=422,
        detail=[
            {
                "type": "value_error",
                "loc": ["body", field],
                "msg": message,
                "input": None,
            }
        ],
    )


def _amount_to_cents(amount: Decimal) -> int:
    """Convert a validated 2-decimal amount to integer cents without rounding drift."""
    return int((amount * CENTS).to_integral_value(rounding=ROUND_HALF_UP))


def _created_at_text(moment: datetime) -> str:
    """Format a UTC instant the way created_at is stored, to second precision."""
    return moment.astimezone(timezone.utc).strftime(CREATED_AT_FORMAT)


def _case_read(case: Case, patient_name: str) -> CaseRead:
    """Build the API view of a case, including its patient's name."""
    amount = (Decimal(case.amount_cents) / CENTS).quantize(CENT)
    return CaseRead(
        id=case.id,
        voucher_no=case.voucher_no,
        patient_id=case.patient_id,
        patient_name=patient_name,
        doctor_name=case.doctor_name,
        service_id=case.service_id,
        service_name=case.service_name,
        amount_cents=case.amount_cents,
        amount=amount,
        payment_method=case.payment_method,
        notes=case.notes,
        period=case.period,
        status=case.status,
        created_by=case.created_by,
        created_at=case.created_at,
    )


def _register_case(
    db: Session,
    payload: CaseCreate,
    service_name: str,
    created_by: int,
    amount_cents: int,
) -> Case:
    """Allocate a voucher number and insert the case in one transaction."""
    voucher_no = allocate_voucher_no(db)
    case = Case(
        voucher_no=voucher_no,
        patient_id=payload.patient_id,
        doctor_name=payload.doctor_name,
        service_id=payload.service_id,
        service_name=service_name,
        amount_cents=amount_cents,
        payment_method=payload.payment_method,
        notes=payload.notes,
        period=period_for(),
        created_by=created_by,
        created_at=utc_now_iso(),
        status="active",
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


@router.post("", response_model=CaseRead, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[ReceptionUser, Depends(get_current_user)],
) -> CaseRead:
    """Register a paid case, issue the next voucher number and return the case."""
    patient = db.get(Patient, payload.patient_id)
    if patient is None:
        raise _unprocessable(
            "patient_id", f"Patient {payload.patient_id} does not exist"
        )

    service = None
    if payload.service_id is not None:
        service = db.get(Service, payload.service_id)
        if service is None:
            raise _unprocessable(
                "service_id", f"Service {payload.service_id} does not exist"
            )

    patient_name = patient.full_name
    service_name = service.name if service is not None else ""
    created_by = current_user.id
    amount_cents = _amount_to_cents(payload.amount)

    try:
        case = _register_case(db, payload, service_name, created_by, amount_cents)
    except VoucherCounterMissing as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        if "voucher_no" not in str(getattr(exc, "orig", exc)):
            raise
        case = _register_case(db, payload, service_name, created_by, amount_cents)

    return _case_read(case, patient_name)


@router.get("", response_model=CasePage)
def list_cases(
    db: Annotated[Session, Depends(get_db)],
    _current_user: Annotated[ReceptionUser, Depends(get_current_user)],
    day: Annotated[
        date | None,
        Query(alias="date", description="Local (Cairo) calendar day, YYYY-MM-DD"),
    ] = None,
    case_status: Annotated[
        Literal["active", "void"] | None, Query(alias="status")
    ] = None,
    q: Annotated[
        str | None, Query(description="Voucher number or patient name")
    ] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> CasePage:
    """List cases newest first, filtered by local day, status and a search term."""
    filters = []
    if day is not None:
        start_utc, end_utc = local_day_bounds_utc(day)
        filters.append(Case.created_at >= _created_at_text(start_utc))
        filters.append(Case.created_at < _created_at_text(end_utc))
    if case_status is not None:
        filters.append(Case.status == case_status)
    needle = (q or "").strip()
    if needle:
        matches = [
            Patient.full_name.ilike(f"%{escape_like(needle)}%", escape="\\")
        ]
        if needle.isdigit():
            matches.append(Case.voucher_no == int(needle))
        filters.append(or_(*matches))

    total = db.scalar(
        select(func.count())
        .select_from(Case)
        .join(Patient, Case.patient_id == Patient.id)
        .where(*filters)
    ) or 0

    rows = db.execute(
        select(Case, Patient.full_name)
        .join(Patient, Case.patient_id == Patient.id)
        .where(*filters)
        .order_by(Case.created_at.desc(), Case.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).all()

    return CasePage(
        items=[_case_read(case, patient_name) for case, patient_name in rows],
        total=total,
        page=page,
        size=size,
    )


@router.get("/{case_id}", response_model=CaseRead)
def get_case(
    case_id: int,
    db: Annotated[Session, Depends(get_db)],
    _current_user: Annotated[ReceptionUser, Depends(get_current_user)],
) -> CaseRead:
    """Return one case with its voucher number."""
    row = db.execute(
        select(Case, Patient.full_name)
        .join(Patient, Case.patient_id == Patient.id)
        .where(Case.id == case_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case {case_id} not found",
        )
    case, patient_name = row
    return _case_read(case, patient_name)
