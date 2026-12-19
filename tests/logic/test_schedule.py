"""Port of habit-tracker src/__tests__/schedule.test.ts."""

from collections.abc import Iterable

from factories import NOW, TODAY, ago, make_habit

from custom_components.tracksince.logic.format import goal_text, status_text
from custom_components.tracksince.logic.models import (
    Habit,
    IntervalSchedule,
    PerWeekSchedule,
    Schedule,
    WeekdaysSchedule,
)
from custom_components.tracksince.logic.schedule import (
    cycle_day,
    days_since,
    is_on_today,
    is_scheduled,
    is_skip,
    status,
    toggle_skip,
)
from custom_components.tracksince.logic.scoring import habit_score
from custom_components.tracksince.logic.streaks import best_streak, current_streak


def make(
    schedule: Schedule,
    done: Iterable[int] = (),
    skip: Iterable[int] = (),
    **over: object,
) -> Habit:
    over.setdefault("start", ago(60))
    return make_habit(schedule=schedule, log=done, skip=skip, **over)


def interval(every: int) -> Schedule:
    return IntervalSchedule(every)


# Weekday indexes: 0 = Mon ... 6 = Sun. Today (Wed) is 2.
def weekdays(*days: int) -> Schedule:
    return WeekdaysSchedule(days)


def per_week(times: int) -> Schedule:
    return PerWeekSchedule(times)


# ---------- skip entries ----------


def test_skip_entries_are_never_done_and_earn_no_points() -> None:
    h = make(interval(1), [3], [1, 2])
    assert is_skip(h, ago(1)) is True
    assert habit_score(h, TODAY) == 10


def test_toggle_skip_sets_replaces_a_done_entry_and_removes() -> None:
    h = make(interval(1), [0])
    skipped = toggle_skip(h, ago(0))
    entry = skipped.entries[ago(0)]
    assert entry.skip is True
    assert (entry.value, entry.at, entry.note, entry.trigger) == (None, None, None, None)
    cleared = toggle_skip(skipped, ago(0))
    assert ago(0) not in cleared.entries


def test_cycle_day_goes_not_done_done_rest_not_done() -> None:
    a = cycle_day(make(interval(1)), ago(1), NOW)
    assert ago(1) in a.entries
    assert not a.entries[ago(1)].skip
    b = cycle_day(a, ago(1), NOW)
    assert b.entries[ago(1)].skip is True
    c = cycle_day(b, ago(1), NOW)
    assert ago(1) not in c.entries


def test_skip_days_do_not_reset_days_since() -> None:
    assert days_since(make(interval(1), [4], [1, 0]), TODAY) == 4


# ---------- interval with skips ----------


def test_one_rest_day_is_not_enough_when_done_3_days_ago() -> None:
    # every 1 + 1 = 2 < 3
    assert status(make(interval(1), [3]), TODAY) == "overdue"
    assert status(make(interval(1), [3], [1]), TODAY) == "overdue"
    assert status_text(make(interval(1), [3], [1]), TODAY) == "Overdue by 1 day"


def test_two_rest_days_since_last_done_keep_it_due_not_overdue() -> None:
    h = make(interval(1), [3], [1, 2])
    assert status(h, TODAY) == "due"
    assert status_text(h, TODAY) == "Due today"


def test_resting_today_is_ok_and_shows_rest_day() -> None:
    h = make(interval(1), [3], [0])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Rest day"


def test_rest_days_before_the_last_done_day_do_not_count() -> None:
    assert status(make(interval(1), [3], [5]), TODAY) == "overdue"


def test_every_3_with_a_rest_day_next_in_is_extended() -> None:
    h = make(interval(3), [2], [1])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Next in 2 days"


def test_streak_survives_a_rest_day_gap() -> None:
    # done 0, 2, 3 with rest on 1: gap between 0 and 2 is 2 minus 1 rest = 1.
    h = make(interval(1), [0, 2, 3], [1])
    assert current_streak(h, TODAY) == 3
    assert best_streak(h, TODAY) == 3
    assert current_streak(make(interval(1), [0, 2, 3]), TODAY) == 1


def test_current_streak_stays_alive_through_rest_days() -> None:
    h = make(interval(1), [4, 3], [2, 1])
    assert current_streak(h, TODAY) == 2
    assert current_streak(make(interval(1), [4, 3], [2]), TODAY) == 0


# ---------- weekdays schedule ----------

MON_WED_FRI = weekdays(0, 2, 4)


def test_is_scheduled_uses_monday_first_indexes() -> None:
    h = make(MON_WED_FRI)
    assert is_scheduled(h, ago(0)) is True  # Wed
    assert is_scheduled(h, ago(1)) is False  # Tue
    assert is_scheduled(h, ago(2)) is True  # Mon


def test_weekdays_due_today_when_scheduled_and_not_done() -> None:
    h = make(MON_WED_FRI, [2])
    assert status(h, TODAY) == "due"
    assert status_text(h, TODAY) == "Due today"


def test_weekdays_ok_when_done_today() -> None:
    h = make(MON_WED_FRI, [0, 2])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Done today"


def test_weekdays_ok_when_today_is_rested() -> None:
    h = make(MON_WED_FRI, [2], [0])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Rest day"


def test_weekdays_ok_and_next_day_shown_when_not_scheduled_today() -> None:
    h = make(weekdays(0, 4), [2])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Next: Fri"


def test_weekdays_overdue_when_the_last_scheduled_day_was_missed() -> None:
    # Mon (ago 2) was scheduled and missed; today (Wed) not scheduled.
    h = make(weekdays(0, 4), [5])
    assert status(h, TODAY) == "overdue"
    assert status_text(h, TODAY) == "Overdue"


def test_weekdays_a_rest_day_on_the_last_scheduled_day_is_not_overdue() -> None:
    assert status(make(weekdays(0, 4), [5], [2]), TODAY) == "ok"


def test_weekdays_missed_day_before_start_is_ignored() -> None:
    assert status(make(weekdays(0, 4), [], [], start=ago(1)), TODAY) == "ok"


def test_weekdays_streak_counts_done_days_including_unscheduled_days() -> None:
    # Mon, Wed scheduled; done Mon(2), Tue(1) unscheduled; Wed (today) not yet.
    h = make(weekdays(0, 2), [2, 1])
    assert current_streak(h, TODAY) == 2


def test_weekdays_streak_breaks_at_a_missed_scheduled_day_rest_day_keeps_it() -> None:
    # Done Fri (5 days ago, idx 4), Mon (2 ago); Wed is today. Weekend unscheduled.
    h = make(weekdays(0, 4), [5, 2])
    assert current_streak(h, TODAY) == 2
    # Scheduled Mon..Fri; done Fri and Wed(0) but Mon/Tue missed in between.
    broken = make(weekdays(0, 1, 2, 3, 4), [5, 0])
    assert current_streak(broken, TODAY) == 1
    rested = make(weekdays(0, 1, 2, 3, 4), [5, 0], [2, 1])
    assert current_streak(rested, TODAY) == 2
    assert best_streak(rested, TODAY) == 2


def test_weekdays_streak_is_0_after_a_missed_scheduled_day_since_last_done() -> None:
    assert current_streak(make(weekdays(0, 2), [4]), TODAY) == 0


def test_goal_text_lists_days() -> None:
    assert goal_text(weekdays(4, 0, 2)) == "Mon, Wed, Fri"
    assert goal_text(weekdays(0, 1, 2, 3, 4, 5, 6)) == "every day"


def test_dashboard_list_only_when_scheduled_today_unless_done() -> None:
    assert is_on_today(make(weekdays(0, 4), [5]), TODAY) is False  # overdue but not scheduled today
    assert is_on_today(make(weekdays(0, 4), [0]), TODAY) is True  # done today
    assert is_on_today(make(MON_WED_FRI), TODAY) is True


# ---------- perWeek schedule ----------


def test_per_week_due_while_the_goal_still_fits_in_the_remaining_days() -> None:
    h = make(per_week(3), [1])  # Tue done; need 2, days left Wed..Sun = 5
    assert status(h, TODAY) == "due"
    assert status_text(h, TODAY) == "2 more this week"


def test_per_week_ok_once_the_weekly_goal_is_reached() -> None:
    h = make(per_week(2), [2, 1])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Week complete"


def test_per_week_rest_days_count_toward_the_weekly_goal() -> None:
    assert status(make(per_week(2), [1], [2]), TODAY) == "ok"


def test_per_week_done_today_is_ok_and_shows_done_today() -> None:
    h = make(per_week(5), [0])
    assert status(h, TODAY) == "ok"
    assert status_text(h, TODAY) == "Done today"


def test_per_week_overdue_when_more_are_needed_than_days_left() -> None:
    # Wed: 5 days left. 6x per week with none done needs 6 > 5.
    h = make(per_week(6))
    assert status(h, TODAY) == "overdue"
    assert status_text(h, TODAY) == "Overdue"
    assert status(make(per_week(5)), TODAY) == "due"


def test_per_week_last_week_entries_do_not_count_toward_this_week() -> None:
    # Sunday (ago 3) and Monday (ago 2): Sunday belongs to last week.
    h = make(per_week(2), [3, 2])
    assert status(h, TODAY) == "due"
    assert status_text(h, TODAY) == "1 more this week"


def test_per_week_streak_is_done_days_in_consecutive_successful_weeks() -> None:
    # 2x/week. Last week is ago 9..3; week before is ago 16..10. This week: none.
    h = make(per_week(2), [8, 6, 15, 13])
    assert current_streak(h, TODAY) == 4
    assert best_streak(h, TODAY) == 4


def test_per_week_current_week_done_days_are_added() -> None:
    h = make(per_week(2), [8, 6, 1])
    assert current_streak(h, TODAY) == 3


def test_per_week_a_failed_past_week_breaks_the_chain() -> None:
    # Week before last has only 1 of 2.
    h = make(per_week(2), [8, 6, 15])
    assert current_streak(h, TODAY) == 2
    assert best_streak(h, TODAY) == 2


def test_per_week_rest_days_make_a_week_succeed() -> None:
    h = make(per_week(2), [8, 15], [6, 13])
    assert current_streak(h, TODAY) == 2


def test_per_week_best_streak_may_be_earlier_than_the_current_one() -> None:
    # Weeks: ago 30..24 (done 29, 27), ago 23..17 (done 22, 20), a failed week, this week 1.
    h = make(per_week(2), [29, 27, 22, 20, 1])
    assert best_streak(h, TODAY) == 4
    assert current_streak(h, TODAY) == 1


def test_per_week_goal_text() -> None:
    assert goal_text(per_week(3)) == "3× per week"
