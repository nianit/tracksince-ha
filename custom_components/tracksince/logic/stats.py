"""Statistics: completion rate, run history, year heatmap and lifetime totals."""

import math
from dataclasses import dataclass
from datetime import date
from typing import Literal

from .dates import add_days, days_between, week_start
from .models import Habit, IntervalSchedule, PerWeekSchedule, WeekdaysSchedule
from .schedule import (
    is_done,
    is_numeric,
    is_scheduled,
    is_skip,
    is_slip,
    slip_days,
    value_on,
    week_progress,
)
from .scoring import habit_score
from .streaks import Run, clean_days, streak_runs

WEEKS = 53

CellKind = Literal["done", "partial", "skip", "slip", "clean", "none", "future"]


def completion_rate(h: Habit, today: date, days: int = 30) -> float:
    """Share (0..1) of the last ``days`` days (ending today) that went to plan; 0 if none eligible.

    Days before ``start`` and rest days are left out of the count.

    * bad: clean days / eligible days.
    * weekdays: done / scheduled days.
    * interval: a day is on track when something was done within the last ``every`` days
      (including that day).
    * per week: per week, done / (times - rest days) capped at 1, averaged. Weeks overlapping the
      window count; the current week only once its quota is met.
    """
    keys = [add_days(today, i - days + 1) for i in range(days)]
    keys = [k for k in keys if k >= h.start]
    if not keys:
        return 0

    if h.kind == "bad":
        return sum(1 for k in keys if not is_slip(h, k)) / len(keys)

    s = h.schedule
    if isinstance(s, PerWeekSchedule):
        this_week = week_start(today)
        ratios: list[float] = []
        w = week_start(keys[0])
        while w <= today:
            wp = week_progress(h, w)
            need = wp.times - wp.skipped
            if need > 0 and not (w == this_week and wp.done < need):
                ratios.append(min(1.0, wp.done / need))
            w = add_days(w, 7)
        return sum(ratios) / len(ratios) if ratios else 0

    eligible = [k for k in keys if not is_skip(h, k) and is_scheduled(h, k)]
    if not eligible:
        return 0
    if isinstance(s, WeekdaysSchedule):
        return sum(1 for k in eligible if is_done(h, k)) / len(eligible)

    assert isinstance(s, IntervalSchedule)

    def on_track(k: date) -> bool:
        return any(is_done(h, add_days(k, -i)) for i in range(s.every))

    return sum(1 for k in eligible if on_track(k)) / len(eligible)


def run_history(h: Habit, today: date) -> list[Run]:
    """Every run, oldest first.

    Good: streak chains (same rules as ``current_streak``/``best_streak``), length in done days.
    Bad: clean runs between slips plus the current one; the length matches ``best_run`` (a run
    starts on ``start`` or on a slip day, and ends the day before the next slip).
    """
    if h.kind == "good":
        return streak_runs(h, today)
    marks = [h.start, *(d for d in slip_days(h) if d > h.start)]
    runs: list[Run] = []
    for i, m in enumerate(marks):
        nxt = marks[i + 1] if i + 1 < len(marks) else None
        length = days_between(m, nxt or today)
        if length > 0:
            runs.append(Run(m, add_days(nxt, -1) if nxt else today, length))
    return runs


@dataclass(frozen=True, slots=True)
class YearCell:
    day: date
    level: int  # 0..4
    kind: CellKind


def _cell_for(h: Habit, day: date, today: date) -> YearCell:
    if day > today:
        return YearCell(day, 0, "future")
    if h.kind == "bad":
        if day < h.start:
            return YearCell(day, 0, "none")
        return YearCell(day, 4, "slip") if is_slip(h, day) else YearCell(day, 1, "clean")
    if is_skip(h, day):
        return YearCell(day, 0, "skip")
    if is_done(h, day):
        return YearCell(day, 4, "done")
    v = value_on(h, day)
    if v > 0 and is_numeric(h):
        level = min(3, max(1, math.ceil((v / (h.target or 1)) * 3)))
        return YearCell(day, level, "partial")
    return YearCell(day, 0, "none")


def year_cells(h: Habit, today: date, year: int | None = None) -> list[list[YearCell]]:
    """Heatmap grid: 53 weeks (columns, oldest first), each with 7 days Monday first (rows).

    Ends with the week containing today, or with the week containing 31 Dec of ``year``.
    Days after today are ``future``.
    """
    end = today if year is None else date(year, 12, 31)
    first = add_days(week_start(end), -(WEEKS - 1) * 7)
    return [
        [_cell_for(h, add_days(first, w * 7 + d), today) for d in range(7)] for w in range(WEEKS)
    ]


@dataclass(frozen=True, slots=True)
class Totals:
    """Lifetime numbers.

    ``done_days``: good habits' done days, or a bad habit's clean days. ``slips``: slip days (bad).
    ``skips``: rest days. ``total_value``: summed amounts of a good habit (ticks count 1).
    """

    done_days: int
    slips: int
    skips: int
    total_value: int
    points: int


def totals(h: Habit, today: date) -> Totals:
    keys = list(h.entries)
    good = h.kind == "good"
    return Totals(
        done_days=sum(1 for d in keys if is_done(h, d)) if good else clean_days(h, today),
        slips=len(slip_days(h)) if not good else 0,
        skips=sum(1 for d in keys if is_skip(h, d)),
        total_value=sum(value_on(h, d) for d in keys) if good else 0,
        points=habit_score(h, today),
    )
