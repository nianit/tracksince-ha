"""Bad habits: precise time since the last slip, savings, and logging a slip."""

from dataclasses import dataclass, replace
from datetime import date, datetime, time, tzinfo

from .dates import add_days
from .models import Entry, Habit
from .schedule import slip_days
from .streaks import clean_days

# Built-in slip triggers; the integration lets users add their own.
BUILT_IN_TRIGGERS: tuple[str, ...] = (
    "Stress",
    "Boredom",
    "Social",
    "Tired",
    "Craving",
    "Celebration",
)


@dataclass(frozen=True, slots=True)
class Duration:
    days: int
    hours: int
    minutes: int


@dataclass(frozen=True, slots=True)
class Savings:
    money: float
    minutes: float


def _midnight(day: date, tz: tzinfo | None) -> datetime:
    return datetime.combine(day, time(), tzinfo=tz)


def _localise(moment: datetime, tz: tzinfo | None) -> datetime:
    """Make ``moment`` comparable with midnights built in ``tz`` (naive when ``tz`` is None)."""
    if tz is None:
        return moment.replace(tzinfo=None)
    return moment.astimezone(tz) if moment.tzinfo else moment.replace(tzinfo=tz)


def last_slip_at(h: Habit, tz: tzinfo | None = None) -> datetime:
    """When the current clean run began.

    The latest slip's ``at``; a slip without ``at`` counts from midnight after that day; with no
    slips (or when start is later), midnight at the start of ``start``. Midnights are built in
    ``tz`` (naive when None).
    """
    last = _midnight(h.start, tz)
    for day in slip_days(h):
        at = h.entries[day].at
        candidate = _localise(at, tz) if at else _midnight(add_days(day, 1), tz)
        if candidate > last:
            last = candidate
    return last


def clean_duration(h: Habit, now: datetime) -> Duration:
    """Time since :func:`last_slip_at`, never negative. Uses ``now``'s time zone."""
    since = last_slip_at(h, now.tzinfo)
    total_minutes = max(0, int((now - since).total_seconds() // 60))
    return Duration(
        days=total_minutes // 1440,
        hours=(total_minutes % 1440) // 60,
        minutes=total_minutes % 60,
    )


def savings(h: Habit, today: date) -> Savings:
    """Money and time not spent: clean days times the per-day cost and minutes."""
    days = clean_days(h, today)
    return Savings(
        money=days * (h.cost_per_day or 0),
        minutes=days * (h.minutes_per_day or 0),
    )


def log_slip(
    h: Habit,
    day: date,
    now: datetime,
    trigger: str | None = None,
    note: str | None = None,
) -> Habit:
    """Log a slip on a day with an optional trigger and note.

    ``at`` is stamped (with ``now``) only when the day is today. Replaces any existing entry for
    that day. Trigger and note are trimmed and omitted when empty.
    """
    at = now if day == now.date() else None
    entry = Entry(
        at=at,
        trigger=(trigger or "").strip() or None,
        note=(note or "").strip() or None,
    )
    return replace(h, entries={**h.entries, day: entry})
