"""Bad habits: savings and logging a slip."""

from dataclasses import dataclass, replace
from datetime import date, datetime

from .models import Entry, Habit
from .streaks import clean_days


@dataclass(frozen=True, slots=True)
class Savings:
    money: float
    minutes: float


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
