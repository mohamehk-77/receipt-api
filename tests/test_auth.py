"""Phase 2 tests for login and the current-user endpoint."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import jwt

from app.config import settings
from app.models import ReceptionUser
from app.security import create_access_token


def test_login_returns_bearer_token(client: TestClient, create_user) -> None:
    """Valid credentials return an access token of type bearer."""
    create_user("reception1", "recept1234", role="reception")

    response = client.post(
        "/auth/login",
        data={"username": "reception1", "password": "recept1234"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


def test_login_rejects_wrong_password(client: TestClient, create_user) -> None:
    """A wrong password answers 401 without revealing which part was wrong."""
    create_user("reception1", "recept1234", role="reception")

    response = client.post(
        "/auth/login",
        data={"username": "reception1", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"


def test_login_rejects_unknown_username(client: TestClient) -> None:
    """An account that does not exist answers 401."""
    response = client.post(
        "/auth/login",
        data={"username": "ghost", "password": "whatever1"},
    )

    assert response.status_code == 401


def test_login_rejects_inactive_user(client: TestClient, create_user) -> None:
    """A deactivated account cannot obtain a token."""
    create_user("retired", "retired123", role="reception", is_active=0)

    response = client.post(
        "/auth/login",
        data={"username": "retired", "password": "retired123"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Inactive user"


def test_me_returns_current_user(client: TestClient, reception_headers) -> None:
    """GET /auth/me describes the account behind the token."""
    response = client.get("/auth/me", headers=reception_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "reception1"
    assert body["role"] == "reception"
    assert "password_hash" not in body


def test_me_without_token_returns_401(client: TestClient) -> None:
    """No Authorization header answers 401."""
    response = client.get("/auth/me")

    assert response.status_code == 401


def test_me_with_invalid_token_returns_401(client: TestClient) -> None:
    """A garbage token answers 401."""
    response = client.get(
        "/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
    )

    assert response.status_code == 401


def test_me_with_expired_token_returns_401(client: TestClient, create_user) -> None:
    """A correctly signed but expired token answers 401."""
    user_id = create_user("reception1", "recept1234", role="reception")
    expired = create_access_token(user_id, expires_delta=timedelta(minutes=-5))

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Token has expired"


def test_me_with_wrong_token_type_returns_401(client: TestClient, create_user) -> None:
    """A token whose type claim is not 'access' is refused."""
    user_id = create_user("reception1", "recept1234", role="reception")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "type": "refresh",
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


def test_me_with_token_of_deactivated_user_returns_401(
    client: TestClient, create_user, session_factory
) -> None:
    """A token that is still valid is refused once the account is deactivated."""
    user_id = create_user("reception1", "recept1234", role="reception")
    token = create_access_token(user_id)

    session = session_factory()
    try:
        user = session.get(ReceptionUser, user_id)
        assert user is not None
        user.is_active = 0
        session.commit()
    finally:
        session.close()

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Inactive user"


def test_me_with_token_of_deleted_user_returns_401(
    client: TestClient, create_user, session_factory
) -> None:
    """A token for a user id that no longer exists answers 401."""
    user_id = create_user("gone", "gone1234", role="reception")
    token = create_access_token(user_id)

    session = session_factory()
    try:
        session.delete(session.get(ReceptionUser, user_id))
        session.commit()
    finally:
        session.close()

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
