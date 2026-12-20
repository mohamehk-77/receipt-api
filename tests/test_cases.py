"""Phase 2 tests for case registration, vouchers and case lookup."""

from datetime import date, datetime, timezone
import threading

from fastapi.testclient import TestClient

from app.models import Case


def _insert_case(
    session_factory,
    patient_id: int,
    user_id: int,
    voucher_no: int,
    created_at: datetime,
    *,
    status: str = "active",
    amount_cents: int = 15000,
) -> int:
    """Insert a case row directly, to control created_at and status in tests."""
    session = session_factory()
    try:
        case = Case(
            voucher_no=voucher_no,
            patient_id=patient_id,
            doctor_name="د. تجريبي",
            service_id=None,
            service_name="خدمة مباشرة",
            amount_cents=amount_cents,
            payment_method="cash",
            notes=None,
            period="day",
            created_by=user_id,
            created_at=created_at.isoformat(),
            status=status,
        )
        session.add(case)
        session.commit()
        session.refresh(case)
        return case.id
    finally:
        session.close()


def test_create_case_returns_voucher_and_snapshot(
    client: TestClient,
    reception_headers,
    reception_token,
    create_patient,
    create_service,
    set_voucher_counter,
    session_factory,
    monkeypatch,
) -> None:
    """The first case gets voucher 13 with the service name snapshotted."""
    monkeypatch.setattr("app.routers.cases.period_for", lambda: "night")
    set_voucher_counter(13)
    patient_id = create_patient("أحمد علي")
    service_id = create_service("كشف باطنة", day_price_cents=15000, night_price_cents=20000)

    response = client.post(
        "/cases",
        json={
            "patient_id": patient_id,
            "doctor_name": "د. محمود",
            "service_id": service_id,
            "amount": 150.75,
            "payment_method": "cash",
            "notes": "حالة أولى",
        },
        headers=reception_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["voucher_no"] == 13
    assert body["patient_id"] == patient_id
    assert body["patient_name"] == "أحمد علي"
    assert body["service_name"] == "كشف باطنة"
    assert body["amount_cents"] == 15075
    assert body["amount"] == "150.75"
    assert body["payment_method"] == "cash"
    assert body["period"] == "night"
    assert body["status"] == "active"
    assert body["created_by"] > 0
    assert body["created_at"]


def test_second_case_gets_the_next_voucher(
    client: TestClient, reception_headers, create_patient, set_voucher_counter
) -> None:
    """Voucher numbers run 13, then 14, without gaps."""
    set_voucher_counter(13)
    patient_id = create_patient()

    first = client.post(
        "/cases",
        json={"patient_id": patient_id, "amount": 100, "payment_method": "cash"},
        headers=reception_headers,
    )
    second = client.post(
        "/cases",
        json={"patient_id": patient_id, "amount": 100, "payment_method": "card"},
        headers=reception_headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert (first.json()["voucher_no"], second.json()["voucher_no"]) == (13, 14)


def test_service_name_is_snapshotted(
    client: TestClient,
    reception_headers,
    admin_headers,
    create_patient,
    create_service,
    set_voucher_counter,
) -> None:
    """Renaming the service later does not rewrite an issued case."""
    set_voucher_counter(13)
    patient_id = create_patient()
    service_id = create_service("كشف قديم")

    created = client.post(
        "/cases",
        json={
            "patient_id": patient_id,
            "service_id": service_id,
            "amount": 100,
            "payment_method": "cash",
        },
        headers=reception_headers,
    )
    client.patch(
        f"/services/{service_id}", json={"name": "كشف جديد"}, headers=admin_headers
    )
    fetched = client.get(
        f"/cases/{created.json()['id']}", headers=reception_headers
    )

    assert fetched.status_code == 200
    assert fetched.json()["service_name"] == "كشف قديم"


def test_amounts_must_be_positive_with_two_decimals(
    client: TestClient, reception_headers, create_patient, set_voucher_counter
) -> None:
    """0, -5 and 12.345 are all rejected with 422."""
    set_voucher_counter(13)
    patient_id = create_patient()

    for amount in (0, -5, 12.345):
        response = client.post(
            "/cases",
            json={
                "patient_id": patient_id,
                "amount": amount,
                "payment_method": "cash",
            },
            headers=reception_headers,
        )
        assert response.status_code == 422, (amount, response.text)


def test_unknown_patient_returns_422(
    client: TestClient, reception_headers, set_voucher_counter
) -> None:
    """A patient_id that does not exist is a validation error, not a server error."""
    set_voucher_counter(13)

    response = client.post(
        "/cases",
        json={"patient_id": 9999, "amount": 100, "payment_method": "cash"},
        headers=reception_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "patient_id"]


def test_unknown_service_returns_422(
    client: TestClient, reception_headers, create_patient, set_voucher_counter
) -> None:
    """A service_id that does not exist is a validation error too."""
    set_voucher_counter(13)
    patient_id = create_patient()

    response = client.post(
        "/cases",
        json={
            "patient_id": patient_id,
            "service_id": 9999,
            "amount": 100,
            "payment_method": "cash",
        },
        headers=reception_headers,
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "service_id"]


def test_unknown_payment_method_returns_422(
    client: TestClient, reception_headers, create_patient, set_voucher_counter
) -> None:
    """Only cash, card, bank_transfer and insurance are accepted."""
    set_voucher_counter(13)
    patient_id = create_patient()

    response = client.post(
        "/cases",
        json={"patient_id": patient_id, "amount": 100, "payment_method": "cheque"},
        headers=reception_headers,
    )

    assert response.status_code == 422


def test_case_creation_requires_authentication(client: TestClient) -> None:
    """Without a token the endpoint answers 401."""
    response = client.post(
        "/cases",
        json={"patient_id": 1, "amount": 100, "payment_method": "cash"},
    )

    assert response.status_code == 401


def test_missing_voucher_counter_returns_a_clear_error(
    client: TestClient, reception_headers, create_patient
) -> None:
    """A database without the counter row refuses to guess a voucher number."""
    patient_id = create_patient()

    response = client.post(
        "/cases",
        json={"patient_id": patient_id, "amount": 100, "payment_method": "cash"},
        headers=reception_headers,
    )

    assert response.status_code == 500
    assert "next_voucher_no" in response.json()["detail"]


def test_list_filters_by_local_day(
    client: TestClient,
    reception_headers,
    create_patient,
    create_user,
    session_factory,
) -> None:
    """Only cases created inside the local calendar day are returned."""
    patient_id = create_patient("مريض اليوم")
    user_id = create_user("dataentry", role="reception")
    inside = _insert_case(
        session_factory,
        patient_id,
        user_id,
        21,
        datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc),
    )
    outside = _insert_case(
        session_factory,
        patient_id,
        user_id,
        22,
        datetime(2026, 1, 16, 10, 0, tzinfo=timezone.utc),
    )

    response = client.get(
        "/cases", params={"date": date(2026, 1, 15).isoformat()}, headers=reception_headers
    )

    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert ids == [inside]
    assert outside not in ids


def test_list_filters_by_status(
    client: TestClient,
    reception_headers,
    create_patient,
    create_user,
    session_factory,
) -> None:
    """status=void returns only voided cases."""
    patient_id = create_patient()
    user_id = create_user("dataentry", role="reception")
    _insert_case(
        session_factory, patient_id, user_id, 21,
        datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc),
    )
    void_id = _insert_case(
        session_factory, patient_id, user_id, 22,
        datetime(2026, 1, 15, 11, 0, tzinfo=timezone.utc), status="void",
    )

    response = client.get(
        "/cases", params={"status": "void"}, headers=reception_headers
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [void_id]


def test_list_searches_by_voucher_number_and_patient_name(
    client: TestClient,
    reception_headers,
    create_patient,
    create_user,
    session_factory,
) -> None:
    """q matches either the voucher number or part of the patient name."""
    first_patient = create_patient("منى سمير")
    second_patient = create_patient("Ahmed Ali")
    user_id = create_user("dataentry", role="reception")
    first_id = _insert_case(
        session_factory, first_patient, user_id, 21,
        datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc),
    )
    _insert_case(
        session_factory, second_patient, user_id, 22,
        datetime(2026, 1, 15, 11, 0, tzinfo=timezone.utc),
    )

    by_voucher = client.get("/cases", params={"q": "21"}, headers=reception_headers)
    by_name = client.get("/cases", params={"q": "ahmed"}, headers=reception_headers)

    assert [item["id"] for item in by_voucher.json()["items"]] == [first_id]
    assert [item["patient_name"] for item in by_name.json()["items"]] == ["Ahmed Ali"]


def test_list_is_newest_first_and_paginated(
    client: TestClient,
    reception_headers,
    create_patient,
    create_user,
    session_factory,
) -> None:
    """Cases come back newest first, and size/page slice the result."""
    patient_id = create_patient()
    user_id = create_user("dataentry", role="reception")
    older = _insert_case(
        session_factory, patient_id, user_id, 21,
        datetime(2026, 1, 15, 9, 0, tzinfo=timezone.utc),
    )
    newer = _insert_case(
        session_factory, patient_id, user_id, 22,
        datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc),
    )

    page_one = client.get(
        "/cases", params={"page": 1, "size": 1}, headers=reception_headers
    ).json()
    page_two = client.get(
        "/cases", params={"page": 2, "size": 1}, headers=reception_headers
    ).json()

    assert [item["id"] for item in page_one["items"]] == [newer]
    assert [item["id"] for item in page_two["items"]] == [older]
    assert page_one["total"] == 2


def test_page_size_above_one_hundred_is_rejected(
    client: TestClient, reception_headers
) -> None:
    """size=101 fails validation."""
    response = client.get("/cases", params={"size": 101}, headers=reception_headers)

    assert response.status_code == 422


def test_get_case_returns_the_voucher(
    client: TestClient, reception_headers, create_patient, set_voucher_counter
) -> None:
    """GET /cases/{id} returns the stored case with its voucher number."""
    set_voucher_counter(13)
    patient_id = create_patient("سلمى فؤاد")
    created = client.post(
        "/cases",
        json={"patient_id": patient_id, "amount": 250, "payment_method": "insurance"},
        headers=reception_headers,
    ).json()

    response = client.get(f"/cases/{created['id']}", headers=reception_headers)

    assert response.status_code == 200
    assert response.json()["voucher_no"] == 13
    assert response.json()["patient_name"] == "سلمى فؤاد"


def test_get_missing_case_returns_404(client: TestClient, reception_headers) -> None:
    """An id that does not exist answers 404."""
    response = client.get("/cases/9999", headers=reception_headers)

    assert response.status_code == 404


def test_twenty_concurrent_cases_get_twenty_distinct_vouchers(
    client: TestClient,
    reception_headers,
    admin_headers,
    set_voucher_counter,
) -> None:
    """Twenty simultaneous registrations produce 13..32 with no duplicate or gap."""
    set_voucher_counter(13)
    patient = client.post(
        "/patients", json={"full_name": "مريض التزامن"}, headers=admin_headers
    ).json()
    service = client.post(
        "/services",
        json={"name": "خدمة التزامن", "day_price_cents": 5000},
        headers=admin_headers,
    ).json()

    payload = {
        "patient_id": patient["id"],
        "service_id": service["id"],
        "amount": 50,
        "payment_method": "cash",
    }
    statuses: list[int] = []
    voucher_numbers: list[int] = []
    errors: list[str] = []
    lock = threading.Lock()

    def register_case() -> None:
        try:
            response = client.post("/cases", json=payload, headers=reception_headers)
        except Exception as exc:  # noqa: BLE001 - collected and asserted below
            with lock:
                errors.append(repr(exc))
            return
        with lock:
            statuses.append(response.status_code)
            if response.status_code == 201:
                voucher_numbers.append(response.json()["voucher_no"])
            else:
                errors.append(response.text)

    threads = [threading.Thread(target=register_case) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert errors == []
    assert statuses == [201] * 20
    assert sorted(voucher_numbers) == list(range(13, 33))


def test_duplicate_voucher_number_is_retried_once(
    client: TestClient,
    reception_headers,
    create_patient,
    create_user,
    set_voucher_counter,
    session_factory,
    monkeypatch,
) -> None:
    """A voucher collision is retried once with the next number, then succeeds."""
    set_voucher_counter(13)
    patient_id = create_patient()
    user_id = create_user("dataentry", role="reception")
    _insert_case(
        session_factory, patient_id, user_id, 13,
        datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc),
    )

    allocated = iter([13, 14])
    monkeypatch.setattr(
        "app.routers.cases.allocate_voucher_no", lambda _db: next(allocated)
    )

    response = client.post(
        "/cases",
        json={"patient_id": patient_id, "amount": 100, "payment_method": "cash"},
        headers=reception_headers,
    )

    assert response.status_code == 201
    assert response.json()["voucher_no"] == 14
