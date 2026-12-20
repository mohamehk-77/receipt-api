"""Idempotent database seed script: run with `python -m app.seed`."""

import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.models import AppSetting, ReceptionUser, Service
from app.security import hash_password

DEFAULT_SERVICES: list[tuple[str, int, int]] = [
    ("كشف باطنة", 15000, 20000),
    ("كشف أطفال", 15000, 20000),
    ("كشف عظام", 20000, 25000),
    ("رسم قلب", 10000, 12500),
    ("أشعة سينية", 25000, 30000),
]


def seed_database(db: Session) -> bool:
    """Insert initial admin user, services, and settings if missing.

    Returns True if the admin user was newly created, False if it already existed.
    """
    admin_created = False

    existing_admin = db.scalar(
        select(ReceptionUser).where(ReceptionUser.username == "admin")
    )
    if existing_admin is None:
        raw_password = os.environ.get("ADMIN_PASSWORD") or "admin1234"
        admin_user = ReceptionUser(
            full_name="مدير النظام",
            username="admin",
            password_hash=hash_password(raw_password),
            role="admin",
            is_active=1,
        )
        db.add(admin_user)
        admin_created = True
        print(f"Created admin user 'admin' with password: {raw_password}")

    for name, day_price_cents, night_price_cents in DEFAULT_SERVICES:
        existing_service = db.scalar(
            select(Service).where(Service.name == name)
        )
        if existing_service is None:
            db.add(
                Service(
                    name=name,
                    day_price_cents=day_price_cents,
                    night_price_cents=night_price_cents,
                    is_active=1,
                )
            )

    default_settings: dict[str, str] = {
        "next_voucher_no": "13",
        "hospital_name": settings.HOSPITAL_NAME,
        "schema_version": "1",
    }
    for key, value in default_settings.items():
        existing_setting = db.get(AppSetting, key)
        if existing_setting is None:
            db.add(AppSetting(key=key, value=value))

    db.commit()
    return admin_created


def main() -> None:
    """Create tables if needed and run the idempotent seed routine."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
