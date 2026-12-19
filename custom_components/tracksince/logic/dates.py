"""Calendar-day helpers. Days are ``datetime.date`` values; weeks start on Monday."""

from datetime import date, timedelta


def day_key(day: date) -> str:
    """ISO ``YYYY-MM-DD`` string for a day (used for storage and display)."""
    return day.isoformat()


def parse_day(key: str) -> date:
    """Inverse of :func:`day_key`."""
    return date.fromisoformat(key)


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


def month_grid(year: int, month: int) -> list[date | None]:
    """All days of a month (``month`` is 1..12) as a Monday-first grid.

    ``None`` pads the first and last week so the length is a multiple of 7.
    """
    first = date(year, month, 1)
    next_first = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    count = (next_first - first).days
    cells: list[date | None] = [None] * first.weekday()
    cells.extend(first + timedelta(days=i) for i in range(count))
    while len(cells) % 7:
        cells.append(None)
    return cells
