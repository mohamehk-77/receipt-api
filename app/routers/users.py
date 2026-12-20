"""Admin user management routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import get_db, require_admin
from app.models import ReceptionUser
from app.schemas import UserCreate, UserOut, UserUpdate
from app.security import hash_password

router = APIRouter(
    prefix="/users",
    tags=["Users"],
    dependencies=[Depends(require_admin)],
)


@router.get("", response_model=list[UserOut])
def list_users(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    """List staff accounts ordered by ID (admin only)."""
    stmt = select(ReceptionUser).order_by(ReceptionUser.id.asc())
    if not include_inactive:
        stmt = stmt.where(ReceptionUser.is_active == 1)
    users = db.scalars(stmt).all()
    return [UserOut.model_validate(user) for user in users]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
) -> UserOut:
    """Create a new reception or admin staff account (admin only)."""
    existing = db.scalar(
        select(ReceptionUser).where(ReceptionUser.username == payload.username)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists",
        )

    user = ReceptionUser(
        full_name=payload.full_name,
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=1 if payload.is_active else 0,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists",
        ) from exc
    db.refresh(user)
    return UserOut.model_validate(user)


@router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
) -> UserOut:
    """Retrieve a single staff account by ID (admin only)."""
    user = db.get(ReceptionUser, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: ReceptionUser = Depends(require_admin),
) -> UserOut:
    """Update a staff account's name, password, role, or active status (admin only)."""
    user = db.get(ReceptionUser, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if user.id == current_user.id:
        if payload.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate your own account",
            )
        if payload.role == "reception":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove your own admin role",
            )

    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = 1 if payload.is_active else 0

    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
