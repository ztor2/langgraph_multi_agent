from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo, available_timezones


def get_utc_now() -> datetime:
    """Get current UTC time with timezone information"""
    return datetime.now(timezone.utc)


def convert_to_timezone(dt: datetime, tz_name: str = "UTC") -> datetime:
    """Convert a datetime to the specified timezone

    Args:
        dt: The datetime to convert (must be timezone-aware)
        tz_name: The timezone name (e.g., 'UTC', 'Asia/Seoul', 'America/New_York')

    Returns:
        The datetime converted to the specified timezone

    Raises:
        ValueError: If the datetime is not timezone-aware
    """
    if dt.tzinfo is None:
        raise ValueError("Datetime must be timezone-aware")

    return dt.astimezone(ZoneInfo(tz_name))


def ensure_timezone_aware(dt: datetime) -> datetime:
    """Ensure a datetime is timezone-aware

    Args:
        dt: The datetime to check

    Returns:
        The datetime with UTC timezone if it wasn't timezone-aware

    Note:
        This automatically adds UTC timezone if the datetime is naive
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def get_available_timezones() -> list[str]:
    """Get a list of all available timezones

    Returns:
        Sorted list of available timezone names
    """
    return sorted(available_timezones())


def format_datetime(dt: datetime, tz_name: Optional[str] = None, fmt: str = "%Y-%m-%d %H:%M:%S %Z") -> str:
    """Format a datetime in a specific timezone

    Args:
        dt: The datetime to format
        tz_name: Target timezone name (or None to use the datetime's timezone)
        fmt: The format string (default: "%Y-%m-%d %H:%M:%S %Z")

    Returns:
        Formatted datetime string
    """
    if tz_name:
        dt = convert_to_timezone(dt, tz_name)
    return dt.strftime(fmt)
