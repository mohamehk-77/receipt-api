"""Tests for admin-only user management endpoints."""

from fastapi.testclient import TestClient


def test_users_endpoints_require_admin(
    client: TestClient, reception_headers: dict[str, str]
) -> None:
    """Reception staff receive 403 on all /users endpoints."""
    assert client.get("/users", headers=reception_headers).status_code == 403
    assert (
        client.post(
            "/users",
            headers=reception_headers,
            json={
                "full_name": "Test User",
                "username": "testuser",
                "password": "password123",
            },
        ).status_code
        == 403
    )


def test_admin_user_lifecycle(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Admin can create, list, fetch, update, and deactivate staff accounts."""
    create_res = client.post(
        "/users",
        headers=admin_headers,
        json={
            "full_name": "سارة أحمد",
            "username": "sara_rec",
            "password": "secret123",
            "role": "reception",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["username"] == "sara_rec"
    assert created["role"] == "reception"
    assert created["is_active"] is True

    # New user can log in with the created credentials.
    login_res = client.post(
        "/auth/login",
        json={"username": "sara_rec", "password": "secret123"},
    )
    assert login_res.status_code == 200

    # Duplicate username returns 409.
    dup_res = client.post(
        "/users",
        headers=admin_headers,
        json={
            "full_name": "Duplicate",
            "username": "sara_rec",
            "password": "secret123",
        },
    )
    assert dup_res.status_code == 409

    # Fetch and deactivate user.
    user_id = created["id"]
    get_res = client.get(f"/users/{user_id}", headers=admin_headers)
    assert get_res.status_code == 200

    patch_res = client.patch(
        f"/users/{user_id}",
        headers=admin_headers,
        json={"full_name": "سارة محمد", "is_active": False},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["full_name"] == "سارة محمد"
    assert patch_res.json()["is_active"] is False

    # Inactive user is hidden unless include_inactive=true.
    active_list = client.get("/users", headers=admin_headers).json()
    assert all(u["id"] != user_id for u in active_list)
    all_list = client.get(
        "/users?include_inactive=true", headers=admin_headers
    ).json()
    assert any(u["id"] == user_id for u in all_list)


def test_admin_cannot_self_deactivate_or_demote(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Admin cannot deactivate or demote their own account."""
    me = client.get("/auth/me", headers=admin_headers).json()
    admin_id = me["id"]

    deactivate = client.patch(
        f"/users/{admin_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deactivate.status_code == 400

    demote = client.patch(
        f"/users/{admin_id}",
        headers=admin_headers,
        json={"role": "reception"},
    )
    assert demote.status_code == 400

    missing = client.get("/users/999999", headers=admin_headers)
    assert missing.status_code == 404
