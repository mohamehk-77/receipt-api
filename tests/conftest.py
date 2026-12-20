"""Pytest fixtures providing an isolated SQLite database and TestClient."""

from collections.abc import Generator
import os
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "test-secret-for-pytest-only")

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.database as database
from app.database import Base, create_app_engine, get_db
from app.main import app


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
