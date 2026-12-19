"""Port of habit-tracker src/__tests__/badhabits.test.ts."""

from datetime import date, datetime, timedelta, timezone

from factories import NOW, TODAY, make_habit

from custom_components.tracksince.logic.badhabits import (
    Duration,
    clean_duration,
    last_slip_at,
    log_slip,
    savings,
)
from custom_components.tracksince.logic.format import (
    format_duration,
    format_minutes,
    format_money,
    savings_text,
)
from custom_components.tracksince.logic.models import Entry, Habit


def make(**over: object) -> Habit:
    fields: dict[str, object] = {
        "id": "b1",
        "kind": "bad",
        "name": "Sugar",
        "points": 2,
        "start": date(2026, 9, 27),
    }
    fields.update(over)
    return make_habit(**fields)


# ---------- lastSlipAt ----------


def test_last_slip_at_uses_midnight_at_start_when_there_are_no_slips() -> None:
    assert last_slip_at(make()) == datetime(2026, 9, 27)


def test_last_slip_at_uses_the_latest_at_timestamp() -> None:
    at = datetime(2026, 10, 5, 14, 30)
    h = make(entries={date(2026, 10, 1): Entry(), date(2026, 10, 5): Entry(at=at)})
    assert last_slip_at(h) == at


def test_last_slip_at_counts_a_slip_without_at_from_midnight_after_that_day() -> None:
    h = make(entries={date(2026, 10, 3): Entry()})
    assert last_slip_at(h) == datetime(2026, 10, 4)


def test_last_slip_at_takes_the_latest_when_mixing_with_and_without_at() -> None:
    at = datetime(2026, 10, 3, 9, 0)
    h = make(entries={date(2026, 10, 3): Entry(at=at), date(2026, 10, 2): Entry()})
    assert last_slip_at(h) == at


def test_last_slip_at_with_a_time_zone() -> None:
    # Extra: aware timestamps and tz-built midnights compare correctly.
    tz = timezone(timedelta(hours=2))
    at = datetime(2026, 10, 5, 14, 30, tzinfo=tz)
    h = make(entries={date(2026, 10, 5): Entry(at=at)})
    assert last_slip_at(h, tz) == at
    assert last_slip_at(make(), tz) == datetime(2026, 9, 27, tzinfo=tz)


# ---------- cleanDuration ----------


def test_clean_duration_counts_across_midnight() -> None:
    at = datetime(2026, 10, 6, 23, 30)
    h = make(entries={date(2026, 10, 6): Entry(at=at)})
    assert clean_duration(h, datetime(2026, 10, 7, 0, 15)) == Duration(0, 0, 45)
    assert clean_duration(h, NOW) == Duration(0, 12, 30)


def test_clean_duration_splits_days_hours_and_minutes() -> None:
    h = make(start=date(2026, 10, 1))
    assert clean_duration(h, datetime(2026, 10, 7, 4, 37)) == Duration(6, 4, 37)


def test_clean_duration_never_goes_negative() -> None:
    h = make(entries={date(2026, 10, 7): Entry()})  # counts from tomorrow midnight
    assert clean_duration(h, NOW) == Duration(0, 0, 0)


# ---------- savings ----------


def test_savings_multiplies_clean_days_by_cost_and_minutes() -> None:
    h = make(
        start=date(2026, 9, 27),
        cost_per_day=30,
        minutes_per_day=20,
        entries={date(2026, 10, 2): Entry()},
    )
    # 10 days since start, 1 slip -> 9 clean days
    s = savings(h, TODAY)
    assert (s.money, s.minutes) == (270, 180)


def test_savings_is_zero_when_unset() -> None:
    s = savings(make(), TODAY)
    assert (s.money, s.minutes) == (0, 0)
    assert savings_text(make(), "kr", TODAY) == ""


def test_formats_the_savings_line() -> None:
    h = make(start=date(2026, 9, 23), cost_per_day=30, minutes_per_day=100)
    # 14 clean days
    assert savings_text(h, "kr", TODAY) == "Saved 420 kr · 23 h 20 min"
    assert savings_text(make(cost_per_day=5), "$", TODAY) == "Saved 50 $"
    assert savings_text(h, "kr", TODAY, "sv") == "Sparat 420 kr · 23 h 20 min"


# ---------- formatting ----------


def test_format_duration() -> None:
    assert format_duration(Duration(12, 4, 37)) == "12 d 4 h 37 min"
    assert format_duration(Duration(0, 4, 37)) == "4 h 37 min"
    assert format_duration(Duration(0, 0, 5)) == "5 min"


def test_format_minutes() -> None:
    assert format_minutes(45) == "45 min"
    assert format_minutes(860) == "14 h 20 min"
    assert format_minutes(840) == "14 h"
    assert format_minutes(4440) == "3 d 2 h"


def test_format_money_has_no_decimals() -> None:
    assert format_money(419.6, "kr") == "420 kr"
    assert format_money(2.5, "kr") == "3 kr"  # halves round up like JavaScript


# ---------- logSlip ----------


def test_log_slip_stamps_at_trigger_and_note_for_today() -> None:
    h = log_slip(make(), TODAY, NOW, trigger=" Stress ", note=" long day ")
    assert h.entries[TODAY] == Entry(at=NOW, trigger="Stress", note="long day")


def test_log_slip_omits_at_for_a_past_day_and_empty_fields() -> None:
    h = log_slip(make(), date(2026, 10, 3), NOW, trigger="", note="  ")
    assert h.entries[date(2026, 10, 3)] == Entry()


def test_log_slip_does_not_touch_the_original() -> None:
    original = make()
    out = log_slip(original, date(2026, 10, 3), NOW, trigger="Tired")
    assert original.entries == {}
    assert out.entries[date(2026, 10, 3)] == Entry(trigger="Tired")
