"""Medical service catalog routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db, require_admin
from app.models import Service
from app.schemas import ServiceCreate, ServiceOut, ServiceUpdate

router = APIRouter(
    prefix="/services",
    tags=["Services"],
)


@router.get("", response_model=list[ServiceOut])
def list_services(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> list[ServiceOut]:
    """List medical services ordered by ID (active services only by default)."""
    stmt = select(Service).order_by(Service.id.asc())
    if not include_inactive:
        stmt = stmt.where(Service.is_active == 1)
    services = db.scalars(stmt).all()
    return [ServiceOut.model_validate(service) for service in services]


@router.post(
    "",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
def create_service(
    payload: ServiceCreate,
    db: Session = Depends(get_db),
) -> ServiceOut:
    """Create a new medical service with day/night prices (admin only)."""
    existing = db.scalar(select(Service).where(Service.name == payload.name))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Service name already exists",
        )

    service = Service(
        name=payload.name,
        day_price_cents=payload.day_price_cents,
        night_price_cents=payload.night_price_cents,
        is_active=1 if payload.is_active else 0,
    )
    db.add(service)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Service name already exists",
        ) from exc
    db.refresh(service)
    return ServiceOut.model_validate(service)


@router.get("/{service_id}", response_model=ServiceOut)
def get_service(
    service_id: int,
    db: Session = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> ServiceOut:
    """Retrieve a single medical service by ID."""
    service = db.get(Service, service_id)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found",
        )
    return ServiceOut.model_validate(service)


@router.patch(
    "/{service_id}",
    response_model=ServiceOut,
    dependencies=[Depends(require_admin)],
)
def update_service(
    service_id: int,
    payload: ServiceUpdate,
    db: Session = Depends(get_db),
) -> ServiceOut:
    """Update a medical service's name, pricing, or active flag (admin only)."""
    service = db.get(Service, service_id)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found",
        )

    if payload.name is not None and payload.name != service.name:
        duplicate = db.scalar(
            select(Service).where(Service.name == payload.name, Service.id != service_id)
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Service name already exists",
            )
        service.name = payload.name

    if payload.day_price_cents is not None:
        service.day_price_cents = payload.day_price_cents
    if payload.night_price_cents is not None:
        service.night_price_cents = payload.night_price_cents
    if payload.is_active is not None:
        service.is_active = 1 if payload.is_active else 0

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Service name already exists",
        ) from exc
    db.refresh(service)
    return ServiceOut.model_validate(service)
