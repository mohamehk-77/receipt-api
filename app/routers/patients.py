"""Patient directory management routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import Patient
from app.schemas import PatientCreate, PatientOut, PatientUpdate

router = APIRouter(
    prefix="/patients",
    tags=["Patients"],
    dependencies=[Depends(get_current_user)],
)


@router.get("", response_model=list[PatientOut])
def list_patients(
    q: str | None = Query(default=None, description="Search by patient name or phone"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[PatientOut]:
    """List or search patients ordered from most recently created."""
    stmt = select(Patient).order_by(Patient.id.desc())
    if q is not None and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Patient.full_name.ilike(term),
                Patient.phone.ilike(term),
            )
        )
    stmt = stmt.offset(offset).limit(limit)
    patients = db.scalars(stmt).all()
    return [PatientOut.model_validate(patient) for patient in patients]


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    db: Session = Depends(get_db),
) -> PatientOut:
    """Register a new patient record."""
    patient = Patient(
        full_name=payload.full_name,
        phone=payload.phone,
        age=payload.age,
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return PatientOut.model_validate(patient)


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(
    patient_id: int,
    db: Session = Depends(get_db),
) -> PatientOut:
    """Retrieve a single patient record by ID."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )
    return PatientOut.model_validate(patient)


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: int,
    payload: PatientUpdate,
    db: Session = Depends(get_db),
) -> PatientOut:
    """Update a patient's name, phone, or age."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "full_name" in updates and updates["full_name"] is not None:
        patient.full_name = updates["full_name"]
    if "phone" in updates:
        patient.phone = updates["phone"]
    if "age" in updates:
        patient.age = updates["age"]

    db.commit()
    db.refresh(patient)
    return PatientOut.model_validate(patient)
