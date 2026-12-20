"""Service catalogue: prices for the day and night periods."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import ReceptionUser, Service
from app.schemas import ServiceCreate, ServiceRead, ServiceUpdate

router = APIRouter(prefix="/services", tags=["Services"])


@router.get("", response_model=list[ServiceRead])
def list_services(
    db: Annotated[Session, Depends(get_db)],
    _current_user: Annotated[ReceptionUser, Depends(get_current_user)],
) -> list[Service]:
    """List the active services only, ordered by id."""
    return list(
        db.scalars(
            select(Service).where(Service.is_active == 1).order_by(Service.id)
        ).all()
    )


@router.post("", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    db: Annotated[Session, Depends(get_db)],
    _admin: Annotated[ReceptionUser, Depends(require_admin)],
) -> Service:
    """Add a service to the catalogue."""
    service = Service(
        name=payload.name,
        day_price_cents=payload.day_price_cents,
        night_price_cents=payload.night_price_cents,
        is_active=1 if payload.is_active else 0,
    )
    db.add(service)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Service '{payload.name}' already exists",
        ) from None
    db.refresh(service)
    return service


@router.patch("/{service_id}", response_model=ServiceRead)
def update_service(
    service_id: int,
    payload: ServiceUpdate,
    db: Annotated[Session, Depends(get_db)],
    _admin: Annotated[ReceptionUser, Depends(require_admin)],
) -> Service:
    """Partially update a service, including deactivating it."""
    service = db.get(Service, service_id)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Service {service_id} not found",
        )

    changes = payload.model_dump(exclude_unset=True)
    if "is_active" in changes and changes["is_active"] is not None:
        changes["is_active"] = 1 if changes["is_active"] else 0
    for field, value in changes.items():
        if value is not None:
            setattr(service, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Service name '{changes.get('name')}' already exists",
        ) from None
    db.refresh(service)
    return service
