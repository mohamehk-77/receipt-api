"""Phase 2 tests for the admin-only staff account endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ReceptionUser


def test_admin_creates_user_with_hashed_password(
    client: TestClient, admin_headers, session_factory
) -> None:
    """POST /users stores a PBKDF2 hash and never echoes it back."""
    response = client.post(
        "/users",
        json={
            "full_name": "سارة أحمد",
            "username": "sara",
            "password": "sara1234",
            "role": "reception",
        },
        headers=admin_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "sara"
    assert body["role"] == "reception"
    assert body["is_active"] is True
    assert "password_hash" not in body

    session: Session = session_factory()
    try:
        stored = session.scalars(
            select(ReceptionUser).where(ReceptionUser.username == "sara")
        ).one()
        assert stored.password_hash.startswith("pbkdf2_sha256$")
        assert stored.password_hash != "sara1234"
    finally:
        session.close()


def test_new_user_can_log_in(client: TestClient, admin_headers) -> None:
    """The account created by an admin works at the login endpoint."""
    client.post(
        "/users",
        json={"full_name": "New Reception", "username": "newbie", "password": "newbie123"},
        headers=admin_headers,
    )

    response = client.post(
        "/auth/login", data={"username": "newbie", "password": "newbie123"}
    )

    assert response.status_code == 200


def test_duplicate_username_returns_409(client: TestClient, admin_headers) -> None:
    """A second account with the same username is refused."""
    payload = {
        "full_name": "Duplicate",
        "username": "dupe",
        "password": "dupe1234",
    }
    first = client.post("/users", json=payload, headers=admin_headers)
    second = client.post("/users", json=payload, headers=admin_headers)

    assert first.status_code == 201
    assert second.status_code == 409


def test_reception_cannot_create_user(client: TestClient, reception_headers) -> None:
    """A reception account gets 403 on the admin-only endpoints."""
    response = client.post(
        "/users",
        json={"full_name": "Nope", "username": "nope", "password": "nope1234"},
        headers=reception_headers,
    )

    assert response.status_code == 403


def test_reception_cannot_list_or_read_users(
    client: TestClient, reception_headers, admin_headers
) -> None:
    """Both read endpoints are admin only as well."""
    users = client.get("/users", headers=reception_headers)
    single = client.get("/users/1", headers=reception_headers)

    assert users.status_code == 403
    assert single.status_code == 403


def test_admin_lists_users(client: TestClient, admin_headers, create_user) -> None:
    """GET /users returns every account, admin included, without hashes."""
    create_user("reception1", role="reception")

    response = client.get("/users", headers=admin_headers)

    assert response.status_code == 200
    usernames = [user["username"] for user in response.json()]
    assert usernames == ["admin", "reception1"]
    assert all("password_hash" not in user for user in response.json())


def test_admin_reads_one_user(client: TestClient, admin_headers, create_user) -> None:
    """GET /users/{id} returns the matching account."""
    user_id = create_user("reception1", role="reception")

    response = client.get(f"/users/{user_id}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["id"] == user_id


def test_missing_user_returns_404(client: TestClient, admin_headers) -> None:
    """An id that does not exist answers 404."""
    response = client.get("/users/9999", headers=admin_headers)

    assert response.status_code == 404


def test_users_require_authentication(client: TestClient) -> None:
    """Without a token the endpoint answers 401, not 403."""
    response = client.get("/users")

    assert response.status_code == 401
