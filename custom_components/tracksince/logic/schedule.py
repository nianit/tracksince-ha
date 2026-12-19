"""Entries, days since, schedule status and the mutations that change a habit's entries."""

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Literal

from ._util import round_half_up
from .dates import add_days, days_between, week_start, weekday_index
from .models import Entry, Habit, IntervalSchedule, PerWeekSchedule, WeekdaysSchedule

Status = Literal["ok", "due", "overdue", "slipped"]


def every_of(h: Habit) -> int:
    """Goal interval in days for interval schedules; other schedule types count as 1."""
    return h.schedule.every if isinstance(h.schedule, IntervalSchedule) else 1


# ---------- Entries ----------


def is_numeric(h: Habit) -> bool:
    """A numeric habit is a good habit with a target to reach each day (e.g. 8 glasses)."""
    return h.kind == "good" and (h.target or 0) > 0


def value_on(h: Habit, day: date) -> int:
    """Amount logged on a day.

    A rest day or missing entry is 0. An entry without a value is a plain tick: 1 for a normal
    habit, and the full target for a numeric one (a legacy tick on a habit made numeric later).
    """
    e = h.entries.get(day)
    if e is None or e.skip:
        return 0
    if e.value is not None:
        return e.value
    return (h.target or 0) if is_numeric(h) else 1


def ratio_on(h: Habit, day: date) -> float:
    """Fraction of the daily target reached, 0..1 (1 for a done day of a non-numeric habit)."""
    v = value_on(h, day)
    if v <= 0:
        return 0
    return min(1.0, v / (h.target or 1)) if is_numeric(h) else 1


def is_done(h: Habit, day: date) -> bool:
    """Done for a numeric habit means the target is reached; a partial day is not done."""
    e = h.entries.get(day)
    if e is None or e.skip:
        return False
    if is_numeric(h):
        return value_on(h, day) >= (h.target or 0)
    return (1 if e.value is None else e.value) > 0


def is_skip(h: Habit, day: date) -> bool:
    e = h.entries.get(day)
    return e is not None and e.skip


def is_scheduled(h: Habit, day: date) -> bool:
    """Is this day one the habit expects you to do it on? (Interval and per-week: every day.)"""
    if isinstance(h.schedule, WeekdaysSchedule):
        return weekday_index(day) in h.schedule.days
    return True


def is_slip(h: Habit, day: date) -> bool:
    return day in h.entries


def is_logged(h: Habit, day: date) -> bool:
    """Done for a good habit, slipped for a bad one."""
    return is_done(h, day) if h.kind == "good" else is_slip(h, day)


def done_days(h: Habit) -> list[date]:
    return sorted(d for d in h.entries if is_done(h, d))


def slip_days(h: Habit) -> list[date]:
    return sorted(h.entries)


def logged_days(h: Habit) -> list[date]:
    """Days done (good) or slipped (bad), sorted."""
    return done_days(h) if h.kind == "good" else slip_days(h)


def last_event_day(h: Habit) -> date | None:
    """Latest day with a done (good) or slip (bad) entry."""
    days = logged_days(h)
    return days[-1] if days else None


# ---------- Mutations (return new habits) ----------


def _with_entries(h: Habit, entries: dict[date, Entry]) -> Habit:
    return replace(h, entries=entries)


def toggle_day(h: Habit, day: date, now: datetime) -> Habit:
    """Tick a day on or off: "did it" for a good habit, "slipped" for a bad one.

    ``at`` is stamped (with ``now``) only when ``day`` is today (``now.date()``).
    """
    if day in h.entries:
        entries = dict(h.entries)
        del entries[day]
        return _with_entries(h, entries)
    entry = Entry(at=now) if day == now.date() else Entry()
    return _with_entries(h, {**h.entries, day: entry})


def set_value(h: Habit, day: date, value: float, now: datetime) -> Habit:
    """Set the amount for a day (numeric habits).

    Clamps at 0; reaching 0 removes the entry unless it has a note or trigger. Replaces a rest
    day. Stamps ``at`` when the day is today.
    """
    nxt = max(0, round_half_up(value))
    prev = h.entries.get(day)
    keep = prev if prev is not None and not prev.skip else None
    entries = dict(h.entries)
    if nxt == 0 and not (keep and keep.note) and not (keep and keep.trigger):
        entries.pop(day, None)
        return _with_entries(h, entries)
    entry = replace(keep, value=nxt) if keep else Entry(value=nxt)
    if day == now.date():
        entry = replace(entry, at=now)
    entries[day] = entry
    return _with_entries(h, entries)


def add_value(h: Habit, day: date, delta: float, now: datetime) -> Habit:
    """Add (or subtract) an amount on a day. Subtracting from a rest day does nothing."""
    if is_skip(h, day) and delta <= 0:
        return h
    return set_value(h, day, value_on(h, day) + delta, now)


def toggle_skip(h: Habit, day: date) -> Habit:
    """Mark a day as a rest day, or clear it. Replaces a done entry."""
    entries = dict(h.entries)
    if is_skip(h, day):
        del entries[day]
    else:
        entries[day] = Entry(skip=True)
    return _with_entries(h, entries)


def cycle_day(h: Habit, day: date, now: datetime) -> Habit:
    """Calendar cycle for good habits: not done -> done -> rest -> not done."""
    if h.kind == "good" and (is_done(h, day) or is_skip(h, day)):
        return toggle_skip(h, day)
    return toggle_day(h, day, now)


def can_log(h: Habit, day: date, today: date) -> bool:
    """Can this day be logged? Not in the future, and bad habits only from when tracking started."""
    return day <= today and (h.kind == "good" or day >= h.start)


# ---------- Days since and status ----------


def days_since(h: Habit, today: date) -> int:
    """Good: days since last done (rest days do not reset it). Bad: days since last slip.

    Falls back to ``start``.
    """
    last = max(h.start, last_event_day(h) or h.start)
    return days_between(last, today)


def _skips_since_last(h: Habit, today: date) -> int:
    """Rest days since the last done day (or since start when never done), up to today."""
    done = done_days(h)
    last = done[-1] if done else None
    return sum(
        1
        for d in h.entries
        if is_skip(h, d) and d <= today and ((d > last) if last else (d >= h.start))
    )


def effective_every(h: Habit, today: date) -> int:
    """Interval goal extended by the rest days taken since the last done day (as of ``today``)."""
    return every_of(h) + _skips_since_last(h, today)


@dataclass(frozen=True, slots=True)
class WeekProgress:
    done: int
    skipped: int
    times: int
    need: int


def week_progress(h: Habit, day: date) -> WeekProgress:
    """Done and rest days in the Monday-first week of ``day``, and the number still needed."""
    times = h.schedule.times if isinstance(h.schedule, PerWeekSchedule) else 1
    first = week_start(day)
    done = 0
    skipped = 0
    for i in range(7):
        d = add_days(first, i)
        if is_done(h, d):
            done += 1
        elif is_skip(h, d):
            skipped += 1
    return WeekProgress(done=done, skipped=skipped, times=times, need=times - done - skipped)


def _missed_scheduled_day(h: Habit, today: date) -> bool:
    """Was the most recent scheduled day before today (on/after start) neither done nor skipped?"""
    for i in range(1, 8):
        d = add_days(today, -i)
        if d < h.start:
            return False
        if is_scheduled(h, d):
            return not is_done(h, d) and not is_skip(h, d)
    return False


def status(h: Habit, today: date) -> Status:
    if h.kind == "bad":
        return "slipped" if is_slip(h, today) else "ok"
    if is_done(h, today) or is_skip(h, today):
        return "ok"
    if isinstance(h.schedule, WeekdaysSchedule):
        if _missed_scheduled_day(h, today):
            return "overdue"
        return "due" if is_scheduled(h, today) else "ok"
    if isinstance(h.schedule, PerWeekSchedule):
        need = week_progress(h, today).need
        if need <= 0:
            return "ok"
        left = 7 - weekday_index(today)
        return "overdue" if need > left else "due"
    d = days_since(h, today)
    every = effective_every(h, today)
    if not done_days(h):
        return "overdue" if d > every else "due"
    if d < every:
        return "ok"
    return "due" if d == every else "overdue"


def is_on_today(h: Habit, today: date) -> bool:
    """Does this habit belong on today's checklist?

    Good habits that are due, overdue, done or rested today.
    """
    if h.kind != "good":
        return False
    if is_done(h, today) or is_skip(h, today) or value_on(h, today) > 0:
        return True
    if isinstance(h.schedule, WeekdaysSchedule) and not is_scheduled(h, today):
        return False
    return status(h, today) != "ok"
