"""Guaranteed sequential voucher numbering on the settings counter."""

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import AppSetting

VOUCHER_COUNTER_KEY = "next_voucher_no"


class VoucherCounterMissing(RuntimeError):
    """Raised when the settings counter row is absent or not a number."""


def _lock_counter(db: Session) -> None:
    """Take the write lock before reading the counter so allocations serialize.

    On SQLite, BEGIN IMMEDIATE grabs the database RESERVED lock up front, so a
    second allocation waits instead of reading the same counter value.
    """
    if db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))


def allocate_voucher_no(db: Session) -> int:
    """Reserve and return the next voucher number inside the caller's transaction.

    The counter is incremented and flushed but not committed: the caller must
    commit the same transaction together with the case insert, so a failure
    while writing the case rolls the counter back too.
    """
    _lock_counter(db)

    statement = (
        select(AppSetting)
        .where(AppSetting.key == VOUCHER_COUNTER_KEY)
        .execution_options(populate_existing=True)
    )
    counter = db.execute(statement).scalar_one_or_none()
    if counter is None:
        raise VoucherCounterMissing(
            f"Settings row '{VOUCHER_COUNTER_KEY}' is missing; run `python -m app.seed`."
        )

    try:
        voucher_no = int(counter.value)
    except (TypeError, ValueError) as exc:
        raise VoucherCounterMissing(
            f"Settings row '{VOUCHER_COUNTER_KEY}' is not an integer: {counter.value!r}."
        ) from exc

    counter.value = str(voucher_no + 1)
    db.flush()
    return voucher_no
