"""Phase 2 tests for patient registration and name search."""

from fastapi.testclient import TestClient


def test_any_authenticated_user_can_register_a_patient(
    client: TestClient, reception_headers
) -> None:
    """Reception staff register patients without admin rights."""
    response = client.post(
        "/patients",
        json={"full_name": "أحمد علي", "phone": "01000000000", "age": 34},
        headers=reception_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["full_name"] == "أحمد علي"
    assert body["age"] == 34
    assert body["id"] > 0


def test_patient_requires_authentication(client: TestClient) -> None:
    """Without a token, patient creation answers 401."""
    response = client.post("/patients", json={"full_name": "No Token"})

    assert response.status_code == 401


def test_patient_name_is_required(client: TestClient, reception_headers) -> None:
    """An empty name is rejected by validation."""
    response = client.post(
        "/patients", json={"full_name": ""}, headers=reception_headers
    )

    assert response.status_code == 422


def test_search_matches_partial_name_case_insensitively(
    client: TestClient, reception_headers
) -> None:
    """A lowercase fragment finds a mixed-case name."""
    for name in ["Ahmed Ali", "Ahmed Hassan", "Mona Samir"]:
        client.post("/patients", json={"full_name": name}, headers=reception_headers)

    response = client.get("/patients", params={"q": "ahmed"}, headers=reception_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["full_name"] for item in body["items"]] == ["Ahmed Ali", "Ahmed Hassan"]


def test_search_is_literal_for_wildcards(client: TestClient, reception_headers) -> None:
    """A percent sign in the search term is matched literally, not as a wildcard."""
    client.post("/patients", json={"full_name": "Ali 100%"}, headers=reception_headers)
    client.post("/patients", json={"full_name": "Ali 100x"}, headers=reception_headers)

    response = client.get("/patients", params={"q": "100%"}, headers=reception_headers)

    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_patients_are_paginated_and_ordered_by_id(
    client: TestClient, reception_headers
) -> None:
    """Pages are stable and ordered by id."""
    for index in range(5):
        client.post(
            "/patients",
            json={"full_name": f"Patient {index}"},
            headers=reception_headers,
        )

    first = client.get(
        "/patients", params={"page": 1, "size": 2}, headers=reception_headers
    ).json()
    second = client.get(
        "/patients", params={"page": 2, "size": 2}, headers=reception_headers
    ).json()

    assert first["total"] == 5
    assert [item["id"] for item in first["items"]] == [1, 2]
    assert [item["id"] for item in second["items"]] == [3, 4]
    assert first["page"] == 1 and second["page"] == 2


def test_page_size_above_one_hundred_is_rejected(
    client: TestClient, reception_headers
) -> None:
    """size=101 fails validation."""
    response = client.get(
        "/patients", params={"size": 101}, headers=reception_headers
    )

    assert response.status_code == 422
