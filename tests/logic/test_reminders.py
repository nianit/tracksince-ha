"""Port of habit-tracker src/__tests__/reminders.test.ts.

Reminders are a plain ``list[time]`` here (no per-reminder ids or enabled flag), so the Jest case
for a disabled reminder becomes "no reminders".
"""

from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone

from factories import NOW, TODAY, ago, make_habit

from custom_components.tracksince.logic.models import (
    Entry,
    Habit,
    IntervalSchedule,
    PerWeekSchedule,
    Schedule,
    WeekdaysSchedule,
)
from custom_components.tracksince.logic.reminders import (
    MAX_SCHEDULED,
    cap_times,
    next_reminder_text,
    notification_content,
    reminder_times,
)


def at(hour: int, minute: int = 0) -> time:
    return time(hour, minute)


def make(
    schedule: Schedule,
    done: Iterable[int] = (),
    skip: Iterable[int] = (),
    **over: object,
) -> Habit:
    over.setdefault("name", "Drink water")
    over.setdefault("start", ago(60))
    over.setdefault("reminders", [at(18)])
    return make_habit(schedule=schedule, log=done, skip=skip, **over)


def interval(every: int) -> Schedule:
    return IntervalSchedule(every)


def days(times: list[datetime]) -> list[date]:
    return [d.date() for d in times]


def offsets(times: list[datetime]) -> list[int]:
    return [(d.date() - TODAY).days for d in times]


def plus(n: int) -> date:
    return TODAY + timedelta(days=n)


# ---------- reminderTimes ----------


def test_every_1_day_today_evening_and_the_next_13_days() -> None:
    t = reminder_times(make(interval(1), [3]), NOW)
    assert len(t) == 14
    assert days(t)[0] == TODAY
    assert t[0].hour == 18


def test_horizon_length_is_configurable() -> None:
    assert len(reminder_times(make(interval(1), [3]), NOW, 3)) == 3
    assert len(reminder_times(make(interval(1), [3]), NOW, 0)) == 0


def test_every_3_days_starts_at_the_next_due_date_and_continues_after_it() -> None:
    # Last done 1 day ago -> next due in 2 days (Fri).
    t = reminder_times(make(interval(3), [1]), NOW)
    assert days(t)[0] == plus(2)
    assert len(t) == 12


def test_rest_days_push_the_next_due_date_back() -> None:
    t = reminder_times(make(interval(3), [2], [0]), NOW)
    # effective every = 4, last done 2 days ago -> due in 2 days; today is rested
    assert days(t)[0] == plus(2)


def test_never_done_interval_habit_is_due_from_today() -> None:
    assert days(reminder_times(make(interval(3)), NOW))[0] == TODAY


def test_weekdays_only_scheduled_days() -> None:
    # Mon, Wed, Fri
    t = reminder_times(make(WeekdaysSchedule((0, 2, 4))), NOW)
    assert all(d.weekday() in (0, 2, 4) for d in t)
    assert len(t) == 6  # Wed, Fri, Mon, Wed, Fri, Mon
    assert days(t)[0] == TODAY


def test_per_week_stops_after_the_weekly_quota_is_met_resumes_next_week() -> None:
    met = make(PerWeekSchedule(2), [1, 2])  # Mon+Tue done
    t = reminder_times(met, NOW)
    assert days(t)[0] == plus(5)  # next Monday
    assert len(t) == 9  # Mon 12 .. Tue 20 (horizon ends Tue 20 = day 13)


def test_per_week_reminds_every_remaining_day_while_the_quota_is_open() -> None:
    t = reminder_times(make(PerWeekSchedule(3), [2]), NOW)
    assert offsets(t)[:5] == [0, 1, 2, 3, 4]
    assert len(t) == 14


def test_skips_today_when_done_or_rested_keeps_tomorrow() -> None:
    assert offsets(reminder_times(make(interval(1), [0]), NOW))[0] == 1
    assert offsets(reminder_times(make(interval(1), [], [0]), NOW))[0] == 1
    assert offsets(reminder_times(make(WeekdaysSchedule((2, 3)), [0]), NOW))[0] == 1


def test_excludes_archived_habits_and_habits_without_reminders() -> None:
    assert reminder_times(make(interval(1), archived=True), NOW) == []
    assert reminder_times(make(interval(1), reminders=[]), NOW) == []


def test_excludes_times_already_past_and_days_before_start() -> None:
    early = make(interval(1), [3], reminders=[at(9)])
    assert offsets(reminder_times(early, NOW))[0] == 1
    later = make(interval(1), start=plus(3))
    assert offsets(reminder_times(later, NOW))[0] == 3


def test_dedupes_identical_times_and_sorts_several_reminders() -> None:
    h = make(interval(1), [3], reminders=[at(20), at(18), at(18)])
    t = reminder_times(h, NOW, 2)
    assert [d.hour for d in t] == [18, 20, 18, 20]
    assert len({d for d in t}) == 4


def test_bad_habits_daily_but_not_today_after_a_slip() -> None:
    bad = make(interval(1), kind="bad", name="Smoking")
    assert len(reminder_times(bad, NOW)) == 14
    slipped = make(interval(1), [0], kind="bad")
    assert offsets(reminder_times(slipped, NOW))[0] == 1


def test_times_are_built_in_the_time_zone_of_now() -> None:
    # Extra: aware ``now`` gives aware reminder datetimes in the same zone.
    tz = timezone(timedelta(hours=2))
    now = datetime(2026, 10, 7, 12, 0, tzinfo=tz)
    t = reminder_times(make(interval(1), [3]), now, 2)
    assert t[0] == datetime(2026, 10, 7, 18, 0, tzinfo=tz)
    assert all(d.tzinfo is tz for d in t)


# ---------- notificationContent ----------


def test_notification_content_good_habit_due_today() -> None:
    title, body = notification_content(make(interval(1)), NOW + timedelta(days=1), TODAY)
    assert (title, body) == ("Drink water", "Due today")
    assert notification_content(make(interval(1)), NOW, TODAY, "sv") == (
        "Drink water",
        "Ska göras idag",
    )


def test_notification_content_numeric_habit_shows_progress_today() -> None:
    h = make(interval(1), target=8, unit="glasses", entries={TODAY: Entry(value=3)})
    _, body = notification_content(h, datetime(2026, 10, 7, 18, 0), TODAY)
    assert body == "3/8 glasses so far — keep going"


def test_notification_content_bad_habit_days_clean_at_that_date_with_reason() -> None:
    h = make(interval(1), [12], kind="bad", name="Smoking", reason="For my kids")
    assert notification_content(h, NOW, TODAY) == ("Smoking: 12 days clean", "For my kids")
    _, body = notification_content(replace(h, reason=None), NOW, TODAY)
    assert "Still clean?" in body
    title_sv, _ = notification_content(replace(h, reason=None), NOW, TODAY, "sv")
    assert title_sv == "Smoking: 12 dagar utan återfall"


# ---------- nextReminderText ----------


def test_next_reminder_text_formats_today_tomorrow_none() -> None:
    assert next_reminder_text(make(interval(1), [3]), NOW) == "Today 18:00"
    assert next_reminder_text(make(interval(1), [0]), NOW) == "Tomorrow 18:00"
    assert next_reminder_text(make(interval(1), [], [], reminders=[]), NOW) is None


def test_next_reminder_text_later_dates_and_swedish() -> None:
    # Extra: Mon, Wed, Fri habit done today -> next is Fri 9 Oct.
    h = make(WeekdaysSchedule((0, 2, 4)), [0])
    assert next_reminder_text(h, NOW) == "Fri 9 Oct 18:00"
    assert next_reminder_text(h, NOW, "sv") == "Fre 9 okt 18:00"
    assert next_reminder_text(make(interval(1), [3]), NOW, "sv") == "Idag 18:00"


# ---------- capTimes ----------


def test_cap_times_keeps_the_earliest_items() -> None:
    base = datetime(2026, 10, 8)
    items = [base + timedelta(minutes=70 - i) for i in range(70)]
    out = cap_times(items)
    assert len(out) == MAX_SCHEDULED
    assert out[0] < out[59]
    assert out[59] == datetime(2026, 10, 8, 1, 0)


def test_cap_times_accepts_a_key_for_arbitrary_items() -> None:
    # Extra.
    base = datetime(2026, 10, 8)
    items = [{"date": base + timedelta(minutes=5 - i)} for i in range(5)]
    out = cap_times(items, 2, key=lambda item: item["date"])
    assert [item["date"].minute for item in out] == [1, 2]


# ---------- Phase 5: due now, next reminder, action ids ----------


def test_is_due_now_good_habit() -> None:
    from custom_components.tracksince.logic.reminders import is_due_now

    assert is_due_now(make_habit(every=1, log=[1]), NOW)
    assert not is_due_now(make_habit(every=1, log=[0]), NOW)  # done today
    assert not is_due_now(make_habit(every=1, log=[1], archived=True), NOW)
    assert not is_due_now(make_habit(every=1, skip=[0]), NOW)  # rest day today


def test_is_due_now_after_logging_today_depends_on_the_amount_not_the_quota() -> None:
    from custom_components.tracksince.logic.reminders import is_due_now

    assert not is_due_now(make_habit(schedule=PerWeekSchedule(3), log=[0]), NOW)
    assert not is_due_now(make_habit(every=3, log=[0]), NOW)
    assert is_due_now(make_habit(target=8, entries={TODAY: Entry(value=3)}), NOW)


def test_is_due_now_bad_habit_until_slipped() -> None:
    from custom_components.tracksince.logic.reminders import is_due_now

    bad = make_habit(kind="bad", start=ago(5))
    assert is_due_now(bad, NOW)
    assert not is_due_now(make_habit(kind="bad", start=ago(5), log=[0]), NOW)


def test_next_reminder_is_the_first_upcoming_time() -> None:
    from custom_components.tracksince.logic.reminders import next_reminder

    habit = make_habit(every=1, log=[1], reminders=[time(8, 0), time(18, 0)])
    assert next_reminder(habit, NOW) == datetime(2026, 10, 7, 18, 0)
    assert next_reminder(habit, datetime(2026, 10, 7, 19, 0)) == datetime(2026, 10, 8, 8, 0)
    assert next_reminder(make_habit(), NOW) is None


def test_action_id_round_trip_with_underscores_in_the_habit_id() -> None:
    from custom_components.tracksince.logic.reminders import action_id, parse_action_id

    value = action_id("DONE", "my_habit_id", TODAY)
    assert value == "TRACKSINCE_DONE_my_habit_id_2026-10-07"
    assert parse_action_id(value) == ("DONE", "my_habit_id", TODAY)


def test_parse_action_id_rejects_other_ids() -> None:
    from custom_components.tracksince.logic.reminders import parse_action_id

    for value in (
        "URI",
        "OTHER_DONE_x_2026-10-07",
        "TRACKSINCE_DONE_x_notadate",
        "TRACKSINCE_DONE_2026-10-07",
        "TRACKSINCE__x_2026-10-07",
        None,
        5,
    ):
        assert parse_action_id(value) is None
