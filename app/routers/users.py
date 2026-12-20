"""Staff account management, admin only."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.models import ReceptionUser
from app.schemas import UserCreate, UserRead
from app.security import hash_password

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Annotated[Session, Depends(get_db)],
    _admin: Annotated[ReceptionUser, Depends(require_admin)],
) -> ReceptionUser:
    """Create a reception or admin account with a hashed password."""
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
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' already exists",
        ) from None
    db.refresh(user)
    return user


@router.get("", response_model=list[UserRead])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    _admin: Annotated[ReceptionUser, Depends(require_admin)],
) -> list[ReceptionUser]:
    """List every staff account, ordered by id."""
    return list(db.scalars(select(ReceptionUser).order_by(ReceptionUser.id)).all())


@router.get("/{user_id}", response_model=UserRead)
def get_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    _admin: Annotated[ReceptionUser, Depends(require_admin)],
) -> ReceptionUser:
    """Return one staff account by id."""
    user = db.get(ReceptionUser, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} not found",
        )
    return user
