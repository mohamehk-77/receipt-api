"""Tests for JWT authentication endpoints and dependencies."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import ReceptionUser
from app.security import create_access_token, hash_password


def test_login_with_json_succeeds(client: TestClient, seeded_db: Session) -> None:
    """POST /auth/login accepts JSON credentials and returns a Bearer JWT."""
    response = client.post(
        "/auth/login",
        json={"username": "admin", "password": "admin1234"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 10
    assert data["user"]["username"] == "admin"
    assert data["user"]["role"] == "admin"
    assert "password_hash" not in data["user"]


def test_login_with_oauth2_form_succeeds(
    client: TestClient, seeded_db: Session
) -> None:
    """POST /auth/login also accepts form-urlencoded OAuth2 password grants."""
    response = client.post(
        "/auth/login",
        data={"username": "admin", "password": "admin1234"},
    )
    assert response.status_code == 200
    assert response.json()["user"]["username"] == "admin"


def test_login_rejects_invalid_credentials(
    client: TestClient, seeded_db: Session
) -> None:
    """Wrong password or unknown username returns 401."""
    bad_password = client.post(
        "/auth/login",
        json={"username": "admin", "password": "wrong-password"},
    )
    assert bad_password.status_code == 401

    unknown_user = client.post(
        "/auth/login",
        json={"username": "nobody", "password": "admin1234"},
    )
    assert unknown_user.status_code == 401


def test_login_rejects_inactive_user(
    client: TestClient, seeded_db: Session
) -> None:
    """Inactive users cannot log in and receive 403."""
    inactive = ReceptionUser(
        full_name="حساب معطل",
        username="disabled_staff",
        password_hash=hash_password("pass1234"),
        role="reception",
        is_active=0,
    )
    seeded_db.add(inactive)
    seeded_db.commit()

    response = client.post(
        "/auth/login",
        json={"username": "disabled_staff", "password": "pass1234"},
    )
    assert response.status_code == 403


def test_auth_me_validates_token_and_active_status(
    client: TestClient,
    seeded_db: Session,
    reception_user: ReceptionUser,
    reception_headers: dict[str, str],
) -> None:
    """GET /auth/me validates Bearer tokens, expiry, and active user status."""
    unauth = client.get("/auth/me")
    assert unauth.status_code == 401

    bad_token = client.get(
        "/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
    )
    assert bad_token.status_code == 401

    expired_token = create_access_token(
        subject=reception_user.id,
        role=reception_user.role,
        expires_delta=timedelta(seconds=-10),
    )
    expired_res = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert expired_res.status_code == 401

    ok_res = client.get("/auth/me", headers=reception_headers)
    assert ok_res.status_code == 200
    assert ok_res.json()["username"] == "reception1"

    reception_user.is_active = 0
    seeded_db.commit()
    deactivated_res = client.get("/auth/me", headers=reception_headers)
    assert deactivated_res.status_code == 403
