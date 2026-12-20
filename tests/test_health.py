"""Phase 1 tests for health endpoint, schema creation, PRAGMAs, and seeding."""

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AppSetting, ReceptionUser, Service
from app.seed import seed_database


def test_health_returns_ok(client: TestClient) -> None:
    """GET /health returns 200 with connected database status."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_all_five_tables_exist_after_create_all(db_engine: Engine) -> None:
    """Schema creation produces the exact five required tables."""
    inspector = inspect(db_engine)
    table_names = set(inspector.get_table_names())
    expected_tables = {
        "reception_users",
        "patients",
        "services",
        "cases",
        "settings",
    }
    assert table_names == expected_tables


def test_sqlite_foreign_keys_enabled(db_session: Session) -> None:
    """SQLite PRAGMA foreign_keys is enabled on every connection."""
    fk_status = db_session.execute(text("PRAGMA foreign_keys")).scalar_one()
    assert fk_status == 1


def test_seed_is_idempotent_and_sets_defaults(db_session: Session) -> None:
    """Seed creates admin, 5 services, and settings once without duplicating."""
    first_created = seed_database(db_session)
    second_created = seed_database(db_session)

    assert first_created is True
    assert second_created is False

    users = db_session.scalars(select(ReceptionUser)).all()
    assert len(users) == 1
    assert users[0].username == "admin"
    assert users[0].role == "admin"
    assert users[0].password_hash.startswith("pbkdf2_sha256$")

    services = db_session.scalars(select(Service)).all()
    assert len(services) == 5

    next_voucher = db_session.get(AppSetting, "next_voucher_no")
    hospital_name = db_session.get(AppSetting, "hospital_name")
    schema_version = db_session.get(AppSetting, "schema_version")
    assert next_voucher is not None and next_voucher.value == "13"
    assert hospital_name is not None and hospital_name.value == "مستشفى راضى التخصصى"
    assert schema_version is not None and schema_version.value == "1"


def test_settings_requires_jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Application refuses to initialize Settings when JWT_SECRET is missing."""
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
