"""Port of habit-tracker src/__tests__/logic.test.ts."""

from dataclasses import FrozenInstanceError, replace
from datetime import date, timedelta

import pytest
from factories import NOW, TODAY, ago, make_habit

from custom_components.tracksince.logic.dates import (
    add_days,
    day_key,
    days_between,
    month_grid,
    parse_day,
)
from custom_components.tracksince.logic.format import status_text
from custom_components.tracksince.logic.models import Habit
from custom_components.tracksince.logic.schedule import (
    can_log,
    days_since,
    status,
    toggle_day,
)
from custom_components.tracksince.logic.scoring import (
    habit_score,
    level_info,
    sort_by_attention,
    total_score,
)
from custom_components.tracksince.logic.streaks import (
    best_run,
    best_streak,
    clean_days,
    current_streak,
)


def days(h: Habit) -> list[date]:
    return sorted(h.entries)


# ---------- dates ----------


def test_day_key_formats_dates_with_padding() -> None:
    assert day_key(TODAY) == "2026-10-07"
    assert day_key(date(2026, 1, 5)) == "2026-01-05"


def test_parse_day_round_trips_with_day_key() -> None:
    d = parse_day("2026-03-09")
    assert (d.year, d.month, d.day) == (2026, 3, 9)
    assert day_key(d) == "2026-03-09"


def test_add_days_crosses_month_and_year_boundaries() -> None:
    assert day_key(add_days(date(2026, 1, 31), 1)) == "2026-02-01"
    assert day_key(add_days(date(2026, 1, 1), -1)) == "2025-12-31"
    assert day_key(add_days(date(2026, 10, 7), 0)) == "2026-10-07"


def test_days_between_is_signed() -> None:
    # The Jest test also checked that time of day is ignored; days are plain dates here.
    assert days_between(date(2026, 10, 7), date(2026, 10, 8)) == 1
    assert days_between(date(2026, 10, 8), date(2026, 10, 7)) == -1
    assert days_between(date(2026, 10, 7), date(2026, 10, 7)) == 0


def test_days_between_is_stable_over_a_dst_change() -> None:
    assert days_between(date(2026, 3, 28), date(2026, 3, 30)) == 2
    assert days_between(date(2026, 10, 24), date(2026, 10, 26)) == 2


# ---------- toggleDay / canLog ----------


def test_toggle_day_adds_then_removes_a_day() -> None:
    a = make_habit(id="a")
    on = toggle_day(a, date(2026, 10, 1), NOW)
    assert days(on) == [date(2026, 10, 1)]
    off = toggle_day(on, date(2026, 10, 1), NOW)
    assert days(off) == []


def test_toggle_day_does_not_mutate_input() -> None:
    a = make_habit()
    toggle_day(a, date(2026, 10, 1), NOW)
    assert days(a) == []


def test_toggle_day_stamps_the_time_only_when_toggling_today() -> None:
    today = toggle_day(make_habit(), ago(0), NOW)
    assert today.entries[ago(0)].at == NOW
    past = toggle_day(make_habit(), ago(2), NOW)
    assert past.entries[ago(2)].at is None
    assert past.entries[ago(2)].value is None
    assert not past.entries[ago(2)].skip


def test_can_log_blocks_the_future() -> None:
    h = make_habit()
    assert can_log(h, ago(0), TODAY) is True
    assert can_log(h, TODAY + timedelta(days=1), TODAY) is False


def test_can_log_bad_habits_only_from_start_good_habits_any_past_day() -> None:
    start = ago(5)
    assert can_log(make_habit(kind="bad", start=start), ago(6), TODAY) is False
    assert can_log(make_habit(kind="bad", start=start), start, TODAY) is True
    assert can_log(make_habit(kind="good", start=start), ago(6), TODAY) is True


# ---------- monthGrid ----------


def test_month_grid_is_monday_first_with_none_padding_and_multiple_of_7() -> None:
    # October 2026 starts on Thursday -> 3 leading Nones, 31 days -> 34 -> padded to 35
    g = month_grid(2026, 10)
    assert len(g) % 7 == 0
    assert len(g) == 35
    assert g[:3] == [None, None, None]
    assert g[3] == date(2026, 10, 1)
    assert len([c for c in g if c]) == 31
    assert g[34] is None


def test_month_grid_has_no_leading_padding_when_month_starts_on_monday() -> None:
    # June 2026 starts on Monday
    g = month_grid(2026, 6)
    assert g[0] == date(2026, 6, 1)
    assert len(g) % 7 == 0


def test_month_grid_handles_a_sunday_start() -> None:
    # February 2026 starts on Sunday, 28 days
    g = month_grid(2026, 2)
    assert all(c is None for c in g[:6])
    assert g[6] == date(2026, 2, 1)
    assert len(g) % 7 == 0
    assert len([c for c in g if c]) == 28


# ---------- daysSince ----------


def test_days_since_uses_start_when_the_log_is_empty() -> None:
    assert days_since(make_habit(start=ago(10)), TODAY) == 10


def test_days_since_uses_the_latest_log_entry() -> None:
    assert days_since(make_habit(log=[ago(9), ago(3), ago(5)]), TODAY) == 3


def test_days_since_is_0_when_logged_today() -> None:
    assert days_since(make_habit(log=[ago(0)]), TODAY) == 0


# ---------- status (good) ----------


def test_every_1_done_today_is_ok() -> None:
    h = make_habit(log=[ago(0)])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Done today"


def test_every_1_done_yesterday_is_due() -> None:
    h = make_habit(log=[ago(1)])
    assert status(h, TODAY) == "due"
    assert status_text(h, TODAY) == "Due today"


def test_every_1_done_3_days_ago_is_overdue_by_2_days() -> None:
    h = make_habit(log=[ago(3)])
    assert status(h, TODAY) == "overdue"
    assert status_text(h, TODAY) == "Overdue by 2 days"


def test_every_1_overdue_by_1_day_uses_singular() -> None:
    assert status_text(make_habit(log=[ago(2)]), TODAY) == "Overdue by 1 day"


def test_every_2_done_today_is_ok() -> None:
    h = make_habit(every=2, log=[ago(0)])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Done today"


def test_every_2_done_yesterday_is_ok_next_in_1_day() -> None:
    h = make_habit(every=2, log=[ago(1)])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Next in 1 day"


def test_every_2_done_2_days_ago_is_due_3_days_ago_is_overdue() -> None:
    assert status(make_habit(every=2, log=[ago(2)]), TODAY) == "due"
    assert status(make_habit(every=2, log=[ago(3)]), TODAY) == "overdue"


def test_never_done_due_while_within_the_interval_overdue_after() -> None:
    fresh = make_habit(start=ago(1), every=1)
    assert status(fresh, TODAY) == "due"
    assert status_text(fresh, TODAY) == "Not started yet"
    old = make_habit(start=ago(5), every=1)
    assert status(old, TODAY) == "overdue"
    assert status_text(old, TODAY) == "Not started yet"


# ---------- status (bad) ----------


def test_bad_clean_when_no_slip_today() -> None:
    h = make_habit(kind="bad", log=[ago(2)])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Clean"


def test_bad_slipped_today() -> None:
    h = make_habit(kind="bad", log=[ago(0)])
    assert status(h, TODAY) == "slipped"
    assert status_text(h, TODAY) == "Slipped today"


# ---------- streaks ----------


def test_every_1_consecutive_days_current_streak() -> None:
    h = make_habit(log=[ago(0), ago(1), ago(2), ago(5), ago(6)])
    assert current_streak(h, TODAY) == 3
    assert best_streak(h, TODAY) == 3


def test_every_1_gap_breaks_the_chain_best_may_be_earlier() -> None:
    h = make_habit(log=[ago(0), ago(10), ago(11), ago(12), ago(13)])
    assert current_streak(h, TODAY) == 1
    assert best_streak(h, TODAY) == 4


def test_current_streak_is_0_once_overdue_but_best_is_kept() -> None:
    h = make_habit(log=[ago(5), ago(4), ago(3)])
    assert current_streak(h, TODAY) == 0
    assert best_streak(h, TODAY) == 3


def test_current_streak_survives_a_not_yet_done_day() -> None:
    h = make_habit(log=[ago(3), ago(2), ago(1)])
    assert current_streak(h, TODAY) == 3


def test_every_2_gaps_of_2_keep_the_streak_gap_of_3_breaks_it() -> None:
    h = make_habit(every=2, log=[ago(0), ago(2), ago(4), ago(7)])
    assert current_streak(h, TODAY) == 3
    assert best_streak(h, TODAY) == 3


def test_every_2_streak_alive_when_last_done_2_days_ago_dead_at_3() -> None:
    assert current_streak(make_habit(every=2, log=[ago(2), ago(4)]), TODAY) == 2
    assert current_streak(make_habit(every=2, log=[ago(3), ago(5)]), TODAY) == 0


def test_empty_log_gives_0() -> None:
    assert current_streak(make_habit(), TODAY) == 0
    assert best_streak(make_habit(), TODAY) == 0


def test_ignores_duplicate_and_unsorted_log_entries() -> None:
    # Duplicates collapse because entries are keyed by day.
    h = make_habit(log=[ago(1), ago(0), ago(1), ago(2)])
    assert current_streak(h, TODAY) == 3


# ---------- bad habits: runs and clean days ----------


def test_best_run_returns_the_longest_gap_between_marks() -> None:
    h = make_habit(kind="bad", start=ago(20), log=[ago(15), ago(10), ago(2)])
    # gaps: 5, 5, 8; current run = 2
    assert best_run(h, TODAY) == 8


def test_best_run_is_the_current_run_when_there_are_no_slips() -> None:
    assert best_run(make_habit(kind="bad", start=ago(12)), TODAY) == 12


def test_best_run_prefers_a_longer_current_run() -> None:
    h = make_habit(kind="bad", start=ago(30), log=[ago(25), ago(20)])
    assert best_run(h, TODAY) == 20


def test_clean_days_counts_days_since_start_minus_slip_days() -> None:
    assert clean_days(make_habit(kind="bad", start=ago(10), log=[ago(3), ago(5)]), TODAY) == 8


def test_clean_days_ignores_slips_before_start() -> None:
    assert clean_days(make_habit(kind="bad", start=ago(10), log=[ago(20), ago(3)]), TODAY) == 9


def test_clean_days_never_goes_negative() -> None:
    assert clean_days(make_habit(kind="bad", start=ago(1), log=[ago(0), ago(1)]), TODAY) == 0


# ---------- scoring ----------


def test_scoring_good_points_per_logged_day() -> None:
    assert habit_score(make_habit(points=5, log=[ago(1), ago(2), ago(3)]), TODAY) == 15


def test_scoring_bad_points_per_clean_day() -> None:
    h = make_habit(kind="bad", points=2, start=ago(10), log=[ago(3)])
    assert habit_score(h, TODAY) == 18


def test_total_score_sums_habits() -> None:
    habits = [
        make_habit(id="a", points=5, log=[ago(1), ago(2)]),
        make_habit(id="b", kind="bad", points=2, start=ago(10)),
    ]
    assert total_score(habits, TODAY) == 10 + 20
    assert total_score([], TODAY) == 0


def test_level_info() -> None:
    def info(score: int) -> tuple[int, float, int]:
        i = level_info(score)
        return (i.level, i.progress, i.to_next)

    assert info(0) == (1, 0, 100)
    assert info(250) == (3, 0.5, 50)
    assert info(99) == (1, 0.99, 1)
    assert level_info(100).level == 2


# ---------- sortByAttention ----------


def test_sort_by_attention_orders_overdue_slipped_due_ok_stable_no_mutation() -> None:
    ok1 = make_habit(id="ok1", log=[ago(0)])
    due = make_habit(id="due", log=[ago(1)])
    slipped = make_habit(id="slipped", kind="bad", log=[ago(0)])
    overdue = make_habit(id="overdue", log=[ago(4)])
    ok2 = make_habit(id="ok2", kind="bad")
    given = [ok1, due, slipped, overdue, ok2]
    result = sort_by_attention(given, TODAY)
    assert [h.id for h in result] == ["overdue", "slipped", "due", "ok1", "ok2"]
    assert [h.id for h in given] == ["ok1", "due", "slipped", "overdue", "ok2"]


def test_habits_are_frozen() -> None:
    # Extra (not in Jest): habits are immutable; changes go through dataclasses.replace.
    h = make_habit()
    with pytest.raises(FrozenInstanceError):
        h.name = "x"  # type: ignore[misc]
    assert replace(h, name="x") is not h
    assert h.name == "Test"
