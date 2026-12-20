"""Cairo local time and the day/night period classification of a case."""

from datetime import date, datetime, time, timedelta, timezone, tzinfo
from functools import lru_cache
import logging

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import settings

logger = logging.getLogger(__name__)

DAY_PERIOD = "day"
NIGHT_PERIOD = "night"
DAY_START_HOUR = 8
NIGHT_START_HOUR = 20


@lru_cache(maxsize=1)
def cairo_timezone() -> tzinfo:
    """Return the configured local time zone, falling back to the system zone.

    zoneinfo needs IANA data, which Windows does not ship; without the optional
    `tzdata` package the lookup fails, so the machine's own local time zone is
    used instead and a warning is logged.
    """
    try:
        return ZoneInfo(settings.TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        fallback = datetime.now().astimezone().tzinfo or timezone.utc
        logger.warning(
            "Time zone data for %s is unavailable (on Windows: pip install tzdata); "
            "falling back to the system local time zone %s.",
            settings.TIMEZONE,
            fallback,
        )
        return fallback


def to_cairo(moment: datetime | None = None) -> datetime:
    """Convert a moment to local time; naive input is read as UTC."""
    if moment is None:
        return datetime.now(cairo_timezone())
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(cairo_timezone())


def period_for(moment: datetime | None = None) -> str:
    """Classify a moment as "day" (08:00-19:59) or "night" (20:00-07:59) local time."""
    hour = to_cairo(moment).hour
    return DAY_PERIOD if DAY_START_HOUR <= hour < NIGHT_START_HOUR else NIGHT_PERIOD


def local_day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """Return the UTC instants bounding a local calendar day: [start, end)."""
    zone = cairo_timezone()
    start = datetime.combine(day, time(0, 0), tzinfo=zone)
    next_start = datetime.combine(day + timedelta(days=1), time(0, 0), tzinfo=zone)
    return start.astimezone(timezone.utc), next_start.astimezone(timezone.utc)
