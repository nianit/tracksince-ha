"""One-tap actions on a single day, composed from the primitive mutations.

Buttons, the to-do list and (later) the actions all log through these functions, so "done today"
means the same everywhere. Every function returns the *same object* when nothing changes.
"""

from dataclasses import replace
from datetime import date, datetime

from .badhabits import log_slip
from .models import Habit
from .schedule import (
    add_value,
    is_done,
    is_numeric,
    is_skip,
    is_slip,
    set_value,
    toggle_day,
    toggle_skip,
)


def mark_done(h: Habit, day: date, now: datetime) -> Habit:
    """Good habit: make the day done. Does nothing when it already is.

    A numeric habit gets its full target; a rest day is replaced by the done entry.
    """
    if is_done(h, day):
        return h
    if is_numeric(h):
        return set_value(h, day, h.target or 1, now)
    cleared = replace(h, entries={d: e for d, e in h.entries.items() if d != day})
    return toggle_day(cleared, day, now)


def mark_rest(h: Habit, day: date) -> Habit:
    """Good habit: make the day a rest day (replaces a done entry); no-op if it already is."""
    return h if is_skip(h, day) else toggle_skip(h, day)


def mark_slip(h: Habit, day: date, now: datetime) -> Habit:
    """Bad habit: log a slip. Does nothing when the day already has one (keeps trigger and note)."""
    return h if is_slip(h, day) else log_slip(h, day, now)


def add_one(h: Habit, day: date, now: datetime) -> Habit:
    """Numeric habit: add one to the day's amount. Other habits are unchanged."""
    return add_value(h, day, 1, now) if is_numeric(h) else h


def undo_day(h: Habit, day: date, now: datetime) -> Habit:
    """Remove whatever is logged on the day (done, amount, rest day or slip)."""
    return toggle_day(h, day, now) if day in h.entries else h


def record_slip(
    h: Habit, day: date, now: datetime, trigger: str | None = None, note: str | None = None
) -> Habit:
    """Bad habit: log a slip with an optional trigger and note.

    Without a trigger or note this is :func:`mark_slip` (an existing slip is kept as it is). With
    either, the day's slip is written again so the trigger and note are added or updated.
    """
    if not (trigger or "").strip() and not (note or "").strip():
        return mark_slip(h, day, now)
    return log_slip(h, day, now, trigger, note)
