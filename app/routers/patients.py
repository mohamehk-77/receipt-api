"""Patient registration and name search for authenticated staff."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Patient, ReceptionUser
from app.schemas import PatientCreate, PatientPage, PatientRead
from app.services.search import escape_like

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.post("", response_model=PatientRead, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    db: Annotated[Session, Depends(get_db)],
    _current_user: Annotated[ReceptionUser, Depends(get_current_user)],
) -> Patient:
    """Register a patient; any authenticated staff member may do this."""
    patient = Patient(
        full_name=payload.full_name,
        phone=payload.phone,
        age=payload.age,
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


@router.get("", response_model=PatientPage)
def list_patients(
    db: Annotated[Session, Depends(get_db)],
    _current_user: Annotated[ReceptionUser, Depends(get_current_user)],
    q: Annotated[str | None, Query(description="Partial name search")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PatientPage:
    """Search patients by name, newest id order, one page at a time."""
    filters = []
    needle = (q or "").strip()
    if needle:
        filters.append(
            Patient.full_name.ilike(f"%{escape_like(needle)}%", escape="\\")
        )

    total = db.scalar(
        select(func.count()).select_from(Patient).where(*filters)
    ) or 0
    rows = db.scalars(
        select(Patient)
        .where(*filters)
        .order_by(Patient.id)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return PatientPage(
        items=[PatientRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        size=size,
    )
