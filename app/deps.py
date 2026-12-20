"""FastAPI dependency definitions: database session, current user, admin guard."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import jwt
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ReceptionUser
from app.security import TOKEN_TYPE, decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

BEARER_HEADERS = {"WWW-Authenticate": "Bearer"}


def _unauthorized(detail: str) -> HTTPException:
    """Build a 401 response that asks the client for a bearer token."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers=BEARER_HEADERS,
    )


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> ReceptionUser:
    """Resolve the authenticated user from the bearer token.

    Missing, invalid, expired and inactive-user cases all answer 401.
    """
    if not token:
        raise _unauthorized("Not authenticated")

    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Token has expired") from None
    except jwt.InvalidTokenError:
        raise _unauthorized("Could not validate credentials") from None

    if payload.get("type") != TOKEN_TYPE:
        raise _unauthorized("Could not validate credentials")

    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise _unauthorized("Could not validate credentials")
    try:
        user_id = int(subject)
    except ValueError:
        raise _unauthorized("Could not validate credentials") from None

    user = db.get(ReceptionUser, user_id)
    if user is None:
        raise _unauthorized("Could not validate credentials")
    if not user.is_active:
        raise _unauthorized("Inactive user")
    return user


def require_admin(
    current_user: Annotated[ReceptionUser, Depends(get_current_user)],
) -> ReceptionUser:
    """Allow the request only for an authenticated user with the admin role."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user


__all__ = ["get_db", "get_current_user", "require_admin", "oauth2_scheme"]
