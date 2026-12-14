from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def tz() -> ZoneInfo:
    return ZoneInfo(get_settings().APP_TIMEZONE)


def local_today() -> date:
    return datetime.now(tz()).date()


def day_bounds_utc(d: date) -> tuple[datetime, datetime]:
    """[start, end) of a local calendar day, as naive UTC (the storage format)."""
    start = datetime.combine(d, time.min, tzinfo=tz()).astimezone(timezone.utc).replace(tzinfo=None)
    return start, start + timedelta(days=1)


def month_bounds_utc(year: int, month: int) -> tuple[datetime, datetime]:
    first = date(year, month, 1)
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    return day_bounds_utc(first)[0], day_bounds_utc(nxt)[0]


def to_local(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).astimezone(tz())
