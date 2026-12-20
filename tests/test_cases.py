"""Tests for transactional sequential case registration and case listing."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AppSetting, Case, ReceptionUser, Service
from app.security import create_access_token
from app.services.cases import resolve_current_period


def _create_patient(client: TestClient, headers: dict[str, str], name: str = "خالد سعيد") -> int:
    res = client.post(
        "/patients",
        headers=headers,
        json={"full_name": name, "phone": "01011112222", "age": 40},
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_sequential_voucher_numbers_and_period_pricing(
    client: TestClient,
    seeded_db: Session,
    reception_headers: dict[str, str],
) -> None:
    """POST /cases issues sequential vouchers starting at 13 and resolves day/night prices."""
    patient_id = _create_patient(client, reception_headers)
    service = seeded_db.scalar(select(Service).where(Service.name == "كشف باطنة"))
    assert service is not None

    # Day shift case uses day_price_cents (15000) -> voucher 13
    day_res = client.post(
        "/cases",
        headers=reception_headers,
        json={
            "patient_id": patient_id,
            "service_id": service.id,
            "doctor_name": "د. طارق",
            "payment_method": "cash",
            "period": "day",
        },
    )
    assert day_res.status_code == 201
    day_case = day_res.json()
    assert day_case["voucher_no"] == 13
    assert day_case["service_name"] == "كشف باطنة"
    assert day_case["amount_cents"] == 15000
    assert day_case["period"] == "day"
    assert day_case["status"] == "active"
    assert day_case["patient_name"] == "خالد سعيد"

    # Night shift case uses night_price_cents (20000) -> voucher 14
    night_res = client.post(
        "/cases",
        headers=reception_headers,
        json={
            "patient_id": patient_id,
            "service_id": service.id,
            "payment_method": "card",
            "period": "night",
        },
    )
    assert night_res.status_code == 201
    night_case = night_res.json()
    assert night_case["voucher_no"] == 14
    assert night_case["amount_cents"] == 20000

    # Custom ad-hoc service without service_id -> voucher 15
    custom_res = client.post(
        "/cases",
        headers=reception_headers,
        json={
            "patient_id": patient_id,
            "service_name": "ضماد جروح",
            "amount_cents": 7500,
            "payment_method": "bank_transfer",
            "period": "day",
            "notes": "حالة طوارئ",
        },
    )
    assert custom_res.status_code == 201
    assert custom_res.json()["voucher_no"] == 15
    assert custom_res.json()["service_id"] is None

    seeded_db.expire_all()
    next_voucher = seeded_db.get(AppSetting, "next_voucher_no")
    assert next_voucher is not None
    assert next_voucher.value == "16"


def test_failed_case_creation_does_not_burn_voucher_numbers(
    client: TestClient,
    seeded_db: Session,
    reception_headers: dict[str, str],
) -> None:
    """Validation, missing references, or DB errors must leave next_voucher_no unchanged."""
    patient_id = _create_patient(client, reception_headers)

    inactive_svc = Service(
        name="خدمة متوقفة",
        day_price_cents=10000,
        night_price_cents=12000,
        is_active=0,
    )
    seeded_db.add(inactive_svc)
    seeded_db.commit()

    # Missing patient -> 404
    assert (
        client.post(
            "/cases",
            headers=reception_headers,
            json={
                "patient_id": 999999,
                "service_name": "كشف",
                "amount_cents": 10000,
                "payment_method": "cash",
                "period": "day",
            },
        ).status_code
        == 404
    )

    # Inactive service -> 400
    assert (
        client.post(
            "/cases",
            headers=reception_headers,
            json={
                "patient_id": patient_id,
                "service_id": inactive_svc.id,
                "payment_method": "cash",
                "period": "day",
            },
        ).status_code
        == 400
    )

    # Missing amount_cents for custom service -> 422
    assert (
        client.post(
            "/cases",
            headers=reception_headers,
            json={
                "patient_id": patient_id,
                "service_name": "خدمة خاصة",
                "payment_method": "cash",
            },
        ).status_code
        == 422
    )

    seeded_db.expire_all()
    next_voucher = seeded_db.get(AppSetting, "next_voucher_no")
    assert next_voucher is not None
    assert next_voucher.value == "13"


def test_rollback_on_mid_transaction_error_preserves_voucher_counter(
    client: TestClient,
    seeded_db: Session,
    reception_headers: dict[str, str],
) -> None:
    """An unexpected DB error after incrementing next_voucher_no rolls back cleanly."""
    patient_id = _create_patient(client, reception_headers)

    # Inject a duplicate voucher_no conflict after allocation by inserting voucher 13 directly.
    creator = seeded_db.scalar(
        select(ReceptionUser).where(ReceptionUser.username == "reception1")
    )
    assert creator is not None
    seeded_db.add(
        Case(
            voucher_no=13,
            patient_id=patient_id,
            service_name="حجز مسبق",
            amount_cents=5000,
            payment_method="cash",
            period="day",
            created_by=creator.id,
            status="active",
        )
    )
    seeded_db.commit()

    # Attempting to register when next_voucher_no=13 collides with unique(voucher_no) -> 500
    with TestClient(client.app, raise_server_exceptions=False) as non_raising_client:
        res = non_raising_client.post(
            "/cases",
            headers=reception_headers,
            json={
                "patient_id": patient_id,
                "service_name": "كشف سريع",
                "amount_cents": 10000,
                "payment_method": "cash",
                "period": "day",
            },
        )
        assert res.status_code == 500

    seeded_db.expire_all()
    next_voucher = seeded_db.get(AppSetting, "next_voucher_no")
    assert next_voucher is not None
    assert next_voucher.value == "13"


def test_concurrent_case_creation_produces_unique_sequential_vouchers(
    client: TestClient,
    seeded_db: Session,
    reception_user: ReceptionUser,
) -> None:
    """Concurrent POST /cases requests serialize cleanly with zero gaps or duplicates."""
    token = create_access_token(subject=reception_user.id, role=reception_user.role)
    headers = {"Authorization": f"Bearer {token}"}
    patient_id = _create_patient(client, headers, name="مريض متزامن")
    service = seeded_db.scalar(select(Service).where(Service.name == "رسم قلب"))
    assert service is not None

    def _submit_one(index: int) -> int:
        res = client.post(
            "/cases",
            headers=headers,
            json={
                "patient_id": patient_id,
                "service_id": service.id,
                "payment_method": "cash",
                "period": "day",
                "notes": f"concurrent-{index}",
            },
        )
        assert res.status_code == 201, res.text
        return res.json()["voucher_no"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        voucher_numbers = list(pool.map(_submit_one, range(12)))

    assert sorted(voucher_numbers) == list(range(13, 25))
    seeded_db.expire_all()
    next_voucher = seeded_db.get(AppSetting, "next_voucher_no")
    assert next_voucher is not None
    assert next_voucher.value == "25"


def test_list_and_get_cases_with_filters(
    client: TestClient,
    seeded_db: Session,
    reception_headers: dict[str, str],
) -> None:
    """GET /cases filters by period, payment_method, voucher_no, and search query."""
    p1 = _create_patient(client, reception_headers, name="علي إبراهيم")
    p2 = _create_patient(client, reception_headers, name="منى عادل")

    c1 = client.post(
        "/cases",
        headers=reception_headers,
        json={
            "patient_id": p1,
            "service_name": "كشف عظام",
            "amount_cents": 20000,
            "payment_method": "cash",
            "period": "day",
            "doctor_name": "د. كريم",
        },
    ).json()
    c2 = client.post(
        "/cases",
        headers=reception_headers,
        json={
            "patient_id": p2,
            "service_name": "أشعة سينية",
            "amount_cents": 30000,
            "payment_method": "insurance",
            "period": "night",
            "doctor_name": "د. نادر",
        },
    ).json()

    by_period = client.get("/cases?period=night", headers=reception_headers).json()
    assert [c["id"] for c in by_period] == [c2["id"]]

    by_voucher = client.get(
        f"/cases?voucher_no={c1['voucher_no']}", headers=reception_headers
    ).json()
    assert [c["id"] for c in by_voucher] == [c1["id"]]

    by_query = client.get("/cases?q=منى", headers=reception_headers).json()
    assert [c["id"] for c in by_query] == [c2["id"]]

    detail = client.get(f"/cases/{c1['id']}", headers=reception_headers)
    assert detail.status_code == 200
    assert detail.json()["voucher_no"] == c1["voucher_no"]

    assert client.get("/cases/999999", headers=reception_headers).status_code == 404


def test_resolve_current_period_boundaries() -> None:
    """Hospital shift period resolves day for 08:00-19:59 and night otherwise."""
    # UTC+2 (Africa/Cairo): 06:00 UTC == 08:00 Cairo (day), 18:00 UTC == 20:00 Cairo (night)
    assert (
        resolve_current_period(datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc))
        == "day"
    )
    assert (
        resolve_current_period(datetime(2026, 12, 20, 17, 59, tzinfo=timezone.utc))
        == "day"
    )
    assert (
        resolve_current_period(datetime(2026, 12, 20, 18, 0, tzinfo=timezone.utc))
        == "night"
    )
    assert (
        resolve_current_period(datetime(2026, 12, 20, 5, 59, tzinfo=timezone.utc))
        == "night"
    )
