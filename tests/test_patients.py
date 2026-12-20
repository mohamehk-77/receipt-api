"""Tests for patient directory CRUD and search endpoints."""

from fastapi.testclient import TestClient


def test_patients_require_authentication(client: TestClient) -> None:
    """Unauthenticated requests to /patients return 401."""
    assert client.get("/patients").status_code == 401
    assert client.post("/patients", json={"full_name": "أحمد علي"}).status_code == 401


def test_patient_crud_and_search(
    client: TestClient, reception_headers: dict[str, str]
) -> None:
    """Staff can create, search by name or phone, retrieve, and update patients."""
    p1 = client.post(
        "/patients",
        headers=reception_headers,
        json={"full_name": "أحمد محمود", "phone": "01012345678", "age": 34},
    )
    assert p1.status_code == 201
    p1_data = p1.json()
    assert p1_data["full_name"] == "أحمد محمود"
    assert p1_data["age"] == 34

    p2 = client.post(
        "/patients",
        headers=reception_headers,
        json={"full_name": "فاطمة حسن", "phone": "01198765432", "age": 28},
    )
    assert p2.status_code == 201

    by_name = client.get("/patients?q=فاطمة", headers=reception_headers)
    assert by_name.status_code == 200
    assert [p["id"] for p in by_name.json()] == [p2.json()["id"]]

    by_phone = client.get("/patients?q=0101234", headers=reception_headers)
    assert by_phone.status_code == 200
    assert [p["id"] for p in by_phone.json()] == [p1_data["id"]]

    patch_res = client.patch(
        f"/patients/{p1_data['id']}",
        headers=reception_headers,
        json={"phone": "01000000000", "age": 35},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["phone"] == "01000000000"
    assert patch_res.json()["age"] == 35

    get_res = client.get(f"/patients/{p1_data['id']}", headers=reception_headers)
    assert get_res.status_code == 200
    assert get_res.json()["age"] == 35


def test_patient_validation_and_not_found(
    client: TestClient, reception_headers: dict[str, str]
) -> None:
    """Invalid age or blank name returns 422; unknown patient returns 404."""
    bad_age = client.post(
        "/patients",
        headers=reception_headers,
        json={"full_name": "مريض", "age": 150},
    )
    assert bad_age.status_code == 422

    blank_name = client.post(
        "/patients",
        headers=reception_headers,
        json={"full_name": "   "},
    )
    assert blank_name.status_code == 422

    missing = client.get("/patients/99999", headers=reception_headers)
    assert missing.status_code == 404
