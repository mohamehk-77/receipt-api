"""Tests for medical service catalog endpoints and RBAC."""

from fastapi.testclient import TestClient


def test_reception_can_read_but_not_modify_services(
    client: TestClient, reception_headers: dict[str, str]
) -> None:
    """Reception staff can list/read services, but receive 403 on create/update."""
    list_res = client.get("/services", headers=reception_headers)
    assert list_res.status_code == 200
    services = list_res.json()
    assert len(services) == 5

    first_id = services[0]["id"]
    assert client.get(f"/services/{first_id}", headers=reception_headers).status_code == 200

    create_res = client.post(
        "/services",
        headers=reception_headers,
        json={
            "name": "تحليل دم",
            "day_price_cents": 8000,
            "night_price_cents": 10000,
        },
    )
    assert create_res.status_code == 403

    patch_res = client.patch(
        f"/services/{first_id}",
        headers=reception_headers,
        json={"day_price_cents": 18000},
    )
    assert patch_res.status_code == 403


def test_admin_service_crud_and_constraints(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Admin can create/update services; duplicate names and negative prices fail."""
    create_res = client.post(
        "/services",
        headers=admin_headers,
        json={
            "name": "موجات صوتية",
            "day_price_cents": 30000,
            "night_price_cents": 35000,
        },
    )
    assert create_res.status_code == 201
    svc = create_res.json()
    assert svc["is_active"] is True

    dup_res = client.post(
        "/services",
        headers=admin_headers,
        json={
            "name": "موجات صوتية",
            "day_price_cents": 10000,
            "night_price_cents": 10000,
        },
    )
    assert dup_res.status_code == 409

    neg_res = client.post(
        "/services",
        headers=admin_headers,
        json={
            "name": "خدمة خاطئة",
            "day_price_cents": -100,
            "night_price_cents": 1000,
        },
    )
    assert neg_res.status_code == 422

    deactivate_res = client.patch(
        f"/services/{svc['id']}",
        headers=admin_headers,
        json={"is_active": False, "night_price_cents": 40000},
    )
    assert deactivate_res.status_code == 200
    assert deactivate_res.json()["is_active"] is False
    assert deactivate_res.json()["night_price_cents"] == 40000

    active_only = client.get("/services", headers=admin_headers).json()
    assert all(item["id"] != svc["id"] for item in active_only)

    all_services = client.get(
        "/services?include_inactive=true", headers=admin_headers
    ).json()
    assert any(item["id"] == svc["id"] for item in all_services)
