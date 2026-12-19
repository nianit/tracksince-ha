"""Streaks (good habits) and clean runs (bad habits).

A streak is a chain of completions that the schedule does not consider broken.
Rest days never count as done and never break a chain.

* interval: the gap between done days, minus rest days in between, is at most ``every``.
* weekdays: the chain breaks at a scheduled past day that was neither done nor skipped.
  Done days on unscheduled days still count.
* per week: a week succeeds when done + rest days >= times; the streak is the done days in
  consecutive successful weeks. The current week never breaks it.
"""

from dataclasses import dataclass
from datetime import date

from .dates import add_days, days_between, week_start
from .models import Habit, PerWeekSchedule, WeekdaysSchedule
from .schedule import (
    days_since,
    done_days,
    effective_every,
    every_of,
    is_done,
    is_scheduled,
    is_skip,
    slip_days,
    week_progress,
)


@dataclass(frozen=True, slots=True)
class Run:
    start: date
    end: date
    length: int


def _weekday_break(h: Habit, a: date, b: date) -> bool:
    """Is a scheduled day strictly between a and b (on/after start) neither done nor skipped?"""
    k = add_days(a, 1)
    while k < b:
        if k >= h.start and is_scheduled(h, k) and not is_done(h, k) and not is_skip(h, k):
            return True
        k = add_days(k, 1)
    return False


def _skips_between(h: Habit, a: date, b: date) -> int:
    return sum(1 for d in h.entries if is_skip(h, d) and a < d < b)


def _first_entry_day(h: Habit) -> date | None:
    return min(h.entries) if h.entries else None


def _successful_week(h: Habit, first: date) -> int | None:
    """Done days in the given week when it counts as successful, otherwise None."""
    wp = week_progress(h, first)
    return wp.done if wp.done + wp.skipped >= wp.times else None


def _per_week_current(h: Habit, today: date) -> int:
    earliest = _first_entry_day(h)
    if earliest is None:
        return 0
    limit = week_start(earliest)
    total = week_progress(h, today).done
    w = add_days(week_start(today), -7)
    while w >= limit:
        done = _successful_week(h, w)
        if done is None:
            break
        total += done
        w = add_days(w, -7)
    return total


def _per_week_best(h: Habit, today: date) -> int:
    earliest = _first_entry_day(h)
    if earliest is None:
        return 0
    this_week = week_start(today)
    best = 0
    run = 0
    w = week_start(earliest)
    while w < this_week:
        done = _successful_week(h, w)
        run = 0 if done is None else run + done
        best = max(best, run)
        w = add_days(w, 7)
    return max(best, _per_week_current(h, today))


def _chain_runs(h: Habit) -> list[Run]:
    """Chains of linked done days (interval and weekdays schedules), oldest first."""
    keys = done_days(h)
    every = every_of(h)
    result: list[Run] = []
    for i, k in enumerate(keys):
        linked = False
        if i > 0:
            prev = keys[i - 1]
            if isinstance(h.schedule, WeekdaysSchedule):
                linked = not _weekday_break(h, prev, k)
            else:
                linked = days_between(prev, k) - _skips_between(h, prev, k) <= every
        if linked:
            last = result[-1]
            result[-1] = Run(last.start, k, last.length + 1)
        else:
            result.append(Run(k, k, 1))
    return result


def _per_week_runs(h: Habit, today: date) -> list[Run]:
    """Runs of consecutive successful weeks; the current week never breaks a run."""
    earliest = _first_entry_day(h)
    if earliest is None:
        return []
    this_week = week_start(today)
    result: list[Run] = []
    active = False
    run_start: date | None = None
    run_end: date | None = None
    run_length = 0

    def close() -> None:
        nonlocal active, run_start, run_end, run_length
        if active and run_length > 0 and run_start is not None and run_end is not None:
            result.append(Run(run_start, run_end, run_length))
        active = False
        run_start = None
        run_end = None
        run_length = 0

    w = week_start(earliest)
    while w <= this_week:
        done = week_progress(h, w).done if w == this_week else _successful_week(h, w)
        if done is None:
            close()
        else:
            active = True
            for i in range(7):
                key = add_days(w, i)
                if not is_done(h, key):
                    continue
                if run_start is None:
                    run_start = key
                run_end = key
            run_length += done
        w = add_days(w, 7)
    close()
    return result


def streak_runs(h: Habit, today: date) -> list[Run]:
    """Good-habit streak chains with their first and last done day, oldest first."""
    if isinstance(h.schedule, PerWeekSchedule):
        return _per_week_runs(h, today)
    return _chain_runs(h)


def current_streak(h: Habit, today: date) -> int:
    if isinstance(h.schedule, PerWeekSchedule):
        return _per_week_current(h, today)
    done = done_days(h)
    if not done:
        return 0
    last = done[-1]
    if isinstance(h.schedule, WeekdaysSchedule):
        alive = not _weekday_break(h, last, today)
    else:
        alive = days_since(h, today) <= effective_every(h, today)
    if not alive:
        return 0
    chains = _chain_runs(h)
    return chains[-1].length if chains else 0


def best_streak(h: Habit, today: date) -> int:
    if isinstance(h.schedule, PerWeekSchedule):
        return _per_week_best(h, today)
    return max([0, *(r.length for r in _chain_runs(h))])


def best_run(h: Habit, today: date) -> int:
    """Longest clean run, including the current one."""
    marks = sorted([h.start, *slip_days(h)])
    best = days_since(h, today)
    for i in range(1, len(marks)):
        best = max(best, days_between(marks[i - 1], marks[i]))
    return best


def clean_days(h: Habit, today: date) -> int:
    """Days since tracking started that were not slip days."""
    slips = sum(1 for d in slip_days(h) if d >= h.start)
    return max(0, days_between(h.start, today) - slips)
