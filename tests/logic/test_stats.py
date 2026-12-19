"""Port of habit-tracker src/__tests__/stats.test.ts."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import date, timedelta

import pytest
from factories import TODAY, ago, make_habit

from custom_components.tracksince.logic.models import (
    Entry,
    Habit,
    IntervalSchedule,
    PerWeekSchedule,
    Schedule,
    WeekdaysSchedule,
)
from custom_components.tracksince.logic.stats import (
    Totals,
    YearCell,
    completion_rate,
    run_history,
    totals,
    year_cells,
)
from custom_components.tracksince.logic.streaks import Run, best_run


def make(
    schedule: Schedule,
    done: Iterable[int] = (),
    skip: Iterable[int] = (),
    **over: object,
) -> Habit:
    over.setdefault("start", ago(60))
    return make_habit(schedule=schedule, log=done, skip=skip, **over)


def bad(slips: Iterable[int], start: date | None = None) -> Habit:
    return make(IntervalSchedule(1), slips, kind="bad", points=2, start=start or ago(9))


def interval(every: int) -> Schedule:
    return IntervalSchedule(every)


def weekdays(*days: int) -> Schedule:
    return WeekdaysSchedule(days)


def per_week(times: int) -> Schedule:
    return PerWeekSchedule(times)


# ---------- completionRate ----------


def test_interval_1_done_days_over_eligible_days_rest_days_leave_the_denominator() -> None:
    h = make(interval(1), [0, 1, 2, 3, 4], [], start=ago(9))
    assert completion_rate(h, TODAY, 10) == pytest.approx(0.5)
    rested = make(interval(1), [0, 1, 2, 3, 4], [5, 6], start=ago(9))
    assert completion_rate(rested, TODAY, 10) == pytest.approx(5 / 8)


def test_interval_n_a_day_is_on_track_when_something_was_done_in_the_last_n_days() -> None:
    h = make(interval(3), [5], [], start=ago(5))
    assert completion_rate(h, TODAY, 30) == pytest.approx(0.5)  # days before start are ignored


def test_weekdays_done_over_scheduled_days_rests_excluded() -> None:
    # Mon, Wed, Fri in the last 7 days: Fri (ago 5), Mon (ago 2), Wed (today).
    h = make(weekdays(0, 2, 4), [5, 0])
    assert completion_rate(h, TODAY, 7) == pytest.approx(2 / 3)
    assert completion_rate(make(weekdays(0, 2, 4), [5, 0], [2]), TODAY, 7) == pytest.approx(1)


def test_per_week_averages_per_week_ratios_and_ignores_an_unfinished_current_week() -> None:
    # Week of 09-21: 2 of 3; week of 09-28: 3 of 3; current week (1 of 3) is left out.
    h = make(per_week(3), [13, 12, 9, 8, 7, 0])
    assert completion_rate(h, TODAY, 14) == pytest.approx(5 / 6)
    # A rest day in the first week lowers its quota to 2.
    rested = make(per_week(3), [13, 12, 9, 8, 7, 0], [11])
    assert completion_rate(rested, TODAY, 14) == pytest.approx(1)


def test_bad_share_of_clean_days_0_when_nothing_is_eligible() -> None:
    assert completion_rate(bad([3, 1]), TODAY, 10) == pytest.approx(0.8)
    assert completion_rate(bad([], ago(4)), TODAY, 30) == 1
    assert completion_rate(bad([], TODAY + timedelta(days=3)), TODAY, 30) == 0


# ---------- runHistory ----------


def test_run_history_good_interval_chains_with_first_last_day_and_length() -> None:
    h = make(interval(1), [10, 9, 8, 5, 4])
    assert run_history(h, TODAY) == [
        Run(ago(10), ago(8), 3),
        Run(ago(5), ago(4), 2),
    ]


def test_run_history_good_per_week_consecutive_successful_weeks_current_week_included() -> None:
    h = make(per_week(2), [9, 8, 0])
    assert run_history(h, TODAY) == [Run(ago(9), ago(0), 3)]


def test_run_history_bad_clean_runs_between_slips_plus_the_current_one() -> None:
    h = bad([6, 2], ago(10))
    assert run_history(h, TODAY) == [
        Run(ago(10), ago(7), 4),
        Run(ago(6), ago(3), 4),
        Run(ago(2), ago(0), 2),
    ]
    assert max(r.length for r in run_history(h, TODAY)) == best_run(h, TODAY)


def test_run_history_is_empty_without_activity() -> None:
    assert run_history(make(interval(1)), TODAY) == []


# ---------- yearCells ----------


def test_year_cells_is_53_weeks_of_7_monday_first_days_ending_with_this_week() -> None:
    grid = year_cells(make(interval(1), [0]), TODAY)
    assert len(grid) == 53
    for week in grid:
        assert len(week) == 7
        assert week[0].day.weekday() == 0
    assert grid[52][2] == YearCell(ago(0), 4, "done")
    assert grid[52][3].kind == "future"
    assert grid[52][6].kind == "future"
    assert grid[52][1].kind == "none"


def test_year_cells_marks_rest_days_and_partial_numeric_days() -> None:
    h = make(interval(1), [], [1], target=8)
    h = replace(h, entries={**h.entries, ago(0): Entry(value=4)})
    week = year_cells(h, TODAY)[52]
    assert week[1].kind == "skip"
    assert week[2].kind == "partial"
    assert 0 < week[2].level < 4


def test_year_cells_bad_habits_slips_clean_days_after_start_none_before() -> None:
    week = year_cells(bad([1], ago(1)), TODAY)[52]
    assert week[0].kind == "none"
    assert week[1].kind == "slip"
    assert week[2].kind == "clean"


def test_year_cells_with_a_year_ends_with_the_week_containing_31_dec() -> None:
    grid = year_cells(make(interval(1)), TODAY, 2025)
    assert any(c.day == date(2025, 12, 31) for c in grid[52])
    assert all(c.kind != "future" for c in grid[52])


# ---------- totals ----------


def test_totals_good_done_days_rests_summed_value_and_points() -> None:
    assert totals(make(interval(1), [0, 1], [2]), TODAY) == Totals(
        done_days=2, slips=0, skips=1, total_value=2, points=20
    )


def test_totals_numeric_sums_amounts_only_full_target_days_are_done() -> None:
    h = make(interval(1), [], [], target=8)
    h = replace(h, entries={ago(0): Entry(value=3), ago(1): Entry(value=8)})
    t = totals(h, TODAY)
    assert t.total_value == 11
    assert t.done_days == 1


def test_totals_bad_clean_days_slips_and_points() -> None:
    expected = Totals(done_days=8, slips=1, skips=0, total_value=0, points=16)
    assert totals(bad([2]), TODAY) == expected
