"""Phase 2 tests for the Cairo day/night period helper."""

from datetime import date, datetime, timezone

import pytest

from app.services.periods import (
    DAY_PERIOD,
    NIGHT_PERIOD,
    local_day_bounds_utc,
    period_for,
    to_cairo,
)

# Cairo is UTC+2 in winter, so these UTC instants map to the listed local times.
WINTER_CASES = [
    (datetime(2026, 1, 15, 5, 59, tzinfo=timezone.utc), NIGHT_PERIOD),   # 07:59 local
    (datetime(2026, 1, 15, 6, 0, tzinfo=timezone.utc), DAY_PERIOD),      # 08:00 local
    (datetime(2026, 1, 15, 9, 30, tzinfo=timezone.utc), DAY_PERIOD),     # 11:30 local
    (datetime(2026, 1, 15, 17, 59, tzinfo=timezone.utc), DAY_PERIOD),    # 19:59 local
    (datetime(2026, 1, 15, 18, 0, tzinfo=timezone.utc), NIGHT_PERIOD),   # 20:00 local
    (datetime(2026, 1, 15, 23, 30, tzinfo=timezone.utc), NIGHT_PERIOD),  # 01:30 local
]


@pytest.mark.parametrize(("moment", "expected"), WINTER_CASES)
def test_period_boundaries(moment: datetime, expected: str) -> None:
    """Day runs 08:00-19:59 local time and night runs 20:00-07:59."""
    assert period_for(moment) == expected


def test_naive_datetime_is_read_as_utc() -> None:
    """A datetime without a zone is treated as UTC before conversion."""
    assert period_for(datetime(2026, 1, 15, 6, 0)) == DAY_PERIOD


def test_to_cairo_returns_local_wall_clock() -> None:
    """UTC 06:00 in winter is 08:00 in Cairo."""
    local = to_cairo(datetime(2026, 1, 15, 6, 0, tzinfo=timezone.utc))

    assert (local.hour, local.minute) == (8, 0)


def test_local_day_bounds_convert_to_utc() -> None:
    """A winter local day starts at 22:00 UTC the evening before."""
    start, end = local_day_bounds_utc(date(2026, 1, 15))

    assert start == datetime(2026, 1, 14, 22, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 1, 15, 22, 0, tzinfo=timezone.utc)
