"""Calendar-day helpers. Days are ``datetime.date`` values; weeks start on Monday."""

from datetime import date, timedelta


def day_key(day: date) -> str:
    """ISO ``YYYY-MM-DD`` string for a day (used for storage and display)."""
    return day.isoformat()


def add_days(day: date, n: int) -> date:
    return day + timedelta(days=n)


def days_between(a: date, b: date) -> int:
    """Signed number of calendar days from ``a`` to ``b``."""
    return (b - a).days


def weekday_index(day: date) -> int:
    """0 = Monday ... 6 = Sunday."""
    return day.weekday()


def week_start(day: date) -> date:
    """The Monday of the week containing ``day``."""
    return day - timedelta(days=day.weekday())
