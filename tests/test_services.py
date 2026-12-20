"""Phase 2 tests for the service catalogue."""

from fastapi.testclient import TestClient


def test_list_returns_active_services_only(
    client: TestClient, reception_headers, create_service
) -> None:
    """An inactive service is hidden from the public list."""
    active_id = create_service("كشف باطنة", is_active=1)
    create_service("خدمة موقوفة", is_active=0)

    response = client.get("/services", headers=reception_headers)

    assert response.status_code == 200
    ids = [service["id"] for service in response.json()]
    assert ids == [active_id]


def test_list_requires_authentication(client: TestClient) -> None:
    """Without a token the list answers 401."""
    response = client.get("/services")

    assert response.status_code == 401


def test_admin_creates_service(client: TestClient, admin_headers) -> None:
    """POST /services stores both period prices."""
    response = client.post(
        "/services",
        json={"name": "رسم قلب", "day_price_cents": 10000, "night_price_cents": 12500},
        headers=admin_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "رسم قلب"
    assert body["day_price_cents"] == 10000
    assert body["night_price_cents"] == 12500
    assert body["is_active"] is True


def test_duplicate_service_name_returns_409(
    client: TestClient, admin_headers
) -> None:
    """Service names are unique."""
    payload = {"name": "أشعة سينية", "day_price_cents": 25000}
    first = client.post("/services", json=payload, headers=admin_headers)
    second = client.post("/services", json=payload, headers=admin_headers)

    assert first.status_code == 201
    assert second.status_code == 409


def test_reception_cannot_create_or_update_services(
    client: TestClient, reception_headers, create_service
) -> None:
    """Both write endpoints are admin only."""
    service_id = create_service("كشف أطفال")

    created = client.post(
        "/services",
        json={"name": "خدمة جديدة", "day_price_cents": 1000},
        headers=reception_headers,
    )
    updated = client.patch(
        f"/services/{service_id}", json={"day_price_cents": 9999}, headers=reception_headers
    )

    assert created.status_code == 403
    assert updated.status_code == 403


def test_patch_updates_only_the_given_fields(
    client: TestClient, admin_headers, create_service
) -> None:
    """A partial update leaves the untouched fields alone."""
    service_id = create_service("كشف عظام", day_price_cents=20000, night_price_cents=25000)

    response = client.patch(
        f"/services/{service_id}",
        json={"day_price_cents": 22000},
        headers=admin_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["day_price_cents"] == 22000
    assert body["night_price_cents"] == 25000
    assert body["name"] == "كشف عظام"


def test_patch_can_deactivate_a_service(
    client: TestClient, admin_headers, create_service, reception_headers
) -> None:
    """Deactivating through PATCH removes the service from the active list."""
    service_id = create_service("كشف أنف وأذن")

    patched = client.patch(
        f"/services/{service_id}", json={"is_active": False}, headers=admin_headers
    )
    listed = client.get("/services", headers=reception_headers)

    assert patched.status_code == 200
    assert patched.json()["is_active"] is False
    assert service_id not in [service["id"] for service in listed.json()]


def test_patch_missing_service_returns_404(client: TestClient, admin_headers) -> None:
    """Patching an id that does not exist answers 404."""
    response = client.patch(
        "/services/9999", json={"day_price_cents": 100}, headers=admin_headers
    )

    assert response.status_code == 404


def test_negative_price_is_rejected(client: TestClient, admin_headers) -> None:
    """Prices are stored in cents and cannot be negative."""
    response = client.post(
        "/services",
        json={"name": "سعر سالب", "day_price_cents": -1},
        headers=admin_headers,
    )

    assert response.status_code == 422
