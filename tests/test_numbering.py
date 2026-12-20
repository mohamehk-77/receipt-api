"""Phase 2 tests for the guaranteed sequential voucher counter."""

import pytest

from app.models import AppSetting
from app.services.numbering import (
    VOUCHER_COUNTER_KEY,
    VoucherCounterMissing,
    allocate_voucher_no,
)


def test_allocations_are_sequential(db_session, set_voucher_counter) -> None:
    """Each committed allocation returns the next number and advances the counter."""
    set_voucher_counter(13)

    first = allocate_voucher_no(db_session)
    db_session.commit()
    second = allocate_voucher_no(db_session)
    db_session.commit()

    assert (first, second) == (13, 14)
    assert db_session.get(AppSetting, VOUCHER_COUNTER_KEY).value == "15"


def test_allocation_rolls_back_with_the_transaction(
    db_session, set_voucher_counter
) -> None:
    """A rolled-back allocation leaves the counter untouched, as the same transaction."""
    set_voucher_counter(13)

    assert allocate_voucher_no(db_session) == 13
    db_session.rollback()

    assert allocate_voucher_no(db_session) == 13
    db_session.commit()


def test_missing_counter_raises(db_session) -> None:
    """Without the settings row the allocation fails loudly instead of guessing."""
    with pytest.raises(VoucherCounterMissing):
        allocate_voucher_no(db_session)


def test_non_numeric_counter_raises(db_session, session_factory) -> None:
    """A corrupt counter value is reported, not silently replaced."""
    session = session_factory()
    try:
        session.add(AppSetting(key=VOUCHER_COUNTER_KEY, value="abc"))
        session.commit()
    finally:
        session.close()

    with pytest.raises(VoucherCounterMissing):
        allocate_voucher_no(db_session)
