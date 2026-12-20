"""Pytest fixtures providing an isolated SQLite database and TestClient."""

from collections.abc import Callable, Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.database as database
from app.config import settings
from app.database import Base, create_app_engine, get_db
from app.main import app
from app.models import AppSetting, Patient, ReceptionUser, Service
from app.security import hash_password


@pytest.fixture(autouse=True)
def _long_test_jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a long signing secret in tests so PyJWT does not warn about key length."""
    monkeypatch.setattr(settings, "JWT_SECRET", "test-secret-" + "k" * 40)


@pytest.fixture()
def db_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Engine, None, None]:
    """Create an isolated temporary SQLite database engine per test."""
    db_file = tmp_path / "test_receipt.db"
    test_engine = create_app_engine(f"sqlite:///{db_file}")
    test_session_local = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )

    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "SessionLocal", test_session_local)

    Base.metadata.create_all(bind=test_engine)
    try:
        yield test_engine
    finally:
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture()
def session_factory(db_engine: Engine) -> Callable[[], Session]:
    """Return a factory producing sessions bound to the isolated test database."""
    return sessionmaker(autocommit=False, autoflush=False, bind=db_engine)


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session bound to the isolated test database."""
    test_session_local = sessionmaker(
        autocommit=False, autoflush=False, bind=db_engine
    )
    session = test_session_local()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_engine: Engine) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test database."""
    test_session_local = sessionmaker(
        autocommit=False, autoflush=False, bind=db_engine
    )

    def _override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def create_user(session_factory: Callable[[], Session]) -> Callable[..., int]:
    """Insert a staff account directly into the test database."""

    def _create(
        username: str,
        password: str = "secret123",
        role: str = "reception",
        full_name: str | None = None,
        is_active: int = 1,
    ) -> int:
        session = session_factory()
        try:
            user = ReceptionUser(
                full_name=full_name or username,
                username=username,
                password_hash=hash_password(password),
                role=role,
                is_active=is_active,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            return user.id
        finally:
            session.close()

    return _create


@pytest.fixture()
def create_patient(session_factory: Callable[[], Session]) -> Callable[..., int]:
    """Insert a patient directly into the test database."""

    def _create(
        full_name: str = "مريض تجريبي",
        phone: str | None = None,
        age: int | None = None,
    ) -> int:
        session = session_factory()
        try:
            patient = Patient(full_name=full_name, phone=phone, age=age)
            session.add(patient)
            session.commit()
            session.refresh(patient)
            return patient.id
        finally:
            session.close()

    return _create


@pytest.fixture()
def create_service(session_factory: Callable[[], Session]) -> Callable[..., int]:
    """Insert a service directly into the test database."""

    def _create(
        name: str = "خدمة تجريبية",
        day_price_cents: int = 15000,
        night_price_cents: int = 20000,
        is_active: int = 1,
    ) -> int:
        session = session_factory()
        try:
            service = Service(
                name=name,
                day_price_cents=day_price_cents,
                night_price_cents=night_price_cents,
                is_active=is_active,
            )
            session.add(service)
            session.commit()
            session.refresh(service)
            return service.id
        finally:
            session.close()

    return _create


@pytest.fixture()
def set_voucher_counter(session_factory: Callable[[], Session]) -> Callable[[int], None]:
    """Set the next_voucher_no counter, creating the settings row when absent."""

    def _set(value: int) -> None:
        session = session_factory()
        try:
            counter = session.get(AppSetting, "next_voucher_no")
            if counter is None:
                session.add(AppSetting(key="next_voucher_no", value=str(value)))
            else:
                counter.value = str(value)
            session.commit()
        finally:
            session.close()

    return _set


@pytest.fixture()
def login_token(client: TestClient) -> Callable[[str, str], str]:
    """Log a user in through the API and return the bearer token."""

    def _login(username: str, password: str) -> str:
        response = client.post(
            "/auth/login",
            data={"username": username, "password": password},
        )
        assert response.status_code == 200, response.text
        return response.json()["access_token"]

    return _login


@pytest.fixture()
def admin_token(create_user: Callable[..., int], login_token: Callable[[str, str], str]) -> str:
    """Token for an admin account named 'admin'."""
    create_user("admin", "admin1234", role="admin")
    return login_token("admin", "admin1234")


@pytest.fixture()
def reception_token(create_user: Callable[..., int], login_token: Callable[[str, str], str]) -> str:
    """Token for a reception account named 'reception1'."""
    create_user("reception1", "recept1234", role="reception")
    return login_token("reception1", "recept1234")


@pytest.fixture()
def admin_headers(admin_token: str) -> dict[str, str]:
    """Authorization header for the admin account."""
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture()
def reception_headers(reception_token: str) -> dict[str, str]:
    """Authorization header for the reception account."""
    return {"Authorization": f"Bearer {reception_token}"}
