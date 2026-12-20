"""Paid reception case registration and query routes."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import ReceptionUser
from app.schemas import CaseCreate, CaseOut, CaseStatus, PaymentMethod, ShiftPeriod
from app.services.cases import get_case_by_id, list_cases, register_case

router = APIRouter(
    prefix="/cases",
    tags=["Cases"],
)


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreate,
    db: Session = Depends(get_db),
    current_user: ReceptionUser = Depends(get_current_user),
) -> CaseOut:
    """Record a paid reception case and issue a sequential receipt voucher."""
    return register_case(db=db, payload=payload, current_user=current_user)


@router.get("", response_model=list[CaseOut])
def read_cases(
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    period: ShiftPeriod | None = Query(default=None),
    payment_method: PaymentMethod | None = Query(default=None),
    patient_id: int | None = Query(default=None, gt=0),
    voucher_no: int | None = Query(default=None, gt=0),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _current_user: ReceptionUser = Depends(get_current_user),
) -> list[CaseOut]:
    """List recorded reception cases with optional search and filters."""
    return list_cases(
        db=db,
        case_status=status_filter,
        period=period,
        payment_method=payment_method,
        patient_id=patient_id,
        voucher_no=voucher_no,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.get("/{case_id}", response_model=CaseOut)
def read_case(
    case_id: int,
    db: Session = Depends(get_db),
    _current_user: ReceptionUser = Depends(get_current_user),
) -> CaseOut:
    """Retrieve a single case by ID."""
    return get_case_by_id(db=db, case_id=case_id)
